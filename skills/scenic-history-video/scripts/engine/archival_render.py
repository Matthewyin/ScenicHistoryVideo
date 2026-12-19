"""独立短片的逐帧取景、分段缓存、连续配乐和机检。"""
import math
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave
from PIL import Image, ImageOps
from .archival import selected, interaction, present
from .common import FF, SCRIPTS, digest, ff, font, key, local, need, read, record, save
from .render import ENCODE, RGB, label, smooth
from .master import mix


def camera(s, t, source_size=None):
    """按同一比例裁切两轴。焦点决定偏移，主体框与图内署名共同限制可移动范围。"""
    u = smooth(t)
    move = s["move"]
    x, y = s["focus"]
    z = {"push": u, "pull": 1-u, "horizontal": 1, "vertical": 1,
         "reveal": smooth(min(1, t*1.35)), "return": smooth(1-abs(2*t-1)), "match": u}[move]
    boxes = [s["subject"], s.get("credit_box", s["subject"])]
    left, top = [min(b[i] for b in boxes) for i in (0, 1)]
    right, bottom = [max(b[i] for b in boxes) for i in (2, 3)]
    if "end_focus" in s:
        if source_size is None:
            with Image.open(local(s["path"])) as im:
                source_size = im.size
        sw, sh = source_size
        h = s["from_height"]*(1-u)+s["to_height"]*u
        w = h*1008*sh/(s["view_height"]*sw)
        need(right-left <= w <= 1 and bottom-top <= h <= 1,
             "保护框超出视野，请扩大起幅或使用整图留边拉远")
        def place(a,b,length,lo,hi):
            center = a*(1-u)+b*u
            return min(lo, 1-length, max(0, hi-length, center-length/2))
        l = place(x,s["end_focus"][0],w,left,right)
        top = place(y,s["end_focus"][1],h,top,bottom)
        return l,top,min(1,l+w),min(1,top+h)
    crop = min(.23 if move == "reveal" else .16, 1-(right-left), 1-(bottom-top)) * z
    def axis(focus, lo, hi, pan):
        a, b = max(0, hi-1+crop), min(crop, lo)
        if pan:
            return a+(b-a)*(1-u if focus < .5 else u)
        return min(b, max(a, focus-(1-crop)/2))
    dx = axis(x, left, right, move == "horizontal")
    dy = axis(y, top, bottom, move == "vertical")
    box = dx, dy, min(1., dx+1-crop), min(1., dy+1-crop)
    need(0 <= dx <= left and 0 <= dy <= top and right <= box[2]+1e-9 and bottom <= box[3]+1e-9, "主体或署名越界")
    return box


def photo(path):
    with Image.open(local(path)) as im:
        need(im.format in ("JPEG", "PNG", "WEBP") and not getattr(im, "is_animated", False), "仅限静态照片")
        return ImageOps.exif_transpose(im).convert("RGB")


def size(im):
    scale = min(1008/im.width, 1130/im.height)
    return round(im.width*scale), round(im.height*scale)


def view(s, im, t):
    if s.get("whole_pull"):
        need(s["move"] == "pull" and "end_focus" not in s, "整图留边仅用于单焦点拉远")
        w,h = size(im)
        z = 1-.12*smooth(t)
        return (round(w*z),round(h*z)), (0,0,1,1)
    frame = (1008,s["view_height"]) if "end_focus" in s else size(im)
    return frame, camera(s, t, im.size)


def screen_focus(s, im, t):
    (w,h),(l,top,r,b) = view(s,im,t)
    x, y = s.get("end_focus",s["focus"]) if t == 1 else s["focus"]
    return 540-w/2+w*(x-l)/(r-l), 1410-h+h*(y-top)/(b-top)


def layout(plan, s, im, title, caption):
    base = Image.new("RGB", (1080, 1920), plan["colors"]["background"])
    colors = plan["colors"]
    fill, stroke = colors["subtitle"], colors["outline"]
    header = (s["verified_time"] + " · " + s["place"]).replace(" 年", "年")
    label(base, (46, 234), header, title, (42,205,560,265), fill, stroke, 1, "lm")
    label(base, (540,1455), s["caption"], caption, (42,1420,1038,1490), fill, stroke, shade=True)
    if plan["test"]:
        label(base, (602,234), "测试", title, (562,208,642,260), fill, stroke)
    where, text = interaction(plan)
    alt = None
    if where == "screen" and s.get("photo_id") == plan["interaction"]["photo_id"]:
        alt = base.copy()
        alt.paste(colors["background"], (0,1412,1080,1500))
        label(alt, (540,1455), text, caption, (42,1420,1038,1490), fill, stroke, shade=True)
    views = [view(s,im,t) for t in (0,.5,1)]
    need(len(set(views)) > 1, "保护框使运镜静止，请使用 pull 与 whole_pull=true 整图留边拉远，保留完整署名")
    def paint(t):
        out = (alt if alt and t >= .6 else base).copy()
        (w,h),(l,top,r,b) = view(s,im,t)
        crop = im.resize((w,h), Image.Resampling.BICUBIC, box=(l*im.width, top*im.height, r*im.width, b*im.height))
        out.paste(crop, (540-w//2,1410-h))
        return out
    return paint


def frames(plan, start, end, samples):
    title = font("NotoSansSC-Bold.otf", 28)
    caption = font("NotoSansSC-Bold.otf", 41)
    prev = last = None
    for i, s in enumerate(plan["shots"]):
        if s["start"] >= end or s["end"] < start:
            continue
        need(digest(local(s["path"])) == s["sha256"], "取景前照片摘要已变动")
        im = photo(s["path"])
        paint = layout(plan, s, im, title, caption)
        if s["end"] == start:
            prev, last = paint(1), screen_focus(s, im, 1)
            continue
        if s["move"] == "match":
            need(math.dist(last, screen_focus(s, im, 0)) <= 18, "同位焦点相差超过 18px，请校准净图或改硬切")
        n = s["end"]-s["start"]
        points = (0, n//2, n-1)
        exit_image = None
        if s.get("map") and plan["shots"][i+1].get("transition") == "fade":
            following = plan["shots"][i+1]
            need(digest(local(following["path"])) == following["sha256"], "地图后镜已换图")
            exit_image = layout(plan, following, photo(following["path"]), title, caption)(0)
        for j in points if samples else range(n):
            out = paint(j/(n-1))
            # 地图的出、入叠化都限定在标注时段内。下一镜首帧必须是完整照片。
            region = (36,280,1044,1410)
            if s.get("transition") == "fade" and j < 8 and not plan["shots"][i-1].get("map"):
                out.paste(Image.blend(prev.crop(region), out.crop(region), smooth((j+1)/9)), region)
            if exit_image is not None and j >= n-8:
                out.paste(Image.blend(exit_image.crop(region), out.crop(region), smooth((n-j)/9)), region)
            yield s["start"]+j, out, j in points
        prev, last = out, screen_focus(s, im, 1)


def soundtrack(plan, folder):
    need(len(plan["music"]) == 1, "须选定一条已核验纯器乐配乐")
    music = plan["music"][0]
    path = Path(music["file"])
    if path.is_symlink():
        from .remote import music_source
        src = music_source(path)
    else:
        src = local(path)
    need(path.parts[0] == "bgm" and music["sha256"] == digest(src) and music.get("instrumental") is True
         and music.get("no_content_id") is True and music.get("license_checked") is True
         and present(music.get("evidence")), "配乐许可、纯器乐或文件摘要未核准")
    first = music.get("offset", 0)
    n = plan["total_frames"]
    need(type(first) is int and first >= 0 and music.get("start", 0) == 0 and music.get("end", n) == n, "配乐区间错误")
    path = local(folder/"reference.wav")
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            target = Path(tmp)/"reference.wav"
            ff("-i", src, "-vn", "-af", f"aresample=48000,atrim=start_sample={first*1600}:end_sample={(first+n)*1600},"
               f"asetpts=PTS-STARTPTS,afade=in:d=0.18,afade=out:st={n/30-.55}:d=0.55",
               "-ar", 48000, "-ac", 2, "-c:a", "pcm_s16le", target)
            with wave.open(str(target)) as audio:
                need(audio.getnframes() == n*1600, "配乐长度不足，不循环填充")
            target.rename(path)
    return dict(track=record(path), source=music["sha256"])


def verify(entries):
    for item in entries:
        need(local(item["path"]).is_file() and digest(local(item["path"])) == item["sha256"], "审看对象已变更 " + item["path"])


def qc(video, n, folder, *extra):
    subprocess.run([sys.executable, SCRIPTS/"qc_video_master.py", "--video", video, "--expected-frames", str(n),
                    "--sweetspot-dir", folder/"sweetspot", "--json-out", folder/"qc.json", *extra], check=True)


def render(plan, target, start, end, samples=False):
    suffix = "chunk_"+target.name[1:]
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp)/"stage"
        folder.mkdir()
        video = folder/(suffix+"_video.mp4")
        proc = None
        if not samples:
            proc = subprocess.Popen([FF, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920",
                 "-r", "30", "-i", "-", "-an", "-vf", RGB, *ENCODE, "-threads", "3", str(video)], stdin=subprocess.PIPE)
        tiles = []
        try:
            for index, im, selected in frames(plan, start, end, samples):
                if selected:
                    tiles.append(im.resize((270,480)))
                    if samples:
                        im.save(folder/f"F{index:04}.png")
                if proc:
                    proc.stdin.write(im.tobytes())
        finally:
            if proc:
                proc.stdin.close()
                need(proc.wait() == 0, "分段编码失败")
        sheet = Image.new("RGB", (810, len(tiles)//3*480))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, (i%3*270, i//3*480))
        sheet.save(folder/"board.jpg", quality=95)
        if not samples:
            qc(video, end-start, folder, "--chunk-only", "--sample-frames", "8")
            ff("-i", video, "-i", target.parent/"reference.wav", "-af", f"atrim=start_sample={start*1600}:end_sample={end*1600},asetpts=PTS-STARTPTS",
               "-vf", "scale=540:960", "-c:v", "libx264", "-threads", 3, "-c:a", "aac", "-ar", 48000, "-ac", 2, folder/(suffix+"_preview.mp4"))
            # 机检在临时目录完成，清单只保留改名后的有效路径。
            report = read(folder/"qc.json")
            report["main_video"]["file"] = str(target/video.name)
            report["sweetspot_frames"] = [str(target/"sweetspot"/Path(f).name) for f in report["sweetspot_frames"]]
            (folder/"qc.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        folder.rename(target)


def watermark(plan, folder, clean, wm):
    layer = Image.new("RGBA", (1080,1920))
    text = plan["brand"].get("watermark", "@"+plan["brand"].get("account", "和二咪一起逛北京"))
    label(layer,(1037,234),text,font("LxgwWenKai-Regular.ttf",33),(645,208,1040,260),
          plan["colors"]["subtitle"]+"AC", plan["colors"]["outline"]+"70",1,"rm")
    layer.save(folder/"watermark.png")
    ff("-i",clean,"-i",folder/"watermark.png","-filter_complex","[0:v][1:v]overlay=0:0[v]",
       "-map","[v]","-map","0:a:0",*ENCODE,"-threads",3,"-c:a","copy","-movflags","+faststart",wm)


def output(plan):
    root = "output/test" if plan["test"] else "output"
    return local(f"{root}/archival/{plan['version']}")


def master(plan, root, chunks, evidence):
    folder = output(plan)
    need(not folder.exists(), "该版本已占用，核对失败目录并递增版本")
    folder.mkdir(parents=True)
    save(folder/"inputs.json", dict(plan=plan, evidence=evidence))
    paths = []
    (folder/"chunks").mkdir()
    for c in chunks:
        src = c/f"chunk_{c.name[1:]}_video.mp4"
        dst = folder/"chunks"/src.name
        shutil.copyfile(src,dst)
        need(digest(src) == digest(dst), "拼接副本不符")
        paths.append(f"file 'chunks/{src.name}'")
    playlist = folder/"concat.txt"
    playlist.write_text("\n".join(paths)+"\n")
    n = plan["total_frames"]
    audio = mix(folder, root, {}, n, True)
    base = plan["slug"]+"-老照片-"+plan["version"]
    clean, wm = folder/(base+".mp4"), folder/(base+"-水印版.mp4")
    ff("-f","concat","-safe",0,"-i",playlist,"-i",audio,"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac",
       "-ar",48000,"-ac",2,"-b:a","256k","-movflags","+faststart",clean)
    watermark(plan, folder, clean, wm)
    qc(clean, n, folder, "--chunks-dir",folder/"chunks","--watermark-video",wm,"--sample-frames","24")
    files = [clean, wm, folder/"qc.json", folder/"inputs.json", folder/"loudnorm.json", folder/"watermark.png"]
    files += sorted((folder/"sweetspot").glob("*.jpg"))
    save(folder/"delivery.json", dict(signature=key(plan), evidence=key(evidence), files=[record(f) for f in files],
                                        state="test" if plan["test"] else "awaiting_cover"))
    print("双版机检完成", folder)


def verify_delivery(plan):
    folder = output(plan)
    result = read(local(folder/"delivery.json"))
    need(result["signature"] == key(plan) and result["state"] == ("test" if plan["test"] else "awaiting_cover"), "非本版交付清单")
    verify(result["files"])
    inputs = read(local(folder/"inputs.json"))
    qc_result = read(local(folder/"qc.json"))
    required = {folder/p for p in ("qc.json", "inputs.json", "loudnorm.json", "watermark.png")}
    required.update(Path(f) for f in qc_result["sweetspot_frames"])
    for k in ("main_video", "watermark_video"):
        meta = qc_result[k]
        need(meta["nb_frames"] == plan["total_frames"], "终审帧数与本版不符")
        required.add(Path(meta["file"]))
    base = plan["slug"]+"-老照片-"+plan["version"]
    need(required == {Path(f["path"]) for f in result["files"]} and all(folder/(base+t) in required for t in (".mp4","-水印版.mp4")),
         "缺少本版双版、机检或抽帧")
    need(qc_result["passed"] is True and inputs["plan"] == plan and result["evidence"] == key(inputs["evidence"]), "终检或输入不一致")
    need(qc_result["sweetspot_frames"] and not qc_result.get("errors")
         and read(folder/"loudnorm.json")["second"]["normalization_type"]=="linear", "抽帧或响度机检不完整")
    return result


def segment_key(plan, tools, start, end, track):
    shots = [s for s in plan["shots"] if start <= s["start"] < end]
    if shots[0].get("transition") == "fade" or shots[0]["move"] == "match":
        shots.insert(0, next(s for s in plan["shots"] if s["end"] == start))
    if shots[-1].get("map"):
        following = next(s for s in plan["shots"] if s["start"] == end)
        if following.get("transition") == "fade":
            shots.append(following)
    return key([tools, plan["slug"], plan["test"], plan["interaction"], plan["colors"], shots, track["sha256"]])


def reuse(root, target, signature):
    """仅复用已校验的视频字节。新版本重新生成路径和文件摘要。"""
    previous = root.parent/("v"+str(int(root.name[1:])-1))
    index = local(previous/(target.name+".json"))
    if not index.is_file():
        return False
    old = read(index)
    if old["signature"] != signature:
        return False
    verify(old["files"])
    prior = local(previous/target.name)
    need(old["files"] == [record(local(p)) for p in sorted(prior.rglob("*")) if p.is_file()], "旧段文件不完整")
    shutil.copytree(prior, target)
    report = read(target/"qc.json")
    report["main_video"]["file"] = str(target/Path(report["main_video"]["file"]).name)
    report["sweetspot_frames"] = [str(target/"sweetspot"/Path(f).name) for f in report["sweetspot_frames"]]
    save(target/"qc.json",report)
    print("复用已核验分段", target)
    return True


def produce(plan, args):
    selected(plan)
    if args.action=="batch" and (output(plan)/"delivery.json").exists():
        verify_delivery(plan)
        return
    root = local(("output/test" if plan["test"] else "render")+"/archival-work/"+plan["version"])
    root.mkdir(parents=True, exist_ok=True)
    frozen = local(root/"manifest.json")
    tools = {name:digest(SCRIPTS/name) for name in ("engine/archival.py","engine/archival_render.py",
             "engine/common.py","engine/master.py","engine/render.py","qc_video_master.py")}
    tools.update(pillow=Image.__version__, ffmpeg=subprocess.check_output([FF,"-version"],text=True).splitlines()[0])
    tools.update({f:digest(font(f,32).path) for f in ("NotoSansSC-Bold.otf","LxgwWenKai-Regular.ttf")})
    if frozen.exists():
        prev = read(frozen)
        need(prev["plan"] == plan and prev["tools"] == tools, "本版分镜或依赖已变化，请递增版本")
        verify([prev["audio"]["track"]])
    else:
        need(not (root/"reference.wav").exists(), "音轨冻结中断，保留现场并递增版本")
    audio = soundtrack(plan, root)
    data = dict(plan=plan, tools=tools, audio=audio)
    if frozen.exists():
        need(data == read(frozen), "配乐已变更")
    else:
        save(frozen, data)
    evidence = {"inputs":key(data)}
    shots = plan["shots"]
    split = max(1,len(shots)//2)
    total = plan["total_frames"]
    cuts = [0] + ([shots[split]["start"]] if split < len(shots) else []) + [total]
    chunks = []
    if args.action == "render":
        need(args.domcheck and args.chunk in range(1,len(cuts)), "须指定有效 --chunk C01 和 --domcheck")
    for i, (start,end) in enumerate([(0,total), *zip(cuts,cuts[1:])]):
        stage = f"C{i:02}" if i else "samples"
        target = local(root/stage)
        entry = local(root/(stage+".json"))
        signature = segment_key(plan, tools, start, end, audio["track"])
        if not entry.exists():
            need(args.action == "batch" or args.action == ("render" if i else "samples") and (not i or args.chunk == i), "先完成 " + stage)
            need(not target.exists(), "该阶段写入曾中断，保留现场并递增版本")
            if not i or not reuse(root, target, signature):
                render(plan, target, start, end, not i)
            save(entry, dict(signature=signature, files=[record(local(p)) for p in sorted(target.rglob("*")) if p.is_file()]))
        index = read(entry)
        refs = index["files"]
        need(index["signature"] == signature and refs and refs == [record(local(p)) for p in sorted(target.rglob("*")) if p.is_file()],
             "分段依赖或文件已变更")
        names = {Path(r["path"]).name for r in refs}
        need("board.jpg" in names and (not i or {"qc.json",f"chunk_{i:02}_video.mp4",f"chunk_{i:02}_preview.mp4"} <= names),
             "审片文件不全")
        if args.action == "samples" or (args.action == "render" and args.chunk == i):
            print("缓存目录", target)
            return
        evidence[stage] = dict(files=refs)
        if i:
            chunks.append(target)
    master(plan, root, chunks, evidence)
