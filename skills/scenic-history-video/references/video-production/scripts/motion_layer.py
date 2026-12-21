"""只读冻结的 GSAP 数值轨，按成片整数帧合成并缓存透明层。"""
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw, ImageFont, __version__


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local(name):
    p=Path(name)
    require(p.parts and not p.is_absolute() and not any(k.startswith(".") for k in p.parts)
            and not any(x.is_symlink() for x in (p,*p.parents)), "仅允许片内普通路径")
    return p


def sha(path):
    with open(path,"rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def key(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(local(path).read_text())


def write(path,data):
    path=local(path)
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode="wb") as out:
        if isinstance(data,Image.Image):
            data.save(out,format="PNG",compress_level=2)
        else:
            out.write(json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False).encode())
    os.replace(out.name,path)


def validate_design(d,profile):
    wide=d["profile"]=="cooking-16x9"
    require(d["profile"] in (("cooking-9x16","cooking-16x9") if profile=="cooking" else (profile,)), "动效入口与项目不符")
    w,h=(1920,1080) if wide else (1080,1920)
    require(d["canvas"]==dict(width=w,height=h,fps=24 if profile=="cooking" else 30),"动效画幅或帧率错误")
    box=d["safe"]["subject"]
    require(box and len(box)==4 and all(type(x)==int for x in box),"先填写本片核心安全区")
    x,y,r,b=box
    require(0<=x<r<=w and 0<=y<b<=h and (wide or (36<=x and r<=1044 and y>=280 and b<=1410)), "动效安全区越界")
    if profile=="cooking":
        sub=d["safe"]["subtitle"]
        require(sub and 0<=sub[0]<sub[1]<=h and (sub[1]<=y or sub[0]>=b) and d["subtitle"]["font"] and d["contrastMin"],"须先锁定字幕、食安区、字体与对比度")


@lru_cache(8)
def load_pack(path, identity):
    data=read(path)
    require(key(data)==Path(path).stem and data["version"]==["3.15.0"]*3,"动效包损坏或版本错误")
    return data


def package(path):
    p=local(path)
    require(p.parent==Path("assets/motion") and p.suffix==".json","动效包路径不符")
    return load_pack(p,sha(p))


def bind(shot, profile):
    path=shot["motion"]
    data=package(path)
    d=read("design-tokens.json")
    validate_design(d,profile)
    job=data["job"]
    require(data["design"]==sha("design-tokens.json") and job["fps"]==d["canvas"]["fps"],"设计已变，重新冻结动效")
    require(all(key in data["frames"] for key in map(str,range(shot["start"],shot["end"]))),"动效缺帧")
    require(job["start"]<=shot["start"]<shot["end"]<=job["end"] and shot["id"] in job["shots"],"动效包未覆盖本镜")
    if "word" in job.get("cues",{}) and profile=="scenic":
        require(job["cues"]["word"]==shot.get("cue",{}).get("word"),"动效词点与实际口播不符")
    for name,digest in data["inputs"].items():
        require(local(name).parts[0]=="assets" and sha(name)==digest,"素材或分镜已变，重新冻结动效")
    for t in job["tracks"]:
        if t.get("image"):
            require(t["image"] in data["inputs"],"未冻结动效图")
        if t["kind"]=="route":
            require(shot.get("kind")=="map" and not shot.get("cats") and not shot.get("stops"),"路线轨仅替换普通地图的时间进度")
            meta=read("assets/"+shot["map"]+"_bounds.json")
            require(key(meta["route"])==t["routeHash"] and len(meta["route"])>=2,"核准路线已变")
        if profile=="scenic" and shot.get("kind")=="map":
            require(t["kind"]=="route" or t.get("pin") and t["kind"] in ("label","focus","move"),"地图请绑定原有图钉或核准路线")
        if t.get("pin"):
            require(shot.get("kind")=="map" and t["pin"] in read("assets/"+shot["map"]+"_bounds.json")["pins"],"图钉未登记")
    return [path,*data["inputs"]]


def route(shot,f):
    pack=package(shot["motion"])
    for t,state in zip(pack["job"]["tracks"],pack["frames"][str(f)]):
        if t["kind"]=="route":
            return state[0] if state else -1
    return None


def inside(box,safe):
    return safe[0]<=box[0]<box[2]<=safe[2] and safe[1]<=box[1]<box[3]<=safe[3]


def intersects(a,b):
    return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]


def merge(im,layer):
    if im.mode=="RGBA":
        im.alpha_composite(layer)
    else:
        im.paste(layer,(0,0),layer)


def overlay(im,path,f,face,*,ids=None,indices=None,avoid=(),bounds=None,pins=None):
    pack=package(path)
    job=pack["job"]
    d=read("design-tokens.json")
    safe=bounds or d["safe"]["subject"]
    require(inside(safe,d["safe"]["subject"]) and im.size==(d["canvas"]["width"],d["canvas"]["height"]),"动效画幅或范围不符")
    states=pack["frames"][str(f)]
    frame=hashlib.sha256(im.tobytes()).hexdigest()
    mask=hashlib.sha256(ids.tobytes()).hexdigest() if ids is not None else None
    ticket=key([Path(path).stem,f,frame,mask,indices,avoid,pins,safe,sha(face.path),face.size,sha(__file__),__version__])
    name=local("render/motion/"+ticket)
    png=name.with_suffix(".png")
    receipt=name.with_suffix(".json")
    if receipt.exists() and png.exists():
        try:
            info=read(receipt)
            if info["sha256"]==sha(png) and info["ticket"]==ticket:
                with Image.open(png) as layer:
                    merge(im,layer)
                return info
        except (OSError,KeyError,ValueError):
            pass
    layer=Image.new("RGBA",im.size)
    blocked=[*avoid,*job.get("avoid",[])]
    labels={}
    hidden=[]
    # 先画实体与视窗，短签最后避让，防止后画的图层盖住文字。
    tracks=enumerate(zip(job["tracks"],states))
    for i,(t,state) in sorted(tracks,key=lambda pair:pair[1][0]["kind"]=="label"):
        kind=t["kind"]
        if state is None or kind=="route":
            continue
        p,x,y,length=state
        if "pin" in t:
            x,y=pins[t["pin"]]
            x+=safe[0]
            y+=safe[1]
        elif not t.get("path"):
            pos=t["anchors"][f-job["start"]] if "anchors" in t else t.get("at",[0,0])
            if pos is None:
                hidden.append(t["id"])
                continue
            x,y=pos
        x,y=round(x),round(y)
        if t.get("part"):
            require(indices and t["part"] in indices and ids is not None,"缺少实际构件编号图")
            if not (0<=x<im.width and 0<=y<im.height and ids[y,x]==indices[t["part"]]):
                hidden.append(t["id"])
                continue
        color=t.get("color","#F3BD68")
        draw=ImageDraw.Draw(layer)
        if kind=="trace":
            pts=pack["lines"][i]
            n=min(len(pts),round(length)+1)
            if n>1:
                line=[(a+x,b+y) for a,b in pts[:n]]
                width=t.get("width",6)
                require(all(inside([a-width,b-width,a+width,b+width],safe) for a,b in line),"描线越界")
                draw.line(line,fill=color,width=width,joint="curve")
        elif kind=="label":
            text=t["text"]
            require("\n" not in text and text.strip(),"短签只用单行")
            w=math.ceil(face.getlength(text)/2)+14
            h=face.size//2+10
            dist=t.get("gap",28)
            require(inside([x-6,y-6,x+7,y+7],safe),"标签锚点出界")
            candidates=[(x+w+dist,y),(x-w-dist,y),(x,y-h-dist),(x,y+h+dist)]
            if ids is not None:
                candidates.extend(sorted(((a,b) for a in range(safe[0]+w,safe[2]-w,32)
                                         for b in range(safe[1]+h,safe[3]-h,36)),key=lambda q:math.dist(q,(x,y))))
            for cx,cy in candidates:
                box=[cx-w,cy-h,cx+w,cy+h]
                if (inside(box,safe) and not any(intersects(box,z) for z in blocked)
                    and (ids is None or not ids[box[1]:box[3],box[0]:box[2]].any())):
                    break
            else:
                raise ValueError(f"F{f} 短签无法避让 {text}")
            blocked.append(box)
            labels[t["id"]]=box
            edge=d["colors"]["outline"]
            fill=d["colors"].get("annotation") or d["colors"]["subtitle"]
            draw.ellipse((x-5,y-5,x+5,y+5),fill=color)
            if ids is not None:
                draw.line([(x,y),(min(max(x,box[0]),box[2]),min(max(y,box[1]),box[3]))],color,2)
            draw.rounded_rectangle((box[0],box[1],box[2]-1,box[3]-1),8,fill=edge)
            draw.text((cx,cy),text,font=face,anchor="mm",fill=fill)
        elif kind=="focus":
            strength=min(1,p*3,(1-p)*3)
            radius=round(t["radius"]*strength)
            if radius<2:continue
            box=(x-radius,y-radius,x+radius,y+radius)
            require(inside(box,safe),"放大镜越界")
            scale=1+(t["zoom"]-1)*strength
            require(1<=scale<=8,"放大倍率错误")
            src=radius/scale
            detail=im.resize((2*radius,2*radius),Image.Resampling.BICUBIC,box=(x-src,y-src,x+src,y+src))
            circle=Image.new("L",detail.size)
            extent=(0,0,detail.width-1,detail.height-1)
            ImageDraw.Draw(circle).ellipse(extent,255)
            ImageDraw.Draw(detail).ellipse(extent,outline=color,width=4)
            layer.paste(detail,box,circle)
            blocked.append(box)
        elif t.get("image"):
            with Image.open(local(t["image"])) as img:
                width=round(t["width"]*(1+(t.get("scale",1)-1)*p))
                height=round(width*img.height/img.width)
                left,top=x-width//2,y-height//2
                box=(left,top,left+width,top+height)
                require(inside(box,safe),f"F{f} 图层运动包络越界 {box}")
                obj=img.convert("RGBA").resize((width,height),Image.Resampling.LANCZOS)
            if kind=="wipe":
                obj.paste((0,0,0,0),(round(width*p),0,width,height))
            layer.alpha_composite(obj,(left,top))
            blocked.append(box)
        else:
            require(kind=="move","转场须指定净图")
            r=t.get("radius",12)
            require(inside((x-r,y-r,x+r+1,y+r+1),safe),"动点越界")
            draw.ellipse((x-r,y-r,x+r,y+r),fill=color,outline="white",width=3)
    bbox=layer.getbbox()
    require(not bbox or inside(bbox,safe),f"F{f} 动效越过安全区")
    write(png,layer)
    info=dict(frame=f,ticket=ticket,sha256=sha(png),bounds=bbox,labels=labels,hidden=hidden,path=str(png))
    write(receipt,info)
    merge(im,layer)
    return info
