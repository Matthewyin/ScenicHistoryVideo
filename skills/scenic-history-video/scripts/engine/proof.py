"""核对实际解码画面与渲染输入，抽取每镜首中尾和动作点。"""
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from .common import FF,PROBE,local,need,read,record,save,digest,approval


def current(manifest):
    tools=manifest.get("tools",{})
    need(manifest.get("directed") and tools.get("engine")=="2.3.4"
         and {"v23plan.py","v23render.py","v23master.py","proof.py","release.py"}<=set(tools.get("sources",{})),
         "分段未按当前版冻结，先核查并执行 plan --revise")
    from .maps import check_history_shots
    check_history_shots([s for chunk in manifest["chunks"] for s in read(local(chunk["spec"]))["shots"]])


def signature(im):
    return np.asarray(im.crop((36,280,1044,1490)).resize((84,101),Image.Resampling.BOX),dtype=np.int16)


def difference(a,b):
    error=np.abs(a-b)
    need(error.mean()<7 and np.percentile(error,98)<28 and error.max()<77 and np.max(error.mean(axis=2))<55,"编码结果与渲染帧不符")
    return round(float(error.mean()),3)


def verify(video,chunk,expected,folder):
    cmd=[FF,"-v","error","-i",str(video),"-pix_fmt","rgb24","-f","rawvideo","-"]
    shots=read(chunk["spec"])["shots"]
    points={}
    for shot in shots:
        a,b=shot["start"],shot["end"]
        for f in {a,(a+b)//2,b-1,shot.get("cue",{}).get("word",a)}:
            need(a<=f<b,"动作点越过镜尾")
            points[f]=shot
    rows=[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            for i,sig in enumerate(expected):
                f=i+chunk["start"]
                im=Image.frombytes("RGB",(1080,1920),proc.stdout.read(1080*1920*3))
                error=difference(sig,signature(im))
                if f in points:
                    shot=points[f]
                    path=folder/f"actual-{f}.png"
                    im.save(path)
                    rows.append(dict(id=shot["id"],frame=f,source=shot.get("file",shot.get("sequence",shot.get("map"))),
                                     cue=shot.get("cue"),mae=error,**record(path)))
            need(not proc.stdout.read(1) and proc.wait()==0 and len(expected)==chunk["end"]-chunk["start"],"实际帧数不符")
        finally:
            if proc.poll() is None:
                proc.kill()
    path=folder/"actual.json"
    save(path,dict(frames=rows,video=digest(video),count=len(expected)))
    return record(path)


def sound(video,reference,start,count):
    import json
    streams=json.loads(subprocess.check_output([PROBE,"-v","error","-show_streams","-of","json",video]))["streams"]
    need(all(abs(float(s["start_time"]))<.017 for s in streams),"音画起始时间不一致")
    def pcm(path,offset):
        data=subprocess.check_output([FF,"-v","error","-ss",str(offset/30),"-i",path,"-t",str(count/30),
                                      "-vn","-ac","1","-ar","6000","-f","f32le","-"])
        return np.frombuffer(data,dtype="<f4")
    a,b=pcm(reference,start),pcm(video,0)
    need(min(len(a),len(b))>=count*200-100,"音轨缺失")
    for i in range(0,min(len(a),len(b)),18000):
        x=a[i:i+18000]
        y=b[i:i+len(x)]
        if len(y)<900 or np.std(x)<.001:
            continue
        x=x[:len(y)]
        scores=[float(np.dot(x[400:-400],y[400+j:len(x)-400+j])) for j in range(-400,401)]
        scale=float(np.linalg.norm(x[400:-400])*np.linalg.norm(y[400:-400]))
        need(abs(np.argmax(scores)-400)<100 and scores[400]>.13*scale,"旁白相对锁轴偏移")


def validate(chunk):
    evidence=chunk["actual"]
    need(digest(local(evidence["path"]))==evidence["sha256"],"实帧清单被替换")
    doc=read(evidence["path"])
    shots=read(local(chunk["spec"]))["shots"]
    required={(s["id"],f) for s in shots for f in (s["start"],(s["start"]+s["end"])//2,s["end"]-1,s.get("cue",{}).get("word",s["start"]))}
    need(doc["video"]==chunk["output"]["sha256"] and doc["count"]==chunk["end"]-chunk["start"] and
         required=={(r["id"],r["frame"]) for r in doc["frames"]},"实帧取证缺镜或版本不符")
    for row in doc["frames"]:
        need(digest(local(row["path"]))==row["sha256"],"实帧被替换")
    payload=dict(signature=chunk["signature"])
    for k in ("actual","preview","output","board"):
        item=chunk[k]
        need(digest(local(item["path"]))==item["sha256"],"送审输入改变")
        payload[k]=item["sha256"]
    return payload


def confirm(chunk):
    payload=validate(chunk)
    chunk.update(state="confirmed",review=approval(chunk["id"],payload))


def decoded(movie):
    # 对全画幅无损解码后逐帧摘要，拒绝缺帧、倒序和时基变化。
    cmd=[FF,"-v","error","-xerror","-i",str(movie),"-map","0:v:0","-fps_mode","passthrough",
         "-pix_fmt","yuv420p","-f","framehash","-hash","sha256","-"]
    lines=subprocess.check_output(cmd,text=True).splitlines()
    need(any(line.startswith("#tb 0: 1/30") for line in lines) and "#dimensions 0: 1080x1920" in lines,"交付分辨率或时基不符")
    rows=[]
    for line in lines:
        if line.startswith("#"):
            continue
        _,_,pts,duration,_,sha=line.split(",")
        need(int(pts)==len(rows) and int(duration)==1,"交付帧时间不连续")
        rows.append(sha.strip())
    return rows


def compare_frames(movie,expected):
    actual=decoded(movie)
    need(len(actual)==len(expected),"编码结果帧数不符")
    for i,(a,b) in enumerate(zip(actual,expected)):
        need(a==b,f"编码结果与已审核画面不符，第 {i} 帧")
    return actual


def final_frames(outputs,chunks,folder):
    """顺序解码母版及水印版，用同一全局帧索引比对已审帧与字幕区。"""
    from .common import config,key
    from .master import watermark
    import tempfile
    frames={}
    source=[]
    shots=[]
    bindings=[]
    for chunk in chunks:
        validate(chunk)
        group=read(local(chunk["spec"]))["shots"]
        need([s["id"] for s in group]==chunk["shots"] and group[0]["start"]==chunk["start"]==len(source)
             and group[-1]["end"]==chunk["end"] and all(a["end"]==b["start"] for a,b in zip(group,group[1:])),"镜头或章节有缺漏")
        refs=decoded(local(chunk["output"]["path"]))
        need(len(refs)==chunk["end"]-chunk["start"],"已审片段长度不符")
        source.extend(refs)
        shots.extend(group)
        bindings.append(dict(id=chunk["id"],start=chunk["start"],end=chunk["end"],video=chunk["output"]["sha256"],
                             signature=chunk["signature"],proof=chunk["actual"]["sha256"],frames=key(refs)))
        for row in read(chunk["actual"]["path"])["frames"]:
            frames[row["frame"]]=row
    evidence=[]
    need(1<=len(outputs)<=2,"须从干净母版开始核对")
    for index,movie in enumerate(outputs):
        if index==0:
            hashes=compare_frames(movie,source)
        else:
            # 用已核母版、冻结分镜及避让区间独立复压，同一编码环境下逐帧精确比较。
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                tmp=Path(tmp).relative_to(Path.cwd())
                reference=Path(tmp)/"expected.mp4"
                watermark(dict(config(),shots=shots),outputs[0],reference,Path(tmp))
                need(read(Path(tmp)/"watermark.json")==read(folder/"watermark.json") and
                     digest(Path(tmp)/"watermark.png")==digest(folder/"watermark.png"),"水印或避让区间改变")
                hashes=compare_frames(movie,decoded(reference))
        rows=[]
        cmd=[FF,"-v","error","-i",str(movie),"-pix_fmt","rgb24","-f","rawvideo","-"]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
            try:
                for f in range(chunks[-1]["end"]):
                    data=proc.stdout.read(1080*1920*3)
                    need(len(data)==1080*1920*3,"母版缺帧")
                    if f not in frames:
                        continue
                    image=Image.frombytes("RGB",(1080,1920),data)
                    with Image.open(frames[f]["path"]) as ref:
                        error=difference(signature(ref),signature(image))
                    path=folder/f"{movie.stem}-{f}.png"
                    image.save(path)
                    rows.append(dict(frame=f,shot=frames[f]["id"],reference=frames[f]["sha256"],mae=error,**record(path)))
                need(not proc.stdout.read(1) and proc.wait()==0 and len(rows)==len(frames),"母版帧数或覆盖不符")
            finally:
                if proc.poll() is None:
                    proc.kill()
        evidence.append(dict(video=record(movie),frames=rows,decoded_sha256=hashes,bindings=bindings))
    save(folder/"master-frames.json",evidence)
