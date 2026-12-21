"""微缩场景。米制坐标，东为 X 正向，北为 Y 正向。"""
import math
from math import sin, cos, pi
import random

import bpy
import bmesh
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import gongbi as g
from common import need


def district(scene,m,col,site,year,shot):
    for node in scene.world.node_tree.nodes:
        if node.type=="BACKGROUND":
            node.inputs["Strength"].default_value=.63
    m["courtyard_stone"]=g.gongbi_material("夯土","#BCA885","#D6C69C",grain=.38,emission=.08)
    m["road_stone"]=g.gongbi_material("官道","#F3E6CB","#E0C999",grain=1.8,emission=.08)
    m["brick_dark"]=g.gongbi_material("城砖","#6F7169","#A3957C",grain=2,emission=.07)
    m["win_dark"]=g.gongbi_material("窗洞","#231D1F","#272727",grain=2,emission=.01)
    rng=random.Random(site["seed"])
    m["leaf"]=g.make_soft_gongbi_mat("柏","#526958","#90A272")
    m["mist"]=g.make_soft_gongbi_mat("远山","#738F7C","#B5BBA1")
    m["water"]=g.gongbi_material("浅水","#769D97","#ABBCAC",roughness=.32,grain=5)
    for light in bpy.data.lights:
        if light.type=="SUN":
            light.angle=.065
            light.energy=5.4
            light.color=g.rgb("#FFE6BF")
            light.id_data.name="斜阳"
    for ob in scene.objects:
        if ob.type=="LIGHT" and ob.data.type=="SUN":
            ob.rotation_euler=(.95,-.54,.35)
    core=g.Batch()
    for sign,x,y,rx,ry,width,top,h in site["arcs"]:
        for i in range(6):
            arc=g.Batch()
            g.curved_wall_segment(arc,lambda t:(sign*(x+rx*cos(t*pi/2)),y+ry*sin(t*pi/2),0),
                                  i/6,(i+1)/6,4,width,top,h,h,m["brick_dark"],m["stone_side"])
            obj=arc.out(scene,f"月墙{sign}_{i}",col)
            if "demolish" in shot and not (sign==-1 and i>=4):
                f=shot["demolish"]+i*2
                obj.keyframe_insert(data_path="location",frame=f)
                obj.location=(sign*190,0,35)
                obj.keyframe_insert(data_path="location",frame=f+10)
    for x,y,w,d in site["roads"]:
        core.box((x,y,.012),(w,d,.04),m["road_stone"])
    y,width,depth=site["river"]
    core.box((0,y,-depth),(700,width,.15),m["water"])
    for side in (-1,1):
        edge=y+side*width/2
        core.box((0,edge+side*175,-2),(700,350,4),m["courtyard_stone"])
        for i in range(-60,61):
            core.box((5*i,edge,-depth*.55),(4.97,.7,depth*1.1),m["brick"])
    core.out(scene,"驳岸与街道",col)
    near=g.Batch()
    for i in range(115):
        x=rng.choice([-1,1])*rng.uniform(47,160)
        y=rng.uniform(10,126)
        if 52<abs(x)<64 or 38<y<50 or abs(x)>72:
            continue
        near.rod((x,y,0),(x,y,4),.25,.1,m["lattice"])
        near.sphere((x,y,4),1.55,m["leaf"],8,6,(1,1,rng.uniform(1.15,1.9)))
    for i in range(32):
        x=rng.choice([-1,1])*rng.uniform(24,170)
        y=rng.choice([8,127,168])
        near.sphere((x,y,-.7),1,m["leaf"],10,5,(rng.uniform(4,8),3,1))

    for area in site["blocks"]:
        x,y,n,lo,hi=area
        if not lo<=year<=hi:
            continue
        for i in range(n):
            a=x+16*(i%5)+rng.uniform(-2.6,2.6)
            b=y+18*(i//5)+rng.uniform(-3.8,3.8)
            if rng.random()<.18:
                continue
            h=rng.uniform(2.7,5.1)
            wall=rng.choice(["brick","courtyard_stone","stone_side"])
            tile=rng.choice(["grey_tile","grey_tile","brick_dark","green_tile"])
            half=rng.uniform(4,6.2)
            if rng.random()<.4:
                near.box((a+half*.6,b+5,h*.35),(half*.8,5,h*.7),m[wall])
                near.box((a+half*.6,b+5,h*.7),(half,5.6,.45),m[tile])
            near.box((a,b,h/2),(half*2,6,h),m[wall])
            for sign in (-1,1):
                near.add([(a+u,b+v,h+z) for u,v,z in [(-half-.4,0,2),(half+.4,0,2),(half+.4,sign*4,0),(-half-.4,sign*4,0)]],[(0,1,2,3) if sign==1 else (3,2,1,0)],m[tile])
            near.box((a,b-3,h*.36),(1.6,.1,h*.72),m["wood_gate"])
            near.rod((a+4,b-6,0),(a+4,b-6,5),.24,.12,m["lattice"])
            for u in (-1,0,1):
                near.sphere((a+4+u,b-6,5+rng.random()*2),1.65,m["leaf"],7,5,(1,.95,1.45))
    if near.v:
        near.out(scene,"街巷",col)
    far=g.Batch()
    for i in range(60):
        angle=i*pi/30
        radius=rng.uniform(260,350)
        far.sphere((radius*sin(angle),70+radius*cos(angle),-9),1,m["mist"],17,8,(rng.uniform(48,84),52,rng.uniform(18,46)))
        far.sphere((220*sin(angle),70+220*cos(angle),-4),1,m["leaf"],13,6,(28,18,rng.uniform(6,13)))
    far.out(scene,"远景",col)


def section(obj,axis,value):
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.00001)
    normal=Vector(axis).normalized()
    cut=bmesh.ops.bisect_plane(bm,geom=[*bm.verts,*bm.edges,*bm.faces],plane_co=normal*value,
                               plane_no=normal,clear_outer=True,dist=.0001)
    edges=[e for e in cut["geom_cut"] if isinstance(e,bmesh.types.BMEdge) and e.is_boundary]
    need(edges,"剖面未穿过构件")
    # 券缘饰带为开口截线，先按独立连通分量闭合两端。
    remaining=set(edges)
    while remaining:
        stack=[remaining.pop()]
        vertices=set()
        while stack:
            edge=stack.pop()
            vertices.update(edge.verts)
            for vert in edge.verts:
                for neighbor in vert.link_edges:
                    if neighbor in remaining:
                        remaining.remove(neighbor)
                        stack.append(neighbor)
        ends=[v for v in vertices if sum(e in edges for e in v.link_edges)==1]
        if len(ends)==2 and len(vertices)>=3 and bm.edges.get(ends) is None:
            edges.append(bm.edges.new(ends))
    caps=bmesh.ops.holes_fill(bm,edges=edges,sides=0)["faces"]
    need(caps,"剖面无法封口")
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    bm.normal_update()
    for face in caps:
        if face.normal.dot(normal)<0:
            face.normal_flip()
    bm.normal_update()
    obj["caps"]=len(caps)
    obj["open_cut"]=sum(e.is_boundary for e in edges if e.is_valid)
    obj["normals_ok"]=all(face.normal.dot(normal)>.999 for face in caps)
    print("剖面检查",obj.name,obj["open_cut"],[round(f.normal.dot(normal),4) for f in caps],[[tuple(v.co) for v in e.verts] for e in edges if e.is_valid and e.is_boundary][:8])
    need(not obj["open_cut"] and obj["normals_ok"],"剖切仍有边界未闭合或法向反转")
    bm.to_mesh(obj.data)
    bm.free()


def stage(scene,m,col,shot,objects):
    for part,axis,value in shot.get("cuts",[]):
        section(objects[part],axis,value)
    for part,start,end,offset,action in shot.get("phases",[]):
        obj=objects[part]
        need(1<=start<end<=shot["frames"] and action in ("build","remove","explode"),"拆装时序无效")
        base=obj.location.copy()
        for f,t in ((start,0),(end,1)):
            obj.location=base+Vector(offset)*(1-t if action=="build" else t)
            obj.keyframe_insert(data_path="location",frame=f)
        if action!="explode":
            g.key_visibility(obj,[(1,True),(start,False)] if action=="build" else [(1,False),(end,True)],max_frame=shot["frames"])
    for work in shot.get("works",[]):
        kind,year,x,y,length,z,start,end=work[:8]
        retire=work[8:]
        need(shot["year"]>=year and kind in ("rail","flyover","tunnel") and start<end,"工事年代或顺序不符")
        need(year>=1800 or kind=="tunnel","现代构筑物年代错误")
        for i in range(10):
            a=x+length*((i+.5)/10-.5)
            b=g.Batch()
            if kind=="rail":
                for sign in (-1,1):
                    b.box((a,y+.72*sign,z+.25),(length/10,.12,.18),m["lattice"])
                for j in range(10):
                    b.box((a+(j-4.5)*length/100,y,z+.08),(.22,2.8,.16),m["wood_gate"])
            else:
                b.box((a,y,z),(length/10,9,.6),m["stone_side"])
                if kind=="flyover":
                    b.box((a,y,z/2),(1.5,4,z),m["brick"])
                else:
                    need(z<0 and shot.get("subsurface_source"),"地下空间须有独立证据")
                    for s in (-4,4):
                        b.box((a,y+s,z+2),(length/10,.4,4),m["brick"])
            ob=b.out(scene,kind+str(i),col)
            first=start+int((end-start)*i/10)
            g.key_visibility(ob,[(1,True),(first,False)],max_frame=shot["frames"])
            if retire:
                first_lift=retire[0]+int((retire[1]-retire[0])*i/10)
                need(end<first_lift<=shot["frames"],"撤除早于建成")
                ob.location.z=0
                ob.keyframe_insert(data_path="location",frame=first_lift)
                ob.location.z=15
                ob.keyframe_insert(data_path="location",frame=first_lift+4)
                g.key_visibility(ob,[(1,True),(first,False),(first_lift+5,True)],max_frame=shot["frames"])
            ob.location.z=1.8
            ob.keyframe_insert(data_path="location",frame=first)
            ob.location.z=0
            ob.keyframe_insert(data_path="location",frame=first+max(1,(end-start)//10))


def pose(path,n):
    distance=0
    for (a,*p),(b,*q) in zip(path,path[1:]):
        v=Vector(q)-Vector(p)
        need(b>a and v.xy.length>0,"路径退帧或原地旋转")
        t=min(1,max(0,(n-a)/(b-a)))
        distance+=t*v.length
        if n<=b:
            return Vector(p)+v*t,v.normalized(),distance
    raise ValueError("路径未覆盖当前帧")


def caravan(scene,m,col,shot,n):
    cfg=shot["traffic"]
    need(cfg["vehicle"]=="horse_cart" and cfg["years"][0]<=shot["year"]<=cfg["years"][1],"交通工具与年代不符")
    breaks=[1,*cfg.get("cuts",[]),shot["frames"]+1]
    lo,hi=next((a,b) for a,b in zip(breaks,breaks[1:]) if a<=n<b)
    path=[p for p in cfg["path"] if lo<=p[0]<hi]
    pos,v,d=pose(path,n)
    # 以前后轮距范围的割线平滑转向。
    u=pose(path,min(path[-1][0],n+2))[0]-pose(path,max(path[0][0],n-2))[0]
    yaw=math.atan2(-u.x,u.y)
    theta=d/.62
    contact=[]
    def step(x,y,stride,phase,lift):
        # 支撑相脚点固定于落地位置，摆动相平滑推进一个步幅。
        # 转向时各足沿不同半径行进。以各关节的世界轨迹弧长定位落足点。
        curve=[]
        if len(path)>2:
            travel=0
            for f in range(lo,hi):
                center=pose(path,f)[0]
                forward=(pose(path,min(hi-1,f+2))[0]-pose(path,max(lo,f-2))[0]).normalized()
                pivot=center+Vector((forward.y,-forward.x,0))*x+forward*y
                if curve:
                    travel+=(pivot-curve[-1][1]).length
                curve.append((travel,pivot))
        progress=curve[n-lo][0] if curve else d
        u=(progress/stride+phase)%1
        stance=u<=.5
        advance=(0 if stance else .5-.5*cos(2*pi*(u-.5)))
        delta=(.25-u+advance)*stride
        rate=d/max(1,n-lo) if n>lo else pose(path,lo+1)[2]
        ref=max(lo,min(hi-1,n+delta/max(.001,rate)))
        anchor,way,_=pose(path,ref)
        right=Vector((way.y,-way.x,0))
        anchor+=right*x+way*y
        if curve:
            target=max(0,min(progress+delta,curve[-1][0]))
            for (a,p),(b,q) in zip(curve,curve[1:]):
                if a<=target<=b:
                    anchor=p.lerp(q,(target-a)/max(1e-9,b-a))
                    break
        rel=anchor-pos
        local_x=rel.x*cos(yaw)+rel.y*sin(yaw)
        local_y=rel.y*cos(yaw)-rel.x*sin(yaw)
        z=0 if stance else lift*sin(2*pi*(u-.5))
        contact.append([round(anchor.x,5),round(anchor.y,5),round(z,5),stance])
        return local_x,local_y,z+.065
    def joint(a,c,r,sign):
        mid=(Vector(a)+Vector(c))*.5
        vec=Vector(c)-Vector(a)
        normal=Vector((0,-vec.z,vec.y)).normalized()
        return mid+sign*normal*math.sqrt(max(0,r*r-vec.length_squared*.25))
    b=g.Batch()
    limbs=[]
    def bone(name,origin,target,r,r2,mat,parent=None):
        # 以局部 Y 为静置骨轴，关节求解后的姿态经骨架修改器真实驱动网格。
        start=len(b.v)
        vec=Vector(target)-Vector(origin)
        rest=6+len(limbs)
        b.rod((rest,0,0),(rest,vec.length,0),r,r2,mat)
        limbs.append((name,start,len(b.v),Vector(origin),vec,parent))
    wood=m["lattice"]
    for s in (-1,1):
        x=s*1.02
        def rim(i):
            a=theta+i*pi/12
            return x,.59*sin(a),.62+.59*cos(a)
        for i in range(24):
            b.rod(rim(i),rim(i+1),.04,.04,wood,6)
            if i%3==0:
                b.rod((x,.09*sin(theta+i*pi/12),.62+.09*cos(theta+i*pi/12)),rim(i),.034,.034,m["gold_ridge"],6)
        b.rod((s*.53,.5,1),(s*.53,3.4,1.16),.06,.06,wood)
    b.rod((-1.12,0,.62),(1.12,0,.62),.11,.11,wood)
    b.box((0,0,1.25),(1.8,2.3,1.2),m["red_dark"])
    b.box((0,0,1.96),(2,2.6,.23),wood)
    b.box((0,0,1.45),(1.83,.95,.52),m["gold_frieze"])
    horse=m["wood_gate"]
    b.sphere((0,3,1.28),1,horse,14,10,(.4,1,.48))
    b.rod((0,3.55,1.34),(0,3.91,2),.31,.18,horse)
    b.rod((0,3.91,2),(0,4.3,1.74),.21,.13,horse)
    b.rod((0,2.18,1.5),(0,1.71,.53),.1,.045,wood)
    for s in (-1,1):
        b.rod((s*.1,3.91,2),(s*.12,3.95,2.29),.07,.01,horse)
        for j in (-1,1):
            y=3+j*.62
            phase=pi*d+s*j*pi/2
            foot=step(s*.22,y,1.68,(.5 if s>0 else 0)+(.25 if j>0 else 0),.19)
            knee=joint((s*.22,y,1.28),foot,.65,j)
            name=f"horse{s}_{j}"
            bone(name,(s*.22,y,1.28),knee,.126,.07,horse)
            bone(name+"shin",knee,foot,.075,.05,wood,name)
            b.sphere(foot,.075,wood,7,5)
    # 关节链以行进距离驱动，左右腿反相，肘与同侧膝反相。
    x,y=-1.55,2.2
    b.rod((x,y,.63),(x,y,1.42),.3,.2,m["blue"])
    b.sphere((x,y,1.59),.16,m["gold_frieze"])
    b.sphere((x,y,1.71),.17,wood,10,6,(1,1,.6))
    for s in (-1,1):
        phase=2*pi*d/1.34+s*pi/2
        ankle=step(x+s*.12,y,1.28,.5 if s>0 else 0,.13)
        knee=joint((x+s*.12,y,.86),ankle,.44,1)
        b.sphere(ankle,.065,wood,8,5,(1,1.6,1))
        elbow=(x+s*.24,y-.18*sin(phase),1.11)
        leg,arm=f"thigh{s}",f"arm{s}"
        bone(leg,(x+s*.12,y,.86),knee,.1,.084,m["blue"])
        bone(leg+"shin",knee,ankle,.081,.056,wood,leg)
        bone(arm,(x+s*.2,y,1.38),elbow,.1,.08,m["blue"])
        bone(arm+"fore",elbow,(x+s*.24,elbow[1]+.14,.92),.08,.05,m["blue"],arm)
    ob=b.out(scene,"出城",col)
    ob.location=pos
    ob.rotation_euler=(math.atan2(v.z,v.xy.length),0,yaw)
    data=bpy.data.armatures.new("步态")
    rig=bpy.data.objects.new("人马骨架",data)
    col.objects.link(rig)
    rig.location=pos
    rig.rotation_euler=ob.rotation_euler
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for name,a,end,origin,vec,parent in limbs:
        joint=data.edit_bones.new(name)
        rest=round(b.v[a][0])
        joint.head=(rest,0,0)
        joint.tail=(rest,vec.length,0)
        if parent:
            joint.parent=data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.modifiers.new("骨骼蒙皮","ARMATURE").object=rig
    for name,a,end,origin,vec,parent in limbs:
        ob.vertex_groups.new(name=name).add(list(range(a,end)),1.0,"REPLACE")
    from mathutils import Matrix
    for child in (False,True):
        for name,a,end,origin,vec,parent in limbs:
            if bool(parent)==child:
                rig.pose.bones[name].matrix=Matrix.Translation(origin) @ Vector((0,1,0)).rotation_difference(vec).to_matrix().to_4x4()
        bpy.context.view_layer.update()
    evalmesh=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    error=max((evalmesh.vertices[a].co-(rig.pose.bones[name].matrix @ data.bones[name].matrix_local.inverted() @ ob.data.vertices[a].co)).length for name,a,end,*_ in limbs)
    need(error<.001 and len(rig.pose.bones)==16,"蒙皮与骨骼不一致")
    return ob,dict(bones=len(limbs),skin_error=error,position=list(pos),yaw=yaw,roll=theta,distance=d,feet=contact,cut=lo)


def inspect(scene,cam,shot,n,traffic):
    result=dict(frame=n,eye=list(cam.location),traffic=traffic,details={},
                sections={o.name:[o["caps"],o["open_cut"],bool(o["normals_ok"])] for o in scene.objects if "caps" in o})
    for name,a,b,point,edge in shot.get("inspect",[]):
        if a<=n<=b:
            p,q=[world_to_camera_view(scene,cam,Vector(v)) for v in (point,edge)]
            v=Vector(point)-cam.location
            hit,loc,_,_,ob,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),cam.location,v.normalized(),distance=v.length)
            result["details"][name]=dict(phone_px=round((q.xy-p.xy).length*336,2),
                inside=bool(p.z>0 and 0<p.x<1 and 0<p.y<1),front=ob.name if hit else None,
                depth_gap=round((Vector(point)-loc).length,3) if hit else 0)
    return result
