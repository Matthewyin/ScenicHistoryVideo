"""整轨装配。德胜门的两遍线性响度链与老字号的插片避让。"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from PIL import Image
from .common import key, confirmed, fixture as is_fixture, SCRIPTS, FF, config, need, local, check, digest, read, save, record, ff, font
from .v23plan import MANIFEST
from . import proof
from .master import mix,watermark


def main(args):
    check()
    mf=read(MANIFEST)
    proof.current(mf)
    cfg=config()
    total=mf["total_frames"]
    track=local(mf["audio"]["folder"])
    fixture=is_fixture(cfg)
    cfg["shots"]=[]
    for chunk in mf["chunks"]:
        if not fixture:
            proof.confirm(chunk)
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
    for output in (master,wm):
        proof.sound(output,track/"reference.wav",0,total)
    proof.final_frames((master,wm),mf["chunks"],folder)
    mf["tools"]["master_proof"]=record(folder/"master-frames.json")
    mf["tools"]["watermark_record"]=record(folder/"watermark.json")
    mf["version"]=version
    mf["audio"]["bgm"]=[] if args.no_bgm else cfg["bgm"]
    mf["old_photos"].update(master=str(master))
    for path in (master,wm,master.with_suffix(".srt"),wm.with_suffix(".srt")):
        mf["deliverables"].append(dict(**record(path),state="test" if fixture else "pending_review"))
    save(folder/"render-manifest.json",mf)
    save(MANIFEST,mf)
