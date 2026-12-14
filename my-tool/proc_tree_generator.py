bl_info = {
    "name": "Stylized Tree Generator Pro (Ghibli Style)",
    "author": "AI Assistant",
    "version": (3, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Stylized Tree",
    "description": "Продвинутый генератор стилизованных деревьев с корнями, пресетами, Rim-light шейдером и Live-обновлением",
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
        # Обновляем, только если сейчас выделено наше дерево или его часть
        if obj and ("Stylized_Tree_Root" in obj.name or (obj.parent and "Stylized_Tree_Root" in obj.parent.name)):
            bpy.ops.mesh.generate_stylized_tree(replace_active=True)


class StylizedTreeProperties(bpy.types.PropertyGroup):
    live_update: bpy.props.BoolProperty(
        name="Обновлять в реальном времени",
        description="Автоматически перестраивать выделенное дерево при движении ползунков",
        default=True
    )
    seed: bpy.props.IntProperty(name="Seed", default=15, min=0, update=on_prop_update)
    trunk_height: bpy.props.FloatProperty(name="Высота ствола", default=2.8, min=1.0, max=8.0, update=on_prop_update)
    trunk_radius: bpy.props.FloatProperty(name="Толщина ствола", default=0.32, min=0.05, max=1.5, update=on_prop_update)
    gnarl_strength: bpy.props.FloatProperty(name="Извилистость", default=0.35, min=0.0, max=1.0, update=on_prop_update)
    
    roots_count: bpy.props.IntProperty(name="Количество корней", default=4, min=0, max=8, update=on_prop_update)
    roots_spread: bpy.props.FloatProperty(name="Длина корней", default=0.9, min=0.2, max=2.5, update=on_prop_update)

    branch_levels: bpy.props.IntProperty(name="Уровни веток", default=3, min=1, max=4, update=on_prop_update)
    spread: bpy.props.FloatProperty(name="Раскидистость", default=45.0, min=15.0, max=75.0, update=on_prop_update)
    
    canopy_density: bpy.props.IntProperty(name="Пышность кроны", default=22, min=5, max=60, update=on_prop_update)
    canopy_size: bpy.props.FloatProperty(name="Размер шапок", default=0.95, min=0.3, max=2.5, update=on_prop_update)
    
    leaf_color_top: bpy.props.FloatVectorProperty(
        name="Цвет верха и краев",
        subtype='COLOR',
        default=(0.48, 0.85, 0.22, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )
    leaf_color_bottom: bpy.props.FloatVectorProperty(
        name="Цвет тени (низа)",
        subtype='COLOR',
        default=(0.11, 0.36, 0.24, 1.0),
        min=0.0, max=1.0, size=4,
        update=on_prop_update
    )


class TREE_OT_apply_preset(bpy.types.Operator):
    bl_idname = "tree.apply_preset"
    bl_label = "Apply Tree Preset"
    bl_options = {'REGISTER', 'UNDO'}

    preset_type: bpy.props.StringProperty()

    def execute(self, context):
        global IS_UPDATING
        IS_UPDATING = True
        props = context.scene.stylized_tree_props

        if self.preset_type == 'SUMMER':
            props.leaf_color_top = (0.48, 0.85, 0.22, 1.0)
            props.leaf_color_bottom = (0.11, 0.36, 0.24, 1.0)
            props.gnarl_strength = 0.35
            props.canopy_density = 22
        elif self.preset_type == 'SAKURA':
            props.leaf_color_top = (1.0, 0.68, 0.82, 1.0)
            props.leaf_color_bottom = (0.65, 0.22, 0.42, 1.0)
            props.gnarl_strength = 0.55
            props.canopy_density = 28
        elif self.preset_type == 'AUTUMN':
            props.leaf_color_top = (0.95, 0.48, 0.12, 1.0)
            props.leaf_color_bottom = (0.45, 0.12, 0.08, 1.0)
            props.gnarl_strength = 0.4
            props.canopy_density = 20
        elif self.preset_type == 'MAGIC':
            props.leaf_color_top = (0.25, 0.88, 0.92, 1.0)
            props.leaf_color_bottom = (0.16, 0.18, 0.55, 1.0)
            props.gnarl_strength = 0.65
            props.canopy_density = 25

        IS_UPDATING = False
        on_prop_update(props, context)
        return {'FINISHED'}

def get_or_create_bark_material():
    mat_name = "Stylized_Bark_Pro_Mat"
    if mat_name in bpy.data.materials:
        return bpy.data.materials[mat_name]

    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new('ShaderNodeOutputMaterial')
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.inputs['Roughness'].default_value = 0.88

    tex_coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (2.5, 2.5, 0.4)

    noise_tex = nodes.new('ShaderNodeTexNoise')
    noise_tex.inputs['Scale'].default_value = 9.0
    noise_tex.inputs['Detail'].default_value = 5.0

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.13, 0.08, 0.05, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.29, 0.19, 0.12, 1.0)

    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.15

    links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])
    links.new(mapping.outputs['Vector'], noise_tex.inputs['Vector'])
    links.new(noise_tex.outputs['Fac'], ramp.inputs['Fac'])
    links.new(noise_tex.outputs['Fac'], bump.inputs['Height'])
    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    return mat


def update_leaf_material(top_color, bottom_color):
    mat_name = "Stylized_Leaves_Pro_Mat"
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
    bsdf.inputs['Roughness'].default_value = 0.72
    if 'Subsurface Weight' in bsdf.inputs:
        bsdf.inputs['Subsurface Weight'].default_value = 0.4

    tex_coord = nodes.new('ShaderNodeTexCoord')
    sep_xyz = nodes.new('ShaderNodeSeparateXYZ')

    noise_tex = nodes.new('ShaderNodeTexNoise')
    noise_tex.inputs['Scale'].default_value = 3.2

    math_add = nodes.new('ShaderNodeMath')
    math_add.operation = 'ADD'

    map_range = nodes.new('ShaderNodeMapRange')
    map_range.inputs['From Min'].default_value = -0.6
    map_range.inputs['From Max'].default_value = 1.6

    # Добавляем Fresnel / Layer Weight для подсветки краев кроны (Ghibli Rim Light)
    layer_weight = nodes.new('ShaderNodeLayerWeight')
    layer_weight.inputs['Blend'].default_value = 0.35

    mix_fac = nodes.new('ShaderNodeMath')
    mix_fac.operation = 'MAXIMUM'

    ramp = nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = bottom_color
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = top_color

    links.new(tex_coord.outputs['Object'], sep_xyz.inputs['Vector'])
    links.new(tex_coord.outputs['Object'], noise_tex.inputs['Vector'])
    links.new(sep_xyz.outputs['Z'], math_add.inputs[0])
    links.new(noise_tex.outputs['Fac'], math_add.inputs[1])
    links.new(math_add.outputs['Value'], map_range.inputs['Value'])

    links.new(map_range.outputs['Result'], mix_fac.inputs[0])
    links.new(layer_weight.outputs['Facing'], mix_fac.inputs[1])
    links.new(mix_fac.outputs['Value'], ramp.inputs['Fac'])

    links.new(ramp.outputs['Color'], bsdf.inputs['Base Color'])
    links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    return mat


class MESH_OT_generate_stylized_tree(bpy.types.Operator):
    bl_idname = "mesh.generate_stylized_tree"
    bl_label = "Generate New Tree"
    bl_options = {'REGISTER', 'UNDO'}

    replace_active: bpy.props.BoolProperty(default=False, options={'HIDDEN'})

    def execute(self, context):
        props = context.scene.stylized_tree_props
        random.seed(props.seed)

        saved_location = context.scene.cursor.location.copy()
        saved_rotation = Vector((0, 0, 0))

        # Если включено Live-обновление, удаляем старое дерево и ставим новое на то же место
        if self.replace_active and context.active_object:
            target = context.active_object
            if target.parent and "Stylized_Tree_Root" in target.parent.name:
                target = target.parent
            if "Stylized_Tree_Root" in target.name:
                saved_location = target.location.copy()
                saved_rotation = target.rotation_euler.copy()
                for child in list(target.children):
                    bpy.data.objects.remove(child, do_unlink=True)
                bpy.data.objects.remove(target, do_unlink=True)

        root_empty = bpy.data.objects.new("Stylized_Tree_Root", None)
        root_empty.empty_display_type = 'PLAIN_AXES'
        root_empty.location = saved_location
        root_empty.rotation_euler = saved_rotation
        context.collection.objects.link(root_empty)

        curve_data = bpy.data.curves.new("Tree_Branches_Curve", type='CURVE')
        curve_data.dimensions = '3D'
        curve_data.bevel_depth = 1.0
        curve_data.bevel_resolution = 5
        curve_data.use_fill_caps = True

        tree_obj = bpy.data.objects.new("Tree_Trunk_Branches", curve_data)
        context.collection.objects.link(tree_obj)
        tree_obj.parent = root_empty

        canopy_anchors = []

        # Генерация узловатых корней, уходящих в землю
        if props.roots_count > 0:
            for r_idx in range(props.roots_count):
                base_angle = (2 * pi / props.roots_count) * r_idx + random.uniform(-0.35, 0.35)
                root_dir = Vector((cos(base_angle), sin(base_angle), -0.35)).normalized()
                
                r_spline = curve_data.splines.new('NURBS')
                r_steps = 5
                r_spline.points.add(r_steps - 1)
                r_spline.use_endpoint_u = True

                r_pos = Vector((cos(base_angle), sin(base_angle), 0.35)) * (props.trunk_radius * 0.6)
                r_len = props.roots_spread * random.uniform(0.8, 1.25)
                r_step_len = r_len / (r_steps - 1)

                for i in range(r_steps):
                    t = i / (r_steps - 1)
                    rad = (props.trunk_radius * 0.65) * ((1.0 - t) ** 1.2) + 0.02
                    pt = r_spline.points[i]
                    pt.co = (r_pos.x, r_pos.y, r_pos.z, 1.0)
                    pt.radius = rad

                    if i < r_steps - 1:
                        wobble = Vector((random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), -0.15 * t))
                        root_dir = (root_dir + wobble).normalized()
                        r_pos += root_dir * r_step_len
                        if r_pos.z < -0.18:
                            r_pos.z = -0.18

        def build_spline_branch(start_pos, start_dir, length, start_rad, end_rad, level, steps=6):
            spline = curve_data.splines.new('NURBS')
            spline.points.add(steps - 1)
            spline.use_endpoint_u = True

            curr_pos = start_pos.copy()
            curr_dir = start_dir.normalized()
            step_len = length / (steps - 1)

            for i in range(steps):
                t = i / (steps - 1)
                rad = start_rad * (1.0 - t) + end_rad * t
                if level == 0 and t < 0.25:
                    rad *= 1.0 + (0.25 - t) * 2.0

                pt = spline.points[i]
                pt.co = (curr_pos.x, curr_pos.y, curr_pos.z, 1.0)
                pt.radius = rad

                if level >= props.branch_levels - 1 and t > 0.5:
                    canopy_anchors.append((curr_pos.copy(), rad))

                if i < steps - 1:
                    wobble = Vector((
                        random.uniform(-1, 1),
                        random.uniform(-1, 1),
                        random.uniform(-0.3, 0.8)
                    )) * props.gnarl_strength * 0.45

                    up_pull = Vector((0, 0, 0.22)) if level > 0 else Vector((0, 0, 0.1))
                    curr_dir = (curr_dir + wobble + up_pull).normalized()
                    curr_pos += curr_dir * step_len

                if level < props.branch_levels and 2 <= i < steps - 1:
                    if random.random() < (0.78 if level == 0 else 0.58):
                        branches_here = random.randint(1, 2)
                        for _ in range(branches_here):
                            yaw = radians(random.uniform(0, 360))
                            pitch = radians(random.uniform(props.spread * 0.6, props.spread * 1.2))

                            rot = Matrix.Rotation(yaw, 3, 'Z') @ Matrix.Rotation(pitch, 3, 'X')
                            branch_dir = (rot @ curr_dir).normalized()

                            b_len = length * random.uniform(0.6, 0.8)
                            b_start_rad = rad * 0.72
                            b_end_rad = b_start_rad * 0.35

                            build_spline_branch(
                                curr_pos, branch_dir, b_len,
                                b_start_rad, b_end_rad, level + 1, steps=5
                            )

        build_spline_branch(
            start_pos=Vector((0, 0, -0.05)),
            start_dir=Vector((random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), 1.0)),
            length=props.trunk_height,
            start_rad=props.trunk_radius,
            end_rad=props.trunk_radius * 0.28,
            level=0,
            steps=7
        )

        bark_mat = get_or_create_bark_material()
        tree_obj.data.materials.append(bark_mat)

        if canopy_anchors:
            leaf_mesh = bpy.data.meshes.new("Stylized_Canopy_Mesh")
            leaf_obj = bpy.data.objects.new("Stylized_Canopy", leaf_mesh)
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

            for anchor_pos, _ in selected_anchors:
                offset = Vector((
                    random.uniform(-0.4, 0.4),
                    random.uniform(-0.4, 0.4),
                    random.uniform(-0.15, 0.35)
                )) * props.canopy_size
                cluster_pos = anchor_pos + offset
                cluster_rad = props.canopy_size * random.uniform(0.65, 1.25)

                ret = bmesh.ops.create_icosphere(
                    bm,
                    subdivisions=2,
                    radius=cluster_rad
                )
                verts = ret['verts']

                seed_offset = Vector((random.uniform(0, 100), random.uniform(0, 100), random.uniform(0, 100)))
                for v in verts:
                    n_val = noise.noise(v.co * 1.4 + seed_offset)
                    v.co += v.co.normalized() * (n_val * 0.28 * cluster_rad)
                    if v.co.z < 0:
                        v.co.z *= 0.62
                    v.co += cluster_pos

            for f in bm.faces:
                f.smooth = True

            bm.to_mesh(leaf_mesh)
            bm.free()

            leaf_mat = update_leaf_material(props.leaf_color_top, props.leaf_color_bottom)
            leaf_obj.data.materials.append(leaf_mat)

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

            dt_mod = leaf_obj.modifiers.new(name="Smooth_Ghibli_Normals", type='DATA_TRANSFER')
            dt_mod.object = norm_sphere
            dt_mod.use_loop_data = True
            dt_mod.data_types_loops = {'CUSTOM_NORMAL'}
            dt_mod.loop_mapping = 'NEAREST_POLYNOR'

        bpy.ops.object.select_all(action='DESELECT')
        root_empty.select_set(True)
        context.view_layer.objects.active = root_empty

        return {'FINISHED'}


class VIEW3D_PT_stylized_tree_panel(bpy.types.Panel):
    bl_label = "Stylized Tree Pro"
    bl_idname = "VIEW3D_PT_stylized_tree_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Stylized Tree'

    def draw(self, context):
        layout = self.layout
        props = context.scene.stylized_tree_props

        row_live = layout.row()
        row_live.prop(props, "live_update", icon='FILE_REFRESH')

        box_presets = layout.box()
        box_presets.label(text="Быстрые пресеты:", icon='PRESET')
        grid = box_presets.grid_flow(columns=2, align=True)
        grid.operator("tree.apply_preset", text="Лето").preset_type = 'SUMMER'
        grid.operator("tree.apply_preset", text="Сакура").preset_type = 'SAKURA'
        grid.operator("tree.apply_preset", text="Осень").preset_type = 'AUTUMN'
        grid.operator("tree.apply_preset", text="Магия").preset_type = 'MAGIC'

        box = layout.box()
        box.label(text="Ствол и ветки:", icon='OUTLINER_OB_CURVES')
        box.prop(props, "seed")
        box.prop(props, "trunk_height")
        box.prop(props, "trunk_radius")
        box.prop(props, "gnarl_strength")
        box.prop(props, "branch_levels")
        box.prop(props, "spread")

        box_roots = layout.box()
        box_roots.label(text="Корневая система:", icon='FORCE_TURBULENCE')
        box_roots.prop(props, "roots_count")
        if props.roots_count > 0:
            box_roots.prop(props, "roots_spread")

        box_canopy = layout.box()
        box_canopy.label(text="Крона и Ghibli-шейдер:", icon='SHADING_RENDERED')
        box_canopy.prop(props, "canopy_density")
        box_canopy.prop(props, "canopy_size")
        box_canopy.prop(props, "leaf_color_top")
        box_canopy.prop(props, "leaf_color_bottom")

        layout.separator()
        row = layout.row()
        row.scale_y = 1.6
        op = row.operator("mesh.generate_stylized_tree", icon='SHADERFX')
        op.replace_active = False


classes = (
    StylizedTreeProperties,
    TREE_OT_apply_preset,
    MESH_OT_generate_stylized_tree,
    VIEW3D_PT_stylized_tree_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.stylized_tree_props = bpy.props.PointerProperty(type=StylizedTreeProperties)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.stylized_tree_props


if __name__ == "__main__":
    register()

