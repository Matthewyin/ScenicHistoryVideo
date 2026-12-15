#!/usr/bin/env python3
"""Step 4 & Step 5 视频客观机检与全宽甜区参考线抽帧脚本。

自动校验：
1. 1080x1920 分辨率、h264 yuv420p、30/1 严格 CFR、精确总帧数（及分段纯视频块 -an 与帧数之和）；
2. 成片 AAC 48000Hz 双声道、母版与水印版音频流 MD5 比特一致；
3. 逐帧 PTS、限幅 BT.709、单帧黑场与无损拼接边界；
4. EBU R128 整轨响度（-14.0 ± 0.5 LUFS）、真峰值（<= -1.0 dBTP）与动态范围 LRA（3.5–7.0 LU）；
5. 可选 --no-bgm 模式下口播停顿气口底噪 <= -60.0 dBFS；
6. 可选导出叠加全宽甜区（x:36..1044, y:280..1410）与水印区（x:645..1040, y:208..260）的审核抽帧图。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

W, H, FPS = 1080, 1920, 30


def resolve_bin(env_keys: tuple[str, ...], default_name: str) -> str:
    for k in env_keys:
        val = os.environ.get(k)
        if val and (Path(val).exists() or shutil.which(val)):
            return val
    found = shutil.which(default_name)
    return found or default_name


FFMPEG = resolve_bin(("FFMPEG_BIN", "REMOTE_FFMPEG_BIN"), "ffmpeg")
FFPROBE = resolve_bin(("FFPROBE_BIN", "REMOTE_FFPROBE_BIN"), "ffprobe")


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"命令失败 ({res.returncode}): {' '.join(cmd)}\n{res.stderr[-1500:]}")
    return res


def probe_json(path: Path) -> dict:
    out = run_cmd([FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]).stdout
    return json.loads(out)


def check_timing(label: str, path: Path, v: dict, errors: list[str]) -> dict:
    # 容器平均帧率不能证明每帧等距。用解码后的显示顺序和轨道时基核对。
    data = run_cmd([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_frames",
                    "-show_entries", "frame=pts,key_frame", "-of", "json", str(path)])
    frames = json.loads(data.stdout).get("frames", [])
    count = len(frames)
    timing = {"nb_frames": count, "time_base": v.get("time_base")}
    if data.stderr.strip():
        errors.append(f"{label}: 解码异常 {data.stderr[:240]}")
    if not count:
        errors.append(f"{label}: 未解码到视频帧")
        return timing
    if v.get("nb_frames") not in (None, "N/A", str(count), count):
        errors.append(f"{label}: 声明帧数 {v.get('nb_frames')} 与解码帧数 {count} 不一致")
    if frames[0].get("key_frame") != 1:
        errors.append(f"{label}: 首帧不是关键帧")
    try:
        step = Fraction(1, FPS) / Fraction(v["time_base"])
    except (KeyError, ValueError, ZeroDivisionError, TypeError):
        errors.append(f"{label}: 缺失或无效的 time_base")
        return timing
    if step <= 0 or step.denominator != 1:
        errors.append(f"{label}: 时基不能精确表示 1/{FPS} 秒")
        return timing
    ticks = step.numerator
    timing["step_ticks"] = ticks
    bad = [i for i, frame in enumerate(frames) if frame.get("pts") != i * ticks]
    timing["pts_mismatches"] = len(bad)
    if bad:
        i = bad[0]
        errors.append(f"{label}: PTS 异常 {len(bad)} 帧，首处 F{i} 期望 {i*ticks}，实际 {frames[i].get('pts')}")
    if v.get("duration_ts") not in (None, "N/A", count * ticks, str(count * ticks)):
        errors.append(f"{label}: 含末帧的轨道时长不符，期望 {count*ticks} ticks，实际 {v['duration_ts']}")
    return timing


def inspect_frames(label: str, path: Path, indices: list[int], errors: list[str]) -> dict:
    # 8 位限幅亮度低于 16 + 0.10 × 219 的像素达到 98% 即报黑帧，包含末帧。
    select = "+".join(f"eq(n,{i})" for i in indices)
    result = run_cmd([FFMPEG, "-nostdin", "-nostats", "-xerror", "-i", str(path), "-map", "0:v:0",
                      "-vf", f"blackframe=amount=98:threshold=38,select='{select}'",
                      "-fps_mode", "passthrough", "-threads:v", "1", "-f", "framehash", "-hash", "sha256", "-"])
    dark = [int(m) for m in re.findall(r"blackframe[^\n]*?\bframe:\s*(\d+)", result.stderr)]
    if dark:
        errors.append(f"{label}: 检出 {len(dark)} 个黑帧，帧号从 0 起 {dark[:10]}")
    hashes = [line.split(",")[-1].strip() for line in result.stdout.splitlines() if line and not line.startswith("#")]
    if len(hashes) != len(indices):
        errors.append(f"{label}: 边界取帧不足，期望 {len(indices)}，实际 {len(hashes)}")
    return {"black_frames": dark, "black_intervals": sum(i == 0 or f != dark[i-1]+1 for i,f in enumerate(dark)),
            "boundary_sha256": dict(zip(indices, hashes))}


def check_video_stream(label: str, path: Path, expect_audio: bool, errors: list[str],
                       seams: tuple[int, ...] = ()) -> dict:
    info = probe_json(path)
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    aus = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    if len(vs) != 1:
        errors.append(f"{label}: 视频流数量异常 ({len(vs)})")
        return {}
    v = vs[0]
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    r_fps, avg_fps = v.get("r_frame_rate"), v.get("avg_frame_rate")
    pix_fmt, vcodec = v.get("pix_fmt"), v.get("codec_name")
    timing = check_timing(label, path, v, errors)
    nb_frames = timing["nb_frames"]
    color = {k: v.get(k) for k in ("color_range", "color_space", "color_primaries", "color_transfer")}
    if color != dict(color_range="tv", color_space="bt709", color_primaries="bt709", color_transfer="bt709"):
        errors.append(f"{label}: 须为限幅 BT.709（范围/矩阵/原色/传递），实测 {color}")

    if (w, h) != (W, H):
        errors.append(f"{label}: 分辨率 {w}x{h} != {W}x{H}")
    if r_fps != "30/1" or avg_fps != "30/1":
        errors.append(f"{label}: 非严格 30/1 CFR (r_frame_rate={r_fps}, avg_frame_rate={avg_fps})")
    if vcodec != "h264" or pix_fmt != "yuv420p":
        errors.append(f"{label}: 编码/像素格式不符 (codec={vcodec}, pix_fmt={pix_fmt})")

    audio_md5 = None
    if expect_audio:
        if len(aus) != 1:
            errors.append(f"{label}: 缺少音频流或含多条音轨 (count={len(aus)})")
        else:
            a = aus[0]
            if a.get("codec_name") != "aac" or int(a.get("sample_rate", 0)) != 48000 or int(a.get("channels", 0)) != 2:
                errors.append(
                    f"{label}: 音频规格不符 (codec={a.get('codec_name')}, sr={a.get('sample_rate')}, ch={a.get('channels')})"
                )
            audio_md5 = run_cmd(
                [FFMPEG, "-v", "error", "-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "md5", "-"]
            ).stdout.strip()
    else:
        if len(aus) != 0:
            errors.append(f"{label}: 此模式必须无音轨 (-an)，实测含 {len(aus)} 条音轨")

    indices = sorted({n for n in (0, nb_frames-1, *seams) if 0 <= n < nb_frames})
    evidence = inspect_frames(label, path, indices, errors) if indices else {}

    return {
        "file": str(path),
        "width": w,
        "height": h,
        "r_frame_rate": r_fps,
        "avg_frame_rate": avg_fps,
        **timing,
        "duration": float(v.get("duration", nb_frames / FPS)),
        **color,
        "audio_md5": audio_md5,
        **evidence,
    }


def export_sweetspot_frames(video_path: Path, total_frames: int, out_dir: Path, sample_count: int, seams: tuple[int, ...]) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    count = max(2, sample_count)
    last = total_frames - 1
    indices = sorted({round(i * last / (count - 1)) for i in range(count)}
                     | {last // 2} | {f for f in seams if 0 <= f <= last})
    vf = (
        "drawbox=x=0:y=0:w=1080:h=200:color=red@0.22:t=fill,"
        "drawbox=x=0:y=1500:w=1080:h=420:color=red@0.22:t=fill,"
        "drawbox=x=0:y=1420:w=1080:h=70:color=cyan@0.18:t=fill,"
        "drawbox=x=645:y=208:w=395:h=52:color=yellow@0.80:t=3,"
        "drawbox=x=36:y=280:w=1008:h=1130:color=lime@0.80:t=4,"
        "format=yuvj420p"
    )
    saved: list[str] = []
    for fi in indices:
        ts = fi / FPS
        dst = out_dir / f"sweetspot_f{fi:06d}_{ts:.2f}s.jpg"
        run_cmd(
            [
                FFMPEG, "-y", "-v", "error",
                "-ss", f"{max(0, ts - 0.5/FPS):.6f}", "-i", str(video_path),
                "-vf", vf, "-frames:v", "1", "-q:v", "2",
                str(dst),
            ]
        )
        if not dst.is_file() or dst.stat().st_size == 0:
            raise RuntimeError(f"甜区抽帧输出为空：{dst} (frame={fi})")
        saved.append(str(dst))
    return saved


def main() -> int:
    parser = argparse.ArgumentParser(description="Step 4 分段与 Step 5 成片客观机检 + 全宽甜区抽帧工具")
    parser.add_argument("--video", required=True, help="待检主视频（Step 4 chunk_0k_video.mp4 或 Step 5 母版 mp4）")
    parser.add_argument("--watermark-video", help="Step 5 带水印成片路径（同步校验音频 MD5 一致性与帧数）")
    parser.add_argument("--chunks-dir", help="包含 chunk_*_video.mp4 的分段缓存目录（核对帧数总和与无音轨）")
    parser.add_argument("--expected-frames", type=int, help="期望精确总帧数 N")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--chunk-only", action="store_true", help="按 Step 4 纯视频缓存块模式校验（强制 -an，跳过响度检测）")
    parser.add_argument("--no-bgm", action="store_true", help="启用纯干声模式停顿气口底噪校验（<= -60 dBFS）")
    parser.add_argument("--manifest", help="成片音轨时间表路径（无插片可用 tts/manifest.json，供 --no-bgm 定位停顿）")
    parser.add_argument("--sweetspot-dir", help="输出叠加全宽甜区参考线的抽帧目录")
    parser.add_argument("--sample-frames", type=int, default=8, help="甜区抽帧数量（默认 8）")
    parser.add_argument("--json-out", help="输出机检指标 JSON 文件路径")
    args = parser.parse_args()

    if args.chunk_only and (args.watermark_video or args.chunks_dir):
        parser.error("单段机检不接受母版对比参数")
    if args.no_bgm and (args.chunk_only or not args.manifest):
        parser.error("--no-bgm 用于有声干声成片，需同时提供 --manifest")
    errors: list[str] = []
    report: dict = {"mode": "chunk" if args.chunk_only else "master"}

    bounds = {}
    chunk_sum = None
    if args.chunks_dir:
        cdir = Path(args.chunks_dir)
        chunk_files = list(cdir.glob("chunk_*_video.mp4"))
        if any(not re.fullmatch(r"chunk_\d+_video\.mp4", cf.name) for cf in chunk_files):
            parser.error("分段名必须为 chunk_数字_video.mp4")
        chunk_files.sort(key=lambda cf: int(cf.name.split("_")[1]))
        if any(int(cf.name.split("_")[1]) != k for k, cf in enumerate(chunk_files, 1)):
            errors.append("分段序号必须从 01 连续递增，不得重复或缺段")
        if not chunk_files:
            errors.append(f"在 {cdir} 下未找到任何 chunk_*_video.mp4")
        else:
            chunk_sum = 0
            report["chunks"] = []
            for cf in chunk_files:
                cm = check_video_stream(cf.name, cf, expect_audio=False, errors=errors)
                for frame, digest in cm.get("boundary_sha256", {}).items():
                    bounds[chunk_sum + frame] = digest
                chunk_sum += cm.get("nb_frames", 0)
                report["chunks"].append(cm)
            print(f"  分段缓存核验：{len(chunk_files)} 段，累计总帧数 = {chunk_sum}")

    v_path = Path(args.video)
    expect_audio = not args.chunk_only
    seams = tuple(sorted(bounds))
    main_meta = check_video_stream("main_video", v_path, expect_audio, errors, seams)
    if bounds:
        wrong = [i for i in seams if main_meta.get("boundary_sha256", {}).get(i) != bounds[i]]
        report["chunk_boundary_check"] = {"frames": seams, "mismatches": wrong}
        if wrong:
            errors.append(f"母版与对应分段的首尾像素不一致，检查接缝和拼接顺序：{wrong}")
    report["main_video"] = main_meta
    nb_main = main_meta.get("nb_frames", 0)

    if args.expected_frames is not None and nb_main != args.expected_frames:
        errors.append(f"主视频总帧数 {nb_main} != 期望总帧数 {args.expected_frames}")
    if chunk_sum is not None and nb_main != chunk_sum:
        errors.append(f"成片总帧数 {nb_main} != 分段帧数之和 {chunk_sum}")

    if args.watermark_video:
        wm_meta = check_video_stream("watermark_video", Path(args.watermark_video), expect_audio, errors, seams)
        report["watermark_video"] = wm_meta
        if wm_meta.get("nb_frames") != nb_main:
            errors.append(f"水印版帧数 {wm_meta.get('nb_frames')} != 母版帧数 {nb_main}")
        if main_meta.get("audio_md5") and wm_meta.get("audio_md5") != main_meta.get("audio_md5"):
            errors.append("水印版与无水印母版的音频流 MD5 不一致")

    if expect_audio and not errors:
        eb = run_cmd([FFMPEG, "-i", str(v_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
        tail = eb[eb.rfind("Summary:") :] if "Summary:" in eb else eb[-1500:]
        m_i = re.search(r"I:\s+([-\d.]+)\s+LUFS", tail)
        m_lra = re.search(r"LRA:\s+([-\d.]+)\s+LU", tail)
        m_tp = re.search(r"Peak:\s+([-\d.]+)\s+dBFS", tail)
        if not (m_i and m_lra and m_tp):
            errors.append("未能解析 ebur128 响度摘要")
        else:
            lufs, lra, tp = float(m_i.group(1)), float(m_lra.group(1)), float(m_tp.group(1))
            report["ebur128"] = {"integrated_lufs": lufs, "lra_lu": lra, "true_peak_dbtp": tp}
            print(f"  [EBUR128] I={lufs:.2f} LUFS | TP={tp:.2f} dBTP | LRA={lra:.2f} LU")
            if not (-14.5 <= lufs <= -13.5):
                errors.append(f"积分响度 {lufs:.2f} LUFS 超出 -14.0 ± 0.5 LUFS 范围")
            if tp > -1.0:
                errors.append(f"真峰值 {tp:.2f} dBTP > -1.0 dBTP 上限")
            if not (3.5 <= lra <= 7.0):
                errors.append(f"动态范围 LRA {lra:.2f} LU 超出 [3.5, 7.0] LU 范围（禁 <2.5 LU 砖墙）")

        if args.no_bgm and args.manifest:
            mf = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            segs = mf.get("segments") if isinstance(mf, dict) else mf
            if not isinstance(segs, list) or not segs or not all(
                isinstance(s, dict) and type(s.get("start")) in (int, float)
                and type(s.get("end")) in (int, float)
                and 0 <= s["start"] < s["end"] <= (nb_main + 1) / FPS
                for s in segs
            ) or any(a["end"] > b["start"] for a, b in zip(segs, segs[1:])):
                errors.append("干声时间表为空、时段无效、重叠或超出成片范围")
                segs = []
            gaps = [
                (segs[i]["end"] + 0.06, segs[i + 1]["start"] - 0.06)
                for i in range(len(segs) - 1)
                if segs[i + 1]["start"] - segs[i]["end"] >= 0.40
            ]
            levels = []
            for t0, t1 in gaps[:8]:
                vd = run_cmd([FFMPEG, "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(v_path), "-vn", "-af", "volumedetect", "-f", "null", "-"]).stderr
                m_mv = re.search(r"mean_volume:\s+([-\d.]+)\s+dB", vd)
                if m_mv:
                    levels.append(float(m_mv.group(1)))
                else:
                    errors.append(f"未能测量气口底噪 {t0:.3f}–{t1:.3f}s")
            worst_db = max(levels, default=None)
            report["no_bgm_pause_samples"] = len(levels)
            report["no_bgm_pause_worst_mean_db"] = worst_db
            if levels:
                print(f"  [--no-bgm 气口底噪] 抽检 {len(levels)} 处停顿，最差均值 = {worst_db:.1f} dBFS")
            elif segs and not gaps:
                print("  [--no-bgm 气口底噪] 无至少 0.4 秒的停顿，未测量")
            if worst_db is not None and worst_db > -60.0:
                errors.append(f"--no-bgm 停顿气口底噪 {worst_db:.1f} dBFS > -60.0 dBFS（疑似残留配乐或杂音）")

    if args.sweetspot_dir and nb_main > 0:
        target_for_sheet = Path(args.watermark_video) if args.watermark_video else v_path
        report["sweetspot_frames"] = export_sweetspot_frames(target_for_sheet, nb_main, Path(args.sweetspot_dir), args.sample_frames, seams)
        print(f"  已导出 {len(report['sweetspot_frames'])} 张全宽甜区参考线样帧至 {args.sweetspot_dir}")

    report["passed"] = not errors
    report["errors"] = errors
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if errors:
        print(f"\n[FAIL] 视频客观机检未通过（共 {len(errors)} 项）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"[PASS] 视频客观机检全部通过：{v_path.name} ({nb_main} 帧)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
