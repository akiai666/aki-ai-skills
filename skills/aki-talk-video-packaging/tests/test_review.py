"""Offline checks with generated video. No personal footage or API keys needed."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]


class ReviewTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.job = self.root / "job"
        self.refs = self.root / "assets"
        self.refs.mkdir()
        shutil.copytree(SKILL / "scripts", self.root / "scripts")
        self.portrait = self.clip("assets/portrait.mp4", "90x160", "blue", 45)
        self.landscape = self.clip("assets/landscape.mp4", "160x90", "green", 45)

    def clip(self, name, size, color, frames):
        path = self.root / name
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
            f"color={color}:s={size}:r=30", "-f", "lavfi", "-i",
            "anullsrc=r=16000:cl=mono", "-frames:v", str(frames), "-c:v",
            "libx264", "-preset", "ultrafast", "-c:a", "aac", str(path),
        ], check=True)
        return path

    def cli(self, *args, error=None):
        cmd = [sys.executable, self.root / "scripts/review.py", self.job, *args]
        run = subprocess.run(cmd, capture_output=True, text=True)
        if error:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(error, run.stderr)
            return
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads((self.job / "审片.json").read_text(encoding="utf-8"))

    def test_duration_and_explicit_reference(self):
        for frames, expected in [(5400, "9:16"), (5401, "16:9")]:
            self.job = self.root / str(frames)
            src = self.clip(f"{frames}.mp4", "160x90", "red", frames)
            self.assertEqual(self.cli("start", src)["aspect"], expected)
        self.job = self.root / "custom"
        self.cli("start", src, "--reference", self.portrait, "--aspect", "16:9",
                 error="标杆画幅")
        state = self.cli("start", src, "--reference", self.portrait)
        self.assertEqual(state["aspect"], "9:16")
        self.assertEqual(self.cli("status")["samples"], [])

    def test_reviews_and_comparison(self):
        boards = []
        for color in ["white", "blue", "black"]:
            board = self.root / f"{color}.png"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                            "-i", f"color={color}:s=180x90", "-frames:v", "1", str(board)],
                           check=True)
            boards.append(board)
        for aspect, size, wrong in [("9:16", "90x160", self.landscape),
                                    ("16:9", "160x90", self.portrait)]:
            self.job = self.root / size
            src = self.clip(f"{size}.mp4", size, "red", 30)
            self.cli("start", src, "--aspect", aspect)
            self.cli("design", *boards)
            self.cli("sample", src, error="等待本人")
            self.cli("pick", "B1", "--reply", "测试选择 B1")
            self.cli("sample", wrong, error="样片为")
            self.cli("sample", src)
            self.cli("units", "test", error="尚未通过")
            self.cli("approve", "S1", "--reply", "测试通过 S1")
            self.cli("units", "test")
            state = self.cli("pair", "0", "0")
            row = state["runs"][-1]["units"][0]["rounds"][0]
            out = self.job / row["ab"]
            self.assertEqual({f.name for f in out.iterdir()},
                             {"AB.mp4", "1.jpg", "2.jpg", "3.jpg"})
            self.cli("vote", row["ticket"], row["side"], "测试记录与清理")
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
