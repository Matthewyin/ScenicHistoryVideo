"""整轨装配。德胜门的两遍线性响度链与老字号的插片避让。"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from PIL import Image
from .common import key, confirmed, fixture as is_fixture, SCRIPTS, FF, config, need, local, check, digest, read, save, record, ff, font
from .plan import MANIFEST
from .render import ENCODE, label


def mix(folder,track,cfg,total,dry):
    from .audio import premix as combine
    tracks=[] if dry else list(cfg.get("bgm",[]))
    need(dry or tracks,"无配乐须明确使用 --no-bgm")
    premix=track/"reference.wav"
    if tracks:
        avoid=[(s["start"],s["end"]) for s in cfg["shots"] if s.get("original_audio")]
        premix=folder/"mix.wav"
        combine(track/"reference.wav",premix,tracks,total,avoid)
    target="loudnorm=I=-14:TP=-1.5:LRA=7"
    def measure(af,args):
        res=subprocess.run([FF,"-nostdin","-nostats","-i",str(premix),"-af",af+":print_format=json",*args],capture_output=True,text=True,check=True)
        return json.loads(re.search(r'\{\s*"input_i".*?\}',res.stderr,re.S)[0])
    first=measure(target,["-f","null","-"])
    gain=-14-float(first["input_i"])
    if gain+float(first["input_tp"])>-1.5:
        ceiling=10**((-gain-1.9)/20)
        need(.0625<=ceiling<=1,"峰值过高，请先复听电平")
        fixed=folder/"limited.wav"
        ff("-i",premix,"-af",f"alimiter=limit={ceiling}:level=0:latency=1","-c:a","pcm_f32le",fixed)
        premix=fixed
        first=measure(target,["-f","null","-"])
    af=(f"{target}:measured_I={first['input_i']}:measured_LRA={first['input_lra']}:"
        f"measured_TP={first['input_tp']}:measured_thresh={first['input_thresh']}:"
        f"offset={first['target_offset']}:linear=true")
    second=measure(af,["-ar","48000","-ac","2","-c:a","pcm_s24le",str(folder/"normalized.wav")])
    save(folder/"loudnorm.json",dict(first=first,second=second))
    need(second["normalization_type"]=="linear","未实现线性归一，请检查原始动态范围")
    return folder/"normalized.wav"


def watermark(cfg,master,wm,folder):
    brand=cfg.get("brand",{})
    design=read("design-tokens.json")
    im=Image.new("RGBA",(1080,1920))
    box=design["safe"]["watermark"]
    face=font(brand.get("brush","LxgwWenKai-Regular.ttf"),brand.get("watermark_size",33))
    need(digest(face.path)==read(MANIFEST)["tools"]["watermark_font"],"水印字体已变化，重新核对派生版")
    text=brand.get("watermark","@"+brand.get("account","和二咪一起逛北京"))
    label(im,(box[2]-3,(box[1]+box[3])//2),text,face,box,design["colors"]["subtitle"]+"AC",design["colors"]["outline"]+"70",1,"rm")
    im.save(folder/"watermark.png")
    ranges=brand.get("hide",[])+[[s["start"],s["end"]] for s in cfg["shots"] if s.get("hide_watermark") or s.get("original_audio")]
    frozen=dict(font=Path(face.path).name,font_sha256=digest(face.path),size=face.size,text=text,box=box,
                hide=ranges,overlay_sha256=digest(folder/"watermark.png"),clean_sha256=digest(master))
    save(folder/"watermark.json",dict(inputs=frozen,signature=key(frozen)))
    enable="*".join(f"not(between(n,{int(a)},{int(b)-1}))" for a,b in ranges) or "1"
    graph=f"[1:v]format=rgba[wm];[0:v][wm]overlay=0:0:enable='{enable}'[v]"
    ff("-i",master,"-i",folder/"watermark.png","-filter_complex",graph,"-map","[v]","-map","0:a:0",*ENCODE,"-c:a","copy","-movflags","+faststart",wm)


def main(args):
    check()
    mf=read(MANIFEST)
    cfg=config()
    total=mf["total_frames"]
    track=local(mf["audio"]["folder"])
    fixture=is_fixture(cfg)
    cfg["shots"]=[]
    for chunk in mf["chunks"]:
        if not fixture:
            confirmed(chunk)
        need(chunk["output"] and digest(local(chunk["output"]["path"]))==chunk["output"]["sha256"],"分段缺失或摘要不符")
        cfg["shots"]+=read(chunk["spec"])["shots"]
    need(re.fullmatch("[a-z0-9-]+",cfg["slug"]),"短名非法")
    need(re.fullmatch("v[1-9][0-9]*",mf["version"]),"版本号不合法")
    n=int(mf["version"][1:])
    root=local("output/test" if fixture else "output")
    while (root/f"v{n}").exists() or list(Path(".").glob(f"*-成片-v{n}.mp4")) or any(f"-成片-v{n}." in d["path"] for d in mf["deliverables"]):
        n+=1
    version=f"v{n}"
    folder=root/version
    folder.mkdir(parents=True)
    chunks=folder/"chunks"
    chunks.mkdir()
    save(folder/"render-manifest.before.json",mf)
    save(folder/"design-tokens.json",read("design-tokens.json"))
    paths=[]
    for i,c in enumerate(mf["chunks"],1):
        path=chunks/f"chunk_{i:02}_video.mp4"
        shutil.copyfile(c["output"]["path"],path)
        paths.append("file 'chunks/"+path.name+"'")
    playlist=folder/"concat.txt"
    playlist.write_text("\n".join(paths)+"\n")
    name=cfg["slug"]+"-成片-"+version
    master=folder/(name+".mp4")
    wm=folder/(name+"-水印版.mp4")
    if not args.no_bgm:
        for i,music in enumerate(cfg.get("bgm",[])):
            music["file"]=mf["inputs"][f"music{i}"]["path"]
    audio=mix(folder,track,cfg,total,args.no_bgm)
    ff("-f","concat","-safe",0,"-i",playlist,"-i",audio,"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-ar",48000,"-ac",2,"-b:a","256k","-movflags","+faststart",master)
    for dest in (master,wm):
        shutil.copyfile(track/"aligned.srt",dest.with_suffix(".srt"))
    watermark(cfg,master,wm,folder)
    dry=["--no-bgm","--manifest",track/"timing.json"] if args.no_bgm else []
    subprocess.run([sys.executable,SCRIPTS/"qc_video_master.py","--video",master,"--chunks-dir",chunks,"--watermark-video",wm,"--expected-frames",str(total),"--sweetspot-dir",folder/"sweetspot","--json-out",folder/"qc.json",*dry],check=True)
    mf["tools"]["watermark_record"]=record(folder/"watermark.json")
    mf["version"]=version
    mf["audio"]["bgm"]=[] if args.no_bgm else cfg["bgm"]
    mf["old_photos"].update(master=str(master))
    for path in (master,wm,master.with_suffix(".srt"),wm.with_suffix(".srt")):
        mf["deliverables"].append(dict(**record(path),state="test" if fixture else "pending_review"))
    save(folder/"render-manifest.json",mf)
    save(MANIFEST,mf)
