"""Interactive 3D view (PyVista / VTK inside Qt)."""
from __future__ import annotations

import os
from typing import Optional

os.environ.setdefault("QT_API", "pyside6")

import numpy as np
import pyvista as pv
import vtk
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget
from pyvistaqt import QtInteractor

from ..render.scene import cap_mesh, cap_slice
from ..render.voxel import CellMesh
from . import workers
from .theme import BACKGROUNDS

VIEWS = {
    "iso": "iso",
    "+x": "yz",
    "-x": "zy",
    "+y": "xz",
    "-y": "zx",
    "+z": "xy",
    "-z": "yx",
}


class Viewer3D(QWidget):
    picked = Signal(int, object)  # uid (-1 none), world point
    hovered_text = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.plotter = QtInteractor(self, auto_update=False)
        lay.addWidget(self.plotter.interactor)
        self.model = None
        self.cm: Optional[CellMesh] = None
        self.colors = None
        self.visible = None
        self.highlight = None
        self.opacity = 1.0
        self.clip_on = False
        self.clip_axis = 1
        self.clip_pos = 0.0
        self.clip_flip = False
        self.cap_on = True
        self._cap_res = None
        self._cap_task = None
        self._cap_gen = 0
        self.tally = None
        self.tally_opacity = 0.35
        self.tally_3d = True
        self._actor = None
        self._cap_actor = None
        self._tally_actor = None
        self._plane = vtk.vtkPlane()
        self._face_uid = np.zeros(0, dtype=np.int32)
        self._press = None
        self._axes = None
        self.background = "Midnight sky"
        self._setup()
        self._cap_timer = QTimer(self)
        self._cap_timer.setSingleShot(True)
        self._cap_timer.setInterval(60)
        self._cap_timer.timeout.connect(self._compute_cap)

    # ------------------------------------------------------------------ setup
    def _setup(self):
        p = self.plotter
        self.set_background(self.background)
        try:
            p.enable_anti_aliasing("fxaa")
        except Exception:  # pragma: no cover
            pass
        self._axes = p.add_axes(interactive=False, line_width=3, color="white", labels_off=False)
        p.add_text("MwezeMC3D", position="lower_right", font_size=9, color="#87CEEB", name="brand")
        iren = p.iren
        iren.add_observer("LeftButtonPressEvent", self._on_press)
        iren.add_observer("LeftButtonReleaseEvent", self._on_release)
        self._picker = vtk.vtkCellPicker()
        self._picker.SetTolerance(0.0005)

    def set_background(self, name: str):
        self.background = name
        top, bottom = BACKGROUNDS.get(name, BACKGROUNDS["Midnight sky"])
        self.plotter.set_background(bottom, top=top)
        light = name in ("Paper white", "Blue sky")
        col = "#0B2540" if light else "#87CEEB"
        try:
            self.plotter.add_text("MwezeMC3D", position="lower_right", font_size=9, color=col, name="brand")
        except Exception:  # pragma: no cover
            pass
        self.render()

    def render(self):
        try:
            self.plotter.render()
        except Exception:  # pragma: no cover
            pass

    # ------------------------------------------------------------------ model
    def clear(self):
        for name in ("cells", "cap", "tally"):
            self.plotter.remove_actor(name, render=False)
        self._actor = self._cap_actor = self._tally_actor = None
        self.cm = None
        self.model = None
        self._cap_res = None
        self.render()

    def set_model(self, model):
        self.clear()
        self.model = model

    def set_cell_mesh(self, cm: CellMesh, reset_camera: bool = True):
        self.cm = cm
        self._cap_res = None
        self._update_actor()
        if reset_camera:
            self.view("iso")
        if self.clip_on:
            self._cap_timer.start()

    def set_display(self, colors, visible, opacity=None, highlight="keep"):
        self.colors = colors
        self.visible = visible
        if opacity is not None:
            self.opacity = opacity
        if highlight != "keep":
            self.highlight = highlight
        self._update_actor()
        self._update_cap_actor()

    def _display_colors(self):
        cols = self.colors.astype(np.float32)
        if self.highlight is not None and self.highlight >= 0:
            cols[self.highlight] = 0.45 * cols[self.highlight] + 0.55 * np.array([255, 213, 79])
        return cols.astype(np.uint8)

    def _update_actor(self):
        if self.cm is None or self.colors is None or self.visible is None:
            return
        mesh = self.cm.submesh(self.visible)
        self._face_uid = mesh.cell_data["uid"]
        if mesh.n_cells == 0:
            self.plotter.remove_actor("cells", render=False)
            self._actor = None
            self.render()
            return
        mesh.cell_data["rgb"] = self._display_colors()[self._face_uid]
        self._actor = self.plotter.add_mesh(
            mesh,
            scalars="rgb",
            rgb=True,
            smooth_shading=True,
            specular=0.35,
            specular_power=24,
            diffuse=0.85,
            ambient=0.12,
            opacity=self.opacity,
            name="cells",
            reset_camera=False,
            show_scalar_bar=False,
            render=False,
        )
        self._apply_clip_to(self._actor)
        if self.opacity < 1.0:
            self.plotter.enable_depth_peeling(6)
        self.render()

    # ------------------------------------------------------------------ clipping
    def set_clip(self, enabled: bool, axis: int = None, pos: float = None, flip: bool = None, cap: bool = None):
        if axis is not None:
            self.clip_axis = int(axis)
        if pos is not None:
            self.clip_pos = float(pos)
        if flip is not None:
            self.clip_flip = bool(flip)
        if cap is not None:
            self.cap_on = bool(cap)
        self.clip_on = bool(enabled)
        n = [0.0, 0.0, 0.0]
        n[self.clip_axis] = 1.0 if self.clip_flip else -1.0
        o = [0.0, 0.0, 0.0]
        o[self.clip_axis] = self.clip_pos
        self._plane.SetNormal(*n)
        self._plane.SetOrigin(*o)
        for a in (self._actor, self._tally_actor):
            self._apply_clip_to(a)
        if self.clip_on and self.cap_on:
            self._cap_timer.start()
        else:
            self.plotter.remove_actor("cap", render=False)
            self._cap_actor = None
        self.render()

    def _apply_clip_to(self, actor):
        if actor is None:
            return
        mapper = actor.GetMapper()
        mapper.RemoveAllClippingPlanes()
        if self.clip_on:
            mapper.AddClippingPlane(self._plane)

    def _compute_cap(self):
        if self.model is None or self.cm is None or not (self.clip_on and self.cap_on):
            return
        if self._cap_task is not None:
            self._cap_task.cancel()
        self._cap_gen += 1
        gen = self._cap_gen
        model, axis, pos, box = self.model, self.clip_axis, self.clip_pos, self.cm.grid.box
        tally = self.tally

        def job(task):
            res = cap_slice(model, axis, pos, box, 900, cancel=task.is_cancelled)
            tv = None
            if res is not None and tally is not None:
                from ..render.slicer import slice_points

                h, w = res.labels.shape
                tv = tally.sample(slice_points(axis, pos, res.extent, w, h)).reshape(h, w)
            return gen, res, tv

        t = workers.Task(job)
        t.signals.done.connect(self._cap_done)
        self._cap_task = t
        workers.start(t)

    def _cap_done(self, out):
        gen, res, tv = out
        if gen != self._cap_gen or res is None:
            return
        self._cap_res = res
        self._cap_tally = tv
        self._update_cap_actor()

    def _update_cap_actor(self):
        if not (self.clip_on and self.cap_on) or self._cap_res is None or self.colors is None:
            return
        size = float(np.max(self.cm.grid.box.size)) if self.cm is not None else 1.0
        offset = (1 if self.clip_flip else -1) * 1e-4 * size
        mesh = cap_mesh(self._cap_res, self._display_colors(), self.visible, offset=offset)
        if mesh is None:
            self.plotter.remove_actor("cap", render=False)
            self._cap_actor = None
            self.render()
            return
        tv = getattr(self, "_cap_tally", None)
        if tv is not None and self.tally is not None:
            from ..render.colors import colormap

            over, _ = colormap(np.flipud(tv).reshape(-1), "turbo", log=True)
            full = np.zeros((tv.size, 4), np.uint8)
            full[:] = over
            ids = mesh.cell_data["vtkOriginalCellIds"]
            base = mesh.cell_data["rgba"].astype(np.float32)
            ov = full[ids].astype(np.float32)
            a = (ov[:, 3:4] / 255.0) * 0.65
            base[:, :3] = base[:, :3] * (1 - a) + ov[:, :3] * a
            mesh.cell_data["rgba"] = base.astype(np.uint8)
        self._cap_actor = self.plotter.add_mesh(
            mesh, scalars="rgba", rgba=True, lighting=False, name="cap", reset_camera=False,
            show_scalar_bar=False, render=False, pickable=True,
        )
        self.render()

    # ------------------------------------------------------------------ tallies
    def set_tally(self, tally, opacity: float = None, show3d: bool = None):
        self.tally = tally
        if opacity is not None:
            self.tally_opacity = opacity
        if show3d is not None:
            self.tally_3d = show3d
        self.plotter.remove_actor("tally", render=False)
        self.plotter.remove_scalar_bar() if self.plotter.scalar_bars else None
        self._tally_actor = None
        if tally is not None and self.tally_3d:
            grid = pv.RectilinearGrid(tally.x, tally.y, tally.z)
            grid.cell_data["value"] = tally.values.ravel(order="F")
            pos = grid.threshold(value=1e-300, scalars="value")
            if pos.n_cells:
                self._tally_actor = self.plotter.add_mesh(
                    pos, scalars="value", cmap="turbo", log_scale=True, opacity=self.tally_opacity,
                    name="tally", reset_camera=False, render=False, show_edges=False,
                    scalar_bar_args=dict(title=tally.label, color="white", vertical=True,
                                         position_x=0.88, position_y=0.25, height=0.5, width=0.05),
                )
                self._apply_clip_to(self._tally_actor)
                self.plotter.enable_depth_peeling(6)
        if self.clip_on:
            self._cap_timer.start()
        self.render()

    # ------------------------------------------------------------------ camera & misc
    def view(self, name: str):
        if name == "iso":
            # looks at the +x, +y and +z faces: a cut-away (which keeps the - side) faces the camera
            b = self.cm.grid.box if self.cm is not None else None
            c = b.center if b is not None else np.zeros(3)
            d = float(np.linalg.norm(b.size)) if b is not None else 10.0
            direction = np.array([0.62, 1.0, 0.72])
            direction /= np.linalg.norm(direction)
            self.plotter.camera_position = [tuple(c + 2.5 * d * direction), tuple(c), (0, 0, 1)]
        else:
            self.plotter.camera_position = VIEWS.get(name, "iso")
        self.plotter.reset_camera()
        self.plotter.camera.zoom(1.1)
        self.render()

    def zoom_to(self, uid: int):
        if self.cm is None:
            return
        mask = self.cm.face_uid == uid
        if not mask.any():
            return
        pts = self.cm.points[np.unique(self.cm.faces[mask])]
        lo, hi = pts.min(0), pts.max(0)
        self.plotter.reset_camera(bounds=[lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]])
        self.render()

    def set_parallel(self, on: bool):
        if on:
            self.plotter.enable_parallel_projection()
        else:
            self.plotter.disable_parallel_projection()
        self.render()

    def set_axes(self, on: bool):
        if on:
            self.plotter.show_axes()
        else:
            self.plotter.hide_axes()
        self.render()

    def set_outline(self, on: bool):
        self.plotter.remove_actor("outline", render=False)
        if on and self.cm is not None:
            b = self.cm.grid.box
            self.plotter.add_mesh(pv.Box(b.as_list()).outline(), color="#87CEEB", line_width=1.5,
                                  name="outline", reset_camera=False, pickable=False, render=False)
        self.render()

    def set_ssao(self, on: bool):
        try:
            if on:
                size = float(np.max(self.cm.grid.box.size)) if self.cm is not None else 10.0
                self.plotter.enable_ssao(radius=size * 0.02, bias=size * 0.0005, kernel_size=128, blur=True)
            else:
                self.plotter.disable_ssao()
        except Exception:  # pragma: no cover - old VTK / GPU
            pass
        self.render()

    def screenshot(self, path: str, scale: int = 2):
        self.plotter.screenshot(path, scale=scale)

    # ------------------------------------------------------------------ picking
    def _on_press(self, obj, event):
        self._press = self.plotter.iren.get_event_position()

    def _on_release(self, obj, event):
        pos = self.plotter.iren.get_event_position()
        if self._press is None or abs(pos[0] - self._press[0]) + abs(pos[1] - self._press[1]) > 3:
            return
        self._press = None
        ren = self.plotter.renderer
        if not self._picker.Pick(pos[0], pos[1], 0, ren):
            self.picked.emit(-1, None)
            return
        actor = self._picker.GetActor()
        point = np.array(self._picker.GetPickPosition())
        if self._actor is not None and actor is self._actor:
            cid = self._picker.GetCellId()
            if 0 <= cid < len(self._face_uid):
                self.picked.emit(int(self._face_uid[cid]), point)
                return
        if self._cap_actor is not None and actor is self._cap_actor and self.model is not None:
            lab, _ = self.model.classify(point[None, :])
            self.picked.emit(int(lab[0]), point)
            return
        self.picked.emit(-1, point)

    def close(self):  # pragma: no cover
        try:
            self.plotter.close()
        except Exception:
            pass
        super().close()
