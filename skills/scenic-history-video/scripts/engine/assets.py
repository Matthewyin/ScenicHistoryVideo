"""本机核对来源与隐私，视频转码只在生产节点执行。"""
import csv
import hashlib
import json
import math
import re
import stat
import subprocess
import unicodedata
import tempfile
import shutil
import os
from pathlib import Path
import numpy as np
from PIL import Image,ImageChops,ImageDraw,ImageOps
from .common import FF, approval, key, config, env, read, save, local, digest, record, need, ff, PROBE


def catalog(terms=None,paths=None):
    base=env(["PD_MATERIALS_ROOT"])["PD_MATERIALS_ROOT"]
    need(base and Path(base).is_dir(),"素材盘未挂载")
    root=Path(base)
    blocked=(root/"EXCLUDE.md").read_text().casefold()
    def norm(t):
        return re.sub(r"[^a-z0-9\u3400-\u9fff]","",unicodedata.normalize("NFKD",t).casefold())
    keys=[norm(t) for t in terms or [] if norm(t)]
    need(keys or paths,"需要检索词或相对路径")
    seen=set()
    with (root/"CATALOG.tsv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f,delimiter="\t"):
            rel=row["rel_path"]
            if paths and rel not in paths:
                continue
            if row["status"] not in ("OK","LOW_RES") or not row["license"].strip() or rel.casefold() in blocked:
                continue
            text=" ".join(row.values())
            if re.search(r"restored|noncommercial|cc[- ]?by[- ]?nc|仅限非商用",text,re.I):
                continue
            if keys and not any(k in norm(text) for k in keys):
                continue
            p=(root/rel).resolve()
            if p.is_relative_to(root.resolve()) and rel not in seen:
                seen.add(rel)
                yield row,p


def validate_rights(item):
    credit=item.get("credit",{})
    source=credit.get("source","")
    need(item.get("license_checked") is True and isinstance(source,str) and source.strip()
         and not re.search(r"待核|未知|未确认|占位|^unknown$|^pending$|^todo$|^placeholder$",source.strip(),re.I),"未冻结来源及使用许可")
    need(item.get("privacy_checked") is True or item.get("category")=="historical_photo" and
         item.get("photo_id") and item.get("privacy_exempt") is True,"缺少隐私核验")
    need(item.get("status","OK") in ("OK","LOW_RES") and
         not re.search(r"EXCLUDE|NONCOMMERCIAL|RESTORED|CC[- ]?BY[- ]?NC|禁止商用|仅限非商用",str(credit),re.I),"禁止使用该素材")


def registered(path, *, name=None, ledger=None):
    ledger=ledger or local("assets/manifest.json")
    need(ledger.is_file(),"无素材登记表")
    entries=[a for a in read(ledger)["assets"] if a["path"]==(name or str(path))]
    need(len(entries)==1,"素材未登记或路径重复")
    item=entries[0]
    validate_rights(item)
    need(item["sha256"]==digest(path),"登记后素材摘要已改变")
    return item


def check_metadata(path):
    if path.suffix.lower() in (".png",".jpg",".jpeg",".webp"):
        with Image.open(path) as im:
            need(im.format=={".jpg":"JPEG",".jpeg":"JPEG",".png":"PNG",".webp":"WEBP"}[path.suffix.lower()],"伪装的图片")
            im.load()
            need(not im.getexif() and not getattr(im,"text",{}) and
                 not any(k.lower() in ("exif","comment","description","xmp","icc_profile","photoshop") for k in im.info),
                 "请清除图片私有元数据")
        return
    info=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams","-show_format","-show_chapters","-of","json",path]))
    need(info.get("streams") and not info.get("chapters"),"不允许空轨或章节元数据")
    formats={".mp4":"mp4",".mov":"mov",".m4a":"m4a",".mp3":"mp3",".wav":"wav",".flac":"flac"}
    ext=path.suffix.lower()
    need(formats.get(ext) in info["format"]["format_name"].split(","),"容器和扩展名不符")
    kinds=[s.get("codec_type") for s in info["streams"]]
    need(kinds.count("video")==int(ext in (".mp4",".mov")) and kinds.count("audio")<=1,"音视频流与文件类别不符")
    for stream in info["streams"]:
        need(stream["codec_type"] in ("audio","video") and not stream.get("disposition",{}).get("attached_pic"),"不允许附加流")
    for obj in [info["format"],*info["streams"]]:
        for k,v in obj.get("tags",{}).items():
            allowed={"major_brand":r"[\w ]{1,8}","minor_version":r"\d+","compatible_brands":r"[a-zA-Z0-9 ]{1,64}",
                     "language":r"[a-z]{3}","handler_name":"VideoHandler|SoundHandler","vendor_id":r"(?:\[0\]){4}|appl",
                     "encoder":r"Lav[fFcC][0-9.]+(?: (?:libx264|aac|pcm_[a-z0-9]+))?"}
            need(k in allowed and re.fullmatch(allowed[k],v),"请移除容器或音视频流的非技术标签")


def clean_photo(a,p,candidate):
    with Image.open(p) as source:
        im=ImageOps.exif_transpose(source).convert("RGB")
    im=im.rotate(a.get("rotate",0),expand=True)
    if a.get("trim"):
        diff=ImageChops.difference(im,Image.new("RGB",im.size,im.getpixel((0,0))))
        box=diff.convert("L").point(lambda v:255 if v>24 else 0).getbbox()
        need(box,"未找到边界")
        im=im.crop(box)
    if a.get("crop"):
        im=im.crop(a["crop"])
    for box in a.get("boxes",[]):
        x,y,r,b=box["rect"]
        need(box["kind"] in ("face","plate") and 0<=x<r<=im.width and 0<=y<b<=im.height,"隐私框错误")
        crop=im.crop((x,y,r,b))
        step=max(6,round(min(crop.size)/4))
        tile=crop.resize(tuple(max(1,v//step) for v in crop.size),Image.Resampling.BILINEAR).resize(crop.size,Image.Resampling.NEAREST)
        im.paste(tile,(x,y))
    im.info.clear()
    im.save(candidate,quality=96)
    check_metadata(candidate)


def commit_photos(stage,outputs,previous):
    """项目锁内最后切换台账。只回滚本批创建的文件或替换过的旧副本。"""
    backups={}
    created=[]
    changed={}
    try:
        for target,candidate in outputs.items():
            local(target)
            if target in previous:
                need(digest(target)==previous[target],"提交前文件已变化，请先核对")
                if digest(candidate)==previous[target]:
                    continue
                backup=stage/("old-"+target.name)
                shutil.copy2(target,backup)
                backups[target]=backup
            else:
                for parent in reversed(target.parents):
                    if not parent.exists():
                        parent.mkdir()
                        created.append(parent)
                # 独占占用新文件名，防止预检后出现同名文件。
                with target.open("xb") as reserved:
                    changed[target]=[os.fstat(reserved.fileno())]
            changed.setdefault(target,[]).append(candidate.stat())
            os.replace(candidate,target)
    except BaseException:
        for target,owned in reversed(changed.items()):
            if not target.exists() or not any(os.path.samestat(target.lstat(),st) for st in owned):
                continue
            if target in backups:
                backups[target].rename(target)
            else:
                target.unlink()
        for folder in reversed(created):
            if not any(folder.iterdir()):
                folder.rmdir()
        raise


def prepare(items):
    need(items,"缺少净图清单")
    path=local("assets/manifest.json")
    contact=local("assets/contact.jpg")
    previous={f:digest(f) for f in (path,contact) if f.exists()}
    mf=read(path) if path in previous else {"assets":[]}
    entries={a["path"]:a for a in mf["assets"]}
    need(len(entries)==len(mf["assets"]),"台账存在重复路径")
    ids={a.get("source_sha256"):a.get("photo_id") for a in entries.values()}
    paths={a["rel_path"] for a in items if "rel_path" in a}
    sources={r["rel_path"]:(r,p) for r,p in catalog(paths=paths)} if paths else {}
    need(paths==sources.keys(),"所选文件不在允许清单中")
    batch=[]
    names={str(contact),str(path)}
    for a in items:
        validate_rights(a)
        target=local(a["path"])
        name=unicodedata.normalize("NFC",str(target)).casefold()
        need(target.parts[0]=="assets" and target.suffix in (".png",".jpg") and
             name not in names and str(target)==a["path"],"净图目标错误、重复或与系统文件冲突")
        names.add(name)
        if target.exists():
            sha=digest(target)
            need(str(target) in entries and entries[str(target)]["sha256"]==sha,"拒绝覆盖来源不明的文件")
            previous[target]=sha
        row,p=sources[a["rel_path"]] if "rel_path" in a else ({},local(a["source"]))
        need(p.resolve() not in (target.resolve(),contact.resolve(),path.resolve()),"原件与输出冲突")
        sha=digest(p)
        need(a.get("source_sha256")==sha,"原件摘要不符或未冻结")
        if a["category"]=="historical_photo":
            need(a["photo_id"] and ids.get(sha,a["photo_id"])==a["photo_id"],"底片编号冲突")
            ids[sha]=a["photo_id"]
        else:
            need(a.get("privacy_checked") is True and "boxes" in a,"请核查可辨人脸与车牌，登记坐标")
        batch.append((a,p,target,row))

    path.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent,prefix="prepare-") as tmp:
        stage=Path(tmp).resolve().relative_to(Path.cwd())
        board=Image.new("RGB",(960,300*((len(items)+2)//3)),"#ece6d9")
        outputs={}
        for j,(a,p,target,row) in enumerate(batch):
            candidate=stage/f"{j}{target.suffix}"
            clean_photo(a,p,candidate)
            need(digest(p)==a["source_sha256"],"净图处理期间原件已变化")
            sha=digest(candidate)
            need(target not in previous or previous[target]==sha,"新版净图请使用新路径，保留原图")
            with Image.open(candidate) as saved:
                for box in a.get("boxes",[]):
                    ImageDraw.Draw(saved).rectangle(box["rect"],outline="red",width=4)
                saved.thumbnail((316,294))
                board.paste(saved,((j%3)*320,(j//3)*300))
            entries[str(target)]={**entries.get(str(target),{}),**{k:v for k,v in a.items() if k!="source"},
                                  "sha256":sha,"catalog":row}
            outputs[target]=candidate
        outputs[contact]=stage/contact.name
        board.save(outputs[contact],quality=94)
        check_metadata(outputs[contact])
        mf["assets"]=list(entries.values())
        board_sha=digest(outputs[contact])
        need(contact not in previous or previous[contact] in (mf.get("contact_sha256"),board_sha),
             "联系表未登记或已变动，请核对并另存原件")
        mf["contact_sha256"]=board_sha
        outputs[path]=stage/path.name
        save(outputs[path],mf)
        commit_photos(stage,outputs,previous)


def parse_rate(text):
    num,_,den=str(text or "").partition("/")
    need(num.isdigit() and den.isdigit() and int(num)>0 and int(den)>0,"视频帧率无效")
    return int(num)/int(den)


def probe_mp4_video(path):
    need(path.suffix==".mp4" and not path.is_symlink() and path.is_file(),"Flow 视频须为普通 mp4 文件")
    info=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams","-show_format","-show_chapters","-of","json",path]))
    streams=info.get("streams") or []
    need(streams and not info.get("chapters") and "mp4" in info.get("format",{}).get("format_name","").split(","),
         "容器格式或章节元数据非法")
    kinds=[s.get("codec_type") for s in streams]
    need(kinds.count("video")==1 and kinds.count("audio")<=1 and
         all(s.get("codec_type") in ("audio","video") and not s.get("disposition",{}).get("attached_pic") for s in streams),
         "音视频流与文件类别不符")
    v=next(s for s in streams if s["codec_type"]=="video")
    width,height=int(v.get("width",0)),int(v.get("height",0))
    duration=float(v.get("duration") or info["format"].get("duration") or 0)
    nb_frames=int(v.get("nb_frames") or 0)
    avg_fps=parse_rate(v.get("avg_frame_rate"))
    r_fps=parse_rate(v.get("r_frame_rate"))
    need(width>0 and height>0 and duration>0 and nb_frames>0,"视频尺寸、时长或帧数无效")
    return width,height,duration,nb_frames,avg_fps,r_fps


def decode_rgb_frames(path,expected_frames):
    size=72*128*3
    res=subprocess.run([FF,"-nostdin","-v","error","-xerror","-err_detect","explode","-i",str(path),
                        "-an","-vf","scale=72:128","-fps_mode","passthrough","-f","rawvideo","-pix_fmt","rgb24","-"],
                       capture_output=True)
    need(res.returncode==0 and len(res.stdout)==expected_frames*size,"视频解码或帧数异常")
    return np.frombuffer(res.stdout,dtype=np.uint8).reshape(expected_frames,72*128,3).astype(np.int16)


def frame_timestamps(path,expected_frames):
    out=subprocess.check_output([PROBE,"-v","error","-select_streams","v:0",
                                 "-show_entries","frame=best_effort_timestamp_time","-of","csv=p=0",path],text=True)
    values=[]
    for line in out.splitlines():
        cell=line.split(",")[0].strip()
        if not cell:
            continue
        try:
            t=float(cell)
        except ValueError:
            need(False,"视频帧时间戳不可解析")
        need(math.isfinite(t),"视频帧时间戳非法")
        values.append(t)
    need(len(values)==expected_frames and all(a<b for a,b in zip(values,values[1:])),"视频帧数或单调时间戳异常")
    base=values[0]
    return [t-base for t in values]


def snapshot_file(source,target,expected_sha):
    need(isinstance(expected_sha,str) and re.fullmatch("[0-9a-f]{64}",expected_sha),"视频原件未登记或摘要不符")
    sha=hashlib.sha256()
    flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)
    try:
        fd=os.open(source,flags)
    except OSError as err:
        raise ValueError("无法安全打开普通视频原件") from err
    with os.fdopen(fd,"rb") as src:
        info=os.fstat(src.fileno())
        need(stat.S_ISREG(info.st_mode),"视频原件须为普通文件")
        with target.open("xb") as out:
            while block:=src.read(1024*1024):
                sha.update(block)
                out.write(block)
        end=os.fstat(src.fileno())
        need((info.st_size,info.st_ctime_ns)==(end.st_size,end.st_ctime_ns),"读取期间源视频发生变化")
    need(sha.hexdigest()==expected_sha,"视频原件未登记或摘要不符")
    target.chmod(0o400)
    return target


def verify_flow_identity(ident,source_sha):
    from .release import license_scope
    need(isinstance(ident,dict) and bool(ident),"Flow 原单身份缺失")
    legacy=ident.get("legacy") is True
    expected_keys={"shot","sha256","history","receipt","legacy"} if legacy else {"job","shot","sha256","history","receipt"}
    need(set(ident)==expected_keys and isinstance(ident["shot"],str) and re.fullmatch(r"[\w-]+",ident["shot"]) and
         (legacy or isinstance(ident["job"],str) and re.fullmatch(r"[\w-]+",ident["job"])) and
         all(isinstance(ident[k],str) and re.fullmatch("[0-9a-f]{64}",ident[k]) for k in ("sha256","history","receipt")) and
         ident["sha256"]==source_sha,"Flow 原单身份字段或摘要不符")
    receipt_path=local(f"reviews/release-{ident['shot']}.json")
    need(receipt_path.is_file(),"缺少原单脱敏副本")
    doc=read(receipt_path)
    need(isinstance(doc,dict) and key(doc)==ident["receipt"],"原单、凭证或历史信息变更")
    if legacy:
        actual=doc.get("actual",{})
        history=doc.get("history",{})
        license_scope(doc,actual,config())
        need(isinstance(actual,dict) and isinstance(history,dict) and key(history)==ident["history"] and
             actual.get("rights") is True and actual.get("approved") is True and actual.get("dispute") is False and
             doc.get("evidence_sha256") and doc.get("license_record") and
             all(actual.get(k)==doc.get("expected",{}).get(k) for k in ("shot","period","direction","facts","model","source","frame","sha256","rights")) and
             all(actual.get(k)==history.get(k) for k in ("period","direction","facts")) and
             actual.get("shot")==ident["shot"] and actual.get("sha256")==source_sha,"旧档来源或使用范围不符")
        scope="flow-legacy-"+ident["shot"]
    else:
        need(doc.get("shot")==ident["shot"] and doc.get("sha256")==source_sha and doc.get("history")==ident["history"] and
             doc.get("state")=="done" and doc.get("order") and doc.get("account") and doc.get("profile") and
             doc.get("project") and doc.get("media_id") and doc.get("model") and
             re.fullmatch("[0-9a-f]{64}",doc.get("frame") or ""),"生成物原单或首帧证据不完整")
        if doc.get("version")=="0.121.0":
            server=doc.get("server",{})
            catalog_doc=doc.get("catalog",{})
            need(doc.get("purpose")=="production" and doc["order"]==doc["media_id"] and
                 catalog_doc.get("project_id")==doc["project"] and catalog_doc.get("media_id")==doc["media_id"] and
                 all(type(doc.get(k))==int for k in ("before","after","spent","max_credits")) and
                 doc["before"]-doc["after"]==doc["spent"]<=doc["max_credits"] and
                 doc.get("frame_id") and server.get("request",{}).get("mode")=="i2v" and
                 server.get("quoted_credits")==doc["spent"] and
                 server.get("project_id",doc["project"])==doc["project"] and
                 server.get("initial_frame",doc["frame_id"])==doc["frame_id"],"非生产原单或计费首帧记录冲突")
        else:
            need(doc.get("frame_id") and doc.get("server")=={"project_id":doc["project"],"initial_frame":doc["frame_id"]} and
                 doc["order"]==doc["media_id"],"视频原单未核实服务端项目及首帧")
        scope="flow-use-"+ident["job"]
    approval(scope,doc)


def video(item):
    validate_rights(item)
    station={k:item[k] for k in ("route","stop") if k in item}
    need(not station or len(station)==2 and all(isinstance(v,str) and v.strip() for v in station.values()),
         "漫步实景须同时登记路线和站点")
    src,dst=local(item["source"]),local(item["path"])
    need(src!=dst and dst.suffix==".mp4" and src.parts[0]==dst.parts[0]=="assets" and not src.is_symlink() and src.is_file(),
         "视频路径错误")
    has_flow="flow_identity" in item
    flow_id=item.get("flow_identity")
    has_upscale="upscale_source" in item or "upscale_sha256" in item
    up=None
    if has_flow:
        need(src.suffix==".mp4","Flow 原视频须为普通 mp4 文件")
        verify_flow_identity(flow_id,item.get("source_sha256"))
        if has_upscale:
            need("upscale_source" in item and "upscale_sha256" in item and
                 isinstance(item["upscale_source"],str) and item["upscale_source"].strip() and
                 isinstance(item["upscale_sha256"],str) and re.fullmatch("[0-9a-f]{64}",item["upscale_sha256"]),
                 "升格源路径与摘要须成对提供")
            up=local(item["upscale_source"])
            need(up.parts[0]=="assets" and str(up)==item["upscale_source"] and up not in (src,dst) and
                 up.suffix==".mp4" and not up.is_symlink() and up.is_file(),
                 "升格视频路径或类型不符")
    else:
        need(not has_upscale,"非 Flow 视频禁止绑定升格源")
    need(not dst.exists() and not dst.with_suffix(".json").exists(),"目标已存在，请递增文件名")
    dst.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        snap_dir,out_dir=Path(tmp)/"snap",Path(tmp)/"out"
        snap_dir.mkdir(mode=0o700)
        out_dir.mkdir(mode=0o700)
        snap_src=snapshot_file(src,snap_dir/("src"+src.suffix),item.get("source_sha256"))
        snap_up=snapshot_file(up,snap_dir/"up.mp4",item["upscale_sha256"]) if up is not None else None
        encode_src=snap_src
        if has_flow:
            sw,sh,sd,sf,savg,sr=probe_mp4_video(snap_src)
            if snap_up is not None:
                uw,uh,ud,uf,uavg,ur=probe_mp4_video(snap_up)
                need((uw,uh)==(1080,1920) and sh>sw>0 and uw>sw and uh>sh and
                     sf==uf and abs(savg-uavg)<1e-3 and abs(sr-ur)<1e-3 and abs(sd-ud)<.08,
                     "升格视频分辨率、帧数、帧率或时长与原单不符")
                ts_src,ts_up=frame_timestamps(snap_src,sf),frame_timestamps(snap_up,uf)
                need(max(abs(a-b) for a,b in zip(ts_src,ts_up))<.01,"升格视频逐帧时间戳与原单不符")
                means=np.abs(decode_rgb_frames(snap_src,sf)-decode_rgb_frames(snap_up,uf)).mean(axis=1)
                need(float(means.max())<12,"升格视频逐帧画面与原单不符")
                encode_src=snap_up
        else:
            check_metadata(snap_src)
        candidate=out_dir/dst.name
        frames=encode_video(item,encode_src,candidate)
        check_metadata(candidate)
        need(not dst.exists() and not dst.with_suffix(".json").exists(),"输出路径被占用")
        os.replace(candidate,dst)
    path=local("assets/manifest.json")
    ledger=read(path) if path.exists() else {"assets":[]}
    entry=dict(**record(dst),source_sha256=item["source_sha256"],category="video",**station,
               credit=item["credit"],privacy_checked=True,license_checked=True,frames=frames,
               speed=item.get("speed",1),settings=key(item))
    if flow_id:
        entry["flow_identity"]=flow_id
    if up is not None:
        entry["upscale_source"]=str(up)
        entry["upscale_sha256"]=item["upscale_sha256"]
    ledger["assets"]=[a for a in ledger["assets"] if a["path"]!=str(dst)]+[entry]
    save(path,ledger)
    save(dst.with_suffix(".json"),entry)


def encode_video(item,src,dst):
    from .render import ENCODE
    speed=float(item.get("speed",1))
    need(.5<=speed<=2,"仅支持 0.5 至 2 倍速")
    filters=[]
    if item.get("crop"):
        x,y,w,h=map(int,item["crop"])
        filters.append(f"crop={w}:{h}:{x}:{y}")
    filters.extend([f"setpts=(PTS-STARTPTS)/{speed}","fps=30","scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv","setsar=1","setparams=range=tv:colorspace=bt709:color_trc=bt709:color_primaries=bt709"])
    audio=["-af",f"asetpts=PTS-STARTPTS,atempo={speed}","-ar",48000,"-ac",2,"-c:a","aac"] if item.get("original_audio") else ["-an"]
    ff("-i",src,"-map_metadata",-1,"-vf",",".join(filters),*ENCODE,*audio,dst)
    streams=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams","-of","json",dst]))["streams"]
    need(streams[0]["avg_frame_rate"]=="30/1" and bool(item.get("original_audio"))==any(t["codec_type"]=="audio" for t in streams),"标准化失败")
    if item.get("original_audio"):
        need(abs(float(streams[0]["duration"])-float(streams[1]["duration"]))<.08,"音画时长偏差")
    need(all(streams[0].get(k)==v for k,v in dict(color_range="tv",color_space="bt709",color_transfer="bt709",color_primaries="bt709").items()),"视频色彩标记错误")
    return int(streams[0]["nb_frames"])


def main(args):
    if args.action=="search":
        rows=[r for r,p in catalog(args.terms)]
        save("research/candidates.json",rows)
        print(len(rows),"条候选，需核对原题注及许可")
    elif args.action=="prepare":
        prepare(config()["photos"])
    else:
        for item in config()["videos"]:
            video(item)
