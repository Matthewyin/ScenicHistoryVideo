"""WGS84 到实测图及古图的坐标变换。"""
import math
import urllib.request
import urllib.parse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
from .common import local, need, config, read, save, digest, key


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
    save("assets/osm_bounds.json",dict(files=files,source=digest(path),bounds=bounds,mpp=spec["meters"]/size,route=track,legs=legs,pins=pins,credit="© OpenStreetMap contributors · ODbL"))


def historical(spec):
    path=local(spec["file"])
    image=Image.open(path).convert("RGB")
    l,t,r,b=spec.get("crop",[0,0,*image.size])
    need(0<=l<r<=image.width and 0<=t<b<=image.height,"古图裁切越界")
    crop=image.crop((l,t,r,b))
    pins={name:[x-l,y-t] for name,(x,y) in spec.get("pixels",{}).items()}
    controls=spec.get("controls",[])
    matrix=None
    errors=[]
    if controls:
        from .osm import lonlat_to_3857
        xy=np.array([[*lonlat_to_3857(*p["lonlat"]),1] for p in controls])
        uv=np.array([p["pixel"] for p in controls])-[l,t]
        transform,_,rank,_=np.linalg.lstsq(xy,uv,rcond=None)
        errors=np.linalg.norm(xy@transform-uv,axis=1).tolist()
        need(rank==3 and max(errors)<=spec.get("tolerance",8),"配准控制点共线或残差过大")
        matrix=transform.tolist()
        for k,v in spec.get("locations",{}).items():
            pins[k]=(np.array([*lonlat_to_3857(*v),1])@transform).tolist()
    else:
        need(not spec.get("locations"),"经纬度标注需要配准")
    need(all(0<=x<crop.width and 0<=y<crop.height for x,y in pins.values()),"标注超出古图")
    files=[f"assets/history_lod{i}.png" for i in range(3)]
    for i,layer in enumerate([crop.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(2)),crop.filter(ImageFilter.GaussianBlur(.65)),crop]):
        layer.save(local(files[i]))
    save("assets/history_bounds.json",dict(files=files,source=digest(path),crop=[l,t,r,b],pins=pins,controls=controls,matrix=matrix,residual_px=errors,route=[pins[k] for k in spec.get("route",[])]))


def main(args):
    for kind,spec in config()["maps"].items():
        {"history":historical,"osm":modern}[kind](spec)
