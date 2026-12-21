import base64
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import director,flow,flow_node,proof,pathcheck,common,v23render,v23plan,v23master


class Isolated(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)


class Direction(Isolated):
    def test_matching(self):
        self.assertEqual([director.classify(t) for t in ["旧址位于","康熙归来","档案照","拆闸楼","如今","沿着步道"]],list(director.KINDS))

    def test_marks(self):
        text="【首屏 0–3s】\n## 口播正文\n### 1 说明\n车马出城，东拐。\n## 编导自检附录"
        rows=director.propose("车马出城，东拐。")
        for r in rows:
            r["facts"]=["F1"]
        target=Path("source.md")
        target.write_text(director.mark(text,rows))
        script=dict(source_script=str(target),source_sha256=common.digest(target),direction=rows,segments=[dict(display_text="车马出城，东拐。")])
        director.freeze(script)
        self.assertEqual(director.TAG.sub("",target.read_text()),text)
        script["segments"][0]["subtitle_lines"]=["【画面 1】"]
        with self.assertRaises(ValueError):
            director.freeze(script)
        target.write_text(text)
        with self.assertRaises(ValueError):
            director.freeze(script)

    def test_wordcuts(self):
        rows=director.propose("出门，东拐。")
        seg=dict(id="seg_01",paragraph=1,text="出门，东拐。",duration=3,start=2,check="check.json")
        items=[dict(text=s,start_time=t,end_time=t+.3) for s,t in zip("出门东拐",[.1,.5,1.6,2.3])]
        common.save("tts/check.json",dict(items=items))
        self.assertEqual([x["start"] for x in director.timeline(rows,[seg],{})],[60,108])
        items[1]["start_time"]=.05
        common.save("tts/check.json",dict(items=items))
        with self.assertRaises(ValueError):
            director.timeline(rows,[seg],{})

    def test_wrong_shot(self):
        cue=dict(text="旧址",start=0,word=1,id="A",type="定位",facts=["F1"])
        tts=dict(direction=[cue],segments=[cue])
        for s in [[],[dict(id="A",kind="photo",start=0)],[dict(id="B",kind="map",start=0)],[dict(id="A",kind="map",start=3)]]:
            with self.assertRaises(ValueError):
                director.bind({},tts,s)

    def test_history(self):
        cue=dict(text="亲征",start=0,word=1,id="A",type="事件",facts=["F1"])
        h=dict(facts=["F1"],costume="清装",objects="弓",evidence="档案",structure="单闸",period="康熙",direction="北")
        identity=dict(shot="A",history=common.key(h),sha256="s")
        s=dict(id="A",kind="video",start=0,history=h,caption="AI绢本示意",file="a",flow_identity=identity)
        common.save("assets/manifest.json",dict(assets=[dict(path="a",flow_identity=identity,source_sha256="s")]))
        tts=dict(direction=[cue],segments=[cue])
        director.bind({},tts,[s])
        for bad in [dict(caption="实拍"),dict(history=dict(h,direction="南")),dict(history=dict(h,objects="待核")),dict(flow_identity=dict(identity,shot="B"))]:
            with self.assertRaises(ValueError):
                director.bind({},tts,[s|bad])

    def test_path(self):
        data=runpy.run_path(str(ROOT/"examples/district.py"))
        validate=lambda shot:pathcheck.validate(data,shot)
        shot=data["motion"]
        validate(shot)
        for i,k,value in [(2,1,1),(2,3,.5),(7,2,41),(9,2,38)]:
            bad=copy.deepcopy(shot)
            bad["traffic"]["path"][i][k]=value
            with self.assertRaises(ValueError):
                validate(bad)
        with self.assertRaises(ValueError):
            validate(dict(shot,year=2020))

    def test_native_frames(self):
        r=v23render.Renderer.__new__(v23render.Renderer)
        sha={}
        for i,c in enumerate(("red","blue"),1):
            path=Path(f"seq/{i:05}.png")
            path.parent.mkdir(exist_ok=True)
            Image.new("RGB",(18,18),c).save(path)
            sha[str(i)]=common.digest(path)
        s=dict(kind="sequence",id="1",start=0,end=2,count=2,folder="seq",hashes=sha)
        self.assertEqual(r.panel(s,1,(18,18))[0].getpixel((4,4)),(0,0,255))
        self.assertEqual(r.panel(s,0,(18,18))[0].getpixel((4,4)),(255,0,0))
        sha["2"]="0"
        with self.assertRaises(ValueError):
            r.panel(s,1,(18,18))

    def test_wrong_frame(self):
        x=proof.signature(Image.new("RGB",(1080,1920),"white"))
        self.assertEqual(proof.difference(x,x),0)
        with self.assertRaises(ValueError):
            proof.difference(x,np.zeros_like(x))


class Budget(Isolated):
    def setUp(self):
        super().setUp()
        self.still=dict(id="I",shot="A",prompt="清宫绢本",model="nano-3",mode="t2i",quote=0,history={"period":"康熙"})
        self.video=dict(self.still,id="V",prompt="向北",model="omni-1.2",mode="i2v",quote=12,duration=4)
        self.plan=dict(slug="sample",profile="sample",project="a"*36,version="0.120.0",budget=12,limit=2,jobs=[self.still,self.video])
        self.calls=[]
        self.mock=patch.object(flow,"remote",side_effect=self.stub)
        self.remote=self.mock.start()
        self.addCleanup(self.mock.stop)
        self.check=patch.object(flow,"approval")
        self.approval=self.check.start()
        self.addCleanup(self.check.stop)
        self.quote(self.still)

    def quote(self,j,frame=None,age=0):
        identity=common.key(["sample","a"*36,j,frame])
        common.save("reviews/flow-quote-"+j["id"]+".json",dict(identity=identity,credits=j["quote"],at=time.time()-age,reference="替身核价"))

    def stub(self,data):
        self.calls.append(data)
        buf=io.BytesIO()
        Image.new("RGB",(90,160),"red").save(buf,"PNG")
        content=buf.getvalue()
        return dict(identity=data["identity"],before=12,after=12-data["job"]["quote"],media=base64.b64encode(content).decode(),sha256=hashlib.sha256(content).hexdigest())

    def test_scope(self):
        for change in [dict(budget=11),dict(limit=1),dict(version="0.117.0"),dict(jobs=[self.video]),dict(jobs=[self.still,self.still]),dict(jobs=[dict(self.still,quote=1)]),dict(jobs=[dict(self.still,model="other")])]:
            with self.assertRaises(ValueError):
                flow.validate(self.plan|change)

    def test_approval_and_quote(self):
        self.quote(self.still,age=400)
        with self.assertRaises(ValueError):
            flow.execute(self.plan,"I","submit")
        self.approval.side_effect=ValueError()
        with self.assertRaises(ValueError):
            flow.execute(self.plan,"I","submit")
        self.remote.assert_not_called()

    def test_dedup_frame_and_group(self):
        receipt=flow.execute(self.plan,"I","submit")
        flow.execute(self.plan,"I","submit")
        self.assertEqual(self.remote.call_count,1)
        self.quote(self.video,receipt)
        with patch.object(flow,"verify_media"):
            flow.execute(self.plan,"V","submit")
        self.assertEqual(self.calls[-1]["frame_sha256"],receipt["sha256"])
        self.assertEqual([x.args[0] for x in self.approval.call_args_list][-2:],["flow-first","flow-group"])
        Path(receipt["path"]).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            flow.execute(self.plan,"V","reuse")
        self.assertEqual(self.remote.call_count,2)

    def test_pending_and_recovery(self):
        self.remote.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):
            flow.execute(self.plan,"I","submit")
        self.remote.side_effect=self.stub
        for ident in ("I","V"):
            with self.assertRaises(ValueError):
                flow.execute(self.plan,ident,"submit")
        flow.execute(self.plan,"I","audit")
        self.assertTrue(self.calls[0]["recover"])

    def test_unexpected_charge(self):
        self.remote.side_effect=lambda data:self.stub(data)|dict(after=11)
        with self.assertRaises(ValueError):
            flow.execute(self.plan,"I","submit")
        with self.assertRaises(ValueError):
            flow.execute(self.plan,"I","submit")
        self.assertEqual(self.remote.call_count,1)

    def test_command(self):
        cmd=flow_node.command(self.video,"p","s","out","approved.png")
        self.assertEqual(cmd[cmd.index("--max-credits")+1],"12")
        self.assertEqual(cmd[cmd.index("--initial-frame")+1],"approved.png")
        self.assertNotIn("--no-max-credits",cmd)
        with patch.object(flow_node,"invoke",return_value={"email":"省略"}):
            with self.assertRaises(ValueError):
                flow_node.balance("p")


class Chain(Isolated):
    def test_legacy_dispute(self):
        row=dict(shot="A",period="清",direction="北",facts="F",model="omni",frame="i",sha256="v",source="原件",rights=True,approved=True,dispute=False)
        flow.legacy(row,row)
        for change in [dict(direction="南"),dict(dispute=True),dict(rights=False),dict(frame="other"),dict(sha256="other")]:
            with self.assertRaises(ValueError):
                flow.legacy(row,row|change)

    def test_map_source(self):
        Path("assets").mkdir()
        Path("assets/map").write_bytes(b"map")
        sha=common.digest("assets/map")
        common.save("assets/history_bounds.json",dict(source=sha))
        cfg=dict(beijing_covered=True,maps=dict(history=dict(file="assets/map")))
        cue=dict(text="旧址",start=0,word=1,id="A",type="定位",facts=["F1"])
        tts=dict(direction=[cue],segments=[cue])
        h=dict(facts=["F1"],costume="无人",objects="无",evidence="馆藏",structure="单闸",period="清",direction="北",coverage="城内",map_year=1750,map_sha256=sha)
        s=dict(id="A",kind="map",map="history",start=0,caption="1750乾隆京城全图",history=h)
        director.bind(cfg,tts,[s])
        for change in [dict(caption="乾隆京城全图"),dict(history=dict(h,map_year=1800)),dict(history=dict(h,map_sha256="other"))]:
            with self.assertRaises(ValueError):
                director.bind(cfg,tts,[s|change])

    def test_image_response(self):
        out=Path("image.png")
        Image.new("RGB",(9,16)).save(out)
        result=dict(status="ok",model="BELUGA_THINKING_MED",project_id="p",images=[dict(local_path=str(out),aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")])
        flow_node.response(dict(mode="t2i"),result,out,"p")
        for change in [dict(model="other"),dict(project_id="other"),dict(images=[])]:
            with self.assertRaises(ValueError):
                flow_node.response(dict(mode="t2i"),result|change,out,"p")

    def test_missing_evidence(self):
        common.save("spec.json",dict(shots=[dict(start=0,end=4,id="A")]))
        common.save("actual.json",dict(count=4,video="v",frames=[]))
        chunk=dict(start=0,end=4,spec="spec.json",actual=common.record("actual.json"),output=dict(sha256="v"))
        with self.assertRaises(ValueError):
            proof.confirm(chunk)
