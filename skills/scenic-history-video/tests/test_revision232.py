"""只允许本地合成媒体和命令行替身。"""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import flow_node as node,flow,flow_video as client,common,pathcheck,proof

STUB="""import json,sys,shutil
from pathlib import Path
a=sys.argv[1:]
with open("cli.txt","a") as f:
    f.write(json.dumps(a)+"\\n")
def param(name):
    return a[a.index(name)+1]
if a==["--version"]:
    print("gflow, version 0.120.0")
elif a[:2]==["credits","user"]:
    print(json.dumps(dict(synthetic=True,profile=param("--profile"),left=8 if Path("sent").exists() else 20)))
elif a[:2]==["video","i2v"]:
    Path("sent").touch()
    out=param("--out-file")
    shutil.copy("raw.mp4",out)
    result=json.load(open("reply.json"))
    result.update(local_path=out)
    print(json.dumps(result))
else:
    raise SystemExit(1)
"""


class Passages(unittest.TestCase):
    def test_two_complete_passages(self):
        d=runpy.run_path(str(ROOT/"examples/district.py"))
        for name in ("south_run","east_run"):
            pathcheck.validate(d,d[name])
        route=d["motion"]
        with self.assertRaisesRegex(ValueError,"完整"):
            pathcheck.validate(d,dict(route,traffic=dict(route["traffic"],passages=["south"])))

    def test_touch_reverse_cut_and_short(self):
        gate=dict(id="gate",kind="gate",at=[0,0,0],size=[20,8,10],arches=[[0,10,5]])
        def validate(ys,cuts=(),direction=1):
            frames=[1]
            for a,b in zip(ys,ys[1:]):
                frames.append(frames[-1]+(1 if frames[-1]+1 in cuts else int(abs(b-a)*30)))
            traffic=dict(years=[1439,1439],deck=0,path=[[f,0,y,0] for f,y in zip(frames,ys)],directions=[[0,2,direction]],cuts=list(cuts),passages=["gate"])
            pathcheck.validate(dict(parts=[gate]),dict(traffic=traffic,frames=frames[-1],year=1439,views=[[x] for x in cuts]))
        validate([-10,8])
        validate([10,-8],direction=-1)
        for route in ([-9,-8.5],[-10,5.4],[-10,4,-2,8],[-10,0,-9],[-8,10]):
            with self.assertRaisesRegex(ValueError,"完整"):
                validate(route)
        with self.assertRaises(ValueError):
            validate([-10,0,1,10],[302])
        with self.assertRaises(ValueError):
            validate([-10,10],direction=-1)

    def test_holdout(self):
        g=dict(ties=[[0,0,0,0],[5,0,5,0],[0,5,0,-5]],MPP=1,X0_PX=0,Y_WALL_PX=0,Y_WALL_WORLD=0,width=20,height=20)
        pathcheck.registration(dict(g,holdout=[[12,13,12,-13]]))
        for point in [[0,0,0,0],[12,13,12,-14.001]]:
            with self.assertRaises(ValueError):
                pathcheck.registration(dict(g,holdout=[point]))


class Offline(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(tmp.name)
        Path("abc").mkdir()
        os.chdir("abc")
        self.root=Path.cwd()
        binary=self.root/"stub"
        binary.write_text("#!"+sys.executable+"\n"+STUB)
        binary.chmod(0o700)
        self.enterContext(patch.object(node,"BIN",str(binary)))
        self.scope=dict(slug=self.root.name,project="aaaaaaaa-1111-1111-a111-aaaaaaaaaaaa",account="a"*64,profile="selected",version="0.120.0")
        self.job=dict(model="omni-1.2",duration=4,quote=12,mode="i2v",prompt="离线回放")
        self.frame="bbbbbbbb-2222-2222-b222-bbbbbbbbbbbb"
        self.reply=dict(status="ok",command="video i2v",succeeded=True,generation_status="MEDIA_GENERATION_STATUS_SUCCESSFUL",
                        media_id="cccccccc-3333-3333-c333-cccccccccccc",retried=False,quoted_credits=12,
                        request=dict(model="omni_1_2_flash",aspect="portrait",resolution="720p",mode="i2v",duration=4,count=1))
        common.save("reply.json",self.reply)
        Path("raw.mp4").write_bytes(b"isolated")
        self.data=dict(self.scope,root=str(self.root),shot="S",identity="c"*64,job=self.job,frame_id=self.frame,
                       frame_sha256="b"*64,cap=12,budget=12,limit=1,recover=False,expires=time.time()+60)

    def reader(self,value):
        self.assertTrue(value["synthetic"])
        return self.scope["account"],value["profile"],value["left"]

    def test_closed_before_command(self):
        for action in ("video","image","recover"):
            with self.assertRaisesRegex(ValueError,"生产关闭"):
                flow.main(argparse.Namespace(action=action,shot="S"))
        self.assertFalse(Path("cli.txt").exists())

    def test_account_and_expiry(self):
        for change in [dict(account="d"*64),dict(expires=1),dict(budget=11),dict(cap=0),dict(limit=0),
                       dict(job=dict(self.job,model="veo-lite",duration=5))]:
            with self.assertRaises(ValueError):
                node.video(self.data|change,reader=self.reader)
        self.assertFalse(Path("sent").exists())

    def test_unknown_frozen(self):
        def timeout(cmd):
            if cmd[1]=="video":
                raise TimeoutError
            return node.cli(cmd)
        with self.assertRaises(TimeoutError):
            node.video(self.data,timeout,self.reader)
        for change in ({},dict(recover=True),dict(slug="other",identity="e"*64)):
            with self.assertRaises(ValueError):
                node.video(self.data|change,reader=self.reader)
        self.assertFalse(Path("sent").exists())

    def test_after_balance_recovery(self):
        def fail(cmd):
            if cmd[1]=="credits" and Path("sent").exists():
                raise TimeoutError
            return node.cli(cmd)
        with self.assertRaises(TimeoutError):
            node.video(self.data,fail,self.reader)
        result=node.video(self.data|dict(recover=True),reader=self.reader)
        self.assertEqual(result["media_id"],self.reply["media_id"])
        self.assertEqual(result,node.video(self.data|dict(recover=True),reader=self.reader))
        self.assertEqual(Path("cli.txt").read_text().count('"i2v"'),1)
        with self.assertRaises(ValueError):
            node.video(self.data|dict(project="dddddddd-4444-4444-d444-dddddddddddd",identity="e"*64),reader=self.reader)

    def test_wrong_origin(self):
        common.save("reply.json",dict(self.reply,request=dict(self.reply["request"],initial_frame="other")))
        with self.assertRaises(ValueError):
            node.video(self.data,reader=self.reader)
        with self.assertRaises(ValueError):
            node.video(self.data|dict(recover=True),reader=self.reader)

    def test_ssh_whitelist(self):
        values=dict(REMOTE_COMPUTE_SSH="studio@node",REMOTE_COMPUTE_WORK_ROOT="/tmp/unit",REMOTE_PYTHON_BIN="/usr/bin/python3")
        data={k:v for k,v in self.data.items() if k!="root"}
        with patch.dict(node.ACCOUNT_READERS,{"0.120.0":self.reader}),patch.object(client,"env",return_value=values),patch.object(client.subprocess,"run") as send:
            send.return_value.returncode=0
            send.return_value.stdout=b"{}"
            client.transport(data)
            cmd=send.call_args.args[0]
            self.assertEqual(cmd[:4],["ssh","-oBatchMode=yes","-oConnectTimeout=6","studio@node"])
            self.assertNotIn(data["job"]["prompt"],cmd[-1])
            self.assertNotIn("frame",json.loads(send.call_args.kwargs["input"]))
            with self.assertRaises(ValueError):
                client.transport(data|dict(frame="unused"))
            self.assertEqual(send.call_count,1)

    def test_veo(self):
        job=dict(self.job,model="veo-lite",duration=6)
        common.save("reply.json",dict(self.reply,request=dict(self.reply["request"],model="veo_3_1_lite",resolution=None,duration=6)))
        node.video(self.data|dict(job=job),reader=self.reader)
        cmd=json.loads(Path("cli.txt").read_text().splitlines()[2])
        self.assertEqual(cmd[cmd.index("--duration")+1],"6")
        self.assertNotIn("--resolution",cmd)

    def test_approved_image_and_output(self):
        common.save("scenic.json",dict(slug=self.root.name))
        Image.new("RGB",(90,160),"red").save("frame.png")
        common.ff("-f","lavfi","-i","color=red:size=90x160:rate=30:duration=4","-c:v","libx264","raw.mp4")
        common.save("image.json",dict(project_id=self.scope["project"],status="ok",model="BELUGA_THINKING_MED",
                    images=[dict(media_name=self.frame,aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")]))
        history=dict(period="清",costume="骑装",objects="鞍具",structure="官道",direction="向北",facts=["F-01"],evidence="留档图一")
        frame=dict(scope=self.scope,shot="S",media_id=self.frame,history=history,commercial=True,generation_allowed=True,
                   path="frame.png",sha256=common.digest("frame.png"),evidence="image.json",evidence_sha256=common.digest("image.json"))
        from inputs233 import quotation
        job=dict(self.job,id="V",shot="S",history=history,resolution="720p")
        quotation(self.scope,job,frame)
        common.save("reply.json",dict(self.reply,project_id=self.scope["project"],
                    request=dict(self.reply["request"],initial_frame=self.frame)))
        plan=dict(self.scope,account_cap=12,budget=12,limit=1,frames=[frame],jobs=[job])
        with patch.dict(node.ACCOUNT_READERS,{"0.120.0":self.reader}),patch.object(client,"approval"),patch.object(client,"transport",side_effect=lambda p:node.video(dict(p,root=str(self.root)))) as net:
            result=client.execute(plan,"V","video")
            self.assertEqual(result,client.execute(plan,"V","reuse"))
            self.assertEqual(result["sha256"],common.digest("raw.mp4"))
            cmd=json.loads(Path("cli.txt").read_text().splitlines()[2])
            for k,v in {"--initial-frame":self.frame,"--max-credits":"12","--count":"1","--duration":"4","--resolution":"720p","--profile":"selected","--project":self.scope["project"]}.items():
                self.assertEqual(cmd[cmd.index(k)+1],v)
            for change in (dict(media_id="other"),dict(commercial=False),dict(sha256="d"*64)):
                with self.assertRaises(ValueError):
                    client.execute(plan|dict(frames=[frame|change]),"V","reuse")
            self.assertEqual(net.call_count,1)
