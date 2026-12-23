"""隔离在临时片目录，替身只接受实际版本的命令格式。"""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from engine import common,flow,flow_node as node,flow_video as client


class Native(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir,Path.cwd())
        self.root=Path(tmp.name).resolve()
        (self.root/"sample").mkdir()
        os.chdir(self.root/"sample")
        common.save("scenic.json",dict(slug="sample",purpose="validation"))
        history=dict(period="虚构",costume="无人",objects="石阶",structure="亭子",direction="向南",evidence="自拟",facts=["F1"])
        i=dict(id="I",shot="S",prompt="亭子",count=1,mode="t2i",model="nano-3",quote=0,history=history)
        v=dict(i,id="V",prompt="慢推",mode="i2v",model="omni-1.2",quote=10,duration=3,resolution="720p")
        self.email="person@example.org"
        self.plan=dict(slug="sample",project="bbbbbbbb-1111-2222-3333-444444444444",account=node.fingerprint(self.email),
                       profile=node.fingerprint("local"),version=node.LIVE,purpose="validation",account_cap=10,budget=10,limit=2,jobs=[i,v])
        self.sent=[]
        self.rows={}
        self.left=50
        self.quote=8
        self.fail=""
        self.net=self.enterContext(patch.object(client,"transport",side_effect=lambda d:node.native(dict(d,root=str(self.root)),self.cli)))
        common.save("research/flow.json",self.plan)
        Image.new("RGB",(180,320),"black").save("input.png")

    def approve(self,scope,data,roles=("user",)):
        for role in roles:
            signature=common.key(["sample",scope,data])
            decision="APPROVED" if role=="user" else "PASS"
            ref="synthetic-"+role
            path=Path("reviews",scope+"-"+role+".md")
            path.parent.mkdir(exist_ok=True)
            path.write_text(f"{decision}\n{ref} {role} {decision} {scope} {signature}")
            common.save(path.with_suffix(".json"),dict(scope=scope,role=role,decision=decision,reference=ref,
                                                      signature=signature,sha256=common.digest(path)))

    def run_entry(self,action,shot):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            flow.main(argparse.Namespace(action=action,shot=shot))
        return json.loads(out.getvalue())

    def cli(self,args):
        p=self.plan["project"]
        if args[1]=="--version":
            return "gflow, version "+node.LIVE
        if args[1:3]==["auth","list"]:
            return json.dumps([dict(name="local",google_account=self.email,cookies_present=True)])
        if args[1:3]==["auth","status"]:
            return "Flow session verified as "+self.email+"."
        if args[1]=="project":
            return json.dumps(dict(status="ok",project=dict(profile="local",flow_project_id=p)))
        if args[1]=="credits":
            if self.sent and self.fail=="after":
                raise TimeoutError
            return json.dumps(dict(status="ok",profile="local",email=self.email,authenticated=True,credits=self.left))
        if args[1]=="data":
            row=self.rows[args[3]]
            return json.dumps(dict(row,project_id="wrong") if self.fail=="catalog" else row)
        self.sent.append(args[1])
        if self.fail=="refused":
            raise node.Refused("direct_command")
        if self.fail=="timeout":
            raise TimeoutError
        dest=args[args.index("--out-file")+1]
        self.assertEqual(args[args.index("--count")+1],"1")
        self.assertEqual(args[args.index("--project")+1],p)
        raw=dict(status="ok",command=" ".join(args[1:3]),retried=False)
        if args[1]=="image":
            self.assertEqual(args[args.index("--provider")+1],"flow")
            media="aaaaaaaa-1111-2222-3333-444444444444"
            if self.fail=="jpeg":
                dest=str(Path(dest).with_suffix(".jpg"))
                Image.new("RGB",(180,320),"black").save(dest)
            else:
                shutil.copy("input.png",dest)
            raw.update(project_id=p,count=1,model="BELUGA_THINKING_MED",images=[
                dict(local_path=dest,media_name=media,aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")])
        else:
            self.assertEqual(args[args.index("--initial-frame")+1],self.rows["images"]["media_id"])
            self.assertEqual(args[args.index("--max-credits")+1],"10")
            self.assertNotIn("--no-max-credits",args)
            media="cccccccc-1111-2222-3333-444444444444"
            common.ff("-f","lavfi","-i","color=black:s=720x1280:r=5:d=3","-c:v","libx264",dest)
            self.left-=8
            raw.update(media_id=media,local_path=dest,succeeded=True,generation_status="MEDIA_GENERATION_STATUS_SUCCESSFUL",
                       quoted_credits=self.quote,request=dict(mode="i2v",model="omni_1_2_flash",aspect="portrait",count=1,duration=3,resolution="720p"))
        self.rows[args[1]+"s"]=dict(profile="local",media_id=media,project_id=p,local_path=dest)
        return json.dumps(raw)

    def image(self):
        self.approve("flow-budget",self.plan)
        receipt=self.run_entry("image","I")
        common.save("reviews/flow-inspection.json",dict(plan=common.key(self.plan),image=common.key(receipt),decision="PASS"))
        return receipt

    def test_chain_and_recovery(self):
        i=self.image()
        v=self.run_entry("video","V")
        self.assertEqual(v["frame_id"],i["media_id"])
        self.assertNotIn("initial_frame",v["server"])
        self.assertNotIn("project_id",v["server"])
        self.assertEqual((v["spent"],v["max_credits"]),(8,10))
        Path(v["path"]).rename("kept.mp4")
        self.assertEqual(self.run_entry("recover","V"),v)
        self.assertEqual(v,self.run_entry("video","V"))
        with self.assertRaises(ValueError):
            self.run_entry("reuse","V")
        self.assertEqual(self.sent,["image","video"])

    def test_no_approval_or_inspection(self):
        with self.assertRaises(ValueError):
            self.run_entry("image","I")
        self.net.assert_not_called()
        self.image()
        common.save("reviews/flow-inspection.json",{})
        with self.assertRaises(ValueError):
            self.run_entry("video","V")
        self.assertEqual(self.sent,["image"])

    def test_production_approvals(self):
        self.plan.update(purpose="production",commercial=True,generation_allowed=True)
        common.save("scenic.json",dict(slug="sample"))
        common.save("research/flow.json",self.plan)
        i=self.image()
        for scope,data in (("flow-first",i),("flow-group",[i])):
            with self.assertRaises(ValueError):
                self.run_entry("video","V")
            self.approve(scope,data,("independent","user"))
        v=self.run_entry("video","V")
        with self.assertRaises(ValueError):
            self.run_entry("reuse","V")
        self.approve("flow-use-V",v,("independent","user"))
        self.assertEqual(self.run_entry("reuse","V"),v)
        flow.verify_release(dict(flow_identity=common.read("assets/flow/V.identity.json"),id="S",kind="video",history=self.plan["jobs"][1]["history"]))

    def test_unknown(self):
        self.fail="timeout"
        self.approve("flow-budget",self.plan)
        with self.assertRaises(TimeoutError):
            self.run_entry("image","I")
        for action in ("recover","image"):
            with self.assertRaises(ValueError):
                self.run_entry(action,"I")
        self.assertEqual(self.sent,["image"])

    def test_balance_recovery(self):
        self.fail="after"
        self.approve("flow-budget",self.plan)
        with self.assertRaises(TimeoutError):
            self.run_entry("image","I")
        self.fail=""
        self.assertEqual(self.run_entry("recover","I")["spent"],0)
        self.assertEqual(self.sent,["image"])

    def test_profile_switch(self):
        self.approve("flow-budget",self.plan)
        self.email="other@example.org"
        with self.assertRaises(ValueError):
            self.run_entry("image","I")
        self.assertFalse(self.sent)

    def test_budget(self):
        self.image()
        self.left=9
        with self.assertRaises(ValueError):
            self.run_entry("video","V")
        self.assertEqual(self.sent,["image"])

    def test_wrong_project(self):
        self.image()
        self.fail="catalog"
        with self.assertRaises(ValueError):
            self.run_entry("video","V")
        self.assertEqual(self.sent,["image"])

    def test_unknown_quote(self):
        self.image()
        self.quote=None
        for action in ("video","recover","video"):
            with self.assertRaises(ValueError):
                self.run_entry(action,"V")
        self.assertEqual(self.sent,["image","video"])
        self.assertFalse(Path("assets/flow/V.mp4").exists())

    def test_corrected_jpeg(self):
        self.fail="jpeg"
        receipt=self.image()
        self.assertTrue(receipt["path"].endswith(".jpg"))
        self.assertEqual(self.run_entry("video","V")["frame"],receipt["sha256"])
        self.assertEqual(self.sent,["image","video"])

    def test_collision(self):
        self.approve("flow-budget",self.plan)
        Path("assets/flow").mkdir(parents=True)
        Path("assets/flow/I.jpg").write_text("foreign")
        with self.assertRaises(ValueError):
            self.run_entry("image","I")
        self.net.assert_not_called()

    def catalog_fixture(self):
        import sqlite3
        self.enterContext(patch.dict(os.environ,HOME=str(self.root)))
        dbfile=self.root/"Library/Application Support/gflow-cli/gflow.db"
        dbfile.parent.mkdir(parents=True)
        with sqlite3.connect(dbfile) as db:
            db.executescript("""
                CREATE TABLE assets(id,flow_media_id,flow_project_id,profile_name,kind);
                CREATE TABLE operations(id,profile_name,flow_project_id,prompt_hash,status,command,mode,model,aspect_ratio);
                CREATE TABLE operation_assets(asset_id,operation_id,role);
                CREATE TABLE local_files(asset_id,profile_name,path,superseded_at,sha256,bytes);
            """)
        return dbfile

    def test_identified_jpeg_recovery_then_video(self):
        import sqlite3
        self.catalog_fixture()
        self.fail="jpeg"
        self.approve("flow-budget",self.plan)
        with patch.object(node,"native_evidence",side_effect=ValueError),self.assertRaises(ValueError):
            self.run_entry("image","I")
        with self.assertRaises(ValueError):
            self.run_entry("recover","I")
        with sqlite3.connect(next(self.root.glob("flow-accounts/*/cli.sqlite"))) as db:
            db.execute("UPDATE clips SET receipt=NULL WHERE status='identified'")
        def evidence(path,*args):
            return common.digest(path),dict(model="BELUGA_THINKING_MED",aspect="IMAGE_ASPECT_RATIO_PORTRAIT")
        with patch.object(node,"catalog_image",side_effect=evidence):
            receipt=self.run_entry("recover","I")
        self.assertEqual(receipt["server"],{})
        common.save("reviews/flow-inspection.json",dict(plan=common.key(self.plan),image=common.key(receipt),decision="PASS"))
        self.assertEqual(self.run_entry("video","V")["frame"],receipt["sha256"])
        self.assertEqual(self.sent,["image","video"])

    def test_refusal_without_retry(self):
        self.image()
        self.fail="refused"
        with self.assertRaisesRegex(ValueError,"读价前拒绝"):
            self.run_entry("video","V")
        for action in ("recover","video"):
            with self.assertRaisesRegex(ValueError,"禁止重发"):
                self.run_entry(action,"V")
        self.assertEqual(self.sent,["image","video"])

    def test_cli_refusal_redacted(self):
        import subprocess
        for status,kind,reason in [(11,"ConfigurationError","direct_command"),(45,"CreditCapExceededError","credit_cap")]:
            err={"class":kind,"exit_code":status,"detail":"private agent chat send with an unmeasured credit cost","charged":"no"}
            with patch.object(subprocess,"run",return_value=subprocess.CompletedProcess([],status,json.dumps(dict(error=err)).encode())) as call, \
                 patch.object(Path,"is_file",return_value=True), self.assertRaises(node.Refused) as caught:
                node.native_cli([node.BIN,"video","i2v"])
            self.assertEqual(str(caught.exception),reason)
            self.assertEqual(call.call_args.kwargs["env"]["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"],"0")

    def test_preflight_can_resume_without_duplicate(self):
        import sqlite3
        self.image()
        for reason in ("balance","catalog"):
            self.fail=reason
            self.left=9 if reason=="balance" else 50
            with self.assertRaises(client.NotSent):
                self.run_entry("video","V")
            with sqlite3.connect("assets/flow/videos.sqlite") as db:
                self.assertEqual(db.execute("SELECT state FROM videos WHERE id='V'").fetchone(),("not_sent",))
            with sqlite3.connect(next(self.root.glob("flow-accounts/*/cli.sqlite"))) as db:
                self.assertFalse(db.execute("SELECT id FROM clips WHERE shot='S'").fetchall())
            self.assertEqual(self.sent,["image"])
        self.fail=""
        self.run_entry("video","V")
        self.assertEqual(self.sent,["image","video"])

    def test_wrong_not_sent_does_not_unlock(self):
        import sqlite3
        self.image()
        self.net.side_effect=lambda d: dict(state="not_sent",identity="other")
        with self.assertRaises(ValueError):
            self.run_entry("video","V")
        with sqlite3.connect("assets/flow/videos.sqlite") as db:
            self.assertEqual(db.execute("SELECT state FROM videos WHERE id='V'").fetchone(),("unknown",))
        with self.assertRaises(ValueError):
            self.run_entry("video","V")
        self.assertEqual(self.sent,["image"])

    def test_empty_jpeg_recovery(self):
        import sqlite3
        self.fail="jpeg"
        self.approve("flow-budget",self.plan)
        with patch.object(node,"native_evidence",side_effect=ValueError),self.assertRaises(ValueError):
            self.run_entry("image","I")
        with sqlite3.connect(next(self.root.glob("flow-accounts/*/cli.sqlite"))) as db:
            self.assertEqual(db.execute("SELECT status,receipt FROM clips").fetchone(),("identified","{}"))
        image=self.rows["images"]
        path=Path(image["local_path"])
        with sqlite3.connect(self.catalog_fixture()) as db:
            db.execute("INSERT INTO assets VALUES(1,?,?,?,'image')",(image["media_id"],image["project_id"],"local"))
            db.execute("INSERT INTO operations VALUES(2,?,?,?,'succeeded','image t2i','t2i','BELUGA_THINKING_MED','IMAGE_ASPECT_RATIO_PORTRAIT')",
                       ("local",image["project_id"],node.fingerprint(self.plan["jobs"][0]["prompt"])))
            db.execute("INSERT INTO operation_assets VALUES(1,2,'output')")
            db.execute("INSERT INTO local_files VALUES(1,'local',?,NULL,?,?)",(str(path),common.digest(path),path.stat().st_size))
        receipt=self.run_entry("recover","I")
        self.assertEqual(receipt["server"],{})
        common.save("reviews/flow-inspection.json",dict(plan=common.key(self.plan),image=common.key(receipt),decision="PASS"))
        self.assertEqual(self.run_entry("video","V")["frame"],receipt["sha256"])
        self.assertEqual(self.sent,["image","video"])

    def test_damaged_jpeg_receipt_stays_frozen(self):
        import sqlite3
        self.fail="jpeg"
        self.approve("flow-budget",self.plan)
        with patch.object(node,"native_evidence",side_effect=ValueError),self.assertRaises(ValueError):
            self.run_entry("image","I")
        for bad in ("{","null",'{"server":{}}'):
            with sqlite3.connect(next(self.root.glob("flow-accounts/*/cli.sqlite"))) as db:
                db.execute("UPDATE clips SET receipt=? WHERE status='identified'",(bad,))
            with patch.object(node,"catalog_image") as lookup,self.assertRaises(ValueError):
                self.run_entry("recover","I")
            lookup.assert_not_called()
        self.assertEqual(self.sent,["image"])

    def test_credits_process_timeout_before_reservation(self):
        import subprocess
        self.image()
        normal=self.cli
        def timeout(args):
            if args[1:3]==["credits","user"]:
                raise subprocess.TimeoutExpired("gflow",1)
            return normal(args)
        with patch.object(self,"cli",side_effect=timeout),self.assertRaises(client.NotSent):
            self.run_entry("video","V")
        self.assertEqual(self.sent,["image"])
        self.assertEqual(self.run_entry("video","V")["state"],"done")
        self.assertEqual(self.sent,["image","video"])

    def setup_multi_production(self):
        common.save("scenic.json",dict(slug="sample"))
        h1=dict(period="虚构一",costume="无人",objects="石阶",structure="北亭",direction="向南",evidence="自拟一",facts=["F1"])
        h2=dict(period="虚构二",costume="无人",objects="木桥",structure="南门",direction="向北",evidence="自拟二",facts=["F2"])
        i1=dict(id="I01",shot="S1",prompt="北亭晨光",count=1,mode="t2i",model="nano-3",quote=0,history=h1)
        i2=dict(id="I02",shot="S2",prompt="南门初版",count=1,mode="t2i",model="nano-3",quote=0,history=h2)
        v1=dict(i1,id="V01",prompt="北亭慢推",mode="i2v",model="omni-1.2",quote=10,duration=3,resolution="720p")
        v2=dict(i2,id="V02",prompt="南门慢推",mode="i2v",model="omni-1.2",quote=10,duration=3,resolution="720p")
        self.plan.update(purpose="production",commercial=True,generation_allowed=True,
                         account_cap=20,budget=20,limit=4,jobs=[i1,i2,v1,v2])
        common.save("research/flow.json",self.plan)
        catalog={"images":[],"videos":[]}
        used_frames=[]
        seq={"image":0,"video":0}
        normal=self.cli
        def multi_cli(args):
            p=self.plan["project"]
            if args[1]=="data":
                return "\n".join(json.dumps(r) for r in catalog[args[3]])
            if args[1] not in ("image","video"):
                return normal(args)
            self.sent.append(args[1])
            dest=args[args.index("--out-file")+1]
            seq[args[1]]+=1
            idx=seq[args[1]]
            raw=dict(status="ok",command=" ".join(args[1:3]),retried=False)
            if args[1]=="image":
                media=f"{idx:08d}-1111-2222-3333-444444444444"
                # I02 用浅色像素模拟被打回旧图；I01 与重抽 I02_r2 为暗色并与合成视频首帧一致
                color=(220,220,220) if idx==2 else (idx,idx,idx)
                Image.new("RGB",(180,320),color).save(dest)
                raw.update(project_id=p,count=1,model="BELUGA_THINKING_MED",images=[
                    dict(local_path=dest,media_name=media,aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")])
                catalog["images"].append(dict(profile="local",media_id=media,project_id=p,local_path=dest))
            else:
                used_frames.append(args[args.index("--initial-frame")+1])
                media=f"{idx:08d}-aaaa-bbbb-cccc-444444444444"
                common.ff("-f","lavfi","-i","color=black:s=720x1280:r=5:d=3","-c:v","libx264",dest)
                self.left-=8
                raw.update(media_id=media,local_path=dest,succeeded=True,generation_status="MEDIA_GENERATION_STATUS_SUCCESSFUL",
                           quoted_credits=self.quote,request=dict(mode="i2v",model="omni_1_2_flash",aspect="portrait",count=1,duration=3,resolution="720p"))
                catalog["videos"].append(dict(profile="local",media_id=media,project_id=p,local_path=dest))
            return json.dumps(raw)
        self.enterContext(patch.object(self,"cli",side_effect=multi_cli))
        return h1,h2,used_frames

    def test_production_zero_quote_still_replacement(self):
        import sqlite3
        _,h2,used_frames=self.setup_multi_production()
        self.approve("flow-budget",self.plan)
        i1=self.run_entry("image","I01")
        self.approve("flow-first",i1,("independent","user"))
        i2=self.run_entry("image","I02")
        i2_r2=dict(id="I02_r2",shot="S2",prompt="南门重抽修正朝向",count=1,mode="t2i",model="nano-3",quote=0,history=h2)
        self.plan=dict(self.plan,limit=5,jobs=[*self.plan["jobs"],i2_r2])
        common.save("research/flow.json",self.plan)
        self.approve("flow-budget",self.plan)
        # 不重审 flow-first，直接单抽替换首图 I02_r2
        r2=self.run_entry("image","I02_r2")
        self.assertNotEqual(r2["media_id"],i2["media_id"])
        self.assertNotEqual(r2["sha256"],i2["sha256"])
        with sqlite3.connect(next(self.root.glob("flow-accounts/*/cli.sqlite"))) as db:
            slots=db.execute("SELECT shot,allowed,price,status FROM clips ORDER BY rowid").fetchall()
        self.assertEqual(slots,[
            ("image:S1",4,0,"done"),
            ("image:S2",4,0,"done"),
            (f"image:S2:{r2['identity']}",5,0,"done"),
        ])
        # flow-group 必须绑定 [I01, I02_r2]，旧 [I01, I02] 不可通过
        self.approve("flow-group",[i1,i2],("independent","user"))
        with self.assertRaises(ValueError):
            self.run_entry("video","V02")
        self.approve("flow-group",[i1,r2],("independent","user"))
        v2=self.run_entry("video","V02")
        self.assertEqual(v2["frame_id"],r2["media_id"])
        self.assertEqual(v2["frame"],r2["sha256"])
        self.assertEqual(used_frames,[r2["media_id"]])
        v1=self.run_entry("video","V01")
        self.assertEqual(v1["frame_id"],i1["media_id"])
        # 既有 I01 原单（limit=4）在计划升至 limit=5 后仍可按原单恢复，V02 复用正常
        Path(i1["path"]).rename("moved_i1.png")
        self.assertEqual(self.run_entry("recover","I01"),i1)
        self.approve("flow-use-V02",v2,("independent","user"))
        self.assertEqual(self.run_entry("reuse","V02"),v2)
        flow.verify_release(dict(flow_identity=common.read("assets/flow/V02.identity.json"),id="S2",kind="video",history=h2))
        self.assertEqual(self.sent,["image","image","image","video","video"])

    def test_replacement_security_redlines(self):
        h1,h2,_=self.setup_multi_production()
        # 初始只放 1 条 i2v 以留出预算余量，测试重复同镜 i2v 仍被严禁
        self.plan["jobs"]=[self.plan["jobs"][0],self.plan["jobs"][1],self.plan["jobs"][3]]
        common.save("research/flow.json",self.plan)
        self.approve("flow-budget",self.plan)
        i1=self.run_entry("image","I01")
        self.approve("flow-first",i1,("independent","user"))
        self.run_entry("image","I02")
        i2_r2=dict(id="I02_r2",shot="S2",prompt="南门重抽",count=1,mode="t2i",model="nano-3",quote=0,history=h2)
        dup_i2v=dict(self.plan["jobs"][2],id="V02_r2",prompt="重复付费视频")
        new_shot_still=dict(id="I03",shot="S3",prompt="新增镜号",count=1,mode="t2i",model="nano-3",quote=0,history=h1)
        bad_cases=[
            # 1) 试图追加重复 shot 的付费 i2v（即便预算与 limit 充足）
            (dict(self.plan,jobs=[*self.plan["jobs"],dup_i2v]),"video","V02_r2"),
            # 2) 借追加静图偷偷提高 budget
            (dict(self.plan,budget=21,account_cap=20,limit=5,jobs=[*self.plan["jobs"],i2_r2]),"image","I02_r2"),
            (dict(self.plan,budget=21,account_cap=25,limit=5,jobs=[*self.plan["jobs"],i2_r2]),"image","I02_r2"),
            # 3) 借追加静图偷偷提高 account_cap
            (dict(self.plan,account_cap=21,limit=5,jobs=[*self.plan["jobs"],i2_r2]),"image","I02_r2"),
            # 4) 追加静图填 quote > 0 或非 nano-3 模型
            (dict(self.plan,limit=5,jobs=[*self.plan["jobs"],dict(i2_r2,quote=1)]),"image","I02_r2"),
            (dict(self.plan,limit=5,jobs=[*self.plan["jobs"],dict(i2_r2,model="omni-1.2")]),"image","I02_r2"),
            # 5) 借追加 1 张替换静图虚增 limit (+2) 或为非既有镜号上调 limit
            (dict(self.plan,limit=6,jobs=[*self.plan["jobs"],i2_r2]),"image","I02_r2"),
            (dict(self.plan,limit=5,jobs=[*self.plan["jobs"],new_shot_still]),"image","I03"),
            # 6) 篡改同镜 history
            (dict(self.plan,limit=5,jobs=[*self.plan["jobs"],dict(i2_r2,history=h1)]),"image","I02_r2"),
        ]
        for bad_plan,action,target in bad_cases:
            with self.subTest(target=target,limit=bad_plan["limit"],budget=bad_plan["budget"],cap=bad_plan["account_cap"]):
                common.save("research/flow.json",bad_plan)
                self.approve("flow-budget",bad_plan)
                if action=="video":
                    self.approve("flow-group",[i1,i1],("independent","user"))
                with self.assertRaises(ValueError):
                    self.run_entry(action,target)
        # 被替换的旧首图 I02 不得在新计划下被复用；未完成旧首图不得直接发替换单；validation 严禁同镜双图
        valid_plan=dict(self.plan,limit=5,jobs=[*self.plan["jobs"],i2_r2])
        common.save("research/flow.json",valid_plan)
        self.approve("flow-budget",valid_plan)
        with self.assertRaises(ValueError):
            self.run_entry("reuse","I02")
        i3_r2=dict(new_shot_still,id="I03_r2")
        unrun_plan=dict(self.plan,jobs=[*self.plan["jobs"],new_shot_still,i3_r2],limit=5)
        common.save("research/flow.json",unrun_plan)
        self.approve("flow-budget",unrun_plan)
        with self.assertRaises(ValueError):
            self.run_entry("image","I03_r2")
        common.save("scenic.json",dict(slug="sample",purpose="validation"))
        val_plan={k:self.plan[k] for k in ("slug","project","account","profile","version","account_cap")}
        val_plan.update(purpose="validation",budget=10,limit=2,jobs=[self.plan["jobs"][0],dict(self.plan["jobs"][0],id="I01_r2")])
        common.save("research/flow.json",val_plan)
        self.approve("flow-budget",val_plan)
        with self.assertRaises(ValueError):
            self.run_entry("image","I01_r2")
        self.assertEqual(self.sent,["image","image"])

    def test_direct_native_project_cap_lock(self):
        import sqlite3,time
        proj_a=self.plan["project"]
        proj_b="dddddddd-1111-2222-3333-444444444444"
        acct=self.plan["account"]
        prof=self.plan["profile"]
        catalog={"images":[],"videos":[]}
        cli_calls=[]
        seq=[0]
        def direct_cli(args):
            cli_calls.append(list(args[1:3]))
            if args[1]=="--version":
                return "gflow, version "+node.LIVE
            if args[1:3]==["auth","list"]:
                return json.dumps([dict(name="local",google_account=self.email,cookies_present=True)])
            if args[1:3]==["auth","status"]:
                return "Flow session verified as "+self.email+"."
            if args[1]=="project":
                return json.dumps(dict(status="ok",project=dict(profile="local",flow_project_id=args[3])))
            if args[1]=="credits":
                return json.dumps(dict(status="ok",profile="local",email=self.email,authenticated=True,credits=self.left))
            if args[1]=="data":
                return "\n".join(json.dumps(r) for r in catalog[args[3]])
            self.sent.append(args[1])
            seq[0]+=1
            idx=seq[0]
            dest=args[args.index("--out-file")+1]
            proj=args[args.index("--project")+1]
            if args[1]=="image":
                media=f"{idx:08d}-2222-3333-4444-555555555555"
                Image.new("RGB",(180,320),(idx,idx,idx)).save(dest)
                catalog["images"].append(dict(profile="local",media_id=media,project_id=proj,local_path=dest))
                return json.dumps(dict(status="ok",command="image t2i",retried=False,project_id=proj,count=1,
                                       model="BELUGA_THINKING_MED",images=[dict(local_path=dest,media_name=media,
                                       aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT")]))
            media=f"{idx:08d}-6666-7777-8888-999999999999"
            common.ff("-f","lavfi","-i","color=black:s=720x1280:r=5:d=3","-c:v","libx264",dest)
            self.left-=8
            catalog["videos"].append(dict(profile="local",media_id=media,project_id=proj,local_path=dest))
            return json.dumps(dict(status="ok",command="video i2v",retried=False,media_id=media,local_path=dest,
                                   succeeded=True,generation_status="MEDIA_GENERATION_STATUS_SUCCESSFUL",quoted_credits=8,
                                   request=dict(mode="i2v",model="omni_1_2_flash",aspect="portrait",count=1,duration=3,resolution="720p")))

        def payload(tag,*,project=proj_a,slug="sample",shot="S1",cap=20,budget=20,limit=2,mode="t2i",frame_id=None,frame_sha=None):
            job=(dict(mode="t2i",model="nano-3",prompt="图-"+tag,quote=0) if mode=="t2i"
                 else dict(mode="i2v",model="omni-1.2",duration=3,prompt="片-"+tag,quote=10))
            return dict(root=str(self.root),version=node.LIVE,account=acct,profile=prof,project=project,slug=slug,
                        shot=shot,identity=node.fingerprint(tag),frame_id=frame_id,frame_sha256=frame_sha,
                        cap=cap,budget=budget,limit=limit,recover=False,expires=time.time()+120,job=job)

        # 1) 项目 A 首条静图落盘，锁定该项目 cap=20
        r1=node.native(payload("a-i1"),direct_cli)
        self.assertEqual(r1["state"],"done")
        db_path=next(self.root.glob("flow-accounts/*/cli.sqlite"))
        with sqlite3.connect(db_path) as db:
            before_rows=db.execute("SELECT id,project,shot,cap,budget,allowed,status FROM clips ORDER BY rowid").fetchall()
        self.assertEqual(len(before_rows),1)

        # 2) 同项目直接调用 native() 抬高 cap 的 0 点 t2i 替换单 -> 预登记与 CLI 调用前拒绝 (not_sent)
        cli_calls.clear()
        bad_t2i=node.native(payload("a-i1-r2-badcap",cap=25,limit=3),direct_cli)
        self.assertEqual(bad_t2i["state"],"not_sent")
        self.assertEqual(cli_calls,[])
        with sqlite3.connect(db_path) as db:
            self.assertEqual(db.execute("SELECT id,project,shot,cap,budget,allowed,status FROM clips ORDER BY rowid").fetchall(),before_rows)

        # 3) 同项目直接调用 native() 抬高 cap 的付费 i2v 单 -> 预登记与 CLI 调用前拒绝 (not_sent)
        cli_calls.clear()
        bad_i2v=node.native(payload("a-v1-badcap",cap=25,limit=2,mode="i2v",frame_id=r1["media_id"],frame_sha=r1["sha256"]),direct_cli)
        self.assertEqual(bad_i2v["state"],"not_sent")
        self.assertEqual(cli_calls,[])
        with sqlite3.connect(db_path) as db:
            self.assertEqual(db.execute("SELECT id,project,shot,cap,budget,allowed,status FROM clips ORDER BY rowid").fetchall(),before_rows)

        # 4) 保持原 cap=20 的合法 0 点替换单与合法付费 i2v 单正常通过
        r1_r2=node.native(payload("a-i1-r2-ok",cap=20,limit=3),direct_cli)
        self.assertEqual(r1_r2["state"],"done")
        v1=node.native(payload("a-v1-ok",cap=20,limit=3,mode="i2v",frame_id=r1_r2["media_id"],frame_sha=r1_r2["sha256"]),direct_cli)
        self.assertEqual(v1["state"],"done")

        # 5) 另一新项目 UUID 可使用其独立核准的新 cap=200（不被旧项目 cap=20 误伤），落盘后同样锁死 cap=200
        self.left=200
        b1=node.native(payload("b-i1",project=proj_b,slug="episode-b",cap=200,budget=191,limit=17),direct_cli)
        self.assertEqual(b1["state"],"done")
        cli_calls.clear()
        b_bad=node.native(payload("b-i1-r2-badcap",project=proj_b,slug="episode-b",cap=201,budget=191,limit=18),direct_cli)
        self.assertEqual(b_bad["state"],"not_sent")
        self.assertEqual(cli_calls,[])

    def test_risk_window_1800s_local_and_native(self):
        import sqlite3,time
        self.plan.update(purpose="production",commercial=True,generation_allowed=True)
        common.save("scenic.json",dict(slug="sample"))
        common.save("research/flow.json",self.plan)
        self.approve("flow-budget",self.plan)
        i1=self.run_entry("image","I")
        self.approve("flow-first",i1,("independent","user"))
        self.approve("flow-group",[i1],("independent","user"))

        terms=client.execute(self.plan,"V","risk")
        self.assertEqual(terms["expires_at"]-terms["issued_at"],1800)

        cli_calls=[]
        base_cli=self.cli
        def risk_cli(args,*,authorized=None):
            cli_calls.append(list(args[1:3]))
            if authorized is not None:
                node.validate_risk(*authorized)
                raw=node.distinct(base_cli(args))
                events=[
                    dict(event="migrated.credit_quote_checked",quoted=self.quote,max_credits=10),
                    dict(event="migrated.settings_applied",model="omni_1_2_flash",duration=3,count=1,resolution="720p",aspect="portrait"),
                    dict(event="migrated.credit_quote_checked",quoted=self.quote,max_credits=10),
                    dict(event="migrated.submit_clicked"),
                ]
                return raw,"\n".join(map(json.dumps,events)).encode()
            return base_cli(args)
        self.enterContext(patch.object(self,"cli",side_effect=risk_cli))

        def sign_risk(start,end,ref="risk-ref-001"):
            doc=dict(terms,issued_at=start,expires_at=end)
            common.save("reviews/flow-risk-V.json",doc)
            sig=common.key(["sample","flow-risk-V",doc])
            md=Path("reviews/flow-risk-V-user.md")
            md.write_text(f"APPROVED\n{ref} user APPROVED flow-risk-V {sig}\n")
            common.save("reviews/flow-risk-V-user.json",dict(
                scope="flow-risk-V",role="user",decision="APPROVED",reference=ref,signature=sig,sha256=common.digest(md)))
            return doc,sig

        now=int(time.time())
        # 1) 本机校验：1801s（超 30 分钟）、已过期、尚未生效均抛 ValueError，零远端/CLI 调用
        for idx,(start,end) in enumerate(((now,now+1801),(now-1800,now-1),(now+30,now+1800))):
            sign_risk(start,end,f"bad-local-{idx}")
            with self.assertRaisesRegex(ValueError,"三十分钟"):
                client.execute(self.plan,"V","video",agent_centric=True)
        self.assertEqual(cli_calls,[])

        # 2) 直接调用远端 flow_node.native()：1801s 与过期风险授权或超限 expires 均返回 not_sent，零写库、零 CLI 调用
        bound={k:terms[k] for k in ("identity","account","project","profile","slug","version","cap",
                                    "budget","limit","shot","model","duration","frame_id","frame_sha256")}
        job_pay={k:self.plan["jobs"][1][k] for k in ("mode","model","duration","prompt","quote")}
        db_path=next(self.root.glob("flow-accounts/*/cli.sqlite"))
        with sqlite3.connect(db_path) as db:
            before_clips=db.execute("SELECT COUNT(*) FROM clips").fetchone()[0]
            before_grants=db.execute("SELECT COUNT(*) FROM risk_grants").fetchone()[0]

        for idx,(start,end,exp) in enumerate((
            (now,now+1801,now+1801),
            (now-1800,now-1,now-1),
            (now-1800,now-1,now+600),
            (now,now+1800,now+1801),
            (now,now+1800,now-1),
        )):
            t_bad=node.risk_terms(bound,job_pay,"V",common.key(self.plan),start,end)
            grant_bad=dict(job_id="V",plan=common.key(self.plan),issued_at=start,expires_at=end,
                           reference=node.fingerprint(f"bad-remote-{idx}"),
                           signature=common.key(["sample","flow-risk-V",t_bad]))
            data_bad={k:bound[k] for k in ("version","account","slug","project","profile","shot","identity",
                                           "frame_id","frame_sha256","cap","budget","limit")}
            data_bad.update(root=str(self.root),recover=False,expires=exp,job=job_pay,risk=grant_bad)
            reply=node.native(data_bad,risk_cli)
            self.assertEqual(reply["state"],"not_sent")
            self.assertEqual(cli_calls,[])
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM clips").fetchone()[0],before_clips)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM risk_grants").fetchone()[0],before_grants)

        # 3) 1800s（30 分钟）窗口内的合法风险授权（已签发 10 分钟、剩余 20 分钟，总跨度恰好 1800s）全链路 PASS
        sign_risk(now-600,now+1200,"valid-1800s-ref")
        receipt=client.execute(self.plan,"V","video",agent_centric=True)
        self.assertEqual(receipt["state"],"done")
        self.assertEqual(receipt["quotes"],[self.quote,self.quote])
        self.assertEqual(self.sent,["image","video"])
