"""核准的同项目首图媒体 ID → 视频，原始图像及账户原文不随命令传输。"""
import base64
import hashlib
import math
import os
import tempfile
import json
import re
import shlex
import sqlite3
import subprocess
import time
from pathlib import Path
from . import flow_node
from .common import approval as decide,config,digest,env,key,local,need,save
from .director import check_history


def read(path):
    need(path.is_file(),"缺失凭证原件")
    return flow_node.distinct(path.read_bytes())


def approval(scope,inputs,roles=("independent","user")):
    for role in roles:
        doc=read(local(f"reviews/{scope}-{role}.json"))
        need(set(doc)=={"scope","role","decision","signature","reference","sha256"},"批准格式不符")
    return decide(scope,inputs,roles)


def quotation(scope,job,frame,identity,fresh):
    # 本地归档契约，不将其当作服务端承诺。审批摘要须独立冻结凭证原文与编号。
    quote=read(local(f"reviews/flow-quote-{job['id']}.json"))
    need(isinstance(quote,dict) and set(quote)=={"identity","at","credits","evidence","sha256"}
         and quote["identity"]==identity and type(quote["credits"])==int and quote["credits"]==job["quote"]
         and type(quote["at"]) in (int,float) and math.isfinite(quote["at"]) and quote["at"]>0,"报价索引不符")
    path=local(quote["evidence"])
    need(path.is_file(),"报价原件缺失")
    raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==quote["sha256"]==job.get("quote_sha256"),"报价已被替换")
    body=flow_node.distinct(raw)
    ref=job.get("quote_reference","")
    need(isinstance(body,dict) and isinstance(ref,str) and re.fullmatch(r"[A-Za-z0-9_-]{6,100}",ref) and
         type(body.get("expires_at")) in (int,float) and 0<body["expires_at"]-quote["at"]<=300,
         "报价编号或有效期缺失")
    expected=dict(schema="scenic/quote/1",reference=ref,scope=scope,job_id=job["id"],shot=job["shot"],
                  mode=job["mode"],model=job["model"],duration=job["duration"],resolution=job["resolution"],
                  prompt_sha256=hashlib.sha256(job["prompt"].encode()).hexdigest(),count=1,unit="credits",
                  credits=job["quote"],frame_id=frame["media_id"],frame_sha256=frame["sha256"],
                  origin_sha256=frame["evidence_sha256"],issued_at=quote["at"],expires_at=body["expires_at"])
    need(key(body)==key(expected),"报价正文、单位、原件或委托范围冲突")
    need(not fresh or quote["at"]<=time.time()<body["expires_at"],"报价未生效或已过期")
    return body["expires_at"]


class NotSent(ValueError):
    """仅用于能够在本机证明没有启动传输的失败。"""


def prepare(data):
    flow_node.admission(data["version"],data["job"]["mode"])
    need(set(data)<={"version","account","slug","project","profile","shot","identity","frame_id","frame_sha256",
                    "cap","budget","limit","recover","job","expires"} and
         set(data["job"])=={"mode","model","duration","prompt","quote"},"传输参数不在白名单")
    cfg=env(["REMOTE_COMPUTE_SSH","REMOTE_COMPUTE_WORK_ROOT","REMOTE_PYTHON_BIN"])
    host,root,python=[cfg[k] for k in ("REMOTE_COMPUTE_SSH","REMOTE_COMPUTE_WORK_ROOT","REMOTE_PYTHON_BIN")]
    need(re.fullmatch(r"[\w.-]+@[\w.-]+",host) and host.split("@")[1] not in ("localhost","127.0.0.1")
         and all(Path(p).is_absolute() and ".." not in Path(p).parts for p in (root,python)),"指定节点配置无效")
    code=Path(flow_node.__file__).read_text()+"\nimport sys\nprint(json.dumps(video(json.load(sys.stdin))))"
    cmd=["ssh","-oBatchMode=yes","-oConnectTimeout=6",host,shlex.join([python,"-I","-c",code])]
    return cmd,json.dumps(dict(data,root=root)).encode()


def transport(data):
    try:
        cmd,payload=prepare(data)
    except (OSError,ValueError,KeyError,TypeError) as error:
        raise NotSent("本机预检失败，未发出") from error
    try:
        result=subprocess.run(cmd,input=payload,capture_output=True,timeout=1600)
    except (PermissionError,FileNotFoundError) as error:
        raise NotSent("传输未启动") from error
    need(result.returncode==0,"节点未返回完整原单，不得重发")
    return flow_node.distinct(result.stdout)


def write_stage(file,raw):
    need(file.write(raw)==len(raw),"本机媒体写入不完整")
    file.flush()
    os.fsync(file.fileno())


def deliver(out,raw,sha,frame,duration):
    from .flow import verify_media
    # 只清理本次持有的临时文件。用硬链接一次性占用最终名称，不替换竞争者。
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix="."+out.stem+"-",suffix=".mp4") as file:
        stage=Path(file.name)
        write_stage(file,raw)
        need(stage.stat().st_size==len(raw) and digest(stage)==sha,"本机暂存媒体长度或摘要不符")
        verify_media(stage,"i2v",frame,duration)
        try:
            os.link(stage,out,follow_symlinks=False)
        except FileExistsError:
            need(not out.is_symlink() and out.is_file(),f"目标并非普通文件，已保留 {out}")
            if out.stat().st_size<len(raw):
                prefix=out.read_bytes()
                if prefix and raw.startswith(prefix):
                    raise ValueError(f"{out} 与原单前 {len(prefix)} 字节一致，但无法证明旧件归属。已保留，请核实并另存移开后按原单恢复")
        need(not out.is_symlink() and out.is_file() and out.stat().st_size==len(raw) and digest(out)==sha,
             f"同名媒体与原单冲突，已保留 {out}，核实并移开后只可按原单恢复")
    directory=os.open(out.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def execute(plan,ident,action):
    from .flow import verify_media
    need(action in ("video","recover","reuse","check") and plan["version"]=="0.120.0" and
         config()["slug"]==plan["slug"]==Path.cwd().name and not config().get("fixture"),"非本片视频计划")
    need(re.fullmatch(r"[a-z0-9-]+",plan["slug"]) and re.fullmatch(r"[\w-]+",plan["profile"]) and re.fullmatch("[0-9a-f]{64}",plan["account"])
         and flow_node.uuid(plan["project"]),"项目或账户不符")
    scope={k:plan[k] for k in ("account","slug","project","profile","version")}
    jobs,frames=plan["jobs"],plan["frames"]
    need(all(type(plan[k])==int for k in ("account_cap","budget","limit")) and
         0<len(jobs)==len(frames)==len({j["shot"] for j in jobs})==len({j["id"] for j in jobs})<=plan["limit"]
         and sum(j["quote"] for j in jobs)<=plan["budget"]<=plan["account_cap"],"次数、预算或组别不符")
    need(len({j.get("quote_reference") for j in jobs})==len(jobs),"组内报价凭证重复")
    approval("flow-budget",plan,("user",))
    for j,f in zip(jobs,frames):
        check_history(j["history"],j["history"]["facts"])
        need(j.get("count",1)==1 and type(j.get("count",1))==int and j.get("unit","credits")=="credits",
             "只接受单件、点数计价")
        need(all(re.fullmatch(r"[\w-]+",j[k]) for k in ("id","shot")) and j["mode"]=="i2v" and
             type(j["quote"])==int and j["quote"]>0 and type(j["duration"])==int and
             ((j["model"]=="veo-lite" and j["duration"] in (4,6,8) and j["resolution"]=="default")
              or (j["model"]=="omni-1.2" and 3<=j["duration"]<=15 and j["resolution"]=="720p")) and
             j["prompt"].strip() and not re.search(r"https?://|/Users/|/Volumes/|sk-|password|api.key|token|cookie|\n",j["prompt"],re.I),"模型、时长或提示非法")
        need(j["shot"]==f["shot"] and f["history"]==j["history"] and f["scope"]==scope
             and f["commercial"] is True and f["generation_allowed"] is True and flow_node.uuid(f["media_id"])
             and digest(local(f["path"]))==f["sha256"] and digest(local(f["evidence"]))==f["evidence_sha256"],"原图、来源或许可不符")
        verify_media(local(f["path"]),"t2i")
        origin=read(local(f["evidence"]))
        need(origin["project_id"]==scope["project"] and origin["status"]=="ok" and len(origin["images"])==1
             and origin["images"][0]["media_name"]==f["media_id"]
             and origin["images"][0]["aspect_ratio"]=="IMAGE_ASPECT_RATIO_PORTRAIT"
             and origin["model"]=="BELUGA_THINKING_MED","首图原单不符")
    approval("flow-first",frames[0])
    approval("flow-group",frames)
    need(ident in {j["id"] for j in jobs},"镜号不在批准计划中")
    job,frame=next((j,f) for j,f in zip(jobs,frames) if j["id"]==ident)
    identity=key([scope,job,frame])
    base=local("assets/flow")
    base.mkdir(exist_ok=True,parents=True)
    out=local(base/(ident+".mp4"))
    db=sqlite3.connect(local(base/"videos.sqlite"))
    try:
        db.execute("CREATE TABLE IF NOT EXISTS videos(id TEXT PRIMARY KEY,identity TEXT UNIQUE,state TEXT,receipt TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS plans(body TEXT)")
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT body FROM plans ORDER BY rowid DESC LIMIT 1").fetchone()
        pending=db.execute("SELECT id FROM videos WHERE state NOT IN ('done','not_sent')").fetchone()
        need(not pending or pending[0]==ident,"原单未决，禁止新增")
        stored=db.execute("SELECT identity,state,receipt FROM videos WHERE id=?",(ident,)).fetchone()
        recovering=bool(stored and stored[1]!="not_sent")
        expires=quotation(scope,job,frame,identity,not recovering)
        if row:
            old=flow_node.distinct(row[0])
            need(key(old)==key(plan) or not pending and len(jobs)>len(old["jobs"]) and
                 key(dict(plan,jobs=jobs[:len(old["jobs"])],frames=frames[:len(old["frames"])]))==key(old),
                 "仅可重审后在原额度内追加")
        need(not recovering or identity==stored[0],"原单身份冲突")
        server={"project_id":scope["project"],"initial_frame":frame["media_id"]}
        expected=dict(scope,shot=job["shot"],identity=identity,frame_id=frame["media_id"],frame_sha256=frame["sha256"],
                      cap=plan["account_cap"],budget=plan["budget"],limit=plan["limit"])
        binding=dict(expected,model=job["model"],duration=job["duration"])
        def checked(doc):
            need(isinstance(doc,dict) and all(doc.get(k)==v for k,v in binding.items())
                 and flow_node.uuid(doc.get("media_id")) and doc.get("order")==doc["media_id"]
                 and type(doc.get("before"))==type(doc.get("after"))==int
                 and doc["before"]-doc["after"]==job["quote"] and doc["after"]>=0
                 and re.fullmatch("[0-9a-f]{64}",doc.get("sha256","")) and isinstance(doc.get("server"),dict)
                 and doc["server"].items()<=server.items() and doc.get("state") in ("unverified","done"),
                 "扣费或原单不符")
            return {k:doc[k] for k in (*binding,"media_id","order","before","after","server","state","sha256")}
        def final(doc):
            return dict(doc,path=str(out),frame=frame["sha256"],job=key(job),history=key(job["history"]),spent=job["quote"])
        previous=flow_node.distinct(stored[2]) if recovering and stored[2] else None
        if recovering and stored[1]=="done":
            receipt=final(checked(previous))
            need(key(receipt)==key(previous) and receipt["state"]=="done" and receipt["server"]==server,"缓存缺原单")
            if out.exists():
                need(out.is_file() and digest(out)==receipt["sha256"],"缓存内容或原单被替换，已保留冲突文件")
            else:
                need(action=="recover","缓存缺件，只可按原单恢复")
        if recovering and stored[1]=="done" and out.exists():
            if action in ("reuse","check"):
                approval("flow-use-"+ident,receipt)
                if action=="reuse":
                    save("reviews/release-"+job["shot"]+".json",receipt)
                    save(base/(ident+".identity.json"),dict(job=ident,receipt=key(receipt),history=key(job["history"]),shot=job["shot"],sha256=receipt["sha256"]))
            return receipt
        need(action==("recover" if recovering else "video"),"仅能凭原单恢复，禁止重发")
        flow_node.admission(scope["version"],job["mode"])
        data=dict(expected,recover=recovering,job={k:job[k] for k in ("mode","model","duration","prompt","quote")})
        if not recovering:
            need(not out.exists(),"输出已占用")
            data["expires"]=expires
            db.execute("INSERT INTO plans VALUES(?)",(json.dumps(plan),))
            db.execute("INSERT OR REPLACE INTO videos VALUES(?,?,'unknown',NULL)",(ident,identity))
            db.commit()
        try:
            reply=transport(data)
        except NotSent:
            if not recovering:
                db.execute("UPDATE videos SET state='not_sent' WHERE id=?",(ident,))
                db.execute("DELETE FROM plans WHERE rowid=(SELECT MAX(rowid) FROM plans)")
                db.commit()
            raise
        doc=checked(reply)
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT identity,state,receipt FROM videos WHERE id=?",(ident,)).fetchone()
            need(current==(identity,"unknown",None),"原单状态已变化，只可按原单恢复")
        if previous:
            need(key(checked(previous))==key(doc),"恢复时原单已变化")
        state="received" if doc["state"]=="done" and doc["server"]==server else "unverified"
        db.execute("UPDATE videos SET state=?,receipt=? WHERE id=?",(state,json.dumps(doc),ident))
        db.commit()
        need(state=="received" and "media" in reply,"缺少服务端项目或首图证据，禁止重发")
        raw=base64.b64decode(reply["media"],validate=True)
        need(hashlib.sha256(raw).hexdigest()==doc["sha256"],"媒体原件摘要不符")
        deliver(out,raw,doc["sha256"],frame["path"],job["duration"])
        need(out.is_file() and not out.is_symlink() and digest(out)==doc["sha256"],"交付后文件变更，保留冲突并停止记账")
        receipt=final(doc)
        result=db.execute("UPDATE videos SET state='done',receipt=? WHERE id=? AND identity=? AND state='received' AND receipt=?",
                          (json.dumps(receipt),ident,identity,json.dumps(doc)))
        need(result.rowcount==1,"原单状态已变化，不重复记账")
        db.commit()
        return receipt
    finally:
        db.close()
