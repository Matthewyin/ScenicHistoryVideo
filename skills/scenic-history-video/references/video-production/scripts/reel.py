"""新片本机配套工具。无生成、派发、审批、对外写入或原工程修改能力。"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

from project import read, sha, TEMPLATES
from reel_media import board, covers, local, mix, need, timing, Image, visual, TONE_ROLES

ROOT = Path(__file__).resolve().parents[1]
BRANCHES = ("scenic","archival","artifact","cooking")


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True,allow_nan=False).encode()).hexdigest()


def write(path,data):
    with path.open("x") as f:
        json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False)


def texts(row,fields):
    for k in fields.split():
        need(isinstance(row.get(k),str) and row[k].strip(), "须填 "+k)


def record(name):
    p = local(name)
    return dict(path=str(p),sha256=sha(p))


def index(job, query):
    demo = job["scope"]=="fixture"
    store = ROOT if demo else Path.home()/".local/state/video-production"
    directory = store/("fixtures-index" if demo else "library")
    need(not directory.is_symlink() and directory.resolve().parent==store,"目录不可为链接")
    if query is not None:
        need(query,"查询须限定范围")
        need(isinstance(query,dict) and all(isinstance(v,str) and v.strip() for v in query.values()) and set(query)<=set("kind topic era license version use branch source project".split()),"筛选字段不符")
        hits = []
        for p in sorted(directory.glob("*.json")):
            need(not p.is_symlink(),"记录不可为链接")
            doc = read(p)
            need(key(doc)==p.stem and doc["scope"]==job["scope"],"库记录损坏或混域")
            for row in doc["rows"]:
                item = dict(row,branch=doc["branch"],project=doc["project"])
                if all(v==item.get(k) or k=="topic" and v in item[k] for k,v in query.items()):
                    hits.append(item)
        return dict(matches=hits,notice="仅供参考，重新核查本片事实和用途许可。无命中不推断。")
    need(query is None and job["rows"],"查询须限定范围，入库须有记录")
    if not demo:
        need(job.get("publishIndex")=="本片真实记录已脱敏且获准跨片检索" and
             (Path("render-manifest.json").is_file() or job["branch"]=="archival" and Path("archival.json").is_file()),"不得写入测试或未授权记录")
        skill = {"scenic":"scenic-history-video","archival":"scenic-history-video","artifact":"artifact-teardown-video","cooking":"cooking-process-video"}[job["branch"]]
        installed = Path(os.environ.get("REEL_SKILL_DIR", Path.home()/".agents/skills"/skill)).expanduser()
        need(installed.is_absolute() and installed.name==skill and ROOT==(installed/"references/video-production").resolve() and
             not Path.cwd().is_relative_to(Path("/tmp").resolve()) and
             not re.search(r"(?i)(fixture|demo|test|样例|测试)",str(Path.cwd())), "测试环境不得写正式库")
        for name in ("scenic.json","teardown.json"):
            if Path(name).exists():
                cfg = read(local(name))
                need(not cfg.get("fixture") and cfg.get("purpose")!="validation","样件不可归档")
    rows = []
    for r in job["rows"]:
        kind = r["kind"]
        fields = "kind topic version source"
        files = "evidence"
        if kind=="case":
            fields += " verdict reason boundary origin"
            files += " original before after"
            need(r["verdict"] in ("正例","反例") and r["origin"] in ("主人明确","审查建议"),"区分建议和偏好")
            if r["origin"]=="主人明确":
                fields += " quote"
                files += " decision"
                texts(r,"quote decision")
                need(r["quote"].strip() in local(r["decision"]).read_text(),"偏好须逐字回查")
        elif kind in ("visual","sound"):
            fields += " era license use"
            files += " original sample"
            need("usage" in r,"缺真实使用记录，未知填 null")
        elif kind=="retro":
            need(all(k in r for k in ("wins","timeCause","ruling","reuse","cost","feedback")),"复盘缺项，未知填 null")
            if r["feedback"] is not None:
                files += " consent"
                texts(r,"feedback")
                need(r["feedback"] in local(r["evidence"]).read_text(),"缺反馈原文")
            if r["ruling"] is not None:
                files += " decision"
                texts(r,"ruling")
                need(r["ruling"] in local(r["decision"]).read_text(),"裁定缺原文")
        else:
            raise ValueError("未知记录类型")
        texts(r,fields)
        extra = {"retro":{"wins","timeCause","ruling","reuse","cost","feedback"},"sound":{"usage"},"visual":{"usage"}}
        need(set(r)==set((fields+" "+files).split())|extra.get(kind,set()),"只存规定字段，不存跨片审批")
        row = dict(r)
        for field in files.split():
            row[field] = record(r[field])
        if kind=="case":
            need(visual(row["before"])!=visual(row["after"]),"前后样本解码画面相同")
        rows.append(row)
    doc = dict(scope=job["scope"],project=str(Path.cwd()),branch=job["branch"],rows=rows)
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    dest = directory/(key(doc)+".json")
    if not dest.exists():
        import tempfile
        with tempfile.NamedTemporaryFile(dir=directory,mode="w") as f:
            json.dump(doc,f,ensure_ascii=False,indent=2,allow_nan=False)
            f.flush()
            try:
                os.link(f.name,dest)
            except FileExistsError:
                pass
    need(not dest.is_symlink() and read(dest)==doc,"回读失败")
    return dict(path=str(dest),count=len(rows))


def is_photo(row):
    cue = row.get("cue")
    return (row.get("archive") or row.get("photo_id") or row.get("category")=="historical_photo"
            or row.get("kind")=="historical_photo" or isinstance(cue,dict) and cue.get("type")=="原貌")


def check_scenic(shots, native, manifest):
    # 原分段与补列分别取证，任一来源命中即阻断。净图与原件按路径和内容摘要交叉核对。
    if not any(s.get("generate") for s in shots):
        return
    path = Path("assets/manifest.json")
    binding = manifest.get("inputs",{}).get("assets")
    if binding:
        need(record(path)==binding,"原清单绑定的素材台账已变化")
    photos = [a for a in read(local(path))["assets"] if is_photo(a)] if path.exists() else []
    old = manifest.get("old_photos",{})
    appearances = old.get("appearances",[])
    sources = photos + appearances + [dict(path=p) for p in old.get("supplements",[])]
    def normalized(p):
        return os.path.normpath(p).casefold()
    names = {normalized(a[k]) for a in sources for k in ("path","original_path") if a.get(k)}
    hashes = {a[k].lower() for a in sources for k in ("sha256","source_sha256") if a.get(k)}
    for a in photos:
        if not a.get("sha256") and a.get("path") and Path(a["path"]).is_file():
            hashes.add(sha(local(a["path"])))
    def registered(row):
        if is_photo(row) or any(str(row.get(k,"")).lower() in hashes for k in ("sha256","source_sha256")):
            return True
        paths = [row.get(k) for k in ("file","second","mask","path","image","first","last","original_path")]
        for name in paths + row.get("inputs",[]):
            if name and (normalized(name) in names or hashes and Path(name).is_file() and sha(local(name)) in hashes):
                return True
        return False
    for s,original in zip(shots,native):
        if not s.get("generate"):
            continue
        matched = (any(registered(row) for row in (original,s,s["generate"]))
                   or any(a.get("shot")==s["id"] or a.get("shot_id")==s["id"] for a in photos)
                   or any(s["start"]<=a["frame"]<s["end"] for a in appearances if "frame" in a))
        need(not matched, s["id"]+" 真照与文物禁生成")


def timeline(job, planning=False):
    branch = job["branch"]
    if "timeline" not in job:
        if planning and branch=="scenic":
            check_scenic(job["shots"],job["shots"],{})
        return job["shots"],[]
    name = job["timeline"]
    doc = read(local(name))
    files = [name]
    if branch=="scenic":
        files += [c["spec"] for c in doc["chunks"]]
        shots = [s for p in files[1:] for s in read(local(p))["shots"]]
    elif branch=="archival":
        shots = doc.get("plan",doc)["shots"]
    else:
        shots = doc["shots"]
    rows = []
    for i,s in enumerate(shots):
        ident = s.get("id") or s.get("photo_id") or f"S{i+1:02}"
        item = job["notes"].get(ident,{})
        need(item,"缺镜说明 "+ident)
        row = dict(item,id=ident,start=s["start"],end=s["end"])
        if branch=="scenic" and is_photo(s):
            row["archive"] = True
            if s.get("photo_id"):
                row["photo_id"] = s["photo_id"]
        if branch=="archival":
            row.update(image=s["path"],map=bool(s.get("map")))
            need(sha(local(s["path"]))==s["sha256"],"入选原照变更")
        rows.append(row)
    need(len(rows)==len(job["notes"]),"分镜表与补充列不一致")
    expected = doc.get("plan",doc).get("total_frames")
    need(expected is None or rows[-1]["end"]==expected,"原清单总帧数不符")
    if planning and branch=="scenic":
        check_scenic(rows,shots,doc)
    return rows,files


def frames(job, s):
    branch = job["branch"]
    spec = s.get("generate")
    if not spec:
        return dict(shot=s["id"],route={"artifact":"Blender","archival":"原件"}.get(branch,"原生素材"))
    need(branch in ("scenic","cooking") and not is_photo(s),"真照与文物禁生成")
    need(branch!="scenic" or spec.get("illustration")=="AI绢本示意","历史复原须单列示意，禁用档案原件")
    action = spec["action"]
    modes = {"scenic":{"历史行动":"first","历史定点复原":"pair"},
             "cooking":{"持续沸腾":"first","蒸汽":"first","流体":"first","落定":"pair","转姿":"pair"}}
    mode = modes[branch][action]
    need((mode=="pair")==bool(spec.get("last")), "定点须双帧，持续运动禁锁尾")
    texts(spec,"prompt model")
    need(type(spec["seconds"])==int and spec["seconds"]>0 and spec["resolution"].strip(),"时长或尺寸缺失")
    inputs = []
    sizes = []
    for k in (["first","last"] if mode=="pair" else ["first"]):
        img = record(spec[k])
        with Image.open(img["path"]) as im:
            sizes.append(im.size)
            img["pixels"] = hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()
        inputs.append(img)
    canvas = read(local("design-tokens.json"))["canvas"]
    w,h = sizes[0]
    need(w*canvas["height"]==h*canvas["width"],"关键帧须与本片画幅一致")
    need(len(set(sizes))==1 and len(set(i["pixels"] for i in inputs))==len(inputs),"输入尺寸不符或同图锁尾")
    request = dict(shot=s["id"],action=action,mode=mode,inputs=inputs,prompt=spec["prompt"],
                   model=spec["model"],seconds=spec["seconds"],resolution=spec["resolution"])
    result = dict(request=request,request_sha256=key(request),submit=False)
    if branch=="scenic":
        if mode=="pair":
            return dict(result,blocked="gflow 0.121.0 原入口不接尾图，改本地合成或核准替代方案")
        flow = read(local("research/flow.json"))
        need(flow["purpose"]=="production" and flow["version"]=="0.121.0" and flow["slug"]==Path.cwd().name,
             "非本片原生生产计划")
        jobs = [j for j in flow["jobs"] if j["shot"]==s["id"]]
        video, = [j for j in jobs if j["mode"]=="i2v"]
        image = [j for j in jobs if j["mode"]=="t2i"][-1]
        receipt = read(local(spec["receipt"]))
        need(receipt["sha256"]==inputs[0]["sha256"] and receipt["project"]==flow["project"]
             and receipt["job"]==key(image) and receipt["state"]=="done" and receipt["shot"]==s["id"]
             and receipt["path"]==spec["first"] and receipt["history"]==key(video["history"])
             and image["history"]==video["history"] and receipt["media_id"]==receipt["order"]
             and all(receipt[k]==flow[k] for k in ("account","profile","slug","version","purpose"))
             and receipt["catalog"]["media_id"]==receipt["media_id"] and receipt["catalog"]["project_id"]==flow["project"]
             and video["prompt"]==spec["prompt"] and video["model"]==spec["model"]
             and video["duration"]==spec["seconds"] and video["resolution"]==spec["resolution"]
             and video["count"]==1 and re.fullmatch(r"[\w-]+",video["id"]),"计划、首图原单或历史依据不符")
        need(flow["commercial"] is True and flow["generation_allowed"] is True and type(video["quote"])==int
             and 0<video["quote"]<=flow["budget"]<=flow["account_cap"],"缺许可或报价上限")
        need(video["model"]=="omni-1.2" and 3<=video["duration"]<=15 and video["resolution"]=="720p",
             "此入口仅对接原逐单 Omni 风险核对，其他模式不得提交")
        result.update(native=["scenic.py","flow","risk",video["id"]],media_id=receipt["media_id"],
                      plan=record("research/flow.json"),receipt=record(spec["receipt"]),blocked="仅供原入口本地核验，仍须原审批、逐单能力与实时读价")
        if spec.get("risk"):
            terms = read(local(spec["risk"]))
            need(terms["job_id"]==video["id"] and terms["plan"]==key(flow) and terms["frame_id"]==receipt["media_id"]
                 and terms["frame_sha256"]==inputs[0]["sha256"] and terms["max_credits"]==video["quote"]
                 and terms["issued_at"]<=time.time()<terms["expires_at"],"非当前原单或委托过期")
            result["risk"] = record(spec["risk"])
    else:
        result["run_veo"] = [s["id"],inputs[0]["sha256"],inputs[1]["sha256"] if mode=="pair" else None]
        if not spec.get("capability"):
            return dict(result,blocked="未知 run_veo 版本、能力或报价")
        cap = read(local(spec["capability"]))
        need(cap["request_sha256"]==key(request) and mode in cap["modes"] and cap["backend"]=="run_veo"
             and cap["version"].strip() and cap["expires"]>time.time() and cap["quote"] is not None
             and type(cap["quote"])==int and 0<cap["quote"]<=cap["remaining"] and
             record(cap["evidence"]["path"])==cap["evidence"],"能力、报价、余额或输入证据不符")
        result.update(capability=record(spec["capability"]),blocked="仅交原 run_veo 核账与验证，不具备提交权限")
    return result


def freeze(job, source, files):
    need(job["branch"]!="archival","老照片不走并审")
    texts(job,"stage version producer")
    need(job["stage"] in ("look","final","cover","pilot") or re.fullmatch(r"C[0-9]+",job["stage"]),"阶段不符")
    need(job["targets"] and all(isinstance(p,str) for p in job["targets"]),"缺审核原件")
    paths = [source,"design-tokens.json",*files,*job["targets"]]
    if job["stage"]=="final" or re.fullmatch(r"C[0-9]+",job["stage"]):
        need(any(Path(p).suffix.lower() in (".mp4",".mov",".mkv") for p in job["targets"]),"须绑定实际待审视频")
    if job["stage"] in ("look","pilot"):
        for name in (("tone","board") if job["stage"]=="look" else ("tone",)):
            proof = read(local(job[name]))
            need(proof["pages"] and not proof["missing"] and proof["kind"]==name and proof["design"]==sha(local("design-tokens.json"))
                 and proof["branch"]==job["branch"] and proof["scope"]==job["scope"], "缺镜、错板或设计版本不符")
            if name=="tone":
                # 定调可以早于锁轴，只核对代表镜身份和实际样张，其他镜变更不使定调失效。
                roles = TONE_ROLES[job["branch"]]
                refs = {r["id"]:r for r in job["shots"] if r.get("role") in roles}
                ids = {r["id"] for r in proof["shots"]}
                need(ids==refs.keys() and len(ids)==len(proof["shots"]) and
                     {r["role"] for r in refs.values()}==set(roles),
                     "代表镜与现版不符 "+str(sorted(ids ^ refs.keys())))
                for r in proof["shots"]:
                    current = refs[r["id"]]
                    need(current["role"]==r["role"] and current.get("image")==r["image"] and
                         sha(local(current["image"]))==r["sha256"],r["id"]+" 定调样张有变，与当前片单失配")
                if job["stage"]=="pilot":
                    need(proof["job"]==sha(local(source)),"代表镜片单已变")
            else:
                need(len(proof["shots"])==len(job["shots"]),"全片轴或看板已变")
                for current,shown in zip(job["shots"],proof["shots"]):
                    need(dict(current,sha256=sha(local(current["image"])))==shown,
                         current["id"]+" 全片轴或看板已变")
                need(proof["job"]==sha(local(source)),"全片轴或看板已变")
                need(proof["preview_sha256"]==sha(local(job["preview"])),"动态预演有变")
                paths.append(job["preview"])
            for row in proof["shots"]:
                need(sha(local(row["image"]))==row["sha256"],"样张有变")
                paths.append(row["image"])
            for p in proof["pages"]:
                need(record(p["path"])==p,"板面有变")
                paths.append(p["path"])
            paths.append(job[name])
    data = dict(branch=job["branch"],scope=job["scope"],project=str(Path.cwd()),stage=job["stage"],
                version=job["version"],producer=job["producer"],files=[record(p) for p in dict.fromkeys(paths)])
    return dict(data,digest=key(data))


def review(packet, reports):
    need(len(reports)==2,"缺少工程或审美独立意见")
    seen = {packet["producer"]}
    refs = set()
    for role,path in zip(("engineering","visual"),reports):
        r = read(local(path))
        texts(r,"reviewer reference provider")
        need(r["role"]==role and r["decision"]=="PASS" and r["digest"]==packet["digest"] and
             r["stage"]==packet["stage"] and r["version"]==packet["version"],"错岗、错版或未通过")
        doc = record(r["report"])
        need(doc["sha256"]==r["sha256"] and packet["digest"] in local(r["report"]).read_text()
             and "REEL "+role+" PASS "+packet["digest"] in local(r["report"]).read_text().splitlines()
             and r["reviewer"] not in seen and not {r["reference"],doc["sha256"]}&refs,
             "报告未绑定、重复来源或非独立")
        seen.add(r["reviewer"])
        refs.update([r["reference"],doc["sha256"]])
    return dict(digest=packet["digest"],status="两份记录匹配，仍须核原文、厂商和原审批")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices="find archive tone board timing mix covers frames freeze check".split())
    cli.add_argument("job")
    cli.add_argument("args",nargs="*")
    opt = cli.parse_args()
    cmd,args = opt.action,opt.args
    job = read(local(opt.job))
    branch = job["branch"]
    need(job["scope"] in ("production","fixture") and branch in BRANCHES and job["newFilm"] is True,"仅明确新片")
    if cmd in ("find","archive"):
        need(cmd!="find" or job.get("query"),"检索请限定范围")
        return index(job,job["query"] if cmd=="find" else None)
    design = read(local("design-tokens.json"))
    profile = design.get("profile","scenic" if branch=="archival" else "")
    need(profile.split("-")[0]==("scenic" if branch=="archival" else branch) and
         design["canvas"]==read(TEMPLATES/"design-tokens.json")[profile]["canvas"],"画幅或帧率错误")
    fps = design["canvas"]["fps"]
    files = []
    if cmd not in ("covers","freeze","check") or job.get("stage") in ("look","pilot"):
        shots,files = timeline(job,cmd=="frames")
        job["shots"] = shots
        total = 0
        for s in shots:
            texts(s,"id source action")
            a,b = s["start"],s["end"]
            need(type(a)==type(b)==int and a==total<b,"断轴或重叠")
            if branch=="archival":
                need(60<=b-a<=90 if s.get("map") else 120<=b-a<=180,"照片观察时间错误")
            if cmd=="timing":
                need(type(s["minimum"])==int and 0<s["minimum"]<=b-a,"锁定每镜最短时长")
            total = b
        need(total and len({s["id"] for s in shots})==len(shots),"缺镜或重号")
    if cmd=="check":
        need(len(args)==3,"须冻结包和两份独立意见")
        packet = freeze(job,opt.job,files)
        need(read(local(args[0]))==packet,"冻结文件已改变")
        checked = review(packet,args[1:])
        need(job["scope"]=="production","技术样件不可用于放行")
        return checked
    need(len(args)==1 and re.fullmatch(r"[\w-]+",args[0]),"指定新输出批号")
    folder = Path("work/reel")/args[0]
    need(folder.resolve().is_relative_to(Path.cwd()),"输出越界")
    folder.mkdir(parents=True)
    if cmd=="freeze":
        result = freeze(job,opt.job,files)
    elif cmd=="frames":
        result = dict(plans=[frames(job,s) for s in shots])
    elif cmd in ("tone","board"):
        result = board(job,fps,total,folder,cmd=="tone")
        result.update(kind=cmd,design=sha(local("design-tokens.json")),scope=job["scope"],branch=branch,job=sha(local(opt.job)),pages=[record(p) for p in sorted(folder.glob("*.png"))])
    elif cmd=="timing":
        result = timing(job,fps,total)
    elif cmd=="mix":
        result = mix(job,fps,total,folder)
    else:
        result = covers(job,design,folder)
    dest = folder/"result.json"
    write(dest,result)
    print(dest)
    need(not result.get("missing"),"缺镜 "+str(result.get("missing")))
    need(not any(p.get("blocked") for p in result.get("plans",[])),"禁止提交，详见逐镜输入计划")
    return result.get("digest")


if __name__=="__main__":
    os.umask(0o077)
    try:
        value = main()
        if value:
            print(json.dumps(value,ensure_ascii=False,indent=2))
    except Exception as exc:
        sys.exit("阻断 "+str(exc))
