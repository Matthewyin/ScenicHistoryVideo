"""按帧绘制甜区。分段视频不含音轨和水印。"""
from pathlib import Path
import sys
import subprocess
from PIL import Image
from .common import approval, fixture, SCRIPTS, FF, need, check, digest, save, read, local, record, ff
from .v23plan import MANIFEST
from . import proof

from .render import Renderer as BaseRenderer, ENCODE, RGB


class Renderer(BaseRenderer):
    def panel(self,s,f,size):
        if s["kind"]!="sequence":
            return super().panel(s,f,size)
        n=1 if s["count"]==1 else f-s["start"]+1+s.get("sequence_offset",0)
        path=local(f"{s['folder']}/{n:05}.png")
        need(digest(path)==s["hashes"][str(n)],"三维帧与冻结摘要不符")
        # 沿用原画心和过渡，临时改作单帧净图，不更改冻结记录。
        original=dict(s)
        try:
            s.update(kind="photo",file=str(path))
            return super().panel(s,f,size)
        finally:
            s.clear()
            s.update(original)


def render(chunk,samples=False):
    expected=[]
    renderer=Renderer(chunk)
    folder=local("render/chunks")/chunk["signature"]
    folder.mkdir(parents=True,exist_ok=True)
    prefix=f"chunk_{chunk['id'][1:]}"
    video=folder/(prefix+"_video.mp4")
    shots=renderer.shots
    sheet=Image.new("RGB",(810,480*len(shots)))
    proc=None
    if not samples:
        cmd=[FF,"-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","1080x1920","-r","30","-i","-","-an","-vf",RGB,*ENCODE,str(video)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for j,s in enumerate(shots):
            a,b=s["start"],s["end"]
            points=[a,(a+b)//2,b-1]
            for f in points if samples else range(a,b):
                im=renderer.frame(s,f)
                if f in points:
                    sheet.paste(im.resize((270,480)),(270*points.index(f),j*480))
                    if samples:
                        im.save(folder/f"{s['id']}-{f}.png")
                if proc:
                    expected.append(proof.signature(im))
                    proc.stdin.write(im.tobytes())
    finally:
        renderer.close()
        if proc:
            proc.stdin.close()
            need(proc.wait()==0,"分段编码失败")
    sheet.save(folder/("samples.jpg" if samples else "board.jpg"),quality=94)
    print("拼图",folder)
    if samples:
        return
    subprocess.run([sys.executable,SCRIPTS/"qc_video_master.py","--video",video,"--chunk-only","--expected-frames",str(chunk["end"]-chunk["start"]),"--json-out",folder/"qc.json"],check=True)
    preview=folder/(prefix+"_preview.mp4")
    ff("-i",video,"-ss",chunk["start"]/30,"-i",renderer.data["audio"],"-t",(chunk["end"]-chunk["start"])/30,"-vf","scale=540:960","-c:v","libx264","-preset","veryfast","-c:a","aac","-ar",48000,"-ac",2,preview)
    chunk["actual"]=proof.verify(video,chunk,expected,folder)
    proof.sound(preview,renderer.data["audio"],chunk["start"],chunk["end"]-chunk["start"])
    chunk.update(board=record(folder/"board.jpg"),output=record(video),preview=record(preview),appearances=list(renderer.events.values()),review=None,state="rendered")
    print("分段结果",folder)


def main(args):
    need(args.samples or args.domcheck,"分段渲染必须带 --domcheck")
    check()
    mf=read(MANIFEST)
    proof.current(mf)
    ids=set(args.shots.split(",")) if args.shots else set()
    selected=[(i,c) for i,c in enumerate(mf["chunks"],1) if (args.chunk is None or i==args.chunk) and (not ids or ids.intersection(c["shots"]))]
    need(selected and ids.issubset({s for _,c in selected for s in c["shots"]}),"分段或镜号错误")
    need(args.samples or len(selected)==1,"一次只制作一章")
    for i,c in selected:
        spec=read(c["spec"])
        need(spec["shots"][0]["start"]==c["start"] and spec["shots"][-1]["end"]==c["end"],"分镜时间与清单不符")
        if not args.samples and not fixture(read("scenic.json")):
            folder=local("render/chunks")/c["signature"]
            samples={"signature":c["signature"],"board":digest(folder/"samples.jpg")}
            for shot in spec["shots"]:
                a,b=shot["start"],shot["end"]
                for f in (a,(a+b)//2,b-1):
                    path=folder/f"{shot['id']}-{f}.png"
                    samples[path.name]=digest(path)
            approval("samples-"+c["id"],samples)
            for previous in mf["chunks"][:i-1]:
                proof.confirm(previous)
        if not args.samples and c["output"] and all(Path(c[k]["path"]).is_file() and digest(c[k]["path"])==c[k]["sha256"] for k in ("output","preview","board")):
            proof.validate(c)
            print("分段缓存命中",c["output"]["path"])
            continue
        render(c,args.samples)
        if not args.samples:
            mf["old_photos"]["appearances"]=[e for item in mf["chunks"] for e in item.get("appearances",[])]
            save(MANIFEST,mf)
