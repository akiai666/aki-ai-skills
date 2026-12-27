"""Local review ledger. Approvals are recorded by the editor only after a human reply."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from pair import aspect_ratio, compare, probe

SKILL = Path(__file__).resolve().parents[1]
PORTRAIT_MAX_SECONDS = 180
BENCHMARKS = {
    "9:16": "assets/portrait.mp4",
    "16:9": "assets/landscape.mp4",
}


def fingerprint(src):
    digest = hashlib.sha256()
    with src.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def path(value):
    f = Path(value).expanduser().resolve(strict=True)
    require(f.is_file() and f.stat().st_size, f"文件为空或无效 {f}")
    return f


def cli():
    p = argparse.ArgumentParser(description="口播包装 · 主剪在收到本人明确回复后才登记 pick / approve。")
    p.add_argument("job", type=Path, help="本条视频独立的制作目录（绝对路径）")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start", help="按完整口播的时长选择画幅和标杆")
    s.add_argument("video", type=path)
    s.add_argument("--title")
    s.add_argument("--mic", type=path)
    s.add_argument("--transcript", type=path)
    s.add_argument("--aspect", choices=BENCHMARKS,
                   help=f"仅在明确指定画幅时使用，默认不超过 {PORTRAIT_MAX_SECONDS} 秒竖屏，超过则横屏")
    s.add_argument("--reference", type=path, help="本人另指定的标杆，默认沿用该标杆的画幅")
    sub.add_parser("status", help="查看当前版本和阶段")
    sub.add_parser("design", help="提交一组三张完整设计图").add_argument("boards", type=path, nargs=3)
    for name, desc in [("pick", "记录本人选定的设计"), ("approve", "记录本人通过的样片")]:
        q = sub.add_parser(name, help=desc)
        q.add_argument("version")
        q.add_argument("--reply", required=True, help="本人针对当前版本的确认原话")
    sub.add_parser("sample", help="交付选定版的原声样片").add_argument("clip", type=path)
    sub.add_parser("units", help="依次列入正文单元，样片与整片自动加入").add_argument("names", nargs="+")
    q = sub.add_parser("pair", help="生成本轮并排视频和三组连续帧")
    q.add_argument("unit", type=int)
    q.add_argument("start", help="标杆起点秒数、整片 auto 或 0=36,5=94 形式的对应窗口")
    q.add_argument("--clip", type=path, help="本轮独立导出的片段，样片首轮自动取已审版")
    q.add_argument("--change", help="本轮唯一改动，首轮省略")
    q = sub.add_parser("vote", help="记录独立评审返回的结论")
    q.add_argument("ticket")
    q.add_argument("winner", choices=["A", "B"])
    q.add_argument("reason", help="评审给出的一个决定性差距及画面证据")
    sub.add_parser("finish", help="核对最后一轮整片并链接交付文件").add_argument("movie", type=path)
    sub.add_parser("stop", help="暂停制作")
    sub.add_parser("resume", help="本人要求续做时恢复原阶段")
    return p.parse_args()


def check_aspect(d, video, label):
    # Older review ledgers predate the format choice. Keep their existing decisions.
    if d.get("aspect"):
        actual = aspect_ratio(video)
        require(actual == d["aspect"], f'{label}为 {actual}，本片已选 {d["aspect"]}，请按原画幅排版。')


def start(a):
    duration, audio, _ = probe(a.video)
    require(math.isfinite(duration) and duration > 0, "无法读取完整口播的时长。")
    aspect = a.aspect or ("9:16" if duration <= PORTRAIT_MAX_SECONDS else "16:9")
    reference = str(a.reference or BENCHMARKS[aspect])
    ref = SKILL / reference
    require(ref.is_file(), f"未找到 {aspect} 参照。请放到 {ref}，或用 --reference 指定本地文件。")
    require(not a.video.samefile(ref), "口播原片和标杆必须是不同文件。")
    length, _, meta = probe(ref)
    require(math.isfinite(length) and length > 0, "标杆无法读取时长。")
    ref_aspect = aspect_ratio(meta)
    require(ref_aspect in BENCHMARKS, f"标杆画幅为 {ref_aspect}，请提供 9:16 或 16:9 标杆。")
    if a.reference and not a.aspect:
        aspect = ref_aspect
    require(ref_aspect == aspect, f"标杆画幅为 {ref_aspect}，本片需要 {aspect} 标杆。")
    if a.mic:
        audio = bool(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0",
                     "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(a.mic)]).strip())
    require(audio, "未找到口播音轨，分轨录制请指定 --mic。")
    return dict(title=a.title or a.video.stem, source=str(a.video), duration=duration, aspect=aspect,
                aspect_source="指定画幅" if a.aspect else "指定标杆" if a.reference else "按时长",
                reference=reference, reference_digest=fingerprint(ref),
                mic=str(a.mic or ""), transcript=str(a.transcript or ""), phase="制作三版设计图",
                designs=[], samples=[], runs=[], selected="", approved="", movie="", stopped=False)


def won(unit):
    r = unit["rounds"][-1] if unit["rounds"] else {}
    return r.get("won") is True and not r.get("outdated")


def windows(value, units, duration):
    if value == "auto":
        offset, points = 0.0, []
        for unit in units[1:-1]:
            r = unit["rounds"][-1]
            points.extend([[offset + local, ref] for local, ref in r["windows"]])
            offset += r["duration"]
        require(abs(offset - duration) <= 1/30, "整片与单元总长不符，请按成片实际剪点指定窗口。")
        return points
    if "=" not in value:
        return [[0, float(value)]]
    points = [list(map(float, pair.split("="))) for pair in value.split(",")]
    require(all(len(p)==2 for p in points), "格式应为 0=36,5=94。")
    return points


def apply(a, d, root):
    c = a.cmd
    if c in ("stop", "resume"):
        d["stopped"] = c == "stop"
        return
    require(not d["stopped"], "本片已叫停。本人明确要求继续后才能 resume。")
    if c == "design":
        n = len(d["designs"]) + 1
        row = {}
        for k, f in zip("ABC", a.boards):
            require(f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
                    and probe(f)[2]["codec_name"] in ("png", "mjpeg", "webp"), "需要三张静态设计图。")
            row[f"{k}{n}"] = dict(file=str(f), digest=fingerprint(f))
        require(len({i["digest"] for i in row.values()}) == 3, "设计图重复，请提供三个不同方案。")
        d["designs"].append(row)
        d.update(selected="", approved="", movie="", phase="待本人选设计图")
        return
    if c == "pick":
        require(d["designs"] and a.version in list(d["designs"][-1])[:3] and a.reply.strip()
                and a.version != d["selected"],
                "须有本人明确选定的当轮版本和回复。")
        board = d["designs"][-1][a.version]
        require(fingerprint(path(board["file"])) == board["digest"], "图已变化，请重新提交设计。")
        d["designs"][-1]["choice"] = dict(version=a.version, reply=a.reply.strip())
        d.update(selected=a.version, approved="", movie="", phase="仅制作选定版样片")
        return
    require(d["selected"], "等待本人选定当前设计图。")
    if c == "sample":
        duration, audio, video = probe(a.clip)
        require(audio and duration > 0, "动态样片需要带可播放的原声音轨。")
        check_aspect(d, video, "样片")
        key = "S" + str(len(d["samples"]) + 1)
        d["samples"].append(dict(key=key, design=d["selected"], clip=str(a.clip), digest=fingerprint(a.clip)))
        d.update(approved="", movie="", phase="待本人审动态样片")
        return
    if c == "approve":
        require(d["phase"] == "待本人审动态样片" and a.version == d["samples"][-1]["key"]
                and a.reply.strip(), "须有本人针对当前样片的明确通过回复。")
        sample = d["samples"][-1]
        require(fingerprint(path(sample["clip"])) == sample["digest"], "样片已变化，请重新提交。")
        d["samples"][-1]["reply"] = a.reply.strip()
        d.update(approved=a.version, phase="样片已通过，待拆分单元")
        return
    require(d["approved"], "本人尚未通过当前样片。不得启动盲评或全片制作。")
    if c == "units":
        require(d["phase"] == "样片已通过，待拆分单元" and all(n.strip() for n in a.names),
                "本轮已登记单元或名称为空。请先查 status。")
        units = [dict(name=n, rounds=[]) for n in ["动态样片", *a.names, "整片复评"]]
        d["runs"].append(dict(sample=d["approved"], units=units))
        d["phase"] = "制作与盲评"
        return
    require(d["phase"] == "制作与盲评", "请先查 status，确认已登记本轮单元且尚未完成。")
    units = d["runs"][-1]["units"]
    if c == "pair":
        i = a.unit
        require(0 <= i < len(units), "单元编号不存在。")
        require(a.start != "auto" or i == len(units)-1, "auto 只适用于整片。")
        if i == len(units)-1:
            require(all(map(won, units[:-1])), "样片和各单元均胜出后再送整片。")
        unit = units[i]
        prev = unit["rounds"][-1] if unit["rounds"] else None
        if prev:
            require("winner" in prev or prev.get("outdated"), "该单元已送评，等待原轮次结果。")
            require(a.change and a.change.strip(), "请记录针对本轮的单项修改。")

        if i == 0 and not prev:
            require(not a.clip, "样片首轮直接使用本人通过的版本，请省略 --clip。")
            src = path(d["samples"][-1]["clip"])
        else:
            require(a.clip, "请指定实际导出的 --clip。")
            src = a.clip
        ref = path(SKILL / d["reference"])
        duration, audio, video = probe(src)
        require(audio, "请导出带原声的画面，脚本会另做静音盲评版。")
        check_aspect(d, video, "送评视频")
        cuts = windows(a.start, units, duration)
        if prev:
            require([r[1] for r in cuts] == [r[1] for r in prev["windows"]], "复评沿用原标杆起点。")
        digest = fingerprint(src)
        if i == 0 and not prev:
            require(digest == d["samples"][-1]["digest"], "样片已变化，请重新提交。")
        ref_digest = fingerprint(ref)
        require(not d.get("reference_digest") or d["reference_digest"] == ref_digest,
                "标杆已变化，请恢复本片登记的版本。")
        require(digest != ref_digest, "不能将标杆自身送评。")
        require(all(digest != r["digest"] for r in unit["rounds"]), "请先重渲染，不能重复抽签。")
        ticket = f'{d["approved"]}-{i:02}-{len(unit["rounds"])+1:02}'
        folder = root / "临时对照" / ticket
        folder.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            side = compare(Path(tmp), src, ref, cuts)
            Path(tmp).rename(folder)
        if i < len(units)-1 and units[-1]["rounds"]:
            units[-1]["rounds"][-1]["outdated"] = True
        unit["rounds"].append(dict(ticket=ticket, windows=cuts, side=side, change=a.change or "",
                                   clip=str(src), digest=digest, duration=duration,
                                   ab=str(folder.relative_to(root))))
        print("送评批次", ticket, "仅传给新评审", folder)
    elif c == "vote":
        matches = [r for u in units for r in u["rounds"] if r["ticket"] == a.ticket]
        require(matches and not matches[0].get("outdated") and "winner" not in matches[0] and a.reason.strip(), "请核对待评批次及评语。")
        r = matches[0]
        require(fingerprint(path(r["clip"])) == r["digest"], "送评中的文件已变化，请恢复送评版。")
        r.update(winner=a.winner, reason=a.reason.strip(), won=r["side"] == a.winner)
        print("本片胜出" if r["won"] else "交原制作代理修改")
    elif c == "finish":
        require(all(map(won, units)), "仍有单元或整片未胜出。")
        require(fingerprint(a.movie) == units[-1]["rounds"][-1]["digest"],
                "交付文件与胜出的整片不一致。")
        _, audio, video = probe(a.movie)
        require(audio, "成片缺少音频。")
        check_aspect(d, video, "成片")
        d.update(movie=os.path.relpath(a.movie, root), phase="已交付")


def status(d):
    print("已叫停" if d["stopped"] else d["phase"], "·", d["title"])
    if d.get("aspect"):
        canvas = "竖屏 9:16 · 1080×1920" if d["aspect"] == "9:16" else "横屏 16:9 · 1920×1080"
        print(f'全片 {d["duration"]} 秒 · {d["aspect_source"]} · {canvas}')
    print("标杆", d["reference"])
    if d["designs"]:
        print("当轮", *list(d["designs"][-1])[:3], "选定", d["selected"] or "待选")
    if d["samples"]:
        print("最近样片", d["samples"][-1]["key"], "通过", d["approved"] or "待审")
    if d["approved"] and d["runs"] and d["approved"] == d["runs"][-1]["sample"]:
        for i, u in enumerate(d["runs"][-1]["units"]):
            r = u["rounds"][-1] if u["rounds"] else None
            print(i, u["name"], "待制作" if not r else r["ticket"] + " " +
                  ("待重新合成" if r.get("outdated") else "待盲评" if "won" not in r else "胜出" if r["won"] else "待修改"))


def main():
    a = cli()
    require(a.job.is_absolute(), "请提供独立制作目录的绝对路径。")
    root = a.job.resolve()
    ledger = root / "审片.json"
    if a.cmd == "start":
        d = start(a)
        root.mkdir(parents=True, exist_ok=True)
    require(root.is_dir(), "请先建立本片独立的临时工作目录。")
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if a.cmd == "start":
            require(not any(root.iterdir()), "请指定新建或空白的专用目录，已有项目请用 status。")
        else:
            require(ledger.is_file(), "未找到审片记录。")
            d = json.loads(ledger.read_text(encoding="utf-8"))
            if a.cmd == "status":
                status(d)
                return
            apply(a, d, root)
        with tempfile.NamedTemporaryFile(mode="w", dir=root, encoding="utf-8", delete=False) as t:
            json.dump(d, t, ensure_ascii=False)
        os.replace(t.name, ledger)
        if a.cmd == "vote":
            # Only discard the four generated files of this completed comparison.
            folder = root / "临时对照" / a.ticket
            if folder.resolve() == folder and folder.parent.parent == root and folder.is_dir():
                for name in ("AB.mp4", "1.jpg", "2.jpg", "3.jpg"):
                    (folder / name).unlink(missing_ok=True)
                if not any(folder.iterdir()):
                    folder.rmdir()
        status(d)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
