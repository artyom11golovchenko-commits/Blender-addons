bl_info = {
    "name": "Game Modular Kit Generator",
    "author": "Senior Technical Artist",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Game Modular Kit",
    "description": "Procedural generation of game-ready modular architectural assets (UE5/Unity)",
    "category": "Add Mesh",
}

import bpy
from bpy.props import PointerProperty

from .properties import GMK_Properties
from .operators import GMK_OT_GenerateModule
from .ui import GMK_PT_MainPanel

classes = (
    GMK_Properties,
    GMK_OT_GenerateModule,
    GMK_PT_MainPanel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.gmk_props = PointerProperty(type=GMK_Properties)


def unregister():
    if hasattr(bpy.types.Scene, "gmk_props"):
        del bpy.types.Scene.gmk_props
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
