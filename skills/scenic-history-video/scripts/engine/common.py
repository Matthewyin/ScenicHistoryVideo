"""本片目录运行，所有工作文件使用相对路径。"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "2.0.3"
SCRIPTS = Path(__file__).resolve().parents[1]
PUBLIC = SCRIPTS.parent / "references/video-production"
if not PUBLIC.is_dir():
    PUBLIC = SCRIPTS.parents[2] / "references/video-production"
FF = os.getenv("FFMPEG_BIN", "ffmpeg")
PROBE = os.getenv("FFPROBE_BIN", "ffprobe")


def need(cond, message):
    if not cond:
        raise ValueError(message)


def local(name):
    p = Path(name)
    need(p.parts and not p.is_absolute() and not any(x.startswith(".") for x in p.parts)
         and not any(x.is_symlink() for x in (p, *p.parents)), f"只接受片内普通路径 {name}")
    return p


def digest(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def save(p, obj):
    p = local(p)
    p.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False, mode="w", encoding="utf8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(f.name, p)


def record(path):
    return dict(path=str(path), sha256=digest(path))


def config():
    return read(local("scenic.json"))


def env(names):
    values = {}
    file = Path(os.getenv("SCENIC_ENV", "../../.env"))
    if file.is_file():
        for line in file.read_text().splitlines():
            k, _, v = line.removeprefix("export ").partition("=")
            if k.strip() in names:
                values[k.strip()] = re.split(r"\s+#", v)[0].strip().strip("\"'")
    return {n: os.environ.get(n) or values.get(n, "") for n in names}


def check():
    mf=read("render-manifest.json")
    for name,sha in mf["tools"].get("sources",{}).items():
        need(digest(Path(__file__).with_name(name))==sha,"引擎已变更，先核查返修范围并重新执行 plan --revise")
    subprocess.run([sys.executable, PUBLIC / "scripts/project.py", "check", "."], check=True)


def ff(*args):
    return subprocess.run([FF, "-nostdin", "-v", "error", "-y", *map(str, args)], check=True)


def font(name, size):
    from PIL import ImageFont
    path = Path(name)
    if not path.suffix:
        path = path.with_suffix(".otf")
    for f in (path, Path.home() / "Library/Fonts" / path.name):
        if f.is_file():
            return ImageFont.truetype(str(f), size)
    return ImageFont.truetype(str(path), size)


def hook(fn, *args):
    import runpy
    return runpy.run_path(str(local("custom.py")))[fn](*args)


def explicit_decision(body, role, scope):
    """只认完整决定句。范围、原始编号及送审摘要另由绑定行核对。"""
    text=re.sub(r"[。.!！]$", "", body.strip())
    if role=="independent":
        if text in ("通过","审核通过","审查通过","独立审核通过","PASS"):
            return True
        if scope.startswith(("samples-","visual-")):
            return bool(re.fullmatch(r"(?:本批|本次|该|此)?样张(?:审核|审查|复核)?通过",text))
        if scope=="script":
            return text in ("口播稿审核通过","口播稿审查通过","史实二审通过")
        return bool(re.fullmatch(r"C[0-9]+",scope)) and text in ("本段审核通过","本章审核通过")
    if role!="user":
        return False
    if text in ("同意","明确同意","批准","APPROVED","同意按此版继续"):
        return True
    if scope.startswith(("samples-","visual-")):
        return bool(re.fullmatch(r"我?(?:明确)?同意(?:按(?:此|该|本批)样张继续|使用(?:此|该|本批)样张)",text))
    if scope.startswith("music-"):
        return bool(re.fullmatch(r"同意使用(?:本|此|该)(?:(?:片|视频|项目|场景|(?:隔离)?用例)的)?(?:曲|曲目|配乐|音乐|合成音)",text))
    if scope.startswith("cover-"):
        return text in ("同意按此风格制作封面","同意使用此封面","同意此封面方案")
    if scope=="title":
        return text in ("同意使用此标题","同意使用本标题","批准此标题")
    if scope=="voice":
        return text in ("同意使用此配音","同意使用本版配音","同意按此版锁轴")
    return bool(re.fullmatch(r"C[0-9]+",scope)) and text in ("同意按此预览继续","同意本段定稿","同意本章定稿")


def approval(scope, inputs, roles=("independent","user"), *, files=None, project=None):
    """核对独立文件的范围与原件摘要。身份和原始记录由复核人回查。"""
    need(re.fullmatch(r"[A-Za-z0-9_-]+",scope),"审批范围非法")
    # 推送同批包含配置或审批材料时，核对实际待发副本。
    files=files or {}
    project=project or config()
    expected=key([project["slug"],scope,inputs])
    evidence={}
    for role in roles:
        name=f"reviews/{scope}-{role}"
        path=files.get(name+".json") or local(name+".json")
        need(path.is_file(),f"缺少 {path}，送审摘要 {expected}")
        doc=read(path)
        result="PASS" if role=="independent" else "APPROVED"
        need(doc.get("scope")==scope and doc.get("role")==role and doc.get("decision")==result
             and doc.get("signature")==expected,f"决定未通过或已过期 {scope} {expected}")
        ref=doc.get("reference","")
        need(isinstance(ref,str) and re.fullmatch(r"[A-Za-z0-9_-]{6,100}",ref)
             and not re.search(r"pending|reject|placeholder|unknown|mock|test|todo|false|denied|example|dummy|^0+$",ref,re.I),
             "须填原始审查或消息编号")
        source=files.get(name+".md") or local(name+".md")
        original=source.read_bytes() if source.is_file() else b""
        need(original and hashlib.sha256(original).hexdigest()==doc.get("sha256"),"决定原文缺失或被替换")
        lines=original.decode("utf8").strip().splitlines()
        need(lines and lines[-1]==f"{ref} {role} {result} {scope} {expected}" and
             explicit_decision("\n".join(lines[:-1]),role,scope),
             "核对原始决定与绑定行")
        need(ref not in evidence,"独审与用户确认不能共用编号")
        evidence[ref]=record(path)
    return evidence


def confirmed(chunk):
    need(chunk.get("signature") and Path("scenic.json").is_file(),"缺少本片分段签名或配置")
    inputs={"signature":chunk["signature"]}
    for name in ("preview","output","board"):
        entry=chunk.get(name)
        need(entry and entry["sha256"]==digest(local(entry["path"])),f"{name} 与送审版不符")
        inputs[name]=entry["sha256"]
    review=approval(chunk["id"],inputs)
    chunk.update(state="confirmed",review=review)


def fixture(cfg):
    if not cfg.get("fixture"):
        return False
    need(cfg["fixture"] is True and cfg["slug"].startswith(("scenic-demo-","scenic-v2-")),"测试模式限独立小样")
    need(Path.cwd().name==cfg["slug"],"测试短名必须与独立目录一致")
    return True
