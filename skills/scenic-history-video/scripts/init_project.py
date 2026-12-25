#!/usr/bin/env python3
"""初始化景点历史视频项目的标准目录树与基础阶段计划骨架。"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import subprocess
import sys
from pathlib import Path

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VIDEO_PALETTES = (
    ("城砖青灰", "#254F60", "#F2F7F8", "#142D38"),
    ("墨灰", "#333330", "#F5F3EB", "#1B1B19"),
    ("深茶褐", "#654020", "#FFF1DC", "#352213"),
)

BASE_DIRS = (
    "research/pd-previews",
    "tts/segments",
    "assets",
    "footage",
    "bgm",
    "render/chunks",
    "cover-image/prompts",
)

SANDBOX_3D_DIRS = (
    "render/sandbox_3d",
    "render/gongbi_assets/qc",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化 scenic-history-video 标准项目目录")
    parser.add_argument("--slug", required=True, help="英文/拼音短名，仅含小写字母、数字和连字符")
    parser.add_argument("--workspace", default=".", help="工作区根目录（默认当前目录）")
    parser.add_argument("--tier", choices=("slice", "standard", "deep"), default="standard", help="成片定位档位")
    parser.add_argument("--architecture", action="store_true", help="仅新立项古建片启用建筑卡")
    parser.add_argument("--with-3d", action="store_true", help="同步创建工笔 3D 沙盘子目录")
    args = parser.parse_args()

    if not SLUG_PATTERN.fullmatch(args.slug):
        print(f"[FAIL] 非法项目短名 {args.slug!r}：仅允许小写字母、数字与连字符（如 beijing-xuanwumen）", file=sys.stderr)
        return 1

    ws = Path(args.workspace).expanduser().resolve()
    proj = ws / "projects" / args.slug
    dirs = list(BASE_DIRS) + (list(SANDBOX_3D_DIRS) if args.with_3d else [])

    fresh=not proj.exists() or not any(proj.iterdir())
    helper = Path(__file__).resolve().parents[1] / "references/video-production/scripts/project.py"
    if not helper.is_file():
        print(f"[FAIL] 缺少本机公共规范工具：{helper}", file=sys.stderr)
        return 1
    plan_path = proj / "research" / "资料阶段计划.md"
    if not plan_path.exists() and any((proj / name).exists() for name in ("design-tokens.json", "render-manifest.json")):
        print("[FAIL] 已有冻结参数但缺少原计划，请先恢复计划，不重新抽色", file=sys.stderr)
        return 1

    for rel in dirs:
        (proj / rel).mkdir(parents=True, exist_ok=True)

    tier_label = {
        "slice": "引流切片（60–90s，建议 360–550 字）",
        "standard": "标准竖屏科普（2.5–3.5min，建议 950–1350 字）",
        "deep": "深度策展（4–5min，建议 1450–1850 字）",
    }[args.tier]

    created_plan = False
    try:
        plan_file = plan_path.open("x", encoding="utf-8")
    except FileExistsError:
        pass
    else:
        with plan_file:
            color_name, color_hex, subtitle_fill, subtitle_outline = secrets.choice(VIDEO_PALETTES)
            plan_file.write(
                f"# 《{args.slug}》资料阶段计划\n\n"
                f"- **项目目录**：`projects/{args.slug}/`\n"
                f"- **成片档位**：{tier_label}\n"
                f"- **成片背景色**：{color_name} `{color_hex}`\n"
                f"- **主字幕字色**：`{subtitle_fill}`\n"
                f"- **主字幕描边色**：`{subtitle_outline}`\n"
                f"- **取证索引**：资料笔记按事实 ID 记出处和年代，分镜规划关联稿句、母带词点、成片帧、地图锚点与素材。\n"
                f"- **公众号贴图**：老照片逐张核对原始来源、拍摄时间、作者及单图转载许可，按 photo_id 关联成片全局帧。终审后在本机生成发布稿.md 并核验贴图草稿。\n"
                f"- **执行分工**：T1（史实考证、标准门牌、OSM 建筑实体 WGS84 坐标）‖ "
                f"T2（本地公版库检索、RGB 裁切预览与外部缺镜 API 快筛）→ "
                f"T3（经用户人工确认跨 Provider 模型后派发独立盲审）\n"
                f"- **一审过关门禁**：原稿 `SHA-256` 未变，且史实门牌坐标、图源版权与目视核验、跨文档图文一致性三项全 `PASS`。\n"
            )
        created_plan = True

    result = subprocess.run([sys.executable, str(helper), "init", str(proj), "--profile", "scenic"])
    if result.returncode:
        return result.returncode
    if fresh and not args.slug.endswith("-archival"):
        with (proj/"scenic.json").open("x") as f:
            json.dump(dict(slug=args.slug,director=True,shots=[],**({"architecture":{}} if args.architecture else {})),f,ensure_ascii=False,indent=2)
    print(f"[PASS] 项目目录已就绪：{proj}")
    print(f"  - 子目录数：{len(dirs)}（含 3D 沙盘目录：{args.with_3d}）")
    print(f"  - 资料阶段计划：{'新建' if created_plan else '保留既有文件'} ({plan_path.name})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
