import concurrent.futures
from .common import ff
import os
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageStat
from .common import approval, fixture, VERSION, local, digest, read, save, config, need, key


def img_probe(folder,n):
    return folder/f"{n:05}.probe.json"


def scene_signature(spec,sid,version):
    shot=spec["shots"][sid]
    code=Path(__file__).parent
    sources=[code/f"{x}.py" for x in ("scene","gongbi","props")] + [local("design-tokens.json")]
    if shot.get("quality"):
        sources=[code/"stage.py",code/"diorama.py",code/"pathcheck.py",code/"sandbox.py",*sources[1:]]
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
        modern=bool(shot.get("quality"))
        keys=list(frames)
        if modern:
            need(shot["quality"] in ("preview","standard","fine") and (args.mode=="qc" or shot["quality"]!="preview"),"档位错误")
            need(type(shot["year"])==int and str(shot["year"]) in shot["period"],"须绑定同一场景年代")
            from .pathcheck import period,registration
            period(spec,shot)
            if "map_transition" in shot:
                ground=spec["ground"]
                registration(ground)
                from .maps import dimensions
                need(dimensions(ground["file"])==[ground["width"],ground["height"]],"底图尺寸与配准文件不符")
                if config().get("director") and not fixture(config()):
                    from .assets import registered
                    entry=registered(local(ground["file"]))
                    need(entry["category"]=="historical_map" and entry["sha256"]==ground.get("sha256") and
                         entry.get("source_ref") and entry["source_ref"]==ground.get("reference") and
                         entry.get("version") and entry["version"]==ground.get("version"),"对位图源或版本错误")
            if "views" in shot:
                need([n for a,b,*_ in shot["views"] for n in range(a,b+1)]==list(range(1,count+1)),"分镜相机断帧或重叠")
            start=shot.get("preview_start",max(1,min(count-17,count//2-8)))
            need(1<=start<=count,"预演片段越界")
            length=min(18,count-start+1)
            need(length==min(18,count),"请留足连续动态预演")
            if "traffic" in shot:
                from .pathcheck import validate
                validate(spec,shot)
            windows=[start,*shot.get("traffic",{}).get("cuts",[])]
            dynamic=sorted({n for first in windows for n in range(first,min(first+18,count+1))})
            if shot.get("traffic",{}).get("passages"):
                dynamic=list(range(1,count+1))
            if args.mode=="qc":
                keys=sorted(set(keys+[int((a+b)/2) for a,b,*_ in shot.get("views",[])]))
                frames=sorted(set(keys+dynamic))
        signature=scene_signature(spec,sid,version)
        if args.mode=="batch" and not fixture(config()):
            trial=read(root/"qc/manifest.json")[sid]
            need(signature==trial["signature"],"三维形制已变")
            evidence={"signature":signature,"board":digest(root/"qc"/f"{sid}.jpg")}
            if modern:
                expect={1,(count+1)//2,count,*dynamic,*[int((a+b)/2) for a,b,*_ in shot.get("views",[])]}
                need(set(map(int,trial["hashes"]))==expect,"预演帧不全")
                for name in ("motion","probes"):
                    artifact=trial[name]
                    need(digest(local(artifact["path"]))==artifact["sha256"],"动态预演或探针被替换")
                    evidence[name]=artifact["sha256"]
            for frame in map(int,trial["hashes"]) if modern else sorted({1,(count+1)//2,count}):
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
                size=(1008,962 if shot.get("timeline") else 1076)
                if modern and args.mode=="qc":
                    size=tuple(x//2 for x in size)
                need(im.size==size and 4<ImageStat.Stat(im.convert("L")).mean[0]<251,"无效三维帧")
            return digest(img),anchor
        pending=[]
        for n in frames:
            try:
                sha,_=inspect(n)
                if modern:
                    need(records.get(sid,{}).get("signature")==signature and digest(img_probe(folder,n))==records[sid]["probe_hashes"][str(n)] and digest((folder/f"{n:05}.json"))==records[sid]["anchor_hashes"][str(n)],"缺少已核验缓存")
                if records.get(sid,{}).get("signature")==signature:
                    need(sha==records[sid]["hashes"][str(n)],"帧已变更")
            except (OSError,ValueError,KeyError):
                pending.append(n)
        if pending:
            subprocess.run([blender,"-b","--factory-startup","--python-exit-code","1","-P",code/("stage.py" if modern else "scene.py"),"--",args.mode,sid,str(folder),",".join(map(str,pending))],check=True)
        hashes,anchors={},{}
        for n in frames:
            hashes[str(n)],anchors[str(n)]=inspect(n)
        for positions in anchors.values():
            need(all(p["depth"]>0 and all(0<=q<=1 for q in p["norm"]) for p in positions.values()),"三维锚点出界")
        save(folder/"anchors.json",anchors)
        extra={}
        if modern:
            probes=[read(img_probe(folder,n)) for n in frames]
            inputs={k:digest(code/(k+".py")) for k in ("stage","diorama","pathcheck","gongbi","common")}
            build=key([inputs,spec,read("design-tokens.json"),version.removeprefix("Blender ")])
            for n,row in zip(frames,probes):
                need(row.get("build")==build and row["mode"]==args.mode and row["shot"]==sid
                     and row["png"]==hashes[str(n)] and row["inputs"]==inputs,"实际帧与冻结场景或代码不符")
                need(row["frame"]==n and all(d["inside"] and d["phone_px"]>=3 and d["depth_gap"]<.5 for d in row["details"].values()),"手机尺寸细节过小、越界或遮挡")
            if "traffic" in shot:
                from .pathcheck import audit
                audit(probes,shot)
            extra.update(probe_hashes={str(n):digest(img_probe(folder,n)) for n in frames},
                         anchor_hashes={str(n):digest(folder/f"{n:05}.json") for n in frames})
            save(folder/"probes.json",probes)
            from .common import record
            extra.update(fps=30,probes=record(folder/"probes.json"))
            if args.mode=="qc":
                clip=folder/"motion.mp4"
                playlist=folder/"motion.txt"
                playlist.write_text("".join(f"file '{n:05}.png'\n" for n in dynamic))
                extra["motion_frames"]=dynamic
                ff("-r",30,"-f","concat","-i",playlist,"-frames:v",len(dynamic),
                   "-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-pix_fmt","yuv420p","-c:v","libx264",clip)
                extra["motion"]=record(clip)
                frames=keys
        if args.mode=="qc":
            board=Image.new("RGB",(336*len(frames),360),"white")
            for i,n in enumerate(frames):
                im=Image.open(folder/f"{n:05}.png")
                im.thumbnail((336,360))
                board.paste(im,(i*336,0))
            board.save(manifest.parent/f"{sid}.jpg",quality=93)
        return sid,dict(**extra,engine="2.3.4" if modern else VERSION,blender=version,signature=signature,folder=str(folder),hashes=hashes,period=shot["period"],evidence=shot["evidence"])

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for sid,record in pool.map(render,[args.shot] if args.shot else shots):
            records[sid]=record
            save(manifest,records)
