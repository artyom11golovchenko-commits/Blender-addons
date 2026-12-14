from bpy.types import Panel


class GMK_PT_MainPanel(Panel):
    bl_label = "Game Modular Kit"
    bl_idname = "GMK_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Game Modular Kit"

    def draw(self, context):
        layout = self.layout
        props = context.scene.gmk_props

        box_type = layout.box()
        box_type.label(text="Module Preset", icon='MOD_BUILD')
        box_type.prop(props, "module_type", text="")

        box_dim = layout.box()
        box_dim.label(text="Dimensions (Meters)", icon='ARROW_LEFTRIGHT')
        col = box_dim.column(align=True)
        if props.module_type != 'PILLAR':
            col.prop(props, "width")
        if props.module_type != 'FLOOR':
            col.prop(props, "height")
        col.prop(props, "thickness")
        col.separator()
        col.prop(props, "bevel_width")

        if props.module_type == 'WALL_WINDOW':
            box_win = layout.box()
            box_win.label(text="Window Opening", icon='MESH_GRID')
            col_w = box_win.column(align=True)
            col_w.prop(props, "win_width")
            col_w.prop(props, "win_height")
            col_w.prop(props, "win_sill")

        elif props.module_type == 'WALL_DOOR':
            box_door = layout.box()
            box_door.label(text="Door Opening", icon='MESH_PLANE')
            col_d = box_door.column(align=True)
            col_d.prop(props, "door_width")
            col_d.prop(props, "door_height")

        box_opt = layout.box()
        box_opt.label(text="Game-Ready Options", icon='SETTINGS')
        box_opt.prop(props, "optimize_hidden")
        box_opt.prop(props, "spawn_at_cursor")

        layout.separator()
        row = layout.row()
        row.scale_y = 1.5
        row.operator("gmk.generate_module", icon='ADD')
