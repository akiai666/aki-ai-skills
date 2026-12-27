"""Build an anonymous comparison from two real clips. Called only by review.py."""
import json
import secrets
import subprocess as sp
from fractions import Fraction


def probe(path):
    args = ["ffprobe", "-v", "error", "-of", "json", "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,duration,nb_frames,display_aspect_ratio"
            ":stream_side_data=rotation:stream_disposition=attached_pic"]
    data = json.loads(sp.check_output([*args, str(path)]))
    try:
        v = next(s for s in data["streams"] if s["codec_type"] == "video"
                 and not s.get("disposition", {}).get("attached_pic"))
    except StopIteration:
        raise ValueError(f"没有画面轨道 {path}")
    return (float(v.get("duration") or data["format"].get("duration") or 0),
            any(s["codec_type"] == "audio" for s in data["streams"]), v)


def aspect_ratio(video):
    """Use the displayed shape, including anamorphic pixels and phone rotation."""
    dar = video.get("display_aspect_ratio")
    ratio = (Fraction(dar.replace(":", "/")) if dar and dar not in ("N/A", "0:1")
             else Fraction(video["width"], video["height"]))
    angle = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s), 0)
    if angle % 180 == 90:
        ratio = 1 / ratio
    return f"{ratio.numerator}:{ratio.denominator}"


def ff(*args):
    sp.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n", *map(str, args)], check=True)


def compare(folder, candidate, reference, windows):
    """No titles, source filenames, audio, chapters or metadata travel with the pair."""
    duration, _, picture = probe(candidate)
    portrait = aspect_ratio(picture) == "9:16"
    w, h = (540, 960) if portrait else (960, 540)
    frames = int(duration * 30 + 0.5)
    total = probe(reference)[0]
    spans = [round(offset*30) for offset, _ in windows] + [frames]
    if frames < 12 or spans[0] != 0 or any(x >= y for x,y in zip(spans, spans[1:])):
        raise ValueError("窗口从第 0 秒起严格递增，片段至少 12 帧。")
    side = secrets.choice("AB")
    order = "[x][y]" if side == "A" else "[y][x]"
    normalize = ("setpts=PTS-STARTPTS,fps=30,"
                 f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1:flags=lanczos,"
                 f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p")
    # Only the reference side is assembled. The candidate is always decoded continuously.
    inputs, filters, refs = [], [], []
    for i, (_, start) in enumerate(windows):
        count = spans[i+1] - spans[i]
        if not 0 <= start <= total - count/30 + 1/60:
            raise ValueError("标杆区间不足。请按讲解节点指定多个对应窗口。")
        inputs += ["-threads", 2, "-ss", start, "-t", (count+2)/30, "-i", reference]
        filters.append(f"[{i+1}:V:0]{normalize},trim=end_frame={count},setpts=PTS-STARTPTS[r{i}];")
        refs.append(f"[r{i}]")
    joined = "".join(refs) + f"concat=n={len(refs)}:v=1:a=0,settb=1/30,setpts=N[y];"
    graph = (f"[0:V:0]{normalize},settb=1/30,setpts=N[x];" + "".join(filters) + joined +
             f"{order}hstack=shortest=1,pad={2*w}:{h+48}:0:48:color=0x1c2426,"
             f"drawtext=text=A:fontsize=32:fontcolor=white:x={w//2}-tw/2:y=(48-th)/2,"
             f"drawtext=text=B:fontsize=32:fontcolor=white:x={3*w//2}-tw/2:y=(48-th)/2[v]")
    target = folder / "AB.mp4"
    ff("-i", candidate, *inputs, "-filter_complex_threads", 4,
       "-filter_complex", graph, "-map", "[v]", "-map_metadata", "-1", "-map_chapters", "-1",
       "-an", "-frames:v", frames, "-c:v", "libx264", "-crf", 15, "-preset", "veryfast",
       "-pix_fmt", "yuv420p", "-movflags", "+faststart", target)
    _, audio, meta = probe(target)
    n = int(meta.get("nb_frames", 0))
    if audio or n < 12 or abs(n - frames) > 1:
        raise ValueError("对照时长异常，未送评。检查原片帧率或换足够长的标杆区间。")
    points = [round(i * (n - 1) / 11) for i in range(12)]
    select = "+".join(f"eq(n,{i})" for i in points)
    width, grid = (720, "2x2") if portrait else (1440, "1x4")
    ff("-i", target, "-vf", f"select='{select}',scale={width}:-2:flags=lanczos,tile={grid}:padding=4:color=white",
       "-fps_mode", "passthrough", "-frames:v", 3, "-q:v", 2, folder / "%d.jpg")
    if not all((folder / f"{i}.jpg").is_file() for i in range(1, 4)):
        raise ValueError("缺少连续对照图，未送评。")
    return side
