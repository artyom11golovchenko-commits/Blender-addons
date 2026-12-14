from bpy.props import EnumProperty, FloatProperty, BoolProperty
from bpy.types import PropertyGroup


class GMK_Properties(PropertyGroup):
    module_type: EnumProperty(
        name="Module Type",
        description="Тип архитектурного модуля",
        items=[
            ('WALL_SOLID', "Wall Solid", "Глухая стена"),
            ('WALL_WINDOW', "Wall Window", "Стена с оконным проемом"),
            ('WALL_DOOR', "Wall Door", "Стена с дверным проемом"),
            ('FLOOR', "Floor / Ceiling", "Плита пола или потолка"),
            ('CORNER_OUTER', "Corner Outer", "Внешний L-образный угол"),
            ('PILLAR', "Corner Pillar", "Угловая колонна для стыков"),
        ],
        default='WALL_SOLID',
    )

    width: FloatProperty(
        name="Width (m)",
        description="Ширина модуля в метрах",
        default=4.0,
        min=0.5,
        max=20.0,
        step=50,
        unit='LENGTH',
    )

    height: FloatProperty(
        name="Height (m)",
        description="Высота модуля в метрах",
        default=3.0,
        min=0.5,
        max=20.0,
        step=50,
        unit='LENGTH',
    )

    thickness: FloatProperty(
        name="Thickness (m)",
        description="Толщина стены или плиты",
        default=0.3,
        min=0.05,
        max=2.0,
        step=5,
        unit='LENGTH',
    )

    bevel_width: FloatProperty(
        name="Bevel Width (m)",
        description="Ширина фаски для запекания нормалей (0 = выключено)",
        default=0.02,
        min=0.0,
        max=0.2,
        step=0.5,
        unit='LENGTH',
    )

    win_width: FloatProperty(
        name="Window Width",
        default=1.6,
        min=0.3,
        max=10.0,
        step=10,
        unit='LENGTH',
    )
    win_height: FloatProperty(
        name="Window Height",
        default=1.4,
        min=0.3,
        max=10.0,
        step=10,
        unit='LENGTH',
    )
    win_sill: FloatProperty(
        name="Sill Height",
        description="Высота подоконника от пола",
        default=0.9,
        min=0.1,
        max=5.0,
        step=10,
        unit='LENGTH',
    )

    door_width: FloatProperty(
        name="Door Width",
        default=1.2,
        min=0.5,
        max=5.0,
        step=10,
        unit='LENGTH',
    )
    door_height: FloatProperty(
        name="Door Height",
        default=2.2,
        min=1.0,
        max=5.0,
        step=10,
        unit='LENGTH',
    )

    optimize_hidden: BoolProperty(
        name="Optimize Hidden Faces",
        description="Удалять невидимые торцевые и нижние полигоны для снижения полигонажа",
        default=True,
    )

    spawn_at_cursor: BoolProperty(
        name="Spawn at 3D Cursor",
        description="Создать объект в позиции 3D-курсора (иначе в мировом центре 0,0,0)",
        default=True,
    )
