"""按帧绘制甜区。分段视频不含音轨和水印。"""
from functools import lru_cache
from pathlib import Path
import math
import os
import re
import sys
import subprocess
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from .common import approval, confirmed, fixture, SCRIPTS, FF, need, check, digest, save, read, local, record, hook, ff, font
from .plan import MANIFEST

ENCODE="-c:v libx264 -x264-params colorprim=bt709:transfer=bt709:colormatrix=bt709:range=tv -preset veryfast -crf 16 -pix_fmt yuv420p -r 30 -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -video_track_timescale 90000".split()
RGB="scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,setparams=range=tv:colorspace=bt709:color_trc=bt709:color_primaries=bt709"


def motion_module():
    from .common import PUBLIC
    if str(PUBLIC/"scripts") not in sys.path:
        sys.path.insert(0,str(PUBLIC/"scripts"))
    import motion_layer
    return motion_layer


def smooth(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


@lru_cache(12)
def image(path):
    return Image.open(local(path)).convert("RGB")


@lru_cache(2)
def sprite(file):
    return Image.open(local(file)).convert("RGBA")


def box_inside(a,b):
    return b[0]<=a[0]<a[2]<=b[2] and b[1]<=a[1]<a[3]<=b[3]


def overlap(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])


def label(im, xy, text, face, bounds, color="white", stroke="#232526", width=2, anchor="mm", shade=False):
    need(text.strip() and not re.search(r"\n|待补|暂代|气口|严禁|原照运镜|\bS\d+\b",text),"上屏文字错误")
    d=ImageDraw.Draw(im)
    style=dict(font=face,anchor=anchor,stroke_width=width)
    box=d.textbbox(xy,text,**style)
    need(box_inside(box,bounds),f"{text} 越界 {box} {bounds}")
    if shade:
        layer=Image.new("RGBA",im.size)
        ImageDraw.Draw(layer).text((xy[0],xy[1]+2),text,fill=(12,16,24,61),**style)
        layer=layer.filter(ImageFilter.GaussianBlur(5))
        im.paste(layer,(0,0),layer)
    d.text(xy,text,fill=color,stroke_fill=stroke,**style)
    return box


def viewport(im,size,z,focus):
    w,h=size
    scale=max(w/im.width,h/im.height)*z
    need(z>=1 and all(0<=p<=1 for p in focus),"镜头视口参数错误")
    x,y=[max(0,min(a-b/scale,a*c-b/scale/2)) for a,b,c in zip(im.size,size,focus)]
    return im.resize(size,Image.Resampling.BICUBIC,box=(x,y,min(im.width,x+w/scale),min(im.height,y+h/scale))),lambda p:((p[0]-x)*scale,(p[1]-y)*scale),scale


def map_frame(s,size,z,focus,t,i,data,face,regions):
    meta=read(f"assets/{s['map']}_bounds.json")
    w,h=size
    im,project,scale=viewport(image(meta["files"][0]),size,z,focus)
    mpp=meta.get("mpp",0)/scale
    weights=[(1800-w*mpp)/350+.5,(900-w*mpp)/200+.5] if mpp else [(z-1.2)/.4,(z-2)/.4]
    for j,mix in enumerate(weights,1):
        if mix>0:
            layer=viewport(image(meta["files"][j]),size,z,focus)[0]
            im=Image.blend(im,layer,smooth(mix))
    pins={k:project(p) for k,p in meta["pins"].items()}
    if "motion" in s:
        data["_motion_pins"]=pins
    route=np.array([project(p) for p in meta["route"]])
    d=ImageDraw.Draw(im)
    track=Image.new("L",size)
    progress=min(1,t/s.get("arrival",.92))
    motion=motion_module().route(s,s["start"]+i) if "motion" in s else None
    if motion is not None:
        progress=max(0,motion)
    if len(route)>1:
        distances=np.r_[0,np.cumsum(np.linalg.norm(np.diff(route,axis=0),axis=1))]
        length=distances[-1]
        need(length>0,"路线重合")
        def at(dist):
            return tuple(float(np.interp(dist,distances,col)) for col in route.T)
        for x in range(0,int(length) if motion is None or motion>=0 else 0,23):
            d.line([at(x),at(x+12)],"#b37667",5)
        line=[tuple(p) for p in route[distances<length*progress]]+[at(length*progress)]
        d.line(line,"#bb382c",10,joint="curve")
        if motion is not None and motion>=0:
            x,y=line[-1]
            if 14<=x<w-14 and 14<=y<h-14:
                d.ellipse((x-13,y-13,x+13,y+13),"#be3725","#fff6df",4)
        ImageDraw.Draw(track).line([tuple(p) for p in route],255,16)
    else:
        need(not s.get("cats") and not s.get("stops"),"缺少路线")
    occupied=[(0,h-78,340,h)]
    cards=[]
    for stop in s.get("stops",[]):
        pin=pins[stop["id"]]
        nearest=int(np.argmin(np.linalg.norm(route-pin,axis=1)))
        if distances[nearest]>progress*length:
            continue
        x,y=map(round,pin)
        d.ellipse((x-8,y-8,x+8,y+8),"#bb382c")
        dx,dy=stop.get("offset",[20,-154])
        box=(x+dx,y+dy,x+dx+188,y+dy+(148 if stop.get("file") else 42))
        need(box_inside(box,(0,0,w,h)) and not any(overlap(box,q) for q in occupied),"到站图越界或重叠")
        cards.append((stop,box))
        occupied.append(box)
    for mark in s.get("labels",[]):
        x,y=pins[mark["id"]]
        x+=mark.get("dx",0)
        y+=mark.get("dy",0)
        box=label(im,(x,y),mark["text"],face,(0,0,w,h),"#283335","white",3)
        need(not any(overlap(box,q) for q in occupied) and not track.crop(box).getbbox(),"路名遮挡")
        occupied.append(box)
    for stop,box in cards:
        d.rounded_rectangle(box,10,"white")
        if stop.get("file"):
            rect=(box[0]+5,box[1]+5,box[0]+183,box[1]+105)
            im.paste(ImageOps.fit(image(stop["file"]),(178,100)),rect)
            regions.setdefault(stop["file"],Image.new("L",size)).paste(255,rect)
        label(im,(box[0]+94,box[3]-21),stop["text"],face,box,"#343434","white",1)
    if s.get("cats"):
        need(len(data["cats"])==2,"需两张精灵表")
        for j,file in enumerate(data["cats"]):
            sheet=sprite(file)
            need(sheet.width>=1536 and sheet.height>=832,"精灵表规格不符")
            distance=length*progress-j*92
            x,y=at(distance)
            row=1 if x>=at(distance-8)[0] else 2
            col=(i//3+3*j)%8
            if progress==1:
                row,col=3,(i//5+j)%4
            if distance<0:
                x+=distance*(1 if at(8)[0]>=at(0)[0] else -1)
            if progress==1:
                x,y=at(length)
                x+=48-j*96
            need(48<=x<=w-48 and 97<=y<=h-8,"双猫越界，请调整取景")
            for step in (108,127,146):
                if distance>step and progress<1:
                    u,v=at(distance-step)
                    d.ellipse((u-4,v-4,u+4,v+4),"#8d694e")
            cell=sheet.crop((192*col,208*row,192*col+192,208*row+208)).resize((96,104))
            d.ellipse((x-31,y-6,x+31,y+7),"#9c9385")
            pos=(round(x-48),round(y-97))
            im.paste(cell,pos,cell)
            for region in regions.values():
                region.paste(0,(pos[0],pos[1],pos[0]+96,pos[1]+104),cell.getchannel("A"))
    if mpp:
        meters=next((n for n in [1000,500,200,100,50,20,10] if n/mpp<=200),5)
        d.line([(23,h-24),(23+meters/mpp,h-24)],"#333333",5)
        label(im,(24,h-50),f"{meters} m   北↑",face,(0,0,w,h),"#242424","white",2,"lm")
    if "motion" in s:
        data["_motion_boxes"]=occupied
    d.rectangle((0,0,w-1,h-1),outline="#ac9c82",width=3)
    return im


class Renderer:
    def __init__(self,chunk):
        self.data=read(chunk["spec"])
        self.design=read("design-tokens.json")
        self.safe=self.design["safe"]
        self.colors=self.design["colors"]
        self.shots=self.data["shots"]
        self.font=lru_cache(16)(lambda n:font(self.data["font_name"],n))
        need(digest(self.font(32).path)==self.data["font"],"字体发生变化")
        if "motion_sha256" in self.data:
            need(self.data["motion_sha256"]==digest(motion_module().__file__),"动效合成程序发生变化")
        self.events={}
        self.video=None
        self.previous=None
        catalog=Path("assets/manifest.json")
        self.old={a["path"]:a for a in read(catalog)["assets"] if a.get("category")=="historical_photo"} if catalog.exists() else {}

    def panel(self,s,f,size):
        i=f-s["start"]
        t=smooth(i/max(1,s["end"]-s["start"]-1))
        def interpolate(pair):
            return pair[0]*(1-t)+pair[1]*t
        z=interpolate(s.get("zoom",[1,1]))
        focus=list(map(interpolate,zip(*s.get("focus",[[.5,.5],[.5,.5]]))))
        kind=s["kind"]
        visible=[]
        regions={}
        if kind in ("photo","compare"):
            im=viewport(image(s["file"]),size,z,focus)[0]
            if kind=="compare":
                other=viewport(image(s["second"]),size,z,focus)[0]
                if s.get("wipe"):
                    cut=round(im.width*t)
                    im.paste(other.crop((0,0,cut,im.height)),(0,0))
                    t=cut/im.width
                    wipe=Image.new("L",size)
                    wipe.paste(255,(0,0,cut,im.height))
                    regions={s["second"]:wipe,s["file"]:ImageChops.invert(wipe)}
                else:
                    im=Image.blend(im,other,t)
                if t>0:
                    visible.append(s["second"])
            if kind=="photo" or t<1:
                visible.append(s["file"])
        elif kind=="sequence":
            n=1 if s["count"]==1 else i//2+1
            path=local(f"{s['folder']}/{n:05}.png")
            if i%2==0 and (n>1 or i==0):
                need(digest(path)==s["hashes"][str(n)],"三维帧与冻结摘要不符")
            im=viewport(image(path),size,z,focus)[0]
        elif kind=="map":
            im=map_frame(s,size,z,focus,t,i,self.data,self.font(max(28,self.design["map"]["labelMinPx"])),regions)
            visible=list(regions)
        elif kind=="video":
            if self.video is None or self.video[:2]!=(s["id"],i):
                self.close()
                cmd=[FF,"-v","error","-ss",str((s.get("offset",0)+i)/30),"-i",str(local(s["file"])),"-vf",f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,crop={size[0]}:{size[1]}","-an","-pix_fmt","rgb24","-f","rawvideo","-"]
                proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            else:
                proc=self.video[2]
            self.video=(s["id"],i+1,proc)
            im=Image.frombytes("RGB",size,proc.stdout.read(size[0]*size[1]*3))
        else:
            need(kind=="custom","未知镜头类型")
            im,visible=hook(s["draw"],s,i,t,size)
            if isinstance(visible,dict):
                regions=visible
                visible=list(regions)
                need(all(m.size==size and m.mode=="L" for m in regions.values()),"老照需返回同尺寸 L 遮罩")
            elif visible and "mask" in s and i<s.get("transition",0):
                raise ValueError("局部转场须返回各老照实际可见区遮罩，禁止仅报路径")
            need(im.size==size and im.mode=="RGB","定制镜头规格错误")
        if regions:
            visible=[p for p in visible if regions[p].getbbox()]
        if s.get("arrow"):
            a,b=s["arrow"]
            x,y=[round(interpolate(p)) for p in zip(a,b)]
            theta=math.atan2(b[1]-a[1],b[0]-a[0])
            d=ImageDraw.Draw(im)
            d.line([tuple(a),(x,y)],"#bd3828",8)
            d.polygon([(x,y)]+[(x-26*math.cos(theta+u),y-26*math.sin(theta+u)) for u in (-.48,.48)],"#bd3828")
        if i<s.get("transition",0):
            if not self.previous or self.previous[0]!=s["id"]:
                prev=self.shots[self.shots.index(s)-1]
                self.previous=(s["id"],self.panel(prev,s["start"]-1,size)[0])
            alpha=smooth((i+1)/s["transition"])
            if "mask" in s:
                mask=image(s["mask"]).convert("L").resize(size).point(lambda p:255 if p<alpha*256 else 0)
                im=Image.composite(im,self.previous[1],mask)
                visible=[p for p in visible if (ImageChops.multiply(mask,regions[p]) if p in regions else mask).getbbox()]
            else:
                im=Image.blend(self.previous[1],im,alpha)
        return im,visible

    def close(self):
        if self.video:
            p=self.video[2]
            p.stdout.close()
            p.wait()
            self.video=None

    def frame(self,s,f):
        c=self.colors
        safe=self.safe
        im=Image.new("RGB",(1080,1920),c["background"])
        x,y,r,b=safe["subject"]
        h0,h1=safe["header"]
        l0,l1=safe["leftTag"]
        label(im,(l0+4,(h0+h1)//2),s["chapter"],self.font(34),(l0,h0,l1,h1),c["subtitle"],c["outline"],1,"lm")
        if s.get("caption") or s["kind"]=="sequence":
            if s.get("caption"):
                label(im,(540,300),s["caption"],self.font(28),(x,y,r,330),c["subtitle"],c["outline"],1)
            y=334
        if "years" in s:
            b-=114
            years=s["years"]
            for j,year in enumerate(years):
                width=(r-x)/len(years)
                label(im,(x+width*(j+.5),b+64),year,self.font(34),(x+width*j,b+14,x+width*(j+1),b+114),"#ffd591" if (f-s["start"])*len(years)//(s["end"]-s["start"])==j else c["subtitle"])
        panel,visible=self.panel(s,f,(r-x,b-y))
        im.paste(panel,(x,y))
        if "motion" in s:
            boxes=self.data.get("_motion_boxes",[]) if s["kind"]=="map" else []
            avoid=[[l+x,t+y,u+x,v+y] for l,t,u,v in boxes]
            motion_module().overlay(im,s["motion"],f,self.font(32),bounds=[x,y,r,b],avoid=avoid,pins=self.data.get("_motion_pins") if s["kind"]=="map" else None)
        for file in visible:
            if file in self.old and (s["id"],file) not in self.events:
                need(digest(file)==self.old[file]["sha256"],"老照摘要不符")
                self.events[s["id"],file]=dict(frame=f,path=file)
        for sub in self.data["subtitles"]:
            if sub["start"]<=f<sub["end"]:
                st=self.design["subtitle"]
                a,b=safe["subtitle"]
                margin=(1080-st["maxWidth"])/2
                label(im,tuple(st["center"]),sub["text"],self.font(st["size"]),(margin,a,1080-margin,b),c["subtitle"],c["outline"],st["outlinePx"],shade=True)
        return im


def render(chunk,samples=False):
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
    chunk.update(board=record(folder/"board.jpg"),output=record(video),preview=record(preview),appearances=list(renderer.events.values()),review=None,state="rendered")
    print("分段结果",folder)


def main(args):
    need(args.samples or args.domcheck,"分段渲染必须带 --domcheck")
    check()
    mf=read(MANIFEST)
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
                confirmed(previous)
        if not args.samples and c["output"] and all(Path(c[k]["path"]).is_file() and digest(c[k]["path"])==c[k]["sha256"] for k in ("output","preview","board")):
            print("分段缓存命中",c["output"]["path"])
            continue
        render(c,args.samples)
        if not args.samples:
            mf["old_photos"]["appearances"]=[e for item in mf["chunks"] for e in item.get("appearances",[])]
            save(MANIFEST,mf)
