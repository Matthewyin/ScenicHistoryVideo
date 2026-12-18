"""工笔沙盘底座。单位为米，北向 +Y，东向 +X。"""
import math
from math import atan2, cos, pi, sin, sqrt
from pathlib import Path

import bpy
import bmesh
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TAU = math.tau
PAPER_HEX = '#F6EFE2'
INK_LINE_HEX = '#2E2823'

# 低饱和矿物工笔设色色板
GONGBI_PALETTE = {
    'brick':           ('#A89E8E', '#B8AE9E', 0.94),
    'brick_dark':      ('#948A7A', '#A79D8D', 0.95),
    'stone':           ('#F0E9DA', '#F7F2E6', 0.90),
    'stone_side':      ('#D4CCB9', '#E2DBC9', 0.93),
    'tunnel':          ('#56514A', '#69635B', 0.96),
    'grey_tile':       ('#6B7981', '#7D8C94', 0.90),
    'green_tile':      ('#487B69', '#5D917E', 0.86),
    'yellow_tile':     ('#C99A36', '#DDA944', 0.80),  # 1797 西侧黄琉璃御碑亭专用御用黄瓦
    'yellow_ridge':    ('#D6AC46', '#E8BF5A', 0.78),
    'gold_ridge':      ('#BE944A', '#D2A960', 0.84),
    'red':             ('#B2513E', '#C46451', 0.88),
    'red_dark':        ('#913E30', '#A34E3F', 0.90),
    'wall_red':        ('#AC4F3F', '#BD6151', 0.92),
    'lattice':         ('#543B31', '#6B4D41', 0.92),
    'teal':            ('#538A7D', '#679F92', 0.88),
    'blue':            ('#4B6B88', '#60819E', 0.88),
    'gold':            ('#BD944A', '#D1A95E', 0.85),
    'gold_frieze':     ('#BA934F', '#CCA663', 0.88),
    'win_dark':        ('#3A3E43', '#4B5056', 0.96),
    'road_stone':      ('#DDD5C3', '#EAE3D3', 0.95),
    'courtyard_stone': ('#D8D0BE', '#E5DDCC', 0.95),
    'stele_stone':     ('#CBC3B1', '#DAD2C0', 0.88),
    'wood_gate':       ('#7D3227', '#923E31', 0.90),
    'water':           ('#6B9396', '#7DA4A6', 0.74),
}


def rgb(hex_color):
    """十六进制 sRGB 转为 Blender 线性 RGB 三元组。"""
    if isinstance(hex_color, tuple):
        return hex_color
    h = hex_color.lstrip('#')
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def get_collection(scene, name):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)
    return col


def aim(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()


def pose_to_cam(focus, dist, el_deg, az_deg=0.0):
    """相机极坐标定位：az=0 位于正北 (+Y) 朝南望；az>0 偏东 (+X)；az<0 偏西 (-X)；az=180 位于正南 (-Y) 朝北望。"""
    el = math.radians(el_deg)
    az = math.radians(az_deg)
    direction = Vector((
        math.sin(az) * math.cos(el),
        math.cos(az) * math.cos(el),
        math.sin(el),
    ))
    pos = Vector(focus) + direction * dist
    return pos, Vector(focus)


def project_anchors(scene, cam, anchor_dict):
    """按当前相机矩阵投影关键构件三维世界坐标到画幅像素与归一化坐标。"""
    w = scene.render.resolution_x
    h = scene.render.resolution_y
    res = {}
    for k, pos in anchor_dict.items():
        q = world_to_camera_view(scene, cam, Vector(pos))
        res[k] = {
            'px': [round(q.x * w, 2), round((1.0 - q.y) * h, 2)],
            'norm': [round(q.x, 4), round(1.0 - q.y, 4)],
            'depth': round(q.z, 2),
        }
    return res


def gongbi_material(name, hex1, hex2=None, roughness=0.92, grain=1.6, paper_tint=0.06, emission=0.22):
    m = bpy.data.materials.new(name)
    c1 = rgb(hex1)
    c2 = rgb(hex2 or hex1)
    m.diffuse_color = (*c1, 1.0)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = roughness
    p.inputs['Metallic'].default_value = 0.0
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = 0.06
    nt.links.new(p.outputs['BSDF'], out.inputs['Surface'])

    geom = nt.nodes.new('ShaderNodeNewGeometry')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = grain
    noise.inputs['Detail'].default_value = 4.0
    nt.links.new(geom.outputs['Position'], noise.inputs['Vector'])

    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*c1, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (*c2, 1.0)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])

    paper_mix = nt.nodes.new('ShaderNodeMix')
    paper_mix.data_type = 'RGBA'
    paper_mix.blend_type = 'MIX'
    paper_mix.inputs['Factor'].default_value = paper_tint
    nt.links.new(ramp.outputs['Color'], paper_mix.inputs['A'])
    paper_mix.inputs['B'].default_value = (*rgb(PAPER_HEX), 1.0)

    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 6
    ao.inputs['Distance'].default_value = 2.0
    ao_ramp = nt.nodes.new('ShaderNodeValToRGB')
    ao_ramp.color_ramp.elements[0].position = 0.10
    ao_ramp.color_ramp.elements[0].color = (0.83, 0.81, 0.78, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.86
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs['AO'], ao_ramp.inputs['Fac'])

    ao_mul = nt.nodes.new('ShaderNodeMix')
    ao_mul.data_type = 'RGBA'
    ao_mul.blend_type = 'MULTIPLY'
    ao_mul.inputs['Factor'].default_value = 0.50
    nt.links.new(paper_mix.outputs['Result'], ao_mul.inputs['A'])
    nt.links.new(ao_ramp.outputs['Color'], ao_mul.inputs['B'])

    nt.links.new(ao_mul.outputs['Result'], p.inputs['Base Color'])
    if 'Emission Color' in p.inputs:
        nt.links.new(ao_mul.outputs['Result'], p.inputs['Emission Color'])
        p.inputs['Emission Strength'].default_value = emission
    return m


def make_soft_gongbi_mat(name, hex1, hex2=None, roughness=0.90, emission=0.22, ao_dark=0.80):
    """免粗墨线微缩物件/人物/脚手架柔光工笔淡彩材质。"""
    m = bpy.data.materials.new(name)
    c1 = rgb(hex1)
    c2 = rgb(hex2 or hex1)
    m.diffuse_color = (*c1, 1.0)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = roughness
    p.inputs['Metallic'].default_value = 0.0
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = 0.05
    nt.links.new(p.outputs['BSDF'], out.inputs['Surface'])

    geom = nt.nodes.new('ShaderNodeNewGeometry')
    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 2.4
    noise.inputs['Detail'].default_value = 3.5
    nt.links.new(geom.outputs['Position'], noise.inputs['Vector'])

    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*c1, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (*c2, 1.0)
    nt.links.new(noise.outputs['Fac'], ramp.inputs['Fac'])

    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 4
    ao.inputs['Distance'].default_value = 1.2
    ao_r = nt.nodes.new('ShaderNodeValToRGB')
    ao_r.color_ramp.elements[0].position = 0.1
    ao_r.color_ramp.elements[0].color = (ao_dark, ao_dark * 0.98, ao_dark * 0.95, 1.0)
    ao_r.color_ramp.elements[1].position = 0.85
    ao_r.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs['AO'], ao_r.inputs['Fac'])

    mul = nt.nodes.new('ShaderNodeMix')
    mul.data_type = 'RGBA'
    mul.blend_type = 'MULTIPLY'
    mul.inputs['Factor'].default_value = 0.48
    nt.links.new(ramp.outputs['Color'], mul.inputs['A'])
    nt.links.new(ao_r.outputs['Color'], mul.inputs['B'])

    nt.links.new(mul.outputs['Result'], p.inputs['Base Color'])
    if 'Emission Color' in p.inputs:
        nt.links.new(mul.outputs['Result'], p.inputs['Emission Color'])
        p.inputs['Emission Strength'].default_value = emission
    return m


def build_gongbi_materials():
    m = {}
    for key, (c1, c2, rough) in GONGBI_PALETTE.items():
        m[key] = gongbi_material(f'Gongbi_{key}', c1, c2, roughness=rough)
    m['map_base'] = gongbi_material('Gongbi_paper_plain', PAPER_HEX, '#EFE6D5', roughness=0.96)
    return m


def build_map_ground(scene, map_image_path, meta, outer_hex=PAPER_HEX):
    """按本片米制标定挂载古图，外缘渐隐至宣纸底色。"""
    img_w = meta['width']
    img_h = meta['height']
    x0_px = meta['X0_PX']
    y_wall_px = meta['Y_WALL_PX']
    y_wall_w = meta['Y_WALL_WORLD']
    mpp = meta['MPP']

    map_x_min = (0.0 - x0_px) * mpp
    map_x_max = (img_w - x0_px) * mpp
    map_y_max = y_wall_w + y_wall_px * mpp
    map_y_min = y_wall_w - (img_h - y_wall_px) * mpp

    col = get_collection(scene, 'Qianlong_Ground')
    paper_lin = rgb(outer_hex)

    m_outer = bpy.data.materials.new('Qianlong_Outer_Paper')
    nt_o = m_outer.node_tree
    nt_o.nodes.clear()
    out_o = nt_o.nodes.new('ShaderNodeOutputMaterial')
    p_o = nt_o.nodes.new('ShaderNodeBsdfPrincipled')
    p_o.inputs['Base Color'].default_value = (*paper_lin, 1.0)
    p_o.inputs['Roughness'].default_value = 0.98
    if 'Specular IOR Level' in p_o.inputs:
        p_o.inputs['Specular IOR Level'].default_value = 0.0
    if 'Emission Color' in p_o.inputs:
        p_o.inputs['Emission Color'].default_value = (*paper_lin, 1.0)
        p_o.inputs['Emission Strength'].default_value = 0.25
    nt_o.links.new(p_o.outputs['BSDF'], out_o.inputs['Surface'])

    bo = Batch()
    bo.box((0.0, 0.0, -0.06), (3400.0, 3400.0, 0.04), m_outer)
    bo.out(scene, 'Ground_Outer_Paper', col)

    img = bpy.data.images.load(str(map_image_path), check_existing=True)
    img.colorspace_settings.name = 'sRGB'

    m_map = bpy.data.materials.new('Qianlong_Desheng_Map')
    nt = m_map.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    p = nt.nodes.new('ShaderNodeBsdfPrincipled')
    p.inputs['Roughness'].default_value = 0.96
    if 'Specular IOR Level' in p.inputs:
        p.inputs['Specular IOR Level'].default_value = 0.03
    nt.links.new(p.outputs['BSDF'], out.inputs['Surface'])

    tex_coord = nt.nodes.new('ShaderNodeTexCoord')
    tex_img = nt.nodes.new('ShaderNodeTexImage')
    tex_img.image = img
    tex_img.extension = 'EXTEND'
    nt.links.new(tex_coord.outputs['UV'], tex_img.inputs['Vector'])

    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tex_coord.outputs['UV'], sep.inputs['Vector'])

    def edge_ramp(sock_in, lo, hi):
        r = nt.nodes.new('ShaderNodeValToRGB')
        cr = r.color_ramp
        cr.elements[0].position = 0.0
        cr.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        e1 = cr.elements.new(lo)
        e1.color = (1.0, 1.0, 1.0, 1.0)
        e2 = cr.elements.new(hi)
        e2.color = (1.0, 1.0, 1.0, 1.0)
        cr.elements[3].position = 1.0
        cr.elements[3].color = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(sock_in, r.inputs['Fac'])
        return r.outputs['Color']

    rx = edge_ramp(sep.outputs['X'], 0.04, 0.96)
    ry = edge_ramp(sep.outputs['Y'], 0.05, 0.95)
    mul_mask = nt.nodes.new('ShaderNodeMath')
    mul_mask.operation = 'MULTIPLY'
    nt.links.new(rx, mul_mask.inputs[0])
    nt.links.new(ry, mul_mask.inputs[1])

    mix_edge = nt.nodes.new('ShaderNodeMix')
    mix_edge.data_type = 'RGBA'
    mix_edge.inputs['A'].default_value = (*paper_lin, 1.0)
    nt.links.new(mul_mask.outputs['Value'], mix_edge.inputs['Factor'])
    nt.links.new(tex_img.outputs['Color'], mix_edge.inputs['B'])

    nt.links.new(mix_edge.outputs['Result'], p.inputs['Base Color'])
    if 'Emission Color' in p.inputs:
        nt.links.new(mix_edge.outputs['Result'], p.inputs['Emission Color'])
        p.inputs['Emission Strength'].default_value = 0.25

    mesh = bpy.data.meshes.new('Ground_Qianlong_Desheng_Mesh')
    bm = bmesh.new()
    v0 = bm.verts.new((map_x_min, map_y_min, 0.0))
    v1 = bm.verts.new((map_x_max, map_y_min, 0.0))
    v2 = bm.verts.new((map_x_max, map_y_max, 0.0))
    v3 = bm.verts.new((map_x_min, map_y_max, 0.0))
    face = bm.faces.new((v0, v1, v2, v3))
    uv_layer = bm.loops.layers.uv.new('UVMap')
    for loop, uv in zip(face.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        loop[uv_layer].uv = uv
    bm.to_mesh(mesh)
    bm.free()

    map_obj = bpy.data.objects.new('Ground_Qianlong_Desheng', mesh)
    map_obj.data.materials.append(m_map)
    col.objects.link(map_obj)
    return map_obj


def setup_world_and_lighting(scene, mode='bright'):
    if mode == 'battle':
        h_hex, z_hex = '#EFE6D6', '#E4DAC8'
        sun_e, sun_col, fill_e = 2.35, '#FFF6E4', 320000.0
    elif mode == 'overcast':
        h_hex, z_hex = '#EAE3D5', '#DFD9CE'
        sun_e, sun_col, fill_e = 1.95, '#FFF5E6', 360000.0
    else:
        h_hex, z_hex = PAPER_HEX, '#EFE6D5'
        sun_e, sun_col, fill_e = 2.65, '#FFFBF0', 350000.0

    w = bpy.data.worlds.new('Gongbi_Paper_World')
    scene.world = w
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    bg.inputs['Strength'].default_value = 1.05
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*rgb(h_hex), 1.0)
    ramp.color_ramp.elements[1].position = 0.65
    ramp.color_ramp.elements[1].color = (*rgb(z_hex), 1.0)
    nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

    col = get_collection(scene, 'Gongbi_Lights')
    sun_data = bpy.data.lights.new('Gongbi_Sun', type='SUN')
    sun_data.energy = sun_e
    sun_data.color = rgb(sun_col)
    sun_data.angle = math.radians(15.0)
    sun_obj = bpy.data.objects.new('Gongbi_Sun', sun_data)
    # 东偏北侧顺光，清晰照亮北箭楼箭窗、东单闸楼与马蹄形瓮城层次
    sun_obj.location = (180.0, 220.0, 230.0)
    aim(sun_obj, (0.0, 65.0, 10.0))
    col.objects.link(sun_obj)

    area_data = bpy.data.lights.new('Gongbi_SkyFill', type='AREA')
    area_data.energy = fill_e
    area_data.color = rgb('#F5F4EE')
    area_data.size = 280.0
    area_obj = bpy.data.objects.new('Gongbi_SkyFill', area_data)
    area_obj.location = (-160.0, -80.0, 230.0)
    aim(area_obj, (0.0, 65.0, 10.0))
    col.objects.link(area_obj)
    return sun_data, area_data


def _exclude_collection_in_layer(layer_col, target_name):
    if layer_col.collection.name == target_name:
        layer_col.exclude = True
        return
    for ch in layer_col.children:
        _exclude_collection_in_layer(ch, target_name)


def setup_freestyle_ink(scene, line_collections, thickness=1.15):
    """双 ViewLayer Freestyle 合成方案（Blender 5.2）：
    - ViewLayer：全集合 Cycles Metal GPU 主美层（关闭 Freestyle）；
    - InkLayer：仅对古建主体集合勾勒古墨线（#2E2823, 1.15px），排除 FX_Transparent 防止半透明火烟遮断墨线；
    - No_Ink_Crowd_Props 集合不在 Ink_Outline_Group 内，故人物/脚手架/车辆/路面/桥面零粗黑墨线！
    """
    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = 'ABSOLUTE'
    scene.render.line_thickness = thickness
    scene.render.use_compositing = True

    main_vl = scene.view_layers[0]
    main_vl.use_freestyle = False

    ink_vl = scene.view_layers.get('InkLayer') or scene.view_layers.new('InkLayer')
    ink_vl.use_freestyle = True
    ink_vl.samples = 1
    if hasattr(ink_vl, 'cycles') and hasattr(ink_vl.cycles, 'use_denoising'):
        ink_vl.cycles.use_denoising = False

    _exclude_collection_in_layer(ink_vl.layer_collection, 'FX_Transparent')

    fs = ink_vl.freestyle_settings
    fs.mode = 'EDITOR'
    fs.as_render_pass = True
    fs.crease_angle = math.radians(138.0)
    fs.use_culling = True

    while len(fs.linesets) > 0:
        fs.linesets.remove(fs.linesets[0])

    ink_group = get_collection(scene, 'Ink_Outline_Group')
    for sub_col in line_collections:
        if sub_col.name not in ink_group.children:
            ink_group.children.link(sub_col)

    ls = fs.linesets.new('Gongbi_Ink_Lines')
    ls.select_silhouette = True
    ls.select_border = False
    ls.select_crease = True
    ls.select_contour = True
    ls.select_external_contour = True
    ls.select_edge_mark = False
    ls.select_material_boundary = False
    ls.select_suggestive_contour = False
    ls.select_ridge_valley = False
    ls.select_by_visibility = True
    ls.visibility = 'VISIBLE'
    ls.select_by_collection = True
    ls.collection = ink_group
    ls.collection_negation = 'INCLUSIVE'

    style = ls.linestyle
    style.color = rgb(INK_LINE_HEX)
    style.alpha = 0.88
    style.thickness = thickness
    style.thickness_position = 'CENTER'
    style.caps = 'ROUND'
    style.use_chaining = True
    style.chaining = 'PLAIN'
    style.use_same_object = True

    nt = bpy.data.node_groups.new('Gongbi_CompTree', 'CompositorNodeTree')
    scene.compositing_node_group = nt
    nt.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')

    rl_main = nt.nodes.new('CompositorNodeRLayers')
    rl_main.layer = main_vl.name
    rl_ink = nt.nodes.new('CompositorNodeRLayers')
    rl_ink.layer = ink_vl.name

    alpha_over = nt.nodes.new('CompositorNodeAlphaOver')
    alpha_over.inputs['Factor'].default_value = 1.0
    out_node = nt.nodes.new('NodeGroupOutput')

    nt.links.new(rl_main.outputs['Image'], alpha_over.inputs['Background'])
    nt.links.new(rl_ink.outputs['Freestyle'], alpha_over.inputs['Foreground'])
    nt.links.new(alpha_over.outputs['Image'], out_node.inputs['Image'])


def setup_cycles_render(scene, width=1008, height=962, samples=20, fps=15, img_fmt='PNG'):
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = (dev.type == 'METAL')
    if not any(d.use and d.type == 'METAL' for d in prefs.devices):
        raise RuntimeError('未检测到 Metal 设备')
    scene.cycles.device = 'GPU'
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    if hasattr(scene.cycles, 'denoiser'):
        scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.max_bounces = 10
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 64

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    if img_fmt == 'JPEG':
        scene.render.image_settings.file_format = 'JPEG'
        scene.render.image_settings.quality = 94
        scene.render.image_settings.color_mode = 'RGB'
    else:
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGB'
        scene.render.image_settings.color_depth = '8'

    scene.view_settings.view_transform = 'AgX'
    for look_name in ('AgX - Base Contrast', 'None'):
        try:
            scene.view_settings.look = look_name
            break
        except TypeError:
            continue
    scene.view_settings.exposure = 0.10


def make_camera(scene, name, lens=45.0, shift_y=-0.02):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.sensor_height = 36.0
    cam_data.sensor_fit = 'VERTICAL'
    cam_data.clip_start = 1.5
    cam_data.clip_end = 4000.0
    cam_data.shift_y = shift_y
    cam_obj = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    return cam_obj


def _iter_fcurves(act):
    fcurves = getattr(act, 'fcurves', None)
    if fcurves is not None:
        for fc in fcurves:
            yield fc
        return
    if hasattr(act, 'layers'):
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        yield fc


def set_bezier(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return
    for fc in _iter_fcurves(obj.animation_data.action):
        if fc.data_path != 'hide_render':
            for kp in fc.keyframe_points:
                kp.interpolation = 'BEZIER'
                kp.easing = 'AUTO'


def set_hide_render_constant(obj):
    if not obj.animation_data or not obj.animation_data.action:
        return
    for fc in _iter_fcurves(obj.animation_data.action):
        if fc.data_path == 'hide_render':
            for kp in fc.keyframe_points:
                kp.interpolation = 'CONSTANT'


def key_cam_poses(cam_obj, poses):
    """poses: list of (frame, focus, dist, el, az[, lens])"""
    for item in poses:
        f, foc, dist, el, az = item[:5]
        pos, tgt = pose_to_cam(foc, dist, el, az)
        cam_obj.location = pos
        aim(cam_obj, tgt)
        cam_obj.keyframe_insert(data_path='location', frame=f)
        cam_obj.keyframe_insert(data_path='rotation_euler', frame=f)
        if len(item) > 5:
            cam_obj.data.lens = item[5]
            cam_obj.data.keyframe_insert(data_path='lens', frame=f)
    set_bezier(cam_obj)


def key_visibility(obj, ranges, max_frame=240):
    """ranges: list of (frame, hide_render_bool)，强制 CONSTANT 插值杜绝半隐线框。"""
    for f, h in ranges:
        obj.hide_render = h
        obj.keyframe_insert(data_path='hide_render', frame=f)
    obj.keyframe_insert(data_path='hide_render', frame=max_frame)
    set_hide_render_constant(obj)


def key_sink_away(obj, f_start, f_end, sink_z=-24.0, scale_end=(0.98, 0.98, 0.02), max_frame=240):
    """原地压降收缩拆除，末帧瞬间下沉至 z <= -20m 并用 CONSTANT 切 hide_render=True，彻底杜绝地下白色线框！"""
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.hide_render = False
    obj.keyframe_insert(data_path='location', frame=0)
    obj.keyframe_insert(data_path='scale', frame=0)
    obj.keyframe_insert(data_path='hide_render', frame=0)
    obj.keyframe_insert(data_path='location', frame=f_start)
    obj.keyframe_insert(data_path='scale', frame=f_start)
    obj.keyframe_insert(data_path='hide_render', frame=f_start)
    f_pre = max(f_start + 1, f_end - 1)
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = scale_end
    obj.keyframe_insert(data_path='location', frame=f_pre)
    obj.keyframe_insert(data_path='scale', frame=f_pre)
    obj.location = (0.0, 0.0, min(sink_z, -20.5))
    obj.scale = scale_end
    obj.keyframe_insert(data_path='location', frame=f_end)
    obj.keyframe_insert(data_path='scale', frame=f_end)
    obj.hide_render = True
    obj.keyframe_insert(data_path='hide_render', frame=f_end)
    obj.keyframe_insert(data_path='hide_render', frame=max_frame)
    set_bezier(obj)
    set_hide_render_constant(obj)


def key_rise_reveal(obj, f_start, f_end, start_z=0.0, start_scale=(0.98, 0.98, 0.02), max_frame=240):
    """自地面 z=0 以 Z 缩放平滑拔升（零地下穿出），f_start 前 CONSTANT 隐藏。"""
    obj.location = (0.0, 0.0, start_z)
    obj.scale = start_scale
    obj.hide_render = True
    obj.keyframe_insert(data_path='location', frame=0)
    obj.keyframe_insert(data_path='scale', frame=0)
    obj.keyframe_insert(data_path='hide_render', frame=0)
    if f_start > 1:
        obj.keyframe_insert(data_path='location', frame=f_start - 1)
        obj.keyframe_insert(data_path='scale', frame=f_start - 1)
        obj.keyframe_insert(data_path='hide_render', frame=f_start - 1)
    obj.hide_render = False
    obj.keyframe_insert(data_path='hide_render', frame=f_start)
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.keyframe_insert(data_path='location', frame=f_end)
    obj.keyframe_insert(data_path='scale', frame=f_end)
    obj.keyframe_insert(data_path='hide_render', frame=max_frame)
    set_bezier(obj)
    set_hide_render_constant(obj)


def key_rise_and_strike(obj, f_rise0, f_rise1, f_strike0, f_strike1, sink_z=-24.0, max_frame=240):
    """先拔升立架，完工后压降撤架并下沉 CONSTANT 隐藏（零地下线框）。"""
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (0.98, 0.98, 0.02)
    obj.hide_render = True
    obj.keyframe_insert(data_path='location', frame=0)
    obj.keyframe_insert(data_path='scale', frame=0)
    obj.keyframe_insert(data_path='hide_render', frame=0)
    if f_rise0 > 1:
        obj.keyframe_insert(data_path='location', frame=f_rise0 - 1)
        obj.keyframe_insert(data_path='scale', frame=f_rise0 - 1)
        obj.keyframe_insert(data_path='hide_render', frame=f_rise0 - 1)
    obj.hide_render = False
    obj.keyframe_insert(data_path='hide_render', frame=f_rise0)
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    obj.keyframe_insert(data_path='location', frame=f_rise1)
    obj.keyframe_insert(data_path='scale', frame=f_rise1)
    obj.keyframe_insert(data_path='location', frame=f_strike0)
    obj.keyframe_insert(data_path='scale', frame=f_strike0)
    obj.keyframe_insert(data_path='hide_render', frame=f_strike0)
    f_pre = max(f_strike0 + 1, f_strike1 - 1)
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (0.98, 0.98, 0.02)
    obj.keyframe_insert(data_path='location', frame=f_pre)
    obj.keyframe_insert(data_path='scale', frame=f_pre)
    obj.location = (0.0, 0.0, min(sink_z, -20.5))
    obj.keyframe_insert(data_path='location', frame=f_strike1)
    obj.keyframe_insert(data_path='scale', frame=f_strike1)
    obj.hide_render = True
    obj.keyframe_insert(data_path='hide_render', frame=f_strike1)
    obj.keyframe_insert(data_path='hide_render', frame=max_frame)
    set_bezier(obj)
    set_hide_render_constant(obj)


def key_move_path(obj, waypoints, max_frame=240):
    """waypoints: list of (frame, (x, y, z))"""
    for f, loc in waypoints:
        obj.location = loc
        obj.keyframe_insert(data_path='location', frame=f)
    set_bezier(obj)


# ==============================================================================
# 参数化几何构建器 Batch 与中式古建屋顶/城墙构件原语
# ==============================================================================
class Batch:
    def __init__(self):
        self.v, self.f, self.ids, self.s, self.ms = [], [], [], [], []

    def add(self, vs, fs, m, smooth=False):
        if m not in self.ms:
            self.ms.append(m)
        idx = self.ms.index(m)
        i = len(self.v)
        self.v.extend(vs)
        self.f.extend([tuple(i + j for j in f) for f in fs])
        self.ids.extend([idx] * len(fs))
        self.s.extend([smooth] * len(fs))

    def box(self, p, d, m, rot=0.0):
        x, y, z = p
        X, Y, Z = d[0] / 2.0, d[1] / 2.0, d[2] / 2.0
        c, s = cos(rot), sin(rot)
        vs = [(x + u * c - v * s, y + u * s + v * c, z + q)
              for q in (-Z, Z)
              for u, v in [(-X, -Y), (X, -Y), (X, Y), (-X, Y)]]
        self.add(vs, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
                      (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)

    def box_tapered(self, cx, cy, z0, wb, db, wt, dt, h, m, rot=0.0):
        c, s = cos(rot), sin(rot)
        pts = []
        for zz, ww, dd in [(z0, wb / 2.0, db / 2.0), (z0 + h, wt / 2.0, dt / 2.0)]:
            for u, v in [(-ww, -dd), (ww, -dd), (ww, dd), (-ww, dd)]:
                pts.append((cx + u * c - v * s, cy + u * s + v * c, zz))
        self.add(pts, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
                       (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], m)

    def rod(self, a, b, r, rr, m, k=10, smooth=True):
        a, b = Vector(a), Vector(b)
        d = b - a
        if d.length < 1e-6:
            return
        w = d.normalized()
        ref = Vector((0.15, 1.0, 0.0)) if abs(w.z) > 0.9 else Vector((0.0, 0.0, 1.0))
        u = w.cross(ref).normalized()
        v = w.cross(u).normalized()
        vs = [tuple(p + rad * (u * cos(TAU * j / k) + v * sin(TAU * j / k)))
              for p, rad in [(a, r), (b, rr)] for j in range(k)]
        fs = [tuple(reversed(range(k))), tuple(range(k, 2 * k))]
        fs += [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)]
        self.add(vs, fs, m, smooth)

    def tube(self, points, r, m, k=6, smooth=True):
        for a, b in zip(points, points[1:]):
            self.rod(a, b, r, r, m, k, smooth)

    def lathe(self, x, y, z, profile, m, n=24, smooth=True):
        # 零半径端点只用一个顶点，避免端盖四边形折成零面积三角形。
        vs, fs, rings = [], [], []
        for r,h in profile:
            ring=[]
            for i in range(n if r else 1):
                ring.append(len(vs))
                vs.append((x+r*cos(i*TAU/n), y+r*sin(i*TAU/n), z+h))
            rings.append(ring if r else ring*n)
        for a,b in zip(rings,rings[1:]):
            for i in range(n):
                j=(i+1)%n
                face=tuple(dict.fromkeys((a[i],a[j],b[j],b[i])))
                if len(face)>=3:
                    fs.append(face)
        self.add(vs, fs, m, smooth)

    def sphere(self, center, radius, m, u_seg=14, v_seg=10, scale=(1.0, 1.0, 1.0)):
        cx, cy, cz = center
        sx, sy, sz = scale
        vs = []
        for j in range(v_seg + 1):
            phi = pi * j / v_seg
            for i in range(u_seg):
                th = TAU * i / u_seg
                vs.append((
                    cx + radius * sx * sin(phi) * cos(th),
                    cy + radius * sy * sin(phi) * sin(th),
                    cz + radius * sz * cos(phi),
                ))
        fs = []
        for j in range(v_seg):
            for i in range(u_seg):
                ni = (i + 1) % u_seg
                a = j * u_seg + i
                b = j * u_seg + ni
                c = (j + 1) * u_seg + ni
                d = (j + 1) * u_seg + i
                if j == 0:
                    fs.append((a, c, d))
                elif j == v_seg - 1:
                    fs.append((a, b, d))
                else:
                    fs.append((a, b, c, d))
        self.add(vs, fs, m, True)

    def waist_eave_roof(self, x, y, base_z, w, d, inner_w, inner_d, lift,
                        tile_mat, trim_mat, ridge_mat, soffit_mat=None,
                        ribs=None, upturn=0.65, trim_rows=2):
        bx, by = w * 0.5, d * 0.5
        ix, iy = inner_w * 0.5, inner_d * 0.5
        if soffit_mat:
            self.box((x, y, base_z - 0.14), (w - 0.4, d - 0.4, 0.24), soffit_mat)

        nt, nu = 6, 16
        for side in (-1, 1):
            def pt_fb(u, t):
                hx = bx + (ix - bx) * t
                lx = u * hx
                ly = side * (by + (iy - by) * t)
                lz = base_z + lift * (0.45 * t + 0.55 * t * t) + upturn * (abs(u) ** 5) * ((1.0 - t) ** 2)
                return (x + lx, y + ly, lz)

            for j in range(nt):
                t0, t1 = j / nt, (j + 1) / nt
                for k in range(nu):
                    u0, u1 = -1.0 + 2.0 * k / nu, -1.0 + 2.0 * (k + 1) / nu
                    is_trim = (j < trim_rows) or (k < 1) or (k >= nu - 1)
                    face = (0, 1, 2, 3) if side == -1 else (0, 3, 2, 1)
                    self.add([pt_fb(u0, t0), pt_fb(u1, t0), pt_fb(u1, t1), pt_fb(u0, t1)],
                             [face], trim_mat if is_trim else tile_mat, True)

            nrib = ribs or max(18, int(w * 2.0))
            for j in range(nrib):
                u = -1.0 + 2.0 * j / max(1, nrib - 1)
                is_edge = (j < 2) or (j >= nrib - 2)
                self.tube([pt_fb(u, k / 5.0) for k in range(3)], 0.052, trim_mat, 5)
                self.tube([pt_fb(u, k / 5.0) for k in range(2, 6)], 0.048, trim_mat if is_edge else tile_mat, 5)
            for q in (-1, 1):
                self.tube([pt_fb(q, k / 5.0) for k in range(6)], 0.11, ridge_mat, 6)

        ns = 10
        for q in (-1, 1):
            def pt_lr(v, t):
                hy = by + (iy - by) * t
                lx = q * (bx + (ix - bx) * t)
                ly = v * hy
                lz = base_z + lift * (0.45 * t + 0.55 * t * t) + upturn * (abs(v) ** 4) * ((1.0 - t) ** 2)
                return (x + lx, y + ly, lz)

            for j in range(nt):
                t0, t1 = j / nt, (j + 1) / nt
                for k in range(ns):
                    v0, v1 = -1.0 + 2.0 * k / ns, -1.0 + 2.0 * (k + 1) / ns
                    is_trim = (j < trim_rows) or (k < 1) or (k >= ns - 1)
                    face = (0, 1, 2, 3) if q == 1 else (0, 3, 2, 1)
                    self.add([pt_lr(v0, t0), pt_lr(v1, t0), pt_lr(v1, t1), pt_lr(v0, t1)],
                             [face], trim_mat if is_trim else tile_mat, True)
            nrib_s = max(10, int(d * 1.6))
            for j in range(nrib_s):
                v = -1.0 + 2.0 * j / max(1, nrib_s - 1)
                is_edge = (j < 1) or (j >= nrib_s - 1)
                self.tube([pt_lr(v, k / 5.0) for k in range(3)], 0.048, trim_mat, 5)
                self.tube([pt_lr(v, k / 5.0) for k in range(2, 6)], 0.045, trim_mat if is_edge else tile_mat, 5)

    def xieshan_roof(self, x, y, base_z, w, d, lift, tile_mat, trim_mat, ridge_mat,
                     gable_mat=None, soffit_mat=None, ribs=None, upturn=0.72,
                     rot=0.0, trim_rows=2):
        c_r, s_r = cos(rot), sin(rot)

        def to_world(lx, ly, lz):
            return (x + lx * c_r - ly * s_r, y + lx * s_r + ly * c_r, lz)

        bx, by = w * 0.5, d * 0.5
        gx = max(0.5, bx - d * 0.21)
        t_split = 0.42
        y_split = by * (1.0 - t_split)
        z_split = base_z + lift * (0.42 * t_split + 0.58 * t_split * t_split)

        if soffit_mat:
            self.box((x, y, base_z - 0.14), (w - 0.35, d - 0.35, 0.24), soffit_mat, rot=rot)

        def pt(u, t, side):
            if t <= t_split:
                frac = t / t_split
                half_x = bx + (gx - bx) * frac
                up_f = upturn * (abs(u) ** 5) * ((1.0 - frac) ** 2)
            else:
                half_x = gx
                up_f = 0.0
            lx = u * half_x
            ly = side * by * (1.0 - t)
            lz = base_z + lift * (0.42 * t + 0.58 * t * t) + up_f
            return to_world(lx, ly, lz)

        t_steps = [0.0, 0.14, 0.28, t_split, 0.57, 0.72, 0.86, 1.0]
        nu = 16
        for side in (-1, 1):
            for j in range(len(t_steps) - 1):
                t0, t1 = t_steps[j], t_steps[j + 1]
                for k in range(nu):
                    u0, u1 = -1.0 + 2.0 * k / nu, -1.0 + 2.0 * (k + 1) / nu
                    is_trim = (j < trim_rows) or (k < 1) or (k >= nu - 1)
                    mat_use = trim_mat if is_trim else tile_mat
                    verts = [pt(u0, t0, side), pt(u1, t0, side), pt(u1, t1, side), pt(u0, t1, side)]
                    face = (0, 1, 2, 3) if side == -1 else (0, 3, 2, 1)
                    self.add(verts, [face], mat_use, True)

            nrib = ribs or max(18, int(w * 2.0))
            for j in range(nrib):
                u = -1.0 + 2.0 * j / max(1, nrib - 1)
                is_edge_rib = (j < 2) or (j >= nrib - 2)
                self.tube([pt(u, t_steps[k], side) for k in range(3)], 0.055, trim_mat, 5)
                self.tube([pt(u, t_steps[k], side) for k in range(2, len(t_steps))],
                          0.050, trim_mat if is_edge_rib else tile_mat, 5)

            for q in (-1, 1):
                self.tube([pt(q, t_steps[k], side) for k in range(4)], 0.115, ridge_mat, 6)
                self.tube([pt(q, t_steps[k], side) for k in range(3, len(t_steps))], 0.135, ridge_mat, 6)

        for q in (-1, 1):
            for k in range(6):
                v0 = -1.0 + 2.0 * k / 6.0
                v1 = -1.0 + 2.0 * (k + 1) / 6.0
                for j in range(3):
                    s0, s1 = j / 3.0, (j + 1) / 3.0
                    def spt(vv, ss):
                        t_eff = ss * t_split
                        lx = q * (bx + (gx - bx) * ss)
                        ly = vv * (by + (y_split - by) * ss)
                        up_v = upturn * (abs(vv) ** 4) * ((1.0 - ss) ** 2)
                        lz = base_z + lift * (0.42 * t_eff + 0.58 * t_eff * t_eff) + up_v
                        return to_world(lx, ly, lz)
                    mat_s = trim_mat if (j == 0 or k == 0 or k == 5) else tile_mat
                    verts = [spt(v0, s0), spt(v1, s0), spt(v1, s1), spt(v0, s1)]
                    face = (0, 1, 2, 3) if q == 1 else (0, 3, 2, 1)
                    self.add(verts, [face], mat_s, True)

            g_left = to_world(q * gx, -y_split, z_split)
            g_right = to_world(q * gx, y_split, z_split)
            g_apex = to_world(q * gx, 0.0, base_z + lift)
            g_face = (0, 1, 2) if q == 1 else (0, 2, 1)
            self.add([g_left, g_right, g_apex], [g_face], gable_mat or tile_mat, False)
            self.rod(g_apex, to_world(q * gx, 0.0, base_z + lift - 0.55), 0.10, 0.04, ridge_mat, 6)

        r_a = to_world(-gx - 0.15, 0.0, base_z + lift + 0.10)
        r_b = to_world(gx + 0.15, 0.0, base_z + lift + 0.10)
        self.rod(r_a, r_b, 0.16, 0.16, ridge_mat, 8)
        for q in (-1, 1):
            self.box(to_world(q * (gx + 0.08), 0.0, base_z + lift + 0.44),
                     (0.44, 0.34, 0.72), ridge_mat, rot=rot)
            self.box(to_world(q * (gx + 0.22), 0.0, base_z + lift + 0.80),
                     (0.28, 0.26, 0.32), ridge_mat, rot=rot)

    def yingshan_roof(self, x, y, base_z, w, d, lift, tile_mat, ridge_mat, gable_mat,
                      soffit_mat=None, ribs=None, rot=0.0):
        """正宗清式单檐硬山双坡顶（东闸楼与真武庙东西厢房专用，两侧砖砌山墙封顶不出山）。"""
        c_r, s_r = cos(rot), sin(rot)

        def to_world(lx, ly, lz):
            return (x + lx * c_r - ly * s_r, y + lx * s_r + ly * c_r, lz)

        bx, by = w * 0.5, d * 0.5
        if soffit_mat:
            self.box((x, y, base_z - 0.12), (w - 0.2, d - 0.3, 0.20), soffit_mat, rot=rot)

        def pt(u, t, side):
            lx = u * bx
            ly = side * by * (1.0 - t)
            lz = base_z + lift * (0.45 * t + 0.55 * t * t)
            return to_world(lx, ly, lz)

        nt, nu = 6, 12
        for side in (-1, 1):
            for j in range(nt):
                t0, t1 = j / nt, (j + 1) / nt
                for k in range(nu):
                    u0, u1 = -1.0 + 2.0 * k / nu, -1.0 + 2.0 * (k + 1) / nu
                    verts = [pt(u0, t0, side), pt(u1, t0, side), pt(u1, t1, side), pt(u0, t1, side)]
                    face = (0, 1, 2, 3) if side == -1 else (0, 3, 2, 1)
                    self.add(verts, [face], tile_mat, True)
            nrib = ribs or max(14, int(w * 2.0))
            for j in range(nrib):
                u = -1.0 + 2.0 * j / max(1, nrib - 1)
                self.tube([pt(u, k / 5.0, side) for k in range(6)], 0.045, tile_mat, 5)
            for q in (-1, 1):
                self.tube([pt(q, k / 5.0, side) for k in range(6)], 0.12, ridge_mat, 6)

        # 两侧硬山三角形砖砌山墙
        for q in (-1, 1):
            p_l = to_world(q * bx, -by, base_z)
            p_r = to_world(q * bx, +by, base_z)
            p_top = to_world(q * bx, 0.0, base_z + lift)
            g_face = (0, 1, 2) if q == 1 else (0, 2, 1)
            self.add([p_l, p_r, p_top], [g_face], gable_mat, False)

        # 正脊与两吻
        self.rod(to_world(-bx - 0.1, 0.0, base_z + lift + 0.10),
                 to_world(+bx + 0.1, 0.0, base_z + lift + 0.10), 0.14, 0.14, ridge_mat, 8)
        for q in (-1, 1):
            self.box(to_world(q * (bx + 0.04), 0.0, base_z + lift + 0.34), (0.34, 0.28, 0.48), ridge_mat, rot=rot)

    def cuanjian_roof(self, x, y, base_z, w, lift, tile_mat, ridge_mat, finial_mat,
                      soffit_mat=None, ribs=14, upturn=0.65):
        """正宗清式四角攒尖顶（1797 德胜门瓮城西侧黄琉璃御碑亭专用，四面举折起翘 + 四条垂脊 + 鎏金宝顶）。"""
        half = w * 0.5
        if soffit_mat:
            self.box((x, y, base_z - 0.12), (w - 0.4, w - 0.4, 0.22), soffit_mat)

        nt, nu = 7, 10
        # 4 个坡面（0: -Y, 1: +X, 2: +Y, 3: -X）
        for side_idx in range(4):
            ang = side_idx * (pi * 0.5)
            ca, sa = cos(ang), sin(ang)

            def pt_s(u, t):
                span = half * (1.0 - t)
                lx = u * span
                ly = -span
                up = upturn * (abs(u) ** 4) * ((1.0 - t) ** 2)
                lz = base_z + lift * (0.40 * t + 0.60 * t * t) + up
                return (x + lx * ca - ly * sa, y + lx * sa + ly * ca, lz)

            for j in range(nt):
                t0, t1 = j / nt, (j + 1) / nt
                for k in range(nu):
                    u0, u1 = -1.0 + 2.0 * k / nu, -1.0 + 2.0 * (k + 1) / nu
                    v0, v1, v2, v3 = pt_s(u0, t0), pt_s(u1, t0), pt_s(u1, t1), pt_s(u0, t1)
                    if j == nt - 1:
                        self.add([v0, v1, v2], [(0, 1, 2)], tile_mat, True)
                    else:
                        self.add([v0, v1, v2, v3], [(0, 1, 2, 3)], tile_mat, True)

            for r_i in range(ribs):
                u = -1.0 + 2.0 * r_i / max(1, ribs - 1)
                self.tube([pt_s(u, k / float(nt)) for k in range(nt + 1)], 0.042, tile_mat, 5)
            # 四条角脊（垂脊）
            self.tube([pt_s(1.0, k / float(nt)) for k in range(nt + 1)], 0.115, ridge_mat, 6)

        # 屋顶正中鎏金葫芦宝顶
        fin_prof = [
            (0.0, 0.0), (0.62, 0.0), (0.55, 0.22), (0.34, 0.42),
            (0.46, 0.72), (0.28, 1.02), (0.36, 1.32), (0.12, 1.65), (0.0, 1.88),
        ]
        self.lathe(x, y, base_z + lift - 0.08, fin_prof, finial_mat, n=18, smooth=True)

    def out(self, scene, name, collection=None, weld=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        me.update()
        me.materials.clear()
        for m in self.ms:
            me.materials.append(m)
        if self.ids:
            me.polygons.foreach_set('material_index', self.ids)
        for p, sm in zip(me.polygons, self.s):
            p.use_smooth = sm
        bm = bmesh.new()
        bm.from_mesh(me)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-3)
        # 相邻屋面、桥坡各自按局部方向建面，必须统一共享边绕序后再描边。
        conflicts=sum(e.is_manifold and not e.is_contiguous for e in bm.edges)
        if conflicts:
            bmesh.ops.recalc_face_normals(bm,faces=[f for f in bm.faces if any(e.is_manifold for e in f.edges)])
        edges=[e for e in bm.edges if len(e.link_faces)>2 or
               (e.is_manifold and not e.is_contiguous) or e.calc_length()<1e-7]
        if edges or any(f.calc_area()<1e-10 for f in bm.faces):
            raise ValueError(f"{name} 网格异常，冲突边 {len(edges)}")
        bm.to_mesh(me)
        bm.free()
        me.update()
        me.calc_loop_triangles()
        bad=sum(t.area<1e-10 for t in me.loop_triangles)
        # Freestyle 按坐标合并独立顶点，另查几何同向边。
        seen=set()
        duplicates={}
        for polygon in me.polygons:
            coords=[tuple(me.vertices[i].co) for i in polygon.vertices]
            for edge in zip(coords,coords[1:]+coords[:1]):
                if edge in seen:
                    duplicates[edge]=me.materials[polygon.material_index].name
                seen.add(edge)
        print("同位同向边",name,len(duplicates),list(duplicates.items())[:2],flush=True)
        print(f"拓扑 {name} 三角形 {len(me.loop_triangles)} 统一绕序 {conflicts} 剩余冲突 0 退化 {bad}",flush=True)
        if duplicates or bad or me.validate(verbose=True):
            raise ValueError(f"{name} 网格验证失败")
        o = bpy.data.objects.new(name, me)
        (collection or scene.collection).objects.link(o)
        return o


def _pt_offset(pt_fn, u, side_s, z, axis, out_off):
    p = pt_fn(u, side_s, z)
    if axis == 'Y':
        return (p[0], p[1] + side_s * out_off, p[2])
    return (p[0] + side_s * out_off, p[1], p[2])


def _solid_pier(b, pt, add_quad_oriented, n_world, u0, u1, z0, top_z, wall_mat, cap_mat,
                ins0, ins1, cap_left=False, cap_right=False):
    for side_s in (-1, 1):
        add_quad_oriented(pt(u0, side_s, z0, 0), pt(u1, side_s, z0, 0),
                          pt(u1, side_s, top_z, ins1), pt(u0, side_s, top_z, ins0),
                          wall_mat, n_world(0.0, side_s, 0.0))
    add_quad_oriented(pt(u0, -1, top_z, ins0), pt(u1, -1, top_z, ins1),
                      pt(u1, 1, top_z, ins1), pt(u0, 1, top_z, ins0),
                      cap_mat, (0.0, 0.0, 1.0))
    add_quad_oriented(pt(u0, -1, z0, 0), pt(u0, 1, z0, 0),
                      pt(u1, 1, z0, 0), pt(u1, -1, z0, 0),
                      wall_mat, (0.0, 0.0, -1.0))
    if cap_left:
        add_quad_oriented(pt(u0, -1, z0, 0), pt(u0, 1, z0, 0),
                          pt(u0, 1, top_z, ins0), pt(u0, -1, top_z, ins0),
                          wall_mat, n_world(-1.0, 0.0, 0.0))
    if cap_right:
        add_quad_oriented(pt(u1, -1, z0, 0), pt(u1, 1, z0, 0),
                          pt(u1, 1, top_z, ins1), pt(u1, -1, top_z, ins1),
                          wall_mat, n_world(1.0, 0.0, 0.0))


def arch_wall_block(b, cx, cy, z0, total_w, depth_bot, depth_top, height,
                    arches, wall_mat, arch_rim_mat, tunnel_mat,
                    batter_ends=0.0, axis='Y', cap_mat=None, n_arc=16, end_caps=True):
    hb = depth_bot * 0.5
    ht = depth_top * 0.5
    top_z = z0 + height

    def pt(u, side_sign, z, end_inset=0.0):
        frac = max(0.0, min(1.0, (z - z0) / max(1e-4, height)))
        d_half = hb + (ht - hb) * frac
        u_eff = u + end_inset * frac
        v_eff = side_sign * d_half
        if axis == 'Y':
            return (cx + u_eff, cy + v_eff, z)
        return (cx + v_eff, cy + u_eff, z)

    def add_quad_oriented(v0, v1, v2, v3, mat, normal_hint):
        e1 = Vector(v1) - Vector(v0)
        e2 = Vector(v2) - Vector(v0)
        if e1.cross(e2).dot(Vector(normal_hint)) < 0:
            b.add([v0, v3, v2, v1], [(0, 1, 2, 3)], mat)
        else:
            b.add([v0, v1, v2, v3], [(0, 1, 2, 3)], mat)

    def n_world(lx, ly, lz):
        return (lx, ly, lz) if axis == 'Y' else (ly, lx, lz)

    arches_sorted = sorted(arches, key=lambda a: a[0])
    half_w = total_w * 0.5

    cursor = -half_w
    for idx, (au, aw, spring_z) in enumerate(arches_sorted):
        left_edge = au - aw * 0.5
        if left_edge > cursor + 1e-4:
            ins_l = batter_ends if idx == 0 else 0.0
            _solid_pier(b, pt, add_quad_oriented, n_world, cursor, left_edge,
                        z0, top_z, wall_mat, cap_mat or wall_mat, ins_l, 0.0,
                        cap_left=(idx == 0 and end_caps), cap_right=False)
        cursor = au + aw * 0.5

    if half_w > cursor + 1e-4:
        ins_r = -batter_ends
        _solid_pier(b, pt, add_quad_oriented, n_world, cursor, half_w,
                    z0, top_z, wall_mat, cap_mat or wall_mat, 0.0, ins_r,
                    cap_left=(len(arches_sorted) == 0 and end_caps), cap_right=end_caps)

    for au, aw, spring_z in arches_sorted:
        r = aw * 0.5
        sz = z0 + spring_z
        for side_u, n_sign in [(au - r, 1.0), (au + r, -1.0)]:
            add_quad_oriented(pt(side_u, -1, z0), pt(side_u, 1, z0),
                              pt(side_u, 1, sz), pt(side_u, -1, sz),
                              tunnel_mat, n_world(n_sign, 0.0, 0.0))

        for k in range(n_arc):
            th0 = pi * k / n_arc
            th1 = pi * (k + 1) / n_arc
            u0_a, z0_a = au + r * cos(th0), sz + r * sin(th0)
            u1_a, z1_a = au + r * cos(th1), sz + r * sin(th1)
            # 券顶竖向分条，防止浅拱顶角处四边形翻折。
            u0_t,u1_t = u0_a,u1_a

            for side_s in (-1, 1):
                add_quad_oriented(pt(u0_a, side_s, z0_a), pt(u1_a, side_s, z1_a),
                                  pt(u1_t, side_s, top_z), pt(u0_t, side_s, top_z),
                                  wall_mat, n_world(0.0, side_s, 0.0))

            add_quad_oriented(pt(u0_t, -1, top_z), pt(u1_t, -1, top_z),
                              pt(u1_t, 1, top_z), pt(u0_t, 1, top_z),
                              cap_mat or wall_mat, (0.0, 0.0, 1.0))

            th_mid = 0.5 * (th0 + th1)
            add_quad_oriented(pt(u0_a, -1, z0_a), pt(u1_a, -1, z1_a),
                              pt(u1_a, 1, z1_a), pt(u0_a, 1, z0_a),
                              tunnel_mat, n_world(-cos(th_mid), 0.0, -sin(th_mid)))

            r_out = r + 0.50
            for side_s in (-1, 1):
                q0 = _pt_offset(pt, u0_a, side_s, z0_a, axis, 0.14)
                q1 = _pt_offset(pt, u1_a, side_s, z1_a, axis, 0.14)
                u0_o, z0_o = au + r_out * cos(th0), sz + r_out * sin(th0)
                u1_o, z1_o = au + r_out * cos(th1), sz + r_out * sin(th1)
                q2 = _pt_offset(pt, u1_o, side_s, z1_o, axis, 0.14)
                q3 = _pt_offset(pt, u0_o, side_s, z0_o, axis, 0.14)
                add_quad_oriented(q0, q1, q2, q3, arch_rim_mat, n_world(0.0, side_s, 0.0))
                add_quad_oriented(q3, q2, pt(u1_o, side_s, z1_o), pt(u0_o, side_s, z0_o),
                                  arch_rim_mat, n_world(cos(th_mid), 0.0, sin(th_mid)))

        for side_s in (-1, 1):
            for edge_u in (au - r - 0.25, au + r + 0.25):
                p_bot = pt(edge_u, side_s, z0)
                p_top = pt(edge_u, side_s, sz)
                if axis == 'Y':
                    mid = (0.5 * (p_bot[0] + p_top[0]),
                           0.5 * (p_bot[1] + p_top[1]) + 0.07 * side_s,
                           0.5 * (p_bot[2] + p_top[2]))
                    b.box(mid, (0.50, 0.22, spring_z), arch_rim_mat)
                else:
                    mid = (0.5 * (p_bot[0] + p_top[0]) + 0.07 * side_s,
                           0.5 * (p_bot[1] + p_top[1]),
                           0.5 * (p_bot[2] + p_top[2]))
                    b.box(mid, (0.22, 0.50, spring_z), arch_rim_mat)


def add_crenellations(b, a, end, z_base, wall_mat, cap_mat,
                      merlon_len=1.5, gap_len=0.95, h=1.15, thick=0.50):
    dx, dy = end[0] - a[0], end[1] - a[1]
    L = sqrt(dx * dx + dy * dy)
    if L < 1.2:
        return
    ang = atan2(dy, dx)
    step = merlon_len + gap_len
    n = max(1, int(L / step))
    b.box(((a[0] + end[0]) * 0.5, (a[1] + end[1]) * 0.5, z_base + 0.22),
          (L, thick, 0.44), wall_mat, rot=ang)
    for i in range(n):
        t = (i + 0.5) / n
        mx = a[0] + dx * t
        my = a[1] + dy * t
        ml = min(merlon_len, L / n * 0.62)
        b.box((mx, my, z_base + 0.44 + (h - 0.44) * 0.5), (ml, thick, h - 0.44), wall_mat, rot=ang)
        b.box((mx, my, z_base + h + 0.06), (ml + 0.14, thick + 0.12, 0.12), cap_mat, rot=ang)


def balustrade_run(b, stone_m, stone_side_m, a, end, z, post_step=1.8, height=1.02):
    dx, dy = end[0] - a[0], end[1] - a[1]
    length = sqrt(dx * dx + dy * dy)
    if length < 0.3:
        return
    n = max(1, round(length / post_step))
    angle = atan2(dy, dx)
    for i in range(n + 1):
        t = i / n
        x, y = a[0] + dx * t, a[1] + dy * t
        b.box((x, y, z + height * 0.45), (0.24, 0.24, height * 0.90), stone_m)
        b.lathe(x, y, z + height * 0.90,
                [(0, 0), (0.16, 0), (0.17, 0.08), (0.10, 0.18), (0.13, 0.25), (0, 0.34)],
                stone_m, 10, smooth=False)
        if i < n:
            t2 = (i + 1) / n
            x2, y2 = a[0] + dx * t2, a[1] + dy * t2
            cx, cy = (x + x2) * 0.5, (y + y2) * 0.5
            seg = length / n
            b.box((cx, cy, z + height * 0.42), (seg - 0.20, 0.12, height * 0.56), stone_m, rot=angle)
            b.box((cx, cy, z + height * 0.75), (seg - 0.10, 0.16, 0.12), stone_m, rot=angle)
            b.box((cx, cy, z + height * 0.15), (seg - 0.10, 0.15, 0.10), stone_side_m, rot=angle)


def dougong_row(b, m, x, y, z, width, count, scale=1.0, rot=0.0):
    c, s = cos(rot), sin(rot)
    for i in range(count):
        lx = -width * 0.5 + (i + 0.5) * width / count
        for dz, wd, dp, hh, mat_k in [
            (-0.24 * scale, 0.36 * scale, 0.58 * scale, 0.16 * scale, 'teal'),
            (-0.10 * scale, 0.52 * scale, 0.78 * scale, 0.16 * scale, 'blue'),
            (0.04 * scale, 0.68 * scale, 0.96 * scale, 0.14 * scale, 'gold'),
        ]:
            b.box((x + lx * c, y + lx * s, z + dz), (wd, dp, hh), m[mat_k], rot=rot)


def painted_beam(b, m, cx, cy, z, width, h=0.46, rot=0.0):
    c, s = cos(rot), sin(rot)
    b.box((cx, cy, z), (width, 0.34, h), m['blue'], rot=rot)
    b.box((cx + 0.06 * s, cy - 0.06 * c, z + h * 0.22), (width - 0.3, 0.26, h * 0.24), m['teal'], rot=rot)
    b.box((cx + 0.07 * s, cy - 0.07 * c, z + h * 0.44), (width - 0.15, 0.28, h * 0.10), m['gold'], rot=rot)
    b.box((cx + 0.07 * s, cy - 0.07 * c, z - h * 0.44), (width - 0.15, 0.28, h * 0.10), m['gold'], rot=rot)


def lattice_panel(b, m, x, y, bottom, width, height, rot=0.0):
    c, s = cos(rot), sin(rot)
    def off(lx, ly):
        return (x + lx * c - ly * s, y + lx * s + ly * c)
    px, py = off(0, 0.04)
    b.box((px, py, bottom + height * 0.5), (width, 0.16, height), m['lattice'], rot=rot)
    for sx in (-1, 1):
        fx, fy = off(sx * (width * 0.5 - 0.07), -0.04)
        b.box((fx, fy, bottom + height * 0.5), (0.14, 0.12, height), m['red_dark'], rot=rot)
    for zz in (bottom + 0.10, bottom + height * 0.65, bottom + height - 0.10):
        fx, fy = off(0, -0.05)
        b.box((fx, fy, zz), (width, 0.12, 0.14), m['red_dark'], rot=rot)
    n_v = max(4, int(width / 0.42))
    for i in range(1, n_v):
        fx, fy = off(-width * 0.5 + width * i / n_v, -0.08)
        b.box((fx, fy, bottom + height * 0.62), (0.05, 0.05, height * 0.62), m['gold'], rot=rot)


def windowed_masonry_wall(b, cx, cy, z0, z1, width, thick, rows_z, cols_u, win_w, win_h,
                          wall_mat, frame_mat, dark_mat, axis='Y', face_sign=-1, recess=0.62):
    half_w = width * 0.5
    u_edges = [-half_w]
    for cu in sorted(cols_u):
        u_edges.extend([cu - win_w * 0.5, cu + win_w * 0.5])
    u_edges.append(half_w)

    z_edges = [z0]
    for cz in sorted(rows_z):
        z_edges.extend([cz - win_h * 0.5, cz + win_h * 0.5])
    z_edges.append(z1)

    win_u_set = set(range(1, len(u_edges) - 1, 2))
    win_z_set = set(range(1, len(z_edges) - 1, 2))

    for iz in range(len(z_edges) - 1):
        za, zb = z_edges[iz], z_edges[iz + 1]
        if zb - za < 1e-4:
            continue
        cz = 0.5 * (za + zb)
        hz = zb - za
        for iu in range(len(u_edges) - 1):
            ua, ub = u_edges[iu], u_edges[iu + 1]
            if ub - ua < 1e-4:
                continue
            cu = 0.5 * (ua + ub)
            wu = ub - ua
            is_win = (iu in win_u_set) and (iz in win_z_set)
            if not is_win:
                if axis == 'Y':
                    b.box((cx + cu, cy, cz), (wu + 0.01, thick, hz + 0.01), wall_mat)
                else:
                    b.box((cx, cy + cu, cz), (thick, wu + 0.01, hz + 0.01), wall_mat)
            else:
                back_t = max(0.35, thick - recess)
                off_in = -face_sign * (recess * 0.5)
                if axis == 'Y':
                    b.box((cx + cu, cy + off_in, cz), (wu + 0.01, back_t, hz + 0.01), wall_mat)
                    b.box((cx + cu, cy + face_sign * (thick * 0.5 - recess + 0.06), cz),
                          (wu * 0.90, 0.10, hz * 0.90), dark_mat)
                    b.box((cx + cu, cy + face_sign * (thick * 0.5 - recess + 0.10), cz + hz * 0.44),
                          (wu * 0.96, 0.14, 0.14), frame_mat)
                    b.box((cx + cu, cy + face_sign * (thick * 0.5 - recess + 0.10), cz - hz * 0.44),
                          (wu * 0.96, 0.14, 0.14), frame_mat)
                else:
                    b.box((cx + off_in, cy + cu, cz), (back_t, wu + 0.01, hz + 0.01), wall_mat)
                    b.box((cx + face_sign * (thick * 0.5 - recess + 0.06), cy + cu, cz),
                          (0.10, wu * 0.90, hz * 0.90), dark_mat)
                    b.box((cx + face_sign * (thick * 0.5 - recess + 0.10), cy + cu, cz + hz * 0.44),
                          (0.14, wu * 0.96, 0.14), frame_mat)
                    b.box((cx + face_sign * (thick * 0.5 - recess + 0.10), cy + cu, cz - hz * 0.44),
                          (0.14, wu * 0.96, 0.14), frame_mat)


def curved_wall_segment(b, pts_func, u0, u1, steps, w_bot, w_top, h_start, h_end, wall_mat, cap_mat,
                        add_cren=True, center_ref=(0.0, 62.0), min_abs_x_cren=20.0):
    """沿参数化曲线生成带收分与外沿垛口的圆弧形城墙（用于德胜门马蹄形北弧瓮城与西侧弧形残墙）。"""
    def tangent(u):
        eps = 1e-3
        p_a = Vector(pts_func(max(0.0, u - eps)))
        p_b = Vector(pts_func(min(1.0, u + eps)))
        d = (p_b - p_a)
        d.z = 0.0
        return d.normalized()

    def ring(u):
        c = Vector(pts_func(u))
        t_vec = tangent(u)
        n_out = Vector((-t_vec.y, t_vec.x, 0.0))
        if n_out.x * (c.x - center_ref[0]) + n_out.y * (c.y - center_ref[1]) < 0:
            n_out = -n_out
        hb, ht = w_bot * 0.5, w_top * 0.5
        frac_seg = (u - u0) / max(1e-5, u1 - u0)
        h_cur = h_start + (h_end - h_start) * frac_seg
        return [
            (c.x - n_out.x * hb, c.y - n_out.y * hb, 0.0),
            (c.x + n_out.x * hb, c.y + n_out.y * hb, 0.0),
            (c.x + n_out.x * ht, c.y + n_out.y * ht, h_cur),
            (c.x - n_out.x * ht, c.y - n_out.y * ht, h_cur),
        ], n_out, h_cur

    rings = [ring(u0 + (u1 - u0) * i / steps) for i in range(steps + 1)]

    def add_oriented(v0, v1, v2, v3, mat, n_hint, smooth=False):
        e1 = Vector(v1) - Vector(v0)
        e2 = Vector(v2) - Vector(v0)
        if e1.cross(e2).dot(Vector(n_hint)) < 0:
            b.add([v0, v3, v2, v1], [(0, 1, 2, 3)], mat, smooth)
        else:
            b.add([v0, v1, v2, v3], [(0, 1, 2, 3)], mat, smooth)

    for i in range(steps):
        r0, n0, h0 = rings[i]
        r1, n1, h1 = rings[i + 1]
        n_mid = (n0 + n1).normalized()
        h_mid = 0.5 * (h0 + h1)
        add_oriented(r0[0], r1[0], r1[1], r0[1], wall_mat, (0.0, 0.0, -1.0), False)
        add_oriented(r0[1], r1[1], r1[2], r0[2], wall_mat, n_mid, True)
        add_oriented(r0[2], r1[2], r1[3], r0[3], cap_mat, (0.0, 0.0, 1.0), False)
        add_oriented(r0[3], r1[3], r1[0], r0[0], wall_mat, -n_mid, True)
        # 外沿垛口（r0[2], r1[2] 为外缘顶部）
        c_out = 0.5 * (Vector(r0[2]) + Vector(r1[2]))
        if add_cren and (i % 2 == 0) and abs(c_out.x) >= min_abs_x_cren:
            d_seg = Vector(r1[2]) - Vector(r0[2])
            ang = atan2(d_seg.y, d_seg.x)
            mer_len = min(1.50, d_seg.length * 1.12)
            b.box((c_out.x - n_mid.x * 0.28, c_out.y - n_mid.y * 0.28, h_mid + 0.55),
                  (mer_len, 0.48, 1.10), wall_mat, rot=ang)
            b.box((c_out.x - n_mid.x * 0.28, c_out.y - n_mid.y * 0.28, h_mid + 1.14),
                  (mer_len + 0.12, 0.58, 0.12), cap_mat, rot=ang)

    r_start, _, _ = rings[0]
    r_end, _, _ = rings[-1]
    t_s = (Vector(pts_func(min(1.0, u0 + 1e-3))) - Vector(pts_func(u0))).normalized()
    t_e = (Vector(pts_func(u1)) - Vector(pts_func(max(0.0, u1 - 1e-3)))).normalized()
    add_oriented(r_start[0], r_start[1], r_start[2], r_start[3], wall_mat, -t_s)
    add_oriented(r_end[3], r_end[2], r_end[1], r_end[0], wall_mat, t_e)
