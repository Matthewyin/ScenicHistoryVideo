"""本片 custom.py。沿用工笔材质、剖切、几何检查与序列签名。"""
from math import radians


def levels(roof, half):
    values = roof["steps"]
    n = len(values) + int(roof["method"]=="举折")
    if roof["method"] == "举架":
        z = [0]
        for pitch in values:
            z.append(z[-1] + half / n * pitch / 10)
        return z
    if roof["method"] == "举折":
        # 等步侧样，按卷五从脊向檐逐缝下折。折量由本片给定。
        z = [0] * n + [roof["rise"]]
        for i, drop in enumerate(values):
            j = n - i
            z[j-1] = z[j] * (j-1) / j - drop
        return z
    return [0, *values]


def roof_mesh(b, m, roof, width, depth, z, lod):
    style = roof["style"]
    hip = style in ("庑殿", "歇山", "攒尖")
    x = width/2 + (0 if style == "硬山" else roof["overhang"])
    y = depth/2 + roof["overhang"]
    heights = levels(roof, y)
    n = len(heights)-1
    end = roof.get("break", n)
    inset = x if style == "攒尖" else y if hip else 0
    count = [4, 10, 18][lod]
    tile, ridge = m["grey_tile"], m["lattice"]
    def point(side, sign, u, i):
        a = x - inset * min(end, i)/n
        c = y * (1-i/n)
        dx, dy = (sign*a, u*c) if side else (u*a, sign*c)
        lift = roof["corner"] * abs(u)**5 * max(0, 1-i/end)**2
        return dx, dy, z + heights[i] + lift

    for side in ([False, True] if hip else [False]):
        last = end if side else n
        for sign in (-1, 1):
            def p(u, i):
                return point(side, sign, u, i)
            for i in range(last):
                for j in range(count):
                    l, r = 2*j/count-1, 2*(j+1)/count-1
                    points = [p(l,i), p(r,i), p(r,i+1), p(l,i+1)]
                    if points[-1] == points[-2]:
                        points.pop()
                    order = tuple(range(len(points)))
                    b.add(points,[order if (sign==1)==side else order[::-1]],tile,True)
            if lod == 2:
                ribs = int((y if side else x)*4)
                for j in range(1, ribs):
                    u = 2*j/ribs-1
                    b.tube([p(u,i) for i in range(last+1)], .035, m["brick_dark"], 5)
            if not side:
                if roof["corner"]:
                    b.tube([p(2*j/count-1,0) for j in range(count+1)], .09, ridge)
                else:
                    b.rod(p(-1,0),p(1,0),.09,.09,ridge)
                for edge in (-1,1):
                    b.tube([p(edge,i) for i in range(n+1)], .105, ridge)
            elif style == "歇山":
                b.rod(p(-1,end),p(1,end),.08,.08,ridge)

    if style != "攒尖":
        b.rod(point(False,1,-1,n),point(False,1,1,n),.14,.14,ridge)
    if style in ("歇山","硬山","悬山"):
        start = end if hip else 0
        for sign in (-1,1):
            gx = (x-inset*start/n if hip else width/2) * sign
            for side in (-1,1):
                for i in range(start,n):
                    yy = side*y
                    pts = [(gx,yy*(1-k/n),z+heights[k]) for k in (i,i+1)]
                    pts += [(gx,yy*(1-k/n),z+heights[start]) for k in (i+1,i)]
                    if i==start:
                        pts.pop()
                    order = tuple(range(len(pts)))
                    b.add(pts,[order if side==sign else order[::-1]],m["red_dark" if hip else "brick"])


def timber(g, m, model, lod):
    w, d, h = model["columns"]["size"]
    z = model["base"]["height"]
    a = model["base"]["margin"]
    base = g.Batch()
    base.box((0,0,z/2),(w+a*2,d+a*2,z),m["brick_dark"])
    if lod:
        base.box((0,0,z-.06),(w+a*2+.16,d+a*2+.16,.14),m["stone_side"])
    groups = {"base":base}
    if "windows" in model:
        window = g.Batch()
        rows, cols, face = model["windows"]["grid"]
        g.windowed_masonry_wall(window,0,face*(d/2-.44),z,z+h,w,.58,
            [z+h*(i+.5)/rows for i in range(rows)], [w*((i+.5)/cols-.5) for i in range(cols)],
            w/cols*.42,h/rows*.45,m["brick"],m["stone_side"],m["win_dark"],face_sign=face,recess=.38)
        groups["windows"] = window
    columns, brackets, beams, tiles = (g.Batch() for _ in range(4))
    bays, deep = model["columns"]["bays"]
    r = model["columns"]["radius"]
    bh = model.get("brackets",{}).get("height",0)
    beam = model["beams"]["height"]
    eave = z+h+bh+beam
    for i in range(bays+1):
        x = w*(i/bays-.5)
        for j in range(deep+1):
            y = d*(j/deep-.5)
            columns.rod((x,y,z),(x,y,z+h),r,r*.94,m["red"],(6,10,16)[lod])
            if lod==2:
                columns.box_tapered(x,y,z,3*r,3*r,2.45*r,2.45*r,r,m["stone"])
            if bh:
                u = model["brackets"]["span"]
                if lod==0:
                    brackets.box_tapered(x,y,z+h,.4*u,.4*u,u,u,bh,m["teal"])
                else:
                    brackets.box_tapered(x,y,z+h,.3*u,.3*u,.44*u,.44*u,bh*.32,m["lattice"])
                    brackets.box((x,y,z+h+.43*bh),(u,u*.24,.24*bh),m["teal"])
                    brackets.box((x,y,z+h+.665*bh),(.25*u,u,.25*bh),m["red_dark"])
                    for side in (-1,1):
                        brackets.box((x,y+side*.36*u,z+h+.89*bh),(.32*u,.22*u,.22*bh),m["teal"])
                        if lod==2:
                            brackets.box((x+side*.37*u,y,z+h+.68*bh),(.19*u,.27*u,.29*bh),m["wood_gate"])
            if i==0:
                beams.box((0,y,eave-beam/2),(w+2*r,1.6*r,beam),m["teal"])
        beams.box((x,0,eave-beam*.52),(r*1.7,d+2*r,beam*.91),m["lattice"])
    roof = model["tiles"]
    if lod and "purlin" in model["beams"]:
        u = model["beams"]["purlin"]
        heights = levels(roof,d/2+roof["overhang"])
        for j,height in enumerate(heights[1:],1):
            depth = d/2+roof["overhang"]
            y = depth*(1-j/(len(heights)-1))
            half = w/2 if roof["style"]!="攒尖" else y
            if roof["style"] in ("庑殿","歇山"):
                half = min(half,w/2+roof["overhang"]-depth*min(j,roof.get("break",j))/(len(heights)-1))
            if half<=u:
                continue
            for side in ((1,-1) if y else (1,)):
                level = eave+height-1.7*u
                beams.rod((-half,y*side,level),(half,y*side,level),u,u,m["wood_gate"])
                for sign in (-1,1):
                    beams.box((sign*half*.68,y*side,eave+(height-1.7*u)/2),(u*1.55,u*1.6,height-1.7*u),m["lattice"])
                    if side==1 and (j==1 or roof["style"] in ("攒尖","庑殿") or roof["style"]=="歇山" and j<=roof["break"]):
                        beams.box((sign*half*.68,0,eave+.08),(u*1.75,d,.18),m["red_dark"])
    if roof["style"] in ("硬山","悬山"):
        for sign in (-1,1):
            columns.box((sign*(w/2-.12),0,(z+eave)/2),(.24,d,eave-z),m["brick_dark"])
    if lod==2:
        for i in range(1,bays+1):
            x = w*((i-.5)/bays-.5)
            for sign in (-1,1):
                beams.box((x,sign*d/2,eave-beam*.51),(w/bays-2*r,1.65*r,.2*beam),m["stone_side"])
    roof_mesh(tiles,m,roof,w,d,eave,lod)
    if bh:
        groups["brackets"] = brackets
    return dict(groups,columns=columns,beams=beams,tiles=tiles)


def tower(g,m,model,lod):
    groups = {}
    z = 0
    for name in ("base","body","spire"):
        part = model[name]
        profile = part["profile"]
        b = g.Batch()
        mat = m["stone"] if name=="body" else m["stone_side"]
        b.lathe(0,0,z,[(0,0),*profile,(0,profile[-1][1])],mat,(12,32,64)[lod])
        if lod:
            for r,h in part.get("bands",[]):
                b.lathe(0,0,z+h,[(r*.94,-.06),(r,0),(r,.08),(r*.94,.11)],m["brick_dark"],32*lod)
        groups[name] = b
        z += profile[-1][1]
    return groups


def architecture(scene,m,ink,plain,objects,shot):
    import gongbi as g
    import diorama
    from common import config, key, need
    card = config()["architecture"][shot["building"]]
    need(key(card)==shot["card_hash"],"建筑卡已变更")
    lod = ["远","中","近"].index(shot["lod"])
    groups = (tower if card["system"]=="塔" else timber)(g,m,card["model"],lod)
    for name,b in groups.items():
        ob = b.out(scene,name,ink)
        ob.location = shot["at"]
        ob.rotation_euler.z = radians(shot["rotation"])
        objects[name] = ob
    if "explode" not in shot:
        return
    layers = ["tiles","beams","brackets","columns"]
    steps = shot["explode"]
    for i,name in enumerate(layers):
        ob = objects[name]
        height = (4-i)*shot["gap"]
        for (start,end),delta in ((steps[i],height),(steps[7-i],-height)):
            diorama.stage(scene,m,plain,{"phases":[[name,start,end,[0,0,delta],"explode"]],
                                        "frames":shot["frames"]},objects)
    # 从 Blender 回读关键帧，核对拆、停、复位期间各组真实位移。
    for frame in {1, shot["frames"], *(f for pair in steps for f in pair)}:
        scene.frame_set(frame)
        for i,name in enumerate(layers):
            lifted = steps[i][1] <= frame <= steps[7-i][0]
            expect = shot["at"][2] + ((4-i)*shot["gap"] if lifted else 0)
            need(abs(objects[name].location.z-expect)<.0001,"分解或复位关键帧偏移")
