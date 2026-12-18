import concurrent.futures
import os
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageStat
from .common import approval, fixture, VERSION, local, digest, read, save, config, need, key


def scene_signature(spec,sid,version):
    shot=spec["shots"][sid]
    code=Path(__file__).parent
    sources=[code/f"{x}.py" for x in ("scene","gongbi","props")] + [local("design-tokens.json")]
    if "ground" in spec:
        sources.append(local(spec["ground"]["file"]))
    if "custom" in shot:
        sources.append(local("custom.py"))
    sources.extend(local(path) for path in shot.get("inputs",[]))
    return key([version,shot,{k:v for k,v in spec.items() if k!="shots"},list(map(digest,sources))])


def main(args):
    spec=config()["sandbox"]
    need(args.mode!="qc" or args.jobs==1,"预检只能单进程")
    root=local("render/gongbi_assets")
    shots=spec["shots"]
    need(not args.shot or args.shot in shots,"镜号不存在")
    manifest=root/("qc/manifest.json" if args.mode=="qc" else "manifest.json")
    records=read(manifest) if manifest.exists() else {}
    blender=os.environ["BLENDER_BIN"]
    version=subprocess.check_output([blender,"--version"],text=True).splitlines()[0]
    code=Path(__file__).parent

    def render(sid):
        shot=shots[sid]
        need(re.fullmatch(r"[A-Za-z0-9_-]+",sid) and shot.get("period") and shot.get("evidence"),"请填写时期、形制依据与镜号")
        count=shot["frames"]
        need(type(count)==int and count>=1 and shot["camera"],"镜头帧数或相机为空")
        frames=sorted({1,(count+1)//2,count}) if args.mode=="qc" else list(range(1,count+1))
        signature=scene_signature(spec,sid,version)
        if args.mode=="batch" and not fixture(config()):
            trial=read(root/"qc/manifest.json")[sid]
            need(signature==trial["signature"],"三维形制已变")
            evidence={"signature":signature,"board":digest(root/"qc"/f"{sid}.jpg")}
            for frame in sorted({1,(count+1)//2,count}):
                img=local(trial["folder"])/f"{frame:05}.png"
                evidence[str(frame)]=digest(img)
                need(evidence[str(frame)]==trial["hashes"][str(frame)],"三维样张被替换")
            approval("visual-"+sid,evidence)
        folder=manifest.parent/sid/signature[:16]
        folder.mkdir(parents=True,exist_ok=True)
        def inspect(n):
            img=folder/f"{n:05}.png"
            anchor=read(img.with_suffix(".json"))
            with Image.open(img) as im:
                need(im.size==(1008,962 if shot.get("timeline") else 1076) and 4<ImageStat.Stat(im.convert("L")).mean[0]<251,"无效三维帧")
            return digest(img),anchor
        pending=[]
        for n in frames:
            try:
                sha,_=inspect(n)
                if records.get(sid,{}).get("signature")==signature:
                    need(sha==records[sid]["hashes"][str(n)],"帧已变更")
            except (OSError,ValueError,KeyError):
                pending.append(n)
        if pending:
            subprocess.run([blender,"-b","--factory-startup","--python-exit-code","1","-P",code/"scene.py","--",args.mode,sid,str(folder),",".join(map(str,pending))],check=True)
        hashes,anchors={},{}
        for n in frames:
            hashes[str(n)],anchors[str(n)]=inspect(n)
        for positions in anchors.values():
            need(all(p["depth"]>0 and all(0<=q<=1 for q in p["norm"]) for p in positions.values()),"三维锚点出界")
        save(folder/"anchors.json",anchors)
        if args.mode=="qc":
            board=Image.new("RGB",(336*len(frames),360),"white")
            for i,n in enumerate(frames):
                im=Image.open(folder/f"{n:05}.png")
                im.thumbnail((336,360))
                board.paste(im,(i*336,0))
            board.save(manifest.parent/f"{sid}.jpg",quality=93)
        return sid,dict(engine=VERSION,blender=version,signature=signature,folder=str(folder),hashes=hashes,period=shot["period"],evidence=shot["evidence"])

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for sid,record in pool.map(render,[args.shot] if args.shot else shots):
            records[sid]=record
            save(manifest,records)
