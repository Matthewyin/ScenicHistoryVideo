"""《北京德胜门》免粗墨线微缩人物、骑兵、火器、水墨多层片状火烟、通透杉木脚手架、铁路列车与北二环环岛道具库。

工艺铁律：
- 全部人物、战马、火炮、脚手架、铁轨、列车、工程车、路面、环岛匝道严格置于 `No_Ink_Crowd_Props`（免 Freestyle 粗墨线）；
- 全部火焰、水墨烟柱、蒸汽严格置于 `FX_Transparent`（双 ViewLayer 合成排除，绝不遮断古建墨线）；
- 严禁使用发光球体（Sphere）充当火焰，严禁火场裸露深色方块！
"""

import math
from math import atan2, cos, pi, sin
import bpy
import bmesh
from mathutils import Vector

from gongbi import Batch, make_soft_gongbi_mat, rgb


def make_gongbi_flame_material(name='Gongbi_Ink_Flame'):
    """工笔朱砂橙红火舌着色器：底金黄 -> 中橙红 -> 尖朱砂，UV 边缘丝滑羽化，绝非实心球体。"""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = 0.95
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = 0.0

    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['UV'], sep.inputs['Vector'])

    col_ramp = nt.nodes.new('ShaderNodeValToRGB')
    cr = col_ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (*rgb('#F7C860'), 1.0)
    e1 = cr.elements.new(0.42)
    e1.color = (*rgb('#ED882F'), 1.0)
    cr.elements[2].position = 0.88
    cr.elements[2].color = (*rgb('#D34626'), 1.0)
    nt.links.new(sep.outputs['Y'], col_ramp.inputs['Fac'])

    ru = nt.nodes.new('ShaderNodeValToRGB')
    cru = ru.color_ramp
    cru.elements[0].position = 0.0; cru.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    eu1 = cru.elements.new(0.24); eu1.color = (1.0, 1.0, 1.0, 1.0)
    eu2 = cru.elements.new(0.76); eu2.color = (1.0, 1.0, 1.0, 1.0)
    cru.elements[3].position = 1.0; cru.elements[3].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs['X'], ru.inputs['Fac'])

    rv = nt.nodes.new('ShaderNodeValToRGB')
    crv = rv.color_ramp
    crv.elements[0].position = 0.0; crv.elements[0].color = (0.30, 0.30, 0.30, 1.0)
    ev1 = crv.elements.new(0.18); ev1.color = (0.95, 0.95, 0.95, 1.0)
    ev2 = crv.elements.new(0.66); ev2.color = (0.85, 0.85, 0.85, 1.0)
    crv.elements[3].position = 1.0; crv.elements[3].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep.outputs['Y'], rv.inputs['Fac'])

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 6.5
    noise.inputs['Detail'].default_value = 4.0
    nt.links.new(tc.outputs['UV'], noise.inputs['Vector'])

    mul1 = nt.nodes.new('ShaderNodeMath'); mul1.operation = 'MULTIPLY'
    nt.links.new(ru.outputs['Color'], mul1.inputs[0])
    nt.links.new(rv.outputs['Color'], mul1.inputs[1])

    mul2 = nt.nodes.new('ShaderNodeMath'); mul2.operation = 'MULTIPLY'
    nt.links.new(mul1.outputs['Value'], mul2.inputs[0])
    nt.links.new(noise.outputs['Fac'], mul2.inputs[1])

    alpha_boost = nt.nodes.new('ShaderNodeMath'); alpha_boost.operation = 'MULTIPLY'
    alpha_boost.inputs[1].default_value = 2.45
    alpha_boost.use_clamp = True
    nt.links.new(mul2.outputs['Value'], alpha_boost.inputs[0])

    nt.links.new(col_ramp.outputs['Color'], p.inputs['Base Color'])
    if 'Emission Color' in p.inputs:
        nt.links.new(col_ramp.outputs['Color'], p.inputs['Emission Color'])
        p.inputs['Emission Strength'].default_value = 2.25
    nt.links.new(alpha_boost.outputs['Value'], p.inputs['Alpha'])
    nt.links.new(p.outputs['BSDF'], out.inputs['Surface'])
    return m


def make_gongbi_smoke_material(name='Gongbi_Ink_Smoke', density=0.62, col_light='#9A958B', col_dark='#54504A'):
    """宣纸水墨晕染烟柱着色器：径向柔边 + 3D 分形墨云噪点，零硬边界。"""
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = 0.98
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = 0.0

    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['UV'], sep.inputs['Vector'])

    sub_x = nt.nodes.new('ShaderNodeMath'); sub_x.operation = 'SUBTRACT'; sub_x.inputs[1].default_value = 0.5
    sub_y = nt.nodes.new('ShaderNodeMath'); sub_y.operation = 'SUBTRACT'; sub_y.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs['X'], sub_x.inputs[0])
    nt.links.new(sep.outputs['Y'], sub_y.inputs[0])

    px = nt.nodes.new('ShaderNodeMath'); px.operation = 'POWER'; px.inputs[1].default_value = 2.0
    py = nt.nodes.new('ShaderNodeMath'); py.operation = 'POWER'; py.inputs[1].default_value = 2.0
    nt.links.new(sub_x.outputs['Value'], px.inputs[0])
    nt.links.new(sub_y.outputs['Value'], py.inputs[0])

    add_r = nt.nodes.new('ShaderNodeMath'); add_r.operation = 'ADD'
    nt.links.new(px.outputs['Value'], add_r.inputs[0])
    nt.links.new(py.outputs['Value'], add_r.inputs[1])

    sqrt_r = nt.nodes.new('ShaderNodeMath'); sqrt_r.operation = 'SQRT'
    nt.links.new(add_r.outputs['Value'], sqrt_r.inputs[0])

    rad_falloff = nt.nodes.new('ShaderNodeValToRGB')
    rad_falloff.color_ramp.elements[0].position = 0.08; rad_falloff.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    rad_falloff.color_ramp.elements[1].position = 0.48; rad_falloff.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sqrt_r.outputs['Value'], rad_falloff.inputs['Fac'])

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 0.22
    noise.inputs['Detail'].default_value = 6.0
    noise.inputs['Roughness'].default_value = 0.65
    nt.links.new(tc.outputs['Object'], noise.inputs['Vector'])

    noise_ramp = nt.nodes.new('ShaderNodeValToRGB')
    noise_ramp.color_ramp.elements[0].position = 0.34; noise_ramp.color_ramp.elements[0].color = (0.08, 0.08, 0.08, 1.0)
    noise_ramp.color_ramp.elements[1].position = 0.70; noise_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs['Fac'], noise_ramp.inputs['Fac'])

    ink_ramp = nt.nodes.new('ShaderNodeValToRGB')
    ink_ramp.color_ramp.elements[0].position = 0.32; ink_ramp.color_ramp.elements[0].color = (*rgb(col_light), 1.0)
    ink_ramp.color_ramp.elements[1].position = 0.72; ink_ramp.color_ramp.elements[1].color = (*rgb(col_dark), 1.0)
    nt.links.new(noise.outputs['Fac'], ink_ramp.inputs['Fac'])

    mul_a = nt.nodes.new('ShaderNodeMath'); mul_a.operation = 'MULTIPLY'
    nt.links.new(rad_falloff.outputs['Color'], mul_a.inputs[0])
    nt.links.new(noise_ramp.outputs['Color'], mul_a.inputs[1])

    mul_dens = nt.nodes.new('ShaderNodeMath'); mul_dens.operation = 'MULTIPLY'
    mul_dens.inputs[1].default_value = density
    mul_dens.use_clamp = True
    nt.links.new(mul_a.outputs['Value'], mul_dens.inputs[0])

    nt.links.new(ink_ramp.outputs['Color'], p.inputs['Base Color'])
    if 'Emission Color' in p.inputs:
        nt.links.new(ink_ramp.outputs['Color'], p.inputs['Emission Color'])
        p.inputs['Emission Strength'].default_value = 0.16
    nt.links.new(mul_dens.outputs['Value'], p.inputs['Alpha'])
    nt.links.new(p.outputs['BSDF'], out.inputs['Surface'])
    return m


def build_props_materials():
    """全套微缩人物、明军/瓦剌阵营、通透暖杉木脚手架 (#9B7855)、铁路列车、70年代地铁与北二环环岛材质。"""
    return {
        'skin':           make_soft_gongbi_mat('Prop_Skin', '#DFBCA0', '#D4AE90', roughness=0.88, emission=0.24),
        'cloth_indigo':   make_soft_gongbi_mat('Prop_Indigo', '#2E4C6B', '#406082', roughness=0.92, emission=0.22),
        'cloth_ochre':    make_soft_gongbi_mat('Prop_Ochre', '#8A5A3E', '#9E6D4E', roughness=0.92, emission=0.20),
        'cloth_charcoal': make_soft_gongbi_mat('Prop_Charcoal', '#4A4D50', '#5C6064', roughness=0.92, emission=0.20),
        'pants_dark':     make_soft_gongbi_mat('Prop_Pants', '#3B3D42', '#4D5056', roughness=0.94),
        # 1449 明军（朱砂红甲/蓝甲 + 金盔）与瓦剌骑兵（深褐/灰绒毡袍 + 战马）
        'ming_red':       make_soft_gongbi_mat('Ming_ArmorRed', '#B83928', '#CE4C3A', roughness=0.86, emission=0.26),
        'ming_blue':      make_soft_gongbi_mat('Ming_ArmorBlue', '#2A4E73', '#3C648C', roughness=0.88, emission=0.24),
        'ming_gold':      make_soft_gongbi_mat('Ming_HelmetGold', '#CFA34D', '#E2B862', roughness=0.78, emission=0.25),
        'oirat_brown':    make_soft_gongbi_mat('Oirat_CoatBrown', '#654935', '#7A5B44', roughness=0.92, emission=0.18),
        'oirat_grey':     make_soft_gongbi_mat('Oirat_CoatGrey', '#595A5E', '#6D6F74', roughness=0.92, emission=0.18),
        'horse_bay':      make_soft_gongbi_mat('Horse_Bay', '#785038', '#8D6248', roughness=0.90, emission=0.20),
        'horse_white':    make_soft_gongbi_mat('Horse_White', '#DDD7CA', '#ECE7DC', roughness=0.90, emission=0.22),
        'horse_black':    make_soft_gongbi_mat('Horse_Black', '#3D3B3A', '#524F4D', roughness=0.90, emission=0.16),
        'hut_wall':       make_soft_gongbi_mat('Suburb_Wall', '#B5AB99', '#C6BDAC', roughness=0.94, emission=0.20),
        'hut_roof':       make_soft_gongbi_mat('Suburb_Roof', '#6E7980', '#818C93', roughness=0.92, emission=0.18),
        'red_band':       make_soft_gongbi_mat('Prop_RedSignal', '#C83E2B', '#DC503C', roughness=0.84, emission=0.32),
        'straw_hat':      make_soft_gongbi_mat('Prop_StrawHat', '#D7BA7A', '#E4C98C', roughness=0.90),
        'melon_cap':      make_soft_gongbi_mat('Prop_MelonCap', '#35373C', '#474A50', roughness=0.90),
        # 通透暖杉木脚手架 (#9B7855)
        'wood_cedar':     make_soft_gongbi_mat('Scaffold_Cedar', '#9B7855', '#AD8B68', roughness=0.90, emission=0.20),
        'wood_plank':     make_soft_gongbi_mat('Scaffold_Plank', '#CBB288', '#DBC49C', roughness=0.92),
        'wood_dark':      make_soft_gongbi_mat('Scaffold_Rope', '#59422D', '#6E543B', roughness=0.92),
        'iron_steel':     make_soft_gongbi_mat('Prop_Iron', '#4E555C', '#666E76', roughness=0.80),
        'brass':          make_soft_gongbi_mat('Prop_Brass', '#BD944A', '#D4AB60', roughness=0.72),
        'cannon_bronze':  make_soft_gongbi_mat('Cannon_Bronze', '#6D6249', '#84785C', roughness=0.78),
        # 1915 蒸汽火车与铁路
        'train_black':    make_soft_gongbi_mat('Train_Boiler', '#3A3D42', '#4D5158', roughness=0.84, emission=0.18),
        'train_car':      make_soft_gongbi_mat('Train_Coach', '#4D6150', '#607563', roughness=0.88, emission=0.20),
        'train_roof':     make_soft_gongbi_mat('Train_Roof', '#6E6B64', '#827F77', roughness=0.90),
        'rail_sleeper':   make_soft_gongbi_mat('Rail_Sleeper', '#705842', '#846B53', roughness=0.94),
        # 1971–1979 工程队、绿卡车、黄推土机、地铁基坑与北二环沥青/护栏
        'worker70_blue':  make_soft_gongbi_mat('Eng70_Blue', '#2A4D6E', '#3A6084', roughness=0.90, emission=0.22),
        'worker70_olive': make_soft_gongbi_mat('Eng70_Olive', '#556648', '#687A59', roughness=0.90, emission=0.20),
        'helmet_yellow':  make_soft_gongbi_mat('Eng70_HatYel', '#E0B84C', '#EECA64', roughness=0.84, emission=0.26),
        'helmet_white':   make_soft_gongbi_mat('Eng70_HatWht', '#EDE8DC', '#F7F3EA', roughness=0.84, emission=0.28),
        'truck_green':    make_soft_gongbi_mat('Truck_Green', '#4B664E', '#5D7B61', roughness=0.86, emission=0.20),
        'dozer_yellow':   make_soft_gongbi_mat('Dozer_Yellow', '#C9963B', '#DBA84E', roughness=0.86, emission=0.22),
        'tire_dark':      make_soft_gongbi_mat('Tire_Dark', '#383A3D', '#4A4D52', roughness=0.94, emission=0.14),
        'cab_glass':      make_soft_gongbi_mat('Cab_Glass', '#7F99A6', '#98B2BF', roughness=0.65, emission=0.22),
        'concrete':       make_soft_gongbi_mat('Subway_Concrete', '#BDB9AE', '#CECAC0', roughness=0.94, emission=0.22),
        'trench_dark':    make_soft_gongbi_mat('Subway_Trench', '#6B665D', '#7E786E', roughness=0.96, emission=0.14),
        'asphalt_warm':   make_soft_gongbi_mat('Ring2_Asphalt', '#9B9890', '#ABA89F', roughness=0.94, emission=0.20),
        'curb_stone':     make_soft_gongbi_mat('Ring2_Curb', '#E6DFD0', '#F0EAE0', roughness=0.90, emission=0.24),
        'lawn_green':     make_soft_gongbi_mat('Roundabout_Lawn', '#7F9972', '#92AC84', roughness=0.94, emission=0.22),
        'road_mark':      make_soft_gongbi_mat('Ring2_Mark', '#F4EFE4', '#FCF8F0', roughness=0.90, emission=0.30),
        'brick_debris':   make_soft_gongbi_mat('Debris_Brick', '#9B9182', '#B2A898', roughness=0.94),
        # 火烟与蒸汽（FX_Transparent）
        'flame':          make_gongbi_flame_material('Gongbi_Ink_Flame'),
        'smoke_dense':    make_gongbi_smoke_material('Gongbi_Smoke_Dense', density=0.66),
        'smoke_light':    make_gongbi_smoke_material('Gongbi_Smoke_Light', density=0.42),
        'steam_white':    make_gongbi_smoke_material('Gongbi_Steam_White', density=0.50, col_light='#ECE7DC', col_dark='#B8B2A6'),
    }


def add_gongbi_figure(b, cm, x, y, z_ground, yaw_rad, role='worker', pose='stand',
                      tunic_mat=None, height=2.68):
    """流线旋转曲面工笔微缩人物（身高 ~2.68m，高对比色块，绝无方块积木感）。"""
    s = height / 2.70
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)

    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s,
                y + (lx * s_y + ly * c_y) * s,
                z_ground + lz * s)

    if tunic_mat is None:
        if role == 'ming':
            tunic_mat = cm['ming_red']
        elif role == 'oirat':
            tunic_mat = cm['oirat_brown']
        else:
            tunic_mat = cm['cloth_indigo']

    lean = 0.18 if pose in ('push_cart', 'pickaxe', 'charge') else 0.04
    stride = 0.24 if pose in ('push_cart', 'walk', 'charge') else 0.14
    pants = cm['pants_dark']

    b.rod(pt(-0.14, stride, 0.02), pt(-0.13, 0.02, 1.05), 0.10 * s, 0.12 * s, pants, 8)
    b.rod(pt(0.14, -stride, 0.02), pt(0.13, 0.02, 1.05), 0.10 * s, 0.12 * s, pants, 8)

    torso_prof = [(0.0, 0.92), (0.33, 0.92), (0.30, 1.20), (0.26, 1.48), (0.29, 1.88), (0.26, 2.04), (0.12, 2.12), (0.0, 2.12)]
    segs = 10
    rings = []
    for r_p, z_p in torso_prof:
        off_y = lean * max(0.0, (z_p - 1.0) / 1.1)
        ring = [pt(r_p * 1.06 * cos(2 * pi * k / segs), r_p * 0.82 * sin(2 * pi * k / segs) + off_y, z_p) for k in range(segs)]
        rings.append((r_p, ring))
    for ri in range(len(rings) - 1):
        r0, ring0 = rings[ri]; r1, ring1 = rings[ri + 1]
        if r0 == 0.0 or r1 == 0.0:
            continue
        for k in range(segs):
            kn = (k + 1) % segs
            b.add([ring0[k], ring0[kn], ring1[kn], ring1[k]], [(0, 1, 2, 3)], tunic_mat, smooth=True)

    b.rod(pt(0.0, lean * 0.44, 1.42), pt(0.0, lean * 0.44 + 0.02, 1.56), 0.28 * s, 0.28 * s, cm['wood_dark'], 8)
    head_y = lean + 0.02
    b.sphere(pt(0.0, head_y, 2.34), 0.20 * s, cm['skin'], 8, 6)

    if role == 'ming':
        # 明军尖顶铁盔 + 朱红盔缨
        b.rod(pt(0.0, head_y, 2.42), pt(0.0, head_y, 2.72), 0.26 * s, 0.04 * s, cm['ming_gold'], 10)
        b.sphere(pt(0.0, head_y, 2.72), 0.08 * s, cm['red_band'], 6, 5)
    elif role == 'oirat':
        b.rod(pt(0.0, head_y, 2.42), pt(0.0, head_y, 2.68), 0.25 * s, 0.14 * s, cm['oirat_grey'], 8)
    else:
        if hash((round(x, 1), round(y, 1))) % 3 == 0:
            b.rod(pt(0.0, head_y, 2.46), pt(0.0, head_y, 2.58), 0.38 * s, 0.06 * s, cm['straw_hat'], 10)
        else:
            b.sphere(pt(0.0, head_y, 2.44), 0.195 * s, cm['melon_cap'], 8, 6, scale=(1.0, 1.0, 0.68))

    sh_y = lean * 0.85
    l_sh, r_sh = pt(-0.29, sh_y, 1.98), pt(+0.29, sh_y, 1.98)
    if pose == 'push_cart':
        b.rod(l_sh, pt(-0.24, sh_y + 0.62, 1.32), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.24, sh_y + 0.62, 1.32), 0.08 * s, 0.07 * s, tunic_mat, 6)
    elif pose == 'pickaxe':
        b.rod(l_sh, pt(-0.10, sh_y + 0.36, 2.46), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.12, sh_y + 0.38, 2.52), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(pt(0.0, sh_y + 0.25, 2.25), pt(0.0, sh_y + 0.72, 2.86), 0.04 * s, 0.04 * s, cm['wood_dark'], 6)
        b.rod(pt(-0.36, sh_y + 0.74, 2.82), pt(0.36, sh_y + 0.74, 2.82), 0.055 * s, 0.025 * s, cm['iron_steel'], 6)
    elif pose == 'firearm':
        # 明军火铳手：平举火铳瞄准前方 (+Y)
        b.rod(l_sh, pt(-0.14, sh_y + 0.56, 1.78), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.16, sh_y + 0.42, 1.72), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(pt(0.02, sh_y + 0.20, 1.74), pt(0.02, sh_y + 1.85, 1.86), 0.065 * s, 0.055 * s, cm['iron_steel'], 6)
    elif pose == 'banner':
        # 明军旗手：高举朱红帅旗
        b.rod(l_sh, pt(-0.22, sh_y + 0.38, 1.72), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.22, sh_y + 0.38, 2.10), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(pt(0.24, sh_y + 0.38, 0.15), pt(0.24, sh_y + 0.38, 5.4), 0.055 * s, 0.045 * s, cm['wood_dark'], 6)
        b.box(pt(0.24, sh_y - 0.55, 4.45), (0.10 * s, 1.95 * s, 1.25 * s), cm['red_band'], rot=yaw_rad)
    elif pose == 'charge':
        b.rod(l_sh, pt(-0.28, sh_y + 0.48, 1.78), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.28, sh_y + 0.52, 1.92), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(pt(0.28, sh_y - 0.65, 1.65), pt(0.28, sh_y + 2.35, 2.20), 0.045 * s, 0.035 * s, cm['wood_dark'], 6)
    else:
        b.rod(l_sh, pt(-0.34, sh_y + 0.30, 1.50), 0.08 * s, 0.07 * s, tunic_mat, 6)
        b.rod(r_sh, pt(+0.34, sh_y + 0.36, 1.62), 0.08 * s, 0.07 * s, tunic_mat, 6)


def add_cavalry_rider(b, cm, x, y, z_ground, yaw_rad, faction='oirat', horse_mat=None, s=1.12):
    """工笔微缩战马与骑兵（1449 瓦剌铁骑 / 明军诱敌轻骑，朝局部 +Y 奔跑，全免粗墨线）。"""
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)

    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)

    hc = horse_mat or (cm['horse_bay'] if faction == 'oirat' else cm['horse_white'])
    coat = cm['oirat_brown'] if faction == 'oirat' else cm['ming_red']

    # 战马躯干、马颈、马首与四蹄奔腾姿态
    b.rod(pt(0.0, -0.95, 1.48), pt(0.0, +0.95, 1.56), 0.48 * s, 0.45 * s, hc, 10)
    b.rod(pt(0.0, +0.85, 1.58), pt(0.0, +1.48, 2.28), 0.27 * s, 0.18 * s, hc, 8)
    b.rod(pt(0.0, +1.45, 2.28), pt(0.0, +1.96, 2.02), 0.19 * s, 0.11 * s, hc, 8)
    b.rod(pt(0.0, -0.95, 1.42), pt(0.0, -1.52, 0.92), 0.14 * s, 0.07 * s, cm['horse_black'], 6)  # 马尾
    for lx in (-0.28, 0.28):
        b.rod(pt(lx, -0.78, 1.32), pt(lx, -1.15, 0.04), 0.11 * s, 0.08 * s, hc, 6)
        b.rod(pt(lx, +0.78, 1.36), pt(lx, +1.20, 0.04), 0.11 * s, 0.08 * s, hc, 6)

    # 马上骑手躯干、头盔与长矛/弯刀
    b.rod(pt(0.0, -0.05, 1.85), pt(0.0, +0.12, 2.82), 0.30 * s, 0.26 * s, coat, 8)
    b.sphere(pt(0.0, +0.16, 3.06), 0.19 * s, cm['skin'], 8, 6)
    if faction == 'oirat':
        b.rod(pt(0.0, +0.16, 3.16), pt(0.0, +0.16, 3.48), 0.24 * s, 0.10 * s, cm['oirat_grey'], 8)
        # 长矛前指
        b.rod(pt(0.32, -0.95, 2.35), pt(0.32, +2.35, 2.95), 0.045 * s, 0.03 * s, cm['wood_dark'], 6)
    else:
        b.rod(pt(0.0, +0.16, 3.16), pt(0.0, +0.16, 3.48), 0.25 * s, 0.04 * s, cm['ming_gold'], 8)
        b.sphere(pt(0.0, +0.16, 3.50), 0.08 * s, cm['red_band'], 6, 5)
        b.rod(pt(0.32, -0.4, 2.25), pt(0.32, +0.6, 4.45), 0.045 * s, 0.035 * s, cm['wood_dark'], 6)
        b.box(pt(0.32, +0.05, 3.95), (0.08 * s, 1.15 * s, 0.85 * s), cm['red_band'], rot=yaw_rad)


def add_60s_engineer(b, cm, x, y, z_ground, yaw_rad, pose='stand', use_blue=True, yellow_hat=True, height=2.68):
    """70 年代蓝/军绿工装 + 浅黄/白安全帽工程队员（地铁二期/北二环施工队）。"""
    s = height / 2.70
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)

    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)

    tunic = cm['worker70_blue'] if use_blue else cm['worker70_olive']
    hat = cm['helmet_yellow'] if yellow_hat else cm['helmet_white']
    b.rod(pt(-0.14, 0.14, 0.02), pt(-0.13, 0.02, 1.05), 0.10 * s, 0.12 * s, cm['pants_dark'], 8)
    b.rod(pt(0.14, -0.14, 0.02), pt(0.13, 0.02, 1.05), 0.10 * s, 0.12 * s, cm['pants_dark'], 8)
    b.rod(pt(0.0, 0.0, 0.98), pt(0.0, 0.0, 2.06), 0.30 * s, 0.27 * s, tunic, 10)
    b.sphere(pt(0.0, 0.02, 2.34), 0.19 * s, cm['skin'], 8, 6)
    b.sphere(pt(0.0, 0.02, 2.46), 0.23 * s, hat, 8, 6, scale=(1.02, 1.08, 0.72))
    b.rod(pt(0.0, 0.06, 2.38), pt(0.0, 0.06, 2.43), 0.26 * s, 0.26 * s, hat, 8)

    l_sh, r_sh = pt(-0.29, 0.0, 1.98), pt(+0.29, 0.0, 1.98)
    if pose == 'pickaxe':
        b.rod(l_sh, pt(-0.10, 0.36, 2.44), 0.08 * s, 0.07 * s, tunic, 6)
        b.rod(r_sh, pt(+0.12, 0.38, 2.50), 0.08 * s, 0.07 * s, tunic, 6)
        b.rod(pt(0.0, 0.25, 2.20), pt(0.0, 0.70, 2.82), 0.04 * s, 0.04 * s, cm['wood_dark'], 6)
        b.rod(pt(-0.35, 0.72, 2.78), pt(0.35, 0.72, 2.78), 0.05 * s, 0.025 * s, cm['iron_steel'], 6)
    elif pose == 'signal':
        b.rod(l_sh, pt(-0.32, 0.28, 1.55), 0.08 * s, 0.07 * s, tunic, 6)
        b.rod(r_sh, pt(+0.38, 0.34, 2.48), 0.08 * s, 0.07 * s, tunic, 6)
    else:
        b.rod(l_sh, pt(-0.32, 0.26, 1.50), 0.08 * s, 0.07 * s, tunic, 6)
        b.rod(r_sh, pt(+0.32, 0.26, 1.54), 0.08 * s, 0.07 * s, tunic, 6)


def add_wheelbarrow(b, cm, x, y, z_ground, yaw_rad, s=1.0):
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)
    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)
    for sx in (-0.36, 0.36):
        b.rod(pt(sx, -0.55, 1.18), pt(sx * 0.72, 1.45, 0.62), 0.06 * s, 0.06 * s, cm['wood_cedar'], 6)
    for sx in (-0.32, 0.32):
        b.rod(pt(sx, -0.10, 0.02), pt(sx, -0.10, 1.00), 0.05 * s, 0.05 * s, cm['wood_dark'], 6)
    b.rod(pt(-0.08, 0.95, 0.62), pt(0.08, 0.95, 0.62), 0.56 * s, 0.56 * s, cm['wood_dark'], 12)
    b.box(pt(0.0, 0.68, 0.98), (0.95 * s, 1.05 * s, 0.35 * s), cm['wood_plank'], rot=yaw_rad)
    for col_x in (-0.28, 0.0, 0.28):
        b.box(pt(col_x, 0.68, 1.26), (0.24 * s, 0.85 * s, 0.22 * s), cm['brick_debris'], rot=yaw_rad)


def add_field_cannon(b, cm, x, y, z_ground, yaw_rad, s=1.18):
    """明代火器营铜炮/佛郎机炮架（朝向 +Y 局部前方）。"""
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)
    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)
    for sx in (-0.88, 0.88):
        b.rod(pt(sx, 0.0, 0.72), pt(sx + (0.14 if sx > 0 else -0.14), 0.0, 0.72), 0.70 * s, 0.70 * s, cm['wood_dark'], 12)
    b.rod(pt(-0.98, 0.0, 0.72), pt(0.98, 0.0, 0.72), 0.12 * s, 0.12 * s, cm['iron_steel'], 8)
    b.rod(pt(0.0, 0.0, 0.80), pt(0.0, -2.20, 0.18), 0.16 * s, 0.12 * s, cm['wood_cedar'], 8)
    b.rod(pt(0.0, -0.50, 0.98), pt(0.0, 2.25, 1.48), 0.22 * s, 0.14 * s, cm['cannon_bronze'], 12)


def build_cedar_scaffold_segment(b, cm, p0, p1, n_out, z0, z1, levels=4, bay_len=4.2, add_pulley=True):
    """通透细圆杆暖杉木 (#9B7855) 排栅脚手架（全部进 No_Ink_Crowd_Props，绝不发黑糊成铁网！）。"""
    p0 = Vector((p0[0], p0[1], 0.0))
    p1 = Vector((p1[0], p1[1], 0.0))
    n = Vector((n_out[0], n_out[1], 0.0)).normalized()
    tangent = p1 - p0
    total_len = tangent.length
    t_dir = tangent.normalized()
    ang_rot = math.atan2(t_dir.y, t_dir.x)

    n_bays = max(1, int(round(total_len / bay_len)))
    d_in, d_out = 0.45, 2.00

    for i in range(n_bays + 1):
        u = i / n_bays
        base = p0.lerp(p1, u)
        top_extra = 1.2 + 0.3 * ((i % 2) * 0.7)
        for d_off in (d_in, d_out):
            pos = base + n * d_off
            b.rod((pos.x, pos.y, z0), (pos.x, pos.y, z1 + top_extra), 0.115, 0.095, cm['wood_cedar'], 7)

    for lv in range(1, levels + 1):
        lz = z0 + (z1 - z0) * (lv / levels)
        for d_off in (d_in, d_out):
            a_pt = p0 + n * d_off
            b_pt = p1 + n * d_off
            b.rod((a_pt.x, a_pt.y, lz), (b_pt.x, b_pt.y, lz), 0.072, 0.072, cm['wood_cedar'], 6)
        for i in range(n_bays + 1):
            u = i / n_bays
            base = p0.lerp(p1, u)
            pi_pt = base + n * (d_in - 0.12)
            po_pt = base + n * (d_out + 0.22)
            b.rod((pi_pt.x, pi_pt.y, lz), (po_pt.x, po_pt.y, lz), 0.062, 0.062, cm['wood_cedar'], 6)
            ko_pt = base + n * d_out
            b.sphere((ko_pt.x, ko_pt.y, lz), 0.11, cm['wood_dark'], 6, 4)
        if lv >= 2:
            mid = p0.lerp(p1, 0.5) + n * (0.5 * (d_in + d_out))
            b.box((mid.x, mid.y, lz + 0.08), (total_len - 0.2, 0.98, 0.08), cm['wood_plank'], rot=ang_rot)

    for i in range(n_bays):
        if i % 2 == 0:
            pa = p0.lerp(p1, i / n_bays) + n * (d_out + 0.08)
            pb = p0.lerp(p1, (i + 1) / n_bays) + n * (d_out + 0.08)
            b.rod((pa.x, pa.y, z0 + 0.4), (pb.x, pb.y, z1 + 0.4), 0.062, 0.062, cm['wood_cedar'], 6)
            b.rod((pb.x, pb.y, z0 + 0.4), (pa.x, pa.y, z1 + 0.4), 0.062, 0.062, cm['wood_cedar'], 6)

    if add_pulley:
        mid = p0.lerp(p1, 0.5)
        p_in = mid + n * d_in
        p_tip = mid + n * (d_out + 1.55)
        b.rod((p_in.x, p_in.y, z1 + 1.0), (p_tip.x, p_tip.y, z1 + 1.65), 0.085, 0.072, cm['wood_dark'], 6)
        b.sphere((p_tip.x, p_tip.y, z1 + 1.52), 0.22, cm['wood_dark'], 8, 6)
        b.rod((p_tip.x, p_tip.y, z1 + 1.48), (p_tip.x, p_tip.y, z0 + 3.2), 0.032, 0.032, cm['wood_dark'], 5)


def add_retro_truck(b, cm, x, y, z_ground, yaw_rad, s=1.08, is_crane=False):
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)
    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)
    for lx in (-1.28, 1.28):
        for ly in (-2.0, -0.2, 2.2):
            b.rod(pt(lx - 0.18, ly, 0.65), pt(lx + 0.18, ly, 0.65), 0.62 * s, 0.62 * s, cm['tire_dark'], 10)
    b.box(pt(0.0, 0.0, 0.95), (2.4 * s, 6.8 * s, 0.45 * s), cm['tire_dark'], rot=yaw_rad)
    b.box(pt(0.0, 2.3, 1.55), (2.0 * s, 1.8 * s, 0.95 * s), cm['truck_green'], rot=yaw_rad)
    b.box(pt(0.0, 1.0, 2.05), (2.25 * s, 1.5 * s, 1.55 * s), cm['truck_green'], rot=yaw_rad)
    b.box(pt(0.0, 1.78, 2.22), (1.95 * s, 0.12 * s, 0.68 * s), cm['cab_glass'], rot=yaw_rad)
    if not is_crane:
        b.box(pt(0.0, -1.65, 1.68), (2.45 * s, 3.65 * s, 1.05 * s), cm['truck_green'], rot=yaw_rad)
        b.box(pt(0.0, -1.65, 2.28), (2.10 * s, 3.20 * s, 0.45 * s), cm['brick_debris'], rot=yaw_rad)
    else:
        b.box(pt(0.0, -1.5, 1.65), (2.1 * s, 2.2 * s, 0.95 * s), cm['dozer_yellow'], rot=yaw_rad)
        b.rod(pt(0.0, -1.5, 2.2), pt(0.0, -6.5, 10.2), 0.28 * s, 0.18 * s, cm['dozer_yellow'], 6)
        b.rod(pt(0.0, -6.5, 10.2), pt(0.0, -6.5, 4.6), 0.04 * s, 0.04 * s, cm['iron_steel'], 5)
        b.box(pt(0.0, -6.5, 4.3), (0.8 * s, 0.8 * s, 0.6 * s), cm['iron_steel'], rot=yaw_rad)


def add_retro_bulldozer(b, cm, x, y, z_ground, yaw_rad, s=1.12):
    c_y, s_y = cos(yaw_rad), sin(yaw_rad)
    def pt(lx, ly, lz):
        return (x + (lx * c_y - ly * s_y) * s, y + (lx * s_y + ly * c_y) * s, z_ground + lz * s)
    for lx in (-1.35, 1.35):
        b.box(pt(lx, -0.2, 0.62), (0.68 * s, 3.8 * s, 1.05 * s), cm['tire_dark'], rot=yaw_rad)
    b.box(pt(0.0, -0.1, 1.45), (2.1 * s, 3.2 * s, 1.1 * s), cm['dozer_yellow'], rot=yaw_rad)
    b.box(pt(0.0, -0.9, 2.45), (1.75 * s, 1.5 * s, 1.25 * s), cm['dozer_yellow'], rot=yaw_rad)
    b.box(pt(0.0, -0.1, 2.55), (1.45 * s, 0.14 * s, 0.62 * s), cm['cab_glass'], rot=yaw_rad)
    for lx in (-1.05, 1.05):
        b.rod(pt(lx, 0.2, 0.65), pt(lx * 1.15, 2.35, 0.60), 0.12 * s, 0.12 * s, cm['iron_steel'], 6)
    b.box(pt(0.0, 2.45, 0.85), (3.9 * s, 0.48 * s, 1.40 * s), cm['dozer_yellow'], rot=yaw_rad)


def _make_uv_ribbon_mesh(name, col, mat, rings_pts, rings_uv):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new('UVMap')
    v_rows = [[bm.verts.new(p) for p in row] for row in rings_pts]
    for r in range(len(v_rows) - 1):
        for c in range(len(v_rows[r]) - 1):
            f = bm.faces.new((v_rows[r][c], v_rows[r][c + 1], v_rows[r + 1][c + 1], v_rows[r + 1][c]))
            f.smooth = True
            uvs = [rings_uv[r][c], rings_uv[r][c + 1], rings_uv[r + 1][c + 1], rings_uv[r + 1][c]]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def spawn_gongbi_fire_cluster(col, cm, name_prefix, center, radius=4.5, flame_count=12, height_range=(3.8, 8.2)):
    """多层交错朱砂橙红火舌曲面薄片（精确 UV 羽化，严禁使用实心球体或深色方块！）。"""
    cx, cy, cz = center
    objs = []
    for idx in range(flame_count):
        ang = 2.0 * pi * idx / flame_count + 0.35 * sin(idx * 2.1)
        rr = radius * (0.18 + 0.78 * ((idx * 37 % 10) / 10.0))
        fx = cx + rr * cos(ang)
        fy = cy + rr * sin(ang)
        fz = cz + 0.15 * (idx % 3)
        fh = height_range[0] + (height_range[1] - height_range[0]) * ((idx * 19 % 7) / 6.0)
        fw = fh * (0.48 + 0.14 * (idx % 3))

        for plane_i, rot_a in enumerate([idx * 0.75, idx * 0.75 + pi * 0.45]):
            ca, sa = cos(rot_a), sin(rot_a)
            rings_pts, rings_uv = [], []
            n_seg = 6
            for k in range(n_seg + 1):
                v = k / n_seg
                hw = 0.5 * fw * (1.0 - 0.35 * v)
                sway = 0.22 * fw * sin(v * 2.1 * pi + idx)
                wind_x = 0.16 * fh * (v ** 1.3)
                wind_y = 0.14 * fh * (v ** 1.3)
                zz = fz + v * fh
                row_pts, row_uv = [], []
                for u_val in (0.0, 0.5, 1.0):
                    lx = (u_val - 0.5) * 2.0 * hw + sway
                    ly = 0.08 * fw * cos(u_val * pi)
                    row_pts.append((fx + lx * ca - ly * sa + wind_x, fy + lx * sa + ly * ca + wind_y, zz))
                    row_uv.append((u_val, v))
                rings_pts.append(row_pts)
                rings_uv.append(row_uv)
            objs.append(_make_uv_ribbon_mesh(f'{name_prefix}_Flame_{idx}_{plane_i}', col, cm['flame'], rings_pts, rings_uv))
    return objs


def spawn_gongbi_smoke_plume(col, cm, name_prefix, origin, drift_vec=(18.0, 26.0, 22.0),
                             base_w=8.0, top_w=22.0, n_cards=10, mat_override=None):
    """宣纸水墨晕染烟柱（多层交错柔边薄片，零硬边界、零球体）。"""
    ox, oy, oz = origin
    dx, dy, dz = drift_vec
    objs = []
    for idx in range(n_cards):
        t = idx / max(1, n_cards - 1)
        px = ox + dx * t + 1.8 * sin(idx * 1.9)
        py = oy + dy * t + 1.8 * cos(idx * 1.5)
        pz = oz + dz * (t ** 0.85) + 0.9 * sin(idx * 2.3)
        w = base_w + (top_w - base_w) * t
        h = w * (0.72 + 0.15 * (idx % 2))
        mat = mat_override or (cm['smoke_dense'] if t < 0.52 else cm['smoke_light'])

        for sub_i, yaw in enumerate([-0.45 + idx * 0.25, 0.65 + idx * 0.35]):
            ca, sa = cos(yaw), sin(yaw)
            tilt = 0.30 if sub_i == 0 else -0.24
            rings_pts, rings_uv = [], []
            for v in (0.0, 0.5, 1.0):
                row_p, row_u = [], []
                for u in (0.0, 0.5, 1.0):
                    lx = (u - 0.5) * w
                    ly = (v - 0.5) * h * sin(tilt)
                    lz = (v - 0.5) * h * cos(tilt)
                    row_p.append((px + lx * ca - ly * sa, py + lx * sa + ly * ca, pz + lz))
                    row_u.append((u, v))
                rings_pts.append(row_p)
                rings_uv.append(row_u)
            objs.append(_make_uv_ribbon_mesh(f'{name_prefix}_Smoke_{idx}_{sub_i}', col, mat, rings_pts, rings_uv))
    return objs
