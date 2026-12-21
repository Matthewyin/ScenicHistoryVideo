"""本机离线冻结动效分镜。只生成片内数据，不签署授权或改动审批。"""
import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from motion_layer import local, sha, read, require, write, validate_design, key

HERE = Path(__file__).resolve().parent


def sample(job, order):
    require(os.getenv("GSAP_DIST"), "请设置 GSAP_DIST，指向本机 GSAP 3.15.0 的 dist 目录")
    folder = Path(os.environ["GSAP_DIST"]).expanduser()
    require(folder.is_absolute(), "GSAP_DIST 须为绝对路径")
    chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    scripts = [folder/(name+".min.js") for name in ("gsap","MotionPathPlugin","DrawSVGPlugin")]
    require(all(p.is_file() for p in scripts) and Path(chrome).is_file(), "缺少本机 Chrome 或 GSAP 3.15.0 及双插件，核对 CHROME_BIN、GSAP_DIST")
    scripts.append(HERE/"motion.js")
    source = '<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';script-src \'unsafe-inline\';style-src \'unsafe-inline\'"><body><svg></svg><pre></pre>'
    for script in scripts:
        source += "<script>"+script.read_text()+"\n</script>"
    args = json.dumps([job, order], allow_nan=False).replace("<","\\u003c")
    source += """<script>try {document.querySelector('pre').textContent=JSON.stringify(sample(...ARGS))}
    catch(e){document.querySelector('pre').textContent=JSON.stringify({error:String(e)})}</script>""".replace("ARGS",args)
    with tempfile.TemporaryDirectory() as d:
        page = Path(d,"index.html")
        page.write_text(source)
        cmd = [chrome,"--headless","--no-first-run","--no-default-browser-check","--disable-background-networking",
               "--disable-extensions","--disable-sync","--disable-component-update","--host-resolver-rules=MAP * ~NOTFOUND",
               "--disable-gpu","--user-data-dir="+d+"/profile","--dump-dom",page.as_uri()]
        proc = subprocess.run(cmd, capture_output=True, timeout=90)
        match = re.search(r"<pre>(.*?)</pre>",proc.stdout.decode(),re.S)
        require(proc.returncode==0 and match,"本机 Chrome 求值失败，请核对浏览器与离线脚本")
        data = json.loads(html.unescape(match[1]))
        require("error" not in data, data.get("error"))
    data["tools"] = {p.name:sha(p) for p in [*scripts, Path(__file__)]}
    data["tools"]["chrome"] = subprocess.check_output([chrome,"--version"],text=True).strip()
    return data


def bake(source, profile, reverse=False):
    design_hash=sha("design-tokens.json")
    design = read("design-tokens.json")
    validate_design(design,profile)
    path = local(source)
    require(path.suffix==".json" and path.parts[0]=="assets","使用 assets 下的动效分镜 JSON")
    inputs={str(path):sha(path),"design-tokens.json":design_hash}
    job = read(path)
    a,b = job["start"],job["end"]
    require(type(a)==type(b)==int and 0<=a<b and job["tracks"],"须给出全局整数帧区间及非空轨道")
    job.update(fps=design["canvas"]["fps"],easing=design["motion"]["easing"])
    ids = set()
    files = [path]
    for t in job["tracks"]:
        require(t["id"] not in ids and t["id"] and t.get("kind") in ("trace","move","focus","label","wipe","route"),"轨道重名或类型错误")
        ids.add(t["id"])
        require(sum(k in t for k in ("anchors","at","path","pin"))<=1,"每轨仅选一种定位方式")
        require(t["kind"]!="trace" or t.get("stroke"),"描线缺少 SVG")
        require(t["kind"]!="wipe" or t.get("image"),"转场缺少净图")
        require(t["kind"]!="route" or profile=="scenic" and sum(u["kind"]=="route" for u in job["tracks"])==1,"地图只能有一条进度轨")
        if t["kind"]=="label":
            require(t.get("text","").strip(),"短签文字不能为空")
        for field in ("stroke","path"):
            if field in t:
                require(re.fullmatch(r"M[0-9eE., +LQCZ\-]+",t[field]),"使用单段绝对 SVG 路径 M/L/Q/C/Z")
        if t.get("image"):
            p=local(t["image"])
            require(p.parts[0]=="assets" and p.suffix==".png","动效图须为片内净 PNG")
            files.append(p)
            inputs[str(p)]=sha(p)
        if "anchors" in t:
            require(len(t["anchors"])==b-a,"投影锚点须覆盖每一帧，遮挡帧填 null")
    order=list(range(a,b))
    data=sample(job,order[::-1] if reverse else order)
    require(all(sha(name)==digest for name,digest in inputs.items()),"冻结期间输入变化")
    data.update(job=job, design=inputs.pop("design-tokens.json"), inputs=inputs)
    folder=local("assets/motion")
    dest=local(folder/(key(data)+".json"))
    if not dest.exists():
        write(dest,data)
    require(read(dest)==data,"动效包冲突，请保留损坏版本并核查")
    for p in [*files,dest]:
        print(sha(p),p)
    return str(dest)


def main(profile):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("--reverse",action="store_true",help="逆序求值复验")
    args=parser.parse_args()
    bake(args.source,profile,args.reverse)
