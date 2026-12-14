bl_info = {
    "name": "Quick Brick Wall",
    "author": "Senior Technical Artist",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Quick Bricks",
    "description": "Fast procedural 3D brick cladding on selected faces",
    "category": "Mesh",
}


import bpy
import bmesh
import random
from mathutils import Vector, Matrix
from bpy.props import FloatProperty, IntProperty, BoolProperty, PointerProperty
from bpy.types import Panel, Operator, PropertyGroup


class QBW_Properties(PropertyGroup):
    brick_length: FloatProperty(name="Length", default=0.25, min=0.05, max=2.0, unit='LENGTH')
    brick_height: FloatProperty(name="Height", default=0.065, min=0.02, max=1.0, unit='LENGTH')
    brick_depth: FloatProperty(name="Depth", default=0.03, min=0.005, max=0.5, unit='LENGTH')
    mortar_gap: FloatProperty(name="Mortar Gap", default=0.012, min=0.001, max=0.1, unit='LENGTH')
    bevel_size: FloatProperty(name="Bevel", default=0.004, min=0.0, max=0.05, unit='LENGTH')
    random_depth: FloatProperty(name="Jitter Depth", default=0.006, min=0.0, max=0.05, unit='LENGTH')
    seed: IntProperty(name="Seed", default=42, min=0, max=9999)
    separate_obj: BoolProperty(name="As Separate Object", default=True)


def add_brick_box(bm, matrix, size_x, size_y, size_z):
    """Создает один кирпич (без задней невидимой грани для оптимизации)."""
    hx, hy = size_x * 0.5, size_y * 0.5
    verts = [
        bm.verts.new(matrix @ Vector((-hx, -hy, 0.0))),
        bm.verts.new(matrix @ Vector((hx, -hy, 0.0))),
        bm.verts.new(matrix @ Vector((hx, hy, 0.0))),
        bm.verts.new(matrix @ Vector((-hx, hy, 0.0))),
        bm.verts.new(matrix @ Vector((-hx, -hy, size_z))),
        bm.verts.new(matrix @ Vector((hx, -hy, size_z))),
        bm.verts.new(matrix @ Vector((hx, hy, size_z))),
        bm.verts.new(matrix @ Vector((-hx, hy, size_z))),
    ]
    faces = [
        (4, 5, 6, 7),  # Передняя грань
        (0, 1, 5, 4),  # Низ
        (1, 2, 6, 5),  # Право
        (2, 3, 7, 6),  # Верх
        (3, 0, 4, 7),  # Лево
    ]
    for f in faces:
        bm.faces.new([verts[i] for i in f])


class QBW_OT_GenerateBricks(Operator):
    bl_idname = "qbw.generate_bricks"
    bl_label = "Generate Bricks"
    bl_description = "Сгенерировать кирпичную кладку на выбранных полигонах"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'WARNING'}, "Выберите меш-объект!")
            return {'CANCELLED'}

        props = context.scene.qbw_props
        rng = random.Random(props.seed)

        was_edit = (obj.mode == 'EDIT')
        if was_edit:
            bm_src = bmesh.from_edit_mesh(obj.data)
            target_faces = [f for f in bm_src.faces if f.select]
        else:
            bm_src = bmesh.new()
            bm_src.from_mesh(obj.data)
            target_faces = list(bm_src.faces)

        if not target_faces:
            if not was_edit:
                bm_src.free()
            self.report({'WARNING'}, "Выделите хотя бы один полигон!")
            return {'CANCELLED'}

        bm_bricks = bmesh.new()
        step_x = props.brick_length + props.mortar_gap
        step_y = props.brick_height + props.mortar_gap

        for face in target_faces:
            if len(face.verts) < 3:
                continue

            # Локальный базис полигона (X - вдоль первого ребра, Z - нормаль, Y - вверх)
            normal = face.normal.normalized()
            v0 = face.verts[0].co
            v1 = face.verts[1].co
            tangent = (v1 - v0).normalized()
            bitangent = normal.cross(tangent).normalized()

            rot_mat = Matrix((
                (tangent.x, bitangent.x, normal.x, 0.0),
                (tangent.y, bitangent.y, normal.y, 0.0),
                (tangent.z, bitangent.z, normal.z, 0.0),
                (0.0,       0.0,         0.0,      1.0),
            ))
            rot_inv = rot_mat.inverted()

            # Переводим вершины грани в 2D-координаты полигона
            local_pts = [rot_inv @ (v.co - v0) for v in face.verts]
            min_x = min(p.x for p in local_pts)
            max_x = max(p.x for p in local_pts)
            min_y = min(p.y for p in local_pts)
            max_y = max(p.y for p in local_pts)

            row = 0
            y = min_y + props.brick_height * 0.5
            while y + props.brick_height * 0.25 <= max_y:
                offset_x = (step_x * 0.5) if (row % 2 == 1) else 0.0
                x = min_x + offset_x + props.brick_length * 0.5

                while x - props.brick_length * 0.25 <= max_x:
                    # Обрезаем кирпичи по границам полигона
                    left = max(x - props.brick_length * 0.5, min_x)
                    right = min(x + props.brick_length * 0.5, max_x)
                    top = min(y + props.brick_height * 0.5, max_y)
                    bot = max(y - props.brick_height * 0.5, min_y)

                    w = right - left
                    h = top - bot
                    if w > 0.02 and h > 0.015:
                        cx = (left + right) * 0.5
                        cy = (bot + top) * 0.5
                        world_pos = v0 + (rot_mat @ Vector((cx, cy, 0.0)))
                        brick_mat = Matrix.Translation(world_pos) @ rot_mat
                        depth = props.brick_depth + rng.uniform(-props.random_depth, props.random_depth)
                        add_brick_box(bm_bricks, brick_mat, w, h, max(0.005, depth))

                    x += step_x
                y += step_y
                row += 1

        # Фаска и сглаживание
        if props.bevel_size > 0.0001 and bm_bricks.edges:
            bmesh.ops.bevel(
                bm_bricks,
                geom=list(bm_bricks.edges),
                offset=props.bevel_size,
                segments=1,
                affect='EDGES',
                clamp_overlap=True,
            )

        for f in bm_bricks.faces:
            f.smooth = True

        # Вывод результата
        if props.separate_obj:
            mesh_out = bpy.data.meshes.new(name=f"{obj.name}_Bricks")
            bm_bricks.to_mesh(mesh_out)
            bm_bricks.free()
            brick_obj = bpy.data.objects.new(name=f"{obj.name}_Bricks", object_data=mesh_out)
            brick_obj.matrix_world = obj.matrix_world.copy()
            context.collection.objects.link(brick_obj)
        else:
            if was_edit:
                bpy.ops.object.mode_set(mode='OBJECT')
            bm_merge = bmesh.new()
            bm_merge.from_mesh(obj.data)
            temp_mesh = bpy.data.meshes.new("temp_bricks")
            bm_bricks.to_mesh(temp_mesh)
            bm_bricks.free()
            bm_merge.from_mesh(temp_mesh)
            bpy.data.meshes.remove(temp_mesh)
            bm_merge.to_mesh(obj.data)
            bm_merge.free()
            obj.data.update()
            if was_edit:
                bpy.ops.object.mode_set(mode='EDIT')

        if not was_edit:
            bm_src.free()

        self.report({'INFO'}, "Кирпичная кладка создана")
        return {'FINISHED'}


class QBW_PT_Panel(Panel):
    bl_label = "Quick Brick Wall"
    bl_idname = "QBW_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Quick Bricks"

    def draw(self, context):
        layout = self.layout
        props = context.scene.qbw_props

        col = layout.column(align=True)
        col.prop(props, "brick_length")
        col.prop(props, "brick_height")
        col.prop(props, "brick_depth")
        col.prop(props, "mortar_gap")
        col.separator()
        col.prop(props, "bevel_size")
        col.prop(props, "random_depth")
        col.prop(props, "seed")
        col.separator()
        col.prop(props, "separate_obj")

        layout.separator()
        row = layout.row()
        row.scale_y = 1.4
        row.operator("qbw.generate_bricks", icon='MOD_BUILD')


classes = (QBW_Properties, QBW_OT_GenerateBricks, QBW_PT_Panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.qbw_props = PointerProperty(type=QBW_Properties)


def unregister():
    if hasattr(bpy.types.Scene, "qbw_props"):
        del bpy.types.Scene.qbw_props
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
