"""发送只看本批冻结副本，开渲前再查节点本片文件。"""
import hashlib
import json
import re
from engine.common import PUBLIC, digest, key, local, need, read


def verify(profile, manifest, files=None):
    chunks=manifest.get("chunks",[])
    if not chunks:
        return
    scenic=profile=="scenic"
    shot_file="scenic.json" if scenic else "timeline.json"
    inputs=manifest["inputs"]
    indexed={entry["path"]:entry["sha256"] for entry in inputs.values()}
    declared={p for p in indexed if re.fullmatch(r"assets/motion/[a-f0-9]{64}\.json",p)}
    if files is not None and shot_file not in files and not declared and not any("motion" in c for c in chunks):
        return

    def checked(name,expected=None):
        path=local(name) if files is None else files.get(name)
        need(path and path.is_file(),f"动效交接缺少 {name}")
        need(name in indexed and (expected is None or indexed[name]==expected) and digest(path)==indexed[name],
             f"动效冻结摘要不符 {name}")
        return path

    path=local(shot_file) if files is None else files.get(shot_file)
    need(path and path.is_file(),f"动效交接缺少 {shot_file}")
    shots=read(path).get("shots",[])
    active={s["id"]:s["motion"] for s in shots if "motion" in s}
    if not active and not declared and not any("motion" in c for c in chunks):
        return
    for entry in inputs.values():
        need(indexed[entry["path"]]==entry["sha256"],f"冻结摘要冲突 {entry['path']}")
    checked(shot_file)
    if not scenic:
        checked("teardown.json")
    checked("design-tokens.json")
    checked("assets/manifest.json")
    need(manifest["profile"]==profile and set(active.values())==declared,
         f"{shot_file} 与 render-manifest.json 的动效包不一致 {sorted(set(active.values()) ^ declared)}")
    layer="runtime/references/video-production/scripts/motion_layer.py"
    program=PUBLIC/"scripts/motion_layer.py" if files is None else files.get(layer)
    need(program and program.is_file() and not program.is_symlink(),f"动效交接缺少 {layer}")
    actual=digest(program)
    seen=set()
    packages={}
    for i,chunk in enumerate(chunks):
        for k in chunk["depends"]:
            need(k in inputs,f"render-manifest.json 缺少依赖 {k}")
        deps={inputs[k]["path"] for k in chunk["depends"]}
        if scenic:
            ids=chunk["shots"]
            if not active.keys() & set(ids):
                continue
            # 章节规格由节点生成，不扩展 render/ 推送白名单。发送时仅核对本机冻结规格。
            spec=chunk["spec"]
            need(re.fullmatch(r"render/inputs/[a-f0-9]{64}\.json",spec) and spec in deps
                 and local(spec).is_file(),f"缺少或失效的冻结分镜 {spec}")
            raw=local(spec).read_bytes()
            need(hashlib.sha256(raw).hexdigest()==indexed[spec],f"冻结分镜摘要不符 {spec}")
            data=json.loads(raw)
            need([s["id"] for s in data["shots"]]==ids and
                 all(s.get("motion")==active.get(s["id"]) for s in data["shots"]),f"动效镜头不符 {spec}")
            expected=data.get("motion_sha256")
        else:
            need(len(shots)==len(chunks),f"镜头数不符 {shot_file}")
            sid=shots[i]["id"]
            need(sid in chunk["depends"] and chunk.get("motion")==active.get(sid),f"动效镜头不符 {shot_file} {sid}")
            if sid not in active:
                continue
            ids=[sid]
            expected=manifest["tools"].get("motion_sha256")
        need(actual==expected,f"动效合成程序摘要不符 {layer}")
        for sid in ids:
            if sid not in active:
                continue
            name=active[sid]
            need(sid not in seen and name in deps,f"{sid} 未唯一绑定动效包 {name}")
            seen.add(sid)
            if name not in packages:
                pack=read(checked(name))
                need(name==f"assets/motion/{key(pack)}.json" and pack["design"]==indexed["design-tokens.json"],
                     f"动效包与冻结设计不符 {name}")
                refs=pack["inputs"]
                need(any(p.endswith(".json") for p in refs),f"动效包缺少源分镜 {name}")
                for track in pack["job"]["tracks"]:
                    if track.get("image"):
                        need(track["image"] in refs,f"动效净图未冻结 {track['image']}")
                for p,sha in refs.items():
                    need(p.startswith("assets/") and p.endswith((".json",".png")) and sha,f"动效输入路径无效 {p}")
                    checked(p,sha)
                packages[name]=pack
            pack=packages[name]
            need(sid in pack["job"]["shots"],f"{name} 未覆盖镜号 {sid}")
            for p in pack["inputs"]:
                need(p in deps,f"{sid} 未绑定动效依赖 {p}")
    need(seen==active.keys(),f"{shot_file} 存在未冻结的动效镜头 {sorted(active.keys()-seen)}")
