"""从策划句到实拍帧的分镜合同。"""
import re
from pathlib import Path
from .common import config, digest, key, local, need, read, save

KINDS={"定位":["map"],"事件":["video","photo"],"原貌":["photo"],"结构":["sequence"],"现状":["video","photo"],"漫步":["map","video","photo"]}
TIPS={"定位":"标年份与范围","事件":"gflow 绢本动作示意","原貌":"核馆藏底片","结构":"按词点切换三维景别","现状":"授权视频优先，照片补缺","漫步":"OSM 对照沿途实景"}
TAG=re.compile(r"【画面 ([\w-]+) (\w+) ([^【】\n]+)】")
BODY=re.compile(r"(?ms)^## 口播正文[^\n]*\n(.*?)^## 编导自检附录")


def classify(text):
    for k,p in (("漫步","地铁口|步行|沿着|漫步|步道"),("原貌","老照|旧影|档案照|原貌"),
                ("事件","康熙|于谦|战役|攻打|亲征|凯旋|击毙|联军|设伏|出征"),
                ("结构","建成|拆|结构|瓮城|城防|闸楼|架桥|演变|券洞|东拐|穿城|北行"),
                ("定位","位于|方位|古图|舆图|旧址|坐落|选址|北迁")):
        if re.search(p,text):
            return k
    return "现状"


def propose(text):
    rows=[]
    for s in re.split(r"(?<=[。！？；])|(?<=[，：])(?=再|只在|须先|进瓮|箭楼|城楼|东拐|北行|随后|接着)",text):
        if s.strip():
            k=classify(s)
            rows.append(dict(id=f"V{len(rows)+1:03}",text=s,type=k,direct=TIPS[k],facts=[]))
    return rows


def offset_body(text):
    m=BODY.search(text)
    need(m and "首屏" in text[:m.start()],"缺少首屏或正文结构")
    skip=re.compile(r"(?m)^###.*$|^---.*$|【[^】]*】|\[.*?\]|（加视频）|\s+")
    i=m.start(1)
    pos=[]
    while i<m.end(1):
        hit=skip.match(text,i)
        if hit:
            i=hit.end()
        else:
            pos.append(i)
            i+=1
    return pos


def mark(text,rows):
    pos=offset_body(text)
    need("【画面 " not in text and "".join(text[i] for i in pos)=="".join(r["text"] for r in rows),"分镜与原文不符")
    patches=[]
    for r in rows:
        token=f'【画面 {r["id"]} {r["type"]} {r["direct"]}】'
        need(r["type"] in KINDS and r["text"] and r["facts"] and TAG.fullmatch(token),"画面缺少事实或导演标记")
        patches.append((pos[0],token))
        pos=pos[len(r["text"]):]
    for i,tag in reversed(patches):
        text=text[:i]+tag+text[i:]
    return text


def freeze(script):
    p=local(script["source_script"])
    text=p.read_text()
    rows=script["direction"]
    clean=TAG.sub("",text)
    need(digest(p)==script["source_sha256"] and mark(clean,rows)==text,"画面位置或正文已变")
    need(len(set(r["id"] for r in rows))==len(rows),"画面编号重复")
    for seg in script["segments"]:
        for value in [seg["display_text"],seg.get("tts_text",""),*seg.get("subtitle_lines",[])]:
            need(not re.search(r"[【】\[\]]|（加视频）",value),"导演标记泄漏")
    need("".join(r["text"] for r in rows)=="".join(s["display_text"] for s in script["segments"]),"配音稿未逐字对齐")


def timeline(rows,segs,readings):
    from .voice import spoken,normalize_zh_for_cmp as norm
    result=[]
    idx=0
    for seg in segs:
        raw=seg["text"]
        items=read(local("tts/"+seg["check"]))["items"]
        times={}
        seq=""
        last=0
        for item in items:
            a,b=item["start_time"],item["end_time"]
            need(last<=a<=b<=seg["duration"]+.1,"词点越界")
            last=b
            times[len(seq)]=a
            seq+=norm(item["text"])
        need(seq==norm(spoken(raw,readings)) and seq,"词点与正文不符")
        offset=0
        while offset<len(raw):
            r=rows[idx]
            need(r["text"] and raw.startswith(r["text"],offset),"分镜须按配音段分开")
            cut=len(norm(spoken(raw[:offset],readings)))
            need(cut in times,"切点在词内")
            word=round(30*(seg["start"]+times[cut]))
            start=round(30*seg["start"]) if not offset else word
            result.append(dict(r,seg=seg["id"],paragraph=seg["paragraph"],offset=offset,word=word,start=start))
            offset+=len(r["text"])
            idx+=1
    need(idx==len(rows),"口播未覆盖全部画面")
    return result


def check_history(history,facts):
    for field in ("period","costume","objects","structure","direction","evidence"):
        value=history[field]
        need(isinstance(value,str) and value.strip() and not re.search(r"待核|未知|待补|示例|占位|待填|暂缺|按本片|TODO|TBD|^[-?？/]+$|^N/?A$",value,re.I),"历史一致性证据不全")
    need(set(history["facts"])==set(facts) and history["facts"],"事实编号不一致")


def map_scope(history,covered,source):
    scope=history.get("map_scope",{})
    need(scope.get("region") and scope.get("catalog") and scope.get("basis") and
         scope.get("source")==source and scope.get("covered") is covered and
         not re.search("待核|示例|占位|待填",str(scope)),"须有图幅、地点和馆藏依据")
    if "sheet" in scope:
        # 对未经地理配准的古图，只在原图幅像素系中查边界，不捏造经纬度。
        sheet=scope["sheet"]
        from .maps import sheet_record
        sheet_record(sheet)
        w,h=sheet["size"]
        x,y=sheet["point"]
        uncertainty=sheet["uncertainty"]
        need(min(w,h)>0 and uncertainty>=0 and re.fullmatch("[a-f0-9]{64}",sheet["sha256"])
             and sheet.get("locator") and sheet.get("reference"),"图幅证据缺失")
        inside=uncertainty<=x<w-uncertainty and uncertainty<=y<h-uncertainty
        outside=x+uncertainty<0 or x-uncertainty>=w or y+uncertainty<0 or y-uncertainty>=h
        need((covered is True and inside) or (covered is False and outside),"图幅边界不明或声明冲突")
        return
    west,south,east,north=scope["beijing_bounds"]
    x,y=scope["location"]
    need(-180<=west<east<=180 and -90<=south<north<=90 and -180<=x<=180 and -90<=y<=90
         and (west<=x<=east and south<=y<=north) is covered,"地点与乾隆图覆盖声明冲突")


def bind(cfg,tts,shots):
    cues=tts["direction"]
    need("".join(r["text"] for r in cues)=="".join(r["text"] for r in tts["segments"]),"时间轴正文不符")
    need(len(cues)==len([s for s in shots if "insert_frames" not in s]),"漏镜或多镜")
    ends={}
    for idx,s in enumerate(shots):
        if s["kind"]=="sequence" and not s.get("still"):
            name=s["sequence"]
            position=s.get("sequence_offset",0)
            need(position==ends.get(name,0),"连续动作序列跳帧或重放")
            need(len(cues)==len(shots) or "sequence_length" in s,"插片前后请注明实际三维镜长")
            span=s["sequence_length"] if "sequence_length" in s else (cues[idx+1]["start"] if idx+1<len(cues) else round(tts["total_duration"]*30))-cues[idx]["start"]
            ends[name]=position+span
    index=iter(cues)
    catalog={a["path"]:a for a in read("assets/manifest.json")["assets"]} if Path("assets/manifest.json").exists() else {}
    verified_routes=set()
    for shot in shots:
        if "insert_frames" in shot:
            need(shot.get("facts") and shot.get("direct"),"插片须列事实和动作")
            if cfg.get("director") and shot.get("kind")=="map" and shot.get("map")=="history":
                from .maps import check_history_shots
                check_history_shots([shot])
            continue
        cue=next(index)
        k=cue["type"]
        start=shot["start"]
        need(start==cue["start"] or start==cue["id"],"画面偏离口播词点")
        shot["start"]=cue["start"]
        need(shot["id"]==cue["id"] and shot["kind"] in KINDS[k],"段句、镜号或类型错配")
        need(shot.get("transition",0)<=(cue["word"]-cue["start"]),"动作点被转场遮住")
        shot["cue"]=cue
        history=shot["history"]
        check_history(history,cue["facts"])
        caption=shot.get("caption","")
        asset=catalog.get(shot.get("file"),{})
        if cfg.get("director"):
            if shot["kind"]=="map":
                need(shot.get("map") in ("history","osm") and shot.get("bounds_sha256") and
                     shot["bounds_sha256"]==digest(local(f"assets/{shot['map']}_bounds.json")),"缺少冻结的地图派生记录或摘要不符")
            need(cue.get("history")==history,"史证与已核稿件不一致")
            need(cue.get("facts") and all(re.fullmatch(r"[A-Za-z]+[-_]?\d+",f) for f in cue["facts"]),"缺少一审事实号")
        if k=="定位":
            year=history["map_year"]
            need(shot["map"]=="history" and str(year) in caption and history["coverage"],"古图未注明年代或覆盖范围")
            metadata=read(local("assets/history_bounds.json"))
            need(history["map_sha256"]==metadata["source"]==digest(local(cfg["maps"]["history"]["file"])),"古图底图与考证不符")
            if cfg.get("director"):
                from .maps import history_source,check_history_names
                history_source(cfg["maps"]["history"],history,metadata)
                check_history_names(shot,cfg["maps"]["history"],metadata["pins"])
            if cfg.get("director") or not cfg.get("beijing_covered"):
                map_scope(history,cfg.get("beijing_covered"),metadata["source"])
            if cfg["beijing_covered"]:
                need(year==1750 and "乾隆京城全图" in caption,"北京覆盖区须用1750乾隆京城全图")
        if k=="事件":
            need("AI" in caption and "示意" in caption and "绢本" in caption,"历史事件须显标AI绢本示意")
            need(asset.get("flow_identity") and asset["flow_identity"]==shot["flow_identity"] and
                 asset["flow_identity"]["shot"]==shot["id"] and asset["flow_identity"]["history"]==key(history)
                 and asset["flow_identity"]["sha256"]==asset.get("source_sha256",asset.get("sha256")),"生成物与审核对象不符")
        if k=="原貌":
            need(asset.get("category")=="historical_photo","原貌须登记真老照")
        if k=="结构":
            spec=cfg["sandbox"]["shots"][shot["sequence"]]
            need(not shot.get("still") or (spec["frames"]==1 and not any(name in spec for name in ("traffic","works","phases","views","map_transition")) and not re.search("穿|走|拐|驶|跑|跟拍|升高",cue["direct"])),"运动镜不能替换为静图")
            need(spec.get("quality") in ("standard","fine") and "示意" in caption and spec["period"]==history["period"],"结构示意或年代不符")
        if k=="漫步":
            need(history.get("route") and history.get("stop"),"漫步须绑定路线和站点")
            from .maps import walk_source
            pair=history["route"],history["stop"]
            if pair not in verified_routes:
                walk_source(cfg,history)
                verified_routes.add(pair)
            if shot["kind"]!="map":
                from .assets import registered
                registered(local(shot["file"]))
                need(asset.get("stop")==history["stop"] and asset.get("route")==history["route"],"实景登记的站点或路线不符")
        if k=="漫步" and shot["kind"]=="map":
            need(shot["map"]=="osm" and any(c["type"]=="漫步" and s["kind"] in ("video","photo") and (s["history"].get("route"),s["history"].get("stop"))==(history["route"],history["stop"])
                 for s,c in zip([x for x in shots if "insert_frames" not in x],cues)),"漫步缺少实景")
        if k in ("漫步","现状") and shot["kind"]!="map":
            need(asset.get("category") in ("video","photo","modern_photo") and not asset.get("flow_identity")
                 and not re.search(r"AI|示意",str(asset.get("credit"))),"现状须有实景")
            need(shot["kind"]!="photo" or history.get("video_gap"),"照片补缺须说明视频缺口")


def main(args):
    if args.action=="forecast":
        raw=local(args.source).read_text()
        text="".join(raw[i] for i in offset_body(raw)) if BODY.search(raw) else raw.strip()
        path=local("research/forecast.json")
        need(not path.exists(),"策划清单已存在，请先保留旧版")
        save(path,propose(text))
    else:
        rows=read(local(args.rows))
        raw=local(args.source).read_text()
        result=mark(raw,rows)
        target=local(args.out)
        script=read("tts/tts_script.json")
        script.update(direction=rows,source_script=str(target))
        with target.open("x") as f:
            f.write(result)
        script["source_sha256"]=digest(target)
        freeze(script)
        with local("tts/directed.json").open("x") as out:
            import json
            json.dump(script,out,ensure_ascii=False,indent=2)
