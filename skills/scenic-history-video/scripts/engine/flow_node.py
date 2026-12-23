"""远端固定 CLI 与账户共账。0.121.0 走 native，旧接口仅兼容离线合同。"""
import base64
import fcntl
import sqlite3
import re
import hashlib
import json
from pathlib import Path
import time

CLIPS="CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY,binding TEXT,project TEXT,shot TEXT,price INTEGER,cap INTEGER,budget INTEGER,allowed INTEGER,status TEXT,before INTEGER,media TEXT UNIQUE,sha TEXT,receipt TEXT, UNIQUE(project,shot))"
BIN=str(Path.home()/".local/bin/gflow")


def require(ok):
    if not ok:
        raise ValueError("远端响应或扣点不符合冻结计划")


def command(job,project,profile,out,frame):
    require(job["mode"] in ("t2i","i2v"))
    video=job["mode"]=="i2v"
    args=[BIN,"video" if video else "image",job["mode"],"--project",project,"--profile",profile,
          "--count","1","--aspect","9:16","--model",job["model"],"--out-file",str(out),"--json"]
    if video:
        args+=["--initial-frame",str(frame),"--max-credits",str(job["quote"])]
        if job["model"]=="omni-1.2":
            args+=["--resolution","720p","--duration",str(job["duration"])]
        elif "duration" in job:
            args+=["--duration",str(job["duration"])]
    else:
        args+=["--provider","flow"]
    return args+["--",job["prompt"]]


def invoke(args):
    raise ValueError("当前版本缺少可靠的扣费前保证，禁止调用服务")


def balance(profile,account=None):
    reader=admission("0.120.0","i2v")
    require(account and profile)
    owner,selected,left=reader(distinct(cli([BIN,"credits","user","--profile",profile,"--json"])))
    require(owner==account and selected==profile and type(left)==int and left>=0)
    return left


def response(job,result,out,project):
    require(result["status"]=="ok")
    if job["mode"]=="t2i":
        require(result["model"]=="BELUGA_THINKING_MED" and result["project_id"]==project and len(result["images"])==1)
        item=result["images"][0]
        require(item["aspect_ratio"]=="IMAGE_ASPECT_RATIO_PORTRAIT")
    else:
        r=result["request"]
        require(result["succeeded"] is True and type(r["count"])==int and r["count"]==1 and r["mode"]=="i2v" and r["aspect"]=="portrait")
        require(r["model"]=={"veo-lite":"veo_3_1_lite","omni-1.2":"omni_1_2_flash"}[job["model"]])
        if job["model"]=="omni-1.2":
            require(r["duration"]==job["duration"] and r["resolution"]=="720p")
        item=result
    require(Path(item["local_path"]).resolve()==out.resolve() and out.is_file() and not out.is_symlink())


def run(data,provider=None):
    """仅供离线合同验证。现版无可信账户与硬限额接口，不构造生产适配器。"""
    require(provider is not None)
    job=data["job"]
    ident=data["identity"]
    account=data["account"]
    require(re.fullmatch("[a-f0-9]{64}",account) and re.fullmatch("[a-f0-9]{64}",ident))
    require(type(job["quote"])==int and job["quote"]>=0 and data["project"] and data["profile"] and data["slug"])
    base=Path(data["root"])/"flow-accounts"/account
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(base.resolve()==base)
    with (base/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db=sqlite3.connect(base/"ledger.sqlite")
        try:
            db.execute("CREATE TABLE IF NOT EXISTS orders(identity TEXT PRIMARY KEY, ticket TEXT UNIQUE, cap INTEGER, credits INTEGER, state TEXT, receipt TEXT, binding TEXT)")
            row=db.execute("SELECT ticket,state,receipt,binding FROM orders WHERE identity=?",(ident,)).fetchone()
            binding=dict(profile=data["profile"],account=account,project=data["project"],model=job["model"],
                         frame_sha256=data.get("frame_sha256"),identity=ident,slug=data["slug"])
            frozen=json.dumps([binding,job],sort_keys=True)
            pending=db.execute("SELECT identity FROM orders WHERE state='pending'").fetchone()
            require(not pending or pending[0]==ident)
            if row:
                ticket,state,doc,original=row
                require(original==frozen)
                if state=="done":
                    return json.loads(doc)
                require(data["recover"])
                response=provider.lookup(ticket)
            else:
                require(not data["recover"])
                used,cap=db.execute("SELECT COALESCE(SUM(credits),0),MAX(cap) FROM orders").fetchone()
                require(type(data["cap"])==int and (cap is None or cap==data["cap"]) and used+job["quote"]<=data["cap"])
                attestation=provider.check(data)
                require(re.fullmatch("[A-Za-z0-9_-]{8,96}",data["quote_id"]) and all(attestation.get(k)==v for k,v in binding.items()) and
                        attestation.get("version")=="0.120.0" and type(attestation["hard_cap"])==int and attestation["hard_cap"]==job["quote"] and
                        type(attestation["available"])==int and attestation["available"]>=job["quote"] and attestation["quote_id"]==data["quote_id"] and
                        time.time()<=min(data["expires"],attestation["expires"]))
                if job["mode"]=="i2v":
                    require(hashlib.sha256(base64.b64decode(data["frame"],validate=True)).hexdigest()==binding["frame_sha256"])
                ticket=attestation["order"]
                require(re.fullmatch("[A-Za-z0-9_-]{8,100}",ticket))
                db.execute("INSERT INTO orders VALUES (?,?,?,?,'pending',NULL,?)",(ident,ticket,data["cap"],job["quote"],frozen))
                db.commit()
                response=provider.submit(ticket,data)
            require(all(response.get(k)==v for k,v in binding.items()) and response["order"]==ticket and response["media_id"]
                    and type(response["before"])==type(response["after"])==int and response["before"]-response["after"]==job["quote"] and response["after"]>=0)
            media=base64.b64decode(response["media"],validate=True)
            require(hashlib.sha256(media).hexdigest()==response["sha256"])
            doc={k:response[k] for k in (*binding,"order","media_id","before","after","sha256","media")}
            db.execute("UPDATE orders SET state='done',receipt=? WHERE identity=?",(json.dumps(doc),ident))
            db.commit()
            return doc
        finally:
            db.close()


# 旧版只在离线测试中注入解析器。
# 不能从项目输入、环境开关或自填声明获得此能力。
ACCOUNT_READERS={}


def admission(version,mode):
    if version==LIVE and mode in ("t2i","i2v"):
        return owner
    require(version=="0.120.0")
    if mode=="t2i":
        raise ValueError("静图没有已证实的零点硬限额，生产关闭")
    if version not in ACCOUNT_READERS:
        raise ValueError("未取得稳定账户字段与账本归属实证，视频生产关闭")
    return ACCOUNT_READERS[version]


def uuid(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",value)


def cli(args):
    import subprocess
    require(args[0]==BIN and Path(BIN).is_file())
    if Path(BIN).resolve()==(Path.home()/".local/bin/gflow").resolve():
        admission("0.120.0","i2v")
    require(args[1:]==["--version"] or args[1:3]==["credits","user"] or
            (args[1:3]==["video","i2v"] and "--max-credits" in args and "--no-max-credits" not in args
             and args[args.index("--count")+1]=="1"))
    result=subprocess.run(args,capture_output=True,timeout=1500,stdin=subprocess.DEVNULL)
    require(result.returncode==0)
    return result.stdout.decode().strip()


def distinct(text):
    def unique(pairs):
        obj=dict(pairs)
        require(len(obj)==len(pairs))
        return obj
    try:
        return json.loads(text,object_pairs_hook=unique,parse_constant=lambda _:require(False))
    except (ValueError,UnicodeError):
        raise ValueError("记录不是唯一可解析的 JSON") from None


def verified_echo(raw,project,frame):
    # 只记录确实返回的字段。缺任一个时仅归档媒体编号，不能作已核实的消费回执。
    evidence={}
    if "project_id" in raw:
        require(raw["project_id"]==project)
        evidence["project_id"]=raw["project_id"]
    if "initial_frame" in raw["request"]:
        require(raw["request"]["initial_frame"]==frame)
        evidence["initial_frame"]=raw["request"]["initial_frame"]
    return evidence


def video(data,call=cli,reader=None):
    """远端账户共账。原单就是实际成功返回的媒体 ID，不推断预留或服务端查单。"""
    job=data["job"]
    version=data["version"]
    require(job["mode"]=="i2v" and version=="0.120.0" and type(data.get("recover"))==bool)
    if reader is None:
        reader=admission(version,job["mode"])
    account,ident,project,profile,frame=[data[k] for k in ("account","identity","project","profile","frame_id")]
    require(re.fullmatch(r"[a-z0-9-]+",data["slug"]) and re.fullmatch(r"[\w-]+",data["shot"]) and
            uuid(project) and uuid(frame) and re.fullmatch(r"[\w-]+",profile) and
            all(re.fullmatch("[a-f0-9]{64}",s) for s in (account,ident,data["frame_sha256"])))
    price=job["quote"]
    model=job["model"]
    duration=job["duration"]
    require(type(price)==int and price>0 and type(duration)==int and
            ((model=="omni-1.2" and 3<=duration<=15) or (model=="veo-lite" and duration in (4,6,8))))
    base=Path(data["root"])/"flow-accounts"/account
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(base.resolve()==base and not (base/"lock").is_symlink() and not (base/"cli.sqlite").is_symlink())
    bound={k:data[k] for k in ("identity","account","project","profile","slug","frame_id","frame_sha256","version","cap","budget","limit","shot")}
    bound.update(model=model,duration=duration)
    frozen=hashlib.sha256(json.dumps([bound,job],sort_keys=True).encode()).hexdigest()
    out=base/(ident+".mp4")
    def read_balance():
        # 只在核准后的适配器中解析，原文不落盘、不回传。
        actual,owner,left=reader(distinct(call([BIN,"credits","user","--profile",profile,"--json"])))
        require(actual==account and owner==profile and type(left)==int and left>=0)
        return left
    def original(sha):
        require(out.is_file() and not out.is_symlink() and out.stat().st_nlink==1)
        content=out.read_bytes()
        require(hashlib.sha256(content).hexdigest()==sha)
        return content
    def export(doc,content):
        require(set(doc)==set(bound)|{"order","media_id","sha256","before","after","server","state"}
                and all(doc[k]==v for k,v in bound.items()) and doc["media_id"]==doc["order"]==media
                and doc["sha256"]==sha and doc["before"]==before and before-doc["after"]==price
                and doc["state"]==state and doc["server"]==echo)
        if state=="done":
            require(echo=={"project_id":project,"initial_frame":frame})
            return dict(doc,media=base64.b64encode(content).decode())
        return doc
    with (base/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db=sqlite3.connect(base/"cli.sqlite")
        try:
            db.execute(CLIPS)
            row=db.execute("SELECT binding,status,before,media,sha,receipt FROM clips WHERE id=?",(ident,)).fetchone()
            pending=db.execute("SELECT id FROM clips WHERE status!='done'").fetchone()
            require(not pending or pending[0]==ident)
            if row:
                binding,state,before,media,sha,doc=row
                require(binding==frozen and data["recover"] and uuid(media) and state in ("received","unverified","done"))
                content=original(sha)
                saved=distinct(doc or "{}")
                require(isinstance(saved.get("server"),dict))
                echo=saved["server"]
                require(echo.items()<={"project_id":project,"initial_frame":frame}.items())
                if state in ("unverified","done"):
                    return export(saved,content)
                require(call([BIN,"--version"])=="gflow, version "+version)
            else:
                require(not data["recover"] and not out.exists() and not out.is_symlink())
                used,cap=db.execute("SELECT COALESCE(SUM(price),0),MAX(cap) FROM clips").fetchone()
                spent,count,budget,limit=db.execute("SELECT COALESCE(SUM(price),0),COUNT(*),MAX(budget),MAX(allowed) FROM clips WHERE project=?",(project,)).fetchone()
                require(all(type(data[k])==int for k in ("cap","budget","limit")) and cap in (None,data["cap"])
                        and budget in (None,data["budget"]) and limit in (None,data["limit"])
                        and used+price<=data["cap"] and spent+price<=data["budget"] and count<data["limit"])
                require(call([BIN,"--version"])=="gflow, version "+version)
                before=read_balance()
                require(before>=price and 0<data["expires"]-time.time()<=300)
                db.execute("INSERT INTO clips VALUES(?,?,?,?,?,?,?,?,'unknown',?,NULL,NULL,NULL)",
                           (ident,frozen,project,data["shot"],price,data["cap"],data["budget"],data["limit"],before))
                db.commit()
                raw=distinct(call(command(job,project,profile,out,frame)))
                media=raw.get("media_id")
                require(uuid(media))
                db.execute("UPDATE clips SET status='identified',media=? WHERE id=?",(media,ident))
                db.commit()
                response(job,raw,out,project)
                require(raw["command"]=="video i2v" and raw.get("retried") is False and
                        raw.get("generation_status")=="MEDIA_GENERATION_STATUS_SUCCESSFUL" and
                        type(raw.get("quoted_credits"))==int and raw["quoted_credits"]==price and
                        type(raw["request"].get("duration"))==int and raw["request"]["duration"]==duration and
                        (model!="veo-lite" or raw["request"].get("resolution") in (None,"default")))
                echo=verified_echo(raw,project,frame)
                sha=hashlib.sha256(out.read_bytes()).hexdigest()
                db.execute("UPDATE clips SET status='received',sha=?,receipt=? WHERE id=?",
                           (sha,json.dumps({"server":echo}),ident))
                db.commit()
            after=read_balance()
            content=original(sha)
            require(before-after==price)
            state="done" if len(echo)==2 else "unverified"
            doc=dict(bound,media_id=media,order=media,before=before,after=after,sha256=sha,server=echo,state=state)
            result=export(doc,content)
            db.execute("UPDATE clips SET status=?,receipt=? WHERE id=?",(state,json.dumps(doc),ident))
            db.commit()
            return result
        finally:
            db.close()


LIVE = "0.121.0"


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def owner(value):
    require(value["status"]=="ok" and value["authenticated"] is True and
            re.fullmatch(r"[^@\s]+@[^@\s]+",value["email"]) and
            type(value["credits"])==int and value["credits"]>=0)
    return fingerprint(value["email"].casefold()),value["profile"],value["credits"]


class Refused(ValueError):
    """仅限当前版本明确阻断于提交之前且可分类的错误。"""


def risk_terms(bound,job,job_id,plan,issued,expires):
    return dict(bound,job_id=job_id,plan=plan,issued_at=issued,expires_at=expires,
                prompt_sha256=fingerprint(job["prompt"]),mode="i2v",aspect="9:16",resolution="720p",count=1,
                max_credits=job["quote"],agent_centric=True,retry=False,accept_actual_above_cap=True,
                statement=f"仅批准 {job_id} 使用新版编辑器生成一条视频，接受实际扣点可能超过 {job['quote']} 点的风险。")


def validate_risk(grant,bound,job):
    require(set(grant)=={"job_id","plan","issued_at","expires_at","reference","signature"} and
            all(re.fullmatch("[a-f0-9]{64}",grant[k]) for k in ("reference","plan","signature")) and
            re.fullmatch("[A-Za-z0-9_-]+",grant["job_id"]) and
            job["mode"]=="i2v" and job["model"]=="omni-1.2" and bound["version"]==LIVE)
    start,end=grant["issued_at"],grant["expires_at"]
    require(type(start)==type(end)==int and 0<end-start<=1800 and start<=time.time()<end)
    terms=risk_terms(bound,job,grant["job_id"],grant["plan"],start,end)
    require(grant["signature"]==fingerprint(json.dumps([bound["slug"],"flow-risk-"+grant["job_id"],terms],sort_keys=True)))


def quote_events(log,job):
    # 只提取随版 CLI 读价事件，不落盘原始日志、下载地址或账号。
    events=[]
    for line in log.splitlines():
        try:
            event=distinct(line)
        except ValueError:
            continue
        if isinstance(event,dict) and event.get("event") in ("migrated.credit_quote_checked","migrated.settings_applied","migrated.submit_clicked"):
            events.append(event)
    require([e["event"] for e in events]==["migrated.credit_quote_checked","migrated.settings_applied",
                                           "migrated.credit_quote_checked","migrated.submit_clicked"])
    params=dict(model="omni_1_2_flash",duration=job["duration"],count=1,resolution="720p",aspect="portrait")
    require(all(type(events[1].get(k))==type(v) and events[1][k]==v for k,v in params.items()))
    quotes=[events[i]["quoted"] for i in (0,2)]
    require(all(type(events[i]["max_credits"])==int and events[i]["max_credits"]==job["quote"] for i in (0,2)) and
            all(type(q)==int for q in quotes) and 0<=quotes[0]==quotes[1]<=job["quote"])
    return quotes


def native_cli(args,*,authorized=None):
    import subprocess
    require(args[0]==BIN and Path(BIN).is_file())
    import os
    env=dict(os.environ,GFLOW_CLI_AGENT_CENTRIC_COMPOSER="0")
    if authorized is not None:
        grant,bound,job=authorized
        validate_risk(grant,bound,job)
        require(args[1:3]==["video","i2v"] and args==command(job,bound["project"],args[args.index("--profile")+1],
                args[args.index("--out-file")+1],bound["frame_id"]))
        env.update(GFLOW_CLI_AGENT_CENTRIC_COMPOSER="1",GFLOW_CLI_TRANSPORT="ui_automation",
                   GFLOW_CLI_FLOW_HOST="flow.google.com",GFLOW_CLI_LOG_LEVEL="INFO",GFLOW_CLI_LOG_FORMAT="json")
    p=subprocess.run(args,capture_output=True,timeout=1400,stdin=subprocess.DEVNULL,env=env)
    if p.returncode:
        # 错误原文可能包含账户、提示或签名链接。
        if p.returncode in (11,45) and args[1:3] in (["image","t2i"],["video","i2v"]):
            try:
                failure=distinct(p.stdout)
                err=failure["error"]
            except (ValueError,KeyError,TypeError):
                err={}
            if isinstance(err,dict) and err.get("exit_code")==p.returncode and not err.get("completed_media_ids"):
                if (p.returncode==11 and err.get("class")=="ConfigurationError" and
                    "agent chat send with an unmeasured credit cost" in err.get("detail","")):
                    raise Refused("direct_command")
                if p.returncode==45 and err.get("class")=="CreditCapExceededError" and err.get("charged")=="no":
                    raise Refused("credit_cap")
        raise ValueError("gflow exit "+str(p.returncode))
    if authorized is not None:
        return distinct(p.stdout),p.stderr
    return p.stdout.decode().strip()


def session(call,profile_hash,account,project):
    require(call([BIN,"--version"])=="gflow, version "+LIVE)
    profiles=distinct(call([BIN,"auth","list","--json"]))
    selected,=[p for p in profiles if fingerprint(p["name"])==profile_hash]
    name=selected["name"]
    require(re.fullmatch(r"[\w][\w.-]*",name) and selected["cookies_present"] is True and
            fingerprint(selected["google_account"].casefold())==account)
    status=call([BIN,"auth","status","--profile",name])
    email,=re.findall(r"(?m)^Flow session verified as (\S+@\S+)\.$",status)
    require(fingerprint(email.casefold())==account)
    opts=["--profile",name,"--json"]
    shown=distinct(call([BIN,"project","show",project,*opts]))
    require(shown["status"]=="ok" and shown["project"]["flow_project_id"]==project and
            shown["project"]["profile"]==name)
    actual,profile,left=owner(distinct(call([BIN,"credits","user",*opts])))
    require(actual==account and profile==name)
    return name,left


def catalog(call,profile,project,media,path,kind):
    rows=call([BIN,"data","list",kind,"--profile",profile,"--limit","1000","--json"])
    item,=[r for r in map(distinct,rows.splitlines()) if r["media_id"]==media]
    require(item["profile"]==profile and item["project_id"]==project and
            Path(item["local_path"]).resolve()==path)
    return {"project_id":item["project_id"],"media_id":item["media_id"]}


def native_evidence(job,raw,project,frame,out):
    image=job["mode"]=="t2i"
    response(job,raw,out,project)
    require(raw["retried"] is False and not raw.get("missing_media_ids") and
            not raw.get("partial") and not raw.get("failure_reasons"))
    if image:
        item=raw["images"][0]
        require(raw["command"]=="image t2i" and type(raw["count"])==int and raw["count"]==1
                and not raw.get("quoted_credits"))
        return dict(project_id=raw["project_id"],model=raw["model"],aspect=item["aspect_ratio"],count=raw["count"])
    r=raw["request"]
    require(raw["command"]=="video i2v" and raw["generation_status"]=="MEDIA_GENERATION_STATUS_SUCCESSFUL"
            and type(raw["quoted_credits"])==int and 0<=raw["quoted_credits"]<=job["quote"]
            and type(r["duration"])==int and r["duration"]==job["duration"]
            and (job["model"]!="veo-lite" or r.get("resolution") in (None,"default")))
    return dict(verified_echo(raw,project,frame),quoted_credits=raw["quoted_credits"],
                request={k:r[k] for k in ("mode","model","aspect","duration","resolution","count")})


def image_path(base,ident):
    # 0.121.0 按真实字节修正扩展名。仅接受唯一、同目录、同身份的原件。
    files=[base/(ident+ext) for ext in (".png",".jpg",".jpeg")]
    matches=[p for p in files if p.exists() or p.is_symlink()]
    require(len(matches)==1 and matches[0].is_file() and not matches[0].is_symlink())
    return matches[0]


def catalog_image(path,profile,project,media,prompt):
    # 仅用于 CLI 已保存媒体编号、但扩展名校验中断的老单。只读原目录的生成记录和落盘摘要。
    catalog_path=Path.home()/"Library/Application Support/gflow-cli/gflow.db"
    db=sqlite3.connect(catalog_path.as_uri()+"?mode=ro",uri=True)
    try:
        row,=db.execute("""SELECT l.sha256,l.bytes,o.model,o.aspect_ratio
          FROM assets a JOIN operation_assets oa ON a.id=oa.asset_id
          JOIN operations o ON o.id=oa.operation_id JOIN local_files l ON a.id=l.asset_id
          WHERE a.flow_media_id=? AND a.flow_project_id=? AND a.profile_name=? AND a.kind='image'
          AND o.profile_name=a.profile_name AND o.flow_project_id=a.flow_project_id AND o.prompt_hash=?
          AND o.status='succeeded' AND o.command='image t2i' AND o.mode='t2i' AND oa.role='output'
          AND l.profile_name=a.profile_name AND l.path=? AND l.superseded_at IS NULL
          AND (SELECT COUNT(*) FROM operation_assets WHERE operation_id=o.id AND role='output')=1""",
          (media,project,profile,fingerprint(prompt),str(path)))
        sha,size,model,aspect=row
        require(size==path.stat().st_size and hashlib.sha256(path.read_bytes()).hexdigest()==sha and
                model=="BELUGA_THINKING_MED" and aspect=="IMAGE_ASPECT_RATIO_PORTRAIT")
        return sha,dict(model=model,aspect=aspect)
    finally:
        db.close()


def native(data,call=native_cli):
    import subprocess
    job=data["job"]
    image=job["mode"]=="t2i"
    account,ident,project,profile,shot=[data[k] for k in ("account","identity","project","profile","shot")]
    frame=data.get("frame_id")
    price=job["quote"]
    duration=job.get("duration")
    require(data["version"]==LIVE and type(data["recover"])==bool and uuid(project) and
            all(re.fullmatch("[a-f0-9]{64}",s) for s in (account,ident,profile)) and
            re.fullmatch(r"[a-z0-9-]+",data["slug"]) and re.fullmatch(r"[\w-]+",shot) and
            all(type(data[k])==int for k in ("cap","budget","limit")) and
            type(price)==int and 0<=price<=data["budget"]<=data["cap"] and data["limit"]>0)
    if image:
        require(job["model"]=="nano-3" and price==0 and not frame and duration is None)
    else:
        require(job["mode"]=="i2v" and uuid(frame) and price>0 and type(duration)==int and
                re.fullmatch("[a-f0-9]{64}",data["frame_sha256"]) and
                ((job["model"]=="omni-1.2" and 3<=duration<=15) or
                 (job["model"]=="veo-lite" and duration in (4,6,8))))
    base=Path(data["root"])/"flow-accounts"/account
    base.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(base.resolve()==base and not (base/"lock").is_symlink() and not (base/"cli.sqlite").is_symlink())
    out=base/(ident+(".png" if image else ".mp4"))
    bound={k:data[k] for k in ("identity","account","project","profile","slug","version","cap","budget","limit","shot")}
    bound.update(model=job["model"],duration=duration,frame_id=frame,frame_sha256=data.get("frame_sha256"))
    binding=fingerprint(json.dumps([bound,job],sort_keys=True))
    grant=data.get("risk")
    if "risk" in data:
        require(not image and isinstance(grant,dict) and grant)
    slot="image:"+shot if image else shot
    with (base/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db=sqlite3.connect(base/"cli.sqlite")
        try:
            db.execute(CLIPS)
            db.execute("CREATE TABLE IF NOT EXISTS risk_grants(reference TEXT PRIMARY KEY,id TEXT UNIQUE,grant TEXT)")
            permit=db.execute("SELECT grant FROM risk_grants WHERE id=?",(ident,)).fetchone()
            require(not permit or (data["recover"] and grant==distinct(permit[0])))
            row=db.execute("SELECT binding,status,before,media,sha,receipt FROM clips WHERE id=?",(ident,)).fetchone()
            require(not row or bool(grant)==bool(permit))
            require(not db.execute("SELECT 1 FROM clips WHERE status NOT IN ('done','refused') AND id!=?",(ident,)).fetchone())
            if row:
                frozen,state,before,media,sha,body=row
                if state=="refused":
                    require(frozen==binding and data["recover"])
                    return distinct(body)
                require(data["recover"] and frozen==binding and uuid(media))
                if state=="disputed":
                    saved=distinct(body)
                    require(grant and saved["risk"]==grant and saved["state"]==state and saved["media_id"]==media
                            and saved["sha256"]==sha and saved["before"]==before and all(saved[k]==v for k,v in bound.items()))
                    return saved
                if image:
                    out=image_path(base,ident)
                if state=="identified":
                    require(image and body in (None,"{}") and out.suffix in (".jpg",".jpeg"))
                    name,_=session(call,profile,account,project)
                    sha,details=catalog_image(out,name,project,media,job["prompt"])
                    server={}
                else:
                    require(state in ("received","done"))
                    saved=distinct(body)
                    server=saved["server"]
                    if grant:
                        quotes=saved["quotes"]
                        require(saved["risk"]==grant)
            else:
                require(not data["recover"] and not out.exists() and not out.is_symlink())
                escaped=shot.replace("_",r"\_")
                replacing=False
                if image and price==0 and db.execute("SELECT 1 FROM clips WHERE project=? AND shot=? AND status='done' AND price=0 AND id!=?",
                                                     (project,slot,ident)).fetchone():
                    require(not db.execute(r"SELECT 1 FROM clips WHERE project=? AND (shot=? OR shot LIKE ? ESCAPE '\') AND (status!='done' OR price!=0 OR id=?)",
                                           (project,slot,f"image:{escaped}:%",ident)).fetchone())
                    slot=f"image:{shot}:{ident}"
                    replacing=True
                require(not db.execute("SELECT 1 FROM clips WHERE project=? AND shot=?",(project,slot)).fetchone())
                # 仅在持锁、无同单记录且尚未预登记时出具未发送证明。
                try:
                    if image:
                        require(all(not p.exists() and not p.is_symlink() for p in (out.with_suffix(".jpg"),out.with_suffix(".jpeg"))))
                    used=db.execute("SELECT COALESCE(SUM(price),0) FROM clips").fetchone()[0]
                    spent,count,min_cap,proj_cap,min_budget,budget,base_limit,limit=db.execute(
                        "SELECT COALESCE(SUM(price),0),COUNT(*),MIN(cap),MAX(cap),MIN(budget),MAX(budget),MIN(allowed),MAX(allowed) FROM clips WHERE project=?",
                        (project,)).fetchone()
                    replacements=db.execute("SELECT COUNT(*) FROM clips WHERE project=? AND shot GLOB 'image:*:*' AND price=0",(project,)).fetchone()[0]
                    limit_ok=(limit is None or (limit<=data["limit"] and (replacing or count-replacements<base_limit)
                              if image and price==0 else count-replacements<base_limit and
                              (data["limit"]==limit if not replacements else limit<=data["limit"]<=base_limit+replacements)))
                    require(min_cap in (None,data["cap"]) and proj_cap in (None,data["cap"]) and
                            min_budget in (None,data["budget"]) and budget in (None,data["budget"]) and limit_ok and
                            used+price<=data["cap"] and spent+price<=data["budget"] and count<data["limit"] and
                            0<data["expires"]-time.time()<=1800)
                    if grant:
                        validate_risk(grant,bound,job)
                        require(not db.execute("SELECT 1 FROM risk_grants WHERE reference=?",(grant["reference"],)).fetchone())
                    name,before=session(call,profile,account,project)
                    if not image:
                        source=db.execute(r"SELECT id,sha,receipt FROM clips WHERE project=? AND (shot=? OR shot LIKE ? ESCAPE '\') AND media=? AND price=0 AND status='done'",
                                          (project,"image:"+shot,f"image:{escaped}:%",frame)).fetchone()
                        require(source and source[1]==data["frame_sha256"])
                        prior=distinct(source[2])
                        origin=image_path(base,source[0])
                        require(prior["profile"]==profile and prior["slug"]==data["slug"] and prior["shot"]==shot and prior["media_id"]==frame and
                                origin.is_file() and not origin.is_symlink() and hashlib.sha256(origin.read_bytes()).hexdigest()==source[1])
                        catalog(call,name,project,frame,origin,"images")
                    require(before>=price and 0<data["expires"]-time.time()<=1800)
                    if grant:
                        validate_risk(grant,bound,job)
                except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError):
                    return dict(bound,state="not_sent",binding=binding)
                if grant:
                    db.execute("INSERT INTO risk_grants VALUES(?,?,?)",(grant["reference"],ident,json.dumps(grant)))
                db.execute("INSERT INTO clips VALUES(?,?,?,?,?,?,?,?,'unknown',?,NULL,NULL,NULL)",
                           (ident,binding,project,slot,price,data["cap"],data["budget"],data["limit"],before))
                db.commit()
                try:
                    args=command(job,project,name,out,frame)
                    if grant:
                        raw,log=call(args,authorized=(grant,bound,job))
                    else:
                        raw=distinct(call(args))
                except Refused as error:
                    _,left=session(call,profile,account,project)
                    require(left==before and not out.exists())
                    refusal=dict(bound,state="refused",reason=str(error),before=before,after=left)
                    db.execute("UPDATE clips SET status='refused',price=0,receipt=? WHERE id=?",(json.dumps(refusal),ident))
                    db.commit()
                    return refusal
                media=raw["images"][0]["media_name"] if image else raw["media_id"]
                require(uuid(media))
                db.execute("UPDATE clips SET status='identified',media=?,receipt='{}' WHERE id=?",(media,ident))
                db.commit()
                if image:
                    out=image_path(base,ident)
                server=native_evidence(job,raw,project,frame,out)
                receipt=dict(server=server)
                if grant:
                    quotes=quote_events(log,job)
                    require(quotes==[server["quoted_credits"]]*2)
                    receipt.update(risk=grant,quotes=quotes)
                sha=hashlib.sha256(out.read_bytes()).hexdigest()
                state="received"
                db.execute("UPDATE clips SET status='received',sha=?,receipt=? WHERE id=?",
                           (sha,json.dumps(receipt),ident))
                db.commit()
            require(out.is_file() and not out.is_symlink() and out.stat().st_nlink==1)
            content=out.read_bytes()
            require(hashlib.sha256(content).hexdigest()==sha)
            name,left=session(call,profile,account,project)
            entry=catalog(call,name,project,media,out,"images" if image else "videos")
            if image and not server:
                if state!="identified":
                    checked,details=catalog_image(out,name,project,media,job["prompt"])
                    require(checked==sha)
                entry.update(details)
            actual=0 if image else server["quoted_credits"]
            after=saved["after"] if state=="done" else left
            require(0<=actual<=price)
            doc=dict(bound,order=media,media_id=media,sha256=sha,before=before,after=after,server=server,catalog=entry,state="done")
            if grant:
                require(quotes==[actual,actual])
                doc.update(risk=grant,quotes=quotes)
                if before-after!=actual:
                    # 余额变化不等于真实账单。保留两次余额和报价，不发媒体、不再按新余额覆盖。
                    require(state=="received")
                    doc.update(state="disputed",balance_delta=before-after)
                    db.execute("UPDATE clips SET status='disputed',price=?,receipt=? WHERE id=?",
                               (max(price,before-after),json.dumps(doc),ident))
                    db.commit()
                    return doc
            require(before-after==actual)
            if image:
                doc["suffix"]=out.suffix
            if state=="done":
                require(doc==saved)
            else:
                db.execute("UPDATE clips SET status='done',price=?,sha=?,receipt=? WHERE id=?",(actual,sha,json.dumps(doc),ident))
                db.commit()
            return dict(doc,media=base64.b64encode(content).decode())
        finally:
            db.close()
