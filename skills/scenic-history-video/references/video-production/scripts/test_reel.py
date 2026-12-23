"""用临时素材复验真照路由、版本绑定和按画面去重。"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


class ReelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        shared = Path(__file__).resolve().parents[1]
        package = self.root / "package"
        scripts = package / "scripts"
        scripts.mkdir(parents=True)
        for name in ("reel.py", "reel_media.py", "project.py"):
            shutil.copyfile(shared / "scripts" / name, scripts / name)
        shutil.copytree(shared / "templates", package / "templates")
        self.program = scripts / "reel.py"
        self.index = package / "fixtures-index"
        design = json.loads((shared / "templates/design-tokens.json").read_text())["scenic"]
        self.save("design-tokens.json", dict(design, profile="scenic"))
        self.job = dict(branch="scenic", scope="fixture", newFilm=True)

    def save(self, name, data):
        (self.project / name).write_text(json.dumps(data, ensure_ascii=False))

    def command(self, action, *args, error=None):
        result = subprocess.run([sys.executable, "-B", self.program, action, "job.json", *args],
                                cwd=self.project, text=True, capture_output=True)
        self.assertEqual(result.returncode, int(error is not None), result.stderr)
        if error:
            self.assertIn(error, result.stderr)

    def test_archive_resampling(self):
        for fps in (24, 30):
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            f"color=blue:s=16x16:r={fps}:d=1", "-c:v", "ffv1", f"{fps}.mkv"],
                           cwd=self.project, check=True)
        row = dict(kind="case", topic="天空", version="v1", source="合成色块",
                   verdict="反例", reason="一秒内仅采样数不同", boundary="精确像素比较",
                   origin="审查建议", original="24.mkv", evidence="24.mkv",
                   before="24.mkv", after="30.mkv")
        self.save("job.json", dict(self.job, rows=[row]))
        self.command("archive", error="前后样本解码画面相同")
        self.assertFalse(self.index.exists())
        Image.new("RGB", (16, 16), "red").save(self.project / "changed.png")
        self.save("job.json", dict(self.job, rows=[dict(row, after="changed.png")]))
        self.command("archive")
        self.assertEqual(len(list(self.index.glob("*.json"))), 1)

    def test_original_photo_overrides_notes(self):
        shot = dict(id="S01", start=0, end=90, photo_id="A")
        self.save("spec.json", dict(shots=[shot]))
        self.save("timeline.json", dict(chunks=[dict(spec="spec.json")], total_frames=90))
        notes = {"S01":dict(archive=False, photo_id="", generate={"action":"历史行动"})}
        self.save("job.json", dict(self.job, timeline="timeline.json", notes=notes))
        self.command("frames", "inputs", error="真照与文物禁生成")
        self.assertFalse((self.project / "work/reel/inputs/result.json").exists())

    def test_version_changes_invalidate_freeze(self):
        self.save("layout.json", {"title":"样例"})
        job = dict(self.job, stage="cover", version="v1", producer="制作示例", targets=["layout.json"])
        self.save("job.json", job)
        self.command("freeze", "review")
        self.save("job.json", dict(job, version="v2"))
        self.command("check", "work/reel/review/result.json", "engineering.json", "visual.json",
                     error="冻结文件已改变")


if __name__ == "__main__":
    unittest.main()
