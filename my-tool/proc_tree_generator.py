bl_info = {
    "name": "Tree Generator Ultimate (Toon, Stylized & Realistic)",
    "author": "AI Assistant",
    "version": (5, 1),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Tree Pro",
    "description": "Генератор деревьев: включение/выключение листвы, мультяшный стиль с обводкой, ветвящиеся корни",
    "category": "Add Mesh",
}

import bpy
import bmesh
import random
from mathutils import Vector, Matrix, Euler, noise
from math import radians, sin, cos, pi

IS_UPDATING = False

def on_prop_update(self, context):
    if IS_UPDATING:
        return
    if self.live_update:
        obj = context.active_object
        if obj and ("Tree_Pro_Root" in obj.name or (obj.parent and "Tree_Pro_Root" in obj.parent.name)):
            bpy.ops.mesh.generate_tree_pro(replace_active=True)

class TreeProProperties(bpy.types.PropertyGroup):
    live_update: bpy.props.BoolProperty(
        name="Live-обновление",
        description="Автоматически перестраивать выделенное дерево при движении ползунков",
        default=True
    )
    material_style: bpy.props.EnumProperty(
        name="Стиль графики",
        items=[
            ('CARTOON', "Мультяшный", "Cel-shading с резкими тенями и поддержкой обводки"),
            ('STYLIZED', "Стилизованный", "Живописные мазки и мягкий объем (Arcane / Ghibli)"),
            ('REALISTIC', "Реалистичный", "Детальная шероховатая кора и листва"),
        ],
        default='CARTOON',
        update=on_prop_update
    )
    use_outline: bpy.props.BoolProperty(
        name="Обводка (Outline)",
        description="Добавить контурную обводку вокруг дерева и листвы",
        default=True,
        update=on_prop_update
    )
    outline_thickness: bpy.props.FloatProperty(
        name="Толщина обводки",
        default=0.012,
        min=0.002, max=0.06,
        step=0.1,
        update=on_prop_update
    )
    outline_color: bpy.props.FloatVectorProperty(
        name="Цвет обводки",
        subtype='COLOR',
        default=(0.04, 0.03, 0.05, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )
    enable_canopy: bpy.props.BoolProperty(
        name="Генерировать листву",
        description="Включить или полностью отключить листву и опавшие листья",
        default=True,
        update=on_prop_update
    )
    canopy_type: bpy.props.EnumProperty(
        name="Тип кроны",
        items=[
            ('LEAVES', "Отдельные листочки", "Тысячи оптимизированных листочков в одном меше"),
            ('CLUSTERS', "Пышные облака", "Объемные стилизованные шапки кроны"),
        ],
        default='CLUSTERS',
        update=on_prop_update
    )
    seed: bpy.props.IntProperty(name="Seed", default=24, min=0, update=on_prop_update)
    trunk_height: bpy.props.FloatProperty(name="Высота ствола", default=2.6, min=1.0, max=8.0, update=on_prop_update)
    trunk_radius: bpy.props.FloatProperty(name="Толщина ствола", default=0.32, min=0.05, max=1.5, update=on_prop_update)
    gnarl_strength: bpy.props.FloatProperty(name="Извилистость", default=0.45, min=0.0, max=1.0, update=on_prop_update)

    roots_count: bpy.props.IntProperty(name="Главных корней", default=5, min=0, max=8, update=on_prop_update)
    roots_spread: bpy.props.FloatProperty(name="Размах корней", default=1.05, min=0.3, max=2.5, update=on_prop_update)

    branch_levels: bpy.props.IntProperty(name="Уровни веток", default=3, min=1, max=4, update=on_prop_update)
    spread: bpy.props.FloatProperty(name="Раскидистость", default=52.0, min=20.0, max=75.0, update=on_prop_update)

    leaf_count: bpy.props.IntProperty(name="Кол-во листочков", default=2800, min=200, max=8000, update=on_prop_update)
    leaf_size: bpy.props.FloatProperty(name="Размер листочков", default=0.14, min=0.04, max=0.45, update=on_prop_update)
    fallen_leaves: bpy.props.BoolProperty(name="Опавшие листья у корней", default=False, update=on_prop_update)

    canopy_density: bpy.props.IntProperty(name="Пышность облаков", default=28, min=6, max=60, update=on_prop_update)
    canopy_size: bpy.props.FloatProperty(name="Размер облаков", default=0.92, min=0.3, max=2.2, update=on_prop_update)

    leaf_color_top: bpy.props.FloatVectorProperty(
        name="Цвет на свету",
        subtype='COLOR',
        default=(0.28, 0.68, 0.14, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )
    leaf_color_bottom: bpy.props.FloatVectorProperty(
        name="Цвет в тени",
        subtype='COLOR',
        default=(0.06, 0.24, 0.14, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )
class TREE_OT_apply_preset(bpy.types.Operator):
    bl_idname = "tree.apply_preset_pro"
    bl_label = "Apply Preset"
    bl_options = {'REGISTER', 'UNDO'}

    preset_type: bpy.props.StringProperty()

    def execute(self, context):
        global IS_UPDATING
        IS_UPDATING = True
        props = context.scene.tree_pro_props

        if self.preset_type == 'SUMMER':
            props.leaf_color_top = (0.28, 0.68, 0.14, 1.0)
            props.leaf_color_bottom = (0.06, 0.24, 0.14, 1.0)
            props.gnarl_strength = 0.45
        elif self.preset_type == 'SAKURA':
            props.leaf_color_top = (0.98, 0.58, 0.78, 1.0)
            props.leaf_color_bottom = (0.55, 0.14, 0.34, 1.0)
            props.gnarl_strength = 0.58
        elif self.preset_type == 'AUTUMN':
            props.leaf_color_top = (0.94, 0.42, 0.08, 1.0)
            props.leaf_color_bottom = (0.38, 0.08, 0.04, 1.0)
            props.gnarl_strength = 0.48
        elif self.preset_type == 'MAGIC':
            props.leaf_color_top = (0.18, 0.85, 0.94, 1.0)
            props.leaf_color_bottom = (0.12, 0.14, 0.52, 1.0)
            props.gnarl_strength = 0.62

        IS_UPDATING = False
        on_prop_update(props, context)
        return {'FINISHED'}

def get_outline_material(color):
    mat_name = "Tree_Toon_Outline_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    emit = nodes.new('ShaderNodeEmission')
    emit.inputs['Color'].default_value = color
    emit.inputs['Strength'].default_value = 1.0
    links.new(emit.outputs['Emission'], out.inputs['Surface'])
    return mat

def get_bark_material(style):
    mat_name = f"Tree_Bark_V5_{style}_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    tex_coord = nodes.new('ShaderNodeTexCoord')

    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (6.0, 6.0, 0.75)

    voronoi = nodes.new('ShaderNodeTexVoronoi')
    voronoi.feature = 'DISTANCE_TO_EDGE'
    voronoi.inputs['Scale'].default_value = 8.0 if style == 'REALISTIC' else 4.5

    detail_noise = nodes.new('ShaderNodeTexNoise')
    detail_noise.inputs['Scale'].default_value = 35.0 if style == 'REALISTIC' else 14.0
    detail_noise.inputs['Detail'].default_value = 8.0 if style == 'REALISTIC' else 3.0

    math_height = nodes.new('ShaderNodeMath')
    math_height.operation = 'MULTIPLY_ADD'
    math_height.inputs[1].default_value = 0.75

    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], voronoi.inputs['Vector'])
    links.new(mapping.outputs['Vector'], detail_noise.inputs['Vector'])
    links.new(voronoi.outputs['Distance'], math_height.inputs[0])
    links.new(detail_noise.outputs['Fac'], math_height.inputs[2])

    if style == 'CARTOON':
        diffuse = nodes.new('ShaderNodeBsdfDiffuse')
        diffuse.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        s2rgb = nodes.new('ShaderNodeShaderToRGB')

        light_ramp = nodes.new('ShaderNodeValToRGB')
        light_ramp.color_ramp.interpolation = 'CONSTANT'
        light_ramp.color_ramp.elements[0].position = 0.0
        light_ramp.color_ramp.elements[0].color = (0.14, 0.08, 0.05, 1.0)
        el1 = light_ramp.color_ramp.elements.new(0.28)
        el1.color = (0.28, 0.17, 0.10, 1.0)
        light_ramp.color_ramp.elements[2].position = 0.65
        light_ramp.color_ramp.elements[2].color = (0.42, 0.27, 0.16, 1.0)
        bark_lines = nodes.new('ShaderNodeValToRGB')
        bark_lines.color_ramp.interpolation = 'CONSTANT'
        bark_lines.color_ramp.elements[0].position = 0.0
        bark_lines.color_ramp.elements[0].color = (0.55, 0.55, 0.55, 1.0)
        bark_lines.color_ramp.elements[1].position = 0.14
        bark_lines.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

        mix_lines = nodes.new('ShaderNodeMix')
        mix_lines.data_type = 'RGBA'
        mix_lines.blend_type = 'MULTIPLY'
        mix_lines.inputs['Factor'].default_value = 0.85

        links.new(diffuse.outputs['BSDF'], s2rgb.inputs['Shader'])
        links.new(s2rgb.outputs['Color'], light_ramp.inputs['Fac'])
        links.new(math_height.outputs['Value'], bark_lines.inputs['Fac'])
        links.new(light_ramp.outputs['Color'], mix_lines.inputs['A'])
        links.new(bark_lines.outputs['Color'], mix_lines.inputs['B'])
        links.new(mix_lines.outputs['Result'], out.inputs['Surface'])
        return mat

    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.20 if style == 'REALISTIC' else 0.10

    bark_ramp = nodes.new('ShaderNodeValToRGB')
    bark_ramp.color_ramp.elements[0].position = 0.12
    bark_ramp.color_ramp.elements[0].color = (0.05, 0.03, 0.018, 1.0)
    el_mid = bark_ramp.color_ramp.elements.new(0.48)
    el_mid.color = (0.18, 0.11, 0.065, 1.0)
    bark_ramp.color_ramp.elements[2].position = 0.88
    bark_ramp.color_ramp.elements[2].color = (0.31, 0.20, 0.13, 1.0)

    rough_ramp = nodes.new('ShaderNodeValToRGB')
    rough_ramp.color_ramp.elements[0].position = 0.1
    rough_ramp.color_ramp.elements[0].color = (0.98, 0.98, 0.98, 1.0)
    rough_ramp.color_ramp.elements[1].position = 0.9
    rough_ramp.color_ramp.elements[1].color = (0.84, 0.84, 0.84, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.52 if style == 'REALISTIC' else 0.28
    bump.inputs['Distance'].default_value = 0.02

    links.new(math_height.outputs['Value'], bark_ramp.inputs['Fac'])
    links.new(math_height.outputs['Value'], rough_ramp.inputs['Fac'])
    links.new(math_height.outputs['Value'], bump.inputs['Height'])
    links.new(bark_ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(rough_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def get_leaf_material(style, top_color, bottom_color):
    mat_name = f"Tree_Leaves_V5_{style}_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')

    macro_noise = nodes.new('ShaderNodeTexNoise')
    macro_noise.inputs['Scale'].default_value = 3.2
    macro_noise.inputs['Detail'].default_value = 3.0

    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], macro_noise.inputs['Vector'])

    if style == 'CARTOON':
        diffuse = nodes.new('ShaderNodeBsdfDiffuse')
        diffuse.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
        s2rgb = nodes.new('ShaderNodeShaderToRGB')

        math_light = nodes.new('ShaderNodeMath')
        math_light.operation = 'MULTIPLY_ADD'
        math_light.inputs[1].default_value = 0.65

        map_z = nodes.new('ShaderNodeMapRange')
        map_z.inputs['From Min'].default_value = 0.8
        map_z.inputs['From Max'].default_value = 4.2
        map_z.inputs['To Min'].default_value = 0.0
        map_z.inputs['To Max'].default_value = 0.25

        mid_col = (
            (top_color[0] + bottom_color[0]) * 0.46,
            (top_color[1] + bottom_color[1]) * 0.50,
            (top_color[2] + bottom_color[2]) * 0.42,
            1.0
        )

        toon_ramp = nodes.new('ShaderNodeValToRGB')
        toon_ramp.color_ramp.interpolation = 'CONSTANT'
        toon_ramp.color_ramp.elements[0].position = 0.0
        toon_ramp.color_ramp.elements[0].color = bottom_color
        el1 = toon_ramp.color_ramp.elements.new(0.42)
        el1.color = mid_col
        toon_ramp.color_ramp.elements[2].position = 0.78
        toon_ramp.color_ramp.elements[2].color = top_color

        links.new(diffuse.outputs['BSDF'], s2rgb.inputs['Shader'])
        links.new(sep_xyz.outputs['Z'], map_z.inputs['Value'])
        links.new(s2rgb.outputs['Color'], math_light.inputs[0])
        links.new(map_z.outputs['Result'], math_light.inputs[2])
        links.new(math_light.outputs['Value'], toon_ramp.inputs['Fac'])
        links.new(toon_ramp.outputs['Color'], out.inputs['Surface'])
        return mat
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.22 if style == 'REALISTIC' else 0.10
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.18 if style == 'REALISTIC' else 0.12
    if 'Subsurface Scale' in bsdf.inputs:
        bsdf.inputs['Subsurface Scale'].default_value = 0.03

    leaf_voronoi = nodes.new('ShaderNodeTexVoronoi')
    leaf_voronoi.feature = 'F1'
    leaf_voronoi.inputs['Scale'].default_value = 45.0 if style == 'REALISTIC' else 26.0

    math_z = nodes.new('ShaderNodeMath')
    math_z.operation = 'ADD'

    map_range = nodes.new('ShaderNodeMapRange')
    map_range.inputs['From Min'].default_value = 0.8
    map_range.inputs['From Max'].default_value = 4.2

    math_var = nodes.new('ShaderNodeMath')
    math_var.operation = 'MULTIPLY_ADD'
    math_var.inputs[1].default_value = 0.28 if style == 'REALISTIC' else 0.18

    mid_color = (
        (top_color[0] + bottom_color[0]) * 0.48,
        (top_color[1] + bottom_color[1]) * 0.52,
        (top_color[2] + bottom_color[2]) * 0.45,
        1.0
    )

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = bottom_color
    el_mid = ramp.color_ramp.elements.new(0.52)
    el_mid.color = mid_color
    ramp.color_ramp.elements[2].position = 0.90
    ramp.color_ramp.elements[2].color = top_color

    rough_ramp = nodes.new('ShaderNodeValToRGB')
    rough_ramp.color_ramp.elements[0].position = 0.15
    rough_ramp.color_ramp.elements[0].color = (0.74, 0.74, 0.74, 1.0)
    rough_ramp.color_ramp.elements[1].position = 0.85
    rough_ramp.color_ramp.elements[1].color = (0.94, 0.94, 0.94, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35 if style == 'REALISTIC' else 0.18
    bump.inputs['Distance'].default_value = 0.015

    links.new(tex_coord.outputs['Object'], leaf_voronoi.inputs['Vector'])
    links.new(sep_xyz.outputs['Z'], math_z.inputs[0])
    links.new(macro_noise.outputs['Fac'], math_z.inputs[1])
    links.new(math_z.outputs['Value'], map_range.inputs['Value'])
    links.new(leaf_voronoi.outputs['Distance'], math_var.inputs[0])
    links.new(map_range.outputs['Result'], math_var.inputs[2])
    links.new(math_var.outputs['Value'], ramp.inputs['Fac'])

    links.new(leaf_voronoi.outputs['Distance'], rough_ramp.inputs['Fac'])
    links.new(leaf_voronoi.outputs['Distance'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(rough_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat

def apply_outline_modifier(obj, outline_mat, thickness):
    if len(obj.data.materials) < 2:
        obj.data.materials.append(outline_mat)
    else:
        obj.data.materials[1] = outline_mat

    sol = obj.modifiers.new(name="Toon_Outline", type='SOLIDIFY')
    sol.thickness = thickness
    sol.offset = 1.0
    sol.use_flip_normals = True
    sol.material_offset = 1
    sol.use_rim = False

class MESH_OT_generate_tree_pro(bpy.types.Operator):
    bl_idname = "mesh.generate_tree_pro"
    bl_label = "Generate Tree"
    bl_options = {'REGISTER', 'UNDO'}

    replace_active: bpy.props.BoolProperty(default=False, options={'HIDDEN'})

    def execute(self, context):
        props = context.scene.tree_pro_props
        random.seed(props.seed)

        saved_location = context.scene.cursor.location.copy()
        saved_rotation = Vector((0, 0, 0))

        if self.replace_active and context.active_object:
            target = context.active_object
            if target.parent and "Tree_Pro_Root" in target.parent.name:
                target = target.parent
            if "Tree_Pro_Root" in target.name:
                saved_location = target.location.copy()
                saved_rotation = target.rotation_euler.copy()
                for child in list(target.children):
                    bpy.data.objects.remove(child, do_unlink=True)
                bpy.data.objects.remove(target, do_unlink=True)

        root_empty = bpy.data.objects.new("Tree_Pro_Root", None)
        root_empty.empty_display_type = 'PLAIN_AXES'
        root_empty.location = saved_location
        root_empty.rotation_euler = saved_rotation
        context.collection.objects.link(root_empty)

        curve_data = bpy.data.curves.new("Tree_Wood_Curve", type='CURVE')
        curve_data.dimensions = '3D'
        curve_data.bevel_depth = 1.0
        curve_data.bevel_resolution = 8
        curve_data.resolution_u = 16
        curve_data.use_fill_caps = True

        tree_obj = bpy.data.objects.new("Tree_Wood", curve_data)
        context.collection.objects.link(tree_obj)
        tree_obj.parent = root_empty

        canopy_anchors = []

        def grow_root_branch(start_pos, horiz_dir, length, start_rad, depth=0):
            r_spline = curve_data.splines.new('NURBS')
            r_steps = 7
            r_spline.points.add(r_steps - 1)
            r_spline.use_endpoint_u = True

            curr_pos = start_pos.copy()
            curr_dir = horiz_dir.normalized()
            step_len = length / (r_steps - 1)
            phase = random.uniform(0, pi * 2)

            for i in range(r_steps):
                t = i / (r_steps - 1)
                rad = start_rad * ((1.0 - t) ** 1.25)

                pt = r_spline.points[i]
                pt.co = (curr_pos.x, curr_pos.y, curr_pos.z, 1.0)
                pt.radius = rad

                if depth == 0 and 2 <= i <= 4 and random.random() < 0.72:
                    side_sign = 1 if random.random() > 0.5 else -1
                    sub_angle = radians(random.uniform(28, 52)) * side_sign
                    rot_z = Matrix.Rotation(sub_angle, 3, 'Z')
                    sub_dir = (rot_z @ curr_dir).normalized()
                    embed_start = curr_pos - sub_dir * (rad * 0.3)
                    grow_root_branch(embed_start, sub_dir, length * random.uniform(0.45, 0.65), rad * 0.68, depth=1)

                if i < r_steps - 1:
                    side_vec = Vector((-curr_dir.y, curr_dir.x, 0.0))
                    snake = side_vec * sin(t * pi * 2.2 + phase) * 0.28
                    curr_dir = (curr_dir + snake).normalized()
                    curr_pos += curr_dir * step_len

                    if depth == 0:
                        wave_z = abs(sin(t * pi * 2.0)) * 0.05 * (1.0 - t)
                        base_z = 0.45 * ((1.0 - t) ** 2.4) - 0.14 * (t ** 1.8) + wave_z
                        curr_pos.z = base_z
                    else:
                        curr_pos.z = curr_pos.z * (1.0 - t * 0.3) - 0.14 * (t ** 1.5)

        if props.roots_count > 0:
            for r_idx in range(props.roots_count):
                base_angle = (2 * pi / props.roots_count) * r_idx + random.uniform(-0.32, 0.32)
                h_dir = Vector((cos(base_angle), sin(base_angle), 0.0)).normalized()
                start_r_pos = h_dir * (props.trunk_radius * 0.25) + Vector((0, 0, 0.45))
                grow_root_branch(
                    start_r_pos,
                    h_dir,
                    props.roots_spread * random.uniform(0.85, 1.25),
                    props.trunk_radius * 0.65,
                    depth=0
                )

        def build_spline_branch(start_pos, start_dir, length, start_rad, level, steps=7):
            spline = curve_data.splines.new('NURBS')
            spline.points.add(steps - 1)
            spline.use_endpoint_u = True

            curr_pos = start_pos.copy()
            curr_dir = start_dir.normalized()
            step_len = length / (steps - 1)

            for i in range(steps):
                t = i / (steps - 1)
                rad = start_rad * ((1.0 - t) ** 0.85)
                if level == 0 and t < 0.30:
                    rad *= 1.0 + (0.30 - t) * 1.9

                pt = spline.points[i]
                pt.co = (curr_pos.x, curr_pos.y, curr_pos.z, 1.0)
                pt.radius = rad

                if level >= props.branch_levels - 1 and t >= 0.45:
                    canopy_anchors.append((curr_pos.copy(), rad))

                if i < steps - 1:
                    wobble = Vector((
                        random.uniform(-1, 1),
                        random.uniform(-1, 1),
                        random.uniform(-0.35, 0.45)
                    )) * props.gnarl_strength * 0.45

                    up_pull = Vector((0, 0, 0.08)) if level > 0 else Vector((0, 0, 0.06))
                    curr_dir = (curr_dir + wobble + up_pull).normalized()
                    curr_pos += curr_dir * step_len
                if level < props.branch_levels and 2 <= i < steps - 1:
                    if random.random() < (0.85 if level == 0 else 0.65):
                        branches_here = random.randint(1, 2)
                        for _ in range(branches_here):
                            yaw = radians(random.uniform(0, 360))
                            pitch = radians(random.uniform(props.spread * 0.55, props.spread * 1.15))

                            rot = Matrix.Rotation(yaw, 3, 'Z') @ Matrix.Rotation(pitch, 3, 'X')
                            branch_dir = (rot @ curr_dir).normalized()

                            b_len = length * random.uniform(0.58, 0.78)
                            b_start_rad = rad * 0.68
                            embed_pos = curr_pos - branch_dir * (rad * 0.35)

                            build_spline_branch(
                                embed_pos, branch_dir, b_len,
                                b_start_rad, level + 1, steps=6
                            )

        build_spline_branch(
            start_pos=Vector((0, 0, -0.15)),
            start_dir=Vector((random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), 1.0)),
            length=props.trunk_height,
            start_rad=props.trunk_radius,
            level=0,
            steps=8
        )

        bark_mat = get_bark_material(props.material_style)
        tree_obj.data.materials.append(bark_mat)

        if props.enable_canopy and canopy_anchors:
            leaf_mesh = bpy.data.meshes.new("Tree_Canopy_Mesh")
            leaf_obj = bpy.data.objects.new("Tree_Canopy", leaf_mesh)
            context.collection.objects.link(leaf_obj)
            leaf_obj.parent = root_empty

            bm = bmesh.new()

            center_sum = Vector((0, 0, 0))
            for pos, _ in canopy_anchors:
                center_sum += pos
            canopy_center = center_sum / len(canopy_anchors)

            if props.canopy_type == 'LEAVES':
                uv_layer = bm.loops.layers.uv.new("UVMap")
                s = props.leaf_size

                def add_single_leaf(loc, rot_euler, scale_mult):
                    ls = s * scale_mult
                    # Настоящая форма листа (6 вершин) с естественным прогибом вниз
                    v0 = bm.verts.new(Vector((0.0, 0.0, 0.0)))
                    v1 = bm.verts.new(Vector((-ls * 0.38, ls * 0.35, ls * 0.04)))
                    v2 = bm.verts.new(Vector((-ls * 0.32, ls * 0.85, -ls * 0.03)))
                    v3 = bm.verts.new(Vector((0.0, ls * 1.25, -ls * 0.14)))
                    v4 = bm.verts.new(Vector((ls * 0.32, ls * 0.85, -ls * 0.03)))
                    v5 = bm.verts.new(Vector((ls * 0.38, ls * 0.35, ls * 0.04)))

                    mat_rot = rot_euler.to_matrix().to_4x4()
                    xform = Matrix.Translation(loc) @ mat_rot

                    for v in (v0, v1, v2, v3, v4, v5):
                        v.co = xform @ v.co

                    face = bm.faces.new((v0, v1, v2, v3, v4, v5))
                    face.smooth = True
                    uvs = [(0.5, 0.0), (0.1, 0.35), (0.15, 0.7), (0.5, 1.0), (0.85, 0.7), (0.9, 0.35)]
                    for loop, uv in zip(face.loops, uvs):
                        loop[uv_layer].uv = uv

                for _ in range(props.leaf_count):
                    anchor_pos, _ = random.choice(canopy_anchors)
                    # Листья плотно собраны вокруг кончиков веток (не висят в воздухе)
                    r_dist = (random.random() ** 0.75) * props.canopy_size * 0.78
                    theta = random.uniform(0, 2 * pi)
                    phi = random.uniform(-pi * 0.3, pi * 0.45)

                    offset = Vector((
                        cos(theta) * cos(phi),
                        sin(theta) * cos(phi),
                        sin(phi) * 0.65
                    )) * r_dist

                    leaf_pos = anchor_pos + offset
                    out_dir = (leaf_pos - canopy_center)
                    out_dir.z *= 0.35
                    out_dir.normalize()

                    # Ориентируем листья преимущественно горизонтально со свисанием вниз
                    rot = out_dir.to_track_quat('Y', 'Z').to_euler()
                    rot.x += random.uniform(-0.45, 0.25)
                    rot.y += random.uniform(-0.55, 0.55)
                    rot.z += random.uniform(-0.8, 0.8)

                    add_single_leaf(leaf_pos, rot, random.uniform(0.75, 1.35))
                if props.fallen_leaves:
                    fallen_count = int(props.leaf_count * 0.12)
                    for _ in range(fallen_count):
                        ang = random.uniform(0, 2 * pi)
                        dist = props.trunk_radius + (random.random() ** 0.7) * (props.roots_spread * 1.45)
                        f_pos = Vector((cos(ang) * dist, sin(ang) * dist, 0.015))
                        f_rot = Euler((random.uniform(-0.15, 0.15), random.uniform(-0.15, 0.15), random.uniform(0, 2 * pi)), 'XYZ')
                        add_single_leaf(f_pos, f_rot, random.uniform(0.65, 1.15))
            else:
                selected_anchors = random.sample(
                    canopy_anchors,
                    min(len(canopy_anchors), props.canopy_density)
                )
                while len(selected_anchors) < props.canopy_density:
                    selected_anchors.append(random.choice(canopy_anchors))

                subdiv = 3 if props.material_style == 'REALISTIC' else 2
                for anchor_pos, _ in selected_anchors:
                    offset = Vector((
                        random.uniform(-0.35, 0.35),
                        random.uniform(-0.35, 0.35),
                        random.uniform(-0.15, 0.30)
                    )) * props.canopy_size
                    cluster_pos = anchor_pos + offset
                    cluster_rad = props.canopy_size * random.uniform(0.65, 1.20)

                    ret = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=cluster_rad)
                    verts = ret['verts']
                    seed_offset = Vector((random.uniform(0, 100), random.uniform(0, 100), random.uniform(0, 100)))
                    noise_scale = 2.4 if props.material_style == 'REALISTIC' else 1.4
                    disp_amount = 0.34 if props.material_style == 'REALISTIC' else 0.25

                    for v in verts:
                        n_val = noise.noise(v.co * noise_scale + seed_offset)
                        v.co += v.co.normalized() * (n_val * disp_amount * cluster_rad)
                        if v.co.z < 0:
                            v.co.z *= 0.65
                        v.co += cluster_pos

                for f in bm.faces:
                    f.smooth = True

            bm.to_mesh(leaf_mesh)
            bm.free()

            leaf_mat = get_leaf_material(props.material_style, props.leaf_color_top, props.leaf_color_bottom)
            leaf_obj.data.materials.append(leaf_mat)

            if props.material_style in ('STYLIZED', 'CARTOON'):
                norm_sphere_mesh = bpy.data.meshes.new("Normal_Transfer_Proxy")
                norm_sphere = bpy.data.objects.new("Normal_Proxy_Hidden", norm_sphere_mesh)
                context.collection.objects.link(norm_sphere)
                norm_sphere.parent = root_empty
                norm_sphere.location = canopy_center

                bm_proxy = bmesh.new()
                bmesh.ops.create_uvsphere(bm_proxy, u_segments=16, v_segments=12, radius=props.trunk_height)
                for f in bm_proxy.faces:
                    f.smooth = True
                bm_proxy.to_mesh(norm_sphere_mesh)
                bm_proxy.free()

                norm_sphere.hide_viewport = True
                norm_sphere.hide_render = True

                dt_mod = leaf_obj.modifiers.new(name="Smooth_Toon_Normals", type='DATA_TRANSFER')
                dt_mod.object = norm_sphere
                dt_mod.use_loop_data = True
                dt_mod.data_types_loops = {'CUSTOM_NORMAL'}
                dt_mod.loop_mapping = 'NEAREST_POLYNOR'

            if props.use_outline:
                outline_mat = get_outline_material(props.outline_color)
                leaf_thick = props.outline_thickness * (0.45 if props.canopy_type == 'LEAVES' else 1.0)
                apply_outline_modifier(leaf_obj, outline_mat, leaf_thick)

        if props.use_outline:
            outline_mat = get_outline_material(props.outline_color)
            apply_outline_modifier(tree_obj, outline_mat, props.outline_thickness)

        bpy.ops.object.select_all(action='DESELECT')
        root_empty.select_set(True)
        context.view_layer.objects.active = root_empty

        return {'FINISHED'}

class MESH_OT_bake_tree_to_mesh(bpy.types.Operator):
    bl_idname = "mesh.bake_tree_to_mesh"
    bl_label = "Bake to Single Mesh"
    bl_description = "Объединить ствол, корни и листву в один готовый полигональный меш для экспорта"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        target = context.active_object
        if not target:
            return {'CANCELLED'}
        if target.parent and "Tree_Pro_Root" in target.parent.name:
            target = target.parent
        if "Tree_Pro_Root" not in target.name:
            self.report({'WARNING'}, "Выделите сгенерированное дерево")
            return {'CANCELLED'}

        loc = target.location.copy()
        rot = target.rotation_euler.copy()
        children = list(target.children)
        mesh_objs = []

        bpy.ops.object.select_all(action='DESELECT')
        for obj in children:
            if obj.hide_viewport or obj.type not in ('MESH', 'CURVE'):
                bpy.data.objects.remove(obj, do_unlink=True)
                continue
            obj.parent = None
            obj.select_set(True)
            context.view_layer.objects.active = obj
            bpy.ops.object.convert(target='MESH')
            mesh_objs.append(context.active_object)

        bpy.data.objects.remove(target, do_unlink=True)

        if mesh_objs:
            bpy.ops.object.select_all(action='DESELECT')
            for m in mesh_objs:
                m.select_set(True)
            context.view_layer.objects.active = mesh_objs[0]
            if len(mesh_objs) > 1:
                bpy.ops.object.join()
            final_obj = context.active_object
            final_obj.name = "Tree_Baked_Mesh"
            final_obj.location = loc
            final_obj.rotation_euler = rot

        return {'FINISHED'}

class VIEW3D_PT_tree_pro_panel(bpy.types.Panel):
    bl_label = "Tree Generator Ultimate"
    bl_idname = "VIEW3D_PT_tree_pro_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Tree Pro'

    def draw(self, context):
        layout = self.layout
        props = context.scene.tree_pro_props

        row_live = layout.row()
        row_live.prop(props, "live_update", icon='FILE_REFRESH')

        box_style = layout.box()
        box_style.label(text="Стиль и обводка:", icon='SHADING_RENDERED')
        box_style.prop(props, "material_style", expand=True)
        box_style.prop(props, "use_outline", icon='MOD_SOLIDIFY')
        if props.use_outline:
            row_out = box_style.row(align=True)
            row_out.prop(props, "outline_thickness")
            row_out.prop(props, "outline_color", text="")

        box_presets = layout.box()
        box_presets.label(text="Пресеты:", icon='PRESET')
        grid = box_presets.grid_flow(columns=2, align=True)
        grid.operator("tree.apply_preset_pro", text="Лето").preset_type = 'SUMMER'
        grid.operator("tree.apply_preset_pro", text="Сакура").preset_type = 'SAKURA'
        grid.operator("tree.apply_preset_pro", text="Осень").preset_type = 'AUTUMN'
        grid.operator("tree.apply_preset_pro", text="Магия").preset_type = 'MAGIC'

        box = layout.box()
        box.label(text="Ствол и ветки:", icon='OUTLINER_OB_CURVES')
        box.prop(props, "seed")
        box.prop(props, "trunk_height")
        box.prop(props, "trunk_radius")
        box.prop(props, "gnarl_strength")
        box.prop(props, "branch_levels")
        box.prop(props, "spread")

        box_roots = layout.box()
        box_roots.label(text="Ветвящиеся корни:", icon='FORCE_TURBULENCE')
        box_roots.prop(props, "roots_count")
        if props.roots_count > 0:
            box_roots.prop(props, "roots_spread")

        box_canopy = layout.box()
        box_canopy.prop(props, "enable_canopy", icon='PARTICLES')
        if props.enable_canopy:
            box_canopy.prop(props, "canopy_type", expand=True)
            if props.canopy_type == 'LEAVES':
                box_canopy.prop(props, "leaf_count")
                box_canopy.prop(props, "leaf_size")
                box_canopy.prop(props, "fallen_leaves")
            else:
                box_canopy.prop(props, "canopy_density")
                box_canopy.prop(props, "canopy_size")

            box_canopy.prop(props, "leaf_color_top")
            box_canopy.prop(props, "leaf_color_bottom")

        layout.separator()
        row = layout.row()
        row.scale_y = 1.6
        op = row.operator("mesh.generate_tree_pro", icon='SHADERFX')
        op.replace_active = False

        row_bake = layout.row()
        row_bake.scale_y = 1.2
        row_bake.operator("mesh.bake_tree_to_mesh", icon='OBJECT_DATAMODE')

classes = (
    TreeProProperties,
    TREE_OT_apply_preset,
    MESH_OT_generate_tree_pro,
    MESH_OT_bake_tree_to_mesh,
    VIEW3D_PT_tree_pro_panel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.tree_pro_props = bpy.props.PointerProperty(type=TreeProProperties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.tree_pro_props

if __name__ == "__main__":
    register()
