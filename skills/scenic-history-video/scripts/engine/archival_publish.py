"""短片标题、真实照片封面与本地发布稿。所有审批留在本机。"""
import hashlib
import re
import tempfile
from pathlib import Path
from PIL import Image, ImageOps
from check_subtitles_and_copy import check_forbidden_text
from .archival import selected, selection, interaction, present, rights
from .publish_copy import edit_copy
from .archival_render import verify_delivery, output, photo, verify
from .common import approval, digest, font, key, local, need, read, save
from .cover import title_font
from .render import label

START = "<!-- scenic-history-video:archival:start -->"
END = "<!-- scenic-history-video:archival:end -->"
FIELDS = ("cover_title","channels_title","xhs_title","channels","xhs","topics","channels_pin","xhs_pin")


def copy_text(plan, spec):
    where, question = interaction(plan)
    errors = []
    for k in FIELDS:
        value = spec[k]
        need(present(value) and not re.search(r"[?？]|留言|评论区|点赞|请关注|欢迎补充|你还记得|告诉我|投票|转发", value), "正文和置顶中的互动须统一交给 interaction")
        check_forbidden_text(k, value, errors)
    check_forbidden_text("互动", question, errors)
    need(not errors, "、".join(errors))
    titles = [spec[k].strip() for k in FIELDS[:3]]
    need(len(set(titles)) == 3 and 8 <= len(titles[0]) <= 12 and len(titles[1]) <= 16 and len(titles[2]) <= 20
         and not any("/" in t for t in titles), "三层标题字数或去重不符")
    need(2 <= len(spec["signal"]) <= 4 and titles[0].count(spec["signal"]) == 1, "只标一处信号词")
    texts = dict(spec)
    if where and where != "screen":
        texts[where] += question
    credits = []
    for s in plan["shots"]:
        c = s["credit"]
        if c.get("attribution"):
            need(present(c["attribution"]), "署名内容异常")
            credits.append(" · ".join(filter(None, (c["author"], c["attribution"], s.get("license"), s.get("modification")))))
    for track in plan["music"]:
        if track.get("attribution"):
            credits.append("配乐 · "+track["attribution"])
    return "\n\n".join([
        "## 老照片短片 · 老照片里的"+plan["city"]+" · "+plan["version"],
        "封面主标　"+titles[0], "### 视频号 · "+titles[1], texts["channels"], "置顶草稿　"+texts["channels_pin"],
        "### 小红书 · "+titles[2], texts["xhs"], texts["topics"], "置顶草稿　"+texts["xhs_pin"],
        *(["### 两平台正文均须附上的署名", *dict.fromkeys(credits)] if credits else [])
    ])


def merge(path, body):
    """保留原字节。标记内人工编辑、标签损坏或并发变化时拒写。"""
    edit_copy(local(path), lambda source: short_block(source, body))


def short_block(source, body):
    need("<!--" not in body, "标记冲突")
    def block(content):
        sha = hashlib.sha256(content.encode()).hexdigest()
        return f"{START}\n<!-- sha256 {sha} -->\n{content}\n{END}"
    if START in source:
        before, _, tail = source.partition(START)
        inside, _, after = tail.partition(END)
        prior = inside.split("\n", 2)[-1].removesuffix("\n")
        need(block(prior) == START+inside+END, "短片区已手改，请人工合并")
        text = before + block(body) + after
    else:
        text = source + ("\n\n" if source else "") + block(body) + "\n"
    return text


def cover(plan, spec, shot, face, folder):
    need(digest(local(shot["path"])) == shot["sha256"], "封面照片已变化")
    im = photo(shot["path"])
    base = Image.new("RGB",(1200,1600),plan["colors"]["background"])
    full = ImageOps.contain(im,(1200,900),Image.Resampling.LANCZOS)
    base.paste(full,((1200-full.width)//2,900-full.height))
    base.save(folder/"cover-raw.png")
    color = plan["colors"]["subtitle"]
    series = "老照片里的"+plan["city"]
    label(base,(72,990),series,font("NotoSansSC-Bold.otf",57),(60,920,1140,1050),color,width=0,anchor="lm")
    title, word = spec["cover_title"], spec["signal"]
    a = title.index(word)
    cuts = [i for i in range(1,len(title)) if not a < i < a+len(word)]
    cut = spec.get("break",min(cuts,key=lambda i: abs(2*i-len(title))))
    need(cut in cuts, "标题断行截断信号词")
    size = min(193, int(1045/max(cut,len(title)-cut)))
    heading = face.font_variant(size=size)
    for start,end,y in ((0,cut,1160),(cut,len(title),1360)):
        for j in range(start,end):
            x = 72+int(heading.getlength(title[start:j]))
            label(base,(x,y),title[j],heading,(50,1050,1150,1480),"#FFCD6D" if a <= j < a+len(word) else color,width=0,anchor="lm")
    if plan["test"]:
        label(base,(1100,990),"仅供测试",font("NotoSansSC-Bold.otf",38),(800,910,1140,1050),color,width=0,anchor="rm")
    base.save(folder/"cover.png")
    for w in (240,300):
        base.resize((w,w*4//3),Image.Resampling.LANCZOS).save(folder/f"phone-{w}.png")


def prepare_copy(plan):
    from .assets import registered
    path = local("archival-copy.json")
    spec = read(path) if path.exists() else {}
    failures = []
    rows = {row["path"]:row for row in read(local("archival.json"))["shots"]}
    for shot in plan["shots"]:
        if shot.get("map") or spec.get("cover_id",shot["photo_id"]) != shot["photo_id"]:
            continue
        allowed = rows[shot["path"]].get("cover_ok")
        if (spec.get("cover_ok",allowed) if "cover_id" in spec else allowed) is not True:
            continue
        try:
            rights(dict(shot,cover_ok=allowed), registered(local(shot["path"])), cover=True)
        except ValueError as error:
            failures.append(str(error))
            continue
        break
    else:
        raise ValueError("无已核准封面用途的入选照片 " + "、".join(failures))
    place, date, detail = shot["place"], shot["verified_time"], shot["detail"]
    title = "从老照片中看"+place if len(place)>=2 else "老照片里的"+place+"一景"
    if len(title)>12:
        title = "老照片里的城市一角"
    defaults = dict(cover_id=shot["photo_id"],cover_ok=True,cover_title=title,signal=place if 2<=len(place)<=4 and title.count(place)==1 else "照片",
                    channels_title=(place+"的旧影") if len(place)<=13 else "镜头里的旧日街景",
                    xhs_title=("在老照片中看"+place) if len(place)<=14 else "沿着老照片看城市一角",
                    channels=f"{date}，{place}。画面中可见{detail}。",
                    xhs="。".join(f'{s["verified_time"]} · {s["place"]}　{s["caption"]}' for s in plan["shots"] if not s.get("map")),
                    topics=f'#老照片 #{plan["city"]} #{place}',channels_pin=f"留意画面中的{detail}。",
                    xhs_pin=f"封面摄于{date}，地点是{place}。")
    if "cover_title" not in spec and title.startswith("从老照片中看"):
        defaults["break"] = 5
    defaults.update(spec)
    return defaults, shot, copy_text(plan,defaults)


def publish(plan, action, project_copy=False, *, write_draft=False):
    base = output(plan)
    first = selected(plan)
    if action in ("final","publish") and not plan["test"]:
        delivery = verify_delivery(plan)
    spec, shot, body = prepare_copy(dict(plan,music=[]) if action=="cover" and not write_draft else plan)
    face = title_font()
    folder = base/"cover" if plan["test"] else local("cover-image/archival/"+plan["version"])
    inputs = dict(title=spec["cover_title"], city=plan["city"], colors=plan["colors"],
                  style={k:spec.get(k) for k in ("cover_id","signal","break","cover_ok")},
                  source=shot["sha256"], font=digest(face.path), label_font=digest(font("NotoSansSC-Bold.otf",57).path), code=digest(__file__))
    if folder.exists() and read(local(folder/"layout.json"))["inputs"] != inputs:
        folder = local(folder/"revisions"/key(inputs))
    if not folder.exists() and action == "cover":
        folder.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            stage = Path(tmp).relative_to(Path.cwd())/"cover"
            stage.mkdir()
            cover(plan,spec,shot,face,stage)
            save(stage/"layout.json",dict(inputs=inputs, files=[dict(path=str(folder/p.name),sha256=digest(p)) for p in sorted(stage.glob("*.png"))]))
            stage.rename(folder)
    need(local(folder/"layout.json").is_file(), "缺少本版成图，先运行 archival cover")
    layout = read(local(folder/"layout.json"))
    need(layout["inputs"] == inputs, "封面输入已变动，另起版本")
    need({Path(f["path"]) for f in layout["files"]} == {folder/n for n in ("cover.png","cover-raw.png","phone-240.png","phone-300.png")}, "缺少封面交付物")
    verify(layout["files"])
    scope = "archival-"+plan["version"]+"-cover-image"
    proof = dict(selection=selection(plan), image=digest(folder/"cover.png"))
    if write_draft:
        draft = local(base/"drafts"/(key(body)+".md"))
        draft.parent.mkdir(parents=True,exist_ok=True)
        if draft.exists():
            need(draft.read_text()==body, "本地短片文案已变更")
        else:
            with draft.open("x",encoding="utf8") as stream:
                stream.write(body)
    if action=="cover":
        print("成品封面",folder/"cover.png",scope,key([plan["slug"],scope,proof]))
        return
    if not plan["test"]:
        confirmed = approval(scope,proof,("user",),project=plan)
        need(first.keys().isdisjoint(confirmed), "选片和封面须分别确认")
        receipt = dict(delivery=key(delivery),cover=proof,copy=key(body),selection_review=first,cover_review=confirmed)
        record = local(base/"final"/(key(receipt)+".json"))
        if record.exists():
            need(read(record)==receipt,"定稿记录已变更")
        else:
            save(record,receipt)
        print("已核对选片、机检与成图",record)
    else:
        need(action!="final","测试片无生产定稿")
    if action == "publish":
        path = base/"发布稿.md" if plan["test"] else Path("发布稿.md")
        if project_copy:
            need(not plan["test"] and plan["slug"].endswith("-archival"), "测试目录不得写入正片")
            project = Path.cwd().parent/plan["slug"].removesuffix("-archival")
            need(project.name and project.is_dir() and not project.is_symlink(), "找不到同级对应正片")
            path = project/path
            edit_copy(path, lambda source: short_block(source, body))
        else:
            merge(path, body)
        print("仅本地草稿",path)
