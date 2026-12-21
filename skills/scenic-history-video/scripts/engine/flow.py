"""本机签核与防重复。真实调用只走受核版本的远端入口。"""
import base64
import hashlib
import json
import re
import sqlite3
import subprocess
import time
from pathlib import Path
from .common import approval,config,digest,key,local,need,read,save,PROBE


def remote(payload):
    raise ValueError("缺少已验证的账户身份、服务端限额与原单对账接口，禁止生产提交")


def validate(plan):
    need(plan["version"]=="0.120.0" and re.fullmatch(r"[a-z0-9-]+",plan["slug"]) and
         re.fullmatch(r"[a-f0-9-]{36}",plan["project"]) and re.fullmatch(r"[\w-]+",plan["profile"]),"版本、项目或登录档案异常")
    if "account" in plan:
        need(re.fullmatch("[0-9a-f]{64}",plan["account"]) and type(plan.get("account_cap"))==int
             and plan["account_cap"]>=plan["budget"],"账户摘要或账户硬限额无效")
    jobs=plan["jobs"]
    need(len({(j["shot"],j["mode"]) for j in jobs})==len(jobs),"同镜同模式禁止重复申请")
    need(all(type(plan[k])==int and plan[k]>=0 for k in ("budget","limit")) and
         0<len(jobs)<=plan["limit"] and len({j["id"] for j in jobs})==len(jobs),"次数越界或重复")
    still={}
    for j in jobs:
        need(re.fullmatch(r"[\w-]+",j["id"]) and re.fullmatch(r"[\w-]+",j["shot"]) and
             j["prompt"].strip() and not re.search(r"https?://|/Users/|/Volumes/|sk-|password|api.key|token|cookie|\n",j["prompt"],re.I)
             and type(j["quote"])==int and j["quote"]>=0 and j["history"],"请求参数非法")
        if j["mode"]=="t2i":
            need(j["model"]=="nano-3" and j["quote"]==0 and j["shot"] not in still,"只接受核价零点的单张绢本图")
            still[j["shot"]]=j
        else:
            need(j["mode"]=="i2v" and j["shot"] in still and still[j["shot"]]["history"]==j["history"]
                 and j["model"] in ("veo-lite","omni-1.2") and j["quote"]>0,"缺少同镜同版首帧或模型不符")
            if j["model"]=="omni-1.2":
                need(type(j["duration"])==int and 3<=j["duration"]<=15,"时长超出模型限制")
    need(sum(j["quote"] for j in jobs)<=plan["budget"],"整组报价超预算")
    return still


def verify_media(path,mode,frame=None,duration=None,*,size=None):
    if mode=="t2i":
        from PIL import Image
        with Image.open(path) as im:
            need(im.format in ("PNG","JPEG") and im.height>im.width,"首帧非竖图")
            im.verify()
        with Image.open(path) as im:
            im.load()
    else:
        from PIL import Image,ImageChops,ImageStat
        from .common import FF
        meta=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams","-of","json",path]))
        videos=[s for s in meta["streams"] if s["codec_type"]=="video"]
        need(len(videos)==1 and videos[0]["height"]>videos[0]["width"] and float(videos[0]["duration"])>0,"视频结果无效")
        if size:
            need((videos[0]["width"],videos[0]["height"])==size,"视频尺寸不符")
        cmd=[FF,"-nostdin","-v","error","-xerror","-err_detect","explode","-i",str(path),"-an","-vf","scale=72:128","-fps_mode","passthrough","-f","rawvideo","-pix_fmt","rgb24","-"]
        result=subprocess.run(cmd,capture_output=True)
        size=72*128*3
        need(result.returncode==0 and len(result.stdout)==int(videos[0]["nb_frames"])*size and
             (duration is None or abs(float(videos[0]["duration"])-duration)<.1),"视频解码、帧数或时长异常")
        if frame:
            first=Image.frombytes("RGB",(72,128),result.stdout[:size])
            with Image.open(frame) as im:
                diff=ImageChops.difference(first,im.convert("RGB").resize(first.size))
            need(max(ImageStat.Stat(diff).mean)<18 and max(ImageStat.Stat(diff).rms)<35,"视频首帧与批准图明显不符")


def legacy(expected,actual):
    fields=("shot","period","direction","facts","model","frame","sha256","rights","source")
    need(all(expected[k] and expected[k]==actual[k] for k in fields),"历史资产身份错配")
    need(actual["rights"] is True and actual.get("approved") is True and actual.get("dispute") is False,"旧片许可、次数或核准记录须补证")


def execute(plan,ident,action):
    still=validate(plan)
    account=plan.get('account')
    job=next(j for j in plan["jobs"] if j["id"]==ident)
    folder=local("assets/flow")
    folder.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(local(folder/"calls.sqlite"))
    try:
        db.execute("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, plan TEXT, state TEXT, receipt TEXT)")
        db.execute("BEGIN IMMEDIATE")
        rows={i:(p,s,json.loads(r)) for i,p,s,r in db.execute("SELECT * FROM calls")}
        frozen=key(plan)
        db.execute("CREATE TABLE IF NOT EXISTS plans(hash TEXT PRIMARY KEY, body TEXT)")
        old=db.execute("SELECT body FROM plans ORDER BY rowid DESC LIMIT 1").fetchone()
        if old and key(json.loads(old[0]))!=frozen:
            prev=json.loads(old[0])
            need(plan["jobs"][:len(prev["jobs"])]==prev["jobs"] and len(plan["jobs"])>len(prev["jobs"])
                 and {k:v for k,v in prev.items() if k!="jobs"}=={k:v for k,v in plan.items() if k!="jobs"}
                 and all(s=="done" for _,s,_ in rows.values()),"只允许预算内追加并重审，原任务不可改")
        if not old:
            need(all(p==frozen for p,s,r in rows.values()),"旧单缺冻结计划，停止迁移")
        db.execute("INSERT OR IGNORE INTO plans VALUES (?,?)",(frozen,json.dumps(plan)))
        need(all(s=="done" or i==ident for i,(_,s,r) in rows.items()),"有未对账扣费，禁止继续")
        approval("flow-budget",plan,("user",))
        def result(j):
            p,state,r=rows[j["id"]]
            need(state=="done" and r["sha256"]==digest(local(r["path"])) and r["job"]==key(j),"素材未完成或被替换")
            return r
        first=next(iter(still.values()))
        frame=None
        if job!=first:
            approval("flow-first",result(first))
        if job["mode"]=="i2v":
            images=[result(j) for j in still.values()]
            approval("flow-group",images)
            frame=result(still[job["shot"]])
        if ident in rows and rows[ident][1]=="done":
            receipt=result(job)
            if action in ("reuse","check"):
                if account:
                    need(receipt.get("account")==account and receipt.get("project")==plan["project"] and receipt.get("profile")==plan["profile"] and receipt.get("order") and receipt.get("media_id"),"无可信原单")
                approval("flow-use-"+ident,receipt)
                if action=="check":
                    return receipt
                if account:
                    save("reviews/release-"+job["shot"]+".json",receipt)
                save(folder/(ident+".identity.json"),dict(shot=job["shot"],history=key(job["history"]),sha256=receipt["sha256"],receipt=key(receipt),job=ident))
            return receipt
        recover=ident in rows
        need(action==("audit" if recover else "submit"),"仅能对未决单查回执，不得重复提交")
        scope={k:plan.get(k) for k in ("slug","project","profile","account","version")}
        identity=key([scope,job,frame])
        safe_job={k:job[k] for k in ("mode","prompt","model","duration","quote") if k in job}
        payload=dict(identity=identity,account=account,cap=plan.get("account_cap"),job=safe_job,profile=plan["profile"],project=plan["project"],slug=plan["slug"],recover=recover,expires=0)
        if frame:
            data=local(frame["path"]).read_bytes()
            need(hashlib.sha256(data).hexdigest()==frame["sha256"],"核准首帧被替换")
            payload.update(frame=base64.b64encode(data).decode(),frame_sha256=frame["sha256"])
        if not recover:
            quote_path=local("reviews/flow-quote-"+ident+".json")
            need(quote_path.is_file(),"缺少逐单报价，核对摘要 "+identity)
            quote=read(quote_path)
            expected=identity if account else key([plan["slug"],plan["project"],job,frame])
            need(quote["identity"]==expected and type(quote["credits"])==int and quote["credits"]==job["quote"] and
                 0<=time.time()-quote["at"]<=300 and quote["reference"],"报价过期或错配 "+identity)
            payload["expires"]=quote["at"]+300
            payload["quote_id"]=quote["reference"]
            if account:
                need(re.fullmatch("[a-zA-Z0-9_-]{8,96}",quote["reference"]) and type(plan.get("account_cap"))==int,"缺原报价编号或账户上限")
            need(len(rows)<plan["limit"] and sum(r["spent"] for _,_,r in rows.values())+job["quote"]<=plan["budget"],"硬上限")
            db.execute("INSERT INTO calls VALUES (?,?,?,?)",(ident,frozen,"pending","{}"))
            db.commit()
        response=remote(payload)
        if account:
            need(all(response.get(k)==payload.get(k) for k in ("profile","account","project","frame_sha256"))
                 and response.get("order") and response.get("media_id") and response.get("model")==job["model"],"回执原单、媒体、项目、模型或账户不符")
        data=base64.b64decode(response["media"],validate=True)
        sha=hashlib.sha256(data).hexdigest()
        need(response["identity"]==identity and response["sha256"]==sha and response["before"]>=job["quote"] and
             response["before"]-response["after"]==job["quote"],"扣费或产物不符，冻结台账")
        path=local(folder/(ident+(".png" if job["mode"]=="t2i" else ".mp4")))
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        need(digest(path)==sha,"本地结果冲突")
        verify_media(path,job["mode"],local(frame["path"]) if frame else None,job.get("duration"))
        receipt=dict(job=key(job),identity=identity,frame=frame and frame["sha256"],sha256=sha,path=str(path),
                     spent=job["quote"],before=response["before"],after=response["after"],model=job["model"],shot=job["shot"])
        if account:
            receipt.update({k:response[k] for k in ("profile","account","project","order","media_id")},history=key(job["history"]))
        db.execute("UPDATE calls SET state='done',receipt=? WHERE id=? AND state='pending'",(json.dumps(receipt),ident))
        db.commit()
        return receipt
    finally:
        db.close()


def read_plan():
    from .flow_video import read as strict
    return strict(local("research/flow.json"))


def main(args):
    risk=getattr(args,"agent_centric",False)
    need(not risk or args.action=="video","新版编辑器只用于新视频单")
    if args.action in ("image","video","recover","risk","revoke"):
        from .flow_node import LIVE
        from .flow_video import execute as run
        need(local("research/flow.json").is_file(),"缺少已批计划，生产关闭")
        plan=read_plan()
        need(plan.get("version")==LIVE,"仅受核版本可用，旧版生产关闭")
        print(json.dumps(run(plan,args.shot,args.action,agent_centric=risk),ensure_ascii=False))
        return
    if args.action not in ("legacy","reuse"):
        raise ValueError("旧提交接口生产关闭，禁止重发")
    cfg=config()
    if args.action=="legacy":
        need(re.fullmatch(r"[\w-]+",args.shot),"镜号非法")
        doc=read(local("research/legacy-"+args.shot+".json"))
        old=doc["actual"]
        legacy(doc["expected"],old)
        need(doc["expected"]["shot"]==args.shot and digest(local(doc["frame"]))==old["frame"]
             and digest(local(doc["video"]))==old["sha256"] and digest(local(doc["evidence"]))==doc["evidence_sha256"],"旧档原件与记录不符")
        verify_media(local(doc["frame"]),"t2i")
        verify_media(local(doc["video"]),"i2v",local(doc["frame"]))
        need(doc.get("license_record") and all(old[k]==doc["history"][k] for k in ("period","direction","facts")),"授权或历史范围不符")
        from .release import license_scope
        license_scope(doc,old,cfg)
        approval("flow-legacy-"+args.shot,doc)
        save("reviews/release-"+args.shot+".json",doc)
        identity=dict(shot=args.shot,sha256=old["sha256"],history=key(doc["history"]),receipt=key(doc),legacy=True)
        save("assets/flow/"+args.shot+".identity.json",identity)
        print(json.dumps(identity))
        return
    plan=read_plan()
    need(plan.get("account") and plan["slug"]==cfg["slug"]==Path.cwd().name and not cfg.get("fixture"),"仅限本片生产工作区")
    handler=execute
    if "frames" in plan or plan.get("version")=="0.121.0":
        from .flow_video import execute as handler
    else:
        need(args.action=="reuse","须使用同项目既有首帧计划")
    print(json.dumps(handler(plan,args.shot,args.action),ensure_ascii=False))


def verify_release(shot):
    from .release import check_use
    check_use(shot)
    ident=shot["flow_identity"]
    need(ident["shot"]==shot["id"] and ident["history"]==key(shot["history"]),"使用范围已变化")
    if ident.get("legacy"):
        doc=read(local("research/legacy-"+shot["id"]+".json"))
        legacy(doc["expected"],doc["actual"])
        approval("flow-legacy-"+shot["id"],doc)
        need(key(doc)==ident["receipt"] and digest(local(doc["frame"]))==doc["actual"]["frame"]
             and digest(local(doc["video"]))==ident["sha256"]==doc["actual"]["sha256"]
             and key(doc["history"])==ident["history"] and doc["actual"]["shot"]==shot["id"]
             and digest(local(doc["evidence"]))==doc["evidence_sha256"],"旧档证明已变")
    else:
        plan=read_plan()
        need(plan["slug"]==config()["slug"]==Path.cwd().name,"项目不符")
        job=next(j for j in plan["jobs"] if j["id"]==ident["job"])
        handler=execute
        if "frames" in plan or plan.get("version")=="0.121.0":
            from .flow_video import execute as handler
        receipt=handler(plan,ident["job"],"check")
        need(ident["receipt"]==key(receipt) and key(job["history"])==ident["history"]
             and receipt["sha256"]==ident["sha256"] and receipt["shot"]==shot["id"],"生成物复用范围错误")
