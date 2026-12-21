"""按切镜区间检查速度、地面和前向包络。"""
import math
if __package__:
    from .common import need
else:
    from common import need


def registration(ground):
    points=ground["ties"]
    need(ground["MPP"]>0 and len(points)>=3 and len({(p[0],p[1]) for p in points})==len(points),"控制点重复或不足")
    x,y=points[0][:2]
    need(any(abs((u-x)*(b-y)-(v-y)*(a-x))>1 for u,v,*_ in points for a,b,*_ in points),"控制点共线")
    checks=ground.get("holdout",[])
    need(checks,"精确配准必须有独立留出点")
    u,v=points[0][2:]
    need(any(abs((a-u)*(d-v)-(b-v)*(c-u))>1e-8 for _,_,a,b in points for _,_,c,d in points),"世界控制点共线")
    need(len({tuple(p[:2]) for p in points+checks})==len(points)+len(checks) and
         len({tuple(p[2:]) for p in points+checks})==len(points)+len(checks),"复测点与标定点重合")
    for px,py,u,v in points+checks:
        need(0<=px<ground["width"] and 0<=py<ground["height"] and
             math.hypot((px-ground["X0_PX"])*ground["MPP"]-u,(ground["Y_WALL_PX"]-py)*ground["MPP"]+ground["Y_WALL_WORLD"]-v)<=1,"对位错误")


def period(spec,shot):
    year=shot["year"]
    for obj in [*spec["parts"],*([spec["district"]] if "district" in spec else [])]:
        bounds=obj.get("years")
        need(bounds and bounds[0]<=bounds[1],"未标明构件年代")
        if obj.get("id") in shot.get("changes",{}):
            need("years" not in shot["changes"][obj["id"]],"禁止覆盖年代")
        if obj is spec.get("district"):
            need(bounds[0]<=year<=bounds[1],"环境跨期")


def validate(spec,shot):
    traffic=shot["traffic"]
    path=traffic["path"]
    cuts=traffic.get("cuts",[])
    need(path[0][0]==1 and path[-1][0]==shot["frames"] and traffic["years"][0]<=shot["year"]<=traffic["years"][1],"路径时段或车辆年代不符")
    need("deck" in traffic and traffic.get("directions") and cuts==sorted(set(cuts)) and
         set(cuts)<={v[0] for v in shot.get("views",[])} and set(cuts)<={p[0] for p in path},"地面、方向或切镜证据缺失")
    parts=[p|shot.get("changes",{}).get(p["id"],{}) for p in spec["parts"] if p["id"] not in shot.get("exclude",[]) and p.get("years",[0,9999])[0]<=shot["year"]<=p.get("years",[0,9999])[1]]
    for bridge in (p for p in parts if p.get("kind")=="bridge" and "district" in spec):
        river=spec["district"]["river"]
        need(abs(bridge["at"][1]-river[0])<.025 and abs(bridge["size"][0]-river[1])<.025
             and abs(bridge.get("rotation",0))%180==90 and bridge.get("ramp",0)>0,"桥岸接缝或坡道不符")
    for a,b in traffic.get("joins",[]):
        need(math.dist(a,b)<.025,"桥岸或墙体接缝超差")
    for i,axis,sign in traffic["directions"]:
        need(type(i)==int and 0<=i<len(path)-1 and axis in (1,2) and sign in (-1,1) and (path[i+1][axis]-path[i][axis])*sign>0,"行动方向与证据冲突")
    need(len({p["id"] for p in parts})==len(parts),"构件编号重复")
    need(all(m[0]>n[0] for n,m in zip(path,path[1:])),"路径节点顺序错误")
    breaks=[1,*cuts,shot["frames"]+1]
    need(all(v-u>=2 for u,v in zip(breaks,breaks[1:])),"省略路程后每镜须能计算朝向")
    for first,last in zip(path,path[1:]):
        n,x,y,z=first
        m,u,v,h=last
        if m in cuts:
            need(m==n+1,"省略路段必须发生在相邻切镜")
            continue
        length=math.hypot(u-x,v-y)
        need(length>0 and m>n and length*30/(m-n)<=2.5 and abs(h-z)/length<=.45,"步速越界、倒序或过陡")
        dx,dy=(u-x)/length,(v-y)/length
        for t in range(m-n+1):
            ratio=t/(m-n)
            a,b=x+ratio*(u-x),y+ratio*(v-y)
            c=z+ratio*(h-z)
            need(abs(c-traffic["deck"])<=.012,"车轮离地或穿地")
            for gate in parts:
                if gate.get("kind") in ("terrain","ground","water","roof","bridge"):
                    continue
                gx,gy,gz=gate["at"]
                angle=math.radians(gate.get("rotation",0))
                for along in (-1.4,0,2.2,4.35):
                    px=a+dx*along-gx
                    py=b+dy*along-gy
                    cross=px*math.cos(angle)+py*math.sin(angle)
                    depth=-px*math.sin(angle)+py*math.cos(angle)
                    if abs(depth)<=gate["size"][1]/2+1.95 and abs(cross)<gate["size"][0]/2+1.95:
                        need(any(abs(cross-center)+1.95<width/2 and c+2.4<gz+spring for center,width,spring in gate.get("arches",[])),"车马或随行人碰撞券洞")

    claims=traffic.get("passages",[])
    need(len(set(claims))==len(claims) and set(claims)<={p["id"] for p in parts},"穿越声明缺少唯一构件")
    if claims and shot.get("views"):
        views=shot["views"]
        need(all(len(v)>=2 and 1<=v[0]<=v[1]<=shot["frames"] for v in views)
             and views[0][0]==1 and views[-1][1]==shot["frames"]
             and all(a[1]+1==b[0] for a,b in zip(views,views[1:])),"穿越镜段范围重叠或遗漏")
    for gate in parts:
        if gate["id"] in claims:
            need(gate.get("kind") in ("gate","wall","arrow"),"穿越对象不是带券门墙")
            transit(gate,path,breaks,traffic["directions"],shot.get("views",[]))


# 相对于车轴的纵向前后界、横向半宽和高度，分别覆盖车、人、马。
ENVELOPES=((-1.4,1.4,1.25,2.4),(1.2,3.2,2.1,2.4),(1.5,4.65,.8,2.4))


def samples(segment):
    # 与实际车队相同，以前后两帧割线求朝向。用线段端点闭区间覆盖每个帧间。
    positions=[]
    for a,b in zip(segment,segment[1:]):
        for n in range(a[0],b[0]):
            t=(n-a[0])/(b[0]-a[0])
            positions.append(tuple(x+t*(y-x) for x,y in zip(a[1:],b[1:])))
    positions.append(segment[-1][1:])
    for i,(x,y,z) in enumerate(positions):
        p=positions[max(0,i-2)]
        q=positions[min(len(positions)-1,i+2)]
        yield segment[0][0]+i,x,y,z,math.atan2(q[1]-p[1],q[0]-p[0])


def transit(gate,path,breaks,directions,views=()):
    gx,gy,gz=gate["at"]
    angle=math.radians(gate.get("rotation",0))
    c,s=math.cos(angle),math.sin(angle)
    half=gate["size"][1]/2
    arches=sorted(gate.get("arches",[]))
    need(half>0 and arches and all(a[0]+a[1]/2<b[0]-b[1]/2 for a,b in zip(arches,arches[1:]))
         and all(w>0 and rise>0 and rise+w/2<=gate["size"][2] and abs(x)+w/2<gate["size"][0]/2
         for x,w,rise in arches),"缺少真实券口")
    def project(p):
        n,x,y,z,yaw=p
        u=(x-gx)*c+(y-gy)*s
        v=-(x-gx)*s+(y-gy)*c
        a,b=math.cos(yaw-angle),math.sin(yaw-angle)
        boxes=[]
        for back,front,width,height in ENVELOPES:
            xs=[u+d*a-w*b for d in (back,front) for w in (-width,width)]
            ys=[v+d*b+w*a for d in (back,front) for w in (-width,width)]
            boxes.append((min(xs),max(xs),min(ys),max(ys),z,z+height))
        return n,v,yaw,boxes
    for start,stop in zip(breaks,breaks[1:]):
        run=[p for p in path if start<=p[0]<stop]
        if len(run)<2:
            continue
        need(all(p[3]==run[0][3] for p in run),"通行包络仅支持平路")
        poses=list(map(project,samples(run)))
        # 既不跨省略切口，也不跨不同相机的镜段拼接通行证据。
        for lo,hi,*_ in views or [(start,stop-1)]:
            seq=[p for p in poses if lo<=p[0]<=hi]
            if len(seq)<2:
                continue
            sign=1 if seq[-1][1]>seq[0][1] else -1
            if not all(sign*(q[1]-p[1])>0 for p,q in zip(seq,seq[1:])):
                continue
            if not any(path[i][0]<seq[-1][0] and path[i+1][0]>seq[0][0] and
                       sign*(-s if axis==1 else c)*direction>.7 for i,axis,direction in directions):
                continue
            if not all(max(sign*b[2],sign*b[3]) < -half for b in seq[0][3]):
                continue
            if not all(min(sign*b[2],sign*b[3]) > half for b in seq[-1][3]):
                continue
            possible=set(range(len(arches)))
            touched=set()
            for p,q in zip(seq,seq[1:]):
                # 最远角点距轴小于 5.1 米。两端直线包络加弧线插值误差上界，覆盖帧间转动。
                turn=math.remainder(q[2]-p[2],2*math.pi)
                pad=5.1*turn*turn/8
                for k,(a,b) in enumerate(zip(p[3],q[3])):
                    if min(a[2],b[2])-pad>half or max(a[3],b[3])+pad < -half:
                        continue
                    touched.add(k)
                    possible={i for i in possible if min(a[0],b[0])-pad>arches[i][0]-arches[i][1]/2
                              and max(a[1],b[1])+pad<arches[i][0]+arches[i][1]/2
                              and min(a[4],b[4])>=gz and max(a[5],b[5])<gz+arches[i][2]}
            if len(possible)==1 and len(touched)==len(ENVELOPES):
                return
    raise ValueError("缺少单镜同一券口内完整有向穿越证据")


def audit(probes,shot):
    previous=None
    for row in probes:
        t=row["traffic"]
        n=row["frame"]
        need(t.get("bones")==16 and t.get("skin_error",1)<.001,"人马骨骼或蒙皮失效")
        need(t["cut"]==max(x for x in [1,*shot["traffic"].get("cuts",[])] if x<=n)
             and len(t["feet"])==6 and all(z>=0 and (not planted or z==0) for x,y,z,planted in t["feet"])
             and abs(t["roll"]*.62-t["distance"])<1e-5
             and abs(t["position"][2]-shot["traffic"]["deck"])<.012,"车轮或脚点脱地")
        if previous and previous["frame"]==n-1 and previous["traffic"]["cut"]==t["cut"]:
            prior=previous["traffic"]
            need(math.dist(prior["position"],t["position"])*30<=2.501,"实测车速越界")
            for a,b in zip(prior["feet"],t["feet"]):
                need(not (a[3] and b[3]) or math.dist(a[:3],b[:3])<.01,"支撑脚滑移")
        previous=row
