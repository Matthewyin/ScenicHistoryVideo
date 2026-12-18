"""插片净增量只按整数帧累加，配音和字幕共用映射。"""
import wave
from pathlib import Path
from .common import need, save, local, ff


def shift(shots,subs,total,starts):
    extra=0
    inserts=[]
    for s in shots:
        raw=starts.get(s["start"],s["start"])
        need(type(raw)==int and 0<=raw<total,"分镜起点错误")
        s["start"]=raw+extra
        if "insert_frames" in s:
            n=s["insert_frames"]
            need(s["kind"]=="video" and type(n)==int and n>0 and not any(t["start"]<raw<t["end"] for t in subs),"插片须在语句间插入")
            inserts.append([raw,n])
            extra+=n
    for sub in subs:
        delta=sum(n for frame,n in inserts if sub["start"]>=frame)
        for name in ("start","end"):
            sub[name]+=delta
    return total+extra,inserts


def stamp(frame):
    t=round(frame*1000/30)
    return f"{t//3600000:02}:{t//60000%60:02}:{t//1000%60:02},{t%1000:03}"


def prepare(folder,tts,cfg,subs,total,inserts):
    folder.mkdir(parents=True,exist_ok=True)
    tracks=[]
    for s in cfg["shots"]:
        if "insert_frames" in s:
            need(s["end"]-s["start"]==s["insert_frames"],"插片后应接同一母带位置")
        if s.get("original_audio"):
            need(s["kind"]=="video","原声必须绑定视频")
            tracks.append(dict(file=s["file"],start=s["start"],end=s["end"],offset=s.get("offset",0),gain=s.get("gain",0)))
    levels=""
    spans=[]
    for row in tts["segments"]:
        db=float(cfg.get("voice_gain",{}).get(row["id"],0))
        need(abs(db)<=12,"旁白增益超限")
        if db:
            levels+=f",volume={db}dB:enable='between(t,{row['start']},{row['end']})'"
        start,end=[round(row[k]*30) for k in ("start","end")]
        need(not any(start<a<end for a,n in inserts),"禁止截断配音")
        delta=sum(n for a,n in inserts if a<=start)
        spans.append((start+delta,end+delta))
    ff("-i","tts/"+tts["audio_wav"],"-af","aresample=48000,aformat=channel_layouts=stereo"+levels,"-c:a","pcm_s16le",folder/"base.wav")
    with wave.open(str(folder/"base.wav")) as f:
        need(abs(f.getnframes()/48000-tts["total_duration"])<.04,"母带时长不符")
        audio=f.readframes(f.getnframes())
    for a,n in reversed(inserts):
        pos=a*6400
        audio=audio[:pos]+bytes(n*6400)+audio[pos:]
    with wave.open(str(folder/"aligned.wav"),"wb") as f:
        f.setparams((2,2,48000,0,"NONE",""))
        f.writeframes(audio[:total*6400].ljust(total*6400,b"\0"))
    (folder/"aligned.srt").write_text("".join(f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n\n" for i,s in enumerate(subs,1)))
    spans.extend((t["start"],t["end"]) for t in tracks)
    merged=[]
    for a,b in sorted(spans):
        if merged and a/30<=merged[-1]["end"]:
            merged[-1]["end"]=max(b/30,merged[-1]["end"])
        else:
            merged.append(dict(start=a/30,end=b/30))
    save(folder/"timing.json",dict(segments=merged,inserts=inserts))
    premix(folder/"aligned.wav",folder/"reference.wav",tracks,total)


def premix(source,out,tracks,total,avoid=()):
    inputs=["-i",source]
    filters=["[0:a]anull[a0]"]
    for i,t in enumerate(tracks,1):
        a,b=t.get("start",0),t.get("end",total)
        need(0<=a<b<=total,"轨道区间错误")
        inputs+=["-i",local(t["file"])]
        length=(b-a)/30
        fade=min(length/2,float(t.get("fade",.15)))
        gain=float(t.get("gain",-20))
        mute="".join(f",volume=0:enable='between(t,{u/30},{v/30})'" for u,v in avoid)
        filters.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=start={t.get('offset',0)/30}:duration={length},asetpts=PTS-STARTPTS,volume={gain}dB,afade=in:d={fade},afade=out:st={length-fade}:d={fade},adelay={a*1600}S:all=1{mute}[a{i}]")
    graph=";".join(filters)+";"+"".join(f"[a{i}]" for i in range(len(filters)))+f"amix=inputs={len(filters)}:duration=first:normalize=0[out]"
    ff(*inputs,"-filter_complex",graph,"-map","[out]","-c:a","pcm_f32le",out)
