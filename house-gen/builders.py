def create_grid_wall(
    bm,
    x_coords: list,
    z_coords: list,
    thickness: float,
    holes: list,
    optimize_hidden: bool,
    hide_left: bool = True,
    hide_right: bool = True,
    hide_bottom: bool = True,
    hide_top: bool = False,
):
    """Универсальный генератор стены по сетке лупов (чистые квады)."""
    nx = len(x_coords)
    nz = len(z_coords)
    hole_set = set(holes)

    front_verts = [[None for _ in range(nz)] for _ in range(nx)]
    back_verts = [[None for _ in range(nz)] for _ in range(nx)]

    for ix, x in enumerate(x_coords):
        for iz, z in enumerate(z_coords):
            front_verts[ix][iz] = bm.verts.new((x, 0.0, z))
            back_verts[ix][iz] = bm.verts.new((x, thickness, z))

    bm.verts.ensure_lookup_table()

    for ix in range(nx - 1):
        for iz in range(nz - 1):
            if (ix, iz) in hole_set:
                continue

            # Передняя грань (-Y)
            f_front = bm.faces.new((
                front_verts[ix][iz],
                front_verts[ix + 1][iz],
                front_verts[ix + 1][iz + 1],
                front_verts[ix][iz + 1],
            ))
            f_front.material_index = 0

            # Задняя грань (+Y)
            f_back = bm.faces.new((
                back_verts[ix + 1][iz],
                back_verts[ix][iz],
                back_verts[ix][iz + 1],
                back_verts[ix + 1][iz + 1],
            ))
            f_back.material_index = 0

            # Левый торец (-X)
            is_outer_left = (ix == 0)
            is_hole_left = ((ix - 1, iz) in hole_set)
            if is_hole_left or (is_outer_left and not (optimize_hidden and hide_left)):
                f_left = bm.faces.new((
                    back_verts[ix][iz],
                    front_verts[ix][iz],
                    front_verts[ix][iz + 1],
                    back_verts[ix][iz + 1],
                ))
                f_left.material_index = 1 if is_hole_left else 0

            # Правый торец (+X)
            is_outer_right = (ix == nx - 2)
            is_hole_right = ((ix + 1, iz) in hole_set)
            if is_hole_right or (is_outer_right and not (optimize_hidden and hide_right)):
                f_right = bm.faces.new((
                    front_verts[ix + 1][iz],
                    back_verts[ix + 1][iz],
                    back_verts[ix + 1][iz + 1],
                    front_verts[ix + 1][iz + 1],
                ))
                f_right.material_index = 1 if is_hole_right else 0

            # Нижний торец (-Z)
            is_outer_bottom = (iz == 0)
            is_hole_bottom = ((ix, iz - 1) in hole_set)
            if is_hole_bottom or (is_outer_bottom and not (optimize_hidden and hide_bottom)):
                f_bot = bm.faces.new((
                    back_verts[ix][iz],
                    back_verts[ix + 1][iz],
                    front_verts[ix + 1][iz],
                    front_verts[ix][iz],
                ))
                f_bot.material_index = 1 if is_hole_bottom else 0

            # Верхний торец (+Z)
            is_outer_top = (iz == nz - 2)
            is_hole_top = ((ix, iz + 1) in hole_set)
            if is_hole_top or (is_outer_top and not (optimize_hidden and hide_top)):
                f_top = bm.faces.new((
                    front_verts[ix][iz + 1],
                    front_verts[ix + 1][iz + 1],
                    back_verts[ix + 1][iz + 1],
                    back_verts[ix][iz + 1],
                ))
                f_top.material_index = 1 if is_hole_top else 0


def build_wall_solid(bm, props):
    create_grid_wall(
        bm, [0.0, props.width], [0.0, props.height], props.thickness,
        holes=[], optimize_hidden=props.optimize_hidden,
    )


def build_wall_window(bm, props):
    w, h = props.width, props.height
    win_w = min(props.win_width, w - 0.2)
    sill_h = min(props.win_sill, h - 0.3)
    win_h = min(props.win_height, h - sill_h - 0.1)

    x_start = (w - win_w) * 0.5
    x_coords = [0.0, x_start, x_start + win_w, w]
    z_coords = [0.0, sill_h, sill_h + win_h, h]
    create_grid_wall(
        bm, x_coords, z_coords, props.thickness,
        holes=[(1, 1)], optimize_hidden=props.optimize_hidden,
    )


def build_wall_door(bm, props):
    w, h = props.width, props.height
    door_w = min(props.door_width, w - 0.2)
    door_h = min(props.door_height, h - 0.1)

    x_start = (w - door_w) * 0.5
    x_coords = [0.0, x_start, x_start + door_w, w]
    z_coords = [0.0, door_h, h]
    create_grid_wall(
        bm, x_coords, z_coords, props.thickness,
        holes=[(1, 0)], optimize_hidden=props.optimize_hidden,
    )


def build_floor(bm, props):
    w, t = props.width, props.thickness
    v_top = [
        bm.verts.new((0.0, 0.0, 0.0)),
        bm.verts.new((w, 0.0, 0.0)),
        bm.verts.new((w, w, 0.0)),
        bm.verts.new((0.0, w, 0.0)),
    ]
    v_bot = [
        bm.verts.new((0.0, 0.0, -t)),
        bm.verts.new((w, 0.0, -t)),
        bm.verts.new((w, w, -t)),
        bm.verts.new((0.0, w, -t)),
    ]

    bm.faces.new((v_top[0], v_top[1], v_top[2], v_top[3])).material_index = 0
    bm.faces.new((v_bot[3], v_bot[2], v_bot[1], v_bot[0])).material_index = 0

    if not props.optimize_hidden:
        bm.faces.new((v_bot[0], v_bot[1], v_top[1], v_top[0])).material_index = 1
        bm.faces.new((v_bot[1], v_bot[2], v_top[2], v_top[1])).material_index = 1
        bm.faces.new((v_bot[2], v_bot[3], v_top[3], v_top[2])).material_index = 1
        bm.faces.new((v_bot[3], v_bot[0], v_top[0], v_top[3])).material_index = 1


def build_corner_outer(bm, props):
    arm = max(props.width * 0.5, props.thickness * 2.0)
    t, h = props.thickness, props.height

    pts_2d = [
        (0.0, 0.0), (arm, 0.0), (arm, t),
        (t, t), (t, arm), (0.0, arm),
    ]
    v_bot = [bm.verts.new((x, y, 0.0)) for x, y in pts_2d]
    v_top = [bm.verts.new((x, y, h)) for x, y in pts_2d]

    for i1, i2 in [(0, 1), (2, 3), (3, 4), (5, 0)]:
        bm.faces.new((v_bot[i1], v_bot[i2], v_top[i2], v_top[i1])).material_index = 0

    if not props.optimize_hidden:
        for i1, i2 in [(1, 2), (4, 5)]:
            bm.faces.new((v_bot[i1], v_bot[i2], v_top[i2], v_top[i1])).material_index = 1

    # Верхняя крышка (2 чистых квада без N-гонов)
    bm.faces.new((v_top[0], v_top[1], v_top[2], v_top[3])).material_index = 0
    bm.faces.new((v_top[0], v_top[3], v_top[4], v_top[5])).material_index = 0

    if not props.optimize_hidden:
        bm.faces.new((v_bot[3], v_bot[2], v_bot[1], v_bot[0])).material_index = 0
        bm.faces.new((v_bot[5], v_bot[4], v_bot[3], v_bot[0])).material_index = 0


def build_pillar(bm, props):
    size = round(props.thickness * 1.2, 4)
    offset = round((size - props.thickness) * 0.5, 4)
    h = props.height

    x0, x1 = -size * 0.5, size * 0.5
    y0, y1 = -offset, -offset + size

    v_bot = [
        bm.verts.new((x0, y0, 0.0)), bm.verts.new((x1, y0, 0.0)),
        bm.verts.new((x1, y1, 0.0)), bm.verts.new((x0, y1, 0.0)),
    ]
    v_top = [
        bm.verts.new((x0, y0, h)), bm.verts.new((x1, y0, h)),
        bm.verts.new((x1, y1, h)), bm.verts.new((x0, y1, h)),
    ]

    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((v_bot[i], v_bot[ni], v_top[ni], v_top[i])).material_index = 1

    bm.faces.new((v_top[0], v_top[1], v_top[2], v_top[3])).material_index = 1
    if not props.optimize_hidden:
        bm.faces.new((v_bot[3], v_bot[2], v_bot[1], v_bot[0])).material_index = 1
