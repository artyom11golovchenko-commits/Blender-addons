import bpy
import bmesh


def get_or_create_material(name: str, color: tuple):
    """Возвращает существующий материал или создает новый базовый PBR материал."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        if mat.node_tree:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = color
                bsdf.inputs["Roughness"].default_value = 0.75
    return mat


def apply_box_uv_and_materials(bm, texel_scale: float = 1.0):
    """Генерирует Box-проекцию UV в реальном масштабе (1м = 1.0 UV)."""
    uv_layer = bm.loops.layers.uv.verify()

    for face in bm.faces:
        n = face.normal
        nx, ny, nz = abs(n.x), abs(n.y), abs(n.z)

        for loop in face.loops:
            co = loop.vert.co
            if nz >= nx and nz >= ny:
                u, v = co.x, co.y
            elif nx >= ny and nx >= nz:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z

            loop[uv_layer].uv = (u * texel_scale, v * texel_scale)


def apply_bevel(bm, bevel_width: float):
    """Применяет фаску к острым ребрам (>= 45 градусов) с сохранением квадовой сетки."""
    if bevel_width <= 0.0001:
        return

    bm.normal_update()
    target_edges = []
    threshold = 45.0 * (3.14159265 / 180.0)

    for edge in bm.edges:
        if len(edge.link_faces) == 2:
            if edge.calc_face_angle(0.0) >= threshold:
                target_edges.append(edge)

    if target_edges:
        bmesh.ops.bevel(
            bm,
            geom=target_edges,
            offset=bevel_width,
            offset_type='OFFSET',
            segments=1,
            profile=0.5,
            affect='EDGES',
            clamp_overlap=True,
        )


def apply_auto_smooth(obj, angle_deg: float = 35.0):
    """Настраивает сглаживание нормалей с учетом изменений API в Blender 4.1+."""
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()

    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = angle_deg * (3.14159265 / 180.0)
    else:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        angle_rad = angle_deg * (3.14159265 / 180.0)
        for edge in bm.edges:
            if len(edge.link_faces) == 2:
                face_angle = edge.calc_face_angle(0.0)
                edge.smooth = face_angle <= angle_rad
            else:
                edge.smooth = False
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
