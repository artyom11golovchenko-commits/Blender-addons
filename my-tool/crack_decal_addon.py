bl_info = {
    "name": "3D Surface Cracks & Decals",
    "author": "AI Assistant",
    "version": (1, 0),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar (N) > 3D Decals",
    "description": "Создает 3D-трещины и разломы, повторяющие форму поверхности",
    "category": "Object",
}

import bpy
import bmesh
from bpy.props import FloatProperty, IntProperty, EnumProperty


class OBJECT_OT_add_3d_crack_decal(bpy.types.Operator):
    """Создать 3D декаль трещины/разлома на выбранном объекте"""
    bl_idname = "object.add_3d_crack_decal"
    bl_label = "Создать 3D Трещину"
    bl_options = {'REGISTER', 'UNDO'}

    size: FloatProperty(
        name="Размер",
        default=1.0,
        min=0.05,
        max=50.0,
        description="Размер области декали"
    )
    resolution: IntProperty(
        name="Детализация сетки",
        default=64,
        min=10,
        max=256,
        description="Плотность полигонов для качественного выдавливания"
    )
    depth: FloatProperty(
        name="Глубина разлома",
        default=-0.05,
        min=-2.0,
        max=2.0,
        description="Глубина вдавливания (отрицательная) или выпуклости"
    )
    crack_scale: FloatProperty(
        name="Масштаб трещин",
        default=0.35,
        min=0.01,
        max=5.0,
        description="Размер ячеек трещин"
    )
    offset: FloatProperty(
        name="Отступ от поверхности",
        default=0.002,
        min=0.0,
        max=0.5,
        description="Минимальный зазор, чтобы избежать мерцания (Z-fighting)"
    )

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.active_object.type == 'MESH'

    def execute(self, context):
        target_obj = context.active_object
        cursor_loc = context.scene.cursor.location.copy()

        # 1. Создаем плотную сетку (Grid) в позиции 3D-курсора
        mesh = bpy.data.meshes.new("Crack_Decal_Mesh")
        decal_obj = bpy.data.objects.new("Crack_Decal", mesh)
        context.collection.objects.link(decal_obj)
        decal_obj.location = cursor_loc

        bm = bmesh.new()
        bmesh.ops.create_grid(
            bm,
            x_segments=self.resolution,
            y_segments=self.resolution,
            size=self.size / 2.0
        )
        bm.to_mesh(mesh)
        bm.free()

        # Сглаживаем отображение
        for poly in mesh.polygons:
            poly.use_smooth = True

        # 2. Настраиваем текстуру трещин (Voronoi Distance to Edge)
        tex_name = "Crack_Voronoi_Tex"
        if tex_name in bpy.data.textures:
            tex = bpy.data.textures[tex_name]
        else:
            tex = bpy.data.textures.new(tex_name, type='VORONOI')
            tex.distance_metric = 'DISTANCE_SQUARED'
            # В Blender 3.0+ используется 'DISTANCE_TO_EDGE' для четких линий трещин
            try:
                tex.feature = 'DISTANCE_TO_EDGE'
            except AttributeError:
                pass
            tex.noise_scale = self.crack_scale
            tex.contrast = 2.5

        # 3. Создаем группу вершин для затухания краев (чтобы декаль плавно сходила на нет)
        vgroup = decal_obj.vertex_groups.new(name="Edge_Falloff")
        max_dist = self.size / 2.0
        for v in mesh.vertices:
            dist = max(abs(v.co.x), abs(v.co.y))
            # Плавный градиент от центра к краям
            weight = max(0.0, 1.0 - (dist / max_dist) ** 2)
            vgroup.add([v.index], weight, 'REPLACE')

        # 4. Модификатор Shrinkwrap (приклеивает сетку к целевому объекту)
        shrink = decal_obj.modifiers.new(name="Shrinkwrap_Surface", type='SHRINKWRAP')
        shrink.target = target_obj
        shrink.wrap_method = 'PROJECT'
        shrink.use_negative_direction = True
        shrink.use_positive_direction = True
        shrink.offset = self.offset

        # 5. Модификатор Displace (выдавливает 3D-трещины)
        disp = decal_obj.modifiers.new(name="Displace_Cracks", type='DISPLACE')
        disp.texture = tex
        disp.texture_coords = 'OBJECT'
        disp.texture_coords_object = decal_obj
        disp.strength = self.depth
        disp.mid_level = 0.2
        disp.vertex_group = vgroup.name

        # 6. Добавляем базовый материал, если его нет
        mat_name = "Crack_Decal_Mat"
        if mat_name not in bpy.data.materials:
            mat = bpy.data.materials.new(name=mat_name)
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.15, 0.14, 0.13, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.85
        else:
            mat = bpy.data.materials[mat_name]
        decal_obj.data.materials.append(mat)

        # Выделяем созданную декаль
        bpy.ops.object.select_all(action='DESELECT')
        decal_obj.select_set(True)
        context.view_layer.objects.active = decal_obj

        return {'FINISHED'}


class VIEW3D_PT_3d_decals_panel(bpy.types.Panel):
    """Панель управления 3D-декалями в боковом меню"""
    bl_label = "3D Surface Decals"
    bl_idname = "VIEW3D_PT_3d_decals_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = '3D Decals'

    def draw(self, context):
        layout = self.layout
        obj = context.active_object

        box = layout.box()
        box.label(text="Создание новой декали:", icon='MOD_DISPLACE')
        
        if obj and obj.type == 'MESH':
            box.label(text=f"Цель: {obj.name}", icon='OBJECT_DATA')
            box.operator("object.add_3d_crack_decal", icon='ADD')
        else:
            box.label(text="Выберите MESH-объект!", icon='ERROR')

        # Быстрые настройки, если выбрана уже созданная декаль
        if obj and "Displace_Cracks" in obj.modifiers:
            box2 = layout.box()
            box2.label(text="Настройки выбранной декали:", icon='PREFERENCES')
            disp = obj.modifiers["Displace_Cracks"]
            shrink = obj.modifiers.get("Shrinkwrap_Surface")
            
            box2.prop(disp, "strength", text="Глубина")
            box2.prop(disp, "mid_level", text="Ширина трещин")
            if disp.texture:
                box2.prop(disp.texture, "noise_scale", text="Масштаб узора")
            if shrink:
                box2.prop(shrink, "offset", text="Отступ")


classes = (
    OBJECT_OT_add_3d_crack_decal,
    VIEW3D_PT_3d_decals_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
