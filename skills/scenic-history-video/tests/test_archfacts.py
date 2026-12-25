"""复核中的同面冲突、口播量值及精确叠图，沿用生产入口和原测试数据。"""
import copy
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import architecture as arch, archfacts, sandbox
from engine.common import key,save,read,record


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        self.cfg = runpy.run_path(str(ROOT/"examples/architecture.py"))["sample"]()
        folder = Path(tmp.name)/self.cfg["slug"]
        folder.mkdir()
        os.chdir(folder)
        self.c = self.cfg["architecture"]["gate"]
        self.fact = self.c["facts"]["GATE6"]
        self.fact.update(claim="同一正面实测12个箭窗，宽12米",grade="A",kind="单体实测")
        self.part = self.c["model"]["windows"]
        self.shot = self.cfg["sandbox"]["shots"]["gate0"]

    def cli(self,*args):
        save("scenic.json",self.cfg)
        return subprocess.run([sys.executable,"-B",ROOT/"scripts/scenic.py",*args],
                              text=True,capture_output=True,env=dict(os.environ,BLENDER_BIN="不得启动"))

    def mark(self,text,i):
        h = dict(period=self.c["period"],structure=self.c["structure"],facts=["GATE6"],
            arch=dict(id="gate",hash=key(self.c),fact="GATE6",action="看",plain="小窗"),
            direction="从南看北",objects="石阶",costume="无人",evidence="隔离图版")
        save("rows.json",[dict(id="V01",type="结构",history=h,facts=h["facts"],text=text,direct="看正面箭窗")])
        save("tts/tts_script.json",dict(segments=[dict(display_text=text)]))
        Path("script.md").write_text("## 首屏\n墙面\n## 口播正文\n"+text+"\n## 编导自检附录\n")
        return self.cli("director","mark","script.md","--rows","rows.json","--out",f"marked-{i}.md")

    def test_mark(self):
        for i,line in enumerate(("有四十二个","有42个","高12丈","宽12丈","高十二米","有十二排",
                                 "旁边有十二个门洞","旁边有12个柱子","在背面有12个")):
            with self.subTest(line=line):
                result = self.mark("看，墙上的小窗"+line+"。",i)
                self.assertNotEqual(result.returncode,0,result.stdout)
                self.assertIn("口播",result.stderr)
                self.assertFalse(Path("tts/directed.json").exists() or Path(f"marked-{i}.md").exists())
        self.assertEqual(self.mark("看，墙上的小窗有十二个，宽十二米。","good").returncode,0)
        script=read("tts/directed.json")
        script["readings"]={"十二":"四十二"}
        save("tts/directed.json",script)
        self.assertIn("读音替换改变",self.cli("voice").stderr)

    def test_words(self):
        for s in ("看一看，墙上的小窗一个接一个。","看，这一排小窗背后还有一个故事。","箭窗有１２个，宽十二公尺。",
                  "正面有壹拾贰个小窗","小窗12米宽","小窗有十二个"):
            archfacts.check_words(self.fact,s)
        f = dict(self.fact,claim="箭窗宽一点二米，高三尺半")
        archfacts.check_words(f,"小窗宽1.2米，高3.5尺")
        for s in ("箭窗高1.2米","箭窗宽1.2丈","箭窗宽一点二厘米","箭窗高三尺"):
            with self.subTest(s=s),self.assertRaises(ValueError):
                archfacts.check_words(f,s)

    def test_per_row(self):
        f = dict(self.fact,claim="正面上下两层，每层六孔")
        archfacts.check_words(f,"箭窗共2层，每层6孔")
        with self.assertRaises(ValueError):
            archfacts.check_words(f,"箭窗共六孔")
        self.fact.update(f)
        self.part["grid"]=[3,4,-1]
        self.fact["parameters"]=key(dict(grid=[3,4,-1],openings=12))
        with self.assertRaisesRegex(ValueError,"冲突"):
            arch.cards(self.cfg)

    def estimate(self,side):
        self.part.update(grid=[3,6,side],openings=18,fact="GATE7")
        self.c["facts"]["GATE7"]=dict(self.fact,grade="C",kind="例屋",book="qing",inference="同类推算",
            face=side,claim=("正面" if side==-1 else "背面")+"推算十八个箭窗",
            parameters=key(dict(grid=[3,6,side],openings=18)))

    def test_face(self):
        self.estimate(-1)
        with self.assertRaisesRegex(ValueError,"冲突"):
            arch.cards(self.cfg)
        self.part.update(grid=[2,6,-1],openings=12,fact="GATE6")
        arch.cards(self.cfg)
        self.estimate(1)
        arch.cards(self.cfg)
        self.c["facts"]["GATE7"]["claim"]="正面推算十八个箭窗"
        with self.assertRaisesRegex(ValueError,"立面"):
            arch.cards(self.cfg)

    def test_period_and_building(self):
        self.estimate(-1)
        other = copy.deepcopy(self.c)
        other.pop("model")
        other["facts"]={"A1":self.c["facts"].pop("GATE6")}
        self.cfg["architecture"]["gate2"]=other
        with self.assertRaisesRegex(ValueError,"冲突"):
            arch.cards(self.cfg)
        other.update(period="清末1880年",years=[1879,1881])
        arch.cards(self.cfg)
        other.update(name="另一座箭楼",period=self.c["period"],years=self.c["years"])
        arch.cards(self.cfg)

    def test_partial_measurement(self):
        self.estimate(-1)
        self.fact.update(claim="正面每层六孔",measurements={"grid.1":6})
        arch.cards(self.cfg)
        self.fact.update(claim="正面每层五孔",measurements={"grid.1":5})
        with self.assertRaisesRegex(ValueError,"冲突"):
            arch.cards(self.cfg)
        self.fact.update(claim="正面每层六孔",measurements={"grid.1":6})
        self.c["facts"]["GATE9"]=dict(self.c["facts"]["GATE2"],grade="A",kind="单体实测",claim="柱网面阔13米")
        with self.assertRaisesRegex(ValueError,"size.0"):
            arch.cards(self.cfg)

    def measured(self):
        self.c.update(scale="实测",unit="米")
        for f in self.c["facts"].values():
            f.update(kind="单体实测",grade="A")
        self.shot.update(card_hash=key(self.c),map_transition=[1,2],map_scale=25,frames=3)
        self.cfg["sandbox"]["shots"]={"gate0":self.shot}
        self.cfg["sandbox"]["ground"]=dict(file="grid.png",width=100,height=100,MPP=.1,X0_PX=50,Y_WALL_PX=50,
           Y_WALL_WORLD=0,ties=[[50,50,0,0],[60,50,1,0],[50,60,0,-1]],holdout=[[40,50,-1,0]])

    def test_scale(self):
        self.measured()
        arch.cards(self.cfg)
        arch.scene(self.cfg,self.shot)
        for scale,unit in (("实测","尺"),("推算","米"),("比例","米"),("不详","相对单位")):
            self.c.update(scale=scale,unit=unit)
            self.shot.update(card_hash=key(self.c))
            with self.subTest(scale=scale),self.assertRaisesRegex(ValueError,"米制"):
                arch.scene(self.cfg,self.shot)
        self.c.update(scale="比例",unit="相对单位")
        self.shot.pop("map_transition")
        self.shot.update(card_hash=key(self.c))
        arch.scene(self.cfg,self.shot)

    def test_before_use(self):
        self.measured()
        self.c["scale"]="比例"
        self.shot.update(card_hash=key(self.c))
        for cmd in (("architecture","check"),("plan",),("sandbox","--mode","qc"),("sandbox","--mode","batch"),
                    ("render","--chunk","1","--domcheck"),("master",),("remote","run","sandbox","--mode","qc")):
            with self.subTest(cmd=cmd):
                result=self.cli(*cmd)
                self.assertNotEqual(result.returncode,0)
                self.assertIn("精确叠图",result.stderr)
                self.assertNotIn("不得启动",result.stderr)
        self.cfg["archival_version"]="v1"
        self.assertIn("不能用短片",self.cli("sandbox").stderr)

    def test_cache(self):
        self.measured()
        save("design-tokens.json",{})
        Path("custom.py").write_bytes(arch.TEMPLATE.read_bytes())
        Path("grid.png").write_bytes(b"original")
        base=Path("render/gongbi_assets")
        detail={"tiles":dict(front="tiles",inside=True,phone_px=6,depth_gap=.2)}
        save(base/"probe.json",[dict(frame=i,shot="gate0",png=f"f{i}",details=detail if i==1 else {}) for i in range(1,4)])
        sig=sandbox.scene_signature(self.cfg["sandbox"],"gate0","5.2")
        save(base/"manifest.json",dict(gate0=dict(blender="5.2",signature=sig,hashes={str(i):f"f{i}" for i in range(1,4)},
                                                probes=record(base/"probe.json"))))
        self.cfg["shots"]=[dict(sequence="gate0")]
        arch.probes(self.cfg,"plan")
        Path("grid.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"缓存"):
            arch.probes(self.cfg,"plan")
        self.c.update(scale="比例")
        self.shot.update(card_hash=key(self.c))
        with self.assertRaisesRegex(ValueError,"精确叠图"):
            arch.probes(self.cfg,"plan")

    def test_relabelled_unit(self):
        self.measured()
        f = self.c["facts"]["GATE2"]
        f["claim"]="柱网面阔三十尺"
        with self.assertRaisesRegex(ValueError,"换算"):
            arch.cards(self.cfg)
        f.update(source_unit="尺",conversion=dict(metres_per_unit=.4,basis="隔离算例自定尺",rounding="不取整"))
        arch.cards(self.cfg)

        f["conversion"]["metres_per_unit"]=.3
        with self.assertRaisesRegex(ValueError,"size.0"):
            arch.cards(self.cfg)

    def test_visible_layout(self):
        self.fact.update(claim="正面上下两层，每层六孔。内部资料只留本地")
        self.assertEqual(archfacts.layout(self.fact),"正面上下两层，每层六孔")
        archfacts.check_words(self.fact,"每一层六孔")
        with self.assertRaises(ValueError):
            archfacts.check_words(self.fact,"每层七孔")

    def test_distributive_windows(self):
        values = {"grid.0":2,"grid.1":6,"openings":12}
        for claim in ("正面上下两层，各六孔","正面两层各有六孔","正面二层、各开6孔","正面两层各自开六孔",
                      "正面两层（各六孔）","正面两层，上下各六孔","正面上、下两层：各六孔",
                      "正面２层, 各 ６ 孔","正面两层；均有六孔","正面两层，每一层设六孔","正面共二层，各层六孔",
                      "正面两层，每层各六孔，共十二孔","正面上下两层，每层六孔，合计12孔"):
            with self.subTest(claim=claim):
                f = dict(self.fact,claim=claim)
                self.assertEqual(archfacts.measures(f),values)
                self.assertEqual(archfacts.measures(dict(f,measurements=values)),values)
                for line in ("小窗共十二孔","小窗每层6孔","小窗上下两层，各六孔","小窗一共12孔"):
                    archfacts.check_words(f,line)
                for line in ("小窗共六孔","小窗每层十二孔","小窗合计6孔","小窗共六","小窗两层六孔","背面合计十二孔","门洞，共十二孔"):
                    with self.assertRaises(ValueError):
                        archfacts.check_words(f,line)

    def test_no_guessing_counts(self):
        for claim in ("正面两层，合计十二孔","正面两层共12孔","正面两层，总计十二孔","正面两层，一共十二孔"):
            f = dict(self.fact,claim=claim)
            self.assertEqual(archfacts.measures(f),{"grid.0":2,"openings":12})
            archfacts.check_words(f,"小窗共十二孔")
            with self.assertRaises(ValueError):
                archfacts.check_words(f,"小窗每层六孔")
        for claim in ("正面每排六孔","正面约两层，各六孔","正面两层，每层约六孔","正面门洞两层，箭窗每层六孔"):
            f = dict(self.fact,claim=claim)
            self.assertNotIn("openings",archfacts.measures(f))
            with self.assertRaises(ValueError):
                archfacts.check_words(f,"小窗共十二孔")
        f = dict(self.fact,claim="正面两排，各有六个箭窗")
        archfacts.check_words(f,"小窗每排6个，共12个")
        with self.assertRaises(ValueError):
            archfacts.check_words(f,"每层六个")

    def test_ambiguous_or_inconsistent_counts(self):
        for claim in ("正面各六孔","正面两层六孔","正面两层，六孔","上层六孔，下层四孔","两层。各六孔",
                      "上层共六孔，下层共六孔","第一层共六孔","正面三层，上下各六孔",
                      "正面两层，背面各六孔","正面两层，左右各六孔","门洞两层，箭窗各六孔",
                      "正面两层，各六孔，合计六孔"):
            with self.subTest(claim=claim),self.assertRaises(ValueError):
                archfacts.measures(dict(self.fact,claim=claim))
        for field in ("grid.0","grid.1","openings"):
            f = dict(self.fact,claim="正面两层，各六孔",measurements={field:3})
            with self.assertRaisesRegex(ValueError,"矛盾"):
                archfacts.check_words(f,"小窗每层六孔")

    def test_distributed_model(self):
        self.fact.update(claim="正面上下两层，各六孔")
        self.estimate(-1)
        estimate = self.c["facts"]["GATE7"]
        self.part.update(grid=[2,3,-1],openings=6)
        estimate.update(claim="正面推算六个箭窗",parameters=key(dict(grid=[2,3,-1],openings=6)))
        with self.assertRaisesRegex(ValueError,"冲突"):
            arch.cards(self.cfg)
        self.part["grid"][2]=1
        estimate.update(claim="背面推算六个箭窗",face=1,parameters=key(dict(grid=[2,3,1],openings=6)))
        arch.cards(self.cfg)
        self.part.update(grid=[2,6,-1],openings=12,fact="GATE6")
        self.fact["measurements"]={"grid.0":2,"grid.1":6,"openings":12}
        arch.cards(self.cfg)

    def test_distributed_mark(self):
        self.fact.update(claim="正面上下两层，各六孔。内部备注")
        self.assertEqual(archfacts.layout(self.fact),"正面上下两层，各六孔")
        self.assertIn("各6孔",archfacts.layout(dict(self.fact,claim="正面２层（各６孔）")))
        result = self.mark("看，小窗共六孔。","six")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("口播量值",result.stderr)
        self.assertFalse(Path("tts/directed.json").exists() or Path("marked-six.md").exists())
        self.assertEqual(self.mark("看，小窗每层六孔，共十二孔。","twelve").returncode,0)
