"""由 Blender 后台运行。构件参数必须按本期形制资料核定。"""
import sys
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import config, read, save, local, hook, need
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
        for level,bh in enumerate(part.get("floors",[] if kind=="roof" else [7])):
            a,c=width*.82,depth*.74
            if kind=="arrow":
                nr,nc=part["windows"]
                floors=len(part.get("floors",[bh]))
                need(nr>=floors,"箭窗总层数不足，需逐层核定")
                nr=nr//floors+int(level<nr%floors)
                rows=[z+bh*(j+.5)/nr for j in range(nr)]
                for axis,length,off in (("Y",a,c/2),("X",c,a/2)):
                    cols=[length*((i+.5)/nc-.5) for i in range(nc)]
                    for sign in (-1,1):
                        if axis=="Y" and sign!=part.get("face",-1):
                            b.box((0,sign*off,z+bh/2),(a,.8,bh),m["brick"])
                            continue
                        g.windowed_masonry_wall(b,sign*off if axis=="X" else 0,sign*off if axis=="Y" else 0,z,z+bh,length,.8,rows,cols,min(.9,length/nc*.58),min(1,bh/nr*.65),m["brick"],m["stone_side"],m["win_dark"],axis=axis,face_sign=sign)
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
    g.setup_cycles_render(scene,w,h,8 if mode=="qc" else 48 if shot["frames"]==1 else 20)
    g.setup_world_and_lighting(scene)
    m=g.build_gongbi_materials()
    ink=g.get_collection(scene,"Architecture")
    plain=g.get_collection(scene,"No_Ink_Crowd_Props")
    if "ground" in spec:
        g.build_map_ground(scene,local(spec["ground"]["file"]).resolve(),spec["ground"])
    objects={}
    for p in spec["parts"]:
        if p["id"] not in shot.get("exclude",[]):
            objects[p["id"]]=component(scene,m,p|shot.get("changes",{}).get(p["id"],{}),ink,plain)
    if "custom" in shot:
        hook(shot["custom"],scene,m,ink,plain,objects,shot)
    g.setup_freestyle_ink(scene,[ink])
    cam=g.make_camera(scene,"Camera")
    g.key_cam_poses(cam,shot["camera"])
    for n in map(int,requested.split(",")):
        scene.frame_set(n)
        bpy.context.view_layer.update()
        scene.render.filepath=str((out/f"{n:05}.png").resolve())
        bpy.ops.render.render(write_still=True)
        save(out/f"{n:05}.json",g.project_anchors(scene,cam,shot.get("anchors",{})))


main()
