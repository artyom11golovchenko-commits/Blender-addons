import bpy
import bmesh
from mathutils import Vector
from bpy.types import Operator

from . import builders
from .mesh_utils import (
    get_or_create_material,
    apply_box_uv_and_materials,
    apply_bevel,
    apply_auto_smooth,
)


class GMK_OT_GenerateModule(Operator):
    bl_idname = "gmk.generate_module"
    bl_label = "Generate Module"
    bl_description = "Сгенерировать оптимизированный модульный меш"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.gmk_props
        m_type = props.module_type

        w_cm = int(round(props.width * 100))
        h_cm = int(round(props.height * 100))
        name_map = {
            'WALL_SOLID': f"SM_Wall_Solid_{w_cm}x{h_cm}",
            'WALL_WINDOW': f"SM_Wall_Window_{w_cm}x{h_cm}",
            'WALL_DOOR': f"SM_Wall_Door_{w_cm}x{h_cm}",
            'FLOOR': f"SM_Floor_{w_cm}x{w_cm}",
            'CORNER_OUTER': f"SM_Corner_Outer_{h_cm}",
            'PILLAR': f"SM_Pillar_{h_cm}",
        }
        asset_name = name_map.get(m_type, "SM_Modular_Piece")

        bm = bmesh.new()

        builder_map = {
            'WALL_SOLID': builders.build_wall_solid,
            'WALL_WINDOW': builders.build_wall_window,
            'WALL_DOOR': builders.build_wall_door,
            'FLOOR': builders.build_floor,
            'CORNER_OUTER': builders.build_corner_outer,
            'PILLAR': builders.build_pillar,
        }
        builder_func = builder_map.get(m_type)
        if builder_func:
            builder_func(bm, props)

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
        apply_bevel(bm, props.bevel_width)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        apply_box_uv_and_materials(bm, texel_scale=1.0)

        mesh = bpy.data.meshes.new(name=asset_name + "_Mesh")
        bm.to_mesh(mesh)
        bm.free()

        obj = bpy.data.objects.new(name=asset_name, object_data=mesh)
        context.collection.objects.link(obj)

        if props.spawn_at_cursor:
            obj.location = context.scene.cursor.location.copy()
        else:
            obj.location = Vector((0.0, 0.0, 0.0))

        mat_base = get_or_create_material("M_Modular_Blockout", (0.45, 0.48, 0.52, 1.0))
        mat_trim = get_or_create_material("M_Modular_Trim", (0.22, 0.25, 0.29, 1.0))
        obj.data.materials.append(mat_base)
        obj.data.materials.append(mat_trim)

        apply_auto_smooth(obj, angle_deg=35.0)

        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj

        self.report({'INFO'}, f"Generated: {asset_name} ({len(mesh.polygons)} polys)")
        return {'FINISHED'}
