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
