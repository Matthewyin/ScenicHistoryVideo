"""由 Blender 后台运行。构件参数必须按本期形制资料核定。"""
import sys
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import config, read, save, local, hook, need, digest, key
import gongbi as g


def component(scene, m, part, ink, plain):
    b = g.Batch()
    kind = part["kind"]
    w,d,h = part["size"]
    need(min(w,d,h)>0, "尺寸须为正数")
    col = ink
    if kind in ("ground","water","terrain"):
        col = plain
        mat = m[part.get("material","water" if kind=="water" else "courtyard_stone")]
        if kind=="terrain":
            heights = part["heights"]
            ny,nx = len(heights),len(heights[0])
            vs = [(w*(i/(nx-1)-.5),d*(j/(ny-1)-.5),h*row[i]) for j,row in enumerate(heights) for i in range(nx)]
            b.add(vs,[(k,k+1,k+1+nx,k+nx) for k in range(nx*(ny-1)) if k%nx<nx-1],mat,True)
        else:
            b.box((0,0,-h/2),(w,d,h),mat)
    elif kind=="vault":
        # 闭合的券顶与两侧墙墩共用前后截面，避免装饰券缘留下裸边。
        opening,rise=part["opening"]
        need(0<opening<w and 0<rise<h-opening/2,"剖面尺寸错误")
        contour=[(-w/2,0),(-opening/2,0)]
        contour.extend((-opening*.5*g.math.cos(i*g.math.pi/24),rise+opening*.5*g.math.sin(i*g.math.pi/24)) for i in range(25))
        contour.extend([(opening/2,0),(w/2,0),(w/2,h),(-w/2,h)])
        n=len(contour)
        verts=[(x,y,z) for y in (-d/2,d/2) for x,z in contour]
        faces=[tuple(range(n)),tuple(reversed(range(n,2*n)))]
        faces.extend((i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n))
        b.add(verts,faces,m["brick_dark"])
    elif kind=="courtyard":
        for side in (-1,1):
            b.box((0,d*.5*side,h/2),(w,.5,h),m['wall_red'])
            b.box((w*.5*side,0,h/2),(.5,d,h),m['brick'])
            g.add_crenellations(b,(-w/2,d*.5*side),(w/2,d*.5*side),h,m["brick"],m["stone"])
        b.box((0,0,.05),(w,d,.1),m["courtyard_stone"])
    elif kind in ("wall","gate","arrow","bridge"):
        arches=part.get("arches",[])
        for u,a,z in arches:
            need(abs(u)+a/2<w/2 and z+a/2<h and min(a,z)>0, "券洞越界")
        g.arch_wall_block(b,0,0,0,w,d,part.get("top_depth",d),h,arches,m["brick_dark"],m["stone"],m["tunnel"],cap_mat=m["stone_side"],end_caps=not (kind=="bridge" and part.get("ramp")))
        for side in (-1,1):
            y=side*part.get("top_depth",d)*.47
            if kind=="bridge":
                g.balustrade_run(b,m["stone"],m["stone_side"],(-w/2,y),(w/2,y),h)
            else:
                g.add_crenellations(b,(-w/2,y),(w/2,y),h,m["brick"],m["stone"])
        if kind=="bridge" and part.get("ramp"):
            for side in (-1,1):
                x=side*w/2
                end=x+side*part["ramp"]
                vertices=[(a,y,z) for y in (-d/2,d/2) for a,z in ((x,0),(end,0),(x,h))]
                # 与桥墩相接的一端共用边界，避免两块内侧封板重合。
                faces=[(0,1,2),(5,4,3),(0,3,4,1),(1,4,5,2)]
                b.add(vertices,[f if side>0 else f[::-1] for f in faces],m["stone_side"])
    else:
        need(kind=="roof","未知构件")
    if kind in ("gate","arrow","roof"):
        width,depth,rise=part.get("roof",[w*.72,d*.78,4])
        z=0 if kind=="roof" else h
        if kind=="arrow" and "annex" in part:
            aw,ad,ah,bays,lift=part["annex"]
            need(aw<w and ad<d and bays>0 and part["face"]==1,"南抱厦尺度或正向错误")
            nr,nc=part["windows"]
            need(sum(part["rows"])==nr and nr*(nc+2*part["side_windows"])+2==part["openings"],"箭窗分布与实证不符")
            cy=-depth*.37-ad/2
            for sign in (-1,1):
                g.windowed_masonry_wall(b,sign*(aw/2-.45),cy,z,z+ah,ad,.9,[z+ah/2],[0],1.25,1.45,m["brick"],m["stone_side"],m["win_dark"],axis="X",face_sign=sign)
            b.box((0,cy,z+ah/2),(aw-2,ad-1,ah-.1),m["red_dark"])
            for i in range(bays+1):
                x=(aw-2)*(i/bays-.5)
                y=cy-ad/2
                b.rod((x,y,z),(x,y,z+ah),.26,.24,m["red"])
                if i<bays:
                    g.lattice_panel(b,m,x+(aw-2)/bays/2,y,z+.5,(aw-2)*.8/bays,ah-1.6)
            g.painted_beam(b,m,0,y,z+ah-.55,aw-1)
            g.dougong_row(b,m,0,y,z+ah-.1,aw-1,bays*2+1)
            b.xieshan_roof(0,cy,z+ah,aw+2,ad+1,lift,m["grey_tile"],m["green_tile"],m["gold_ridge"],gable_mat=m["red"],soffit_mat=m["teal"])
        for level,bh in enumerate(part.get("floors",[] if kind=="roof" else [7])):
            a,c=width*.82,depth*.74
            if kind=="arrow":
                nr,nc=part["windows"]
                if part.get("bays"):
                    need(part["windows"]==[2,2*part["bays"]] and nr*nc==part["openings"],"正面箭孔与开间不符")
                    y=part["face"]*(c/2+.44)
                    for bay in range(part["bays"]+1):
                        x=a*(bay/part["bays"]-.5)
                        b.rod((x,y,z),(x,y,z+bh),.19,.17,m["red"])
                    g.painted_beam(b,m,0,y,z+bh-.24,a)
                floors=len(part.get("floors",[bh]))
                need(nr>=floors,"箭窗总层数不足，需逐层核定")
                nr=part["rows"][level] if "rows" in part else nr//floors+int(level<nr%floors)
                rows=[z+bh*(j+.5)/nr for j in range(nr)]
                for axis,length,off in (("Y",a,c/2),("X",c,a/2)):
                    num=part.get("side_windows",nc) if axis=="X" else nc
                    cols=[length*((i+.5)/num-.5) for i in range(num)]
                    for sign in (-1,1):
                        if not num or axis=="Y" and sign!=part.get("face",-1):
                            b.box((0,sign*off,z+bh/2) if num else (sign*off,0,z+bh/2),(a,.8,bh) if num else (.8,c,bh),m["brick"])
                            continue
                        g.windowed_masonry_wall(b,sign*off if axis=="X" else 0,sign*off if axis=="Y" else 0,z,z+bh,length,.8,rows,cols,min(.9,length/num*.58),min(1,bh/nr*.65),m["brick"],m["stone_side"],m["win_dark"],axis=axis,face_sign=sign)
            else:
                bays=part["bays"]
                b.box((0,0,z+bh/2),(a,c,bh),m["red_dark"])
                for side in (-1,1):
                    y=side*c/2
                    for i in range(bays+1):
                        x=a*(i/bays-.5)
                        b.rod((x,y,z),(x,y,z+bh),.25,.23,m["red"],10)
                        if i<bays:
                            g.lattice_panel(b,m,x+a/bays/2,y+side*.1,z+.6,a/bays*.8,bh-1.6)
                    g.painted_beam(b,m,0,y,z+bh-.6,a)
                    g.dougong_row(b,m,0,y,z+bh-.1,a,bays*2+1)
            z+=bh
            if level+1<len(part["floors"] if "floors" in part else [bh]):
                b.waist_eave_roof(0,0,z,width,depth,a*.94,c*.94,1.6,m["grey_tile"],m["green_tile"],m["gold_ridge"])
                width*=.92
                depth*=.92
                z+=1.6
        style=part.get("style","xieshan")
        if style=="xieshan":
            b.xieshan_roof(0,0,z,width,depth,rise,m["grey_tile"],m["green_tile"],m["gold_ridge"],gable_mat=m["red"],soffit_mat=m["teal"])
        elif style=="yingshan":
            b.yingshan_roof(0,0,z,width,depth,rise,m["grey_tile"],m["gold_ridge"],m["brick"])
        else:
            need(style=="cuanjian","屋顶类型错误")
            b.cuanjian_roof(0,0,z,width,rise,m["grey_tile"],m["gold_ridge"],m["gold"])
    obj=b.out(scene,part["id"],col)
    obj.location=part.get("at",[0,0,0])
    obj.rotation_euler.z=g.math.radians(part.get("rotation",0))
    if "sink" in part:
        g.key_sink_away(obj,*part["sink"])
    if "rise" in part:
        g.key_rise_reveal(obj,*part["rise"])
    if "path" in part:
        g.key_move_path(obj,part["path"])
    return obj


def main():
    mode,sid,path,requested=sys.argv[sys.argv.index("--")+1:]
    out=local(path)
    spec=config()["sandbox"]
    shot=spec["shots"][sid]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    width=read("design-tokens.json")["safe"]["subject"]
    w,h=width[2]-width[0],962 if shot.get("timeline") else 1076
    tier=shot.get("quality")
    preview=tier and mode=="qc"
    samples={"preview":3,"standard":20,"fine":48}
    g.setup_cycles_render(scene,w,h,(3 if preview else samples[tier]) if tier else (8 if mode=="qc" else 48 if shot["frames"]==1 else 20),30 if tier else 15)
    if preview:
        scene.render.resolution_percentage=50
    g.setup_world_and_lighting(scene)
    m=g.build_gongbi_materials()
    ink=g.get_collection(scene,"Architecture")
    plain=g.get_collection(scene,"No_Ink_Crowd_Props")
    if "ground" in spec and "map_transition" in shot:
        g.build_map_ground(scene,local(spec["ground"]["file"]).resolve(),spec["ground"])
    if tier:
        import diorama
        if "district" in spec:
            diorama.district(scene,m,plain,spec["district"],shot["year"],shot)
    if tier and "map_transition" in shot:
        need("ground" in spec,"对位过渡缺少实测底图")
        start,end=shot["map_transition"]
        ground=spec["ground"]
        need(1<=start<end<=shot["frames"] and len(ground["ties"])>=3,"对位控制点不足")
        from pathcheck import registration
        need(ground.get("holdout"),"缺少独立复测点")
        registration(ground)
        for px,py,x,y in ground["ties"]:
            dx=(px-ground["X0_PX"])*ground["MPP"]-x
            dy=(ground["Y_WALL_PX"]-py)*ground["MPP"]+ground["Y_WALL_WORLD"]-y
            need(g.math.hypot(dx,dy)<=ground.get("tolerance_m",1),"底图对位超差")
        for obj in g.get_collection(scene,"Qianlong_Ground").objects:
            if obj.name=="Ground_Outer_Paper":
                obj.hide_render=True
                continue
            obj.location.z=36
            obj.visible_shadow=False
            nt=obj.data.materials[0].node_tree
            mix=nt.nodes.new("ShaderNodeMixShader")
            outlet=next(node for node in nt.nodes if node.type=="OUTPUT_MATERIAL")
            nt.links.new(outlet.inputs[0].links[0].from_socket,mix.inputs[1])
            nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0],mix.inputs[2])
            nt.links.new(mix.outputs[0],outlet.inputs[0])
            for f,t in ((start,0),(end,1)):
                mix.inputs[0].default_value=t
                mix.inputs[0].keyframe_insert(data_path="default_value",frame=f)
    from pathcheck import period,validate
    period(spec,shot)
    if "traffic" in shot:
        validate(spec,shot)
    objects={}
    for p in spec["parts"]:
        if tier and "years" in p and not p["years"][0]<=shot["year"]<=p["years"][1]:
            continue
        if p["id"] not in shot.get("exclude",[]):
            objects[p["id"]]=component(scene,m,p|shot.get("changes",{}).get(p["id"],{}),ink,plain)
    if "custom" in shot:
        hook(shot["custom"],scene,m,ink,plain,objects,shot)
    if tier:
        diorama.stage(scene,m,plain,shot,objects)
    if not preview:
        g.setup_freestyle_ink(scene,[ink],.74 if tier else 1.15)
        if tier:
            fs=scene.view_layers["InkLayer"].freestyle_settings
            fs.linesets[0].linestyle.alpha=.64
            ls=fs.linesets.new("细部")
            ls.select_by_collection=True
            ls.collection=plain
            ls.linestyle.color=g.rgb("#655947")
            ls.linestyle.thickness=.4
            ls.linestyle.alpha=.35
    cam=g.make_camera(scene,"Camera")
    if not (tier and "views" in shot):
        g.key_cam_poses(cam,shot["camera"])
    if "map_transition" in shot:
        cam.data.type="ORTHO"
        cam.data.ortho_scale=shot["map_scale"]
    source=Path(__file__).parent
    inputs={k:digest(source/(k+".py")) for k in ("stage","diorama","pathcheck","gongbi","common")}
    identity=key([inputs,spec,read("design-tokens.json"),bpy.app.version_string])
    for n in map(int,requested.split(",")):
        scene.frame_set(n)
        moving=None
        traffic={}
        if tier and "traffic" in shot:
            moving,traffic=diorama.caravan(scene,m,plain,shot,n)
        if tier and "views" in shot:
            for a,b,eye,target,lens in shot["views"]:
                if a<=n<=b:
                    t=(n-a)/max(1,b-a)
                    point=g.Vector(traffic.get("position",[0,0,0])) if target=="track" else g.Vector(target)
                    cam.location=g.Vector(eye[0]).lerp(g.Vector(eye[1]),t)+(point if target=="track" else g.Vector())
                    g.aim(cam,point)
                    if "map_transition" in shot and n<=shot["map_transition"][1]:
                        cam.rotation_euler=(0,0,0)
                    cam.data.lens=lens
                    break
            else:
                raise ValueError("相机缺帧")
        bpy.context.view_layer.update()
        if tier:
            probe=diorama.inspect(scene,cam,shot,n,traffic)
            probe.update(build=identity,shot=sid,mode=mode,inputs=inputs)
            if shot.get("rig_sample")==n:
                bpy.ops.wm.save_as_mainfile(filepath=str((out/"rig.blend").resolve()),copy=True)
        scene.render.filepath=str((out/f"{n:05}.png").resolve())
        bpy.ops.render.render(write_still=True)
        save(out/f"{n:05}.json",g.project_anchors(scene,cam,shot.get("anchors",{})))
        if tier:
            probe["png"]=digest(out/f"{n:05}.png")
            save(out/f"{n:05}.probe.json",probe)
        if moving:
            rig=moving.modifiers["骨骼蒙皮"].object
            data=rig.data
            bpy.data.objects.remove(rig,do_unlink=True)
            bpy.data.armatures.remove(data)
            mesh=moving.data
            bpy.data.objects.remove(moving,do_unlink=True)
            bpy.data.meshes.remove(mesh)


main()
