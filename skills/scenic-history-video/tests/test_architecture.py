"""古建离线回归。只用虚构建筑卡、测试色块、片内证明和命令行，不连生成节点。"""
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import architecture as a, archmodel, director, proof, flow_video
from engine.common import save,read,key,record,digest
import test_archival


class Architecture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        self.cfg = runpy.run_path(str(ROOT/"examples/architecture.py"))["sample"]()
        path = Path(tmp.name)/self.cfg["slug"]
        path.mkdir()
        os.chdir(path)
        self.c = self.cfg["architecture"]["gate"]
        self.shots = self.cfg["sandbox"]["shots"]
        save("scenic.json",self.cfg)

    def cli(self,*args):
        return subprocess.run([sys.executable,"-B",ROOT/"scripts/scenic.py",*args],capture_output=True,text=True)

    def row(self,group="tiles",i=0,building="gate"):
        card = self.cfg["architecture"][building]
        fid = card["model"][group]["fact"]
        detail = card["facts"][fid]["detail"]
        action = "抬起" if i<4 else "放回"
        arch = dict(id=building,hash=key(card),fact=fid,action=action,plain=detail,phase="拆" if i<4 else "复位")
        h = dict(period=card["period"],structure=card["structure"],facts=[fid],arch=arch,direction="从南看北",
                 objects="青砖台基",costume="无人",evidence="隔离原件图版")
        return dict(id=f"V{i}",text=action+detail+"。",type="结构",direct="看清"+detail,history=h,
                    facts=[fid],start=i*2,word=i*2)

    def test_sources_and_grades(self):
        a.cards(self.cfg)
        f = self.c["facts"]["GATE5"]
        before = f.copy()
        for bad in (dict(kind="例屋",grade="A"),dict(edition="转引"),dict(edition="试读"),dict(edition="OCR"),
                    dict(grade="A",kind="单体实测",source="清工部工程做法例屋"),
                    dict(kind="制度",grade="C",book="song",inference="类比"),dict(parameters="0"*64)):
            f.update(bad)
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                a.cards(self.cfg)
            f.update(before)
        self.c["scale"]="实测"
        with self.assertRaises(ValueError):
            a.cards(self.cfg)

    def test_readable_original(self):
        Path("research").mkdir()
        source = Path("research/card.txt")
        source.write_text("本机隔离摘录，檐下可见箭窗。")
        c = self.c
        c.pop("test_only")
        c.pop("model")
        f = c["facts"]["GATE6"]
        f.update(sha256=digest(source),excerpt="檐下可见箭窗")
        c["facts"]={"GATE6":f}
        cfg=dict(director=True,architecture={"gate":c})
        save("research/architecture-sources.json",{"GATE6":str(source)})
        a.cards(cfg,True)
        source.write_text("另一份底本")
        with self.assertRaisesRegex(ValueError,"底本"):
            a.cards(cfg,True)

    def test_forecast_and_setup(self):
        out = self.cli("architecture","check")
        self.assertEqual(out.returncode,0,out.stderr)
        self.assertIn("qing-examples.md",out.stdout)
        self.assertIn("作用未证",out.stdout)
        Path("story.txt").write_text("抬头看箭窗。")
        result = self.cli("director","forecast","story.txt")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("从墙内向外观察",result.stdout)
        self.assertIn("故事线索",result.stdout)
        self.assertEqual(self.cli("architecture","setup").returncode,0)
        self.assertEqual(digest("custom.py"),digest(a.TEMPLATE))
        Path("custom.py").write_text("保留本片代码")
        self.assertNotEqual(self.cli("architecture","setup").returncode,0)
        self.assertEqual(Path("custom.py").read_text(),"保留本片代码")

    def test_voice_guard_and_tower(self):
        row=self.row("body",building="tower")
        a.cue(self.cfg,row)
        for bad in (dict(text="抬起塔身高32米。"),dict(text="只讲塔身。"),dict(direct="看清木构斗栱和塔身")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                a.cue(self.cfg,row|bad)
        row["history"]["period"]="宋"
        save("tts/directed.json",dict(direction=[row]))
        result=self.cli("voice")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("句镜时期",result.stderr)

    def test_roofs_and_scope(self):
        self.assertEqual(archmodel.levels(dict(method="举折",rise=3,steps=[.3,.15]),4),[0,.7,1.7,3])
        for s in self.shots.values():
            a.scene(self.cfg,s)
        for sid,change in (("gate1",dict(year=1913)),("tower2",dict(building="gate")),
                           ("gate3",dict(lod="中")),("gate3",dict(inspect=[])),("gate3",dict(explode=[[1,4]]*8))):
            with self.subTest(sid=sid),self.assertRaises(ValueError):
                a.scene(self.cfg,self.shots[sid]|change)
        self.c["model"]["tiles"]["method"]="举折"
        self.c["facts"]["GATE5"]["parameters"]=key({k:v for k,v in self.c["model"]["tiles"].items() if k!="fact"})
        with self.assertRaisesRegex(ValueError,"宋清"):
            a.cards(self.cfg)

    def test_animated_words(self):
        rows = [self.row(group,i) for i,group in enumerate(a.ORDER)]
        tts = dict(direction=rows,segments=[dict(text="".join(r["text"] for r in rows))],total_duration=.6)
        shots = [dict(id=r["id"],start=r["start"],history=r["history"],sequence="gate3",kind="sequence",
                      caption="古建结构示意",sequence_offset=r["start"]) for r in rows]
        self.cfg["shots"]=shots
        director.bind(self.cfg,tts,shots)
        a.bind(self.cfg,tts)
        rows[2]["word"]+=1
        with self.assertRaisesRegex(ValueError,"词点"):
            a.bind(self.cfg,tts)
        rows[2]["word"]-=1
        rows[5]["history"]["arch"]["phase"]="拆"
        with self.assertRaisesRegex(ValueError,"顺序"):
            a.bind(self.cfg,tts)

    def test_prompts_and_native_block(self):
        row = self.row("windows")|dict(type="事件")
        save("tts/manifest.json",dict(direction=[row]))
        job = dict(shot=row["id"],mode="t2i",history=row["history"],prompt=a.prompt(self.cfg,row,"t2i"))
        a.flow_check(self.cfg,[job])
        out=self.cli("architecture","prompts")
        self.assertIn("箭窗",out.stdout)
        self.assertIn("禁入宋式铺作",out.stdout)
        self.assertIn("核准首图",out.stdout)
        with self.assertRaises(ValueError):
            a.flow_check(self.cfg,[job|dict(prompt=job["prompt"]+"添加现代灯杆")])
        with patch.object(flow_video,"transport",side_effect=AssertionError("禁止联网")):
            with self.assertRaises(ValueError):
                a.prompt(self.cfg,row|dict(direct="看清箭窗和现代灯杆"),"i2v")

    def test_native_contract(self):
        self.cfg.pop("fixture")
        self.cfg["slug"]=Path.cwd().name
        for c in self.cfg["architecture"].values():
            c.pop("test_only")
            for f in c["facts"].values():
                f.update(sha256="a"*64,excerpt="离线单体图版")
        save("scenic.json",self.cfg)
        row = self.row("windows")|dict(type="事件")
        save("tts/manifest.json",dict(direction=[row]))
        job=dict(id="image",shot=row["id"],mode="t2i",history=row["history"],model="nano-3",
                 quote=0,count=1,prompt=a.prompt(self.cfg,row,"t2i"))
        plan=dict(version="0.121.0",slug=Path.cwd().name,project="bbbbbbbb-1111-2222-3333-444444444444",
                  account="a"*64,profile="b"*64,limit=1,budget=0,account_cap=0,jobs=[job],
                  purpose="production",commercial=True,generation_allowed=True)
        with patch.object(flow_video,"transport",side_effect=AssertionError("禁止联网")) as send:
            with self.assertRaises((ValueError,FileNotFoundError)):
                flow_video.native_plan(plan,"image","image")
            with patch.object(flow_video,"approval") as decide:
                flow_video.native_plan(plan,"image","image")
                decide.assert_called_once_with("flow-budget",plan,("user",))
                job["prompt"]+="画上现代灯杆"
                with self.assertRaisesRegex(ValueError,"提示"):
                    flow_video.native_plan(plan,"image","image")
            send.assert_not_called()

    def test_actual_decoded(self):
        row = self.row()
        spec=dict(id="V0",cue=row,start=0,end=3,sequence="gate2")
        save("chunk.json",dict(shots=[spec]))
        Path("frames").mkdir()
        video="frames/clip.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=gray:s=1080x1920:r=30","-frames:v","3",video],check=True)
        chunk=dict(id="C01",spec="chunk.json",start=0,end=3,signature="绝不送审",output=record(video),
                   board=record(video),preview=record(video))
        chunk["actual"]=proof.verify(video,chunk,[proof.signature(Image.new("RGB",(1080,1920),"gray"))]*3,Path("frames"))
        mf=dict(chunks=[chunk])
        a.actual(self.cfg,mf)
        doc=read(chunk["actual"]["path"])
        doc["frames"][0]["cue"]["history"]["period"]="误标"
        save(chunk["actual"]["path"],doc)
        chunk["actual"]=record(chunk["actual"]["path"])
        with self.assertRaisesRegex(ValueError,"实帧"):
            a.actual(self.cfg,mf)

    def test_archival_camera(self):
        old=test_archival.Archival()
        self.addCleanup(old.doCleanups)
        old.setUp()
        cfg=old.cfg|dict(architecture=True)
        for row in old.rows:
            row.update(component="屋檐",detail_box=[.4,.4,.6,.6],focus=[.5,.5],
                       subject_kind="建筑",people_primary=False,recognition="测试檐线与题签")
        old.write()
        a.archival_check(cfg)
        for change in (dict(people_primary=True),dict(generated=True),dict(subject_kind="合影"),
                       dict(detail_box=[0,0,.5,.5]),dict(focus=[.9,.9]),dict(detail_box=[.499,.499,.5,.5])):
            original=old.rows[0].copy()
            old.rows[0].update(change)
            old.write()
            with self.subTest(change=change),self.assertRaises(ValueError):
                a.archival_check(cfg)
            old.rows[0]=original
