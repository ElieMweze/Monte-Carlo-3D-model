"""Command line interface.

    mwezemc3d                         start the viewer
    mwezemc3d model.i                 start the viewer with a model
    mwezemc3d info   model.i          sizes, extent, warnings
    mwezemc3d locate model.i X Y Z    cell and material at points
    mwezemc3d slice  model.i --plane z=0 -o slice.png
    mwezemc3d render model.i --clip y=0 -o view.png
    mwezemc3d export model.i -o model.vtm
    mwezemc3d examples                list the example models
    mwezemc3d desktop                 add the icon to the Ubuntu application menu
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import APP_LONG_NAME, APP_NAME, __version__

COMMANDS = ("gui", "info", "locate", "slice", "render", "export", "examples", "desktop")


def examples_dir() -> Path:
    return Path(__file__).resolve().parent / "examples"


def list_examples() -> list[Path]:
    d = examples_dir()
    out = sorted(d.glob("mcnp/*.i"))
    for sub in sorted((d / "openmc").glob("*")):
        if sub.is_dir():
            out.append(sub)
    return out


def _load(path: str, code: str | None = None):
    from .geometry import load_model

    m = load_model(path, code)
    return m


def cmd_info(a) -> int:
    m = _load(a.model, a.code)
    print(m.summary())
    return 0


def cmd_locate(a) -> int:
    import numpy as np

    m = _load(a.model, a.code)
    vals = [float(v) for v in a.coords]
    if len(vals) % 3:
        print("error: give coordinates in groups of three (x y z)", file=sys.stderr)
        return 2
    pts = np.array(vals).reshape(-1, 3)
    labels, mats = m.classify(pts)
    print(f"{'x':>10} {'y':>10} {'z':>10}  {'cell':>8} {'universe':>8}  material")
    for p, uid, mat in zip(pts, labels, mats):
        if uid < 0:
            print(f"{p[0]:10.4g} {p[1]:10.4g} {p[2]:10.4g}  {'-':>8} {'-':>8}  (outside / undefined)")
            continue
        c = m.cell_list[uid]
        extra = "  (graveyard / outside)" if c.graveyard else ""
        print(f"{p[0]:10.4g} {p[1]:10.4g} {p[2]:10.4g}  {c.id:>8} {c.universe:>8}  {m.material_name(int(mat))}{extra}")
    return 0


def cmd_slice(a) -> int:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.patches import Patch

    from .render.colors import cell_colors
    from .render.scene import parse_plane
    from .render.slicer import PLANE_AXES, colorize, compute_slice, label_positions

    m = _load(a.model, a.code)
    axis, pos = parse_plane(a.plane)
    b = m.bounds()
    ua, va = PLANE_AXES[axis]
    ext = tuple(a.extent) if a.extent else (b.lo[ua], b.hi[ua], b.lo[va], b.hi[va])
    w = a.resolution
    h = max(1, int(round(w * (ext[3] - ext[2]) / (ext[1] - ext[0]))))
    res = compute_slice(m, axis, pos, ext, w, h)
    cols = cell_colors(m, a.colour)
    img = colorize(res, cols, background=(255, 255, 255, 0))
    fig, ax = plt.subplots(figsize=(10, 10 * h / w + 0.6))
    ax.imshow(img, extent=ext, interpolation="nearest")
    ax.set_xlabel(f"{'xyz'[ua]} (cm)")
    ax.set_ylabel(f"{'xyz'[va]} (cm)")
    ax.set_title(f"{Path(m.filename).name} — {'xyz'[axis]} = {pos:g} cm")
    if a.labels:
        for uid, col, row in label_positions(res):
            x = ext[0] + (col + 0.5) / w * (ext[1] - ext[0])
            y = ext[3] - (row + 0.5) / h * (ext[3] - ext[2])
            ax.text(x, y, str(m.cell_list[uid].id), ha="center", va="center", fontsize=7, color="black")
    mats = sorted({int(v) for v in np.unique(res.materials) if v >= 0})
    if a.colour.lower() in ("material", "realistic") and mats:
        rep = {}
        for c in m.cell_list:
            rep.setdefault(c.material, c.uid)
        handles = [Patch(color=cols[rep[mt]] / 255.0, label=m.material_name(mt)) for mt in mats if mt in rep]
        ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(a.output, dpi=a.dpi)
    print(f"written {a.output}")
    return 0


def _offscreen_plotter(size):
    import pyvista as pv

    pv.OFF_SCREEN = True
    return pv.Plotter(off_screen=True, window_size=size)


def cmd_render(a) -> int:
    import numpy as np
    import pyvista as pv

    from .render.colors import cell_colors
    from .render.scene import MeshSettings, default_visibility, make_cell_mesh, parse_plane

    m = _load(a.model, a.code)
    print(f"meshing ({a.quality}) ...", flush=True)
    cm = make_cell_mesh(m, MeshSettings(quality=a.quality, snap=not a.no_snap))
    if cm is None:
        print("nothing to render", file=sys.stderr)
        return 1
    vis = default_visibility(m)
    for cid in a.hide or []:
        if cid in m.cells:
            vis[m.cells[cid].uid] = False
    for mid in a.hide_material or []:
        for c in m.cell_list:
            if c.material == mid:
                vis[c.uid] = False
    mesh = cm.submesh(vis)
    mesh.cell_data["rgb"] = cell_colors(m, a.colour)[mesh.cell_data["uid"]]
    p = _offscreen_plotter(tuple(a.size))
    cols = cell_colors(m, a.colour)
    if a.clip:
        from .render.scene import cap_mesh, cap_slice

        axis, pos = parse_plane(a.clip)
        normal = [0.0, 0.0, 0.0]
        normal[axis] = 1.0
        mesh = mesh.clip(normal=normal, origin=[pos if i == axis else 0 for i in range(3)], invert=True)
        cap = cap_mesh(cap_slice(m, axis, pos, cm.grid.box, 1200), cols, vis)
        if cap is not None:
            p.add_mesh(cap, scalars="rgba", rgba=True, lighting=False)
    p.add_mesh(mesh, scalars="rgb", rgb=True, smooth_shading=True, specular=0.3, specular_power=20)
    p.set_background("#0b1422", top="#5fb4dd")
    p.camera_position = a.view
    p.camera.azimuth = a.azimuth
    p.camera.elevation = a.elevation
    p.reset_camera()
    p.enable_anti_aliasing("ssaa")
    p.screenshot(a.output)
    print(f"written {a.output}")
    return 0


def cmd_export(a) -> int:
    import pyvista as pv

    from .render.colors import cell_colors
    from .render.scene import MeshSettings, default_visibility, make_cell_mesh

    m = _load(a.model, a.code)
    cm = make_cell_mesh(m, MeshSettings(quality=a.quality, snap=not a.no_snap))
    if cm is None:
        return 1
    vis = default_visibility(m)
    if a.include_void:
        vis[:] = [not c.graveyard for c in m.cell_list]
    out = Path(a.output)
    cols = cell_colors(m, a.colour)
    if out.suffix.lower() == ".vtm":
        mb = pv.MultiBlock()
        import numpy as np

        for uid in np.nonzero(vis)[0]:
            sub = cm.submesh(np_mask(len(vis), uid))
            if sub.n_cells:
                c = m.cell_list[uid]
                sub.cell_data["cell"] = np.full(sub.n_cells, c.id)
                sub.cell_data["material"] = np.full(sub.n_cells, c.material)
                mb[f"cell_{c.id}_u{c.universe}"] = sub
        mb.save(out)
    else:
        mesh = cm.submesh(vis)
        mesh.cell_data["cell"] = [m.cell_list[u].id for u in mesh.cell_data["uid"]]
        mesh.cell_data["material"] = [m.cell_list[u].material for u in mesh.cell_data["uid"]]
        mesh.cell_data["RGB"] = cols[mesh.cell_data["uid"]]
        if out.suffix.lower() in (".gltf", ".glb", ".obj", ".html", ".wrl", ".vtkjs"):
            p = _offscreen_plotter((800, 800))
            p.add_mesh(mesh, scalars="RGB", rgb=True, smooth_shading=True)
            {
                ".gltf": p.export_gltf, ".glb": p.export_gltf, ".obj": p.export_obj,
                ".html": p.export_html, ".wrl": p.export_vrml, ".vtkjs": p.export_vtksz,
            }[out.suffix.lower()](str(out))
        else:
            mesh.save(out)
    print(f"written {out}")
    return 0


def np_mask(n, uid):
    import numpy as np

    v = np.zeros(n, dtype=bool)
    v[uid] = True
    return v


def cmd_examples(a) -> int:
    print(f"Example models shipped with {APP_NAME} ({examples_dir()}):")
    for p in list_examples():
        print("  ", p)
    return 0


def cmd_desktop(a) -> int:
    from . import desktop

    if a.remove:
        desktop.remove()
    else:
        desktop.install(shortcut=a.shortcut)
    return 0


def cmd_gui(a) -> int:
    from .gui.app import run

    return run(a.model)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mwezemc3d",
        description=f"{APP_NAME} ({APP_LONG_NAME}) {__version__} — 3D viewer for MCNP and OpenMC models.",
    )
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = p.add_subparsers(dest="cmd")

    def add_model(sp):
        sp.add_argument("model", help="MCNP input, OpenMC geometry.xml/model.xml, or a folder with them")
        sp.add_argument("--code", choices=["mcnp", "openmc"], help="force the input format")

    g = sub.add_parser("gui", help="start the graphical viewer")
    g.add_argument("model", nargs="?")
    g.set_defaults(func=cmd_gui)

    sp = sub.add_parser("info", help="model summary")
    add_model(sp)
    sp.set_defaults(func=cmd_info)

    sp = sub.add_parser("locate", help="cell and material at points")
    add_model(sp)
    sp.add_argument("coords", nargs="+", help="x y z [x y z ...]")
    sp.set_defaults(func=cmd_locate)

    sp = sub.add_parser("slice", help="exact 2D slice to an image")
    add_model(sp)
    sp.add_argument("--plane", default="z=0", help="x=..., y=... or z=... (default z=0)")
    sp.add_argument("--extent", nargs=4, type=float, metavar=("UMIN", "UMAX", "VMIN", "VMAX"))
    sp.add_argument("--resolution", "-r", type=int, default=1200, help="width in pixels")
    sp.add_argument("--colour", "--color", default="Material", help="Material, Realistic, Cell, Universe, Density")
    sp.add_argument("--labels", action="store_true", help="write cell numbers")
    sp.add_argument("--dpi", type=int, default=150)
    sp.add_argument("-o", "--output", default="slice.png")
    sp.set_defaults(func=cmd_slice)

    sp = sub.add_parser("render", help="3D picture (off-screen)")
    add_model(sp)
    sp.add_argument("--quality", default="Normal", choices=["Draft", "Normal", "High", "Ultra"])
    sp.add_argument("--colour", "--color", default="Realistic")
    sp.add_argument("--clip", help="cut away the + side of a plane, e.g. y=0")
    sp.add_argument("--hide", type=int, nargs="*", help="cell numbers to hide")
    sp.add_argument("--hide-material", type=int, nargs="*", help="material numbers to hide")
    sp.add_argument("--view", default="iso", choices=["iso", "xy", "xz", "yz", "yx", "zx", "zy"])
    sp.add_argument("--azimuth", type=float, default=0.0)
    sp.add_argument("--elevation", type=float, default=0.0)
    sp.add_argument("--size", type=int, nargs=2, default=[1600, 1200])
    sp.add_argument("--no-snap", action="store_true", help="skip exact surface snapping (faster)")
    sp.add_argument("-o", "--output", default="view.png")
    sp.set_defaults(func=cmd_render)

    sp = sub.add_parser("export", help="3D surfaces to VTM/VTK/VTP/STL/PLY/OBJ/glTF/HTML")
    add_model(sp)
    sp.add_argument("--quality", default="Normal", choices=["Draft", "Normal", "High", "Ultra"])
    sp.add_argument("--colour", "--color", default="Realistic")
    sp.add_argument("--include-void", action="store_true")
    sp.add_argument("--no-snap", action="store_true")
    sp.add_argument("-o", "--output", required=True)
    sp.set_defaults(func=cmd_export)

    sp = sub.add_parser("examples", help="list the bundled example models")
    sp.set_defaults(func=cmd_examples)

    sp = sub.add_parser("desktop", help="add MwezeMC3D (with its icon) to the application menu")
    sp.add_argument("--shortcut", action="store_true", help="also put an icon on the Desktop")
    sp.add_argument("--remove", action="store_true", help="remove the menu entry, icons and shortcut")
    sp.set_defaults(func=cmd_desktop)
    return p


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # `mwezemc3d model.i` is a shortcut for `mwezemc3d gui model.i`
    if not argv or (argv[0] not in COMMANDS and not argv[0].startswith("-")):
        argv = ["gui"] + argv
    parser = build_parser()
    a = parser.parse_args(argv)
    if not getattr(a, "func", None):
        parser.print_help()
        return 0
    try:
        return int(a.func(a) or 0)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
