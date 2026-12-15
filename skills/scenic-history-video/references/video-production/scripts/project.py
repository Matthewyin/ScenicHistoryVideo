#!/usr/bin/env python3
"""仅初始化本片资料、核对冻结输入并列出返修范围，不发起生成或渲染。"""
import argparse
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
PLANS = {"scenic": "资料阶段计划.md", "artifact": "结构考据与分镜计划.md"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def palette(project, profile):
    if profile not in PLANS:
        return {}
    plan = project / "research" / PLANS[profile]
    fields = {"background": "成片背景色", "subtitle": "主字幕字色", "outline": "主字幕描边色"}
    if profile == "artifact":
        fields.update(background="舞台背景色", outline="文字描边色", annotation="背景标注字色")
    data = plan.read_text(encoding="utf-8")
    result = {}
    for key, title in fields.items():
        found = re.findall(r"(?m)^- \*\*" + title + r"\*\*[：:][^\n]*?" + "(#[a-fA-F0-9]{6})", data)
        if len(found) != 1:
            raise ValueError(f"请按已批准样张核实 {plan.name} 的「{title}」，不重新抽色")
        result[key] = found[0].upper()
    return result


def init(project, profile):
    profiles = read(TEMPLATES / "design-tokens.json")
    preset = profiles[profile]
    tokens = project / "design-tokens.json"
    manifest = project / "render-manifest.json"
    for path in (tokens, manifest, project / "DECISIONS.md", project / "HANDOFF.md"):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"工作文件必须是普通文件：{path}")
    colors = palette(project, profile)
    if manifest.exists() and not tokens.exists():
        raise ValueError("已有清单但缺少设计参数，请从该版本恢复")
    for path in (tokens, manifest):
        if path.exists():
            existing = read(path)
            if existing.get("profile") != profile or existing.get("canvas") != preset["canvas"]:
                raise ValueError(f"配置与既有 {path.name} 不符，请核对项目和画幅")
            if path == tokens and any(existing["colors"].get(k) != c for k,c in colors.items()):
                raise ValueError("本片设计参数与立项配色冲突，请依据已批准记录核对")
    if colors:
        preset["colors"] = colors
    if not tokens.exists():
        with tokens.open("x", encoding="utf-8") as out:
            json.dump(dict(profile=profile, **preset), out, ensure_ascii=False, indent=2)
    if not manifest.exists():
        data = read(TEMPLATES / manifest.name)
        data.update(profile=profile, canvas=preset["canvas"], seed=secrets.randbits(31))
        data["inputs"]["design"] = dict(path=tokens.name, sha256=sha(tokens))
        with manifest.open("x", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False, indent=2)
    for name in ("DECISIONS.md", "HANDOFF.md"):
        path = project / name
        if not path.exists():
            with path.open("x", encoding="utf-8") as out:
                out.write((TEMPLATES / name).read_text(encoding="utf-8"))
    print(f"项目规范就绪，保留已有文件：{profile} {project}")


def check(project, changed):
    for name in ("render-manifest.json", "design-tokens.json"):
        if (project / name).is_symlink():
            raise ValueError(f"工作文件必须是本片普通文件：{name}")
    data = read(project / "render-manifest.json")
    tokens = read(project / "design-tokens.json")
    profile = data["profile"]
    if tokens["profile"] != profile or tokens["canvas"] != data["canvas"]:
        raise ValueError("清单与参数的类别或画幅不一致")
    preset = read(TEMPLATES / "design-tokens.json").get(profile)
    if preset is None or data["canvas"] != preset["canvas"]:
        raise ValueError("请核对本片类别、分辨率和帧率")
    if any(tokens["colors"].get(key) != value for key, value in palette(project, profile).items()):
        raise ValueError("本片设计参数与立项配色冲突，请依据已批准记录核对")
    inputs = data["inputs"]
    if inputs["design"]["path"] != "design-tokens.json":
        raise ValueError("设计参数路径不正确")
    unknown = changed.difference(inputs)
    if unknown:
        raise ValueError(f"变更项未登记：{sorted(unknown)}")
    for key, entry in inputs.items():
        if not re.fullmatch("[0-9a-f]{64}", entry["sha256"]):
            raise ValueError(f"缺少完整 SHA-256：{key}")
        path = Path(entry["path"])
        if path.is_absolute() or ".." in path.parts or any(p.startswith(".") for p in path.parts):
            raise ValueError(f"只接受项目内可公开的相对路径：{key}")
        file = (project / path).resolve()
        if not file.is_relative_to(project):
            raise ValueError(f"外置素材请登记本片的校验记录：{key}")
        if not file.is_file() or sha(file) != entry["sha256"]:
            changed.add(key)
    used, ids, affected, seams = set(), set(), [], set()
    end = 0
    chunks = data["chunks"]
    if not chunks:
        raise ValueError("尚未登记分段，不能判断缓存是否可用")
    for chunk in chunks:
        key, a, b = chunk["id"], chunk["start"], chunk["end"]
        if not isinstance(key, str) or not key or key in ids or type(a) is not int or type(b) is not int or a != end or b <= a:
            raise ValueError(f"分段编号重复或帧区间不连续：{key} [{a},{b})")
        ids.add(key)
        if not isinstance(chunk["depends"], list) or not all(isinstance(d, str) for d in chunk["depends"]):
            raise ValueError(f"{key} 的 depends 应为输入 ID 数组")
        deps = set(chunk["depends"])
        if "design" not in deps or not deps.issubset(inputs):
            raise ValueError(f"{key} 未绑定 design 或依赖未登记：{sorted(deps.difference(inputs))}")
        used.update(deps)
        if changed & deps:
            affected.append(key)
            if a:
                seams.add(a)
            seams.add(b)
        end = b
    if type(data["total_frames"]) is not int or end != data["total_frames"]:
        raise ValueError(f"登记段合计 {end} 帧，与冻结总帧数不符")
    seams.discard(end)
    print(json.dumps({"changed":sorted(changed), "rerender":affected, "recheck_cuts":sorted(seams),
                      "outside_chunks":sorted(changed - used)}, ensure_ascii=False, indent=2))
    return 1 if changed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "check"))
    parser.add_argument("project", type=Path)
    parser.add_argument("--profile", choices=(*PLANS, "cooking-16x9", "cooking-9x16"))
    parser.add_argument("--changed", action="append", default=[], help="额外指定受影响的输入 ID，可重复")
    args = parser.parse_args()
    project = args.project.expanduser().resolve()
    if not project.is_dir():
        parser.error("请传入本片已经建立的独立目录")
    if args.action == "init":
        if not args.profile or args.changed:
            parser.error("init 需要 --profile，不接受 --changed")
        init(project, args.profile)
        return 0
    if args.profile:
        parser.error("check 从冻结清单读取画幅，无需指定 --profile")
    return check(project, set(args.changed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"[BLOCK] {exc}")
