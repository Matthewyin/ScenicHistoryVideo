"""离线小样，覆盖本技能画幅配置，不调用项目服务。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image, ImageFont
from motion_layer import bind, inside, overlay, package, read, sha, write

ROOT=Path(__file__).resolve().parents[3]
PRESETS=json.loads((Path(__file__).resolve().parents[1]/"templates/design-tokens.json").read_text())


class Motion(unittest.TestCase):
    def test_profiles(self):
        for name in ('scenic',):
            with self.subTest(profile=name), tempfile.TemporaryDirectory() as folder:
                old=Path.cwd()
                try:
                    os.chdir(folder)
                    self.check_frames(name)
                finally:
                    os.chdir(old)

    def check_frames(self,name):
        design=PRESETS[name].copy()
        design.update(profile=name,colors=dict(outline="#202020",subtitle="#ffffff"),contrastMin=4.5)
        if name=="cooking-16x9":
            design.update(safe=dict(subject=[36,80,1800,920],subtitle=[950,1030]))
        font=Path(os.getenv("MOTION_TEST_FONT",Path.home()/"Library/Fonts/NotoSansSC-Bold.otf"))
        design["subtitle"]=dict(design["subtitle"],font=font.name)
        face=ImageFont.truetype(str(font),32)
        write("design-tokens.json",design)
        write("assets/patch.png",Image.new("RGBA",(80,60),(200,100,50,128)))
        anchors=[[200+f,450] if f!=12 else None for f in range(25)]
        job=dict(shots=["S1","S2"],start=0,end=25,cues=dict(word=2),tracks=[
            dict(id="flight",kind="move",start=0,end=25,path="M100 700 L340 700"),
            dict(id="outline",kind="trace",start="word",end=25,stroke="M100 800 L320 800"),
            dict(id="wipe",kind="wipe",start=0,end=25,at=[440,600],width=80,image="assets/patch.png"),
            dict(id="zoom",kind="focus",start=0,end=25,at=[700,720],radius=85,zoom=2),
            dict(id="tag",kind="label",start=1,end=24,text="部位",anchors=anchors)])
        write("assets/job.json",job)
        cmd=[sys.executable,"-B",ROOT/"scripts/motion.py","assets/job.json"]
        def bake(*args):
            return subprocess.check_output([*cmd,*args],text=True).split()[-1]
        path=bake()
        self.assertEqual(path,bake("--reverse"))
        shot=dict(id="S1",motion=path,start=0,end=12,cue=dict(word=2))
        profile=name.split("-")[0]
        bind(shot,profile)
        bind(dict(shot,id="S2",start=12,end=25),profile)
        c=design["canvas"]
        base=Image.new("RGB",(c["width"],c["height"]),"#202020")
        def frame(f):
            info=overlay(base.copy(),path,f,face)
            self.assertTrue(inside(info["bounds"],design["safe"]["subject"]))
            return info
        mid=frame(12)
        self.assertEqual(mid["hidden"],["tag"])
        self.assertTrue(frame(11)["labels"] and frame(13)["labels"])
        self.assertEqual(package(path)["frames"]["0"][0][1:3],[100,700])
        with Image.open(mid["path"]) as im:
            self.assertEqual(im.mode,"RGBA")
            for point,alpha in [((0,0),0),((220,700),255),((420,600),128),((460,600),0),((150,800),255),((319,800),0),((700,720),255)]:
                self.assertEqual(im.getpixel(point)[3],alpha)
        self.assertEqual(frame(24)["hidden"],[])
        self.assertEqual(frame(0)["bounds"],(88,688,113,713))
        p=Path(mid["path"])
        stamp=p.stat().st_mtime_ns
        self.assertEqual(frame(12)["ticket"],mid["ticket"])
        self.assertEqual(p.stat().st_mtime_ns,stamp)
        p.write_bytes(b"bad")
        self.assertEqual(frame(12)["sha256"],sha(p))
        self.assertEqual(sha(p),mid["sha256"])
        if name=="scenic":
            anchors[3]=[500,410]
            write("assets/job.json",job)
            with self.assertRaises(ValueError):bind(shot,profile)
            new=bake()
            self.assertNotEqual(path,new)
            job["cues"]["word"]=4
            write("assets/job.json",job)
            changed=bake()
            self.assertNotEqual(changed,new)
            with self.assertRaises(ValueError):bind(dict(shot,motion=changed),profile)
            write("assets/patch.png",Image.new("RGBA",(80,60),"red"))
            with self.assertRaises(ValueError):bind(dict(shot,motion=changed,cue=dict(word=4)),profile)
            self.assertNotEqual(changed,bake())


if __name__=="__main__":
    unittest.main()
