"""远端固定 CLI 与账户共账。run 只用于兼容旧替身，生产视频只经过 video。"""
import base64
import fcntl
import sqlite3
import re
import hashlib
import json
from pathlib import Path
import time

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
        args+=["--provider","flow","--thinking-level","medium"]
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


# 按受核版本固定余额返回解析器。当前只见 profile 帮助，未见稳定账户字段。
# 不能从项目输入、环境开关或自填声明获得此能力。
ACCOUNT_READERS={}


def admission(version,mode):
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
            db.execute("CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY,binding TEXT,project TEXT,shot TEXT,price INTEGER,cap INTEGER,budget INTEGER,allowed INTEGER,status TEXT,before INTEGER,media TEXT UNIQUE,sha TEXT,receipt TEXT, UNIQUE(project,shot))")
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
