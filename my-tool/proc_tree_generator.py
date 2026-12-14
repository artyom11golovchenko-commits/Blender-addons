bl_info = {
    "name": "Stylized & Realistic Tree Pro",
    "author": "AI Assistant",
    "version": (4, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Tree Pro",
    "description": "Генератор деревьев с плавными ветками, корнями и выбором текстур",
    "category": "Add Mesh",
}

import bpy
import bmesh
import random
from mathutils import Vector, Matrix, noise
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
        description="Автоматически перестраивать выделенное дерево при изменении настроек",
        default=True
    )
    material_style: bpy.props.EnumProperty(
        name="Стиль текстур",
        description="Выбор между реалистичными и стилизованными материалами",
        items=[
            ('STYLIZED', "Стилизованный", "Живописные мазки, мягкие тени и стилизованная кора"),
            ('REALISTIC', "Реалистичный", "Детальная шероховатая кора и реалистичная листва"),
        ],
        default='STYLIZED',
        update=on_prop_update
    )
    seed: bpy.props.IntProperty(name="Seed", default=18, min=0, update=on_prop_update)
    trunk_height: bpy.props.FloatProperty(name="Высота ствола", default=2.8, min=1.0, max=8.0, update=on_prop_update)
    trunk_radius: bpy.props.FloatProperty(name="Толщина ствола", default=0.30, min=0.05, max=1.5, update=on_prop_update)
    gnarl_strength: bpy.props.FloatProperty(name="Извилистость", default=0.35, min=0.0, max=1.0, update=on_prop_update)

    roots_count: bpy.props.IntProperty(name="Количество корней", default=5, min=0, max=8, update=on_prop_update)
    roots_spread: bpy.props.FloatProperty(name="Длина корней", default=0.85, min=0.2, max=2.5, update=on_prop_update)

    branch_levels: bpy.props.IntProperty(name="Уровни веток", default=3, min=1, max=4, update=on_prop_update)
    spread: bpy.props.FloatProperty(name="Раскидистость", default=40.0, min=15.0, max=70.0, update=on_prop_update)

    canopy_density: bpy.props.IntProperty(name="Пышность кроны", default=26, min=6, max=60, update=on_prop_update)
    canopy_size: bpy.props.FloatProperty(name="Размер шапок", default=0.88, min=0.3, max=2.2, update=on_prop_update)

    leaf_color_top: bpy.props.FloatVectorProperty(
        name="Цвет верха кроны",
        subtype='COLOR',
        default=(0.38, 0.72, 0.16, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )
    leaf_color_bottom: bpy.props.FloatVectorProperty(
        name="Цвет тени кроны",
        subtype='COLOR',
        default=(0.09, 0.28, 0.16, 1.0),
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
            props.leaf_color_top = (0.38, 0.72, 0.16, 1.0)
            props.leaf_color_bottom = (0.09, 0.28, 0.16, 1.0)
            props.gnarl_strength = 0.35
            props.canopy_density = 26
        elif self.preset_type == 'SAKURA':
            props.leaf_color_top = (0.98, 0.62, 0.78, 1.0)
            props.leaf_color_bottom = (0.58, 0.18, 0.36, 1.0)
            props.gnarl_strength = 0.52
            props.canopy_density = 30
        elif self.preset_type == 'AUTUMN':
            props.leaf_color_top = (0.92, 0.42, 0.09, 1.0)
            props.leaf_color_bottom = (0.38, 0.09, 0.05, 1.0)
            props.gnarl_strength = 0.40
            props.canopy_density = 24
        elif self.preset_type == 'PINE':
            props.leaf_color_top = (0.18, 0.45, 0.22, 1.0)
            props.leaf_color_bottom = (0.05, 0.16, 0.09, 1.0)
            props.gnarl_strength = 0.22
            props.canopy_density = 28

        IS_UPDATING = False
        on_prop_update(props, context)
        return {'FINISHED'}
def get_bark_material(style):
    mat_name = f"Tree_Bark_{style}_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.22 if style == 'REALISTIC' else 0.12

    tex_coord = nodes.new('ShaderNodeTexCoord')

    warp_noise = nodes.new('ShaderNodeTexNoise')
    warp_noise.inputs['Scale'].default_value = 4.0 if style == 'REALISTIC' else 2.5
    warp_noise.inputs['Detail'].default_value = 5.0

    mix_warp = nodes.new('ShaderNodeMix')
    mix_warp.data_type = 'VECTOR'
    mix_warp.inputs['Factor'].default_value = 0.06

    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (7.0, 7.0, 0.85) if style == 'REALISTIC' else (4.0, 4.0, 0.6)

    voronoi = nodes.new('ShaderNodeTexVoronoi')
    voronoi.feature = 'DISTANCE_TO_EDGE'
    voronoi.inputs['Scale'].default_value = 9.5 if style == 'REALISTIC' else 5.5

    detail_noise = nodes.new('ShaderNodeTexNoise')
    detail_noise.inputs['Scale'].default_value = 45.0 if style == 'REALISTIC' else 18.0
    detail_noise.inputs['Detail'].default_value = 10.0 if style == 'REALISTIC' else 4.0
    detail_noise.inputs['Roughness'].default_value = 0.72

    math_height = nodes.new('ShaderNodeMath')
    math_height.operation = 'MULTIPLY_ADD'
    math_height.inputs[1].default_value = 0.78

    bark_ramp = nodes.new('ShaderNodeValToRGB')
    if style == 'REALISTIC':
        bark_ramp.color_ramp.elements[0].position = 0.12
        bark_ramp.color_ramp.elements[0].color = (0.045, 0.028, 0.018, 1.0)
        el_mid = bark_ramp.color_ramp.elements.new(0.48)
        el_mid.color = (0.16, 0.10, 0.065, 1.0)
        bark_ramp.color_ramp.elements[2].position = 0.88
        bark_ramp.color_ramp.elements[2].color = (0.28, 0.20, 0.14, 1.0)
    else:
        bark_ramp.color_ramp.elements[0].position = 0.15
        bark_ramp.color_ramp.elements[0].color = (0.08, 0.045, 0.025, 1.0)
        el_mid = bark_ramp.color_ramp.elements.new(0.50)
        el_mid.color = (0.22, 0.13, 0.075, 1.0)
        bark_ramp.color_ramp.elements[2].position = 0.85
        bark_ramp.color_ramp.elements[2].color = (0.35, 0.22, 0.13, 1.0)

    geom = nodes.new('ShaderNodeNewGeometry')
    sep_pos = nodes.new('ShaderNodeSeparateXYZ')
    sep_norm = nodes.new('ShaderNodeSeparateXYZ')

    height_mask = nodes.new('ShaderNodeMapRange')
    height_mask.inputs['From Min'].default_value = 0.65
    height_mask.inputs['From Max'].default_value = 0.05

    moss_mult = nodes.new('ShaderNodeMath')
    moss_mult.operation = 'MULTIPLY'

    moss_noise_add = nodes.new('ShaderNodeMath')
    moss_noise_add.operation = 'MULTIPLY'

    moss_ramp = nodes.new('ShaderNodeValToRGB')
    moss_ramp.color_ramp.elements[0].position = 0.35
    moss_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    moss_ramp.color_ramp.elements[1].position = 0.75
    moss_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)

    mix_moss = nodes.new('ShaderNodeMix')
    mix_moss.data_type = 'RGBA'
    mix_moss.inputs['B'].default_value = (0.09, 0.20, 0.06, 1.0)

    rough_ramp = nodes.new('ShaderNodeValToRGB')
    rough_ramp.color_ramp.elements[0].position = 0.1
    rough_ramp.color_ramp.elements[0].color = (0.98, 0.98, 0.98, 1.0)
    rough_ramp.color_ramp.elements[1].position = 0.9
    rough_ramp.color_ramp.elements[1].color = (0.82, 0.82, 0.82, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.55 if style == 'REALISTIC' else 0.32
    bump.inputs['Distance'].default_value = 0.025

    links.new(tex_coord.outputs['Object'], warp_noise.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], mix_warp.inputs['A'])
    links.new(warp_noise.outputs['Color'], mix_warp.inputs['B'])
    links.new(mix_warp.outputs['Result'], mapping.inputs['Vector'])

    links.new(mapping.outputs['Vector'], voronoi.inputs['Vector'])
    links.new(mapping.outputs['Vector'], detail_noise.inputs['Vector'])

    links.new(voronoi.outputs['Distance'], math_height.inputs[0])
    links.new(detail_noise.outputs['Fac'], math_height.inputs[2])

    links.new(math_height.outputs['Value'], bark_ramp.inputs['Fac'])
    links.new(math_height.outputs['Value'], rough_ramp.inputs['Fac'])
    links.new(math_height.outputs['Value'], bump.inputs['Height'])

    links.new(tex_coord.outputs['Object'], sep_pos.inputs['Vector'])
    links.new(geom.outputs['Normal'], sep_norm.inputs['Vector'])
    links.new(sep_pos.outputs['Z'], height_mask.inputs['Value'])
    links.new(height_mask.outputs['Result'], moss_mult.inputs[0])
    links.new(sep_norm.outputs['Z'], moss_mult.inputs[1])
    links.new(moss_mult.outputs['Value'], moss_noise_add.inputs[0])
    links.new(detail_noise.outputs['Fac'], moss_noise_add.inputs[1])
    links.new(moss_noise_add.outputs['Value'], moss_ramp.inputs['Fac'])

    links.new(moss_ramp.outputs['Color'], mix_moss.inputs['Factor'])
    links.new(bark_ramp.outputs['Color'], mix_moss.inputs['A'])

    links.new(mix_moss.outputs['Result'], bsdf.inputs['Base Color'])
    links.new(rough_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    return mat
def get_leaf_material(style, top_color, bottom_color):
    mat_name = f"Tree_Leaves_{style}_Mat"
    if mat_name in bpy.data.materials:
        mat = bpy.data.materials[mat_name]
    else:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True

    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')

    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = 0.25 if style == 'REALISTIC' else 0.10
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.18 if style == 'REALISTIC' else 0.12
    if 'Subsurface Scale' in bsdf.inputs:
        bsdf.inputs['Subsurface Scale'].default_value = 0.03

    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')

    macro_noise = nodes.new('ShaderNodeTexNoise')
    macro_noise.inputs['Scale'].default_value = 2.5
    macro_noise.inputs['Detail'].default_value = 4.0

    leaf_voronoi = nodes.new('ShaderNodeTexVoronoi')
    leaf_voronoi.feature = 'F1'
    leaf_voronoi.inputs['Scale'].default_value = 55.0 if style == 'REALISTIC' else 32.0

    leaf_micro = nodes.new('ShaderNodeTexNoise')
    leaf_micro.inputs['Scale'].default_value = 85.0 if style == 'REALISTIC' else 40.0
    leaf_micro.inputs['Detail'].default_value = 8.0

    math_z = nodes.new('ShaderNodeMath')
    math_z.operation = 'ADD'

    map_range = nodes.new('ShaderNodeMapRange')
    map_range.inputs['From Min'].default_value = -0.3
    map_range.inputs['From Max'].default_value = 1.6

    math_leaf_var = nodes.new('ShaderNodeMath')
    math_leaf_var.operation = 'MULTIPLY_ADD'
    math_leaf_var.inputs[1].default_value = 0.30 if style == 'REALISTIC' else 0.20

    mid_color = (
        (top_color[0] + bottom_color[0]) * 0.46,
        (top_color[1] + bottom_color[1]) * 0.50,
        (top_color[2] + bottom_color[2]) * 0.42,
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
    rough_ramp.color_ramp.elements[0].color = (0.72, 0.72, 0.72, 1.0) if style == 'REALISTIC' else (0.82, 0.82, 0.82, 1.0)
    rough_ramp.color_ramp.elements[1].position = 0.85
    rough_ramp.color_ramp.elements[1].color = (0.94, 0.94, 0.94, 1.0)

    math_bump = nodes.new('ShaderNodeMath')
    math_bump.operation = 'MULTIPLY_ADD'
    math_bump.inputs[1].default_value = 0.65

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45 if style == 'REALISTIC' else 0.25
    bump.inputs['Distance'].default_value = 0.015

    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], macro_noise.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], leaf_voronoi.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], leaf_micro.inputs['Vector'])

    links.new(sep_xyz.outputs['Z'], math_z.inputs[0])
    links.new(macro_noise.outputs['Fac'], math_z.inputs[1])
    links.new(math_z.outputs['Value'], map_range.inputs['Value'])

    links.new(leaf_voronoi.outputs['Distance'], math_leaf_var.inputs[0])
    links.new(map_range.outputs['Result'], math_leaf_var.inputs[2])

    if style == 'STYLIZED':
        layer_weight = nodes.new('ShaderNodeLayerWeight')
        layer_weight.inputs['Blend'].default_value = 0.28
        mix_rim = nodes.new('ShaderNodeMath')
        mix_rim.operation = 'MAXIMUM'
        links.new(math_leaf_var.outputs['Value'], mix_rim.inputs[0])
        links.new(layer_weight.outputs['Facing'], mix_rim.inputs[1])
        links.new(mix_rim.outputs['Value'], ramp.inputs['Fac'])
    else:
        links.new(math_leaf_var.outputs['Value'], ramp.inputs['Fac'])

    links.new(leaf_voronoi.outputs['Distance'], rough_ramp.inputs['Fac'])
    links.new(leaf_voronoi.outputs['Distance'], math_bump.inputs[0])
    links.new(leaf_micro.outputs['Fac'], math_bump.inputs[2])
    links.new(math_bump.outputs['Value'], bump.inputs['Height'])

    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(rough_ramp.outputs['Color'], bsdf.inputs['Roughness'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    return mat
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

        if props.roots_count > 0:
            for r_idx in range(props.roots_count):
                base_angle = (2 * pi / props.roots_count) * r_idx + random.uniform(-0.3, 0.3)
                horiz_dir = Vector((cos(base_angle), sin(base_angle), 0.0)).normalized()

                r_spline = curve_data.splines.new('NURBS')
                r_steps = 6
                r_spline.points.add(r_steps - 1)
                r_spline.use_endpoint_u = True

                r_len = props.roots_spread * random.uniform(0.85, 1.2)
                for i in range(r_steps):
                    t = i / (r_steps - 1)
                    rad = (props.trunk_radius * 0.68) * ((1.0 - t) ** 1.35)

                    dist = (props.trunk_radius * 0.25) + r_len * t
                    z_height = 0.42 * ((1.0 - t) ** 2.2) - 0.18 * (t ** 1.5)

                    lateral_wobble = Vector((-horiz_dir.y, horiz_dir.x, 0.0)) * sin(t * pi * 1.5) * 0.15 * random.uniform(-1, 1)
                    pos = horiz_dir * dist + lateral_wobble + Vector((0, 0, z_height))

                    pt = r_spline.points[i]
                    pt.co = (pos.x, pos.y, pos.z, 1.0)
                    pt.radius = rad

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
                if level == 0 and t < 0.28:
                    rad *= 1.0 + (0.28 - t) * 1.8

                pt = spline.points[i]
                pt.co = (curr_pos.x, curr_pos.y, curr_pos.z, 1.0)
                pt.radius = rad

                if level >= props.branch_levels - 1 and t >= 0.45:
                    canopy_anchors.append((curr_pos.copy(), rad))

                if i < steps - 1:
                    wobble = Vector((
                        random.uniform(-1, 1),
                        random.uniform(-1, 1),
                        random.uniform(-0.25, 0.75)
                    )) * props.gnarl_strength * 0.42

                    up_pull = Vector((0, 0, 0.25)) if level > 0 else Vector((0, 0, 0.12))
                    curr_dir = (curr_dir + wobble + up_pull).normalized()
                    curr_pos += curr_dir * step_len

                if level < props.branch_levels and 2 <= i < steps - 1:
                    if random.random() < (0.82 if level == 0 else 0.62):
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

        if canopy_anchors:
            leaf_mesh = bpy.data.meshes.new("Tree_Canopy_Mesh")
            leaf_obj = bpy.data.objects.new("Tree_Canopy", leaf_mesh)
            context.collection.objects.link(leaf_obj)
            leaf_obj.parent = root_empty

            bm = bmesh.new()

            selected_anchors = random.sample(
                canopy_anchors,
                min(len(canopy_anchors), props.canopy_density)
            )
            while len(selected_anchors) < props.canopy_density:
                selected_anchors.append(random.choice(canopy_anchors))

            center_sum = Vector((0, 0, 0))
            for pos, _ in selected_anchors:
                center_sum += pos
            canopy_center = center_sum / len(selected_anchors)

            subdiv = 3 if props.material_style == 'REALISTIC' else 2

            for anchor_pos, _ in selected_anchors:
                offset = Vector((
                    random.uniform(-0.35, 0.35),
                    random.uniform(-0.35, 0.35),
                    random.uniform(-0.15, 0.30)
                )) * props.canopy_size
                cluster_pos = anchor_pos + offset
                cluster_rad = props.canopy_size * random.uniform(0.65, 1.20)

                ret = bmesh.ops.create_icosphere(
                    bm,
                    subdivisions=subdiv,
                    radius=cluster_rad
                )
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

            if props.material_style == 'STYLIZED':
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

                dt_mod = leaf_obj.modifiers.new(name="Smooth_Stylized_Normals", type='DATA_TRANSFER')
                dt_mod.object = norm_sphere
                dt_mod.use_loop_data = True
                dt_mod.data_types_loops = {'CUSTOM_NORMAL'}
                dt_mod.loop_mapping = 'NEAREST_POLYNOR'

        bpy.ops.object.select_all(action='DESELECT')
        root_empty.select_set(True)
        context.view_layer.objects.active = root_empty

        return {'FINISHED'}
class VIEW3D_PT_tree_pro_panel(bpy.types.Panel):
    bl_label = "Tree Generator Pro"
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
        box_style.label(text="Режим графики:", icon='MATERIAL')
        box_style.prop(props, "material_style", expand=True)

        box_presets = layout.box()
        box_presets.label(text="Пресеты:", icon='PRESET')
        grid = box_presets.grid_flow(columns=2, align=True)
        grid.operator("tree.apply_preset_pro", text="Лето").preset_type = 'SUMMER'
        grid.operator("tree.apply_preset_pro", text="Сакура").preset_type = 'SAKURA'
        grid.operator("tree.apply_preset_pro", text="Осень").preset_type = 'AUTUMN'
        grid.operator("tree.apply_preset_pro", text="Хвоя").preset_type = 'PINE'

        box = layout.box()
        box.label(text="Ствол и ветки:", icon='OUTLINER_OB_CURVES')
        box.prop(props, "seed")
        box.prop(props, "trunk_height")
        box.prop(props, "trunk_radius")
        box.prop(props, "gnarl_strength")
        box.prop(props, "branch_levels")
        box.prop(props, "spread")

        box_roots = layout.box()
        box_roots.label(text="Корни:", icon='FORCE_TURBULENCE')
        box_roots.prop(props, "roots_count")
        if props.roots_count > 0:
            box_roots.prop(props, "roots_spread")

        box_canopy = layout.box()
        box_canopy.label(text="Крона и цвета:", icon='SHADING_RENDERED')
        box_canopy.prop(props, "canopy_density")
        box_canopy.prop(props, "canopy_size")
        box_canopy.prop(props, "leaf_color_top")
        box_canopy.prop(props, "leaf_color_bottom")

        layout.separator()
        row = layout.row()
        row.scale_y = 1.6
        op = row.operator("mesh.generate_tree_pro", icon='SHADERFX')
        op.replace_active = False

classes = (
    TreeProProperties,
    TREE_OT_apply_preset,
    MESH_OT_generate_tree_pro,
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


