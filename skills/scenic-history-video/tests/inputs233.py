"""仅供隔离回归的本地报价与路网，不能当作账号、服务端或授权证据。"""
import hashlib
import time
import json
from pathlib import Path
from PIL import Image
from engine import common,maps,osm


def quotation(scope,job,frame,changes=None,remove=(),alter=None):
    at=time.time()
    data=dict(schema="scenic/quote/1",reference="isolated001",scope=scope,job_id=job["id"],shot=job["shot"],
              mode="i2v",model=job["model"],duration=job["duration"],resolution=job["resolution"],
              prompt_sha256=hashlib.sha256(job["prompt"].encode()).hexdigest(),count=1,unit="credits",
              credits=job["quote"],frame_id=frame["media_id"],frame_sha256=frame["sha256"],
              origin_sha256=frame["evidence_sha256"],issued_at=at,expires_at=at+90)
    data.update(changes or {})
    for k in remove:
        data.pop(k)
    raw=json.dumps(data)
    Path("quote").write_text(alter(raw) if alter else raw)
    job.update(quote_reference="isolated001",quote_sha256=common.digest("quote"))
    common.save("reviews/flow-quote-V.json",dict(identity=common.key([scope,job,frame]),at=data.get("issued_at",at),
                credits=job["quote"],evidence="quote",sha256=job["quote_sha256"]))


def field(path,category,**kw):
    return dict(path=path,sha256=common.digest(path),category=category,license_checked=True,privacy_checked=True,
                credit=dict(source="本机合成小样"),**kw)


def walk(shots):
    path="assets/road.json"
    stops=[dict(id="点1",lon=0,lat=0),dict(id="点2",lon=.0001,lat=0)]
    common.save(path,dict(elements=[dict(type="node",id=i,lon=s["lon"],lat=0) for i,s in enumerate(stops)]+
                          [dict(type="way",id=3,nodes=[0,1],tags=dict(highway="footway"))]))
    spec=dict(route_id="路1",file=path,center=[0,0],meters=100,pixels=64,stops=stops)
    files=[f"assets/osm_lod{i}.png" for i in range(3)]
    for f in files:
        Image.new("RGB",(64,64),"ivory").save(f)
    coords=[osm.lonlat_to_3857(p["lon"],p["lat"]) for p in stops]
    route=[[32+x*.64,32-y*.64] for x,y in coords]
    leg={"from":"点1","to":"点2","node_count":2,"ground_distance_m":11.1,
         "coords_3857":[[round(x,2),round(y,2)] for x,y in coords]}
    common.save("assets/osm_bounds.json",dict(files=files,source=common.digest(path),route=route,
                pins=dict(zip(["点1","点2"],route)),legs=[leg],**maps.layer_evidence(spec,path,files)))
    shots[0]["bounds_sha256"]=common.digest("assets/osm_bounds.json")
    Path("b").write_bytes(b"local field")
    common.save("assets/manifest.json",dict(assets=[field("b","video",route="路1",stop="点1"),field(path,"osm_data",route="路1")]))
    return dict(director=True,maps=dict(osm=spec))
