"""取自德胜门的语音服务适配、裁音与变速。"""
from __future__ import annotations
import difflib
import os
import tempfile
import shutil
import time
import shlex
from .common import approval, fixture, VERSION, SCRIPTS, config, read, save, digest, key, env, need, local, ff
import json
import math
import re
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any
NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def run_cmd(cmd: list[str], capture: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(
        cmd,
        text=True,
        capture_output=capture,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"命令失败 (exit={res.returncode}): {' '.join(cmd)}\nSTDERR:\n{res.stderr}"
        )
    return res


def get_audio_duration(path: Path) -> float:
    res = run_cmd([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path),
    ])
    return float(res.stdout.strip())


def trim_wav_silence(src: Path, dst: Path, head_db: float = -36.0, tail_db: float = -40.0, pad_head_ms: float = 60.0, pad_tail_ms: float = 80.0) -> tuple[float, float, float]:
    """按 10ms RMS 窗温和裁去首尾多余底噪与空白，头部要求连续 2 窗过阈值以避开单帧噪点，保留 60ms 起音缓冲（防切清辅音）与 80ms 尾韵。"""
    with wave.open(str(src), "rb") as wf:
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if nch != 1 or sw != 2:
        tmp_std = dst.with_suffix(".std.wav")
        run_cmd(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(tmp_std)])
        return trim_wav_silence(tmp_std, dst, head_db, tail_db, pad_head_ms, pad_tail_ms)

    samples = struct.unpack(f"<{nframes}h", raw)
    orig_dur = nframes / sr
    peak = max((abs(x) for x in samples), default=1)
    peak_dbfs = 20.0 * math.log10(max(peak, 1) / 32768.0)

    win = max(1, int(sr * 0.01))  # 10ms 窗
    head_amp = 32768.0 * (10.0 ** (head_db / 20.0))
    tail_amp = 32768.0 * (10.0 ** (tail_db / 20.0))

    rms_list: list[tuple[int, float]] = []
    for idx in range(0, nframes, win):
        chunk = samples[idx:idx + win]
        if not chunk:
            break
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        rms_list.append((idx, rms))

    start_idx = None
    for i in range(len(rms_list)):
        if rms_list[i][1] >= head_amp:
            if i + 1 < len(rms_list) and rms_list[i + 1][1] >= head_amp * 0.8:
                start_idx = rms_list[i][0]
                break
    end_idx = None
    for i in range(len(rms_list) - 1, -1, -1):
        if rms_list[i][1] >= tail_amp:
            end_idx = rms_list[i][0] + win
            break

    if start_idx is None or end_idx is None or end_idx <= start_idx:
        start_f, end_f = 0, nframes
    else:
        start_f = max(0, start_idx - int(sr * pad_head_ms / 1000.0))
        end_f = min(nframes, end_idx + int(sr * pad_tail_ms / 1000.0))

    trimmed = samples[start_f:end_f]
    with wave.open(str(dst), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{len(trimmed)}h", *trimmed))
    return orig_dur, len(trimmed) / sr, peak_dbfs


def call_tts(env: dict[str, str], ref_audio_remote: str, ref_text: str, tts_text: str, out_raw: Path, temperature: float | None = None) -> None:
    url = f"{env['TTS_BASE_URL'].rstrip('/')}/v1/audio/speech"
    payload: dict[str, Any] = {
        "model": env["TTS_MODEL_BASE"],
        "input": tts_text,
        "response_format": "wav",
        "lang_code": "Chinese",
        "ref_audio": ref_audio_remote,
        "ref_text": ref_text,
        "repetition_penalty": 1.5,
    }
    if not ref_audio_remote:
        payload.pop("ref_audio")
        payload.pop("ref_text")
        payload.update(model=env["TTS_MODEL_CUSTOM"], voice=env["voice"], instruct=env["instruct"])
    if temperature is not None:
        payload["temperature"] = temperature
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with NO_PROXY_OPENER.open(req, timeout=180) as resp:
        audio_bytes = resp.read()
    if len(audio_bytes) < 1000 or not audio_bytes.startswith(b"RIFF"):
        raise RuntimeError(f"TTS 返回非法 WAV")
    out_raw.write_bytes(audio_bytes)


def process_segment_audio(raw_wav: Path, out_wav: Path, atempo: float) -> dict[str, float]:
    trimmed = raw_wav.with_suffix(".trim.wav")
    orig_dur, trim_dur, peak_dbfs = trim_wav_silence(raw_wav, trimmed)

    # 构建滤镜链：可选保音高 atempo，再加 12ms 首尾防咔嗒淡入淡出
    filters: list[str] = []
    if abs(atempo - 1.0) > 1e-4:
        filters.append(f"atempo={atempo:.4f}")
    # 先跑变速再测精确时长以加淡出
    tmp_tempo = raw_wav.with_suffix(".tempo.wav")
    if filters:
        run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(trimmed),
            "-af", ",".join(filters),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
            str(tmp_tempo),
        ])
    else:
        run_cmd([
            "ffmpeg", "-y", "-v", "error", "-i", str(trimmed),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
            str(tmp_tempo),
        ])
    dur = get_audio_duration(tmp_tempo)
    fade_d = min(0.012, dur * 0.1)
    fade_out_st = max(0.0, dur - fade_d)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(tmp_tempo),
        "-af", f"afade=t=in:st=0:d={fade_d:.4f},afade=t=out:st={fade_out_st:.4f}:d={fade_d:.4f}",
        "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le",
        str(out_wav),
    ])
    final_dur = get_audio_duration(out_wav)
    return {
        "orig_dur": round(orig_dur, 3),
        "trim_dur": round(trim_dur, 3),
        "final_dur": round(final_dur, 3),
        "peak_dbfs": round(peak_dbfs, 2),
    }


def encode_multipart(fields: dict[str, str], file_field: str, file_path: Path, mime_type: str = "audio/wav") -> tuple[bytes, str]:
    boundary = f"----AgyBoundary{uuid.uuid4().hex}"
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        body.extend(f"{v}\r\n".encode("utf-8"))
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8")
    )
    body.extend(f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8"))
    body.extend(file_path.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return bytes(body), f"multipart/form-data; boundary={boundary}"


def make_16k_wav(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    run_cmd([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
        str(dst),
    ])


def call_asr(env: dict[str, str], wav16k: Path, fields: dict[str, str]) -> str:
    url = f"{env['ASR_BASE_URL'].rstrip('/')}/v1/audio/transcriptions"
    body, ctype = encode_multipart(fields, "file", wav16k)
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": ctype},
        method="POST",
    )
    with NO_PROXY_OPENER.open(req, timeout=180) as resp:
        return resp.read().decode("utf-8")


def normalize_zh_for_cmp(s: str) -> str:
    # 去掉标点空白，仅留汉字与数字方便比对
    return re.sub(r"[，。、；：？！“”《》—\-,\.\?!;:'\"\s]", "", s)


def format_srt_ts(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1000
    ms %= 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"



def spoken(text, readings):
    for src, dest in readings.items():
        text = text.replace(src, dest)
    digits = "零一二三四五六七八九"

    def number(match):
        raw = match[0]
        if len(raw) == 4 and text[match.end():].lstrip().startswith("年"):
            return "".join(digits[int(c)] for c in raw)
        need(len(raw) <= 4, "请在 readings 中注明长数字读法")
        out = ""
        for i, c in enumerate(raw):
            if int(c):
                out += digits[int(c)] + ("", "十", "百", "千")[len(raw)-i-1]
            elif out and not out.endswith("零"):
                out += "零"
        return re.sub("^一十", "十", out.rstrip("零") or "零")
    return re.sub(r"[0-9]+", number, text)


def captions(seg, text, items, duration, readings):
    norm = normalize_zh_for_cmp
    display = seg["display_text"]
    lines = seg.get("subtitle_lines")
    if not lines:
        lines = []
        while len(display) > 16:
            cut = next((i for i in range(16, 5, -1) if display[i-1] in "，。？！、；"), min(16, len(display)//2))
            lines.append(display[:cut])
            display = display[cut:]
        lines.append(display)
    need(norm("".join(lines)) == norm(seg["display_text"]), "显示文本与字幕不符")
    need(all(0 < len(x) <= 16 and "\n" not in x for x in lines), "请重拆字幕")
    words = [norm(spoken(s, readings)) for s in lines]
    need("".join(words) == norm(text), "请用 readings 对齐同音替字和数字")
    times = {}
    seq = ""
    last_end=0.0
    for item in items:
        start, end = float(item["start_time"]), float(item["end_time"])
        need(last_end <= start <= end <= duration + .1, "对齐项重叠、倒序或越界，请重新对齐")
        last_end=end
        times[len(seq)] = start
        seq += norm(item["text"])
    need(seq == norm(text) and seq, "强制对齐与读音不匹配")
    cuts=[0]
    for i in range(1,len(words)):
        pos=sum(map(len,words[:i]))
        need(pos in times,f"第 {i} 行末读音切点 {pos} 在多字对齐项内，请合并行或移至完整词边界")
        cuts.append(round(times[pos],3))
    cuts.append(duration)
    need(all(round(b-a, 3) >= .9 for a,b in zip(cuts,cuts[1:])), "字幕不足 0.9 秒，请按对齐点合并或改速")
    return [dict(text=s, start=a, end=b, duration=round(b-a,3)) for s,a,b in zip(lines,cuts,cuts[1:])]


def request(fn, *args):
    for attempt in range(2):
        try:
            return fn(*args)
        except (urllib.error.URLError, TimeoutError, RuntimeError):
            if attempt:
                raise
            time.sleep(2)


def reference(cfg, settings):
    if "voice" in cfg:
        return "", "", cfg["voice"]
    ref = Path(cfg["reference"])
    with wave.open(str(ref)) as f:
        need(f.getparams()[:3] == (1, 2, 24000), "参考音须单声道 16bit 24kHz")
    sha = digest(ref)
    target = settings["REMOTE_COMPUTE_SSH"]
    need(target and not target.startswith("-"), "缺少远端配置")
    root = settings["REMOTE_COMPUTE_WORK_ROOT"]
    need(root.startswith("/"), "缺少远端工作根")
    need(ref.suffix.lower()==".wav","参考音必须是 WAV")
    remote = cfg.get("remote_rel_path") or f"projects/{config()['slug']}/tts_ref/{sha}.wav"
    need(not Path(remote).is_absolute() and ".." not in Path(remote).parts and remote.endswith(".wav"), "参考路径错误")
    if "remote_rel_path" in cfg:
        need(Path(remote).parts[0]=="tts-voice-library","只复用已配置的音色库")
    else:
        need(re.fullmatch(r"projects/[a-z0-9-]+/tts_ref/[a-f0-9]{64}\.wav",remote),"片名非法")
    dst = Path(root) / remote
    cmd = ["ssh", "-oBatchMode=yes", target]
    quoted = shlex.quote(str(dst))
    if "remote_rel_path" not in cfg:
        subprocess.run(cmd + [f"umask 077; mkdir -p {shlex.quote(str(dst.parent))} && (test -f {quoted} || (set -C; cat > {quoted}))"], input=ref.read_bytes(), check=True)
    need(subprocess.check_output(cmd + [f"shasum -a 256 {quoted}"]).decode().split()[0] == sha, "参考音摘要不符")
    return str(dst), ref.with_suffix(".txt").read_text().strip(), sha


def main(args):
    settings = env("REMOTE_COMPUTE_SSH REMOTE_COMPUTE_WORK_ROOT TTS_BASE_URL TTS_MODEL_CUSTOM TTS_MODEL_BASE ASR_BASE_URL ASR_MODEL_QWEN ASR_MODEL_ALIGNER".split())
    src = local("tts/directed.json" if config().get("director") else "tts/tts_script.json")
    script = read(src)
    if config().get("director"):
        from .director import freeze,timeline,check_history
        freeze(script)
        need(all(r.get("history") and r["facts"]==r["history"].get("facts") for r in script["direction"]),"先把一审事实与各镜历史依据写入句镜清单")
        for row in script["direction"]:
            check_history(row["history"],row["facts"])
    else:
        need("direction" not in script,"新分镜稿须开启 director")
    cfg = script["voice_ref"]
    if not fixture(config()):
        need("source_script" in script and "source_sha256" in script,"先冻结口播和逐字稿")
        approval("script",{"source":script["source_sha256"],"script":digest(src)},("independent",))
    readings = script.get("readings", {})
    segments = script["segments"]
    ids = {s["id"] for s in segments}
    need(len(ids) == len(segments) and (not args.redo or args.redo in ids), "句号重复或不存在")
    if "source_script" in script:
        source = local(script["source_script"])
        need(digest(source) == script["source_sha256"], "原稿已变更")
        match=re.search(r"(?ms)^## 口播正文[^\n]*\n(.*?)^## 编导自检附录",source.read_text())
        need(match,"未找到冻结原稿正文范围")
        body="".join(x for x in match[1].splitlines() if not x.strip().startswith(("###","---")))
        clean = lambda s: re.sub(r"【[^】]*】|\[.*?\]|（加视频）|\s+", "", s)
        need(clean(body) == clean("".join(s["display_text"] for s in segments)), "原稿不匹配")
    if Path("tts/manifest.json").exists():
        need(read("tts/manifest.json").get("engine") in (VERSION,"2.0.2","2.0.1","2.0.0"),"既有母带请另开隔离版本")
    ref, transcript, identity = reference(cfg, settings)
    out = local("tts/segments")
    out.mkdir(exist_ok=True)
    rows, pcm, validated = [], bytearray(), []
    for i,s in enumerate(segments):
        sid, tone = s["id"], s["tone"]
        need(re.fullmatch(r"seg_\d+", sid) and not re.search(r"[【\[]|（加视频）", s["display_text"]), "段号或编导标记错误")
        text = s.get("tts_text") or spoken(s["display_text"], readings)
        need(not re.search(r"[【\[]|（加视频）",text),"请清除编导标记")
        need(normalize_zh_for_cmp(text) == normalize_zh_for_cmp(spoken(s["display_text"], readings)), "读音不符")
        speed = s.get("speed", 1 if tone == "climax" else 1.1)
        if tone == "climax":
            need(.95 <= speed <= 1 and i and .5 <= rows[-1]["pause_after"] <= .8, "高潮语速或气口错误")
        tempo = s.get("atempo", speed / cfg.get("base_speed_factor", 1))
        settings.update(voice=identity, instruct=s.get("instruct", "请自然清晰地讲述。"))
        cache = out / key([VERSION,sid,settings,transcript,text,tempo,s.get("temperature")])
        cache.mkdir(exist_ok=True)
        index=cache/"valid.json"
        cached=False
        if args.redo!=sid and index.exists():
            pointer=read(index)
            report=local(pointer["check"])
            wav=report.with_name("audio.wav")
            cached=(report.is_relative_to(cache) and report.is_file() and wav.is_file()
                    and digest(report)==pointer["sha256"] and digest(wav)==read(report)["sha256"])
        if not cached:
            cache=Path(tempfile.mkdtemp(dir=cache,prefix="take-")).resolve().relative_to(Path.cwd())
            wav,report=cache/"audio.wav",cache/"check.json"
            raw, small = cache/"raw.wav", cache/"16k.wav"
            request(call_tts, settings, ref, transcript, text, raw, s.get("temperature"))
            process_segment_audio(raw,wav,tempo)
            make_16k_wav(wav,small)
            asr = json.loads(request(call_asr,settings,small,dict(model=settings["ASR_MODEL_QWEN"],language="Chinese",chunk_duration="30",max_tokens="4096",response_format="verbose_json")))["text"]
            data = request(call_asr,settings,small,dict(model=settings["ASR_MODEL_ALIGNER"],language="Chinese",text=text,response_format="ndjson"))
            items = []
            for line in data.strip().splitlines():
                obj = json.loads(line)
                need("error" not in obj, "对齐服务报错")
                items.extend(obj.get("items",[obj] if "start_time" in obj else []))
            # 将 ASR 输出的阿拉伯年份同步展开为中文读法，避免与 spoken(text) 对比时因数字写法差异误判
            ratio = difflib.SequenceMatcher(None,normalize_zh_for_cmp(text),normalize_zh_for_cmp(spoken(asr,readings))).ratio()
            need(items and asr, "缺少转写或字级时间")
            result=dict(asr=asr,ratio=ratio,items=items,sha256=digest(wav))
        else:
            print(sid,"缓存命中")
            result = read(report)
        print(sid, round(result["ratio"],3), result["asr"])
        if result["ratio"]<1:
            print("待复听",sid,"".join(difflib.ndiff(normalize_zh_for_cmp(text),normalize_zh_for_cmp(result["asr"]))))
        need(result["ratio"] >= .8, "ASR 差异过大，请核音重做")
        start = round(len(pcm)/48000,3)
        with wave.open(str(wav)) as w:
            pcm.extend(w.readframes(w.getnframes()))
        end = round(len(pcm)/48000,3)
        dur = round(end-start,3)
        subs = captions(s,text,result["items"],dur,readings)
        if not cached:
            save(report,result)
            validated.append((index,report))
        for sub in subs:
            for t in ("start","end"):
                sub[t] = round(start + sub[t],3)
        pause = s.get("pause_after", .65 if i+1 < len(segments) and (segments[i+1]["tone"]=="climax" or segments[i+1]["paragraph"]!=s["paragraph"]) else .3)
        need(0 <= pause <= 3, "气口超出范围")
        pcm.extend(bytes(round(pause*24000)*2))
        rows.append(dict(id=sid,paragraph=s["paragraph"],tone=tone,text=s["display_text"],audio=f"segments/{sid}.wav",speed=speed,atempo=tempo,start=start,end=end,duration=dur,pause_after=pause,subtitles=subs,check=str(report.relative_to(src.parent))))
    with tempfile.TemporaryDirectory(dir="tts",prefix="stage-") as tmp:
        stage=Path(tmp).resolve().relative_to(Path.cwd())
        wav=stage/"narration.wav"
        mp3=stage/"narration.mp3"
        srt=stage/"narration.srt"
        with wave.open(str(stage/"premix.wav"),"wb") as f:
            f.setparams((1,2,24000,0,"NONE",""))
            f.writeframes(pcm)
        ff("-i",stage/"premix.wav","-af","loudnorm=I=-18:TP=-3:LRA=7","-ar",24000,"-ac",1,wav)
        ff("-i",wav,"-b:a","160k",mp3)
        fmt=format_srt_ts
        subs=[s for row in rows for s in row["subtitles"]]
        srt.write_text("".join(f"{i}\n{fmt(s['start'])} --> {fmt(s['end'])}\n{s['text']}\n\n" for i,s in enumerate(subs,1)))
        subprocess.run([sys.executable,SCRIPTS/"check_subtitles_and_copy.py","subtitles","--srt",srt],check=True)
        mf=dict(engine=VERSION,script_sha256=digest(src),voice=identity,audio_wav=wav.name,audio_mp3=mp3.name,
                srt=srt.name,total_duration=round(len(pcm)/48000,3),segments=rows,subtitle_count=len(subs),
                segment_count=len(rows),hashes={p.name:digest(p) for p in (wav,mp3,srt)})
        (stage/"segments").mkdir()
        for row in rows:
            shutil.copyfile((src.parent/row["check"]).with_name("audio.wav"),stage/row["audio"])
        if config().get("director"):
            mf["direction"]=timeline(script["direction"],rows,readings)
            mf["source_sha256"]=script["source_sha256"]
        save(stage/"manifest.json",mf)
        pointers=[]
        for index,report in validated:
            name=index.relative_to(src.parent)
            save(stage/name,dict(check=str(report),sha256=digest(report)))
            pointers.append(name)
        publish(stage,src.parent,rows,pointers)


def publish(stage,root,rows,pointers=()):
    # 历史归档保留旧版音频及对齐报告，缓存指针随本批一起切换。
    manifest=root/"manifest.json"
    files=[r["audio"] for r in rows]+["narration.wav","narration.mp3","narration.srt","manifest.json"]
    if manifest.exists():
        backup=local(root/"history"/digest(manifest))
        previous=read(manifest)
        for name in set(files+[r[k] for r in previous["segments"] for k in ("audio","check") if k in r]):
            old=local(root/name)
            dst=local(backup/name)
            if old.exists() and not dst.exists():
                dst.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
                    copy=Path(tmp)/"archive"
                    shutil.copyfile(old,copy)
                    copy.rename(dst)
            if old.exists():
                need(digest(old)==digest(dst),"旧配音归档有差异，请先核对")
    else:
        need(not any((root/f).exists() for f in files),"无清单，不得覆盖旧音轨")

    # 替换可能已经生效却尚未返回。调用前备齐旧文件和候选身份，异常时按实际落盘状态恢复。
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        changes=[]
        for i,name in enumerate([*files,*pointers]):
            target=local(root/name)
            source=local(stage/name)
            saved=Path(tmp)/str(i)
            if target.is_file():
                shutil.copy2(target,saved)
            changes.append((source,target,source.stat(),saved))
        try:
            for source,target,_,_ in changes:
                os.replace(source,target)
        except BaseException:
            for source,target,identity,saved in reversed(changes):
                if target.exists() and os.path.samestat(identity,target.lstat()):
                    if saved.exists():
                        saved.rename(target)
                    else:
                        target.rename(source)
            raise
