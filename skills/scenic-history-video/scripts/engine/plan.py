"""从锁轴清单切片，增量登记每章的直接和间接输入。"""
import re
import sys
import shutil
import subprocess
from pathlib import Path
from itertools import groupby
import PIL
from . import audio
from .common import PUBLIC,approval,fixture,font, VERSION, FF, local, config, read, save, digest, record, need, key, check

MANIFEST="render-manifest.json"


def migrate(old):
    """在隔离副本重建依赖，旧交付物和审批只作查证。"""
    need(not any(c.get("signature") for c in old.get("chunks",[])),"已有新版签名，请使用 --revise")
    need(not any(local(d["path"]).exists() for d in old.get("deliverables",[])),"请在不含交付文件的副本迁移")
    folder=local("render/history")/digest(MANIFEST)
    folder.mkdir(parents=True,exist_ok=True)
    for name in (MANIFEST,"design-tokens.json"):
        dst=folder/name
        if not dst.exists():
            shutil.copyfile(local(name),dst)
        need(digest(dst)==digest(name),"迁移快照不符")
    new=read(PUBLIC/"templates/render-manifest.json")
    tokens=read("design-tokens.json")
    version=old.get("version","v1")
    need(re.fullmatch(r"v[1-9]\d*",version),"请先核实旧版本号")
    new.update(profile=tokens["profile"],canvas=tokens["canvas"],version=f"v{int(version[1:])+1}",
               seed=old.get("seed",0),legacy=record(folder/MANIFEST))
    print("旧清单隔离",folder,"请按现分镜重新审核")
    return new


def main(args):
    cfg=config()
    mf=read(MANIFEST)
    if getattr(args,"migrate",False):
        mf=migrate(mf)
    need("chunks" in mf,"旧清单请在专用副本执行 plan --migrate")
    old=mf["chunks"]
    if old:
        need(args.revise and all("signature" in c for c in old),"先核查原清单，确认返修范围后用 --revise")
        folder=f"render/history/{digest(MANIFEST)}"
        save(folder+"/render-manifest.json",mf)
        original=Path("render/inputs")/(mf["inputs"]["design"]["sha256"]+".json")
        need(original.is_file(),"缺少旧参数快照")
        save(folder+"/design-tokens.json",read(original))
    design=read("design-tokens.json")
    need(design["profile"]=="scenic" and design["canvas"]==dict(width=1080,height=1920,fps=30),"画布冲突")
    save("render/inputs/"+digest("design-tokens.json")+".json",design)
    tts=read("tts/manifest.json")
    if not fixture(cfg):
        approval("voice",{p:digest(local("tts/"+p)) for p in ("manifest.json",tts["audio_wav"],tts["srt"])},("user",))
    total=round(tts["total_duration"]*30)
    segs=tts["segments"]
    starts={r["id"]:round(r["start"]*30) for r in segs}
    subs=[]
    for row in segs:
        for s in row["subtitles"]:
            a,b=round(s["start"]*30),round(s["end"]*30)
            need(0<=a<b<=total and b-a>=27 and len(s["text"])<=16 and (not subs or a>=subs[-1]["end"]), "请核对字幕锁轴")
            subs.append(dict(start=a,end=b,text=s["text"]))
    shots=cfg["shots"]
    total,inserts=audio.shift(shots,subs,total,starts)
    ids=set()
    for s in shots:
        name=s["id"]
        need(name not in ids and re.fullmatch("[A-Za-z0-9_-]+",name),"镜号重复或非法")
        ids.add(name)

    need(shots[0]["start"]==0,"首帧必须为零")
    for s,n in zip(shots,shots[1:]+[dict(start=total)]):
        s["end"]=n["start"]
        need(type(s["start"])==int and s["start"]<s["end"] and 0<=s.get("transition",0)<s["end"]-s["start"],"镜头时间错误")
    inputs=mf["inputs"]
    clip_audio=[(s,digest(local(s["file"]))) for s in shots if s.get("original_audio")]
    audio_key=key([digest("tts/manifest.json"),digest("tts/"+tts["audio_wav"]),cfg.get("voice_gain"),inserts,clip_audio,digest(audio.__file__)])
    track=local("render/audio")/audio_key
    audio.prepare(track,tts,cfg,subs,total,inserts)
    mf["audio"]["folder"]=str(track)
    for name in mf.get("engine_inputs",[]):
        inputs.pop(name,None)
    owned=set()
    def bind(name,path):
        inputs[name]=record(local(path))
        owned.add(name)
        return name
    bind("design","design-tokens.json")
    bind("scenic","scenic.json")
    bind("narration","tts/"+tts["audio_wav"])
    bind("srt","tts/"+tts["srt"])
    bind("timeline","tts/manifest.json")
    for name in ("reference.wav","aligned.srt","timing.json"):
        bind(name,track/name)
    for i,b in enumerate(cfg.get("bgm",[])):
        path=Path(b["file"])
        if path.is_symlink():
            from .remote import music_source
            original=music_source(path)
            need(digest(original)==b["sha256"],"曲目与授权版本不符")
            path=local("render/music")/(b["sha256"]+path.suffix)
            path.parent.mkdir(parents=True,exist_ok=True)
            if not path.exists():
                shutil.copyfile(original,path)
        need(digest(local(path))==b.get("sha256"),"曲目摘要不符")
        if not fixture(cfg):
            approval(f"music-{i}",b,("user",))
        bind(f"music{i}",path)
    assets=Path("assets/manifest.json")
    catalog={}
    if assets.exists():
        bind("assets",assets)
        catalog={item["path"]:item for item in read(assets)["assets"]}
    tools=dict(engine=VERSION,python=sys.version.split()[0],pillow=PIL.__version__,ffmpeg=subprocess.check_output([FF,"-version"],text=True).splitlines()[0])
    code=Path(__file__).parent
    tools["sources"]={f.name:digest(f) for f in code.glob("*.py") if f.name in ("common.py","render.py","plan.py","master.py","audio.py")}
    brush=cfg.get("brand",{}).get("brush","LxgwWenKai-Regular.ttf")
    tools["watermark_font"]=digest(font(brush,33).path)
    mf["tools"].update(tools)
    if not old:
        need(not mf.get("deliverables"),"已归档成片请先核对原清单")
    chunks=[]
    for num,group in groupby(shots,lambda s:s["chunk"]):
        group=list(group)
        a,b=group[0]["start"],group[-1]["end"]
        need(num==len(chunks)+1 and not group[0].get("transition"),"章节须连续，段首不能跨段叠化")
        cid=f"C{num:02}"
        deps={"design","reference.wav"}
        brand=cfg.get("brand",{})
        name=brand.get("font",design["subtitle"]["font"])
        data=dict(audio=str(track/"reference.wav"),shots=group,subtitles=[s for s in subs if s["start"]<b and s["end"]>a],font=digest(font(name,32).path),font_name=name,
                  code={k:v for k,v in tools["sources"].items() if k!="master.py"})
        for s in group:
            files=[s[k] for k in ("file","second","mask") if s.get(k)]+s.get("inputs",[])
            if "motion" in s:
                from .render import motion_module
                from .assets import registered
                layer=motion_module()
                motion_files=layer.bind(s,"scenic")
                files+=motion_files
                data["motion_sha256"]=digest(layer.__file__)
                for path in motion_files:
                    registered(local(path))
            if s["kind"]=="custom":
                files.append("custom.py")
            if s["kind"]=="map":
                need(s["map"] in ("history","osm"),"未知地图")
                meta=f"assets/{s['map']}_bounds.json"
                files+=[meta,*read(meta)["files"]]
                if s.get("cats"):
                    data["cats"]=brand["cats"]
                    files+=brand["cats"]
                files+=[p["file"] for p in s.get("stops",[]) if p.get("file")]
            if s["kind"]=="sequence":
                from .sandbox import scene_signature
                seq=read("render/gongbi_assets/manifest.json")[s["sequence"]]
                need(scene_signature(cfg["sandbox"],s["sequence"],seq["blender"])==seq["signature"],"三维输入已变，请复核并重出该镜")
                s["folder"]=seq["folder"]
                s["count"]=len(seq["hashes"])
                need(s["count"]==1 or s["count"]*2>=s["end"]-s["start"],"序列帧不足")
                for frame,sha in seq["hashes"].items():
                    need(digest(local(s["folder"])/f"{int(frame):05}.png")==sha,"序列摘要错误")
                data[s["id"]+"_signature"]=key(seq)
                s["hashes"]=seq["hashes"]
                files.append(s["folder"]+"/anchors.json")
            for file in files:
                if Path(file).suffix.lower() in (".mp4",".mov",".png",".jpg",".jpeg",".webp"):
                    generated=(file.startswith("render/gongbi_assets/qc/") or
                               s["kind"]=="map" and file in read(meta)["files"])
                    if not generated:
                        from .assets import registered
                        registered(local(file))
                if file in catalog:
                    need(digest(file)==catalog[file]["sha256"],"素材与台账摘要不符")
                    data.setdefault("credit_hashes",{})[file]=key(catalog[file])
                deps.add(bind("file-"+key(file)[:16],file))
        spec=f"render/inputs/{key(data)}.json"
        save(spec,data)
        deps.add(bind("shot-"+cid,spec))
        signature=key([a,b,{k:inputs[k] for k in sorted(deps)}])
        item=dict(id=cid,start=a,end=b,shots=[s["id"] for s in group],depends=sorted(deps),state="planned",output=None,review=None,signature=signature,spec=spec)
        if num<=len(old) and old[num-1]["signature"]==signature:
            item=old[num-1]
        else:
            print("待渲染",cid,a,b)
        chunks.append(item)
    mf.update(engine_inputs=sorted(owned),chunks=chunks,total_frames=total)
    mf["audio"].update(mode="narration",voice=tts.get("voice"),bgm=cfg.get("bgm",[]))
    mf.setdefault("old_photos",{}).update(appearances=[e for c in chunks for e in c.get("appearances",[])])
    before=Path(MANIFEST).read_bytes()
    save(MANIFEST,mf)
    try:
        check()
    except BaseException:
        Path(MANIFEST).write_bytes(before)
        raise
