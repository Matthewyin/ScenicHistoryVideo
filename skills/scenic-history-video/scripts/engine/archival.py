"""独立老照片短片。只读正片台账，按拍摄证据和观察点编排。"""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from PIL import Image
from .common import PROBE, env, approval, config, digest, fixture, key, local, need, read, save
from .assets import registered, check_metadata

ROUTES = ("时间演变", "空间漫游", "市井生活")
SCORES = ("稀缺", "清晰", "建筑辨识度", "生活细节", "构图潜力")
MOVES = ("push", "pull", "horizontal", "vertical", "reveal", "return", "match")


def present(value):
    return isinstance(value, str) and value.strip() and not re.search(
        r"待核|待补|存疑|未确认|占位|不确定|未知|待填|待查|pending|unknown|todo|placeholder|[\r\n]|<!--", value, re.I)


def inventory(legacy=None):
    """只把旧清单当线索。抽样帧不等于出场帧，贴图的哈希可能指向带字副本。"""
    manifest = local("assets/manifest.json")
    ledger = read(manifest)["assets"] if manifest.exists() else []
    table = local("render-manifest.json")
    old = read(table).get("old_photos", {}) if table.exists() else {}
    by_path = {a["path"]: a for a in ledger if a.get("category") == "historical_photo"}
    rows = read(local(legacy))["photos"] if legacy else []
    notes = {r["path"]: r for r in rows}
    need(len(notes) == len(rows), "旧清单路径重复")
    result = []
    for name in sorted(set(notes) | set(by_path)):
        path = local(name)
        need(path.parts[0] == "assets" and path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"), "只导入片内照片")
        item, row = by_path.get(name, {}), notes.get(name, {})
        actual = digest(path) if path.is_file() else None
        credit = dict(item.get("credit", {}))
        issues = []
        if not actual:
            issues.append("缺图")
        for origin, data in (("素材", item), ("贴图", row)):
            if data and actual != data.get("sha256"):
                issues.append(origin + "摘要不符，核查净图和带字版")
        if row:
            _, title, date = row["caption"].split("｜")
            if credit.get("time", date).replace(" ", "") != date.replace(" ", ""):
                issues.append("拍摄年代冲突")
            credit.setdefault("time", date)
            credit.setdefault("name", title)
        frames = [a["frame"] for a in old.get("appearances", []) if name in (a["path"], a.get("original_path"))]
        result.append(dict(path=name, photo_id=item.get("photo_id"), sha256=actual, credit=credit,
                           source_ref=item.get("source_ref"), author_collection=item.get("author_collection"),
                           license=item.get("license"), appearances=frames, supplement=name in old.get("supplements", []),
                           legacy=row, issues=issues, video_ok=False))
    need(result, "缺少真老照片台账")
    return result


USES = {"video", "cover"}
OPERATIONS = {
    "cover": r"(?:(?:短?视频|短片)的?)?封面|cover",
    "video": r"短?视频|短片|video",
    "crop": r"裁切|裁剪|剪裁|裁图|截取|crop",
    "adapt": r"改编|演绎|修改|加工|二次创作|衍生",
}


def license_terms(value, usage, *, excerpt=False):
    """只从完整的授权句提取权限。未能归类的分句不能靠别处的勾选或摘录消解。"""
    error = "许可冲突，须人工核实原文 " + usage
    granted, denied = {}, {}
    exclusive = None
    need(value.strip("，,；;。 \n\t"), error)
    for sentence in re.split(r"[，,；;。\n]", value):
        clause = re.sub(r"\s+", "", sentence).lower()
        if not clause:
            continue
        if not excerpt:
            if re.fullmatch(r"cc-?0(?:1\.0(?:universal)?)?|cc-?by(?:-?sa)?(?:[1-4]\.0|2\.5)?|publicdomain(?:mark(?:1\.0)?)?|pd|公有领域|公版", clause):
                continue
            if re.fullmatch(r"cc-?by-?nd(?:[1-4]\.0|2\.5)?", clause):
                denied.setdefault("adapt",set())
                continue
            if clause in ("无", "无限制", "无使用限制", "不受限制"):
                continue
            if re.fullmatch(r"(?:仅|只)(?:供|限|可)?(?:公众号)?(?:单图(?:转载)?|图片转载|转载)", clause):
                for scope in USES:
                    denied.setdefault(scope,set())
                continue
            if clause == "仅限原图":
                denied.setdefault("crop",set())
                continue
        # 必须消费整句。用途前后的条件、例外、未授予等未识别的内容均转人工。
        negative = re.fullmatch(r"(?:但|但是)?(?:禁止|不得|不允许|不授权|不准许)(?:用于|用作|制作|使用)?(.+)", clause)
        positive = re.fullmatch(r"(仅|只)?(?:明确|已)?(?:允许|授权|许可|可|获准|同意|限)(?:用于|用作|制作|使用|作)?(.+)", clause)
        postfix = re.fullmatch(r"(.+?)(?:使用权)?(?:已授权|已获准|已获许可)", clause)
        need(negative or positive or postfix, error)
        body = (negative or positive or postfix).groups()[-1].removesuffix("使用")
        targets = set()
        for name in re.split(r"以及|[及与和、]", body):
            # 限定随当前对象保存。商业封面不为同句中的视频提供商用权。
            if name == "商业或短视频":
                # 并列备选不能证明两项同时获准，作为另授摘录时转人工。
                need(not excerpt, error)
                targets.add(("video",frozenset({"商业"})))
                targets.add(("video",frozenset({"短视频"})))
                continue
            scope = next((k for k, pattern in OPERATIONS.items()
                          if re.fullmatch(r"(?:一般|普通|商业性?)?(?:" + pattern + ")", name)), None)
            need(scope, error)
            qualifiers = set()
            if name.startswith("商业"):
                qualifiers.add("商业")
            if "短" in name:
                qualifiers.add("短视频")
            targets.add((scope,frozenset(qualifiers)))
        if negative:
            for scope, qualifiers in targets:
                denied.setdefault(scope,set()).update(qualifiers)
        else:
            if positive and (positive[1] or clause.startswith("限")):
                need(exclusive is None, error)
                exclusive = targets
            for scope, qualifiers in targets:
                granted.setdefault(scope,set()).add(qualifiers)
    need(not granted.keys() & denied.keys(), error)
    if exclusive is not None:
        need(all((k,q) in exclusive for k,options in granted.items() for q in options), error)
        for scope in USES - granted.keys():
            denied.setdefault(scope,set())
    return granted, denied


def rights(s, item, *, cover=False):
    """按实际用途检查台账冲突，另授证明仅适用于所列原件、净图和操作。"""
    c = item["credit"]
    usage = "cover" if cover else "video"
    relevant = {usage, "adapt"} if cover else {usage, "adapt", "crop"}
    conflicts = {}
    excluded = r"RESTORED|EXCLUDE|NONCOMMERCIAL|BY[- /]?NC|仅限非商用|禁止商用|仅供非商业"
    need(not re.search(excluded, item["path"], re.I), "排除受限或修复图")
    for record in (item,c,s):
        for field in ("license","shot_license","license_evidence","rights","restrictions","attribution","modification"):
            value = record.get(field)
            if value is None or value == "":
                continue
            need(isinstance(value,str) and value.strip(), "许可冲突，须核实限制原文")
            need(not re.search(excluded,value,re.I), "排除受限或修复图")
            if item.get("test_only") is True and field == "license_evidence" and value == "仅限测试图":
                continue
            # 署名、实际修改说明及证据索引本身不授予任何权利。
            if field in ("attribution","modification") and not re.search(
                    r"视频|短片|封面|许可|授权|禁|不|未|限|仅|须|需|by[- /]?nd|no[- ]?(?:crop|deriv)|video|cover",value,re.I):
                continue
            if field == "license_evidence" and re.fullmatch(
                    r"(?:https?://[a-zA-Z0-9./_?#=%&:+-]+|(?:离线|在线|纸质|电子|馆藏|档案|许可|授权|测试)?(?:条款原文|原页|记录|凭证)(?:[ #：:-]*[A-Za-z0-9_.-]+)?)", value):
                continue
            granted, denied = license_terms(value,usage)
            if granted and usage not in granted:
                conflicts.setdefault(usage,set())
            for scope in denied.keys() & relevant:
                conflicts.setdefault(scope,set()).update(denied[scope])
    for scope in relevant:
        if any(d.get(scope+"_ok") is False for d in (item,c,s)):
            conflicts.setdefault(scope,set())
    permit = item.get("independent_license",{})
    need(isinstance(permit,dict), "许可冲突，须核实独立许可凭证")
    scopes = permit.get("scopes",[])
    need(isinstance(scopes,list) and all(isinstance(k,str) for k in scopes), "许可冲突，须核实另授范围")
    if conflicts or usage in scopes:
        proof = permit.get("excerpt")
        required = conflicts.keys() | {usage}
        error = "许可冲突，须另核独立许可凭证 "+", ".join(sorted(required))
        need(present(proof) and hashlib.sha256(proof.encode()).hexdigest() == permit.get("proof_sha256")
             and not re.search(excluded,proof,re.I)
             and proof != s["license_evidence"] and permit.get("checked") is True
             and required.issubset(scopes)
             and permit.get("original_id") == s["original_id"] == item.get("original_id",s["original_id"])
             and permit.get("sha256") == item["sha256"]
             and present(permit.get("issuer")) and present(permit.get("reference"))
             and permit["reference"] not in (s["license_evidence"],item.get("license"))
             and permit["proof_sha256"] != item["sha256"], error)
        granted, denied = license_terms(proof,usage,excerpt=True)
        need(set(scopes) <= granted.keys() and not denied.keys() & relevant, error)
        # 各层禁令按操作合并，另授必须有同一对象完整覆盖，不能拼接不同授权。
        for scope, qualifiers in conflicts.items():
            need(any(qualifiers <= option for option in granted[scope]),
                 error + "，须明确覆盖" + "".join(sorted(qualifiers)))


def validate(s, item, is_map=False):
    c = item["credit"]
    need(item["category"] == ("historical_map" if is_map else "historical_photo"), "类别不符")
    need(all(present(c.get(k)) for k in ("time", "author", "name", "source")), "缺少拍摄年代、作者、题名或来源")
    need(all(present(s.get(k)) for k in ("place", "direction", "detail", "location_evidence",
         "date_evidence", "license_evidence", "original_id", "caption")), "缺少观察细节、方向或证据")
    need(not re.search("不详|不明|存疑|待定", s["place"]+s["direction"]), "地点或方向不明")
    need(s.get("verified_time") == c["time"] and (is_map or "出版" not in c["time"]), "拍摄年代与台账不一致")
    need(all(s.get(k) is True for k in ("video_ok", "crop_ok", "attribution_ok", "authentic")),
         "缺少视频、裁切、署名或真伪核验，单图许可不适用")
    rights(s, item)
    by = any(re.search(r"CC[- ]?BY", str(record.get(field,"")), re.I)
             for record in (item,c,s) for field in ("license","license_evidence","rights","restrictions"))
    if c.get("attribution") or c.get("attribution_on_image") or by:
        need(present(c.get("attribution")) and s.get("credit_mode") in ("image", "description"), "缺少署名方式")
    if by:
        need(present(s.get("modification")), "须按许可列明裁切和修改")
    if c.get("attribution_on_image") or s.get("credit_mode") == "image":
        need(c.get("attribution_on_image") is True and s.get("credit_box"), "必须保护图内署名")
    need(not re.search(r"[?？]|欢迎留言|评论区|请关注|点赞|投票|求证", s["caption"]+s["place"]+s["verified_time"]),
         "互动只写在 interaction")
    need(len(s["caption"]) <= 16 and s["move"] in MOVES, "图注过长或运镜错误")
    if is_map:
        need(present(s.get("reason")) and "古地图" in s["caption"], "标明古地图和插入理由")
    else:
        need(present(item.get("photo_id")) and item["photo_id"] == s["photo_id"], "缺少或错用原片编号")
        need(all(type(s["score"].get(k)) is int and 0 <= s["score"][k] <= 5 for k in SCORES), "按五项各打 0–5 分")
    for box in [s["subject"]] + ([s["credit_box"]] if "credit_box" in s else []):
        x, y, r, b = box
        need(0 <= x < r <= 1 and 0 <= y < b <= 1, "保护框错误")
    x, y = s["focus"]
    need(0 <= x <= 1 and 0 <= y <= 1, "焦点越界")
    if "end_focus" in s:
        x,y = s["end_focus"]
        need(s["move"] in ("reveal","pull") and 0 <= x <= 1 and 0 <= y <= 1
             and 0 < s["from_height"] < s["to_height"] <= 1
             and type(s["view_height"]) is int and 1 <= s["view_height"] <= 1130, "双焦点取景参数错误")


def years(s):
    t = s["verified_time"]
    y = list(map(int, re.findall(r"(?<!\d)(?:18|19|20)\d\d(?!\d)", t)))
    if not y or "或" in t or "不详" in t:
        return None
    return min(y), max(y) + (9 if len(y) == 1 and "年代" in t else 0)


def routes(photos):
    ranked = sorted(photos, key=lambda s: (-sum(s["score"].values()), s["photo_id"]))
    timed = [s for s in ranked if years(s) and present(s.get("landmark"))]
    # 维护合并后的右边界，避免把链式重叠拆成虚假的时间次序。
    landmarks = {}
    for shot in sorted(timed, key=years):
        lo, hi = years(shot)
        periods = landmarks.setdefault(shot["landmark"], [])
        if not periods or lo > periods[-1]["end"]:
            periods.append(dict(start=lo, end=hi, photos=[]))
        periods[-1]["end"] = max(hi, periods[-1]["end"])
        periods[-1]["photos"].append(shot)
    periods = max(landmarks.values(), key=len, default=[])
    chronological = [max(p["photos"], key=lambda s: sum(s["score"].values())) for p in periods]
    walk = sorted([s for s in ranked if type(s.get("station")) is int], key=lambda s: s["station"])
    life = [s for s in ranked if s["score"]["生活细节"] >= 3 and present(s.get("life"))]
    if len({s["station"] for s in walk}) < 2:
        walk = []
    report = {}
    for name, group, gap in zip(ROUTES, (chronological, walk, life),
                                ("缺少同一地标不重叠的拍摄时期", "缺少两个可定位的站点", "缺少两张清晰生活细节")):
        if len(group) < 2:
            report[name] = {"gap": gap}
            continue
        def point(s):
            if name == ROUTES[0]:
                return s["verified_time"] + " " + s["detail"]
            return s["place"] + " " + (s["life"] if name == ROUTES[2] else s["detail"])
        report[name] = dict(opening=point(group[0]), thread=[point(s) for s in group],
                            ids=[s["photo_id"] for s in group], weight=sum(sum(s["score"].values()) for s in group))
        if name == ROUTES[0]:
            report[name]["periods"] = [dict(start=p["start"], end=p["end"],
                ids=[s["photo_id"] for s in p["photos"]], order="先后不确定" if len(p["photos"])>1 else "单张")
                for p in periods]
            report[name]["thread"] = [point(s)+("（同组先后不确定）" if len(p["photos"])>1 else "")
                                      for s,p in zip(group,periods)]
    best = max(report, key=lambda k: report[k].get("weight", 0))
    return dict(routes=report, recommendation=best if "weight" in report[best] else None,
                rationale="优先可连成观察线且五项合计分最高的一组，缺证时仅看单张细节",
                ranking=[s["photo_id"] for s in ranked], fallback=ranked[0]["detail"])


def unique(photos):
    originals = {s["source_ref"].strip().casefold() for s in photos if s.get("source_ref")
                 and (s.get("source_ref_kind") == "original" or not s.get("original_id"))}
    for k in ("photo_id", "original_id", "sha256", "source_ref", "source_sha256"):
        ids = [s[k].strip().casefold() for s in photos if s.get(k)]
        if k == "source_ref":
            ids = [ref for ref in ids if ref in originals]
        need(len(set(ids)) == len(ids), "重复底片或裁切 " + k)


def timeline(shots):
    photos = [s for s in shots if not s.get("map")]
    n = len(photos)
    need(n, "缺少合格照片，停止制作")
    need(len(shots)-n <= 1 and not shots[0].get("map") and not shots[-1].get("map"), "古地图仅限中间一次")
    unique(photos)
    extra = sum(s.get("frames", 75) for s in shots if s.get("map"))
    target = n * 150 if n <= 8 else min(1470-extra, n * 180)
    pos = i = 0
    for j, s in enumerate(shots):
        if s.get("map"):
            duration = s.get("frames", 75)
            need(type(duration) is int and 60 <= duration <= 90, "古地图须 2–3 秒")
        else:
            duration = s.get("frames", round(target*(i+1)/n)-round(target*i/n))
            need(type(duration) is int and 120 <= duration <= 180, "每张 4–6 秒，请精简选图")
            i += 1
        transition = s.get("transition", "cut")
        need(transition in ("cut", "fade") and (j or transition == "cut"), "首帧直出真照")
        if s["move"] == "match":
            prev = shots[j-1]
            need(j and not s.get("map") and not prev.get("map") and present(s.get("match_evidence"))
                 and present(s.get("landmark")) and prev.get("landmark") == s["landmark"]
                 and prev["direction"] == s["direction"], "同位切换须核定相同地标及方向")
        s.update(start=pos, end=pos+duration)
        pos += duration
    need(pos <= 1800, "超过 60 秒，请精简选图")
    return pos


def identity(cfg):
    test = fixture(cfg)
    version = cfg.get("archival_version", "")
    need(re.fullmatch(r"v[1-9]\d*", version) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", cfg["slug"]), "版本或短名错误")
    need(test or (cfg["slug"].endswith("-archival") and cfg["slug"] == Path.cwd().name), "用独立的 -archival 短名，避免写入正片节点")
    return test, version


def build(cfg=None, files=None):
    cfg = cfg or config()
    files = files or {}
    def source(name):
        return files.get(name) or local(name)
    test, version = identity(cfg)
    a = read(source("archival.json"))
    shots = []
    alternates = []
    for index, row in enumerate(a["shots"] + a.get("alternates", [])):
        p = source(row["path"])
        need(local(row["path"]).parts[0] == "assets" and p.is_file(), "入选照片缺失 " + str(p))
        item = registered(p, name=row["path"], ledger=source("assets/manifest.json"))
        need(row.get("sha256",item["sha256"]) == item["sha256"], "短片入选文件摘要不符")
        validate(row, item, row.get("map", False))
        need(test or not (item.get("test_only") or row.get("test_only")), "合成测试素材不得用于生产")
        if index < len(a["shots"]):
            check_metadata(p)
            with Image.open(p) as image:
                need(not getattr(image,"is_animated",False), "只接受静态净图")
        # 封面用途只在本机合成前核对，改封面不改变视频缓存。
        row = {k:v for k,v in row.items() if k!="cover_ok"}
        selected = index < len(a["shots"])
        need(selected or not row.get("map"), "候选只接受老照片")
        # 台账许可写入计划时，保留原分镜约束供封面再次核对。
        if row.get("license"):
            row = dict(row, shot_license=row["license"])
        (shots if selected else alternates).append(dict(row, credit=item["credit"], source_ref=item.get("source_ref"),
              source_sha256=item.get("source_sha256"), source_ref_kind=item.get("source_ref_kind"),
              independent_license=item.get("independent_license"), license=item.get("license"), sha256=item["sha256"]))
    total = timeline(shots)
    photos = [s for s in shots if not s.get("map")]
    if alternates:
        unique(photos+alternates)
    proposal = routes(photos+alternates)
    need(present(a.get("city")) and present(a.get("thread")), "缺少城市或观察主线")
    design = read(source("design-tokens.json"))
    need(design["canvas"] == dict(width=1080, height=1920, fps=30), "画布不符")
    colors = design["colors"]
    if a.get("brick"):
        colors = dict(background="#254F60", subtitle="#F2F7F8", outline="#142D38")
    need(all(re.fullmatch("#[0-9A-Fa-f]{6}", colors[k]) for k in ("background", "subtitle", "outline")), "缺少本片配色")
    plan = dict(slug=cfg["slug"], version=version, test=test, city=a["city"], thread=a["thread"],
                shots=shots, proposal=proposal, total_frames=total, colors=colors, brand=cfg.get("brand", {}),
                music=cfg.get("bgm", []), interaction=a.get("interaction"))
    interaction(plan)
    return plan


def selection(plan):
    fields = ("photo_id", "original_id", "path", "sha256", "place", "verified_time", "map")
    return dict(city=plan["city"], shots=[{k:s.get(k) for k in fields} for s in plan["shots"]])


def selected(plan, files=None):
    if plan["test"]:
        return {}
    return approval("archival-selection", selection(plan), ("user",), files=files, project=plan)


def choose_music(plan, files=None, *, expected=None):
    """本机按优先级选曲，收到计划摘要时只核验已选曲目。"""
    candidates = plan["music"]
    if expected is not None:
        # 同一音频可对应不同路径、授权和起点，须按完整单曲计划匹配。
        match = next((t for t in candidates if key(dict(plan,music=[t])) == expected), None)
        need(match is not None, "节点输入与本机选择不符，请检查同步版本")
        candidates = [match]
    reasons = []
    for index, track in enumerate(candidates, 1):
        try:
            name = Path(track["file"])
            need(len(name.parts)==2 and name.parts[0]=="bgm" and str(name)==track["file"]
                 and name.suffix in (".mp3",".wav",".m4a",".flac"), "曲目路径错误")
            need(all(track.get(k) is True for k in ("instrumental","license_checked","no_content_id","commercial_video_ok"))
                 and present(track.get("evidence")) and not re.search(
                     r"受限|禁止|仅限|不得|非商用|不可商用|不允许|未授权|未核|EXCLUDE|NONCOMMERCIAL|BY[- ]?NC",
                     track["evidence"],re.I), "须有商用短视频授权、纯器乐、无 Content ID 和许可证据")
            if track.get("attribution_required") is not False or track.get("attribution"):
                need(present(track.get("attribution")), "缺少署名条件或署名文案")
            for field in ("license","rights","license_evidence"):
                if track.get(field):
                    grants, bans = license_terms(track[field],"video")
                    need(not bans and (not grants or "video" in grants), "配乐许可冲突")
            need(track.get("status","OK")=="OK" and not track.get("restrictions")
                 and all(track.get(k,True) is True for k in ("video_ok","commercial_ok","sync_ok","edit_ok"))
                 and not track.get("content_id"), "配乐存在用途限制或未核清条件")
            first, n = track.get("offset",0), plan["total_frames"]
            need(type(first) is int and first >= 0 and track.get("start",0)==0 and track.get("end",n)==n, "曲目区间错误")
            if files and str(name) in files:
                path = files[str(name)]
            elif name.is_symlink():
                from .remote import music_source
                path = music_source(name)
            else:
                path = local(name)
            need(path.is_file() and digest(path)==track["sha256"], "文件缺失或摘要不符")
            check_metadata(path)
            duration = subprocess.check_output([PROBE,"-v","error","-select_streams","a:0","-show_entries",
                         "stream=duration","-of","csv=p=0",path], text=True)
            need(float(duration)*30 >= first+n, "曲目不足长")
            plan["music"] = [track]
            return
        except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
            reasons.append(f"第{index}首 {error}")
    raise ValueError("没有合规且足长的纯器乐配乐，" + ("、".join(reasons) or "缺少 bgm 候选"))


def run(plan):
    from types import SimpleNamespace
    from . import remote
    from .archival_render import output, produce, verify_delivery
    from .archival_publish import publish, prepare_copy
    prepare_copy(plan)
    base = output(plan)
    if not (base/"delivery.json").exists():
        if env(["REMOTE_COMPUTE_SSH"])["REMOTE_COMPUTE_SSH"]:
            def node(action,*items):
                remote.main(SimpleNamespace(action=action,items=list(items),preflight=True,archival_input=key(plan)))
            names = ["scenic.json","archival.json","design-tokens.json","assets/manifest.json",
                     *(s["path"] for s in plan["shots"]),plan["music"][0]["file"]]
            if plan["test"]:
                # 几何测试图和合成信号在节点预置，禁止推送测试替身。
                names = ["scenic.json"]
            else:
                names.extend(("reviews/archival-selection-user.md","reviews/archival-selection-user.json"))
            node("push",*names)
            node("run","archival","batch")
            node("pull",str(base/"delivery.json"))
        else:
            produce(plan, SimpleNamespace(action="batch"))
    delivery = read(local(base/"delivery.json"))
    need(delivery["signature"]==key(plan), "本版输入有变，请递增版本")
    paths = [f["path"] for f in delivery["files"]]
    need(all(local(p).is_relative_to(base) for p in paths), "交付文件越界")
    missing = [p for p in paths if not Path(p).exists()]
    if missing and env(["REMOTE_COMPUTE_SSH"])["REMOTE_COMPUTE_SSH"]:
        remote.main(SimpleNamespace(action="pull",items=missing))
    verify_delivery(plan)
    current = build()
    choose_music(current,expected=key(plan))
    need(current==plan, "制作期间本机输入已变化，请重新核对")
    publish(plan, "cover", write_draft=True)


def main(args):
    if args.action == "import":
        rows = inventory(args.legacy)
        target = local("research/archival-" + key(rows)[:16] + ".json")
        if target.exists():
            need(read(target) == rows, "导入记录已手改")
        else:
            save(target, rows)
        print(target, len(rows), "条线索，全部待核")
        return
    plan = build()
    if args.action == "plan":
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    elif read(local("archival.json")).get("alternates"):
        raise ValueError("选向后只保留入选镜头，备选表留本机策划记录")
    elif args.action == "selection":
        from PIL import ImageDraw, ImageOps
        from .common import font
        signature = key([plan["slug"],"archival-selection",selection(plan)])
        board = Image.new("RGB",(1200,480*((len(plan["shots"])+1)//2)), "#254F60")
        draw = ImageDraw.Draw(board)
        face = font("NotoSansSC-Bold.otf",24)
        for i,s in enumerate(plan["shots"]):
            path = local(s["path"])
            with Image.open(path) as im:
                thumb = ImageOps.contain(im.convert("RGB"),(574,400))
            need(digest(path)==s["sha256"], "选片期间净图已变化")
            x,y = 300+600*(i%2), 210+480*(i//2)
            board.paste(thumb,(x-thumb.width//2,y-thumb.height//2))
            label = f'{i+1}　{s["place"]} · {s["verified_time"]}'
            need(face.getlength(label)<590, "地点或年代过长")
            draw.text((x,y+232),label,font=face,anchor="mm")
            print(path, label)
        target = local("research/selection-"+signature+".png")
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            with Image.open(target) as prior:
                need(prior.size==board.size and prior.mode=="RGB" and prior.tobytes()==board.tobytes(), "选片拼图已变动")
        else:
            with target.open("xb") as stream:
                board.save(stream,format="PNG")
        print(target,"archival-selection",signature)
    else:
        selected(plan)
        if args.action != "cover":
            expected = os.getenv("SCENIC_ARCHIVAL_INPUT")
            choose_music(plan,expected=expected)
            need(expected is None or expected==key(plan), "节点输入与本机选择不符，请检查同步版本")
        if args.action == "run":
            run(plan)
        elif args.action in ("cover", "publish", "final"):
            from .archival_publish import publish
            publish(plan, args.action, args.project_copy)
        else:
            from .archival_render import produce
            produce(plan, args)


def interaction(plan):
    q = plan["interaction"]
    if q is None:
        return "", ""
    item = next((s for s in plan["shots"] if s.get("photo_id") == q.get("photo_id") and not s.get("map")), None)
    text = q["text"]
    need(item and present(q.get("detail")) and q["detail"] in item["detail"] and q["detail"] in text, "问题须对应可见细节")
    need(q["where"] in ("screen", "channels", "xhs", "channels_pin", "xhs_pin") and present(text)
         and re.fullmatch(r"[^?？。！!]+[？?]", text) and not re.search(
             r"真假|对错|哪年|何年|哪座|哪儿拍|哪一年|哪一座|何时|哪个朝代|年代|哪代|谁拍|考证|史实|判定|裁定|投票|求证|纠错|到底|几几年|是不是|还是|点赞|关注|转发|留言", text),
         "只留一处生活观察，不让观众裁定史实")
    need(q["where"] != "screen" or len(text) <= 16, "画面问题过长")
    return q["where"], text
