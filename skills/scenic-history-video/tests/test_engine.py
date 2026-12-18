"""隔离回归，网络与重计算另按 README 在节点实跑。"""
import json
import os
from pathlib import Path
import sys
import unittest
import tempfile
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from engine import common, remote, assets, voice, audio, render
import wechat_photos


class Engine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        Path("assets").mkdir()

    def test_permissions(self):
        for name in (".env", "assets/.env.png", "assets/../test.py",
                     "assets/secret.json", "/etc/passwd", "research/raw.json",
                     "assets/id_rsa.png", "render/chunks/file.mp4"):
            with self.assertRaises(ValueError):
                remote.allowed(name)
        for text in ('{"api_key":"dummy"}', '{"ACCESS_TOKEN":"dummy"}',
                     '{"url":"https://x.invalid/?token=dummy"}'):
            Path("assets/demo.json").write_text(text)
            with self.assertRaises(ValueError):
                remote.allowed("assets/demo.json")
        Path("assets/fake.jpg").write_text("dummy")
        with self.assertRaises(ValueError):
            remote.allowed("assets/fake.jpg")
        common.save("assets/demo.json", {"layers": [1,2,3]})
        self.assertEqual(remote.allowed("assets/demo.json"), Path("assets/demo.json"))
        with patch.object(Path, "is_symlink", return_value=True), self.assertRaises(ValueError):
            remote.allowed("assets/demo.json")
        with self.assertRaises(ValueError):
            remote.allowed("render/gongbi_assets/gate/00001.png", True)

    def test_sync_narration_only(self):
        common.save("tts/manifest.json", {"audio_wav":"narration.wav","srt":"narration.srt"})
        Path("tts/narration.wav").write_bytes(b"RIFF"+bytes(20))
        self.assertEqual(remote.allowed("tts/narration.wav"),Path("tts/narration.wav"))
        with self.assertRaises(ValueError):
            remote.allowed("tts/reference.wav")

    def test_review(self):
        with self.assertRaises(ValueError):
            common.confirmed({"id":"C01"})
        with self.assertRaises(ValueError):
            common.fixture({"fixture":True, "slug":"real"})
        common.save("reviews/C01.json", {"independent":"PASS","signature":"old","user_reference":"模拟"})
        with self.assertRaises(ValueError):
            common.confirmed({"id":"C01","signature":"changed"})

    def test_music_insert(self):
        shots = [dict(kind="video",start="s2",insert_frames=60),dict(start="s2")]
        subs = [dict(start=0,end=90),dict(start=90,end=120)]
        total, inserts = audio.shift(shots,subs,120,{"s2":90})
        self.assertEqual((total,inserts,shots[1]["start"],subs[1]["start"]),(180,[[90,60]],150,150))
        self.assertEqual(audio.stamp(150),"00:00:05,000")
        with self.assertRaises(ValueError):
            audio.shift([dict(kind="video",start=15,insert_frames=30)],subs,120,{})

    def test_tts(self):
        self.assertEqual(voice.spoken("1780年高51米",{}),"一七八零年高五十一米")
        self.assertEqual(voice.spoken("城门高105米",{}),"城门高一百零五米")
        seg=dict(display_text="河水，石桥。",subtitle_lines=["河水","石桥"])
        items=[dict(text=c,start_time=t,end_time=t+.2) for c,t in zip("河水石桥",[0,.4,1.35,2])]
        cuts=voice.captions(seg,"河水，石桥。",items,2.7,{})
        self.assertEqual(cuts[1]["start"],1.35)
        with self.assertRaises(ValueError):
            voice.captions(seg,"河水，石桥。",items[:-1],2.7,{})
        with patch("time.sleep"), patch("engine.voice.call_asr",side_effect=[TimeoutError(),"ok"]) as stub:
            self.assertEqual(voice.request(stub),"ok")
            self.assertEqual(stub.call_count,2)

    def test_assets(self):
        path=Path("catalog")
        path.mkdir()
        (path/"EXCLUDE.md").write_text("另排除 blocked.jpg")
        rows=[("good","OK"),("blocked","OK"),("bad","EXCLUDE"),("restored","OK"),
              ("terms","CAUTION_LICENSE"),("nc","NONCOMMERCIAL")]
        (path/"CATALOG.tsv").write_text("rel_path\tstatus\tlicense\ttitle\n"+"".join(
            f"{name}.jpg\t{status}\tPD\tPórte de Tung-Chih\n" for name,status in rows))
        with patch.dict(os.environ,{"PD_MATERIALS_ROOT":"catalog"}):
            found=[r["rel_path"] for r,p in assets.catalog(["tung chih"])]
        self.assertEqual(found,["good.jpg"])
        im=Image.new("RGB",(100,100),"white")
        im.paste("black",(30,30,44,44))
        im.save("source.png")
        entry=dict(category="modern",source="source.png",path="assets/clean.png",
                   license_checked=True,credit=dict(source="测试像素"),source_sha256=common.digest("source.png"))
        with self.assertRaises(ValueError):
            assets.prepare([entry])
        assets.prepare([dict(entry,privacy_checked=True,boxes=[dict(kind="plate",rect=[18,18,50,50])])])
        clean=Image.open("assets/clean.png")
        self.assertNotEqual(clean.tobytes(),im.tobytes())
        self.assertEqual(clean.getpixel((9,9)),im.getpixel((9,9)))
        self.assertEqual(common.read("assets/manifest.json")["assets"][0]["sha256"], common.digest("assets/clean.png"))

    def test_bounds(self):
        self.assertFalse(render.overlap((0,0,5,5),(5,0,6,6)))
        self.assertFalse(render.box_inside((1,1,9,11),(0,0,10,10)))
        with self.assertRaises(ValueError):
            render.viewport(Image.new("RGB",(16,16)),(16,16),.8,(.5,.5))

    def test_local_brand(self):
        with patch.dict(os.environ,{"TEST_ID":"demo","TEST_SECRET":"dummy"},clear=True):
            self.assertEqual(wechat_photos.credentials(Path("missing"),["TEST_ID","TEST_SECRET"]),["demo","dummy"])
        common.save("scenic.json",{"fixture":True})
        with self.assertRaisesRegex(ValueError,"禁止上传"):
            wechat_photos.save_drafts(Path("."),Path("mock"),[])


if __name__=="__main__":
    unittest.main()
