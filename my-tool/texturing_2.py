bl_info = {
    "name": "Ghibli & Anime Toon Material Generator",
    "author": "AI Assistant",
    "version": (3, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Toon Mat",
    "description": "Сочные стилизованные Toon/Anime материалы с обводкой (13 пресетов)",
    "category": "Material",
}

import bpy
import bmesh
from bpy.props import EnumProperty

PRESET_ITEMS = [
    ('WOOD', "1. Дерево (Wood)", "Продольные древесные волокна и сучки"),
    ('STONE', "2. Камень (Stone)", "Стилизованный камень со сколами и зерном"),
    ('CONCRETE', "3. Бетон (Concrete)", "Чистый бетон с мягкими пятнами"),
    ('BRICKS', "4. Кирпичи (Bricks)", "Ровная кирпичная кладка со швами"),
    ('WATER', "5. Вода (Water)", "Насыщенная океанская вода с тонкими волнами"),
    ('FOLIAGE', "6. Листва (Foliage)", "Сочная листва Ghibli с пятнами света и тени"),
    ('GLASS', "7. Стекло (Glass)", "Полупрозрачное стекло с диагональными бликами"),
    ('ROOF_TILES', "8. Черепица (Roof Tiles)", "Аккуратная черепичная кладка"),
    ('METAL', "9. Металл (Stylized Metal)", "Кузовной металл с узкими аниме-бликами"),
    ('FABRIC', "10. Ткань (Fabric)", "Мягкая ткань с мелким переплетением"),
    ('SAND', "11. Песок (Sand)", "Теплый песок с барханами и искрами"),
    ('LAVA', "12. Лава / Магма (Lava)", "Черная корка и раскаленная оранжевая магма"),
    ('ICE', "13. Лед (Ice)", "Насыщенный лед с трещинами и бликами"),
]

def setup_toon_base(mat, light_col, shadow_col, shadow_pos=0.42, brush_distort=0.05, detail_col=None, use_uv=False):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (950, 0)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-1100, 0)

    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.name = "Toon_Mapping"
    mapping.location = (-900, 0)
    coord_socket = tex_coord.outputs["UV"] if use_uv else tex_coord.outputs["Object"]
    nt.links.new(coord_socket, mapping.inputs["Vector"])

    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.location = (-500, 260)

    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    s2rgb.location = (-300, 260)
    nt.links.new(diffuse.outputs["BSDF"], s2rgb.inputs["Shader"])

    brush_noise = nt.nodes.new("ShaderNodeTexNoise")
    brush_noise.location = (-500, 60)
    brush_noise.inputs["Scale"].default_value = 5.0
    brush_noise.inputs["Detail"].default_value = 3.0
    nt.links.new(mapping.outputs["Vector"], brush_noise.inputs["Vector"])

    math_sub = nt.nodes.new("ShaderNodeMath")
    math_sub.operation = 'SUBTRACT'
    math_sub.inputs[1].default_value = 0.5
    math_sub.location = (-300, 60)
    nt.links.new(brush_noise.outputs["Fac"], math_sub.inputs[0])

    brush_strength = nt.nodes.new("ShaderNodeMath")
    brush_strength.name = "Toon_Brush_Strength"
    brush_strength.operation = 'MULTIPLY'
    brush_strength.inputs[1].default_value = brush_distort
    brush_strength.location = (-120, 60)
    nt.links.new(math_sub.outputs["Value"], brush_strength.inputs[0])

    add_light = nt.nodes.new("ShaderNodeMath")
    add_light.operation = 'ADD'
    add_light.location = (60, 180)
    nt.links.new(s2rgb.outputs["Color"], add_light.inputs[0])
    nt.links.new(brush_strength.outputs["Value"], add_light.inputs[1])

    cel_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cel_ramp.name = "Toon_Cel_Ramp"
    cel_ramp.location = (250, 180)
    cel_ramp.color_ramp.interpolation = 'CONSTANT'
    cel_ramp.color_ramp.elements[0].position = 0.0
    cel_ramp.color_ramp.elements[0].color = shadow_col
    cel_ramp.color_ramp.elements[1].position = shadow_pos
    cel_ramp.color_ramp.elements[1].color = light_col
    nt.links.new(add_light.outputs["Value"], cel_ramp.inputs["Fac"])

    detail_mix = nt.nodes.new("ShaderNodeMix")
    detail_mix.name = "Toon_Detail_Mix"
    detail_mix.data_type = 'RGBA'
    detail_mix.inputs["Factor"].default_value = 0.0
    detail_mix.inputs[7].default_value = detail_col if detail_col else shadow_col
    detail_mix.location = (620, 100)

    nt.links.new(cel_ramp.outputs["Color"], detail_mix.inputs[6])
    nt.links.new(detail_mix.outputs[2], out.inputs["Surface"])

    return nt, mapping, cel_ramp, detail_mix, out

def build_preset_nodes(mat, preset_id):
    # 1. ДЕРЕВО: Вытянутые вдоль оси волокна + годовые кольца
    if preset_id == 'WOOD':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.48, 0.24, 0.09, 1.0),
            shadow_col=(0.22, 0.09, 0.03, 1.0),
            shadow_pos=0.42,
            brush_distort=0.04,
            detail_col=(0.14, 0.05, 0.02, 1.0)
        )
        mapping.inputs["Scale"].default_value = (1.5, 14.0, 1.5)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-500, -220)
        noise.inputs["Scale"].default_value = 3.5
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Distortion"].default_value = 1.8
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.36
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(noise.outputs["Fac"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 2. КАМЕНЬ: Гранитные сколы и зерно вместо "черепашьей сетки"
    elif preset_id == 'STONE':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.48, 0.51, 0.56, 1.0),
            shadow_col=(0.20, 0.23, 0.29, 1.0),
            shadow_pos=0.44,
            brush_distort=0.06,
            detail_col=(0.13, 0.15, 0.20, 1.0)
        )
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-500, -220)
        noise.inputs["Scale"].default_value = 10.0
        noise.inputs["Detail"].default_value = 8.0
        noise.inputs["Roughness"].default_value = 0.75
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.34
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(noise.outputs["Fac"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 3. БЕТОН: Мягкие строительные пятна и поры
    elif preset_id == 'CONCRETE':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.58, 0.59, 0.58, 1.0),
            shadow_col=(0.30, 0.32, 0.35, 1.0),
            shadow_pos=0.45,
            brush_distort=0.07,
            detail_col=(0.42, 0.43, 0.44, 1.0)
        )
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-500, -220)
        noise.inputs["Scale"].default_value = 22.0
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.32
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(noise.outputs["Fac"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 4. КИРПИЧИ: Через UV-координаты (ровная кладка на всех сторонах!)
    elif preset_id == 'BRICKS':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.68, 0.20, 0.12, 1.0),
            shadow_col=(0.34, 0.08, 0.08, 1.0),
            shadow_pos=0.45,
            brush_distort=0.03,
            detail_col=(0.55, 0.52, 0.48, 1.0),
            use_uv=True
        )
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-450, -220)
        brick.inputs["Scale"].default_value = 6.0
        brick.inputs["Mortar Size"].default_value = 0.03
        brick.inputs["Mortar Smooth"].default_value = 0.0
        brick.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
        brick.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
        brick.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(mapping.outputs["Vector"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], detail_mix.inputs["Factor"])
    # 5. ВОДА: Насыщенная океанско-бирюзовая вода с тонкими волнами пены
    elif preset_id == 'WATER':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.02, 0.45, 0.88, 1.0),
            shadow_col=(0.01, 0.18, 0.55, 1.0),
            shadow_pos=0.35,
            brush_distort=0.06,
            detail_col=(0.88, 0.98, 1.0, 1.0)
        )
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = 'DISTANCE_TO_EDGE'
        vor.location = (-450, -220)
        vor.inputs["Scale"].default_value = 9.0
        nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.035
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(vor.outputs["Distance"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.location = (780, 100)
        emit.inputs["Strength"].default_value = 1.15
        nt.links.new(detail_mix.outputs[2], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    # 6. ЛИСТВА: Сочная зелень Ghibli с выраженными кучками листьев
    elif preset_id == 'FOLIAGE':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.24, 0.58, 0.14, 1.0),
            shadow_col=(0.06, 0.28, 0.16, 1.0),
            shadow_pos=0.44,
            brush_distort=0.09,
            detail_col=(0.42, 0.76, 0.20, 1.0)
        )
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-450, -220)
        vor.inputs["Scale"].default_value = 16.0
        nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.32
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(vor.outputs["Distance"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 7. СТЕКЛО: Полупрозрачное стекло с жесткими диагональными бликами
    elif preset_id == 'GLASS':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.45, 0.85, 0.98, 1.0),
            shadow_col=(0.20, 0.55, 0.80, 1.0),
            shadow_pos=0.45,
            brush_distort=0.02,
            detail_col=(1.0, 1.0, 1.0, 1.0)
        )
        diag_map = nt.nodes.new("ShaderNodeMapping")
        diag_map.location = (-680, -220)
        diag_map.inputs["Rotation"].default_value = (0.0, 0.0, 0.7854)
        nt.links.new(mapping.outputs["Vector"], diag_map.inputs["Vector"])

        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.location = (-450, -220)
        wave.inputs["Scale"].default_value = 2.2
        nt.links.new(diag_map.outputs["Vector"], wave.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (0, 0, 0, 1)
        mask.color_ramp.elements[1].position = 0.80
        mask.color_ramp.elements[1].color = (1, 1, 1, 1)
        nt.links.new(wave.outputs["Fac"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.location = (620, -150)
        nt.links.new(detail_mix.outputs[2], transp.inputs["Color"])

        mix_glass = nt.nodes.new("ShaderNodeMixShader")
        mix_glass.location = (820, -50)
        mix_glass.inputs["Fac"].default_value = 0.45
        nt.links.new(transp.outputs["BSDF"], mix_glass.inputs[1])
        nt.links.new(detail_mix.outputs[2], mix_glass.inputs[2])
        nt.links.new(mix_glass.outputs["Shader"], out.inputs["Surface"])

    # 8. ЧЕРЕПИЦА: Через UV-координаты для ровной кладки на скатах крыш
    elif preset_id == 'ROOF_TILES':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.78, 0.24, 0.14, 1.0),
            shadow_col=(0.38, 0.08, 0.10, 1.0),
            shadow_pos=0.45,
            brush_distort=0.03,
            detail_col=(0.22, 0.04, 0.06, 1.0),
            use_uv=True
        )
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-450, -220)
        brick.inputs["Scale"].default_value = 7.0
        brick.inputs["Mortar Size"].default_value = 0.035
        brick.inputs["Mortar Smooth"].default_value = 0.0
        brick.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
        brick.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
        brick.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
        nt.links.new(mapping.outputs["Vector"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], detail_mix.inputs["Factor"])

    # 9. МЕТАЛЛ: Благородный кузовной металл с узкими резкими аниме-бликами
    elif preset_id == 'METAL':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.14, 0.42, 0.85, 1.0),
            shadow_col=(0.05, 0.18, 0.48, 1.0),
            shadow_pos=0.44,
            brush_distort=0.02,
            detail_col=(0.95, 0.98, 1.0, 1.0)
        )
        glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
        glossy.location = (-550, -220)
        glossy.inputs["Roughness"].default_value = 0.08

        g2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
        g2rgb.location = (-350, -220)
        nt.links.new(glossy.outputs["BSDF"], g2rgb.inputs["Shader"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-150, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (0, 0, 0, 1)
        mask.color_ramp.elements[1].position = 0.88  # Узкий, аккуратный блик (только 12% самых ярких зон)
        mask.color_ramp.elements[1].color = (1, 1, 1, 1)
        nt.links.new(g2rgb.outputs["Color"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 10. ТКАНЬ: Мягкие живописные складки + мелкое переплетение нитей
    elif preset_id == 'FABRIC':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.76, 0.22, 0.28, 1.0),
            shadow_col=(0.38, 0.08, 0.16, 1.0),
            shadow_pos=0.44,
            brush_distort=0.06,
            detail_col=(0.88, 0.36, 0.42, 1.0)
        )
        checker = nt.nodes.new("ShaderNodeTexChecker")
        checker.location = (-350, -220)
        checker.inputs["Scale"].default_value = 90.0
        nt.links.new(mapping.outputs["Vector"], checker.inputs["Vector"])
        nt.links.new(checker.outputs["Fac"], detail_mix.inputs["Factor"])

    # 11. ПЕСОК: Теплый золотистый песок с редкими искрами
    elif preset_id == 'SAND':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.92, 0.72, 0.36, 1.0),
            shadow_col=(0.62, 0.38, 0.22, 1.0),
            shadow_pos=0.42,
            brush_distort=0.07,
            detail_col=(1.0, 0.96, 0.75, 1.0)
        )
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-450, -220)
        vor.inputs["Scale"].default_value = 110.0
        nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.07
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(vor.outputs["Distance"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

    # 12. ЛАВА / МАГМА: Насыщенная раскаленная магма + темная вулканическая корка
    elif preset_id == 'LAVA':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.14, 0.04, 0.04, 1.0),   # Темная корка на свету
            shadow_col=(0.03, 0.02, 0.02, 1.0),  # Почти черная корка в тени
            shadow_pos=0.45,
            brush_distort=0.04,
            detail_col=(1.0, 0.16, 0.0, 1.0)     # Насыщенный огненно-оранжевый (не выцветает в AgX!)
        )
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-680, -220)
        noise.inputs["Scale"].default_value = 4.0
        noise.inputs["Distortion"].default_value = 1.2
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = 'DISTANCE_TO_EDGE'
        vor.location = (-450, -220)
        vor.inputs["Scale"].default_value = 8.5
        nt.links.new(noise.outputs["Color"], vor.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.11
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(vor.outputs["Distance"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

        emit = nt.nodes.new("ShaderNodeEmission")
        emit.location = (780, 100)
        emit.inputs["Strength"].default_value = 2.4
        nt.links.new(detail_mix.outputs[2], emit.inputs["Color"])
        nt.links.new(emit.outputs["Emission"], out.inputs["Surface"])

    # 13. ЛЕД: Насыщенный ледяной голубой с тонкими трещинами
    elif preset_id == 'ICE':
        nt, mapping, cel_ramp, detail_mix, out = setup_toon_base(
            mat,
            light_col=(0.25, 0.72, 0.96, 1.0),
            shadow_col=(0.08, 0.35, 0.72, 1.0),
            shadow_pos=0.42,
            brush_distort=0.04,
            detail_col=(0.90, 0.98, 1.0, 1.0)
        )
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.feature = 'DISTANCE_TO_EDGE'
        vor.location = (-450, -220)
        vor.inputs["Scale"].default_value = 6.0
        nt.links.new(mapping.outputs["Vector"], vor.inputs["Vector"])

        mask = nt.nodes.new("ShaderNodeValToRGB")
        mask.location = (-180, -220)
        mask.color_ramp.interpolation = 'CONSTANT'
        mask.color_ramp.elements[0].position = 0.0
        mask.color_ramp.elements[0].color = (1, 1, 1, 1)
        mask.color_ramp.elements[1].position = 0.03
        mask.color_ramp.elements[1].color = (0, 0, 0, 1)
        nt.links.new(vor.outputs["Distance"], mask.inputs["Fac"])
        nt.links.new(mask.outputs["Color"], detail_mix.inputs["Factor"])

        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.location = (620, -150)
        transp.inputs["Color"].default_value = (0.65, 0.88, 1.0, 1.0)

        mix_ice = nt.nodes.new("ShaderNodeMixShader")
        mix_ice.location = (820, -50)
        mix_ice.inputs["Fac"].default_value = 0.25
        nt.links.new(transp.outputs["BSDF"], mix_ice.inputs[1])
        nt.links.new(detail_mix.outputs[2], mix_ice.inputs[2])
        nt.links.new(mix_ice.outputs["Shader"], out.inputs["Surface"])

# =========================================================================
# ОБВОДКА (OUTLINE) И ОПЕРАТОР ПРИМЕНЕНИЯ
# =========================================================================

def get_or_create_outline_material():
    mat_name = "Toon_Outline_Mat"
    mat = bpy.data.materials.get(mat_name)
    if not mat:
        mat = bpy.data.materials.new(name=mat_name)
        mat.use_nodes = True
        mat.use_backface_culling = True
        nt = mat.node_tree
        nt.nodes.clear()

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (300, 0)

        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.name = "Outline_BSDF"
        bsdf.location = (0, 0)
        bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        bsdf.inputs["Roughness"].default_value = 1.0
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.0
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (0.03, 0.02, 0.02, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 1.0

        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

class TOON_OT_ApplyMaterial(bpy.types.Operator):
    """Применить стилизованный Ghibli Toon-материал и обводку"""
    bl_idname = "toon.apply_material"
    bl_label = "Применить текстуру"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != 'MESH':
            self.report({'WARNING'}, "Выберите меш-объект (Mesh) в сцене!")
            return {'CANCELLED'}

        preset_id = context.scene.toon_preset

        # Авто-UV для кирпичей и черепицы, если на модели отсутствует UV-карта
        if preset_id in {'BRICKS', 'ROOF_TILES'} and not obj.data.uv_layers:
            prev_mode = obj.mode
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.smart_project(angle_limit=1.15192)
            bpy.ops.object.mode_set(mode=prev_mode)

        toon_mat = bpy.data.materials.new(name=f"Toon_{preset_id}")
        build_preset_nodes(toon_mat, preset_id)
        outline_mat = get_or_create_outline_material()
        if obj.mode == 'EDIT':
            bm = bmesh.from_edit_mesh(obj.data)
            selected_faces = [f for f in bm.faces if f.select]
            if not selected_faces:
                self.report({'WARNING'}, "В режиме редактирования не выделено ни одного полигона!")
                bpy.data.materials.remove(toon_mat)
                return {'CANCELLED'}

            obj.data.materials.append(toon_mat)
            new_slot_idx = len(obj.data.materials) - 1
            for f in selected_faces:
                f.material_index = new_slot_idx
                f.smooth = True
            bmesh.update_edit_mesh(obj.data)
            obj.active_material_index = new_slot_idx
        else:
            obj.data.materials.clear()
            obj.data.materials.append(toon_mat)
            obj.active_material_index = 0
            for poly in obj.data.polygons:
                poly.use_smooth = True

        # Добавляем слот обводки, если его еще нет у объекта
        outline_slot_idx = -1
        for i, m in enumerate(obj.data.materials):
            if m and m.name == outline_mat.name:
                outline_slot_idx = i
                break
        if outline_slot_idx == -1:
            obj.data.materials.append(outline_mat)
            outline_slot_idx = len(obj.data.materials) - 1

        # Настройка тонкого аккуратного контура через Solidify (без дублирования)
        mod_name = "Toon_Outline_Solidify"
        solidify = obj.modifiers.get(mod_name)
        if not solidify:
            solidify = obj.modifiers.new(name=mod_name, type='SOLIDIFY')

        solidify.thickness = 0.008
        solidify.offset = 1.0
        solidify.use_flip_normals = True
        solidify.use_rim = False
        solidify.material_offset = outline_slot_idx

        self.report({'INFO'}, f"Применен пресет: {preset_id}")
        return {'FINISHED'}

# =========================================================================
# ИНТЕРФЕЙС (N-ПАНЕЛЬ -> ВКЛАДКА "TOON MAT")
# =========================================================================

class TOON_PT_MainPanel(bpy.types.Panel):
    bl_label = "Ghibli Toon Material"
    bl_idname = "TOON_PT_MainPanel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Toon Mat'

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        obj = context.active_object

        box = layout.box()
        box.label(text="Пресет материала:", icon='MATERIAL')
        box.prop(scene, "toon_preset", text="")

        row = box.row(align=True)
        row.scale_y = 1.4
        row.operator("toon.apply_material", icon='SHADING_RENDERED')

        if obj and obj.type == 'MESH':
            mat = obj.active_material
            if mat and mat.use_nodes and mat.name.startswith("Toon_") and mat.name != "Toon_Outline_Mat":
                nt = mat.node_tree
                mat_box = layout.box()
                mat_box.label(text=f"Палитра и свет ({mat.name}):", icon='NODETREE')

                cel_ramp = nt.nodes.get("Toon_Cel_Ramp")
                if cel_ramp:
                    els = cel_ramp.color_ramp.elements
                    col = mat_box.column(align=True)
                    if len(els) > 1:
                        col.prop(els[1], "color", text="Цвет Света")
                    col.prop(els[0], "color", text="Цвет Тени")
                    if len(els) > 1:
                        mat_box.prop(els[1], "position", text="Граница света/тени", slider=True)

                brush_node = nt.nodes.get("Toon_Brush_Strength")
                if brush_node:
                    mat_box.prop(brush_node.inputs[1], "default_value", text="Мазки тени (Кисть)")

                detail_mix = nt.nodes.get("Toon_Detail_Mix")
                if detail_mix:
                    mat_box.prop(detail_mix.inputs[7], "default_value", text="Цвет деталей / бликов")

                map_node = nt.nodes.get("Toon_Mapping")
                if map_node:
                    mat_box.separator()
                    mat_box.prop(map_node.inputs["Scale"], "default_value", text="Масштаб (Scale)")

            solidify = obj.modifiers.get("Toon_Outline_Solidify")
            outline_mat = bpy.data.materials.get("Toon_Outline_Mat")
            if solidify or outline_mat:
                out_box = layout.box()
                out_box.label(text="Обводка (Outline):", icon='MESH_CIRCLE')
                if solidify:
                    out_box.prop(solidify, "thickness", text="Толщина контура")
                if outline_mat and outline_mat.use_nodes:
                    bsdf = outline_mat.node_tree.nodes.get("Outline_BSDF")
                    if bsdf and "Emission Color" in bsdf.inputs:
                        out_box.prop(bsdf.inputs["Emission Color"], "default_value", text="Цвет контура")

# =========================================================================
# РЕГИСТРАЦИЯ КЛАССОВ И СВОЙСТВ
# =========================================================================

classes = (
    TOON_OT_ApplyMaterial,
    TOON_PT_MainPanel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.toon_preset = EnumProperty(
        name="Пресет текстуры",
        description="Выберите процедурный Ghibli Toon-материал",
        items=PRESET_ITEMS,
        default='FOLIAGE',
    )

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    if hasattr(bpy.types.Scene, "toon_preset"):
        del bpy.types.Scene.toon_preset

if __name__ == "__main__":
    register()
