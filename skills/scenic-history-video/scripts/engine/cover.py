"""封面构图与信号词排印。宣纸、网点和撕边算法取自前门老字号。"""
import math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageFilter
from .common import approval, fixture, key, digest, config, read, save, record, need, font, local, hook

W,H=1200,1600
def make_paper_bg(w: int, h: int, base_rgb=(244, 239, 227), seed: int = 42) -> np.ndarray:
    """生成微暖宣纸肌理基底（克制细纤维噪点 + 柔和边缘暖度）"""
    rng = np.random.default_rng(seed)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    bg[:, :, 0], bg[:, :, 1], bg[:, :, 2] = base_rgb
    # 细颗粒 + 横向淡纸纹
    grain = rng.normal(0.0, 2.4, (h, w, 1)).astype(np.float32)
    fiber = cv2.GaussianBlur(rng.normal(0.0, 3.0, (h // 2, w // 2)).astype(np.float32), (19, 3), 0)
    fiber = cv2.resize(fiber, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r2 = ((xx / w - 0.5) ** 2 + (yy / h - 0.5) ** 2)
    vig = (1.0 - 0.055 * r2)[:, :, None]
    out = np.clip((bg + grain + fiber) * vig, 0, 255).astype(np.uint8)
    return out


def make_halftone_duotone(rgb: np.ndarray, ink_rgb=(48, 52, 58), paper_rgb=(244, 239, 227), cell: int = 6) -> np.ndarray:
    """确定性 45 度报刊半调网点（Halftone）炭黑印刷效果，既保留建筑线条锐度又呈现经典出版物网点感"""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # 提升影调反差并保暗部细节，让铁艺花牌坊「大栅栏」三字在网点中清晰可读
    p2, p98 = np.percentile(gray, [2, 98])
    gray = np.clip((gray - p2) / max(1.0, p98 - p2), 0.0, 1.0)
    darkness = np.power(1.0 - gray, 1.22) * 0.92  # 0=paper, 0.92=rich ink without crushing牌坊字

    h, w = gray.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # 旋转 45 度形成经典报刊印刷网格
    c45 = math.cos(math.radians(38.0))
    s45 = math.sin(math.radians(38.0))
    u = (xx * c45 + yy * s45) / float(cell)
    v = (-xx * s45 + yy * c45) / float(cell)
    du = u - np.floor(u) - 0.5
    dv = v - np.floor(v) - 0.5
    dist = np.sqrt(du * du + dv * dv)  # 0..0.707

    # 软边缘抗锯齿网点阈值（混合 78% 真实网点 + 22% 连续调保清晰文字细节）
    dot_r = np.sqrt(darkness) * 0.68
    dot_alpha = np.clip((dot_r - dist) / 0.14 + 0.5, 0.0, 1.0)
    ink_cov = np.clip(0.76 * dot_alpha + 0.24 * darkness, 0.0, 1.0)[:, :, None]

    ink = np.array(ink_rgb, dtype=np.float32)[None, None, :]
    pap = np.array(paper_rgb, dtype=np.float32)[None, None, :]
    return np.clip(pap * (1.0 - ink_cov) + ink * ink_cov, 0, 255).astype(np.uint8)


def make_torn_paper_mask(w: int, h: int, margin: int = 16, seed: int = 7) -> np.ndarray:
    """生成真实不规则手撕纸边缘蒙版（边缘锯齿自然，保留中心完整真迹区）"""
    rng = np.random.default_rng(seed)
    pts = []
    step = 10
    # 顶边
    for x in range(margin, w - margin, step):
        pts.append([x, margin + int(rng.uniform(-7, 7))])
    # 右边
    for y in range(margin, h - margin, step):
        pts.append([w - margin + int(rng.uniform(-7, 7)), y])
    # 底边
    for x in range(w - margin, margin, -step):
        pts.append([x, h - margin + int(rng.uniform(-7, 7))])
    # 左边
    for y in range(h - margin, margin, -step):
        pts.append([margin + int(rng.uniform(-7, 7)), y])

    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [np.array(pts, dtype=np.int32)], 255)
    mask = cv2.GaussianBlur(mask, (3, 3), 0.7)
    return mask



def fit(file,size=(W,H),focus=(.5,.5)):
    return ImageOps.fit(ImageOps.exif_transpose(Image.open(local(file))).convert("RGB"),size,centering=focus)


def background(style,spec):
    main=spec["image"]
    im=fit(main,focus=spec.get("focus",(.5,.5)))
    if style in ("A","B","D","G"):
        if style=="B":
            im.paste(fit(main,(W//2,H)),(0,0))
            im.paste(fit(spec["second"],(W//2,H)),(W//2,0))
            ImageDraw.Draw(im).line((600,0,600,H),"#f6e5bf",5)
        if style=="G":
            rgb=np.array(im,dtype=float)
            y,x=np.ogrid[-1:1:complex(H),-1:1:complex(W)]
            rgb*=np.clip(1-.16*(x*x+y*y),.6,1)[:,:,None]
            rgb+=np.random.default_rng(12).normal(0,5,(H,W,1))
            im=Image.fromarray(rgb.clip(0,255).astype("uint8"))
        shade=Image.linear_gradient("L").resize(im.size).point(lambda x:max(0,166-x*2) if x<128 else max(0,(x-164)*1.3))
        im.paste("#102331",(0,0,W,H),shade)
        if style=="A":
            patch=fit(spec["detail"],(500,380))
            mask=Image.fromarray(make_torn_paper_mask(*patch.size))
            ImageDraw.Draw(im).line((500,942,785,1210),"#dfb553",5)
            im.paste(patch,(635,1130),mask)
    elif style in ("C","E","F"):
        paper=Image.fromarray(make_paper_bg(W,H))
        if style=="C":
            shot=fit(main,(W,1030))
            mask=Image.linear_gradient("L").resize(shot.size).point(lambda x:min(255,x*5))
            paper.paste(shot,(0,570),mask)
            ImageDraw.Draw(paper).line((93,540,1107,540),"#615547",3)
        elif style=="E":
            d=ImageDraw.Draw(paper)
            for x in (43,W-49):
                d.rectangle((x,0,x+6,H),"#806341")
            paper.paste(fit(main,(1072,962)),(64,531))
        else:
            patch=Image.fromarray(make_halftone_duotone(np.asarray(fit(main,(W,1060)))))
            paper.paste(patch,(0,540),Image.fromarray(make_torn_paper_mask(W,1060)))
        im=paper
    elif style=="H":
        gray=ImageOps.autocontrast(im.convert("L"))
        vals=np.array(gray)
        colors=np.array([[24,51,58],[64,111,112],[204,107,65],[244,218,160]])
        im=Image.fromarray(colors[np.digitize(vals,[62,132,197])].astype("uint8"))
        mask=Image.linear_gradient("L").resize(im.size).point(lambda v:max(0,min(255,470-4*v)))
        im.paste("#174955",(0,0,W,H),mask)
    else:
        im=hook(spec["custom"],im,spec)
    need(im.size==(W,H),"底图画幅错误")
    return im


def title_font(name=None):
    fonts = Path.home() / "Library/Fonts"
    candidates = [fonts / "优设标题黑.ttf", fonts / "YouSheBiaoTiHei.ttf"]
    if name is not None:
        need(isinstance(name,str) and name.strip(),"封面主标字体路径须指向优设标题黑")
        path = Path(name).expanduser()
        candidates = [path]
        if path.parent == Path("."):
            candidates.append(fonts / path.name)
    path = next((p for p in candidates if p.is_file()), None)
    need(path is not None, "缺少封面主标字体优设标题黑，请检查 " + " 或 ".join(map(str,candidates)))
    try:
        face = ImageFont.truetype(str(path.resolve()),32)
    except OSError as exc:
        raise ValueError(f"无法读取封面主标字体 {path}，需要优设标题黑（YouSheBiaoTiHei）") from exc
    family = face.getname()[0]
    need(family=="YouSheBiaoTiHei",f"封面主标需要优设标题黑（YouSheBiaoTiHei），{path} 的字体 family 为 {family}")
    return face


def inputs(style,spec,brand):
    name=spec.get("font") if style!="custom" else spec.get("font",brand.get("font","NotoSansSC-Bold.otf"))
    files=[spec["image"]]+list(spec.get("inputs",[]))
    if style in ("A","B","D"):
        files.append(spec[{"A":"detail","B":"second","D":"mask"}[style]])
    if style=="custom":
        files.append("custom.py")
    frozen = dict(style=style,params={k:v for k,v in spec.items() if k!="styles"},
                  files=[record(local(f)) for f in files],font=record_font(name,strict=style!="custom"),code=digest(__file__))
    if style=="E":
        frozen["caption_font"] = record_font(spec.get("font",brand.get("font","NotoSansSC-Bold.otf")),strict=False)
    return frozen


def compose(style,spec,brand,folder):
    title=spec["title"]
    word=spec.get("accent","")
    need(8<=len(title)<=12 and (not word or 2<=len(word)<=4 and title.count(word)==1),"主标或信号词错误")
    cut=spec.get("break",math.ceil(len(title)/2))
    start=title.find(word)
    if start<cut<start+len(word):
        cut=start if start>=len(title)/2 else start+len(word)
    need(0<cut<len(title),"断行错误")
    dark=style in ("C","E","F")
    base="#252523" if dark else "white"
    accent=spec.get("signal","#C83232" if dark else "#ffc65c")
    name=spec.get("font") if style!="custom" else spec.get("font",brand.get("font","NotoSansSC-Bold.otf"))
    title_face=title_font(name) if style!="custom" else None
    raw=background(style,spec)
    raw.save(folder/"cover-3x4-raw.png")
    ys=spec.get("y",[182,394] if style!="B" else [470,692])
    if style=="G":
        veil=Image.linear_gradient("L").resize(raw.size).point(lambda x:max(0,min(150,330-1.8*x)))
        raw.paste("#111923",(0,0,W,H),veil)
        raw.save(folder/"cover-3x4-raw.png")
    layer=Image.new("RGBA",raw.size)
    d=ImageDraw.Draw(layer)
    boxes=[]
    lines=[(0,cut,ys[0]),(cut,len(title),ys[1])]
    if style=="D" and "single_y" in spec:
        lines=[(0,len(title),spec["single_y"])]
    for a,b,y in lines:
        line=title[a:b]
        size=min(192,1048//len(line))
        face=title_face.font_variant(size=size) if title_face else font(name,size)
        stroke=0 if dark else (7 if style=="G" else 4)
        x=(W-face.getlength(line))/2
        if style=="C":
            x=94
        elif style=="D":
            x+=spec.get("offset_x",0)
        for i in range(a,b):
            char=title[i]
            kwargs=dict(anchor="lm",font=face,stroke_width=stroke)
            box=d.textbbox((x,y),char,**kwargs)
            need(box[0]>=48 and box[2]<=W-48 and box[1]>=50 and box[3]<=H-50 and all(max(box[0],l)>=min(box[2],r) or max(box[1],t)>=min(box[3],bottom) for l,t,r,bottom in spec.get("avoid",[])),"主标越界或遮挡")
            d.text((x,y),char,fill=accent if start<=i<start+len(word) else base,stroke_fill="#21252a",**kwargs)
            x+=face.getlength(char)
            boxes.append(tuple(map(round,box)))
    need(len(lines)==1 or max(b[3] for b in boxes[:cut])<min(b[1] for b in boxes[cut:]),"标题行重叠")
    im=Image.alpha_composite(raw.convert("RGBA"),layer).convert("RGB")
    coverage=0.0
    if style=="D":
        mask=Image.open(local(spec["mask"])).convert("L")
        need(mask.size==raw.size,"前景遮罩须与底图同尺寸")
        ink=np.asarray(layer.getchannel("A"))>0
        blocked=(np.asarray(mask)>127)&ink
        coverage=float(blocked.sum()/ink.sum())
        need(.10<=coverage<=.15 and all(blocked[t:b,l:r].sum()/max(1,ink[t:b,l:r].sum())<=.32 for l,t,r,b in boxes),"请调整标题与屋脊遮罩相交面积")
        im.paste(raw,(0,0),mask)
    if style=="E":
        caption_face=spec.get("font",brand.get("font","NotoSansSC-Bold.otf"))
        ImageDraw.Draw(im).text((600,1535),"历史复原示意",font=font(caption_face,40),anchor="mm",fill="#71593a")
    im.save(folder/"cover-3x4.png")
    for w in (240,300):
        im.resize((w,w*4//3),Image.Resampling.LANCZOS).save(folder/f"thumb-{w}.jpg",quality=95)
    frozen=inputs(style,spec,brand)
    save(folder/"layout.json",dict(style=style,title=title,boxes=boxes,font=frozen["font"],source=frozen["files"][0],
         inputs=frozen,signature=key(frozen),occlusion=coverage,image_sha256=digest(folder/"cover-3x4.png")))


def record_font(name,*,strict):
    f=title_font(name) if strict else font(name,32)
    return dict(name=Path(f.path).name,sha256=record(f.path)["sha256"])


def main(args):
    cfg=config()
    for style in args.styles:
        need(style in list("ABCDEFGH")+["custom"],"未知封面模板")
        spec=cfg["cover"]
        selected=spec|spec.get("styles",{}).get(style,{})
        frozen=inputs(style,selected,cfg.get("brand",{}))
        if not fixture(cfg):
            approval("title",{"title":selected["title"]},("user",))
            approval("cover-"+style,frozen,("user",))
        root=local("cover-image")/style
        n=1
        while (root/f"v{n}").exists():
            n+=1
        folder=root/f"v{n}"
        folder.mkdir(parents=True)
        compose(style,spec|spec.get("styles",{}).get(style,{}),cfg.get("brand",{}),folder)
        print(folder)
