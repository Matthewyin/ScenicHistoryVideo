"""本地预演、配乐分析、事件混音和版式打样。只读取明确指定的本片素材。"""
import os
import re
import json
import subprocess
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from project import sha


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def local(name):
    p = Path(name)
    need(not p.is_absolute() and not any(part.startswith((".", "-")) for part in p.parts) and
         p.resolve().is_relative_to(Path.cwd()) and p.is_file()
         and p.stat().st_size, f"缺失或非片内原件 {name}")
    return p


def run(*args):
    return subprocess.check_output(list(map(str, args)), stdin=subprocess.DEVNULL)


def visual(record):
    # 只比较按解码顺序输出的画面，忽略容器、时间戳、音轨和注释。
    path = local(record["path"])
    formats = ("png_pipe,jpeg_pipe,webp_pipe,bmp_pipe,tiff_pipe,gif,apng,"
               "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts")
    proc = subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-err_detect","explode",
                           "-noautorotate","-protocol_whitelist","file","-format_whitelist",formats,
                           "-i",path,"-map","0:V:0","-pix_fmt","rgba","-fps_mode","passthrough",
                           "-f","framehash","-hash","sha256","-"],capture_output=True)
    lines = proc.stdout.splitlines()
    size = next((line for line in lines if line.startswith(b"#dimensions ")),None)
    frames = [line.rsplit(b",",1)[-1].strip() for line in lines if line.startswith(b"0,")]
    need(proc.returncode==0 and not proc.stderr and size and frames, f"无法完整解码对照图片或视频 {path}")
    need(sha(path)==record["sha256"],f"解码期间对照文件有变 {path}")
    # 连续重复帧只记一次，切回同一画面时保留它在序列中的位置。
    return size,[digest for digest,_ in groupby(frames)]


def probe(path, fps, total):
    info = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams",
                          "-of", "json", path))["streams"]
    v, = [i for i in info if i["codec_type"] == "video"]
    need(Fraction(v["avg_frame_rate"]) == fps, "帧率错误")
    pts = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v",
                         "-show_frames", "-show_entries", "frame=pts", "-of", "json", path))["frames"]
    step = Fraction(1, fps) / Fraction(v["time_base"])
    need(len(pts) == total and all(x["pts"] == i*step for i,x in enumerate(pts)), "帧数或 PTS 不符")
    return [i for i in info if i["codec_type"] == "audio"]


def decode(path, rate, channels, seconds):
    raw = run("ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-i", path,
              "-t", seconds, "-vn", "-ar", rate, "-ac", channels, "-f", "f32le", "-")
    x = np.frombuffer(raw, "<f4").reshape(-1, channels)
    need(len(x) and np.isfinite(x).all(), "无有效采样")
    return x


def rhythm(path, seconds):
    result = dict(confidence=0, beats=[], strong=[], phrases=[])
    if not path:
        return result
    x = decode(local(path), 8000, 1, seconds).ravel()
    result["music_sha256"] = sha(Path(path))
    if len(x) < 32000 or np.max(abs(x)) < .001:
        return result
    # 10ms 步进的频谱正通量，分块计算以控制长片峰值内存。
    windows = np.lib.stride_tricks.sliding_window_view(x, 320)[::80]
    prev = np.zeros(161)
    flux = []
    for i in range(0, len(windows), 1000):
        spec = np.abs(np.fft.rfft(windows[i:i+1000]*np.hanning(320)))
        flux.extend(np.maximum(np.diff(spec, axis=0, prepend=prev[None]), 0).sum(axis=1))
        prev = spec[-1]
    f = np.asarray(flux)
    cutoff = max(.01, np.median(f)*2, f.max()*.075)
    peaks = np.where((f > cutoff) & (f >= np.roll(f,1)) & (f > np.roll(f,-1)))[0]
    if len(peaks) < 7 or len(peaks)>len(f)/12:
        return result
    ac = [float(f[d:] @ f[:-d] / (f @ f)) for d in range(32,101)]
    lag = int(np.argmax(ac))+32
    phase = max(range(lag), key=lambda p: sum(f[p::lag]))
    grid = range(phase,len(f),lag)
    hits = []
    for t in grid:
        j = max(range(max(t-4,0), min(len(f),t+5)), key=f.__getitem__)
        if f[j] > cutoff:
            hits.append(j)
    confidence = min(max(ac), len(hits)/len(grid), len(hits)/len(peaks))
    result["confidence"] = round(confidence, 3)
    if confidence < .48 or len(hits) < 7:
        return result
    result.update(bpm=round(6000/lag,2), beats=[(i+2)/100 for i in hits])
    # 强拍按实测重音，乐句仅提示间隔足够的强重音，绝不推断固定拍号。
    for i in hits:
        if f[i] >= np.median(f[hits])*1.22:
            sec = (i+2)/100
            result["strong"].append(sec)
            if not result["phrases"] or sec-result["phrases"][-1] >= lag*.075:
                result["phrases"].append(sec)
    return result


def timing(job, fps, total):
    result = rhythm(job.get("music"), total/fps)
    shots = [dict(s) for s in job["shots"]]
    locked = job["protect"]
    for a,b in locked:
        need(type(a) == type(b) == int and 0 <= a < b <= total, "保护段越界")
    for i,s in enumerate(shots):
        for field in ("cut","camera"):
            if field not in s:
                continue
            spec = s[field]
            origin = s["end"] if field == "cut" else spec["frame"]
            lo,hi = spec["window"]
            need(all(type(k)==int for k in (origin,lo,hi)) and 0 <= lo <= origin <= hi <= total,
                 "调整窗错误")
            if field == "cut":
                need(i+1 < len(shots), "片尾不可改长")
                right = shots[i+1]
                lo = max(lo, s["start"]+s["minimum"], s.get("camera",{}).get("frame",-1)+1)
                hi = min(hi, right["end"]-right["minimum"], right.get("camera",{}).get("frame",total))
            else:
                lo,hi = max(lo,s["start"]),min(hi,s["end"]-1)
            need(lo <= origin <= hi, "原轴已不满足观察或运动时长")
            if job["branch"] == "archival" or job.get("locked") is not False:
                continue
            limit = {"scenic":3,"artifact":2,"cooking":4}[job["branch"]]
            groups = ["phrases","strong","beats"] if field=="cut" else ["strong","beats"]
            for group in groups:
                choices = [round(t*fps) for t in result[group]]
                valid = [j for j in choices if lo<=j<=hi and abs(j-origin)<=limit and
                         not any(min(origin,j)<b and max(origin,j)>=a for a,b in locked)]
                if valid:
                    target = min(valid,key=lambda j:abs(origin-j))
                    if field == "cut":
                        s["end"] = right["start"] = target
                    else:
                        s["camera"] = dict(spec,frame=target)
                    break
    return dict(result, shots=shots)


def mix(job, fps, total, folder):
    picture = local(job["preview"])
    probe(picture, fps, total)
    args = ["ffmpeg","-v","error","-xerror","-n","-protocol_whitelist","file","-i",picture]
    sound = job["sound"]
    silent = sound["mode"] == "silent"
    events = sound["events"]
    record = []
    if silent:
        need(not events and not job.get("music"), "无声模式含音源")
        args += ["-map","0:v:0","-an"]
    else:
        need(sound["mode"]=="mix" and job["branch"]!="archival" and events,"音轨模式不符")
        step = 48000//fps
        n = step*total
        duck = np.ones(n, dtype="f")
        windows = sound["speech"]
        for a,b in windows:
            need(type(a)==type(b)==int and 0<=a<b<=total, "口播保护窗错误")
            a,b = a*step,b*step
            duck[a:b] = .2
            for x,y,left,right in [(max(0,a-2400),a,1,.2),(b,min(n,b+7200),.2,1)]:
                duck[x:y] = np.minimum(duck[x:y], np.linspace(left,right,y-x))
        need(any(e["kind"]=="music" for e in events)==bool(job.get("music")),"乐曲与事件表不符")
        need(any(e["kind"]=="voice" for e in events)==bool(windows),"口播与保护窗不符")
        bus = np.zeros((n,2),dtype="f")
        for e in events:
            kind = e["kind"]
            a,b = e["start"],e["end"]
            need(kind in ("ambient","foley","voice","music") and type(a)==type(b)==int and
                 0<=a<b<=total and -80<=e["db"]<=0 and e["cue"].strip(),"事件时间、类型或增益不符")
            if kind=="foley":
                need(job["cues"][e["cue"]]==a, "拟音与动作帧不符")
            if kind=="music":
                need(e["file"]==job["music"] and a==0,"分析与混音须使用同起点剪辑")
            p = local(e["file"])
            need(sha(p)==e["sha256"],"音源有变")
            x = decode(p,48000,2,(b-a)/fps)
            count = (b-a)*step
            need(len(x)>=count and abs(x[:count]).max()>1e-6,"音源不足或为静音")
            y = x[:count]*(10**(e["db"]/20))
            if kind=="voice":
                # 口播母带可以含气口，检测明显越过保护窗的语音。
                levels = np.max(abs(x[:count]).reshape(b-a,-1),axis=1)
                need(all(any(u<=a+i<v for u,v in windows) for i in np.flatnonzero(levels>.03)),
                     "明显口播未纳入避让窗")
            else:
                y *= duck[a*step:b*step,None]
            bus[a*step:b*step] += y
            record.append(dict(e, sample=a*step, peak=float(abs(y).max())))
        peak = float(abs(bus).max())
        need(1e-6<peak<=.89,"预混静音或峰值过高，请调增益")
        wav = folder/"mix.wav"
        subprocess.run(["ffmpeg","-v","error","-n","-f","f32le","-ar","48000","-ac","2","-i","-",
                        "-c:a","pcm_s24le",wav],input=bus.tobytes(),check=True)
        args += ["-i",wav,"-map","0:v:0","-map","1:a","-c:a","aac","-b:a","256k"]
    dest = folder/"preview.mp4"
    run(*args,"-c:v","copy","-movflags","+faststart",dest)
    streams = probe(dest,fps,total)
    need(len(streams)==int(not silent), "成品音轨数不符")
    if streams:
        st = streams[0]
        need(st["channels"]==2 and st["sample_rate"]=="48000" and abs(float(st["duration"])-total/fps)<.023
             and abs(float(st["start_time"]))<.001, "声道、采样率或音画长度不符")
        out = decode(dest,48000,2,total/fps)
        need(len(out)>=n and .00001<abs(out).max()<1, "AAC 空轨、截断或削波")
    return dict(events=record, audio=len(streams), frames=total, fps=fps, sha256=sha(dest))


FONT = Path(os.environ.get("REEL_FONT_DIR", Path.home()/"Library/Fonts")).expanduser()
TONE_ROLES = {"scenic":["全景","建筑细节","历史故事"],"artifact":["全貌","材质","结构揭示"],
             "cooking":["食材","烹制","成菜"]}


def board(job, fps, total, folder, tone):
    shots = job["shots"]
    needs = TONE_ROLES.get(job["branch"])
    if tone:
        need(needs,"老照片不走代表镜审核")
        shots = [s for s in shots if s.get("role") in needs]
        need(len({sha(local(s["image"])) for s in shots if s.get("image")})>=3 and set(s["role"] for s in shots)==set(needs),"缺代表镜 "+str(needs))
    face = ImageFont.truetype(str(FONT/"NotoSansSC-Bold.otf"),20)
    missing = []
    rows = []
    for i,s in enumerate(shots):
        k = i%12
        if not k:
            page = Image.new("RGB",(1500,360*((min(len(shots)-i,12)+2)//3)),"#14232b")
            draw = ImageDraw.Draw(page)
        x,y = (k%3)*500+16,(k//3)*360+12
        text = f'{s["id"]}   {s["start"]/fps:.2f}–{s["end"]/fps:.2f}s    {s.get("role","")}'
        draw.text((x,y),text,font=face,fill="#f1c689")
        try:
            p = local(s["image"])
            with Image.open(p) as im:
                img = ImageOps.contain(im.convert("RGB"),(465,198))
            page.paste(img,(x+(465-img.width)//2,y+36))
            digest = sha(p)
        except (KeyError,OSError,ValueError):
            draw.text((x+156,y+92),"缺镜 · 待补",font=face,fill="#ff8171")
            missing.append(s["id"])
            digest = None
        for n,line in enumerate([s["source"],s["action"][:22],s["action"][22:]]):
            draw.text((x,y+240+32*n),line[:21]+"…" if len(line)>22 else line,font=face,fill="#e6e2d9")
        rows.append(dict(s,sha256=digest))
        if k==11 or i==len(shots)-1:
            page.save(folder/f"board-{i//12+1}.png")
    result = dict(shots=rows,missing=missing,fps=fps)
    if not tone:
        preview = local(job["preview"])
        probe(preview,fps,total)
        result.update(preview=str(preview),preview_sha256=sha(preview))
    return result


def covers(job, design, folder):
    c = job["cover"]
    series = json.loads(local(c["series"]).read_text())
    font = FONT/"YouSheBiaoTiHei.ttf"
    need(ImageFont.truetype(str(font),42).getname()[0]=="YouSheBiaoTiHei","须优设标题黑")
    tag, end = series["tag"],series["end"]
    need(tag.strip() and end.strip() and series["theme"].strip(),"系列、片尾和主题不可缺")
    if job["branch"]=="archival":
        need(tag=="老照片里的"+c["city"],"老照片系列题签不符")
    bg = design["colors"].get("background") or series["background"]
    fg = series["ink"]
    need(all(re.fullmatch("#[0-9a-fA-F]{6}",c) for c in (bg,fg)),"请使用本片六位色值")
    metrics = {}
    for fmt,w,h in [("3x4",1200,1600),("4x3",1600,1200),("16x9",1920,1080)]:
        layout = c["layouts"][fmt]
        source = local(layout["raw"])
        x,y,r,b = layout["titleBox"]
        a,t,u,v = layout["subject"]
        need(0<=a<u<=w and 0<=t<v<=h and (r<=a or b<=t or x>=u or y>=v)
             and .03*w<=x<r<=.97*w and .03*h<=y<b<=.97*h,"标题区越界或遮挡主体")
        with Image.open(source) as im:
            need(im.size==(w,h),"提供对应构图的无字原底，不裁成品")
            im = im.convert("RGB")
        im.save(folder/(fmt+"-raw.png"))
        lines = layout["lines"]
        need(1<=len(lines)<=2 and all(s.strip() for s in lines) and "".join(lines)==c["title"],"主标文字不符")
        # 同一组锚点生成可编辑 SVG 和固定字形的缩略图。
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">',
               f'<image href="{fmt}-raw.png" width="{w}" height="{h}"/>']
        draw = ImageDraw.Draw(im)
        for size in range(min(300,b-y),30,-2):
            sizes = [round(size*.42)]+[size]*len(lines)
            faces = [ImageFont.truetype(str(font),n) for n in sizes]
            texts = [tag]+lines
            boxes = [face.getbbox(s,stroke_width=3) for face,s in zip(faces,texts)]
            if max(q-l for l,_,q,_ in boxes)<=r-x and sum(sizes)*1.16<=b-y:
                break
        else:
            raise ValueError("重排标题区")
        need(size*240/w>=13,"缩小主标题不可读，扩大字号或换行")
        top = y
        for s,face,box,n in zip(texts,faces,boxes,sizes):
            pos = (x-box[0],top-box[1])
            draw.text(pos,s,font=face,fill=fg,stroke_width=3,stroke_fill=bg)
            svg.append(f'<text x="{pos[0]}" y="{pos[1]+face.getmetrics()[0]}" font-size="{n}" font-family="YouSheBiaoTiHei" fill="{escape(fg)}" stroke="{escape(bg)}" stroke-width="6" paint-order="stroke">{escape(s)}</text>')
            top += round(1.16*n)
        (folder/(fmt+".svg")).write_text("\n".join(svg+["</svg>"]))
        im.save(folder/(fmt+".png"))
        for width in (240,300):
            im.resize((width,round(width*h/w)),Image.Resampling.LANCZOS).save(folder/f"{fmt}-{width}.png")
        metrics[fmt] = dict(layout,sha256=sha(source),titlePx240=round(size*240/w,1))
    canvas,safe = design["canvas"],design["safe"]
    for label,text in (("tag",tag),("end",end)):
        img = Image.new("RGBA",(canvas["width"],canvas["height"]))
        region = (safe["leftTag"][0],safe["header"][0],safe["leftTag"][1],safe["header"][1]) if label=="tag" and "leftTag" in safe else safe["subject"]
        x,y,r,b = region
        for n in range(56,25,-1):
            face = ImageFont.truetype(str(FONT/"NotoSansSC-Bold.otf"),n)
            l,t,q,z = face.getbbox(text,stroke_width=2)
            if q-l<=r-x and z-t<=b-y:
                break
        else:
            raise ValueError("题签或片尾太长")
        ImageDraw.Draw(img).text((x-l if label=="tag" else (x+r-q-l)//2,(y+b-z-t)//2),text,
                                 font=face,fill=fg,stroke_width=2,stroke_fill=bg)
        img.save(folder/(label+".png"))
    return dict(series=series,font=sha(font),formats=metrics)
