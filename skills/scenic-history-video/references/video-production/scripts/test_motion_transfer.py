"""仅在临时目录检验本包实际冻结发送入口，不发起连接。"""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch
from PIL import Image


def exercise(profile):
    scenic=profile=="scenic"
    root=Path(__file__).resolve().parents[3]
    sys.path.insert(0,str(root/"scripts"))
    from engine import common,remote
    source="assets/move.json"
    image="assets/detail.png"
    config="scenic.json" if scenic else "teardown.json"
    mf="render-manifest.json"
    layer="scripts/motion_layer.py"
    common.save(source,dict(shots=["S01","S02"],tracks=[dict(image=image)]))
    Image.new("RGBA",(40,40),"blue").save(image)
    common.save("design-tokens.json",dict(profile=profile))
    refs={p:common.digest(p) for p in [source,image]}
    pack=dict(inputs=refs,job=common.read(source),design=common.digest("design-tokens.json"))
    name="assets/motion/"+common.key(pack)+".json"
    common.save(name,pack)
    shots=[dict(id=s,motion=name) for s in pack["job"]["shots"]]
    cfg=dict(fixture=True)
    if scenic:
        cfg.update(shots=shots)
    else:
        common.save("timeline.json",dict(shots=shots))
    common.save(config,cfg)
    common.save("assets/manifest.json",dict(assets=[
        dict(**common.record(p),credit=dict(source="自制测试输入"),license_checked=True,privacy_checked=True)
        for p in [name,source,image]]))
    files=[config,"design-tokens.json","assets/manifest.json",name,source,image]
    if not scenic:
        files.append("timeline.json")
    inputs={p:common.record(p) for p in files}
    sha=common.digest(common.PUBLIC/layer)
    chunks=[]
    for shot in shots:
        sid=shot["id"]
        spec=dict(shots=[shot],motion_sha256=sha)
        path=f"render/inputs/{common.key(spec)}.json"
        common.save(path,spec)
        inputs[sid]=common.record(path)
        chunks.append(dict(spec=path,depends=[sid,name,source,image],**(dict(shots=[sid]) if scenic else dict(motion=name))))
    common.save(mf,dict(profile=profile,inputs=inputs,chunks=chunks,tools=dict(motion_sha256=sha)))
    files.append(mf)

    def reject(batch,expected):
        try:
            with remote.push_inputs(batch,cfg):
                raise AssertionError("错误放行动效交接 "+expected)
        except (OSError,ValueError) as exc:
            assert expected in str(exc),str(exc)
            print(profile,"阻断",expected)

    with remote.push_inputs(files,cfg) as streams:
        for stream,digest in streams.values():
            assert hashlib.sha256(stream.read()).hexdigest()==digest
    with remote.push_inputs([image],cfg) as streams:
        assert name not in streams
    for item in (name,source,image):
        reject([p for p in files if p!=item],item)
    Image.new("RGBA",(40,40),"red").save(image)
    reject(files,image)
    Image.new("RGBA",(40,40),"blue").save(image)
    with patch.object(remote,"PUBLIC",Path("copy")):
        shutil.copytree(common.PUBLIC,"copy")
        Path("copy",layer).write_text("raise RuntimeError()")
        reject(files,"motion_layer.py")
        Path("copy",layer).rename("held.py")
        reject(files,"motion_layer.py")
    chunks[-1]["depends"].remove(image)
    common.save(mf,dict(profile=profile,inputs=inputs,chunks=chunks,tools=dict(motion_sha256=sha)))
    reject(files,image)
    print(profile,"完整批次和单图增量通过")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as directory:
        os.chdir(directory)
        exercise("scenic")
