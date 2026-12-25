"""按明确文件清单传输，节点内只运行已部署的制作命令。"""
import json
import hashlib
import os
import stat
import contextlib
import shutil
import re
import shlex
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from .common import env, approval, SCRIPTS, PUBLIC, read, config, digest, key, local, need

STAGES = {"archival", "assets", "maps", "sandbox", "plan", "render", "master"}
NAMES = {"archival.json", "scenic.json", "render-manifest.json", "design-tokens.json", "research/资料阶段计划.md",
         "custom.py", "tts/manifest.json"}
TYPES = {"assets": "png jpg jpeg webp json mp4 mov wav ttf otf",
         "tts": "wav srt", "bgm": "mp3 wav flac m4a", "render": "png jpg mp4 json",
         "output": "mp4 srt json jpg png"}


def music_source(path,project=Path("."), *, freeze=None):
    """共享曲目只允许计划中指名的一首，目录及多跳链接不解引用。"""
    need(len(path.parts)==2 and path.parts[0]=="bgm" and not path.name.startswith(".")
         and path.suffix in (".wav",".mp3",".flac",".m4a"),"单曲路径错误")
    link=project/path
    need(link.is_symlink() and not link.parent.is_symlink(),"只允许单曲直属链接")
    setting=env(["BGM_LIBRARY_ROOT"])["BGM_LIBRARY_ROOT"]
    workspace=project.resolve().parents[1]
    roots=([Path(setting)] if setting else [])+[workspace/"bgm-library",Path.home()/"Coding/travel/bgm-library"]
    git=subprocess.run(["git","-C",workspace,"rev-parse","--path-format=absolute","--git-common-dir"],capture_output=True,text=True)
    if not git.returncode:
        roots.append(Path(git.stdout.strip()).parent/"bgm-library")
    existing=[root for root in roots if root.is_dir()]
    need(existing and (not setting or Path(setting).is_dir()) and all(root.samefile(existing[0]) for root in existing),"共享曲库缺失或分裂")
    root=existing[0].resolve()
    target=link.parent/link.readlink()
    need(not target.is_symlink() and target.parent.resolve()==root and target.is_file() and target.name==path.name,"链接越出曲库或曲名不符")
    track=target.resolve()
    if freeze:
        track=freeze(str(path),track)
    ledger=(root/"AUDIO_CREDITS.md").read_text()
    sha=digest(track)
    need(any(sha in line and track.name in line for line in ledger.splitlines()) and
         any(track.name in line and "可直接商用复用" in line for line in ledger.splitlines()),"共享曲目待核")
    need(str(path) in (project/"bgm/AUDIO_CREDITS.md").read_text(),"缺少本片分账")
    return track


def archival_request(cfg, items):
    return ("archival_version" in cfg or cfg.get("slug","").endswith("-archival") or Path.cwd().name.endswith("-archival")
             or Path("archival.json").is_file() or any(n == "archival" or n == "archival.json"
             or n.startswith(("reviews/archival-", "render/archival-work/", "output/archival/", "output/test/archival")) for n in items))


def archival_assets(files,cfg):
    """在首次连接之前核验整批净图。正片原视频、未入选文件和测试替身没有旁路。"""
    from PIL import Image
    from .archival import identity, unique, validate
    from .assets import registered, check_metadata
    identity(cfg)
    paths = [n for n in files if n.startswith("assets/") and n!="assets/manifest.json"]
    if not paths:
        return
    listing = read(files.get("archival.json") or local("archival.json"))
    ledger = files.get("assets/manifest.json") or local("assets/manifest.json")
    selected = []
    for name in paths:
        path = files[name]
        rows = [row for row in listing["shots"] if row["path"] == name]
        need(len(rows)==1 and path.suffix.lower() in (".jpg",".jpeg",".png",".webp"),
             "只同步短片核准入选的净图")
        need(not any(src.get("source")==name for k in ("photos","videos") for src in cfg.get(k,[])),
             "短片不能推送源文件")
        item = registered(path, name=name, ledger=ledger)
        row = rows[0]
        need(not item.get("test_only") and not row.get("test_only"), "只同步短片核准入选的净图")
        need(row.get("sha256",item["sha256"])==item["sha256"],"短片入选文件摘要不符")
        validate(row, item, row.get("map",False))
        check_metadata(path)
        with Image.open(path) as image:
            need(not getattr(image,"is_animated",False),"短片只允许静态图")
        if not row.get("map"):
            selected.append(dict(item,original_id=row["original_id"]))
    unique(selected)


def verify_transfer(files,cfg):
    from .assets import registered,validate_rights,check_metadata
    if "scenic.json" in files:
        need(read(files["scenic.json"])==cfg,"项目配置已变化，重新核对后再推送")
    if cfg.get("director") and "scenic.json" in files:
        from .flow import verify_release
        for shot in cfg.get("shots",[]):
            if "flow_identity" in shot:
                verify_release(shot)
    short = archival_request(cfg, files)
    if short:
        from .archival import build, selected, choose_music
        archival_assets(files,cfg)
        if "architecture" in cfg:
            from .architecture import archival_check
            archival_check(cfg,files)
        plan = build(cfg,files)
        need(not read(files.get("archival.json") or local("archival.json")).get("alternates"), "短片推送前须移除备选表")
        need(not plan["test"] or set(files) <= {"scenic.json"}, "测试素材须在节点隔离生成")
        selected(plan,files)
        if any(name.startswith("bgm/") for name in files):
            choose_music(plan,files)
    for name,path in files.items():
        if not short and name.startswith("assets/") and name!="assets/manifest.json":
            need(not any(a.get("source")==name for a in cfg.get("photos",[])),"不能同步照片原件")
            sources=[s for s in cfg.get("videos",[]) if s.get("source")==name]
            if sources:
                for item in sources:
                    validate_rights(item)
                    need(item.get("source_sha256")==digest(path),"源视频摘要不符")
            else:
                registered(path,name=name,ledger=files.get("assets/manifest.json"))
            if path.suffix.lower() not in (".ttf",".otf",".json"):
                check_metadata(path)
        elif name.startswith("bgm/"):
            matches=[(i,b) for i,b in enumerate(cfg.get("bgm",[])) if b["file"]==name]
            need(matches and all(b.get("sha256")==digest(path) for i,b in matches),"曲目未确认或摘要错误")
            if short:
                need(plan["music"][0]["file"]==name, "只能传入选配乐")
            else:
                for i,b in matches:
                    approval(f"music-{i}",b,("user",),files=files,project=cfg)
            check_metadata(path)
        elif name.startswith("tts/") and not name.endswith(".json"):
            mf=read(files.get("tts/manifest.json") or local("tts/manifest.json"))
            need(name in ("tts/"+mf["audio_wav"],"tts/"+mf["srt"]),"只传旁白母带与字幕")
            need(mf.get("hashes",{}).get(path.name)==digest(path),"母带或字幕摘要不符")
            if path.suffix==".wav":
                check_metadata(path)


def allowed(name, pull=False, *, freeze=None):
    path = Path(name)
    linked=not pull and path.parts[:1]==("bgm",) and path.is_symlink()
    if not linked:
        path=local(name)
    need(str(path)==name and re.fullmatch(r"[\w ./@()-]+",name) and
         not re.search(r"secret|credential|\.env|private|api[_-]?key|password|token(?!s\.json)|id_rsa|auth|cookie",name,re.I),
         "文件名不允许传输")
    root = path.parts[0]
    if name not in NAMES and not re.fullmatch(r"reviews/release-[\w-]+\.json",name) and not re.fullmatch(r"reviews/(?:archival-selection|visual-[\w-]+|flow-(?:use|legacy)-[\w-]+|samples-C[0-9]+|C[0-9]+|voice|music-[0-9]+)-(?:independent|user)\.(?:md|json)",name):
        need(root in TYPES and len(path.parts)>1 and path.suffix[1:].lower() in TYPES[root].split(), "路径不在白名单")
    if root=="tts" and name!="tts/manifest.json":
        mf=read("tts/manifest.json")
        need(name in ("tts/"+mf["audio_wav"],"tts/"+mf["srt"]),"只传旁白母带与字幕")
    if pull:
        need(root in ("render","output","assets") or name=="render-manifest.json", "只回传生产结果")
        need(not name.startswith("render/gongbi_assets/") or "/qc/" in name or path.suffix==".json", "序列留在节点")
    else:
        need(root not in ("output","render"), "不可推送产物")
        if linked:
            path=music_source(path,freeze=freeze)
        elif freeze:
            path=freeze(name,path)
        need(path.is_file(), f"缺少 {path}")
        need(path.stat().st_nlink==1,"拒绝多链接输入")
        if path.suffix.lower() in (".json",".md",".py",".srt"):
            text = path.read_text()
            if path.suffix.lower()==".json":
                obj=json.loads(text)
                text=json.dumps(obj,ensure_ascii=False)
                if name=="scenic.json":
                    names=obj.get("brand",{}).get("wechat_env",[])
                    need(isinstance(names,list) and all(re.fullmatch("[A-Z][A-Z_0-9]+",n) for n in names),"公众号只接受变量名")
            need(not re.search(r"(?i)BEGIN .*PRIVATE KEY|sk-[A-Za-z0-9_-]{16,}|(?:secret|password|token|api.key|authorization|cookie|private.key|passphrase|credentials?)[\"']?\s*[:=]|://[^/\s]+@|[?&](?:token|key|signature)=|/Users/|/Volumes/",text), "内容疑含敏感配置")
        else:
            with path.open("rb") as stream:
                head=stream.read(32)
            magic={"png":(b"\x89PNG",),"jpg":(b"\xff\xd8",),"jpeg":(b"\xff\xd8",),"webp":(b"RIFF",),"wav":(b"RIFF",b"RF64"),"mp3":(b"ID3",b"\xff"),"flac":(b"fLaC",),"ttf":(b"\0\1\0\0",),"otf":(b"OTTO",)}
            ext=path.suffix.lower()[1:]
            need(head.startswith(magic[ext]) if ext in magic else head[4:8] in (b"ftyp",b"moov",b"wide"),"文件内容与扩展名不符")
    return path


@contextlib.contextmanager
def push_inputs(items,cfg):
    """先分块冻结整批文件。只把已校验且解除路径关联的只读流交给 SSH。"""
    with tempfile.TemporaryDirectory(prefix="scenic-push-") as directory, contextlib.ExitStack() as stack:
        streams={}
        identities={}

        def freeze(name,source):
            target=Path(directory)/name
            target.parent.mkdir(parents=True,exist_ok=True)
            sha=hashlib.sha256()
            with os.fdopen(os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as src:
                info=os.fstat(src.fileno())
                need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,"只接受单链接普通文件")
                with target.open("xb") as out:
                    while block:=src.read(1024*1024):
                        sha.update(block)
                        out.write(block)
                end=os.fstat(src.fileno())
                need((info.st_size,info.st_ctime_ns)==(end.st_size,end.st_ctime_ns),"冻结期间输入已变化")
            target.chmod(0o400)
            stream=stack.enter_context(target.open("rb"))
            streams[name]=(stream,sha.hexdigest())
            identities[name]=os.fstat(stream.fileno())
            return target

        names=dict.fromkeys(items)
        need(sum(name.startswith("bgm/") for name in names)<=1,"每次只允许单曲实体")
        files={}
        for name in names:
            try:
                files[name]=allowed(name,freeze=freeze)
            except ValueError as error:
                raise ValueError(f"{name} 校验失败：{error}") from error
        project_files=files.copy()
        runtime = ["scenic.py","qc_video_master.py","engine/common.py","engine/plan.py",
                   "engine/audio.py","engine/assets.py","engine/render.py","engine/master.py"]
        public = []
        if "archival_version" in cfg:
            runtime.extend(["engine/archival.py","engine/archival_render.py"])
        else:
            runtime.extend(["engine/maps.py","engine/osm.py","engine/sandbox.py","engine/gongbi.py","engine/props.py","engine/scene.py"])
            runtime.extend(["engine/"+name+".py" for name in ("v23plan","v23render","v23master","proof","director","diorama","stage","pathcheck","release")])
            public = ["scripts/project.py","scripts/motion_layer.py","scripts/motion_transfer.py","templates/design-tokens.json","templates/render-manifest.json"]
        if "architecture" in cfg:
            runtime.extend(["engine/architecture.py","engine/archfacts.py"])
            if "archival_version" not in cfg:
                runtime.append("engine/archmodel.py")
        for name in runtime:
            need((SCRIPTS/name).is_file(),"引擎文件缺失")
            dest="runtime/skills/scenic/scripts/"+name
            files[dest]=freeze(dest,SCRIPTS/name)
        for name in public:
            dest="runtime/references/video-production/"+name
            files[dest]=freeze(dest,PUBLIC/name)
        if "render-manifest.json" in files and "archival_version" not in cfg:
            import runpy
            verify=runpy.run_path(str(PUBLIC/"scripts/motion_transfer.py"))["verify"]
            verify("scenic",read(files["render-manifest.json"]),files)
        verify_transfer(project_files,cfg)
        for name,path in files.items():
            before=identities[name]
            now=path.lstat()
            need(os.path.samestat(before,now) and before.st_ctime_ns==now.st_ctime_ns
                 and now.st_nlink==1,"待传副本在核验期间发生变化")
            path.unlink()
        yield streams


def main(args):
    cfg = config()
    slug = cfg["slug"]
    need(re.fullmatch("[a-z0-9][a-z0-9-]{1,70}",slug), "无效短名")
    action, items = args.action,args.items
    short = archival_request(cfg, items)
    names = "REMOTE_COMPUTE_SSH REMOTE_COMPUTE_WORK_ROOT REMOTE_PYTHON_BIN REMOTE_FFMPEG_BIN REMOTE_FFPROBE_BIN".split()
    if short:
        from .archival import identity
        test, version = identity(cfg)
        if action == "run":
            need(len(items)>1 and items[0]=="archival" and items[1] in ("plan","samples","render","master","batch"),
                 "短片只允许远端制作及机检")
        if action == "pull":
            roots = ("output/test/archival-work","output/test/archival") if test else ("render/archival-work","output/archival")
            for name in items:
                need(any(name.startswith(f"{root}/{version}/") for root in roots), "只能拉回短片本版文件")
                allowed(name, True)
        if action == "push":
            for name in items:
                need(name in ("scenic.json","archival.json","design-tokens.json","assets/manifest.json")
                     or name in ("reviews/archival-selection-user.md","reviews/archival-selection-user.json")
                     or name.startswith(("assets/","bgm/")), "不可推送非本版短片文件")
    else:
        names.insert(3,"REMOTE_BLENDER_BIN")
        names.extend(["TTS_BASE_URL","ASR_BASE_URL"])
    settings = env(names)
    host, root, py, ff, probe = [settings[k] for k in ("REMOTE_COMPUTE_SSH","REMOTE_COMPUTE_WORK_ROOT",
                                                       "REMOTE_PYTHON_BIN","REMOTE_FFMPEG_BIN","REMOTE_FFPROBE_BIN")]
    if not short:
        blender, tts, asr = [settings[k] for k in ("REMOTE_BLENDER_BIN","TTS_BASE_URL","ASR_BASE_URL")]
    required = (root,py,ff,probe) if short else (root,py,blender,ff,probe)
    need(host and not host.startswith("-") and all(x.startswith("/") and ".." not in Path(x).parts for x in required), "远端参数须为绝对路径")
    q = shlex.quote
    base = root.rstrip("/") + "/projects/" + slug
    ssh = ["ssh","-oBatchMode=yes","-oConnectTimeout=6",host]

    def call(cmd, **kw):
        result=subprocess.run(ssh+[cmd], **kw)
        if result.returncode:
            raise SystemExit(f"远端命令未完成，状态 {result.returncode}。请检查节点日志。")
        return result

    def inside(cmd, **kw):
        return call(f"cd {q(base)} && test \"$(pwd -P)\" = {q(base)} && "+cmd,**kw)

    @contextlib.contextmanager
    def transfer_lock():
        # 持有与制作进程同一把锁，SSH 断开时文件描述符自动释放。
        acquire="import fcntl,sys; f=open('scenic.lock','a'); fcntl.flock(f,6); print('READY',flush=True); sys.stdin.read()"
        cmd=f'cd {q(base)} && test "$(pwd -P)" = {q(base)} && test ! -L scenic.lock && {q(py)} -c {q(acquire)}'
        with subprocess.Popen(ssh+[cmd],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as holder:
            try:
                need(holder.stdout.readline()==b"READY\n","节点正在写入或无法加锁")
                yield
            finally:
                holder.stdin.close()

    if action == "preflight":
        if short:
            call(f"set -e; df -h {q(root)}; {q(py)} -c 'import PIL,numpy; print(PIL.__version__,numpy.__version__)'; "
                 f"{q(ff)} -version; {q(probe)} -version; test -f ~/Library/Fonts/NotoSansSC-Bold.otf && test -f ~/Library/Fonts/LxgwWenKai-Regular.ttf")
            return
        call(f"set -e; df -h {q(root)}; {q(py)} -c 'import PIL, matplotlib,numpy; print(PIL.__version__,matplotlib.__version__,numpy.__version__)'; {q(blender)} -b --factory-startup --python-exit-code 1 --python-expr "+q("import bpy; p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='METAL'; p.get_devices(); assert any(d.type=='METAL' for d in p.devices)") + f"; {q(ff)} -version; {q(probe)} -version; test -f ~/Library/Fonts/NotoSansSC-Bold.otf && test -f ~/Library/Fonts/LxgwWenKai-Regular.ttf")
        for url in (tts,asr):
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url.rstrip("/")+"/openapi.json",timeout=5) as r:
                need("paths" in json.load(r), "服务不可用")
        for file in cfg.get("brand",{}).get("cats",[]):
            need(allowed(file).is_file(), "缺少精灵")
        return
    if action == "push":
        with push_inputs(items,cfg) as streams:
            if short and getattr(args,"preflight",False):
                from types import SimpleNamespace
                main(SimpleNamespace(action="preflight",items=[]))
            call(f"umask 077; mkdir -p {q(base)}")
            with transfer_lock():
                for name,(stream,sha) in streams.items():
                    parent = str(Path(name).parent)
                    safe = " && ".join("test ! -L "+q(str(x)) for x in [Path(name),*Path(name).parents])
                    cmd = f"umask 077; set -e; {safe} || exit 2; mkdir -p {q(parent)}; "
                    existing = inside("("+cmd+f"if test -f {q(name)}; then shasum -a 256 < {q(name)}; fi)",capture_output=True).stdout
                    if existing.startswith(sha.encode()):
                        continue
                    need(not existing or name!="render-manifest.json", "远端清单不同，先回传核对")
                    if existing and name=="assets/manifest.json":
                        previous=json.loads(inside("cat assets/manifest.json",capture_output=True).stdout)
                        entries=json.load(stream)["assets"]
                        stream.seek(0)
                        need(all(a in entries for a in previous["assets"]),"请先回传合并旧台账，勿覆盖节点登记")
                    else:
                        need(not existing or not name.startswith(("assets/","bgm/")),"远端素材已存在不同版本，请另取文件名")
                    inside("("+cmd+f"tmp=$(mktemp {q(parent+'/sync.XXXXXX')}); cat > \"$tmp\"; shasum -a 256 < \"$tmp\" | grep -q '^{sha} ' || exit 3; mv \"$tmp\" {q(name)})",stdin=stream)
                    print("已核验",name)
    elif action=="pull":
        with transfer_lock():
            for name in items:
                path=allowed(name,True)
                safe=" && ".join("test ! -L "+q(str(x)) for x in [path,*path.parents])
                sha=inside(safe+f" && shasum -a 256 < {q(name)}",capture_output=True).stdout.decode().split()[0]
                if path.exists():
                    if digest(path)==sha:
                        continue
                    path=local(path.with_name(sha[:12]+"-"+path.name))
                    if path.exists():
                        need(digest(path)==sha,"回传目标已被占用")
                        continue
                path.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=path.parent) as f:
                    inside(safe+" && cat "+q(name),stdout=f)
                    need(digest(f.name)==sha, "回传摘要不符")
                    f.seek(0)
                    with path.open("xb") as target:
                        shutil.copyfileobj(f,target)
                    need(digest(path)==sha,"落盘摘要不符")
                print("已核验",path,sha)
    elif action=="run":
        need(items and items[0] in STAGES and (items[0]!="assets" or items[1:]==["video"]), "阶段不允许")
        options = [] if short else ["BLENDER_BIN="+blender]
        if short and items[1]!="plan":
            from .archival import build, selected, choose_music
            plan = build(cfg)
            selected(plan)
            choose_music(plan,expected=getattr(args,"archival_input",None))
            options.append("SCENIC_ARCHIVAL_INPUT="+key(plan))
        cmd=shlex.join(["env","PYTHONDONTWRITEBYTECODE=1",*options,"FFMPEG_BIN="+ff,"FFPROBE_BIN="+probe,py,"-u","runtime/skills/scenic/scripts/scenic.py",*items])
        inside("test ! -L scenic.log && (set -o pipefail; "+cmd+" 2>&1 | tee -a scenic.log)")
    elif action=="log":
        inside("test ! -L scenic.log && tail -50 scenic.log")
    else:
        inside("("+q(py)+" -c "+q("import fcntl; f=open('scenic.lock','a'); fcntl.flock(f,6); print('空闲')")+" || echo 运行中; ls -lt render output 2>/dev/null || true)")
