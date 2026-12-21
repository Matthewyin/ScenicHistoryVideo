"""2.3.1 复核反例。只用隔离工作区、合成媒体与内存服务。"""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import common,director,flow,flow_node,pathcheck,proof,release,remote


class Provider:
    def __init__(self):
        self.orders={}
        self.calls=[]
        self.fail=False
        self.change={}

    def check(self,p):
        binding={k:p.get(k) for k in ("slug","project","profile","account","identity","frame_sha256")}
        ticket="orderid_"+p["identity"]
        binding.update(model=p["job"]["model"],order=ticket)
        self.orders[ticket]=binding
        return dict(binding,version="0.120.0",available=24,quote_id=p["quote_id"],expires=time.time()+10,hard_cap=p["job"]["quote"])|self.change

    def submit(self,ticket,p):
        self.calls.append(ticket)
        self.orders[ticket].update(before=24,after=24-p["job"]["quote"])
        if self.fail:
            raise TimeoutError
        return self.lookup(ticket)

    def lookup(self,ticket):
        stream=io.BytesIO()
        Image.new("RGB",(9,16)).save(stream,"PNG")
        raw=stream.getvalue()
        return dict(self.orders[ticket],media_id="media_"+ticket,media=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest())


class Cases(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(folder.name)
        self.p=Provider()
        self.data=dict(root=str(Path.cwd()),slug="alpha",account="a"*64,profile="profile1",project="p",identity="b"*64,
                       recover=False,quote_id="quote123",cap=12,expires=time.time()+5,
                       frame=base64.b64encode(b"raw").decode(),frame_sha256=hashlib.sha256(b"raw").hexdigest(),
                       job=dict(model="omni-1.2",mode="i2v",quote=12,duration=4))

    def test_no_production(self):
        for action in ("submit","audit"):
            with self.assertRaisesRegex(ValueError,"生产关闭"):
                flow.main(type("Args",(),dict(action=action)))
        for fn in (flow.remote,flow_node.invoke,flow_node.run):
            with self.assertRaises(ValueError):
                fn({})

    def test_node_envelope(self):
        for change in [dict(profile="profile2"),dict(project="q"),dict(model="other"),dict(account="c"*64),
                       dict(available=11),dict(hard_cap=False),dict(hard_cap=1),dict(expires=1),dict(quote_id="other")]:
            self.p.change=change
            with self.assertRaises(ValueError):
                flow_node.run(self.data,self.p)
        self.p.change={}
        with self.assertRaises(ValueError):
            flow_node.run(self.data|dict(frame_sha256="d"*64),self.p)
        self.assertFalse(self.p.calls)

    def test_account_lock(self):
        def request(p):
            try:
                return flow_node.run(p,self.p)["order"]
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(request,[self.data,self.data|dict(project="q",slug="beta",identity="c"*64)]))
        self.assertEqual(len(self.p.calls),1)
        self.assertEqual(results.count(None),1)

    def test_recover_original_only(self):
        self.p.fail=True
        with self.assertRaises(TimeoutError):
            flow_node.run(self.data,self.p)
        for change in [{},dict(project="other",identity="d"*64),dict(profile="other",recover=True)]:
            with self.assertRaises(ValueError):
                flow_node.run(self.data|change,self.p)
        found=flow_node.run(self.data|dict(recover=True),self.p)
        self.assertEqual(found["order"],self.p.calls[0])
        self.assertEqual(found,flow_node.run(self.data,self.p))
        self.assertEqual(len(self.p.calls),1)

    def test_append_and_use(self):
        j=dict(id="I1",shot="S1",mode="t2i",model="nano-3",prompt="绢本图",quote=0,history=dict(period="清"))
        plan=dict(project="a"*36,account="a"*64,account_cap=0,profile="a",slug="abc",budget=0,limit=2,version="0.120.0",jobs=[j])
        def quote(job):
            binding={k:plan[k] for k in ("slug","project","profile","account","version")}
            common.save("reviews/flow-quote-"+job["id"]+".json",dict(identity=common.key([binding,job,None]),at=time.time(),credits=0,reference="quote123"))
        with patch.object(flow,"approval"),patch.object(flow,"remote",side_effect=lambda p:flow_node.run(p|dict(root=str(Path.cwd())),self.p)):
            quote(j)
            flow.execute(plan,"I1","submit")
            receipt=flow.execute(plan,"I1","reuse")
            identity=common.read("assets/flow/I1.identity.json")
            self.assertEqual(common.key(receipt),identity["receipt"])
            shot=dict(id="S1",history=j["history"],kind="photo",flow_identity=identity)
            common.save("scenic.json",dict(slug="abc",director=True,shots=[shot]))
            with self.assertRaises(ValueError):
                release.check_use(shot)
            with self.assertRaises(ValueError):
                remote.verify_transfer({"scenic.json":"scenic.json"},common.config())
            with patch.object(release,"approval"):
                release.check_use(shot)
                common.save("reviews/release-S1.json",receipt|dict(order="other"))
                with self.assertRaises(ValueError):
                    release.check_use(shot)
            extra=j|dict(id="I2",shot="S2")
            quote(extra)
            plan["jobs"].append(extra)
            flow.execute(plan,"I2","submit")
            plan["jobs"][0]=j|dict(prompt="换图")
            with self.assertRaises(ValueError):
                flow.execute(plan,"I1","submit")
            self.assertEqual(len(self.p.calls),2)

    def test_video_integrity(self):
        common.ff("-f","lavfi","-i","color=red:size=90x160:rate=30:duration=1","-c:v","libx264","-movflags","+faststart","a.mp4")
        for color in ("red","blue"):
            Image.new("RGB",(90,160),color).save(color+".png")
        flow.verify_media("a.mp4","i2v","red.png",1)
        with self.assertRaises(ValueError):
            flow.verify_media("a.mp4","i2v","blue.png")
        raw=Path("a.mp4").read_bytes()
        Path("truncated.mp4").write_bytes(raw[:len(raw)*3//4])
        with self.assertRaises((ValueError,subprocess.CalledProcessError)):
            flow.verify_media("truncated.mp4","i2v")

    def test_history_license(self):
        with self.assertRaises(ValueError):
            release.check_use(dict(id="S",flow_identity={}))
        record=dict(slug="a",shot="S",commercial=True,sha256="a"*64,reference="record02")
        for change in (dict(slug="b"),dict(commercial=False),dict(shot="T"),dict(reference="unknown")):
            with self.assertRaises(ValueError):
                release.license_scope(dict(license_record=record|change,evidence_sha256="b"*64),record,dict(slug="a"))

    def test_map_bounds(self):
        scope=dict(region="京城",catalog="图幅甲",basis="实测四角",source="sha",covered=True,beijing_bounds=[116,39,117,41],location=[116.4,39.9])
        director.map_scope(dict(map_scope=scope),True,"sha")
        with self.assertRaises(ValueError):
            director.map_scope(dict(map_scope=scope|dict(covered=False)),False,"sha")
        director.map_scope(dict(map_scope=scope|dict(location=[118,38],covered=False)),False,"sha")
        with self.assertRaises(ValueError):
            director.map_scope({},False,"sha")

    def test_walk_same_route_stop(self):
        a=dict(period="今日",costume="无人",objects="石桥",structure="单孔",direction="北",evidence="现场踏查",facts=["F1"],route="路1",stop="点1")
        b=a|dict(stop="点2")
        shots=[dict(id="A",kind="map",map="osm",history=a,start=0),dict(id="B",kind="video",file="b",history=b,start=1)]
        from inputs233 import walk
        cfg=walk(shots)
        def check():
            cues=[dict(id=s["id"],start=i,word=i,type="漫步",text="走",facts=["F1"],history=s["history"]) for i,s in enumerate(shots)]
            director.bind(cfg,dict(direction=cues,segments=[dict(text="走走")]),shots)
        with self.assertRaises(ValueError):
            check()
        shots[1]["history"]=a
        check()

    def test_registration_and_dates(self):
        ties=[[0,0,0,0],[5,0,5,0],[0,5,0,-5]]
        g=dict(width=10,height=10,MPP=1,X0_PX=0,Y_WALL_PX=0,Y_WALL_WORLD=0,ties=ties,holdout=[[8,8,8,-8]])
        pathcheck.registration(g)
        for last in ([0,0,0,0],[6,0,6,0],[0,5,0,-9]):
            with self.assertRaises(ValueError):
                pathcheck.registration(g|dict(ties=ties[:2]+[last]))
        data=runpy.run_path(str(ROOT/"examples/district.py"))
        with self.assertRaises(ValueError):
            pathcheck.period(data,dict(data["motion"],year=1980))
        with self.assertRaises(ValueError):
            pathcheck.period(data,dict(data["motion"],changes={"south":{"years":[1400,2000]}}))

    def test_gate_automatic(self):
        gate=dict(id="gate",kind="gate",at=[0,0,0],size=[12,5,5],arches=[[0,7,4]],years=[1400,1500])
        def check(x,count):
            traffic=dict(years=[1400,1500],deck=0,directions=[[0,2,1]],path=[[1,x,-9,0],[count,x,9,0]])
            pathcheck.validate(dict(parts=[gate]),dict(year=1439,frames=count,traffic=traffic))
        check(0,301)
        with self.assertRaisesRegex(ValueError,"碰撞"):
            check(3,301)
        with self.assertRaisesRegex(ValueError,"步速"):
            check(0,30)

    def test_local_difference(self):
        a=Image.new("RGB",(1080,1920),"#777777")
        b=a.copy()
        ImageDraw.Draw(b).rectangle((490,730,540,790),fill="white")
        with self.assertRaises(ValueError):
            proof.difference(proof.signature(a),proof.signature(b))

    def test_engine_version(self):
        with self.assertRaises(ValueError):
            proof.current(dict(directed=True,tools=dict(engine="2.3.0")))

    def test_bridge_seam(self):
        data=runpy.run_path(str(ROOT/"examples/district.py"))
        next(p for p in data["parts"] if p["id"]=="bridge")["at"][1]+=1
        with self.assertRaisesRegex(ValueError,"接缝"):
            pathcheck.validate(data,data["motion"])

    def test_initialization(self):
        for name in ("fresh","old","fresh-archival"):
            path=Path("projects",name,"scenic.json")
            if name=="old":
                common.save(path,dict(slug=name,shots=[]))
            subprocess.run([sys.executable,"-B",ROOT/"scripts/init_project.py","--slug",name],check=True,stdout=subprocess.DEVNULL)
            self.assertEqual(path.exists() and bool(common.read(path).get("director")),name=="fresh")
