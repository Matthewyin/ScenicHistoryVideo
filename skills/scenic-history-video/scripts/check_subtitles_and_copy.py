#!/usr/bin/env python3
"""Step 2 & Step 6 确定性文本门禁：SRT 单屏字幕规范、编导词泄露、首屏钩子绑定、三层标题字数与出行琐事禁词校验。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SRT_TIME_RE = re.compile(
    r"^\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*$"
)
LEAKED_NOTE_PATTERNS = (
    r"【首屏[^】]*】",
    r"[（(]加视频[）)]",
    r"\[停顿[^\]]*\]",
    r"【画面[^】]*】",
    r"\bS\d{2}\b",
    r"\bMY-\d{2}\b",
    r"待补",
    r"暂代",
    r"原照运镜",
)
CLICKBAIT_WORDS = ("炸裂", "逆天", "求你必看", "求你一定要看", "彻底疯了", "震惊全国")
TRAVEL_TRIVIA_PATTERNS = (
    (r"门票|票价|免票|免费开放|\d+\s*元/人", "门票/费用信息"),
    (r"无需预约|需要预约|提前预约|公众号预约|小程序预约", "预约要求"),
    (r"周一闭馆|闭馆日|开放时间|营业时间|\d{1,2}:\d{2}\s*[-~至到]\s*\d{1,2}:\d{2}", "开闭馆时间"),
    (r"乘公交|\d+\s*路公交|公交车|特\d+路|专\d+路", "公交乘车路线"),
    (r"步行\s*约?\s*\d+\s*(?:米|公里|km|m\b)|全程\s*约?\s*\d+(?:\.\d+)?\s*(?:公里|km)", "步行距离数字"),
)
FOUR_DIGIT_YEAR_RE = re.compile(r"(?<!\d)(?:1\d{3}|20\d{2})(?!\d)")


def parse_srt_ts(groups: tuple[str, ...], offset: int) -> float:
    h, m, s, ms = (int(groups[offset + i]) for i in range(4))
    return h * 3600.0 + m * 60.0 + s + ms / 1000.0


def cmd_subtitles(args: argparse.Namespace) -> int:
    if not 1 <= args.hard_max_chars <= 16:
        print("[FAIL] 主字幕硬上限只能收紧，不能超过 16 字", file=sys.stderr)
        return 1
    if not 0.9 <= args.min_dur < float("inf"):
        print("[FAIL] 主字幕最短停留不得低于 0.9 秒", file=sys.stderr)
        return 1
    raw = Path(args.srt).read_text(encoding="utf-8-sig").strip()
    if not raw:
        print("[FAIL] SRT 文件为空", file=sys.stderr)
        return 1

    blocks = re.split(r"\r?\n\s*\r?\n", raw)
    errors: list[str] = []
    warnings: list[str] = []
    prev_end = -0.001

    for idx, blk in enumerate(blocks, 1):
        lines = [ln.strip() for ln in blk.strip().splitlines() if ln.strip()]
        if len(lines) < 2:
            errors.append(f"第 {idx} 条字幕块不完整")
            continue
        ts_idx = 1 if SRT_TIME_RE.match(lines[1]) else (0 if SRT_TIME_RE.match(lines[0]) else -1)
        if ts_idx == -1:
            errors.append(f"第 {idx} 条字幕缺少合法时间轴: {lines[:2]}")
            continue
        m = SRT_TIME_RE.match(lines[ts_idx])
        assert m is not None
        t0 = parse_srt_ts(m.groups(), 0)
        t1 = parse_srt_ts(m.groups(), 4)
        dur = t1 - t0
        text_lines = lines[ts_idx + 1 :]
        if not text_lines:
            errors.append(f"第 {idx} 条字幕正文为空")
            continue
        if len(text_lines) > 1:
            errors.append(f"第 {idx} 条字幕跨 {len(text_lines)} 行（强制单行字幕）: {' / '.join(text_lines)}")
        txt = " ".join(text_lines)
        char_len = len(txt)
        if char_len > args.hard_max_chars:
            errors.append(f"第 {idx} 条字幕 {char_len} 字超过硬上限 {args.hard_max_chars} 字: {txt!r}")
        elif char_len > args.max_chars:
            warnings.append(f"第 {idx} 条字幕 {char_len} 字超出推荐上限 {args.max_chars} 字（未超硬上限 {args.hard_max_chars}）: {txt!r}")
        if round(dur, 3) < args.min_dur:
            errors.append(f"第 {idx} 条字幕停留 {dur:.3f}s < 最短要求 {args.min_dur:.2f}s: {txt!r}")
        if t0 < prev_end:
            errors.append(f"第 {idx} 条字幕起始时间 {t0:.3f}s 与上一条结束 {prev_end:.3f}s 重叠")
        prev_end = max(prev_end, t1)

        for pat in LEAKED_NOTE_PATTERNS:
            if re.search(pat, txt):
                errors.append(f"第 {idx} 条字幕疑似泄露编导/工程标记 ({pat}): {txt!r}")

    for w in warnings:
        print(f"[WARN] {w}")
    if errors:
        print(f"\n[FAIL] SRT 字幕门禁拦截（共 {len(errors)} 项问题）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"[PASS] SRT 共 {len(blocks)} 条单屏字幕全部符合单行、字数、最短停留（>={args.min_dur}s）与零编导词泄露规范。")
    return 0


def check_forbidden_text(label: str, text: str, errors: list[str], check_trivia: bool = True) -> None:
    for w in CLICKBAIT_WORDS:
        if w in text:
            errors.append(f"{label} 含禁用廉价营销惊叹词：{w!r}")
    if check_trivia:
        for pat, desc in TRAVEL_TRIVIA_PATTERNS:
            m = re.search(pat, text)
            if m:
                errors.append(f"{label} 触碰出行琐事禁入红线（{desc}）：命中 {m.group(0)!r}")


def cmd_copy(args: argparse.Namespace) -> int:
    errors: list[str] = []
    payload: dict = {}
    if args.json:
        payload = json.loads(Path(args.json).read_text(encoding="utf-8"))

    narration_path = args.narration_file or payload.get("narration_file")
    if narration_path:
        ntext = Path(narration_path).read_text(encoding="utf-8")
        head = "\n".join(ntext.splitlines()[:25])
        if args.require_hook_screen and "首屏" not in head and "0–3s" not in head and "0-3s" not in head:
            errors.append("口播稿头部未显式标注配对的【首屏 0–3s 画面】（违背 P1 纯旁白钩子首镜强绑定规范）")
        check_forbidden_text("口播稿", ntext, errors, check_trivia=True)
        print(f"  已核查口播稿：{narration_path}（总长 {len(ntext)} 字符）")

    cover_t = args.cover_title or payload.get("cover_title")
    wx_t = args.channels_title or payload.get("channels_title")
    xhs_t = args.xhs_title or payload.get("xhs_title")
    body_path = args.body_file or payload.get("body_file")
    body_text = Path(body_path).read_text(encoding="utf-8") if body_path else payload.get("body_text", "")

    if cover_t is not None:
        lines = [ln.strip() for ln in cover_t.replace("/", "\n").splitlines() if ln.strip()]
        flat = "".join(lines)
        n = len(flat)
        max_cover = 14 if FOUR_DIGIT_YEAR_RE.search(flat) else 12
        print(f"  封面大字主标：{cover_t!r} -> 净字符数 {n}（行数 {len(lines)}，上限 {max_cover}）")
        if len(lines) > 2:
            errors.append(f"封面主标超过 2 行（实测 {len(lines)} 行）")
        if not (6 <= n <= max_cover):
            errors.append(f"封面主标字符数 {n} 不在规范区间 [6, {max_cover}] 内（推荐 8–12 字，含 4 位年份放宽至 <=14）")
        check_forbidden_text("封面主标", flat, errors, check_trivia=True)

    if wx_t is not None:
        n = len(wx_t.strip())
        print(f"  视频号短标题：{wx_t!r} -> 精确字符数 {n}（硬红线 <=16）")
        if not (1 <= n <= 16):
            errors.append(f"视频号短标题 {n} 字超出 <=16 字硬红线")
        check_forbidden_text("视频号短标题", wx_t, errors, check_trivia=True)

    if xhs_t is not None:
        n = len(xhs_t.strip())
        print(f"  小红书标题：{xhs_t!r} -> 精确字符数 {n}（硬红线 <=20）")
        if not (1 <= n <= 20):
            errors.append(f"小红书标题 {n} 字超出 <=20 字硬红线")
        check_forbidden_text("小红书标题", xhs_t, errors, check_trivia=True)

    present_titles = [
        t.replace("/", "").replace("\n", "").strip()
        for t in (cover_t, wx_t, xhs_t)
        if t is not None and t.strip()
    ]
    if len(present_titles) >= 2 and len(set(present_titles)) < len(present_titles):
        errors.append("三层标题存在逐字机械复读（要求封面主标、视频号标题、小红书标题互补接力不重复）")

    if body_text:
        print(f"  小红书发布正文：总字符数 {len(body_text.strip())}")
        check_forbidden_text("发布正文", body_text, errors, check_trivia=True)

    if errors:
        print(f"\n[FAIL] 文案与标题门禁拦截（共 {len(errors)} 项问题）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("[PASS] 文案/三层标题精确字数、互补去重与禁词红线校验全部通过。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Step 2 字幕拆条校验 & Step 6 三层标题与发布文案红线校验")
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_s = sub.add_parser("subtitles", help="校验 .srt 单行字数、最短停留时长与零编导备注泄露")
    p_s.add_argument("--srt", required=True, help=".srt 字幕文件路径")
    p_s.add_argument("--max-chars", type=int, default=16, help="推荐单屏字数上限（默认 16）")
    p_s.add_argument("--hard-max-chars", type=int, default=16, help="单行硬上限（默认 16，含标点，仅可收紧）")
    p_s.add_argument("--min-dur", type=float, default=0.9, help="单屏最短停留秒数（默认 0.9s，仅可收紧）")
    p_s.set_defaults(func=cmd_subtitles)

    p_c = sub.add_parser("copy", help="校验口播稿首屏绑定、三层标题精确字数与双端禁词红线")
    p_c.add_argument("--json", help="包含标题/正文配置的 JSON 文件路径")
    p_c.add_argument("--narration-file", help="口播稿 Markdown 路径")
    p_c.add_argument("--require-hook-screen", action="store_true", help="强制要求口播稿头部标注【首屏 0–3s 画面】")
    p_c.add_argument("--cover-title", help="封面大字主标（可用 / 分隔两行）")
    p_c.add_argument("--channels-title", help="视频号短标题（<=16 字）")
    p_c.add_argument("--xhs-title", help="小红书标题（<=20 字）")
    p_c.add_argument("--body-file", help="小红书发布正文文件路径")
    p_c.set_defaults(func=cmd_copy)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
