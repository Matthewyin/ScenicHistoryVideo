"""真实 scenic.py 和 SSH 载荷，临时 HOME 内仅运行离线节点、CLI 替身和合成媒体。"""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from engine import common,flow_node


SSH=r'''
import os,sys,shlex
assert sys.argv[-2]=="offline@node"
cmd=shlex.split(sys.argv[-1])
assert cmd[:3]==[sys.executable,"-I","-c"] and len(cmd)==4
os.execv(sys.executable,cmd)
'''

CLI=r'''
import json,sys,os,shutil
from pathlib import Path
a=sys.argv[1:]
def opt(k):
    return a[a.index(k)+1]
def emit(**obj):
    print(json.dumps(obj))
project="bbbbbbbb-1111-2222-3333-444444444444"
frame="aaaaaaaa-1111-2222-3333-444444444444"
media="cccccccc-1111-2222-3333-444444444444"
scenario=os.environ["SCENARIO"]
agent=os.environ["GFLOW_CLI_AGENT_CENTRIC_COMPOSER"]
if a[:2]!=["video","i2v"]:
    assert agent=="0"
if a==["--version"]:
    print("gflow, version 0.121.0")
elif a[:2]==["auth","list"]:
    print(json.dumps([dict(name="local",google_account="user@example.org",cookies_present=True)]))
elif a[:2]==["auth","status"]:
    print("Flow session verified as user@example.org.")
elif a[:2]==["credits","user"]:
    emit(status="ok",profile="local",email="user@example.org",authenticated=True,credits=(38 if scenario=="mismatch" else 41) if Path("sent").exists() else 50)
elif a[:2]==["project","show"]:
    emit(status="ok",project=dict(flow_project_id=project,profile="local"))
elif a[:2]==["data","list"]:
    image=a[2]=="images"
    emit(project_id=project,profile="local",media_id=frame if image else media,
         local_path=Path("picture" if image else "movie").read_text())
elif a[:2]==["image","t2i"]:
    dest=opt("--out-file")
    shutil.copy("input.png",dest)
    Path("picture").write_text(dest)
    emit(status="ok",command="image t2i",project_id=project,model="BELUGA_THINKING_MED",retried=False,count=1,
         images=[dict(media_name=frame,aspect_ratio="IMAGE_ASPECT_RATIO_PORTRAIT",local_path=dest)])
else:
    assert a[:2]==["video","i2v"] and opt("--project")==project and opt("--profile")=="local"
    assert opt("--initial-frame")==frame and opt("--count")=="1" and opt("--model")=="omni-1.2"
    assert opt("--resolution")=="720p" and opt("--duration")=="3" and opt("--aspect")=="9:16"
    cap=int(opt("--max-credits"))
    assert cap==10 and "--no-max-credits" not in a
    with open("calls","a") as f:
        print(agent,file=f)
    if agent=="0":
        print(json.dumps({"error":{"class":"ConfigurationError","exit_code":11,"detail":"agent chat send with an unmeasured credit cost"}}))
        sys.exit(11)
    assert agent=="1" and os.environ["GFLOW_CLI_TRANSPORT"]=="ui_automation"
    assert os.environ["GFLOW_CLI_FLOW_HOST"]=="flow.google.com" and os.environ["GFLOW_CLI_LOG_FORMAT"]=="json"
    quotes={"missing":[None,9],"changed":[9,8],"excess":[9,11],"ambiguous":[9,None]}.get(scenario,[9,9])
    settings=dict(model="omni_1_2_flash",aspect="portrait",duration=3,count=1,resolution="720p")
    def event(name,**data):
        print(json.dumps(dict(event="migrated."+name,private="never-store",**data)),file=sys.stderr)
    for n,q in enumerate(quotes):
        event("credit_quote_checked",quoted=q,max_credits=cap)
        if q is None or q>cap or q!=quotes[0]:
            print(json.dumps({"error":{"class":"CreditCapExceededError","exit_code":45,"charged":"no"}}))
            sys.exit(45)
        if n==0:
            event("settings_applied",**settings)
    event("submit_clicked")
    with open("sent","a") as f:
        print("1",file=f)
    if scenario=="lost":
        sys.exit(9)
    dest=opt("--out-file")
    shutil.copy("clip.mp4",dest)
    Path("movie").write_text(dest)
    emit(status="ok",command="video i2v",media_id=media,local_path=dest,succeeded=True,retried=False,
         generation_status="MEDIA_GENERATION_STATUS_SUCCESSFUL",request=dict(settings,mode="i2v"),quoted_credits=9)
'''


class Risk(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.addCleanup(os.chdir,Path.cwd())
        (self.root/"sample").mkdir()
        os.chdir(self.root/"sample")
        folder=self.root/".local/bin"
        folder.mkdir(parents=True)
        for name,source in (("ssh",SSH),("gflow",CLI)):
            path=folder/name
            path.write_text("#!"+sys.executable+"\n"+source)
            path.chmod(0o700)
        self.env=dict(HOME=str(self.root),PATH=str(folder),REMOTE_COMPUTE_SSH="offline@node",
                      REMOTE_COMPUTE_WORK_ROOT=str(self.root),REMOTE_PYTHON_BIN=sys.executable,
                      SCENIC_ENV=str(self.root/"offline"),GFLOW_CLI_AGENT_CENTRIC_COMPOSER="1",
                      FFMPEG_BIN=shutil.which(common.FF),FFPROBE_BIN=shutil.which(common.PROBE))
        Image.new("RGB",(180,320),"black").save("input.png")
        common.ff("-f","lavfi","-i","color=black:s=720x1280:r=5:d=3","-c:v","libx264","clip.mp4")
        common.save("scenic.json",dict(slug="sample"))
        h=dict(period="虚构",costume="无人",objects="石阶",structure="亭子",direction="向南",evidence="自拟",facts=["F1"])
        i=dict(id="I",shot="S",prompt="亭子",count=1,mode="t2i",model="nano-3",quote=0,history=h)
        v=dict(i,id="V",prompt="慢推",mode="i2v",model="omni-1.2",quote=10,duration=3,resolution="720p")
        self.plan=dict(slug="sample",project="bbbbbbbb-1111-2222-3333-444444444444",account=flow_node.fingerprint("user@example.org"),
                       profile=flow_node.fingerprint("local"),version=flow_node.LIVE,purpose="production",commercial=True,
                       generation_allowed=True,account_cap=10,budget=10,limit=2,jobs=[i,v])
        common.save("research/flow.json",self.plan)
        self.approve("flow-budget",self.plan)
        image=self.entry("image","I")
        self.approve("flow-first",image,both=True)
        self.approve("flow-group",[image],both=True)
        self.terms=self.entry("risk","V")

    def entry(self,*args,scenario="normal",error=None):
        r=subprocess.run([sys.executable,"-B",ROOT/"scripts/scenic.py","flow",*args],
                         capture_output=True,text=True,env=dict(self.env,SCENARIO=scenario))
        if error is not None:
            self.assertNotEqual(r.returncode,0)
            self.assertIn(error,r.stderr)
            return
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)

    def approve(self,scope,data,both=False):
        for role in (("user","independent") if both else ("user",)):
            signature=common.key(["sample",scope,data])
            decision="APPROVED" if role=="user" else "PASS"
            ref=scope+"-"+role
            path=Path("reviews",scope+"-"+role+".md")
            path.parent.mkdir(exist_ok=True)
            path.write_text(f"{decision}\n{ref} {role} {decision} {scope} {signature}")
            common.save(path.with_suffix(".json"),dict(scope=scope,role=role,decision=decision,reference=ref,
                                                      signature=signature,sha256=common.digest(path)))

    def sign(self,**changes):
        body=self.terms|changes
        common.save("reviews/flow-risk-V.json",body)
        self.approve("flow-risk-V",body)

    def state(self):
        with sqlite3.connect("assets/flow/videos.sqlite") as db:
            return db.execute("SELECT state FROM videos WHERE id='V'").fetchone()[0]

    def test_no_approval_and_default_disabled(self):
        self.entry("video","V","--agent-centric",error="缺失凭证")
        self.assertFalse(Path("calls").exists())
        self.sign()
        self.entry("video","V",error="读价前拒绝")
        self.entry("video","V","--agent-centric",error="旧单不得重发")
        self.assertEqual(Path("calls").read_text(),"0\n")

    def test_approved_and_recovery(self):
        self.sign()
        receipt=self.entry("video","V","--agent-centric")
        self.assertEqual(receipt["quotes"],[9,9])
        self.assertEqual(receipt["spent"],9)
        self.assertNotIn("never-store",str(receipt))
        self.entry("video","V","--agent-centric",error="旧单不得重发")
        Path(receipt["path"]).rename("saved.mp4")
        Path("reviews/flow-risk-V.json").rename("archived.json")
        self.assertEqual(receipt,self.entry("recover","V"))
        self.approve("flow-use-V",receipt,both=True)
        self.assertEqual(receipt,self.entry("reuse","V"))
        self.assertEqual(Path("calls").read_text(),"1\n")
        self.assertEqual(Path("sent").read_text(),"1\n")

    def test_revoked(self):
        self.sign()
        self.assertEqual(self.entry("revoke","V")["state"],"revoked")
        self.entry("video","V","--agent-centric",error="已撤销")
        self.assertFalse(Path("calls").exists())

    def test_mismatch(self):
        for field,value in (("account","b"*64),("project","other"),("frame_id","other"),("frame_sha256","c"*64),
                            ("model","veo-lite"),("max_credits",11),("count",2),("resolution","360p"),
                            ("duration",4),("prompt_sha256","e"*64),("accept_actual_above_cap",False)):
            with self.subTest(field=field):
                self.sign(**{field:value})
                self.entry("video","V","--agent-centric",error="风险批准与当前委托不符")
        self.assertFalse(Path("calls").exists())

    def test_expired(self):
        self.assertEqual(self.terms["expires_at"]-self.terms["issued_at"],1800)
        now=int(time.time())
        for start,end in ((now-1800,now-1),(now-301,now-1),(now+60,now+120),(now,now+1801)):
            self.sign(issued_at=start,expires_at=end)
            self.entry("video","V","--agent-centric",error="三十分钟")
        self.assertFalse(Path("calls").exists())
        # 超过旧 300s 但处于 1800s（30 分钟）窗口内的合法风险授权正常放行
        self.sign(issued_at=now-600,expires_at=now+1200)
        self.assertEqual(self.entry("video","V","--agent-centric")["state"],"done")

    def refusal(self,cause):
        self.sign()
        self.entry("video","V","--agent-centric",scenario=cause,error="报价不可读或超限")
        self.assertEqual(self.state(),"refused")
        self.entry("recover","V",error="禁止重发")
        self.assertEqual(Path("calls").read_text(),"1\n")
        self.assertFalse(Path("sent").exists())

    def test_missing(self):
        self.refusal("missing")

    def test_changed(self):
        self.refusal("changed")

    def test_excess(self):
        self.refusal("excess")

    def test_lost(self):
        self.sign()
        self.entry("video","V","--agent-centric",scenario="lost",error="不得重发")
        self.assertEqual(self.state(),"unknown")
        self.entry("video","V","--agent-centric",error="旧单不得重发")
        self.entry("recover","V",error="不得重发")
        self.assertEqual(Path("sent").read_text(),"1\n")
        self.assertEqual(Path("calls").read_text(),"1\n")

    def test_ambiguous(self):
        self.refusal("ambiguous")

    def test_billing_dispute(self):
        self.sign()
        self.entry("video","V","--agent-centric",scenario="mismatch",error="余额差冲突")
        self.assertEqual(self.state(),"disputed")
        for dbfile,sql in (("assets/flow/videos.sqlite","SELECT receipt FROM videos WHERE id='V'"),
                           (next(self.root.glob("flow-accounts/*/cli.sqlite")),"SELECT receipt FROM clips WHERE shot='S'")):
            with sqlite3.connect(dbfile) as db:
                doc=json.loads(db.execute(sql).fetchone()[0])
            self.assertEqual((doc["before"],doc["after"],doc["balance_delta"],doc["quotes"]),(50,38,12,[9,9]))
        self.entry("recover","V",error="禁止重发")
        self.entry("video","V","--agent-centric",error="旧单不得重发")
        self.assertFalse(Path("assets/flow/V.mp4").exists())
        self.assertEqual(Path("calls").read_text(),"1\n")
        self.assertEqual(Path("sent").read_text(),"1\n")

    def test_collision_and_wrong_frame(self):
        self.sign()
        out=Path("assets/flow/V.mp4")
        out.write_bytes(b"foreign")
        self.entry("video","V","--agent-centric",error="输出已占用")
        self.assertEqual(out.read_bytes(),b"foreign")
        out.rename("foreign.mp4")
        Path("assets/flow/I.png").write_bytes(b"wrong")
        self.entry("video","V","--agent-centric",error="缓存内容")
        self.assertFalse(Path("calls").exists())

    def test_two_invocations_one_submission(self):
        self.sign()
        cmd=[sys.executable,"-B",ROOT/"scripts/scenic.py","flow","video","V","--agent-centric"]
        a,b=[subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(self.env,SCENARIO="normal")) for _ in range(2)]
        a.communicate(timeout=30)
        b.communicate(timeout=30)
        self.assertEqual(sorted([a.returncode,b.returncode]),[0,1])
        self.assertEqual(Path("calls").read_text(),"1\n")
        self.assertEqual(Path("sent").read_text(),"1\n")

    def test_malformed_quote_evidence(self):
        events=[dict(event="migrated.credit_quote_checked",quoted=9,max_credits=10),
                dict(event="migrated.settings_applied",model="omni_1_2_flash",duration=3,count=1,resolution="720p",aspect="portrait"),
                dict(event="migrated.credit_quote_checked",quoted=9,max_credits=10),dict(event="migrated.submit_clicked")]
        for seq in (events[:-1],events+[events[-1]],events[:2]+[events[-1],events[2]],
                    [events[0],dict(events[1],duration=4),*events[2:]],
                    [*events[:2],dict(events[2],quoted=8),events[-1]]):
            with self.assertRaises(ValueError):
                flow_node.quote_events("\n".join(map(json.dumps,seq)),self.plan["jobs"][1])

    def test_expired_at_node(self):
        import unittest.mock
        now=int(time.time())
        terms=self.terms
        bound={k:terms[k] for k in ("identity","account","project","profile","slug","version","cap",
                                    "budget","limit","shot","model","duration","frame_id","frame_sha256")}
        grant={k:terms[k] for k in ("job_id","plan","issued_at","expires_at")}
        grant.update(reference="a"*64,signature=common.key(["sample","flow-risk-V",terms]))
        job=self.plan["jobs"][1]
        flow_node.validate_risk(grant,bound,job)
        with unittest.mock.patch.object(flow_node.time,"time",return_value=terms["issued_at"]+1799):
            flow_node.validate_risk(grant,bound,job)
        for bad_now in (terms["expires_at"],now+1801):
            with unittest.mock.patch.object(flow_node.time,"time",return_value=bad_now),self.assertRaises(ValueError):
                flow_node.validate_risk(grant,bound,job)
        with self.assertRaises(ValueError):
            flow_node.validate_risk(grant,bound,dict(job,prompt="different"))
