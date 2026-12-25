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
                    "cap","budget","limit","recover","job","expires","risk"} and
         set(data["job"])==({"mode","model","prompt","quote"} if data["job"]["mode"]=="t2i" else {"mode","model","duration","prompt","quote"}),"传输参数不在白名单")
    if "risk" in data:
        grant=data["risk"]
        need(data["version"]==flow_node.LIVE and data["job"]["mode"]=="i2v" and
             set(grant)=={"job_id","plan","issued_at","expires_at","reference","signature"} and
             all(re.fullmatch("[a-f0-9]{64}",grant[k]) for k in ("reference","plan","signature")) and
             re.fullmatch("[A-Za-z0-9_-]+",grant["job_id"]) and
             type(grant["issued_at"])==type(grant["expires_at"])==int,"风险授权传输范围不符")
    cfg=env(["REMOTE_COMPUTE_SSH","REMOTE_COMPUTE_WORK_ROOT","REMOTE_PYTHON_BIN"])
    host,root,python=[cfg[k] for k in ("REMOTE_COMPUTE_SSH","REMOTE_COMPUTE_WORK_ROOT","REMOTE_PYTHON_BIN")]
    need(re.fullmatch(r"[\w.-]+@[\w.-]+",host) and host.split("@")[1] not in ("localhost","127.0.0.1")
         and all(Path(p).is_absolute() and ".." not in Path(p).parts for p in (root,python)),"指定节点配置无效")
    entry="native" if data["version"]==flow_node.LIVE else "video"
    code=Path(flow_node.__file__).read_text()+f"\nimport sys\nprint(json.dumps({entry}(json.load(sys.stdin))))"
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
    if result.returncode:
        code=re.search(rb"ValueError: gflow exit (\d+)\s*$",result.stderr)
        raise ValueError("节点未返回完整原单，不得重发"+("，gflow exit "+code[1].decode() if code else ""))
    return flow_node.distinct(result.stdout)


def write_stage(file,raw):
    need(file.write(raw)==len(raw),"本机媒体写入不完整")
    file.flush()
    os.fsync(file.fileno())


def deliver(out,raw,sha,frame,duration,size=None):
    from .flow import verify_media
    # 只清理本次持有的临时文件。用硬链接一次性占用最终名称，不替换竞争者。
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix="."+out.stem+"-",suffix=out.suffix) as file:
        stage=Path(file.name)
        write_stage(file,raw)
        need(stage.stat().st_size==len(raw) and digest(stage)==sha,"本机暂存媒体长度或摘要不符")
        verify_media(stage,"i2v" if frame else "t2i",frame,duration,size=size)
        if not frame:
            from PIL import Image
            with Image.open(stage) as im:
                need(im.format==("PNG" if out.suffix==".png" else "JPEG") and abs(im.width/im.height-9/16)<.02,"首帧格式或比例不符")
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


def offline_plan(plan,action):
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
    return scope,jobs,frames


def native_plan(plan,ident,action):
    from .flow import verify_media
    cfg=config()
    scope={k:plan[k] for k in ("account","slug","project","profile","version")}
    validation=plan["purpose"]=="validation"
    jobs=plan["jobs"]
    i2v=[j for j in jobs if j.get("mode")!="t2i"]
    need(plan["version"]==flow_node.LIVE and plan["slug"]==cfg["slug"]==Path.cwd().name and not cfg.get("fixture") and
         re.fullmatch(r"[a-z0-9-]+",plan["slug"]) and flow_node.uuid(plan["project"]) and
         all(re.fullmatch("[0-9a-f]{64}",plan[k]) for k in ("account","profile")) and
         set(plan)==set(scope)|{"account_cap","budget","limit","purpose","jobs"}|(set() if validation else {"commercial","generation_allowed"}) and
         all(type(plan[k])==int for k in ("account_cap","budget","limit")) and
         0<len(jobs)==len({j["id"] for j in jobs})<=plan["limit"] and
         len(i2v)==len({j.get("shot") for j in i2v}) and
         sum(j["quote"] for j in jobs)<=plan["budget"]<=plan["account_cap"],"计划、次数或预算不符")
    if validation:
        need(cfg==dict(slug=plan["slug"],purpose="validation") and action in ("image","video","recover","source")
             and plan["limit"]==len(jobs)==2 and [j["mode"] for j in jobs]==["t2i","i2v"]
             and jobs[1]["model"]=="omni-1.2" and jobs[1]["duration"]==3 and plan["budget"]<=10,
             "限额验收材料禁止进入制作流程")
    else:
        need(plan["purpose"]=="production" and not cfg.get("purpose") and plan["commercial"] is True
             and plan["generation_allowed"] is True,"缺少生产用途和许可")
    approval("flow-budget",plan,("user",))
    if "architecture" in cfg and action not in ("recover","source"):
        from .architecture import cards,flow_check
        cards(cfg)
        flow_check(cfg,jobs)
    still={}
    for j in jobs:
        image=j["mode"]=="t2i"
        check_history(j["history"],j["history"]["facts"])
        need(set(j)=={"id","shot","mode","model","quote","history","prompt","count"} |
             (set() if image else {"duration","resolution"}) and
             all(re.fullmatch(r"[\w-]+",j[k]) for k in ("id","shot")) and
             type(j["count"])==int and j["count"]==1 and type(j["quote"])==int and
             j["prompt"].strip() and not re.search(r"https?://|/Users/|/Volumes/|sk-|password|api.key|token|cookie|[@\r\n\x00]",j["prompt"],re.I),
             "任务字段、数量或提示不符")
        if image:
            need(j["model"]=="nano-3" and j["quote"]==0 and
                 (j["shot"] not in still or not validation and still[j["shot"]]["history"]==j["history"]),
                 "仅限日配额单图")
            still[j["shot"]]=j
        else:
            need(j["mode"]=="i2v" and j["shot"] in still and still[j["shot"]]["history"]==j["history"]
                 and j["quote"]>0 and type(j["duration"])==int and
                 ((j["model"]=="omni-1.2" and 3<=j["duration"]<=15 and j["resolution"]=="720p") or
                  (j["model"]=="veo-lite" and j["duration"] in (4,6,8) and j["resolution"]=="default")),
                 "模型、时长或同镜首图不符")
    job=next((j for j in jobs if j["id"]==ident),None)
    need(job and (job["mode"]!="t2i" or still[job["shot"]]==job) and
         action in (("image" if job["mode"]=="t2i" else "video"),"recover","reuse","check","source"),"模式或编号不符")
    def original(j):
        doc=execute(plan,j["id"],"source")
        verify_media(local(doc["path"]),"t2i")
        return doc
    frame={}
    if action!="source" and job!=next(iter(still.values())):
        first=original(next(iter(still.values())))
        if validation:
            inspection=read(local("reviews/flow-inspection.json"))
            need(inspection==dict(plan=key(plan),image=key(first),decision="PASS"),"须先检查本次图像并绑定原单")
        else:
            approval("flow-first",first)
        if job["mode"]=="i2v":
            group=[original(j) for j in still.values()]
            if not validation:
                approval("flow-group",group)
            frame=next(f for f in group if f["shot"]==job["shot"])
    return scope,[job],[frame]


def risk_decision(plan,ident,binding,job,action):
    name="flow-risk-"+ident
    if action=="risk":
        start=int(time.time())
        return flow_node.risk_terms(binding,job,ident,key(plan),start,start+1800)
    terms=read(local(f"reviews/{name}.json"))
    issued,end=terms["issued_at"],terms["expires_at"]
    need(key(terms)==key(flow_node.risk_terms(binding,job,ident,key(plan),issued,end)),"风险批准与当前委托不符")
    approval(name,terms,("user",))
    signed=read(local(f"reviews/{name}-user.json"))
    reference=signed["reference"]
    for other in ("flow-budget","flow-first","flow-group"):
        need(reference!=read(local(f"reviews/{other}-user.json"))["reference"],"风险批准须另有独立原始决定")
    grant=dict(job_id=ident,plan=key(plan),issued_at=issued,expires_at=end,
               reference=flow_node.fingerprint(reference),signature=signed["signature"])
    if action!="revoke":
        need(type(issued)==type(end)==int and 0<end-issued<=1800 and issued<=time.time()<end,
             "单次风险授权未生效、已过期或有效期超过三十分钟")
        flow_node.validate_risk(grant,binding,job)
    return grant


def execute(plan,ident,action,*,agent_centric=False):
    live=plan["version"]==flow_node.LIVE
    risk_action=action in ("risk","revoke")
    if risk_action or agent_centric:
        need(live and plan["purpose"]=="production" and (risk_action or action=="video"),
             "新版编辑器须有独立生产计划及新视频委托")
    if live:
        scope,chosen,frames=native_plan(plan,ident,"video" if risk_action else action)
        jobs=plan["jobs"]
    else:
        scope,jobs,frames=offline_plan(plan,action)
        chosen=jobs
    need(ident in {j["id"] for j in jobs},"镜号不在批准计划中")
    job,frame=next((j,f) for j,f in zip(chosen,frames) if j["id"]==ident)
    image=job["mode"]=="t2i"
    if live:
        scope=dict(scope,purpose=plan["purpose"])
    identity=key([scope,job,frame])
    base=local("assets/flow")
    base.mkdir(exist_ok=True,parents=True)
    out=local(base/(ident+(".png" if image else ".mp4")))
    db=sqlite3.connect(local(base/"videos.sqlite"))
    try:
        db.execute("CREATE TABLE IF NOT EXISTS videos(id TEXT PRIMARY KEY,identity TEXT UNIQUE,state TEXT,receipt TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS plans(body TEXT)")
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT body FROM plans ORDER BY rowid DESC LIMIT 1").fetchone()
        pending=db.execute("SELECT id FROM videos WHERE state NOT IN ('done','not_sent','refused')").fetchone()
        need(action=="source" or not pending or pending[0]==ident,"原单未决，禁止新增")
        stored=db.execute("SELECT identity,state,receipt FROM videos WHERE id=?",(ident,)).fetchone()
        recovering=bool(stored and stored[1]!="not_sent")
        expires=time.time()+1800 if live else quotation(scope,job,frame,identity,not recovering)
        if row:
            old=flow_node.distinct(row[0])
            added=jobs[len(old["jobs"]):]
            prior={j["shot"] for j in old["jobs"] if j["mode"]=="t2i"} if live and plan["purpose"]=="production" else set()
            replaced=bool(added) and all(j["mode"]=="t2i" and j["model"]=="nano-3" and j["quote"]==0 and j["shot"] in prior for j in added)
            need(key(old)==key(plan) or not pending and len(jobs)>len(old["jobs"]) and
                 (key(dict(plan,jobs=jobs[:len(old["jobs"])],**({} if live else dict(frames=frames[:len(old["frames"])]))))==key(old) or
                  replaced and 0<plan["limit"]-old["limit"]<=len(added) and
                  key(dict(plan,limit=old["limit"],jobs=jobs[:len(old["jobs"])]))==key(old)),
                 "仅可重审后在原额度内追加")
        if image and not recovering:
            need(all(db.execute("SELECT state FROM videos WHERE id=?",(p["id"],)).fetchone()==("done",)
                     for p in jobs if p["mode"]=="t2i" and p["shot"]==job["shot"] and p["id"]!=ident),
                 "旧首图未完成，禁止新增同镜替换单")
        need(not recovering or identity==stored[0],"原单身份冲突")
        previous=flow_node.distinct(stored[2]) if recovering and stored[2] else None
        if live:
            scope.pop("purpose")
        recorded_limit=plan["limit"]
        if previous and live and plan["purpose"]=="production" and type(previous.get("limit"))==int:
            limits={flow_node.distinct(r[0]).get("limit") for r in db.execute("SELECT body FROM plans")}
            if previous["limit"] in limits and previous["limit"]<=plan["limit"]:
                recorded_limit=previous["limit"]
        server={"project_id":scope["project"],"initial_frame":frame.get("media_id")}
        expected=dict(scope,shot=job["shot"],identity=identity,frame_id=frame.get("media_id"),frame_sha256=frame.get("sha256"),
                      cap=plan["account_cap"],budget=plan["budget"],limit=recorded_limit)
        binding=dict(expected,model=job["model"],duration=job.get("duration"))
        db.execute("CREATE TABLE IF NOT EXISTS risk_decisions(reference TEXT PRIMARY KEY,identity TEXT,grant TEXT,state TEXT)")
        grant=None
        if risk_action or agent_centric:
            need(not recovering and job["model"]=="omni-1.2" and re.fullmatch("[A-Za-z0-9_-]+",ident),
                 "只限未发出的 Omni 1.2 单条视频，旧单不得重发")
            grant=risk_decision(plan,ident,binding,job,action)
            if action=="risk":
                return grant
            need(not db.execute("SELECT 1 FROM risk_decisions WHERE reference=?",(grant["reference"],)).fetchone(),
                 "风险批准已撤销或已用过")
            db.execute("INSERT INTO risk_decisions VALUES (?,?,?,?)",(grant["reference"],identity,json.dumps(grant),
                       "revoked" if action=="revoke" else "reserved"))
            if action=="revoke":
                db.commit()
                return dict(state="revoked",job=ident)
        elif recovering and live:
            saved=db.execute("SELECT grant FROM risk_decisions WHERE identity=? AND state='reserved' ORDER BY rowid DESC LIMIT 1",
                             (identity,)).fetchone()
            if saved:
                grant=flow_node.distinct(saved[0])

        def checked(doc,dispute=False):
            expected_state="disputed" if dispute else "done"
            spent=job["quote"]
            if live:
                entry=dict(project_id=scope["project"],media_id=doc["media_id"])
                if image and doc["server"]=={}:
                    entry.update(model="BELUGA_THINKING_MED",aspect="IMAGE_ASPECT_RATIO_PORTRAIT")
                need(doc["catalog"]==entry and
                     doc["state"]==expected_state,"远端目录与原单不符")
                evidence=doc["server"]
                if image:
                    need(doc["suffix"] in (".png",".jpg",".jpeg") and (evidence=={} or
                         evidence==dict(project_id=scope["project"],model="BELUGA_THINKING_MED",
                         aspect="IMAGE_ASPECT_RATIO_PORTRAIT",count=1)),"静图回执不符")
                else:
                    spent=evidence["quoted_credits"]
                    request=evidence["request"]
                    need(type(spent)==int and 0<=spent<=job["quote"] and
                         all(server.get(k)==v and k in server for k,v in evidence.items() if k not in ("request","quoted_credits"))
                         and key(request)==key(dict(model={"omni-1.2":"omni_1_2_flash","veo-lite":"veo_3_1_lite"}[job["model"]],
                             mode="i2v",aspect="portrait",duration=job["duration"],count=1,
                             resolution="720p" if job["model"]=="omni-1.2" else request["resolution"]))
                         and request["resolution"] in (("720p",) if job["model"]=="omni-1.2" else (None,"default")),
                         "视频报价、回执或请求不符")
            need(isinstance(doc,dict) and all(doc.get(k)==v for k,v in binding.items())
                 and flow_node.uuid(doc.get("media_id")) and doc.get("order")==doc["media_id"]
                 and type(doc.get("before"))==type(doc.get("after"))==int
                 and (dispute or doc["before"]-doc["after"]==spent) and doc["after"]>=0
                 and re.fullmatch("[0-9a-f]{64}",doc.get("sha256","")) and isinstance(doc.get("server"),dict)
                 and (live or doc["server"].items()<=server.items()) and doc.get("state") in ("unverified",expected_state),
                 "扣费或原单不符")
            if grant:
                need(key(doc.get("risk"))==key(grant) and key(doc.get("quotes"))==key([spent,spent]),
                     "风险批准或两次界面报价不符")
            else:
                need("risk" not in doc and "quotes" not in doc,"原单缺少对应授权")
            return {k:doc[k] for k in (*binding,"media_id","order","before","after","server","state","sha256",*(["catalog"] if live else []),*(["suffix"] if image else []),*(["risk","quotes"] if grant else []))}
        def final(doc):
            return dict(doc,path=str(out),frame=frame.get("sha256"),job=key(job),history=key(job["history"]),
                        spent=doc["before"]-doc["after"],**(dict(purpose=plan["purpose"],max_credits=job["quote"]) if live else {}))
        if live and recovering and stored[1]=="disputed":
            raise ValueError("原单报价与余额差冲突，禁止重发或覆盖原记录")
        if live and recovering and stored[1]=="refused":
            raise ValueError("该任务已拒绝，禁止重发")
        if recovering and stored[1]=="done":
            doc=checked(previous)
            if image:
                out=local(out.with_suffix(doc["suffix"]))
            receipt=final(doc)
            need(key(receipt)==key(previous) and receipt["state"]=="done" and (live or receipt["server"]==server),"缓存缺原单")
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
        need(action==("recover" if recovering else ("image" if image else "video")),"仅能凭原单恢复，禁止重发")
        flow_node.admission(scope["version"],job["mode"])
        data=dict(expected,recover=recovering,job={k:job[k] for k in ("mode","model","duration","prompt","quote") if k in job})
        if grant:
            data["risk"]=grant
        if not recovering:
            need(not out.exists() and (not image or not any(local(out.with_suffix(ext)).exists() for ext in (".jpg",".jpeg"))),"输出已占用")
            data["expires"]=grant["expires_at"] if grant else expires
            if grant:
                need(grant==risk_decision(plan,ident,binding,job,action),"发送前决定已变化")
            db.execute("INSERT INTO plans VALUES(?)",(json.dumps(plan),))
            db.execute("INSERT OR REPLACE INTO videos VALUES(?,?,'unknown',NULL)",(ident,identity))
            db.commit()
        try:
            reply=transport(data)
        except NotSent:
            if not recovering:
                db.execute("UPDATE videos SET state='not_sent' WHERE id=?",(ident,))
                if grant:
                    db.execute("UPDATE risk_decisions SET state='not_sent' WHERE reference=?",(grant["reference"],))
                db.execute("DELETE FROM plans WHERE rowid=(SELECT MAX(rowid) FROM plans)")
                db.commit()
            raise
        if live and reply.get("state")=="not_sent":
            fingerprint=key([binding,data["job"]])
            need(not recovering and key(reply)==key(dict(binding,state="not_sent",binding=fingerprint)),
                 "节点预检证明不匹配，禁止重发")
            result=db.execute("UPDATE videos SET state='not_sent',receipt=? WHERE id=? AND identity=? AND state='unknown'",
                              (json.dumps(reply),ident,identity))
            need(result.rowcount==1,"原单状态已变化")
            if grant:
                db.execute("UPDATE risk_decisions SET state='not_sent' WHERE reference=?",(grant["reference"],))
            db.commit()
            raise NotSent("节点预检未通过，未发出生成，修正后仅可按原计划执行")
        if live and reply.get("state")=="refused":
            reason=reply["reason"]
            need(reason in ("direct_command","credit_cap") and type(reply["before"])==type(reply["after"])==int
                 and reply["before"]==reply["after"]>=0 and key(reply)==key(dict(binding,state="refused",
                 reason=reason,before=reply["before"],after=reply["after"])),"拒绝记录不符")
            result=db.execute("UPDATE videos SET state='refused',receipt=? WHERE id=? AND identity=? AND state='unknown'",
                              (json.dumps(reply),ident,identity))
            need(result.rowcount==1,"原单状态已变化")
            db.commit()
            raise ValueError(("当前 direct_command 在读价前拒绝" if reason=="direct_command" else "报价不可读或超限")+
                             "，余额未变，禁止重发")
        if grant and reply.get("state")=="disputed":
            before,after=reply["before"],reply["after"]
            price=reply["server"]["quoted_credits"]
            need(type(before)==type(after)==type(price)==int and min(before,after)>=0 and
                 before-after==reply["balance_delta"]!=price and previous is None,"争议单余额不符")
            # 身份、目录、媒体和报价沿用原核验；原始余额单独原样入账。
            conflict=checked(reply,dispute=True)
            conflict["balance_delta"]=before-after
            result=db.execute("UPDATE videos SET state='disputed',receipt=? WHERE id=? AND identity=? AND state='unknown'",
                              (json.dumps(conflict),ident,identity))
            need(result.rowcount==1,"原单状态已变化")
            db.commit()
            raise ValueError("报价与余额差冲突，原单已封存，禁止重发")
        doc=checked(reply)
        if image:
            out=local(out.with_suffix(doc["suffix"]))
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT identity,state,receipt FROM videos WHERE id=?",(ident,)).fetchone()
            need(current==(identity,"unknown",None),"原单状态已变化，只可按原单恢复")
        if previous:
            need(key(checked(previous))==key(doc),"恢复时原单已变化")
        state="received" if doc["state"]=="done" and (live or doc["server"]==server) else "unverified"
        db.execute("UPDATE videos SET state=?,receipt=? WHERE id=?",(state,json.dumps(doc),ident))
        db.commit()
        need(state=="received" and "media" in reply,"缺少服务端项目或首图证据，禁止重发")
        raw=base64.b64decode(reply["media"],validate=True)
        need(hashlib.sha256(raw).hexdigest()==doc["sha256"],"媒体原件摘要不符")
        deliver(out,raw,doc["sha256"],frame.get("path"),job.get("duration"),(720,1280) if live and job["model"]=="omni-1.2" else None)
        need(out.is_file() and not out.is_symlink() and digest(out)==doc["sha256"],"交付后文件变更，保留冲突并停止记账")
        receipt=final(doc)
        result=db.execute("UPDATE videos SET state='done',receipt=? WHERE id=? AND identity=? AND state='received' AND receipt=?",
                          (json.dumps(receipt),ident,identity,json.dumps(doc)))
        need(result.rowcount==1,"原单状态已变化，不重复记账")
        db.commit()
        return receipt
    finally:
        db.close()
