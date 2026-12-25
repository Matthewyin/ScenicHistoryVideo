"""古建新片共用的分期建筑卡、句镜合同和离线提示。"""
import json
import math
import re
from .archfacts import check_words, layout, match_model, quantities
from .common import SCRIPTS, config, digest, fixture, key, local, need, read

TEMPLATE = SCRIPTS/"engine/archmodel.py"
GRADES = {"A":{"单体实测","修缮记录","考古报告"}, "B":{"同期影像","同期图纸"},
          "C":{"制度","例屋","同类推算"}, "D":{"视觉补配"}}
BOOKS = {"history":"中国建筑史", "song":"营造法式", "song-notes":"〈营造法式〉注释",
         "qing":"工程做法则例", "qing-examples":"清式营造则例与营造算例"}
LAYERS = ["tiles","beams","brackets","columns"]
ORDER = LAYERS + LAYERS[::-1]
FOREIGN = {"宋":["清式斗科","斗口","出踩","举架"],"清":["宋式铺作","材分","举折","真昂"],
           "塔":["木构斗栱","木柱梁架"],"其他":[]}


def text(s):
    return isinstance(s,str) and s.strip() and not re.search("待核|待查|占位|待填|未知|TODO|[\r\n]",s,re.I)


def positive(x):
    return type(x) in (int,float) and math.isfinite(x) and x>0


def scale_check(card,shot=None):
    measured = card["scale"]=="实测"
    need(not measured or card["unit"] in ("米","m"),"实测场景仅接受已换算的米制参数")
    if shot is not None and "map_transition" in shot:
        need(measured and card.get("model") and
             all(card["facts"][p["fact"]]["grade"]=="A" for p in card["model"].values()),
             "精确叠图仅允许米制实测单体，比例或推算须独立示意")


def model_check(card,others=None):
    scale_check(card)
    if others is None:
        others = card["facts"].values()
    model = card.get("model",{})
    if not model:
        return
    for group,part in model.items():
        f = card["facts"][part["fact"]]
        need((f["verified"] is True and f["edition"]=="底本") or f["grade"]=="D","建模数字缺可读底本")
        need(f["grade"]!="D" or group=="base" and card["scale"]=="比例","不能用补配确定屋顶、开间或构件数量")
        if group=="tiles":
            need(part["style"] in card["structure"],"屋顶与单体形制不符")
        need(f["component"]==group and f["parameters"]==key({k:v for k,v in part.items() if k!="fact"}),
             "构件参数与考证记录不一致")
        if card["scale"]=="实测":
            need(f.get("unit","米") in ("米","m") and part.get("unit","米") in ("米","m"),
                 "构件实测参数也须使用米")
            raw_units = {unit for _,_,_,_,unit,_ in quantities(f["claim"],f) if unit in ("尺","丈","寸","厘米","毫米","千米")}
            if raw_units:
                need(f.get("source_unit") in raw_units,"实测原始单位与场景不一致，须留换算依据")
            if f.get("source_unit","米") not in ("米","m"):
                conversion = f.get("conversion",{})
                need(positive(conversion.get("metres_per_unit")) and text(conversion.get("basis"))
                     and text(conversion.get("rounding")),"缺原始尺制换算依据或取整规则")
        match_model(card,group,part,others)
        need(card["scale"]!="实测" or f["grade"]=="A","不能将例屋或视觉补配标为实测")
    if card["system"]=="塔":
        need(set(model)=={"base","body","spire"},"白塔须按塔基、塔身、塔刹独立建模")
        for part in model.values():
            profile = part["profile"]
            need(len(profile)>=2 and profile[0][1]==0 and all(positive(r) for r,h in profile)
                 and all(a[1]<b[1] for a,b in zip(profile,profile[1:])) and
                 all(positive(r) and 0<h<profile[-1][1] for r,h in part.get("bands",[])),"塔身轮廓越界")
        return
    need({"base","columns","beams","tiles"}<=set(model)<={"base","columns","beams","tiles","windows","brackets"},
         "缺木构证据，改用实景或缩小示意范围")
    w,d,h = model["columns"]["size"]
    r = model["columns"]["radius"]
    bays,deep = model["columns"]["bays"]
    need(all(positive(v) for v in (w,d,h,r,model["beams"]["height"],model["base"]["height"],model["base"]["margin"]))
         and all(type(i) is int and 1<=i<=64 for i in (bays,deep)) and 2*r<min(w/bays,d/deep),"柱梁或台基尺寸异常")
    if "brackets" in model:
        b = model["brackets"]
        need(positive(b["height"]) and 0<b["span"]<min(w/bays,d/deep),"斗栱尺度或间距异常")
    if "windows" in model:
        rows,cols,face = model["windows"]["grid"]
        need(all(type(i) is int and 1<=i<=64 for i in (rows,cols)) and face in (-1,1)
             and model["windows"]["openings"]==rows*cols,"箭窗层列、朝向或总数错误")
    roof = model["tiles"]
    style,method,steps = roof["style"],roof["method"],roof["steps"]
    need(style in ("庑殿","歇山","攒尖","悬山","硬山") and positive(roof["overhang"]) and
         0<=roof["corner"]<h and (style not in ("悬山","硬山") or roof["corner"]==0),"屋面形制或出檐冲突")
    need((style!="攒尖" or w==d) and (style not in ("庑殿","歇山") or w>d) and
         (0<roof.get("break",0)<len(steps) if style=="歇山" else "break" not in roof),"收山或平面形制错误")
    need(method=="侧样" or (card["system"],method) in (("宋","举折"),("清","举架")),"宋清举法混用")
    need(1<=len(steps)<=16 and all(positive(v) for v in steps) and
         (method!="举折" or positive(roof.get("rise"))),"屋面步架或总举高异常")
    from .archmodel import levels
    z = levels(roof,d/2+roof["overhang"])
    need(all(b>a for a,b in zip(z,z[1:])) and
         ("purlin" not in model["beams"] or 0<1.7*model["beams"]["purlin"]<z[1]),"檩位超界或屋面反坡")



def cards(cfg, originals=False):
    table = cfg["architecture"]
    test = fixture(cfg)
    need(cfg.get("director") is True and isinstance(table,dict) and table,"古建正片须有分期建筑卡与逐句分镜")
    seen = set()
    for ident,c in table.items():
        need(re.fullmatch(r"[\w-]+",ident) and (test or not c.get("test_only")),"测试卡不能进入制作")
        need(all(text(c[k]) for k in ("name","period","structure","unit")) and c["system"] in FOREIGN and
             c["scale"] in ("实测","比例","推算","不详") and c["exclude"] and all(map(text,c["exclude"])),"建筑身份或尺度不完整")
        lo,hi = c["years"]
        need(type(lo) is type(hi) is int and lo<=hi and (c["system"]!="宋" or 960<=lo<=hi<=1279)
             and (c["system"]!="清" or 1636<=lo<=hi<=1912),"目标时期与制度不符，后修和遗存另列")
        facts = c["facts"]
        need(facts and not seen.intersection(facts),"跨单体或分期共用了事实号")
        seen.update(facts)
        for fid,f in facts.items():
            need(f.get("building",ident)==ident and f.get("period",c["period"])==c["period"],
                 "异单体或异期证据请另建卡")
            need(re.fullmatch("[A-Za-z]+[-_]?\\d+",fid) and all(text(f[k]) for k in ("detail","claim","source","locator"))
                 and f["kind"] in GRADES[f["grade"]],"证据等级、出处或事实号错误")
            need(f["edition"] in ("底本","试读","转引","OCR","补配") and type(f["verified"]) is bool
                 and (not f["verified"] or f["edition"]=="底本" and f["grade"]!="D"),"转引、试读、OCR 或补配不能充作底本")
            need(f["grade"] not in ("A","B") or not re.search("例屋|营造法式|工程做法|营造算例|清式营造则例",f["source"]),
                 "例屋和制度不能冒充单体证据")
            if f["grade"]=="D":
                need(f["edition"]=="补配" and not f["verified"],"补配不可核实")
            if f["kind"] in ("制度","例屋"):
                need(f.get("book") in BOOKS and f["book"].split("-")[0]=={"清":"qing","宋":"song"}.get(c["system"]),
                     "制度或例屋跨代套用")
            if "book" in f:
                need(f["book"] in BOOKS,"专题编号不存在")
                need(f["grade"]=="C","术书和史著不得当作该单体实测或同期图纸")
            if f["verified"] and not test:
                need(re.fullmatch("[0-9a-f]{64}",f.get("sha256","")) and text(f.get("excerpt")),"缺底本摘要或原件定位摘记")
                if originals:
                    path = local(read(local("research/architecture-sources.json"))[fid])
                    need(path.parts[0]=="research" and path.suffix.lower() in (".txt",".md",".png",".jpg",".pdf")
                         and digest(path)==f["sha256"],"底本缺失或已换版")
                    if path.suffix.lower() in (".txt",".md"):
                        need(f["excerpt"] in path.read_text(),"摘录不在可读底本中")
                    elif path.suffix.lower()==".pdf":
                        with path.open("rb") as source:
                            need(source.read(5)==b"%PDF-" and f.get("page_checked") is True,"须回看指定底本页")
                    else:
                        from PIL import Image
                        with Image.open(path) as im:
                            im.verify()
                        need(f.get("page_checked") is True,"须目检原图或扫描页")
            if f["grade"]=="C":
                need(text(f.get("inference")) and "实测" not in f["claim"],"推算须说明适用条件，不能作实测")
        for fid in ([c["built"]] if c["built"] is not None else [])+c["repairs"]+c["surviving"]:
            need(facts[fid]["verified"] and facts[fid]["grade"] in ("A","B"),"始建、重修或现存构件缺单体证据")
    for c in table.values():
        # 同一物件的同期资料可能来自多张卡，禁止用拆卡回避实测冲突。
        related = [f for peer in table.values()
                   if peer.get("object_id",peer["name"])==c.get("object_id",c["name"])
                   and peer["years"][0]<=c["years"][1] and c["years"][0]<=peer["years"][1]
                   for f in peer["facts"].values()]
        model_check(c,related)
    for shot in cfg.get("sandbox",{}).get("shots",{}).values():
        if "map_transition" in shot and ("building" in shot or shot.get("custom")=="architecture" or "card_hash" in shot):
            need(shot.get("building") in table and shot.get("custom")=="architecture","精确叠图缺建筑卡或建模入口")
            scale_check(table[shot["building"]],shot)
    return table


def scene(cfg,s):
    need(s.get("building") in cfg["architecture"],"缺少对应单体建筑卡")
    c = cfg["architecture"][s["building"]]
    scale_check(c,s)
    if "map_transition" in s:
        from .pathcheck import registration
        start,end = s["map_transition"]
        ground = cfg["sandbox"].get("ground")
        need(ground and ground.get("holdout") and positive(s.get("map_scale")) and
             1<=start<end<=s["frames"],"实测叠图缺独立控制点、比例或有效帧区间")
        registration(ground)
    need(c.get("model") and s.get("custom")=="architecture" and s["card_hash"]==key(c) and
         s["period"]==c["period"] and c["years"][0]<=s["year"]<=c["years"][1] and
         s["lod"] in ("远","中","近") and s.get("quality") in ("standard","fine","preview"),"沙盘与本期建筑卡不符")
    need(set(s["evidence"])=={part["fact"] for part in c["model"].values()} and
         not s.get("phases") and not any(p["id"] in c["model"] for p in cfg["sandbox"]["parts"]),
         "三维依据不符或存在冲突的拆装")
    need(s.get("inspect") and all(name in c["model"] and 1<=a<=b<=s["frames"]
         for name,a,b,*_ in s["inspect"]),"缺少可见构件或探针帧越界")
    if "explode" in s:
        steps = s["explode"]
        need(set(LAYERS)<=set(c["model"]) and s["lod"]=="近" and positive(s["gap"]) and
             len(steps)==8 and all(type(f) is int for pair in steps for f in pair)
             and all(1<=a<b<=s["frames"] for a,b in steps) and
             all(a[1]<=b[0] for a,b in zip(steps,steps[1:])),"拆装层次、景别或帧序异常")
        need(all(any(name==part and a<=steps[i][int(i<4)]<=b for name,a,b,*_ in s["inspect"])
                 for i,part in enumerate(ORDER)),"拆开和复位前须逐层设探针")
        need(all(c["facts"][c["model"][name]["fact"]]["grade"]!="D" for name in LAYERS),"不能拆解无依据的补配层")


def cue(cfg,row):
    from .director import check_history
    h = row["history"]
    check_history(h,row["facts"])
    if "arch" not in h:
        need(row["type"] not in ("结构","原貌") and (row["type"]!="事件" or text(h.get("no_building"))),
             "古建镜头缺建筑依据，纯人物事件须说明没有建筑")
        return
    a = h["arch"]
    c = cfg["architecture"][a["id"]]
    f = c["facts"][a["fact"]]
    need(a["hash"]==key(c) and h["period"]==c["period"] and h["structure"]==c["structure"] and
         a["fact"] in row["facts"] and f["grade"]!="D" and f["edition"]!="OCR","句镜时期、形制或事实依据不符")
    need(text(a["action"]) and row["text"].startswith(a["action"]) and f["detail"] in row["direct"] and
         text(a["plain"]) and a["plain"] in row["text"],"以动作起句并绑定可见细节和通俗解释")
    if f["grade"]=="C" or not f["verified"]:
        need(re.search("推测|可能|推算|据转述|试读",row["text"]),"缺少推测或转述限定")
    check_words(f,row["text"])
    need(not any(t in row["text"]+row["direct"] for t in c["exclude"]+FOREIGN[c["system"]]),"口播或分镜含禁入细节")
    return c,f


def prompt(cfg,row,mode):
    need(row["type"]=="事件" and mode in ("t2i","i2v"),"只为历史事件生成提示")
    result = cue(cfg,row)
    h = row["history"]
    if not result:
        return "，".join(["竖幅绢本人物行动，画内不得出现建筑",h["period"],h["direction"],h["costume"],
                          h["objects"],row["direct"]])+("，沿用本镜核准首图" if mode=="i2v" else "")
    c,f = result
    a = h["arch"]
    positive_text = "，".join([c["name"],h["period"],h["direction"],h["structure"],f["detail"],
                             h["costume"],h["objects"],row["direct"]])
    if f["verified"] and f["grade"] in ("A","B"):
        if visible := layout(f):
            check_words(f,re.sub(r"[0-9.]+(?:秒|帧)","",row["direct"]))
            positive_text += "，按已核布局表现"+visible
    banned = list(dict.fromkeys(c["exclude"]+FOREIGN[c["system"]]+["异代构件","现代广告","无据添建"]))
    need(not any(t in positive_text for t in banned),"生成要求含异代细节")
    lead = "绘制竖幅绢本首图" if mode=="t2i" else "沿用本镜核准首图，保持构件数量、位置与朝向，动作从"+a["action"]+"开始"
    return f"{lead}。{positive_text}。仅作历史示意。禁入{'、'.join(banned)}。"


def flow_check(cfg,jobs):
    rows = {r["id"]:r for r in read(local("tts/manifest.json"))["direction"]}
    for job in jobs:
        row = rows[job["shot"]]
        expected = prompt(cfg,row,job["mode"])
        need(row["history"]==job["history"] and job["prompt"]==expected,
             "提示或史证与锁轴镜头不符")


def main(args):
    cfg = config()
    table = cards(cfg, originals=True)
    if args.action=="setup":
        p = local("custom.py")
        if not p.exists():
            with p.open("xb") as out:
                out.write(TEMPLATE.read_bytes())
        need(digest(p)==digest(TEMPLATE),"已存在不同的专属脚本，保留原件并在独立新片组装")
    if args.action=="prompts":
        for row in read(local("tts/manifest.json"))["direction"]:
            if row["type"]=="事件":
                print(json.dumps(dict(shot=row["id"],**{mode:prompt(cfg,row,mode) for mode in ("t2i","i2v")}),ensure_ascii=False))
    else:
        for name,c in table.items():
            print(name,c["name"],c["period"],key(c))
            topics = {"history"} | {f["book"] for f in c["facts"].values() if f.get("book") in BOOKS}
            if c["system"] in ("宋","清"):
                topics.update(("song","song-notes") if c["system"]=="宋" else ("qing","qing-examples"))
            print("可选 chinese-architecture 的专题文件；缺少专题时按书名查阅获准使用的原件。")
            print("按问题联读", "、".join(BOOKS[k]+"（"+k+".md）" for k in sorted(topics)))
            for fid,f in c["facts"].items():
                if f["grade"]!="D" and f["edition"]!="OCR":
                    print(fid,f["detail"],f["claim"],f.get("function","作用未证，限讲可见部分"),f["grade"])


def old_photo(row,item,detail):
    need(item["category"]=="historical_photo" and item.get("photo_id") and
         row["photo_id"]==item["photo_id"] and row.get("authentic") is True and
         row.get("subject_kind") in ("建筑","相关空间") and row.get("people_primary") is False and
         not any(r.get(k) for r in (row,item) for k in ("generated","flow_identity","ai_generated","restored","people_primary"))
         and not re.search(r"AI生成|生成式|人工智能生成|合成图|人物肖像|合影为主|AI.generated",str(item.get("credit")),re.I),
         "须为建筑或相关空间主导的真老照")
    x,y,r,b = row["subject"]
    l,t,right,bottom = row["detail_box"]
    need(text(detail) and detail in row["detail"] and text(row.get("recognition")) and
         0<=x<=l<right<=r<=1 and 0<=y<=t<bottom<=b<=1,"辨认依据或构件保护框无效")
    return x,y,r,b


def archival_check(cfg,files=None):
    from .archival import build
    from .archival_render import view
    from PIL import Image
    files = files or {}
    plan = build(cfg,files)
    ledger = read(files.get("assets/manifest.json") or local("assets/manifest.json"))
    catalog = {a["path"]:a for a in ledger["assets"]}
    for s in read(files.get("archival.json") or local("archival.json")).get("alternates",[]):
        old_photo(s,catalog[s["path"]],s["component"])
    for s in plan["shots"]:
        if s.get("map"):
            continue
        old_photo(s,catalog[s["path"]],s["component"])
        x,y,r,b = s["detail_box"]
        need(any(x<=a<=r and y<=c<=b for a,c in [s["focus"],s.get("end_focus",s["focus"])]),
             "镜头焦点没有落在辨认构件上")
        n = s["end"]-s["start"]
        with Image.open(files.get(s["path"]) or local(s["path"])) as im:
            for i in range(n):
                (w,h),(u,v,j,k) = view(s,im,i/(n-1))
                need(u<=x<r<=j+1e-9 and v<=y<b<=k+1e-9 and min(w*(r-x)/(j-u),h*(b-y)/(k-v))>=9,
                     "运镜遮断构件或缩至手机不可辨")


def photo_frame(s,f):
    from PIL import Image
    from .assets import registered
    from .render import smooth
    item = registered(local(s["file"]))
    row = s["observation"]
    x,y,r,b = old_photo(row,item,f["detail"])
    with Image.open(local(s["file"])) as im:
        w,h = im.size
    height = (1076 if s.get("caption") else 1130)-(114 if "years" in s else 0)
    n = s["end"]-s["start"]
    for i in range(n):
        u = smooth(i/max(1,n-1))
        def lerp(a,b):
            return a*(1-u)+b*u
        z = lerp(*s.get("zoom",[1,1]))
        scale = max(1008/w,height/h)*z
        focus = s.get("focus",[[.5,.5],[.5,.5]])
        for length,limit,lo,hi,point in zip((w,h),(1008,height),(x,y),(r,b),zip(*focus)):
            offset = max(0,min(length-limit/scale,length*lerp(*point)-limit/scale/2))
            need(offset<=lo*length and hi*length<=offset+limit/scale+1e-8,"正片运镜裁掉老照主体或细节")
        a,c,d,e = row["detail_box"]
        need(min((d-a)*w,(e-c)*h)*scale>=9,"正片构件过小")


def bind(cfg,tts):
    shots = [s for s in cfg["shots"] if "insert_frames" not in s]
    rows = tts["direction"]
    need(len(rows)==len(shots),"建筑分镜数与锁轴不符")
    seen = {}
    for i,(s,row) in enumerate(zip(shots,rows)):
        result = cue(cfg,row)
        if not result:
            continue
        c,f = result
        need(s["id"]==row["id"] and s["history"]==row["history"],"本版与已审建筑句镜不符")
        end = rows[i+1]["start"] if i+1<len(rows) else round(tts["total_duration"]*30)
        if row["type"]=="原貌":
            need(f["grade"]=="B" and f["kind"]=="同期影像" and f.get("photo_id")==s["observation"]["photo_id"],
                 "辨认事实与底片号不符")
            photo_frame(dict(s,start=row["start"],end=end),f)
        if row["type"]!="结构":
            continue
        if c["scale"]!="实测":
            need(not ("map_transition" in s or s.get("ruler") or re.search("精确叠|实测|比例尺",s.get("caption",""))),
                 "非实测模型禁止精确叠图或标尺")
        need("示意" in s.get("caption","") and (f["grade"]!="C" or "推" in s["caption"]),"结构镜须注明示意或推算")
        seq = s["sequence"]
        spec = cfg["sandbox"]["shots"][seq]
        scene(cfg,spec)
        need(spec["building"]==row["history"]["arch"]["id"] and f["component"] in c["model"]
             and c["model"][f["component"]]["fact"]==row["history"]["arch"]["fact"],"说到的构件不在本镜或来源不符")
        if "explode" not in spec:
            local_frame = 1 if spec["frames"]==1 else s.get("sequence_offset",0)+row["word"]-row["start"]+1
            need(any(name==f["component"] and start<=local_frame<=stop for name,start,stop,*_ in spec["inspect"]),
                 "动作词点缺对应构件探针")
        if "explode" in spec:
            pos = seen.get(seq,0)
            a = row["history"]["arch"]
            offset = s.get("sequence_offset",0)
            need(pos<8 and f["component"]==ORDER[pos] and a["phase"]==("拆" if pos<4 else "复位")
                 and spec["explode"][pos][0]==offset+row["word"]-row["start"]+1 and
                 spec["explode"][pos][1]<=offset+end-row["start"],"拆装顺序或动作词点错位")
            seen[seq] = pos+1
            if pos==7:
                need(offset+end-row["start"]==spec["frames"],"复位后序列截断")
    need(all(n==8 for n in seen.values()),"拆装没有完整复位")


def actual(cfg,mf):
    from .proof import validate
    for chunk in mf["chunks"]:
        if not chunk.get("actual"):
            continue
        validate(chunk)
        data = read(local(chunk["actual"]["path"]))
        for s in read(local(chunk["spec"]))["shots"]:
            row = s.get("cue",{})
            if "arch" not in row.get("history",{}):
                continue
            cue(cfg,row)
            if row["type"]=="结构":
                spec = cfg["sandbox"]["shots"][s["sequence"]]
                scene(cfg,spec)
                need(spec["building"]==row["history"]["arch"]["id"],"缓存序列与单体不符")
            matches = [r for r in data["frames"] if r["id"]==s["id"]]
            need(any(r["frame"]==row["word"] for r in matches) and
                 all(r["cue"]==row and r["source"]==s.get("file",s.get("sequence",s.get("map"))) for r in matches),
                 "实帧缺少建筑动作点或图片、序列、事实号与冻结稿不符")


def preflight(cfg,args):
    stage = args.stage
    if "archival_version" in cfg:
        need(stage not in ("director","plan","voice","sandbox","render","master","flow"),"不能用短片配置绕过古建正片核验")
        if stage=="archival" and args.action!="import":
            archival_check(cfg)
        return
    if stage not in ("director","voice","plan","sandbox","render","master","flow","remote"):
        return
    if stage=="flow" and args.action in ("recover","revoke"):
        return
    if stage=="remote" and args.action!="push":
        if args.action=="run" and args.items and args.items[0] in ("sandbox","plan","render","master"):
            cards(cfg)
        return
    cards(cfg,originals=stage in ("voice","director","remote","flow"))
    if (stage=="director" and args.action=="mark") or stage=="voice":
        script = read(local("tts/tts_script.json" if stage=="director" else "tts/directed.json"))
        rows = read(local(args.rows)) if stage=="director" else script["direction"]
        for row in rows:
            result = cue(cfg,row)
            if result and script.get("readings"):
                from .voice import spoken
                f = result[1]
                reading = spoken(row["text"],script["readings"])
                need(quantities(reading,f)==quantities(row["text"],f),"读音替换改变了已核口播量值")
    if stage in ("sandbox","plan","render","master"):
        for sid,s in cfg.get("sandbox",{}).get("shots",{}).items():
            if s.get("custom")=="architecture" or "building" in s or "card_hash" in s:
                scene(cfg,s)
                need(digest(local("custom.py"))==digest(TEMPLATE),"古建沙盘脚本与部署版不同")
        if stage!="sandbox" or not fixture(cfg):
            bind(cfg,read(local("tts/manifest.json")))
    if stage=="director" and args.action=="forecast":
        for card in cfg["architecture"].values():
            for fid,f in card["facts"].items():
                if f["grade"] not in ("A","B") or not f["verified"]:
                    continue
                print("选向素材",card["name"],card["period"],fid,f["detail"],f["claim"])
                if text(f.get("function")):
                    print("设计问题",f["detail"]+"怎样派上用场？",f["function"])
                if text(f.get("story")):
                    print("故事线索",f["story"])
    if stage=="sandbox" and args.mode=="batch" and not fixture(cfg):
        probes(cfg,"qc",args.shot)
    if stage in ("plan","render","master"):
        probes(cfg,"plan")
    if stage in ("render","master"):
        actual(cfg,read("render-manifest.json"))


def probes(cfg,mode,sid=None):
    path = "render/gongbi_assets/"+("qc/" if mode=="qc" else "")+"manifest.json"
    for name,s in cfg.get("sandbox",{}).get("shots",{}).items():
        if (sid and name!=sid) or s.get("custom")!="architecture":
            continue
        if mode=="plan" and name not in {r.get("sequence") for r in cfg["shots"]}:
            continue
        scene(cfg,s)
        item = read(local(path))[name]
        from .sandbox import scene_signature
        need(item["signature"]==scene_signature(cfg["sandbox"],name,item["blender"]),
             "三维缓存与已核建筑、比例或底图不符")
        if mode!="qc":
            need(set(item["hashes"])==set(map(str,range(1,s["frames"]+1))),"缓存帧数与建筑序列不符")
        record = item["probes"]
        need(digest(local(record["path"]))==record["sha256"],"建筑探针清单被替换")
        rows = read(local(record["path"]))
        need([p["frame"] for p in rows]==sorted(map(int,item["hashes"])),"建筑探针漏帧")
        for p in rows:
            n = p["frame"]
            required = {part for part,a,b,*_ in s["inspect"] if a<=n<=b}
            need(p["shot"]==name and p["png"]==item["hashes"][str(n)] and set(p["details"])==required and
                 all(d["front"]==part and d["inside"] and d["phone_px"]>=3 and d["depth_gap"]<.5
                     for part,d in p["details"].items()),"构件未命中、不可辨或探针与渲染不符")
            for part,*_ in s.get("cuts",[]):
                count,gaps,ok = p["sections"][part]
                need(count>0 and gaps==0 and ok,"剖切开口或法线异常")
