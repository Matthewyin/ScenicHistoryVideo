"""WGS84 到实测图及古图的坐标变换。"""
import math
import urllib.request
import urllib.parse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
from .common import local, need, config, read, save, digest, key


def layer_evidence(spec,path,files):
    return dict(input=key(spec),origin=str(path),layers={file:digest(local(file)) for file in files})


def dimensions(file):
    with Image.open(local(file)) as im:
        im.load()
        return list(im.size)


def source(spec,kind,metadata):
    from .assets import registered
    path=local(spec["file"])
    entry=registered(path)
    need(entry["category"]==("historical_map" if kind=="history" else "osm_data") and
         metadata.get("source")==entry["sha256"],"地图原件与登记不符")
    files=metadata.get("files")
    need(files==[f"assets/{kind}_lod{i}.png" for i in range(3)],"缺少完整三层地图")
    need(all(metadata.get(k)==v for k,v in layer_evidence(spec,path,files).items()),"地图版本、原件或派生层发生变化")
    return entry


def sheet_record(sheet):
    from .assets import registered
    need(all(sheet.get(k) for k in ("file","reference","version","sha256","size")),"缺少图幅原件及版本")
    path=local(sheet["file"])
    origin=registered(path)
    need(origin["category"]=="historical_map" and origin.get("year")==1750 and
         origin.get("source_ref")==sheet["reference"] and origin.get("version")==sheet["version"] and
         origin["sha256"]==sheet["sha256"] and dimensions(path)==sheet["size"]==origin.get("size"),"图幅来源、摘要、版本或像素尺寸不符")
    return origin


def history_source(spec,h,meta):
    sheet=h["map_scope"].get("sheet")
    need(sheet,"缺少乾隆图原幅记录")
    origin=sheet_record(sheet)
    actual=source(spec,"history",meta)
    need(actual.get("year")==h["map_year"] and actual.get("version") and actual["version"]==h.get("map_version")
         and actual.get("source_ref")==h["map_scope"]["catalog"] and dimensions(actual["path"])==actual.get("size"),
         "所选图版本、年代、图源或尺寸不符")
    if h["map_scope"]["covered"]:
        need(actual["sha256"]==origin["sha256"] or
             (actual.get("source_sha256")==origin["sha256"] and actual.get("derivation")),"入镜图未绑定所据乾隆原幅")
    else:
        need(actual["sha256"]!=origin["sha256"] and actual.get("source_sha256")!=origin["sha256"],"出幅后不能沿用原图")
    check_history_geometry(spec,meta,actual["size"])
    left,top,right,bottom=meta["crop"]
    need(all(dimensions(file)==[right-left,bottom-top] for file in meta["files"]),"古图图层尺寸不符")


def point(pair):
    return isinstance(pair,(list,tuple)) and len(pair)==2 and all(type(v) in (int,float) and math.isfinite(v) for v in pair)


def history_geometry(spec,size,directed):
    from .osm import lonlat_to_3857
    crop=spec.get("crop",[0,0,*size])
    need(isinstance(crop,list) and len(crop)==4 and all(type(v)==int for v in crop),"古图裁切必须为整数像素")
    l,t,r,b=crop
    need(0<=l<r<=size[0] and 0<=t<b<=size[1],"古图裁切越界")
    pixels=spec.get("pixels",{})
    locations=spec.get("locations",{})
    need(isinstance(pixels,dict) and isinstance(locations,dict) and not pixels.keys() & locations.keys()
         and all(isinstance(k,str) and k.strip() and point(v) for k,v in (pixels|locations).items()),"图钉名称重复或坐标无效")
    pins={name:[x-l,y-t] for name,(x,y) in pixels.items()}
    controls=spec.get("controls",[])
    checks=spec.get("holdout",[])
    matrix=None
    errors=[]
    if controls:
        need(isinstance(controls,list) and isinstance(checks,list) and
             all(point(p.get("pixel")) and point(p.get("lonlat")) and
                 -180<=p["lonlat"][0]<=180 and -85<=p["lonlat"][1]<=85 and
                 0<=p["pixel"][0]<size[0] and 0<=p["pixel"][1]<size[1] for p in controls+checks),
             "标定或复测点无效")
        xy=np.array([[*lonlat_to_3857(*p["lonlat"]),1] for p in controls])
        uv=np.array([p["pixel"] for p in controls])-[l,t]
        transform,_,rank,_=np.linalg.lstsq(xy,uv,rcond=None)
        errors=np.linalg.norm(xy@transform-uv,axis=1).tolist()
        need(rank==3 and max(errors)<=spec.get("tolerance",8),"配准控制点共线或残差过大")
        if directed:
            verify_fit(spec,transform,l,t)
        matrix=transform.tolist()
        for k,(lon,lat) in locations.items():
            need(-180<=lon<=180 and -85<=lat<=85,"图钉经纬度越界")
            pins[k]=(np.array([*lonlat_to_3857(lon,lat),1])@transform).tolist()
    else:
        need(not locations,"经纬度标注需要配准")
    need(all(point(p) and 0<=p[0]<r-l and 0<=p[1]<b-t for p in pins.values()),"标注超出古图")
    order=spec.get("route",[])
    need(isinstance(order,list) and all(isinstance(k,str) and k in pins for k in order),"路线站名未登记")
    return dict(crop=crop,controls=controls,holdout=checks,matrix=matrix,residual_px=errors,
                pins=pins,route=[pins[k] for k in order])


def check_history_geometry(spec,meta,size):
    expected=history_geometry(spec,size,True)
    need(meta.get("input")==key(spec) and meta.get("crop")==expected["crop"] and
         meta.get("controls",[])==expected["controls"] and meta.get("holdout",[])==expected["holdout"],
         "古图配置、裁切或控制点不符")
    if expected["matrix"] is not None:
        matrix=meta.get("matrix")
        need(isinstance(matrix,list) and len(matrix)==3 and all(point(row) for row in matrix),"古图变换矩阵无效")
        verify_fit(spec,np.asarray(matrix),*expected["crop"][:2])
    else:
        need(meta.get("matrix") is None,"无依据的坐标变换")
    pins,route=meta.get("pins"),meta.get("route")
    need(isinstance(pins,dict) and isinstance(route,list) and
         all(point(p) for p in [*pins.values(),*route]) and pins==expected["pins"] and route==expected["route"],
         "古图图钉或路线与冻结配置不符")


def check_history_names(shot,spec,pins):
    need(all(p.get("id") in pins for p in shot.get("labels",[])),"古图标注名无对应图钉")
    order=iter(spec.get("route",[]))
    need(all(stop.get("id") in order for stop in shot.get("stops",[])),"古图到站顺序或站名错误")


def check_history_shots(shots):
    selected=[s for s in shots if s.get("kind")=="map" and s.get("map")=="history"]
    if not selected:
        return
    spec=config()["maps"]["history"]
    file=local("assets/history_bounds.json")
    meta=read(file)
    sha=digest(file)
    need(all(s.get("bounds_sha256")==sha for s in selected),"古图缓存的派生记录已变")
    check_history_geometry(spec,meta,dimensions(spec["file"]))
    for shot in selected:
        check_history_names(shot,spec,meta["pins"])


def walk_source(cfg,history):
    spec=cfg.get("maps",{}).get("osm")
    need(spec and spec.get("file") and spec.get("route_id")==history["route"],"漫步缺少本片 OSM 来源或路线编号")
    meta=read(local("assets/osm_bounds.json"))
    entry=source(spec,"osm",meta)
    stops=spec["stops"]
    ids=[p["id"] for p in stops]
    need(entry.get("route")==spec["route_id"] and len(ids)>=2 and len(set(ids))==len(ids)
         and history["stop"] in ids and set(meta["pins"])==set(ids) and len(meta["route"])>1
         and [(r["from"],r["to"]) for r in meta["legs"]]==list(zip(ids,ids[1:])),"路线、站点与实际图层不一致")
    from . import osm
    road=osm.parse_osm(local(spec["file"]))
    need(road["walk_adj"],"OSM 源数据缺少步行路网")
    size=spec.get("pixels",3000)
    need(all(dimensions(file)==[size,size] for file in meta["files"]),"OSM 图层尺寸不符")
    mercator=osm.lonlat_to_3857
    cx,cy=mercator(*spec["center"])
    span=spec["meters"]/math.cos(math.radians(spec["center"][1]))
    projected=[(p["id"],*mercator(p["lon"],p["lat"])) for p in stops]
    track,legs=osm.compute_walking_route(road["nodes"],road["walk_adj"],projected,spec["center"][1],spec.get("max_snap",75))
    need(legs==meta["legs"] and len(track)==len(meta["route"]) and
         all(math.dist([(.5+(x-cx)/span)*size,(.5-(y-cy)/span)*size],p)<.01 for (x,y),p in zip(track,meta["route"])),
         "绘制路线与登记路网不符")
    for stop in stops:
        x,y=mercator(stop["lon"],stop["lat"])
        expected=[(.5+(x-cx)/span)*size,(.5-(y-cy)/span)*size]
        need(math.dist(meta["pins"][stop["id"]],expected)<.01 and all(0<=v<size for v in expected),"站位与冻结路网不符")


def verify_fit(spec,transform,left,top):
    from .osm import lonlat_to_3857
    controls=spec["controls"]
    checks=spec.get("holdout",[])
    points=controls+checks
    need(len(controls)>=3 and checks and all(len({tuple(p[k]) for p in points})==len(points)
         for k in ("pixel","lonlat")),"配准缺独立留出点或点位重复")
    world=np.array([lonlat_to_3857(*p["lonlat"]) for p in controls])
    pixels=np.array([p["pixel"] for p in controls])
    need(all(-180<=p["lonlat"][0]<=180 and -85<=p["lonlat"][1]<=85 for p in points)
         and all(np.isfinite(v).all() and np.linalg.matrix_rank(v-v[0])==2 for v in (world,pixels))
         and transform.shape==(3,2) and np.isfinite(transform).all()
         and np.linalg.matrix_rank(transform[:2])==2,"控制点共线或配准退化")
    fit=np.linalg.lstsq(np.column_stack([world,np.ones(len(world))]),pixels-[left,top],rcond=None)[0]
    need(np.allclose(fit,transform,rtol=1e-10,atol=1e-8),"变换未从原控制点导出")
    inv=np.linalg.inv(transform[:2])
    for p in points:
        world=lonlat_to_3857(*p["lonlat"])
        delta=(np.array([*world,1])@transform)-(np.array(p["pixel"])-[left,top])
        need(np.linalg.norm(delta)<=min(spec.get("tolerance",8),8) and
             np.linalg.norm(delta@inv)*math.cos(math.radians(p["lonlat"][1]))<=1,"配准偏差超限")


def modern(spec):
    from . import osm
    points=spec["stops"]
    lat=spec["center"][1]
    x,y=osm.lonlat_to_3857(*spec["center"])
    scale=math.cos(math.radians(lat))
    span=spec["meters"]/scale
    bounds=[x-span/2,x+span/2,y-span/2,y+span/2]
    if "file" in spec:
        path=local(spec["file"])
    else:
        path=local(f"assets/osm-{key(bounds)[:16]}.json")
        if not path.exists():
            lat_at=lambda m: math.degrees(math.atan(math.sinh(m/osm.R_EARTH)))
            bbox=f"{lat_at(bounds[2])},{math.degrees(bounds[0]/osm.R_EARTH)},{lat_at(bounds[3])},{math.degrees(bounds[1]/osm.R_EARTH)}"
            query=f"[out:json][timeout:90][bbox:{bbox}];(way[highway];way[waterway];nwr[natural=water];nwr[building];nwr[leisure];nwr[landuse];);(._;>>;);out body;"
            with urllib.request.urlopen("https://overpass-api.de/api/interpreter",urllib.parse.urlencode(dict(data=query)).encode(),timeout=120) as resp:
                data=json.load(resp)
                need(data.get("elements") and "remark" not in data,"下载不完整")
                save(path,data)
    osm.CORE_LANDMARK_WAYS=set(spec.get("landmarks",[]))
    osm.IMG_SIZE=spec.get("pixels",3000)
    osm.COLORS.update(spec.get("colors",{}))
    feat=osm.parse_osm(path)
    projected=[(p["id"],*osm.lonlat_to_3857(p["lon"],p["lat"])) for p in points]
    route,legs=osm.compute_walking_route(feat["nodes"],feat["walk_adj"],projected,lat,spec.get("max_snap",75))
    size=osm.IMG_SIZE
    def px(x,y):
        return [(x-bounds[0])*size/span,(bounds[3]-y)*size/span]
    track=[px(*p) for p in route]
    need((not points or len(track)>1) and all(0<=v<size for p in track for v in p),"步行线无效或出界")
    pins={i:px(a,b) for i,a,b in projected}
    files=[f"assets/osm_lod{i}.png" for i in range(3)]
    for i,file in enumerate(files):
        osm.render_layer(local(file),bounds,feat,i)
    save("assets/osm_bounds.json",dict(**layer_evidence(spec,path,files),files=files,source=digest(path),bounds=bounds,mpp=spec["meters"]/size,route=track,legs=legs,pins=pins,credit="© OpenStreetMap contributors · ODbL"))


def historical(spec):
    path=local(spec["file"])
    image=Image.open(path).convert("RGB")
    geometry=history_geometry(spec,list(image.size),bool(spec.get("controls") and config().get("director")))
    crop=image.crop(tuple(geometry["crop"]))
    files=[f"assets/history_lod{i}.png" for i in range(3)]
    for i,layer in enumerate([crop.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(2)),crop.filter(ImageFilter.GaussianBlur(.65)),crop]):
        layer.save(local(files[i]))
    save("assets/history_bounds.json",dict(**layer_evidence(spec,path,files),**geometry,files=files,source=digest(path)))


def main(args):
    for kind,spec in config()["maps"].items():
        {"history":historical,"osm":modern}[kind](spec)
