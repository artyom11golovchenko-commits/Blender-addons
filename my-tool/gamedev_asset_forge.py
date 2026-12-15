bl_info = {
    "name": "GameDev Asset Forge (Starter Kit)",
    "author": "AI Assistant",
    "version": (1, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Asset Forge",
    "description": "Генератор игровых ассетов с чистой сеткой, правильным Origin, UV и 3 стилями графики",
    "category": "Add Mesh",
}

import bpy
import bmesh
import random
from mathutils import Vector, Matrix, Euler
from math import radians, sin, cos, pi

IS_UPDATING = False

# Динамический список подтипов в зависимости от выбранной категории
def get_subtype_items(self, context):
    if self.category == 'WEAPON':
        return [
            ('SHOTGUN_PUMP', "Дробовик: Помповый", "Классический помповый дробовик с подствольным магазином"),
            ('SHOTGUN_SAWED', "Дробовик: Обрез", "Двуствольный обрез с деревянным прикладом"),
            ('SHOTGUN_TAC', "Дробовик: Тактический", "Современный дробовик с планкой Пикатинни и коллиматором"),
        ]
    elif self.category == 'BUILDING':
        return [
            ('HOUSE_COTTAGE', "Дом: Деревенский коттедж", "Уютный домик с двускатной крышей, крыльцом и трубой"),
            ('HOUSE_MEDIEVAL', "Дом: Средневековый фахверк", "Двухэтажный дом с выступающим верхом и балками"),
            ('HOUSE_SCIFI', "Дом: Sci-Fi модуль", "Фантастический жилой/исследовательский блок со шлюзом"),
        ]
    else:
        return [
            ('PROP_BARREL', "Проп: Деревянная бочка", "Бочка из досок с металлическими обручами и заклепками"),
            ('PROP_CHEST', "Проп: Сундук с сокровищами", "Окованный железом сундук с изогнутой крышкой"),
            ('PROP_CRATE', "Проп: Sci-Fi энергоящик", "Контейнер со скошенными углами и светящимся ядром"),
        ]

def on_forge_update(self, context):
    if IS_UPDATING:
        return
    if self.live_update:
        obj = context.active_object
        if obj and obj.name.startswith("GameAsset_"):
            bpy.ops.mesh.forge_game_asset(replace_active=True)

class AssetForgeProperties(bpy.types.PropertyGroup):
    live_update: bpy.props.BoolProperty(
        name="Live-обновление",
        description="Мгновенно перестраивать выделенный ассет при изменении настроек",
        default=True
    )
    category: bpy.props.EnumProperty(
        name="Категория",
        items=[
            ('WEAPON', "Оружие", "Огнестрельное и холодное оружие (Origin в рукоятке)"),
            ('BUILDING', "Здания", "Архитектура и постройки (Origin строго на полу)"),
            ('PROPS', "Пропсы", "Игровое окружение и контейнеры (Origin на полу)"),
        ],
        default='WEAPON',
        update=on_forge_update
    )
    asset_subtype: bpy.props.EnumProperty(
        name="Тип объекта",
        items=get_subtype_items,
        update=on_forge_update
    )
    material_style: bpy.props.EnumProperty(
        name="Стиль графики",
        items=[
            ('CARTOON', "Мультяшный", "Cel-shading с резкими тенями и обводкой"),
            ('STYLIZED', "Стилизованный", "Живописные мазки и потертости на гранях"),
            ('REALISTIC', "Реалистичный", "Физически корректный PBR (металл, дерево, камень)"),
        ],
        default='STYLIZED',
        update=on_forge_update
    )
    use_outline: bpy.props.BoolProperty(
        name="Контурная обводка",
        description="Добавить мультяшную обводку вокруг модели",
        default=False,
        update=on_forge_update
    )
    outline_thickness: bpy.props.FloatProperty(
        name="Толщина обводки",
        default=0.008,
        min=0.001, max=0.05,
        step=0.05,
        update=on_forge_update
    )
    seed: bpy.props.IntProperty(name="Вариация (Seed)", default=1, min=0, update=on_forge_update)
    detail_scale: bpy.props.FloatProperty(name="Масштаб", default=1.0, min=0.3, max=3.0, update=on_forge_update)
    bevel_width: bpy.props.FloatProperty(
        name="Фаски (Bevel)",
        description="Скругление острых граней для красивых бликов и запекания нормалей",
        default=0.006,
        min=0.0, max=0.03,
        step=0.05,
        update=on_forge_update
    )
    auto_uv: bpy.props.BoolProperty(
        name="Авто-UV развертка",
        description="Автоматически создать UV-карту без перекрытий для игровых движков",
        default=True
    )
    primary_color: bpy.props.FloatVectorProperty(
        name="Основной цвет",
        subtype='COLOR',
        default=(0.22, 0.24, 0.28, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_forge_update
    )
    secondary_color: bpy.props.FloatVectorProperty(
        name="Доп. цвет (дерево/акцент)",
        subtype='COLOR',
        default=(0.45, 0.24, 0.12, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_forge_update
    )
def get_outline_mat():
    mat_name = "Forge_Toon_Outline_Mat"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Color'].default_value = (0.03, 0.03, 0.04, 1.0)
    links.new(emit.outputs['Emission'], out.inputs['Surface'])
    return mat

def get_forge_material(role, style, base_col):
    # role: 'METAL', 'WOOD', 'EMISSIVE'
    mat_name = f"Forge_{role}_{style}_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')

    if role == 'EMISSIVE':
        emit = nodes.new('ShaderNodeEmission')
        emit.inputs['Color'].default_value = (0.15, 0.85, 1.0, 1.0)
        emit.inputs['Strength'].default_value = 3.5 if style != 'CARTOON' else 1.5
        links.new(emit.outputs['Emission'], out.inputs['Surface'])
        return mat

    tex_coord = nodes.new('ShaderNodeTexCoord')
    noise_tex = nodes.new('ShaderNodeTexNoise')
    noise_tex.inputs['Scale'].default_value = 18.0 if style == 'REALISTIC' else 8.0
    noise_tex.inputs['Detail'].default_value = 6.0 if style == 'REALISTIC' else 3.0

    links.new(tex_coord.outputs['Object'], noise_tex.inputs['Vector'])

    if style == 'CARTOON':
        diffuse = nodes.new('ShaderNodeBsdfDiffuse')
        diffuse.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        s2rgb = nodes.new('ShaderNodeShaderToRGB')

        dark_col = (base_col[0] * 0.35, base_col[1] * 0.35, base_col[2] * 0.40, 1.0)
        hi_col = (min(1.0, base_col[0] * 1.35), min(1.0, base_col[1] * 1.35), min(1.0, base_col[2] * 1.35), 1.0)

        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.interpolation = 'CONSTANT'
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = dark_col
        el1 = ramp.color_ramp.elements.new(0.32)
        el1.color = base_col
        ramp.color_ramp.elements[2].position = 0.78
        ramp.color_ramp.elements[2].color = hi_col

        links.new(diffuse.outputs['BSDF'], s2rgb.inputs['Shader'])
        links.new(s2rgb.outputs['Color'], ramp.inputs['Fac'])
        links.new(ramp.outputs['Color'], out.inputs['Surface'])
        return mat

    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    is_metal = (role == 'METAL')

    if 'Metallic' in bsdf.inputs:
        bsdf.inputs['Metallic'].default_value = (0.88 if is_metal else 0.0) if style == 'REALISTIC' else (0.35 if is_metal else 0.0)

    # Вариация оттенка + потертости на гранях через Geometry -> Pointiness
    geom = nodes.new('ShaderNodeNewGeometry')
    edge_ramp = nodes.new('ShaderNodeValToRGB')
    edge_ramp.color_ramp.elements[0].position = 0.51
    edge_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    edge_ramp.color_ramp.elements[1].position = 0.58
    edge_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mix_edge = nodes.new('ShaderNodeMix')
    mix_edge.data_type = 'RGBA'
    mix_edge.inputs['A'].default_value = base_col
    mix_edge.inputs['B'].default_value = (
        min(1.0, base_col[0] * 1.45 + 0.08),
        min(1.0, base_col[1] * 1.45 + 0.08),
        min(1.0, base_col[2] * 1.45 + 0.08),
        1.0
    )

    map_rough = nodes.new('ShaderNodeMapRange')
    if is_metal:
        map_rough.inputs['To Min'].default_value = 0.28 if style == 'REALISTIC' else 0.45
        map_rough.inputs['To Max'].default_value = 0.58 if style == 'REALISTIC' else 0.72
    else:
        map_rough.inputs['To Min'].default_value = 0.65 if style == 'REALISTIC' else 0.78
        map_rough.inputs['To Max'].default_value = 0.92

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.18 if style == 'REALISTIC' else 0.10
    bump.inputs['Distance'].default_value = 0.01

    links.new(geom.outputs['Pointiness'], edge_ramp.inputs['Fac'])
    links.new(edge_ramp.outputs['Color'], mix_edge.inputs['Factor'])
    links.new(noise_tex.outputs['Fac'], map_rough.inputs['Value'])
    links.new(noise_tex.outputs['Fac'], bump.inputs['Height'])

    links.new(mix_edge.outputs['Result'], bsdf.inputs['Base Color'])
    links.new(map_rough.outputs['Result'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat
def add_box(bm, size, center, rot_euler=(0, 0, 0), mat_idx=0):
    mat_rot = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    mat_scale = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    xform = Matrix.Translation(Vector(center)) @ mat_rot @ mat_scale
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xform)
    verts = ret['verts']
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = False
    return verts

def add_cyl(bm, rad1, rad2, depth, segs, center, rot_euler=(0, 0, 0), mat_idx=0):
    mat_rot = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    xform = Matrix.Translation(Vector(center)) @ mat_rot
    ret = bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=rad1, radius2=rad2, depth=depth, matrix=xform
    )
    verts = ret['verts']
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = True
    return verts

def build_shotgun(bm, subtype, seed):
    # Origin (0,0,0) строго в рукоятке хвата; ствол направлен вдоль +Y
    random.seed(seed)
    barrel_len = random.uniform(0.55, 0.72) if subtype != 'SHOTGUN_SAWED' else random.uniform(0.32, 0.42)

    # Ствольная коробка (Receiver) - слот 0 (Металл)
    add_box(bm, (0.044, 0.22, 0.068), (0.0, 0.08, 0.045), mat_idx=0)
    # Рукоятка и шейка приклада - слот 1 (Дерево/Полимер)
    add_box(bm, (0.036, 0.09, 0.11), (0.0, -0.02, -0.02), rot_euler=(radians(-28), 0, 0), mat_idx=1)
    # Спусковая скоба и курок
    add_box(bm, (0.014, 0.06, 0.032), (0.0, 0.035, -0.005), mat_idx=0)

    if subtype == 'SHOTGUN_PUMP':
        # Приклад классический
        add_box(bm, (0.038, 0.26, 0.095), (0.0, -0.17, -0.055), rot_euler=(radians(-10), 0, 0), mat_idx=1)
        add_box(bm, (0.040, 0.02, 0.115), (0.0, -0.30, -0.075), mat_idx=0)
        # Основной ствол + подствольный трубчатый магазин
        add_cyl(bm, 0.014, 0.013, barrel_len, 16, (0.0, 0.18 + barrel_len * 0.5, 0.062), (radians(90), 0, 0), mat_idx=0)
        add_cyl(bm, 0.012, 0.012, barrel_len * 0.85, 14, (0.0, 0.18 + barrel_len * 0.42, 0.032), (radians(90), 0, 0), mat_idx=0)
        # Ребристое цевье помпы
        pump_y = 0.28 + random.uniform(0.0, 0.06)
        add_cyl(bm, 0.024, 0.024, 0.18, 16, (0.0, pump_y, 0.032), (radians(90), 0, 0), mat_idx=1)
        # Мушка
        add_box(bm, (0.006, 0.014, 0.012), (0.0, 0.17 + barrel_len, 0.080), mat_idx=2)

    elif subtype == 'SHOTGUN_SAWED':
        # Укороченный пистолетный приклад обреза
        add_box(bm, (0.038, 0.14, 0.075), (0.0, -0.10, -0.055), rot_euler=(radians(-22), 0, 0), mat_idx=1)
        # Горизонтальная двустволка (два ствола рядом)
        add_cyl(bm, 0.014, 0.013, barrel_len, 16, (-0.015, 0.17 + barrel_len * 0.5, 0.058), (radians(90), 0, 0), mat_idx=0)
        add_cyl(bm, 0.014, 0.013, barrel_len, 16, (0.015, 0.17 + barrel_len * 0.5, 0.058), (radians(90), 0, 0), mat_idx=0)
        # Короткое цевье под стволами
        add_box(bm, (0.036, 0.15, 0.026), (0.0, 0.25, 0.038), mat_idx=1)

    elif subtype == 'SHOTGUN_TAC':
        # Тактический телескопический приклад + пистолетная рукоять
        add_cyl(bm, 0.015, 0.015, 0.22, 12, (0.0, -0.13, 0.025), (radians(90), 0, 0), mat_idx=0)
        add_box(bm, (0.036, 0.11, 0.11), (0.0, -0.22, 0.005), mat_idx=1)
        # Ствол с перфорированным кожухом и дульным тормозом
        add_cyl(bm, 0.015, 0.015, barrel_len, 16, (0.0, 0.18 + barrel_len * 0.5, 0.058), (radians(90), 0, 0), mat_idx=0)
        add_box(bm, (0.046, 0.26, 0.052), (0.0, 0.32, 0.048), mat_idx=1)
        # Планка Пикатинни и коллиматорный прицел сверху
        add_box(bm, (0.024, 0.22, 0.010), (0.0, 0.09, 0.084), mat_idx=0)
        add_box(bm, (0.032, 0.065, 0.036), (0.0, 0.08, 0.105), mat_idx=0)
        add_box(bm, (0.022, 0.006, 0.022), (0.0, 0.08, 0.107), mat_idx=2)

def add_gable_roof(bm, width, depth, height, center, mat_idx=1):
    hw = width * 0.5
    hd = depth * 0.5
    cx, cy, cz = center

    v0 = bm.verts.new((cx - hw, cy - hd, cz))
    v1 = bm.verts.new((cx + hw, cy - hd, cz))
    v2 = bm.verts.new((cx + hw, cy + hd, cz))
    v3 = bm.verts.new((cx - hw, cy + hd, cz))
    v4 = bm.verts.new((cx, cy - hd, cz + height))
    v5 = bm.verts.new((cx, cy + hd, cz + height))

    faces = [
        bm.faces.new((v0, v1, v4)),
        bm.faces.new((v2, v3, v5)),
        bm.faces.new((v1, v2, v5, v4)),
        bm.faces.new((v3, v0, v4, v5)),
        bm.faces.new((v3, v2, v1, v0)),
    ]
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False

def build_house(bm, subtype, seed):
    # Origin (0,0,0) строго по центру пола
    random.seed(seed)
    w = random.uniform(3.4, 4.2)
    d = random.uniform(4.2, 5.2)

    if subtype == 'HOUSE_COTTAGE':
        wall_h = 2.4
        # Фундамент и основной сруб/стены
        add_box(bm, (w + 0.16, d + 0.16, 0.25), (0, 0, 0.125), mat_idx=0)
        add_box(bm, (w, d, wall_h), (0, 0, 0.25 + wall_h * 0.5), mat_idx=0)
        # Двускатная крыша с выносами
        add_gable_roof(bm, w + 0.55, d + 0.55, 1.65, (0, 0, 0.25 + wall_h), mat_idx=1)
        # Дверь и крыльцо спереди (-Y)
        add_box(bm, (0.95, 0.08, 1.85), (0, -d * 0.5 - 0.02, 0.25 + 0.925), mat_idx=1)
        add_box(bm, (1.4, 0.7, 0.22), (0, -d * 0.5 - 0.35, 0.11), mat_idx=0)
        # Светящиеся окна по бокам
        for side in (-1, 1):
            for y_off in (-d * 0.24, d * 0.24):
                add_box(bm, (0.08, 0.75, 0.85), (side * (w * 0.5 + 0.02), y_off, 1.45), mat_idx=2)
                add_box(bm, (0.12, 0.85, 0.08), (side * (w * 0.5 + 0.03), y_off, 1.0), mat_idx=1)
        # Дымоход
        add_box(bm, (0.55, 0.55, 1.4), (w * 0.28, d * 0.22, 0.25 + wall_h + 1.1), mat_idx=0)

    elif subtype == 'HOUSE_MEDIEVAL':
        h1 = 2.2
        h2 = 2.3
        # Каменный 1-й этаж
        add_box(bm, (w, d, h1), (0, 0, h1 * 0.5), mat_idx=0)
        # Выступающий 2-й этаж
        w2, d2 = w + 0.55, d + 0.55
        add_box(bm, (w2, d2, h2), (0, 0, h1 + h2 * 0.5), mat_idx=0)
        # Декоративные фахверковые балки по углам и поясу
        add_box(bm, (w2 + 0.10, d2 + 0.10, 0.16), (0, 0, h1 + 0.08), mat_idx=1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                add_box(bm, (0.16, 0.16, h2), (sx * (w2 * 0.5), sy * (d2 * 0.5), h1 + h2 * 0.5), mat_idx=1)
        # Крутая крыша
        add_gable_roof(bm, w2 + 0.45, d2 + 0.45, 2.25, (0, 0, h1 + h2), mat_idx=1)
        # Дверь и окна 2 этажа
        add_box(bm, (1.0, 0.08, 1.85), (0, -d * 0.5 - 0.02, 0.925), mat_idx=1)
        add_box(bm, (0.85, 0.08, 0.95), (-w2 * 0.24, -d2 * 0.5 - 0.02, h1 + 1.15), mat_idx=2)
        add_box(bm, (0.85, 0.08, 0.95), (w2 * 0.24, -d2 * 0.5 - 0.02, h1 + 1.15), mat_idx=2)

    elif subtype == 'HOUSE_SCIFI':
        wall_h = 2.8
        # Бронированное основание и скошенный корпус
        add_box(bm, (w + 0.3, d + 0.3, 0.3), (0, 0, 0.15), mat_idx=1)
        add_box(bm, (w, d, wall_h), (0, 0, 0.3 + wall_h * 0.5), mat_idx=0)
        # Внешние ребра жесткости (контрфорсы)
        for y_off in (-d * 0.32, 0.0, d * 0.32):
            add_box(bm, (w + 0.38, 0.28, wall_h * 0.92), (0, y_off, 0.3 + wall_h * 0.46), mat_idx=1)
        # Надстройка на крыше и антенна
        add_box(bm, (w * 0.65, d * 0.7, 0.55), (0, 0, 0.3 + wall_h + 0.275), mat_idx=1)
        add_cyl(bm, 0.04, 0.015, 1.5, 8, (w * 0.2, d * 0.2, 0.3 + wall_h + 1.1), mat_idx=0)
        # Гермошлюз и неоновые полосы
        add_box(bm, (1.3, 0.25, 2.1), (0, -d * 0.5 - 0.1, 0.3 + 1.05), mat_idx=1)
        add_box(bm, (0.95, 0.28, 1.75), (0, -d * 0.5 - 0.11, 0.3 + 0.95), mat_idx=2)
        add_box(bm, (w + 0.06, 0.12, 0.12), (0, 0, 0.3 + wall_h * 0.78), mat_idx=2)

def build_prop(bm, subtype, seed):
    # Origin (0,0,0) строго по центру основания
    random.seed(seed)

    if subtype == 'PROP_BARREL':
        h = random.uniform(0.85, 1.05)
        r = random.uniform(0.32, 0.40)
        # Выпуклый корпус бочки из 3 ярусов
        add_cyl(bm, r * 0.88, r, h * 0.35, 20, (0, 0, h * 0.175), mat_idx=1)
        add_cyl(bm, r, r, h * 0.30, 20, (0, 0, h * 0.50), mat_idx=1)
        add_cyl(bm, r, r * 0.88, h * 0.35, 20, (0, 0, h * 0.825), mat_idx=1)
        # Металлические обручи
        for z_pos, rad_ring in ((h * 0.15, r * 0.94), (h * 0.38, r * 1.02), (h * 0.62, r * 1.02), (h * 0.85, r * 0.94)):
            add_cyl(bm, rad_ring, rad_ring, 0.04, 20, (0, 0, z_pos), mat_idx=0)

    elif subtype == 'PROP_CHEST':
        w, d, h = 0.95, 0.58, 0.42
        # Нижний ящик сундука
        add_box(bm, (w, d, h), (0, 0, h * 0.5), mat_idx=1)
        # Арочная крышка
        add_cyl(bm, d * 0.5, d * 0.5, w, 16, (0, 0, h), (0, radians(90), 0), mat_idx=1)
        # Металлические оковки по краям и центру
        for x_off in (-w * 0.46, 0.0, w * 0.46):
            add_box(bm, (0.05, d + 0.03, h + 0.02), (x_off, 0, h * 0.5), mat_idx=0)
            add_cyl(bm, d * 0.52, d * 0.52, 0.05, 16, (x_off, 0, h), (0, radians(90), 0), mat_idx=0)
        # Золотой/светящийся замок спереди
        add_box(bm, (0.14, 0.05, 0.16), (0, -d * 0.5 - 0.015, h * 0.95), mat_idx=2)

    elif subtype == 'PROP_CRATE':
        s = random.uniform(0.85, 1.1)
        # Основной куб
        add_box(bm, (s, s, s), (0, 0, s * 0.5), mat_idx=0)
        # Угловые защитные ребра
        for sx in (-1, 1):
            for sy in (-1, 1):
                add_box(bm, (0.14, 0.14, s + 0.04), (sx * (s * 0.46), sy * (s * 0.46), s * 0.5), mat_idx=1)
        # Верхняя и нижняя рамки
        add_box(bm, (s + 0.06, s + 0.06, 0.10), (0, 0, 0.05), mat_idx=1)
        add_box(bm, (s + 0.06, s + 0.06, 0.10), (0, 0, s - 0.05), mat_idx=1)
        # Светящиеся индикаторы энергии на 4 гранях
        for rot_z in (0, 90, 180, 270):
            rad = radians(rot_z)
            add_box(bm, (s * 0.45, 0.04, 0.08), (sin(rad) * (s * 0.5), -cos(rad) * (s * 0.5), s * 0.5), (0, 0, rad), mat_idx=2)

class MESH_OT_forge_game_asset(bpy.types.Operator):
    bl_idname = "mesh.forge_game_asset"
    bl_label = "Create Game Asset"
    bl_options = {'REGISTER', 'UNDO'}

    replace_active: bpy.props.BoolProperty(default=False, options={'HIDDEN'})

    def execute(self, context):
        props = context.scene.asset_forge_props
        saved_loc = context.scene.cursor.location.copy()
        saved_rot = Euler((0, 0, 0), 'XYZ')

        if self.replace_active and context.active_object and context.active_object.name.startswith("GameAsset_"):
            old_obj = context.active_object
            saved_loc = old_obj.location.copy()
            saved_rot = old_obj.rotation_euler.copy()
            bpy.data.objects.remove(old_obj, do_unlink=True)

        mesh = bpy.data.meshes.new(f"GameAsset_{props.asset_subtype}_Mesh")
        obj = bpy.data.objects.new(f"GameAsset_{props.asset_subtype}", mesh)
        obj.location = saved_loc
        obj.rotation_euler = saved_rot
        context.collection.objects.link(obj)

        bm = bmesh.new()
        if props.category == 'WEAPON':
            build_shotgun(bm, props.asset_subtype, props.seed)
        elif props.category == 'BUILDING':
            build_house(bm, props.asset_subtype, props.seed)
        else:
            build_prop(bm, props.asset_subtype, props.seed)

        # Масштабирование и фаски (Bevel) для идеальных бликов и запекания
        if props.detail_scale != 1.0:
            bmesh.ops.scale(bm, vec=(props.detail_scale, props.detail_scale, props.detail_scale), verts=bm.verts)

        if props.bevel_width > 0.0:
            bmesh.ops.bevel(
                bm, geom=list(bm.edges), offset=props.bevel_width,
                segments=2, profile=0.5, affect='EDGES', clamp_overlap=True
            )

        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()

        # Назначаем 3 слота материалов: 0 - Основной, 1 - Акцент/Дерево, 2 - Свечение/Прицел
        obj.data.materials.append(get_forge_material('METAL', props.material_style, props.primary_color))
        obj.data.materials.append(get_forge_material('WOOD', props.material_style, props.secondary_color))
        obj.data.materials.append(get_forge_material('EMISSIVE', props.material_style, props.primary_color))

        if props.use_outline:
            obj.data.materials.append(get_outline_mat())
            sol = obj.modifiers.new(name="Asset_Outline", type='SOLIDIFY')
            sol.thickness = props.outline_thickness
            sol.offset = 1.0
            sol.use_flip_normals = True
            sol.material_offset = 3
            sol.use_rim = False

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj

        if props.auto_uv:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.smart_project(angle_limit=radians(66.0), island_margin=0.02)
            bpy.ops.object.mode_set(mode='OBJECT')

        return {'FINISHED'}
class MESH_OT_prepare_for_game_export(bpy.types.Operator):
    bl_idname = "mesh.prepare_for_game_export"
    bl_label = "Finalize for Game Engine"
    bl_description = "Применить масштаб, очистить дубликаты вершин и подготовить меш к экспорту в FBX/GLB"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'WARNING'}, "Выделите созданный игровой объект")
            return {'CANCELLED'}

        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.remove_doubles(threshold=0.0001)
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode='OBJECT')

        self.report({'INFO'}, f"Готово к экспорту: {obj.name}")
        return {'FINISHED'}

class VIEW3D_PT_asset_forge_panel(bpy.types.Panel):
    bl_label = "GameDev Asset Forge"
    bl_idname = "VIEW3D_PT_asset_forge_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Asset Forge'

    def draw(self, context):
        layout = self.layout
        props = context.scene.asset_forge_props

        row_live = layout.row()
        row_live.prop(props, "live_update", icon='FILE_REFRESH')

        box_cat = layout.box()
        box_cat.label(text="1. Выбор объекта:", icon='MESH_CUBE')
        box_cat.prop(props, "category", expand=True)
        box_cat.prop(props, "asset_subtype", text="")
        box_cat.prop(props, "seed")

        box_mesh = layout.box()
        box_mesh.label(text="2. Настройка сетки (Game-Ready):", icon='MOD_BEVEL')
        box_mesh.prop(props, "detail_scale")
        box_mesh.prop(props, "bevel_width")
        box_mesh.prop(props, "auto_uv")

        box_style = layout.box()
        box_style.label(text="3. Материалы и стиль:", icon='SHADING_RENDERED')
        box_style.prop(props, "material_style", expand=True)
        box_style.prop(props, "primary_color")
        box_style.prop(props, "secondary_color")
        box_style.prop(props, "use_outline", icon='MOD_SOLIDIFY')
        if props.use_outline:
            box_style.prop(props, "outline_thickness")

        # Счетчик треугольников для выделенного объекта
        obj = context.active_object
        if obj and obj.type == 'MESH' and obj.name.startswith("GameAsset_"):
            bm_stat = bmesh.new()
            bm_stat.from_mesh(obj.data)
            tris = len(bm_stat.calc_loop_triangles())
            bm_stat.free()

            box_info = layout.box()
            box_info.label(text=f"Полигонаж: {tris} Tris (Game-Ready)", icon='INFO')
            origin_txt = "В рукоятке хвата" if props.category == 'WEAPON' else "По центру пола (Z=0)"
            box_info.label(text=f"Origin: {origin_txt}", icon='OBJECT_ORIGIN')

        layout.separator()
        row = layout.row()
        row.scale_y = 1.6
        op = row.operator("mesh.forge_game_asset", text="Создать новый ассет", icon='ADD')
        op.replace_active = False

        row_exp = layout.row()
        row_exp.scale_y = 1.2
        row_exp.operator("mesh.prepare_for_game_export", icon='EXPORT')

classes = (
    AssetForgeProperties,
    MESH_OT_forge_game_asset,
    MESH_OT_prepare_for_game_export,
    VIEW3D_PT_asset_forge_panel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.asset_forge_props = bpy.props.PointerProperty(type=AssetForgeProperties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.asset_forge_props

if __name__ == "__main__":
    register()
