#!/usr/bin/env python3
"""Step 1 确定性校验：OSM 建筑实体 WGS84 坐标球面距离/象限自检 + Wikimedia Commons API 免验证批量验活。"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

EARTH_RADIUS_M = 6371008.8
OSM_ENTITY_RE = re.compile(r"\b(?:OSM\s+)?(way|relation|node)[:\s/#]+(\d+)\b", re.IGNORECASE)
ALLOWED_LICENSE_PREFIXES = ("public domain", "pd", "cc0", "cc by", "cc-by")
REJECT_LICENSE_TOKENS = ("nc", "noncommercial", "nd", "noderivs")
USER_AGENT = "ScenicHistoryVideoSkillVerifier/1.0 (deterministic-preflight)"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlmb = math.radians(lon2 - lon1)
    y = math.sin(dlmb) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlmb)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def quadrant_from_origin(lat: float, lon: float, orig_lat: float, orig_lon: float) -> str:
    ns = "北" if lat >= orig_lat else "南"
    ew = "东" if lon >= orig_lon else "西"
    return f"{ew}{ns}"


def fetch_osm_live(kind: str, osm_id: int) -> tuple[float, float]:
    kind_l = kind.lower()
    if kind_l == "node":
        url = f"https://api.openstreetmap.org/api/0.6/node/{osm_id}.json"
    elif kind_l == "way":
        url = f"https://api.openstreetmap.org/api/0.6/way/{osm_id}/full.json"
    else:
        raise ValueError(f"在线几何均值复现仅支持 node/way，跳过 relation:{osm_id}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if kind_l == "node":
        for el in data.get("elements", []):
            if el.get("type") == "node" and el.get("id") == osm_id:
                return float(el["lat"]), float(el["lon"])
        raise ValueError(f"OSM node {osm_id} 未返回坐标")
    nodes_map = {
        el["id"]: (float(el["lat"]), float(el["lon"]))
        for el in data.get("elements", [])
        if el.get("type") == "node"
    }
    way_nodes = next(
        (el.get("nodes", []) for el in data.get("elements", []) if el.get("type") == "way" and el.get("id") == osm_id),
        [],
    )
    pts = [nodes_map[nid] for nid in way_nodes if nid in nodes_map]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if not pts:
        raise ValueError(f"OSM way {osm_id} 未返回有效顶点")
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def cmd_coords(args: argparse.Namespace) -> int:
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    origin = spec["origin"]
    olat, olon = float(origin["lat"]), float(origin["lon"])
    points = spec.get("points", [])
    if not points:
        print("[FAIL] points 列表为空", file=sys.stderr)
        return 1

    errors: list[str] = []
    by_code: dict[str, dict] = {}
    if not (-90.0 <= olat <= 90.0 and -180.0 <= olon <= 180.0):
        errors.append(f"origin 坐标越界: ({olat}, {olon})")
    if not OSM_ENTITY_RE.search(str(origin.get("osm_entity", ""))):
        errors.append("origin 缺少明确的 OSM 实体标识（如 'OSM way 120302929'）")

    print(f"基准原点：{origin.get('name', 'origin')} ({olat:.6f}, {olon:.6f}) | {origin.get('osm_entity', '')}")
    for pt in points:
        code = str(pt["code"])
        name = str(pt["name"])
        lat, lon = float(pt["lat"]), float(pt["lon"])
        by_code[code] = pt
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            errors.append(f"{code} {name}: WGS84 坐标越界 ({lat}, {lon})")
        entity_str = str(pt.get("osm_entity", ""))
        m_ent = OSM_ENTITY_RE.search(entity_str)
        if not m_ent:
            errors.append(f"{code} {name}: 未绑定具体 OSM way/relation/node ID ({entity_str!r})")
        if "landuse=railway" in entity_str.lower():
            errors.append(f"{code} {name}: 严禁使用狭长铁路站场 landuse=railway 几何中心代替建筑本体")

        dist = haversine_m(olat, olon, lat, lon)
        brg = initial_bearing_deg(olat, olon, lat, lon)
        quad = quadrant_from_origin(lat, lon, olat, olon)
        exp_q = pt.get("expected_quadrant")
        if exp_q and quad != exp_q:
            errors.append(f"{code} {name}: 期望象限 {exp_q}，实测为 {quad}（方位角 {brg:.1f}°）")
        print(f"  {code:<8} | {name:<30} | ({lat:.6f}, {lon:.6f}) | {dist:7.1f}m | {brg:5.1f}° | {quad}")

        if args.live_osm and m_ent and m_ent.group(1).lower() in ("node", "way"):
            try:
                l_lat, l_lon = fetch_osm_live(m_ent.group(1), int(m_ent.group(2)))
                drift = haversine_m(lat, lon, l_lat, l_lon)
                if drift > args.max_osm_drift_m:
                    errors.append(
                        f"{code} ({m_ent.group(1)} {m_ent.group(2)}): 在线几何复现偏差 {drift:.2f}m > {args.max_osm_drift_m}m"
                    )
            except Exception as exc:
                errors.append(f"{code} 在线 OSM 核验失败: {exc}")

    route = spec.get("route")
    if route:
        codes = route.get("codes", [])
        pts_seq = []
        for c in codes:
            if c == "ORIGIN":
                pts_seq.append(("ORIGIN", olat, olon))
            elif c in by_code:
                pts_seq.append((c, float(by_code[c]["lat"]), float(by_code[c]["lon"])))
            else:
                errors.append(f"route 引用了未定义节点 {c!r}")
        if len(pts_seq) >= 2:
            total_m = 0.0
            axis = route.get("monotonic_axis")
            for i in range(len(pts_seq) - 1):
                c1, la1, lo1 = pts_seq[i]
                c2, la2, lo2 = pts_seq[i + 1]
                total_m += haversine_m(la1, lo1, la2, lo2)
                if axis == "lon_desc" and not (lo2 < lo1):
                    errors.append(f"动线段 {c1}->{c2} 未满足经度向西单调递减 ({lo1} -> {lo2})")
                elif axis == "lon_asc" and not (lo2 > lo1):
                    errors.append(f"动线段 {c1}->{c2} 未满足经度向东单调递增 ({lo1} -> {lo2})")
                elif axis == "lat_desc" and not (la2 < la1):
                    errors.append(f"动线段 {c1}->{c2} 未满足纬度向南单调递减 ({la1} -> {la2})")
                elif axis == "lat_asc" and not (la2 > la1):
                    errors.append(f"动线段 {c1}->{c2} 未满足纬度向北单调递增 ({la1} -> {la2})")
            span_m = haversine_m(pts_seq[0][1], pts_seq[0][2], pts_seq[-1][1], pts_seq[-1][2])
            max_detour = float(route.get("max_detour_ratio", 1.6))
            if span_m > 1.0 and (total_m / span_m) > max_detour:
                errors.append(f"动线定位点折线比 {total_m / span_m:.2f} 超过上限 {max_detour:.2f}（疑似走回头路）")

    if errors:
        print("\n[FAIL] Step 1 坐标核验未通过：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"\n[PASS] 全部 {len(points)} 处坐标实体绑定、球面距离与方位象限校验通过。")
    return 0


def license_ok(lic: str) -> bool:
    s = lic.strip().lower()
    if not s or any(tok in s for tok in REJECT_LICENSE_TOKENS):
        return False
    return any(s.startswith(p) for p in ALLOWED_LICENSE_PREFIXES)


def cmd_commons(args: argparse.Namespace) -> int:
    titles: list[str] = list(args.titles or [])
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            t = line.strip()
            if t and not t.startswith("#"):
                titles.append(t)
    titles = [t if t.startswith("File:") else f"File:{t}" for t in titles]
    if not titles:
        print("[FAIL] 未提供任何待验活的 Wikimedia Commons 文件标题", file=sys.stderr)
        return 1

    errors: list[str] = []
    results: list[dict] = []
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(batch),
                "prop": "imageinfo",
                "iiprop": "size|extmetadata|url",
                "format": "json",
            }
        )
        url = f"https://commons.wikimedia.org/w/api.php?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        for page in pages.values():
            title = page.get("title", "")
            if "missing" in page or not page.get("imageinfo"):
                errors.append(f"{title}: Commons 文件不存在（严禁臆测文件名）")
                continue
            ii = page["imageinfo"][0]
            w, h = int(ii.get("width", 0)), int(ii.get("height", 0))
            ext = ii.get("extmetadata", {})
            lic = ext.get("LicenseShortName", {}).get("value", "").strip()
            if w < args.min_width:
                errors.append(f"{title}: 宽度 {w}px < 最低要求 {args.min_width}px")
            if not license_ok(lic):
                errors.append(f"{title}: 许可协议不满足商用合规要求 ({lic!r})")
            results.append({"title": title, "width": w, "height": h, "license": lic})
            print(f"  {title} | {w}x{h} | license={lic}")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    if errors:
        print("\n[FAIL] Commons 图源前置验活未通过：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(f"\n[PASS] 全部 {len(results)} 张 Commons 候选图真实存在、尺寸达标且许可合规。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Step 1 坐标球面/象限校验与 Wikimedia Commons API 前置验活")
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_c = sub.add_parser("coords", help="校验 WGS84 坐标 OSM 实体绑定、球面距离、四象限与动线单调性")
    p_c.add_argument("--spec", required=True, help="坐标定义 JSON 文件路径")
    p_c.add_argument("--live-osm", action="store_true", help="调用官方 OSM v0.6 API 在线复现顶点几何均值")
    p_c.add_argument("--max-osm-drift-m", type=float, default=1.5, help="在线 OSM 几何复现最大允许偏差（米）")
    p_c.set_defaults(func=cmd_coords)

    p_w = sub.add_parser("commons", help="批量调用 Wikimedia Commons 免验证 API 校验像素尺寸与商用许可")
    p_w.add_argument("--titles", nargs="*", help="File:... 标题列表")
    p_w.add_argument("--file", help="每行一个 File:... 标题的文本文件")
    p_w.add_argument("--min-width", type=int, default=700, help="最低像素宽度（默认 700）")
    p_w.add_argument("--json-out", help="输出验活 JSON 结果路径")
    p_w.set_defaults(func=cmd_commons)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
