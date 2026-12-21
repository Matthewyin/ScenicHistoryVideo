"""德胜门三层实测地图的几何分类、路网与栅格绘制。"""
import heapq
import json
import math
import os
import sys

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import numpy as np

R_EARTH = 6378137.0
IMG_SIZE = 3000
DPI = 150  # 3000 / 150 = 20 inches

CORE_LANDMARK_WAYS = set()

# 配色体系：温润宣灰底板，与成片墨灰 #333330、水墨青灰 #4D6A73、金赭 #C99B49 高度统一
COLORS = {
    "bg": "#ECE7DC",
    "park": "#D6DFCF",
    "park_edge": "#C2CEBA",
    "water": "#A7C4CB",
    "water_edge": "#6F949E",
    "building_fill": "#DDD6C8",
    "building_edge": "#C3BAA9",
    "landmark_fill": "#D9BE87",
    "landmark_edge": "#9C7838",
    "road_major_case": "#B0A79A",
    "road_major_fill": "#FBF9F4",
    "road_sec_case": "#C1B9AC",
    "road_sec_fill": "#F7F4EC",
    "road_local_case": "#CFC8BC",
    "road_local_fill": "#F4F1E8",
    "footway": "#C9BFA9",
}


def lonlat_to_3857(lon: float, lat: float):
    x = R_EARTH * math.radians(lon)
    y = R_EARTH * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))
    return x, y


def assemble_rings(way_node_lists):
    """将 OSM relation 的多段 outer ways 首尾拼接为闭合多边形环。"""
    segments = [list(seq) for seq in way_node_lists if len(seq) >= 2]
    rings = []
    while segments:
        curr = segments.pop(0)
        changed = True
        while changed and curr[0] != curr[-1]:
            changed = False
            for i, seg in enumerate(segments):
                if seg[0] == curr[-1]:
                    curr.extend(seg[1:])
                    segments.pop(i)
                    changed = True
                    break
                elif seg[-1] == curr[-1]:
                    curr.extend(list(reversed(seg))[1:])
                    segments.pop(i)
                    changed = True
                    break
                elif seg[-1] == curr[0]:
                    curr = seg[:-1] + curr
                    segments.pop(i)
                    changed = True
                    break
                elif seg[0] == curr[0]:
                    curr = list(reversed(seg))[:-1] + curr
                    segments.pop(i)
                    changed = True
                    break
        if len(curr) >= 3:
            rings.append(curr)
    return rings


def parse_osm(cache_path: str):
    with open(cache_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    nodes = {}
    ways = {}
    relations = []
    for el in data.get("elements", []):
        t = el.get("type")
        if t == "node":
            nodes[el["id"]] = lonlat_to_3857(el["lon"], el["lat"])
        elif t == "way":
            ways[el["id"]] = el
        elif t == "relation":
            relations.append(el)

    water_polys = []
    water_lines = []
    park_polys = []
    buildings_regular = []
    buildings_landmark = []

    roads_major = []      # motorway, trunk, motorway_link, trunk_link
    roads_primary = []    # primary, primary_link
    roads_secondary = []  # secondary, secondary_link
    roads_local = []      # tertiary, unclassified, residential, living_street, pedestrian, road
    roads_foot = []       # footway, path, cycleway, steps, track, service

    # 步行导航图（仅使用适合步行的路网，严格规避机动快车道）
    walk_adj = {}
    WALK_WEIGHT = {
        "footway": 1.0,
        "path": 1.0,
        "pedestrian": 1.0,
        "living_street": 1.05,
        "steps": 1.15,
        "cycleway": 1.15,
        "residential": 1.2,
        "unclassified": 1.25,
        "tertiary": 1.3,
        "tertiary_link": 1.35,
        "service": 1.4,
        "secondary": 1.55,
        "secondary_link": 1.6,
        "primary": 1.9,
        "primary_link": 2.0,
    }

    def way_coords(nd_ids):
        pts = [nodes[nid] for nid in nd_ids if nid in nodes]
        return pts if len(pts) >= 2 else None

    for wid, w in ways.items():
        tags = w.get("tags", {})
        nds = w.get("nodes", [])
        pts = way_coords(nds)
        if not pts:
            continue
        is_closed = len(nds) >= 4 and nds[0] == nds[-1]

        # 水系
        if tags.get("natural") == "water" or tags.get("waterway") in ("riverbank",):
            if is_closed:
                water_polys.append(pts)
        elif "waterway" in tags:
            water_lines.append(pts)

        # 绿地公园
        if tags.get("leisure") in ("park", "garden") or tags.get("landuse") in (
            "grass", "forest", "meadow", "recreation_ground", "village_green"
        ):
            if is_closed:
                park_polys.append(pts)

        # 建筑
        if "building" in tags or wid in CORE_LANDMARK_WAYS:
            if is_closed:
                if wid in CORE_LANDMARK_WAYS:
                    buildings_landmark.append(pts)
                else:
                    buildings_regular.append(pts)

        # 道路
        hw = tags.get("highway")
        if hw:
            if hw in ("motorway", "trunk", "motorway_link", "trunk_link"):
                roads_major.append(pts)
            elif hw in ("primary", "primary_link"):
                roads_primary.append(pts)
            elif hw in ("secondary", "secondary_link"):
                roads_secondary.append(pts)
            elif hw in ("tertiary", "tertiary_link", "unclassified", "residential", "living_street", "pedestrian", "road"):
                roads_local.append(pts)
            elif hw in ("footway", "path", "cycleway", "steps", "service", "track"):
                roads_foot.append(pts)

            # 加入步行路网图
            if hw in WALK_WEIGHT and tags.get("access") not in ("no","private") and tags.get("foot") not in ("no","private") and tags.get("area")!="yes":
                wmul = WALK_WEIGHT[hw]
                # 轻微奖励滨水与桥梁步行
                if tags.get("bridge") == "yes":
                    wmul *= 0.95
                for a, b in zip(nds[:-1], nds[1:]):
                    if a in nodes and b in nodes:
                        xa, ya = nodes[a]
                        xb, yb = nodes[b]
                        dist = math.hypot(xb - xa, yb - ya)
                        cost = dist * wmul
                        walk_adj.setdefault(a, []).append((b, cost))
                        walk_adj.setdefault(b, []).append((a, cost))

    # 解析 multipolygon relations（大型湖泊如什刹海/积水潭/公园常以 relation 存储！）
    for rel in relations:
        tags = rel.get("tags", {})
        is_water = tags.get("natural") == "water" or tags.get("waterway") == "riverbank"
        is_park = tags.get("leisure") in ("park", "garden") or tags.get("landuse") in ("grass", "forest", "meadow", "recreation_ground")
        is_bldg = "building" in tags
        if not (is_water or is_park or is_bldg):
            continue
        outer_ways = []
        for m in rel.get("members", []):
            if m.get("type") == "way" and m.get("role", "outer") in ("outer", ""):
                w = ways.get(m["ref"])
                if w and w.get("nodes"):
                    outer_ways.append(w["nodes"])
        for ring in assemble_rings(outer_ways):
            pts = way_coords(ring)
            if pts and len(pts) >= 3:
                if is_water:
                    water_polys.append(pts)
                elif is_park:
                    park_polys.append(pts)
                elif is_bldg:
                    buildings_regular.append(pts)

    return {
        "nodes": nodes,
        "water_polys": water_polys,
        "water_lines": water_lines,
        "park_polys": park_polys,
        "buildings_regular": buildings_regular,
        "buildings_landmark": buildings_landmark,
        "roads_major": roads_major,
        "roads_primary": roads_primary,
        "roads_secondary": roads_secondary,
        "roads_local": roads_local,
        "roads_foot": roads_foot,
        "walk_adj": walk_adj,
    }


def compute_walking_route(nodes, walk_adj, waypoints_xy, latitude, limit):
    """在真实 OSM 步行路网上用 Dijkstra 依次串联各站，确保无穿墙飞线、无跳点。"""
    # 找出属于最大连通分量的步行节点，避免吸附到孤立院内小路
    visited = set()
    best_comp = set()
    for start_nid in walk_adj:
        if start_nid in visited:
            continue
        comp = set()
        stack = [start_nid]
        while stack:
            u = stack.pop()
            if u in comp:
                continue
            comp.add(u)
            for v, _ in walk_adj.get(u, []):
                if v not in comp:
                    stack.append(v)
        visited |= comp
        if len(comp) > len(best_comp):
            best_comp = comp

    comp_nodes = [(nid, nodes[nid][0], nodes[nid][1]) for nid in best_comp]

    def nearest_node(tx, ty):
        best_nid = None
        best_d2 = float("inf")
        for nid, nx, ny in comp_nodes:
            d2 = (nx - tx) ** 2 + (ny - ty) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_nid = nid
        return best_nid, math.sqrt(best_d2)

    def dijkstra(src, dst):
        pq = [(0.0, src)]
        dist = {src: 0.0}
        prev = {}
        while pq:
            d, u = heapq.heappop(pq)
            if u == dst:
                break
            if d > dist.get(u, float("inf")):
                continue
            for v, w in walk_adj.get(u, []):
                nd = d + w
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq, (nd, v))
        if dst not in prev and dst != src:
            raise ValueError("步行路网断开")
        path = []
        cur = dst
        while cur is not None:
            path.append(cur)
            cur = prev.get(cur)
        path.reverse()
        return path

    snapped = []
    for code, tx, ty in waypoints_xy:
        nid, snap_m = nearest_node(tx, ty)
        if snap_m * math.cos(math.radians(latitude)) > limit:
            raise ValueError(f"{code} 离步行路网过远")
        snapped.append((code, nid, snap_m))
        print(f"Snap {code} -> OSM node {nid} (offset {snap_m:.1f}m in EPSG:3857)")

    segments = []
    full_xy = []
    for i in range(len(snapped) - 1):
        c_from, n_from, _ = snapped[i]
        c_to, n_to, _ = snapped[i + 1]
        node_seq = dijkstra(n_from, n_to)
        seg_xy = [nodes[nid] for nid in node_seq]
        # 计算投影长度与中心纬度地面距离
        merc_len = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(seg_xy[:-1], seg_xy[1:]))
        ground_m = merc_len * math.cos(math.radians(latitude))
        segments.append({
            "from": c_from,
            "to": c_to,
            "node_count": len(node_seq),
            "ground_distance_m": round(ground_m, 1),
            "coords_3857": [[round(x, 2), round(y, 2)] for x, y in seg_xy],
        })
        if i == 0:
            full_xy.extend(seg_xy)
        else:
            full_xy.extend(seg_xy[1:])
    return full_xy, segments


def render_layer(out_path, bounds_3857, feat, lod_level: int):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    min_x, max_x, min_y, max_y = bounds_3857
    fig = plt.figure(figsize=(IMG_SIZE / DPI, IMG_SIZE / DPI), dpi=DPI, facecolor=COLORS["bg"])
    ax = fig.add_axes([0, 0, 1, 1], facecolor=COLORS["bg"])
    ax.set_xlim(min_x, max_x)
    ax.set_ylim(min_y, max_y)
    ax.set_aspect("equal")
    ax.axis("off")

    # 1. 绿地公园（三层均有）
    if feat["park_polys"]:
        ax.add_collection(PolyCollection(
            feat["park_polys"],
            facecolors=COLORS["park"],
            edgecolors=COLORS["park_edge"],
            linewidths=0.6,
            zorder=1,
            antialiased=True,
        ))

    # 2. 水系（三层均有，核心视觉骨架）
    if feat["water_polys"]:
        ax.add_collection(PolyCollection(
            feat["water_polys"],
            facecolors=COLORS["water"],
            edgecolors=COLORS["water_edge"],
            linewidths=1.0,
            zorder=2,
            antialiased=True,
        ))
    if feat["water_lines"]:
        ax.add_collection(LineCollection(
            feat["water_lines"],
            colors=COLORS["water"],
            linewidths=3.2,
            capstyle="round",
            joinstyle="round",
            zorder=2.2,
            antialiased=True,
        ))

    # 3. LOD 2 专属：单体建筑与内部步道（LOD 0 / LOD 1 彻底不绘碎建筑！）
    if lod_level >= 2:
        if feat["buildings_regular"]:
            ax.add_collection(PolyCollection(
                feat["buildings_regular"],
                facecolors=COLORS["building_fill"],
                edgecolors=COLORS["building_edge"],
                linewidths=0.45,
                zorder=3,
                antialiased=True,
            ))
        if feat["roads_foot"]:
            ax.add_collection(LineCollection(
                feat["roads_foot"],
                colors=COLORS["footway"],
                linewidths=0.85,
                linestyles="-",
                capstyle="round",
                joinstyle="round",
                alpha=0.85,
                zorder=3.5,
                antialiased=True,
            ))

    # 4. LOD 1+ 专属：三级街巷与胡同路网（LOD 0 彻底隐去！）
    if lod_level >= 1 and feat["roads_local"]:
        ax.add_collection(LineCollection(
            feat["roads_local"],
            colors=COLORS["road_local_case"],
            linewidths=3.4,
            capstyle="round",
            joinstyle="round",
            zorder=4.0,
            antialiased=True,
        ))
        ax.add_collection(LineCollection(
            feat["roads_local"],
            colors=COLORS["road_local_fill"],
            linewidths=2.1,
            capstyle="round",
            joinstyle="round",
            zorder=4.1,
            antialiased=True,
        ))

    # 5. 次干道（三层均有）
    if feat["roads_secondary"]:
        ax.add_collection(LineCollection(
            feat["roads_secondary"],
            colors=COLORS["road_sec_case"],
            linewidths=5.4,
            capstyle="round",
            joinstyle="round",
            zorder=5.0,
            antialiased=True,
        ))
        ax.add_collection(LineCollection(
            feat["roads_secondary"],
            colors=COLORS["road_sec_fill"],
            linewidths=3.8,
            capstyle="round",
            joinstyle="round",
            zorder=5.1,
            antialiased=True,
        ))

    # 6. 主干道 primary（三层均有）
    if feat["roads_primary"]:
        ax.add_collection(LineCollection(
            feat["roads_primary"],
            colors=COLORS["road_major_case"],
            linewidths=7.2,
            capstyle="round",
            joinstyle="round",
            zorder=6.0,
            antialiased=True,
        ))
        ax.add_collection(LineCollection(
            feat["roads_primary"],
            colors=COLORS["road_major_fill"],
            linewidths=5.2,
            capstyle="round",
            joinstyle="round",
            zorder=6.1,
            antialiased=True,
        ))

    # 7. 快速路/二环 motorway & trunk（三层均有）
    if feat["roads_major"]:
        ax.add_collection(LineCollection(
            feat["roads_major"],
            colors=COLORS["road_major_case"],
            linewidths=9.2,
            capstyle="round",
            joinstyle="round",
            zorder=7.0,
            antialiased=True,
        ))
        ax.add_collection(LineCollection(
            feat["roads_major"],
            colors=COLORS["road_major_fill"],
            linewidths=6.8,
            capstyle="round",
            joinstyle="round",
            zorder=7.1,
            antialiased=True,
        ))

    # 8. 一级核心地标建筑本体色块（三层均有轻微暖金赭辨识块，无文字死烤）
    if feat["buildings_landmark"]:
        ax.add_collection(PolyCollection(
            feat["buildings_landmark"],
            facecolors=COLORS["landmark_fill"],
            edgecolors=COLORS["landmark_edge"],
            linewidths=1.2,
            zorder=8.0,
            antialiased=True,
        ))

    fig.savefig(out_path, dpi=DPI, facecolor=COLORS["bg"], pad_inches=0)
    plt.close(fig)
    print(f"Rendered LOD {lod_level}: {out_path} ({os.path.getsize(out_path)} bytes)")
