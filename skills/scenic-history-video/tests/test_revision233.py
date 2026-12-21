"""复核 2.3.2 遗留缺口。网络、批准和服务端字段只能由合成测试注入。"""
import json
import os
import time
import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image
import test_revision232 as old
from engine import common,flow_video as client,flow_node as node,pathcheck,director,maps,osm
from inputs233 import quotation,walk,field


class Passage(unittest.TestCase):
    def passage(self,path,views=(),cuts=(),arches=None,change=None):
        gate=dict(id="gate",kind="gate",at=[0,0,0],size=[20,8,10],arches=arches or [[0,10,5]])
        path=[[n,x,y,0] for n,x,y in path]
        directions=[[i,2,1] for i,(a,b) in enumerate(zip(path,path[1:])) if b[2]>a[2]]
        traffic=dict(path=path,deck=0,years=[1439,1439],cuts=list(cuts),directions=directions,passages=["gate"])
        pathcheck.validate(dict(parts=[gate]),dict(frames=path[-1][0],year=1439,views=views,traffic=traffic|(change or {})))

    def test_cross_clip_touch_flank(self):
        with self.assertRaisesRegex(ValueError,"单镜同一券口"):
            self.passage([(1,0,-9),(31,0,-8.5),(32,30,-9),(272,30,9)],[[1,31],[32,272]],[32])

    def test_same_clip_flank_and_side(self):
        for path in ([(1,30,-10),(301,30,10)],[(1,0,-10),(32,0,-8.5),(62,0,-10),(512,30,-10),(812,30,10)]):
            with self.assertRaises(ValueError):
                self.passage(path)

    def test_view_split_without_path_cut(self):
        path=[(1,0,-10),(301,0,10)]
        self.passage(path)
        with self.assertRaisesRegex(ValueError,"单镜"):
            self.passage(path,[[1,121],[122,301]])
        self.passage(path,[[1,121],[122,301]],change=dict(passages=[],partial=True))

    def test_clearance_and_separate_arch(self):
        for arches in ([[0,3.89,4]],[[0,6,2.4]],[[-4,7,5],[4,7,5]]):
            with self.assertRaises(ValueError):
                self.passage([(1,0,-10),(301,0,10)],arches=arches)
        # 跨过两个相邻券洞的中缝不能靠合并各自的通过区间取证。
        gate=dict(at=[0,0,0],size=[20,8,10],arches=[[-4,7,5],[4,7,5]])
        with self.assertRaises(ValueError):
            pathcheck.transit(gate,[[1,-4,-10,0],[150,-4,-.01,0],[151,4,.01,0],[300,4,10,0]],
                              [1,301],[[0,2,1]])

    def test_between_frames(self):
        # 极薄墙夹在两帧之间，车队从墙外侧越过法线，无任何券口证据。
        gate=dict(at=[0,0,0],size=[20,.001,10],arches=[[0,9,4]])
        with self.assertRaisesRegex(ValueError,"单镜"):
            pathcheck.transit(gate,[[1,30,-10,0],[302,30,10,0]],[1,303],[[0,2,1]])


class Cartography(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)
        Path("assets").mkdir()

    def test_holdout_required(self):
        g=dict(width=10,height=10,MPP=1,X0_PX=0,Y_WALL_PX=0,Y_WALL_WORLD=0,ties=[[0,0,0,0],[5,0,5,0],[0,5,0,-5]])
        for change in [{},dict(holdout=[]),dict(holdout=[[7,7,7,-7]]*2),dict(holdout=[[5,5,5,0]]),
                       dict(ties=[[0,0,0,0],[5,0,5,0],[6,0,6,0]],holdout=[[7,7,7,-7]])]:
            with self.assertRaises(ValueError):
                pathcheck.registration(g|change)

    def test_independent_affine(self):
        def point(x,y):
            lonlat=[x/10000,y/10000]
            a,b=osm.lonlat_to_3857(*lonlat)
            return dict(lonlat=lonlat,pixel=[a+10,b+10])
        control=[point(0,0),point(1,0),point(0,1)]
        check=point(1,1)
        spec=dict(controls=control,holdout=[check])
        matrix=np.array([[1,0],[0,1],[10,10]])
        maps.verify_fit(spec,matrix,0,0)
        for change in (dict(holdout=[]),dict(holdout=[control[0]]),dict(holdout=[check,check]),
                       dict(controls=[point(0,0),point(1,0),point(2,0)]),dict(holdout=[check|dict(pixel=[21,35])])):
            with self.assertRaises(ValueError):
                maps.verify_fit(spec|change,matrix,0,0)

    def test_sheet_layers_and_alternate(self):
        common.save("scenic.json",dict(director=True))
        rows=[]
        for name,year in (("north",1750),("local",1750),("alternate",1906)):
            p="assets/"+name+".png"
            Image.new("RGB",(40,30),(year%255,len(rows),0)).save(p)
            rows.append(field(p,"historical_map",year=year,version="v1",size=[40,30],source_ref=name))
        src,selected,other=rows
        selected.update(derivation="裁切",source_sha256=src["sha256"])
        common.save("assets/manifest.json",dict(assets=rows))
        sheet=dict(file=src["path"],reference="north",version="v1",size=[40,30],sha256=src["sha256"])
        for bad in (dict(sha256="a"*64),dict(size=[30,40]),dict(reference="other"),dict(version="v3"),dict(file=selected["path"])):
            with self.assertRaises(ValueError):
                maps.sheet_record(sheet|bad)
        for row in [selected,other]:
            spec=dict(file=row["path"])
            maps.historical(spec)
            meta=common.read("assets/history_bounds.json")
            scope=dict(sheet=sheet,catalog=row["source_ref"],covered=row is selected)
            h=dict(map_scope=scope,map_year=row["year"],map_version="v1")
            maps.history_source(spec,h,meta)
            with self.assertRaises(ValueError):
                maps.history_source(spec,h|dict(map_version="v2"),meta)
            with self.assertRaises(ValueError):
                maps.history_source(spec,h|dict(map_scope=scope|dict(covered=row is other)),meta)
            Image.new("RGB",(40,30),"blue").save(meta["files"][1])
            with self.assertRaises(ValueError):
                maps.history_source(spec,h,meta)

    def test_clean_video_keeps_station(self):
        from engine import assets
        src="assets/raw.mp4"
        dst="assets/clean.mp4"
        common.ff("-f","lavfi","-i","color=red:size=90x160:rate=30:duration=1","-c:v","libx264",src)
        item=dict(source=src,path=dst,source_sha256=common.digest(src),credit=dict(source="合成片"),
                  privacy_checked=True,license_checked=True,route="路1")
        with self.assertRaises(ValueError):
            assets.video(item)
        assets.video(item|dict(stop="点1"))
        entry=assets.registered(Path(dst))
        self.assertEqual((entry["route"],entry["stop"]),("路1","点1"))

    def test_missing_source_wrong_route_stop_and_pin(self):
        h=dict(period="今日",costume="无人",objects="石桥",structure="单孔",direction="北",evidence="现场踏查",facts=["F1"],route="路1",stop="点1")
        shots=[dict(id="A",kind="map",map="osm",history=h,start=0),dict(id="B",kind="video",file="b",history=h,start=1)]
        def bind(cfg):
            cues=[dict(id=s["id"],start=i,word=i,type="漫步",text="走",facts=["F1"],history=s["history"]) for i,s in enumerate(shots)]
            director.bind(cfg,dict(direction=cues,segments=[dict(text="走走")]),shots)
        common.save("assets/manifest.json",dict(assets=[dict(path="b",category="video")]))
        with self.assertRaises(ValueError):
            bind(dict(director=True))
        cfg=walk(shots)
        bind(cfg)
        for bad in (dict(director=True),dict(director=True,maps=dict(osm={})),dict(director=True,maps=dict(osm={"file":"assets/road.json"}))):
            with self.assertRaises(ValueError):
                bind(bad)
        for bad in (dict(route="路2"),dict(stop="点2")):
            for s in shots:s["history"]=h|bad
            with self.assertRaises(ValueError):
                bind(cfg)
        for s in shots:s["history"]=h
        path="assets/osm_bounds.json"
        meta=common.read(path)
        meta["pins"]["点1"]=[0,0]
        common.save(path,meta)
        with self.assertRaises(ValueError):
            bind(cfg)
        shots[0]["bounds_sha256"]=common.digest(path)
        with self.assertRaisesRegex(ValueError,"站位"):
            bind(cfg)


class Contract(unittest.TestCase):
    def setUp(self):
        x=old.Offline()
        self.addCleanup(x.doCleanups)
        x.setUp()
        self.x=x
        common.save("scenic.json",dict(slug=x.root.name))
        Image.new("RGB",(90,160),"red").save("frame.png")
        common.ff("-f","lavfi","-i","color=red:size=90x160:rate=30:duration=4","-c:v","libx264","raw.mp4")
        common.save("image.json",dict(project_id=x.scope["project"],status="ok",model="BELUGA_THINKING_MED",
                    images=[dict(media_name=x.frame,aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")]))
        h=dict(period="清",costume="骑装",objects="鞍具",structure="官道",direction="向北",facts=["F-01"],evidence="留档图一")
        self.frame=dict(scope=x.scope,shot="S",media_id=x.frame,history=h,commercial=True,generation_allowed=True,
                   path="frame.png",sha256=common.digest("frame.png"),evidence="image.json",evidence_sha256=common.digest("image.json"))
        self.job=dict(x.job,id="V",shot="S",history=h,resolution="720p")
        self.plan=dict(x.scope,account_cap=12,budget=12,limit=1,frames=[self.frame],jobs=[self.job])
        common.save("reply.json",dict(x.reply,project_id=x.scope["project"],request=dict(x.reply["request"],initial_frame=x.frame),
                                     extra="仅在节点可见"))
        self.quote()
        self.enterContext(patch.dict(node.ACCOUNT_READERS,{"0.120.0":x.reader}))
        self.approve=self.enterContext(patch.object(client,"approval"))
        self.net=self.enterContext(patch.object(client,"transport",side_effect=self.send))

    def quote(self,**kwargs):
        quotation(self.x.scope,self.job,self.frame,**kwargs)

    def send(self,p):
        return node.video(dict(p,root=str(self.x.root)))

    def run_job(self,action="video"):
        return client.execute(self.plan,"V",action)

    def state(self):
        with sqlite3.connect("assets/flow/videos.sqlite") as db:
            return db.execute("select state from videos").fetchone()[0]

    def test_unsupported_raw_duplicate_missing(self):
        for alter in (lambda _:"隔离原报价",lambda s:s.replace('"credits": 12','"credits": 23,"credits": 12'),
                      lambda s:s.replace('"slug":','"slug":"other","slug":'),lambda s:'{}'):
            self.quote(alter=alter)
            with self.assertRaises(ValueError):
                self.run_job()
        for name in common.read("reviews/flow-quote-V.json"):
            self.quote()
            q=common.read("reviews/flow-quote-V.json")
            del q[name]
            common.save("reviews/flow-quote-V.json",q)
            with self.assertRaises(ValueError):
                self.run_job()
        self.quote()
        Path("quote").write_text("替换")
        with self.assertRaises(ValueError):
            self.run_job()
        self.net.assert_not_called()

    def test_quote_body_all_fields(self):
        bad=dict(reference="another",credits=22,unit="USD",job_id="W",shot="A",mode="t2i",model="veo-lite",
                 count=True,duration=6,resolution="360p",frame_id=self.x.reply["media_id"],prompt_sha256="a"*64,
                 frame_sha256="b"*64,origin_sha256="d"*64,expires_at=time.time()+400,schema="other")
        for name,value in bad.items():
            for change in (dict(changes={name:value}),dict(remove=[name])):
                self.quote(**change)
                with self.assertRaises(ValueError,msg=name):
                    self.run_job()
        for name in self.x.scope:
            self.quote(changes=dict(scope=self.x.scope|{name:"other"}))
            with self.assertRaises(ValueError):
                self.run_job()
        for delta in (-600,40):
            self.quote(changes=dict(issued_at=time.time()+delta,expires_at=time.time()+delta+60))
            with self.assertRaises(ValueError):
                self.run_job()
        self.net.assert_not_called()

    def test_preflight_never_sent(self):
        self.net.side_effect=client.NotSent("本机未发出")
        with self.assertRaises(client.NotSent):
            self.run_job()
        self.assertEqual(self.state(),"not_sent")
        self.assertFalse(Path("sent").exists())
        self.net.side_effect=self.send
        self.quote()
        self.assertEqual(self.run_job()["state"],"done")

    def test_unknown_does_not_resend(self):
        self.net.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):
            self.run_job()
        self.assertEqual(self.state(),"unknown")
        self.net.side_effect=self.send
        for action in ("video","recover"):
            with self.assertRaises(ValueError):
                self.run_job(action)
        self.assertFalse(Path("sent").exists())

    def test_accepted_lost_transport_recover_missing_and_sanitize(self):
        def lose(p):
            doc=self.send(p)
            self.assertNotIn("仅在节点可见",json.dumps(doc,ensure_ascii=False))
            raise TimeoutError
        self.net.side_effect=lose
        with self.assertRaises(TimeoutError):
            self.run_job()
        self.assertEqual(self.state(),"unknown")
        self.net.side_effect=lambda p:self.send(p)|dict(debug="意外输出")
        with self.assertRaises(ValueError):
            self.run_job()
        doc=self.run_job("recover")
        self.assertEqual(self.state(),"done")
        self.assertNotIn("debug",doc)
        self.assertNotIn("media",doc)
        Path(doc["path"]).rename("saved.mp4")
        with self.assertRaises(ValueError):
            self.run_job("reuse")
        self.assertEqual(self.run_job("recover"),doc)
        self.assertEqual(self.run_job("reuse"),doc)
        Path(doc["path"]).rename("saved2.mp4")
        next(Path("flow-accounts").glob("*/*.mp4")).rename("node.mp4")
        with self.assertRaises(ValueError):
            self.run_job("recover")
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)

    def test_unverified_no_request_fallback(self):
        common.save("reply.json",self.x.reply)
        for action in ["video","recover","video","reuse"]:
            with self.assertRaises(ValueError):
                self.run_job(action)
        self.assertEqual(self.state(),"unverified")
        with sqlite3.connect("assets/flow/videos.sqlite") as db:
            self.assertEqual(json.loads(db.execute("select receipt from videos").fetchone()[0])["server"],{})
        self.assertFalse(Path("assets/flow/V.mp4").exists())
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)

    def test_missing_origin_and_budget(self):
        self.approve.side_effect=ValueError("缺少批准")
        with self.assertRaises(ValueError):
            self.run_job()
        self.approve.side_effect=None
        Path("image.json").rename("detached.json")
        with self.assertRaises((OSError,ValueError)):
            self.run_job()
        self.net.assert_not_called()


class Preflight(unittest.TestCase):
    def setUp(self):
        x=old.Offline()
        self.addCleanup(x.doCleanups)
        x.setUp()
        self.x=x

    def test_local_transport_preflight_and_timeout(self):
        data={k:v for k,v in self.x.data.items() if k!="root"}
        cfg=dict(REMOTE_COMPUTE_SSH="studio@node",REMOTE_COMPUTE_WORK_ROOT="/tmp/abc",REMOTE_PYTHON_BIN="/usr/bin/python3")
        with patch.dict(node.ACCOUNT_READERS,{"0.120.0":self.x.reader}),patch.object(client,"env",return_value=cfg),patch.object(client.subprocess,"run") as run:
            with self.assertRaises(client.NotSent):
                client.transport(data|dict(frame="禁止传图"))
            run.assert_not_called()
            run.return_value.returncode=1
            run.return_value.stderr=b"private"
            with self.assertRaisesRegex(ValueError,"不得重发") as err:
                client.transport(data)
            self.assertNotIsInstance(err.exception,client.NotSent)
            self.assertNotIn("private",str(err.exception))

    def test_duplicate_decision_or_conflicting_original(self):
        common.save("scenic.json",dict(slug="abc"))
        common.save("reviews/flow-budget-user.json",{})
        p=Path("reviews/flow-budget-user.json")
        p.write_text('{"role":"independent","role":"user"}')
        with self.assertRaisesRegex(ValueError,"唯一"):
            client.approval("flow-budget",{},("user",))
        ref="negative001"
        sig=common.key(["abc","flow-budget",{}])
        path=p.with_suffix(".md")
        path.write_text("不批准本计划\n"+ref+" user APPROVED flow-budget "+sig)
        common.save(str(p),dict(role="user",scope="flow-budget",decision="APPROVED",reference=ref,signature=sig,sha256=common.digest(path)))
        with self.assertRaisesRegex(ValueError,"原始决定"):
            client.approval("flow-budget",{},("user",))
        path.write_text("变更原文")
        with self.assertRaisesRegex(ValueError,"原文缺失或被替换"):
            client.approval("flow-budget",{},("user",))

    def test_identified_cannot_retry_without_media(self):
        x=self.x
        def missing(cmd):
            response=node.cli(cmd)
            if cmd[1]=="video":
                Path(cmd[cmd.index("--out-file")+1]).rename("detached.mp4")
            return response
        with self.assertRaises(ValueError):
            node.video(x.data,missing,x.reader)
        with sqlite3.connect(next(Path("flow-accounts").glob("*/cli.sqlite"))) as db:
            self.assertEqual(db.execute("select status,media from clips").fetchone(),("identified",x.reply["media_id"]))
        for recover in (True,False):
            with self.assertRaises(ValueError):
                node.video(x.data|dict(recover=recover),reader=x.reader)
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)

    def test_received_recovery_exact_id_and_digest(self):
        x=self.x
        common.save("reply.json",dict(x.reply,project_id=x.scope["project"],request=dict(x.reply["request"],initial_frame=x.frame)))
        def interrupt(cmd):
            if cmd[1]=="credits" and Path("sent").exists():
                raise TimeoutError
            return node.cli(cmd)
        with self.assertRaises(TimeoutError):
            node.video(x.data,interrupt,x.reader)
        p=next(Path("flow-accounts").glob("*/*.mp4"))
        raw=p.read_bytes()
        p.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            node.video(x.data|dict(recover=True),reader=x.reader)
        p.write_bytes(raw)
        result=node.video(x.data|dict(recover=True),reader=x.reader)
        self.assertEqual(result["state"],"done")
        self.assertEqual(result["media_id"],x.reply["media_id"])
        self.assertEqual(result["sha256"],common.digest(p))
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)
