"""Exact 2D slice view: pixel-perfect geometry plots with pan, zoom, hover and picking."""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..render.slicer import PLANE_AXES, SliceResult, colorize, compute_slice, label_positions
from . import workers
from .icons import icon

AX = "xyz"


def _nice_step(span: float) -> float:
    raw = span / 5.0
    if raw <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


class SliceCanvas(QWidget):
    """The drawing surface. World window = (cu, cv) centre and *scale* (cm per pixel)."""

    hovered = Signal(object)  # dict or None
    picked = Signal(int)  # uid
    view_changed = Signal()

    def __init__(self, owner: "SliceView") -> None:
        super().__init__()
        self.owner = owner
        self.setMouseTracking(True)
        self.setMinimumSize(200, 200)
        self.setFocusPolicy(Qt.StrongFocus)
        self.center = np.zeros(2)
        self.scale = 0.1  # cm / pixel
        self._drag = None
        self._press_pos = None
        self.result: Optional[SliceResult] = None
        self.image: Optional[QImage] = None
        self.labels: list = []
        self.overlay: Optional[QImage] = None
        self.hover_pt = None

    # ------------------------------------------------------------- geometry
    def world_extent(self):
        w, h = self.width(), self.height()
        cu, cv = self.center
        return (cu - w / 2 * self.scale, cu + w / 2 * self.scale, cv - h / 2 * self.scale, cv + h / 2 * self.scale)

    def to_world(self, x: float, y: float):
        umin, umax, vmin, vmax = self.world_extent()
        return umin + x * self.scale, vmax - y * self.scale

    def to_screen(self, u: float, v: float, ext=None):
        umin, umax, vmin, vmax = ext or self.world_extent()
        return (u - umin) / self.scale, (vmax - v) / self.scale

    def fit(self, extent):
        umin, umax, vmin, vmax = extent
        w, h = max(self.width(), 10), max(self.height(), 10)
        self.center = np.array([(umin + umax) / 2, (vmin + vmax) / 2])
        self.scale = max((umax - umin) / (w * 0.92), (vmax - vmin) / (h * 0.92), 1e-9)
        self.view_changed.emit()

    # ------------------------------------------------------------- events
    def wheelEvent(self, e):
        self.owner.auto_fit = False
        f = 0.85 if e.angleDelta().y() > 0 else 1 / 0.85
        pos = e.position()
        u0, v0 = self.to_world(pos.x(), pos.y())
        self.scale *= f
        u1, v1 = self.to_world(pos.x(), pos.y())
        self.center += np.array([u0 - u1, v0 - v1])
        self.update()
        self.view_changed.emit()

    def mousePressEvent(self, e):
        self._drag = e.position()
        self._press_pos = e.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._drag is not None and e.buttons():
            self.owner.auto_fit = False
            d = pos - self._drag
            self.center -= np.array([d.x() * self.scale, -d.y() * self.scale])
            self._drag = pos
            self.update()
            self.view_changed.emit()
        self.hover_pt = pos
        self.hovered.emit(self.info_at(pos.x(), pos.y()))
        self.update()

    def mouseReleaseEvent(self, e):
        self.setCursor(Qt.ArrowCursor)
        if self._press_pos is not None and (e.position() - self._press_pos).manhattanLength() < 4:
            info = self.info_at(e.position().x(), e.position().y())
            if info and info.get("uid", -1) >= 0:
                self.picked.emit(info["uid"])
        self._drag = None
        self._press_pos = None

    def mouseDoubleClickEvent(self, e):
        if self.owner.extent_full is not None:
            self.fit(self.owner.extent_full)

    def leaveEvent(self, e):
        self.hover_pt = None
        self.hovered.emit(None)
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        o = self.owner
        if (o.needs_fit or o.auto_fit) and self.width() > 60 and self.height() > 60 and o.extent_full is not None:
            o.needs_fit = False
            self.fit(o.extent_full)
        self.view_changed.emit()

    def info_at(self, x, y):
        model = self.owner.model
        if model is None:
            return None
        u, v = self.to_world(x, y)
        p = np.zeros(3)
        a, b = PLANE_AXES[self.owner.axis]
        p[a], p[b], p[self.owner.axis] = u, v, self.owner.position
        uid = -1
        res = self.result
        if res is not None:
            umin, umax, vmin, vmax = res.extent
            h, w = res.labels.shape
            col = int((u - umin) / (umax - umin) * w)
            row = int((vmax - v) / (vmax - vmin) * h)
            if 0 <= col < w and 0 <= row < h:
                uid = int(res.labels[row, col])
        info = {"point": p, "uid": uid}
        if self.owner.tally is not None:
            val = self.owner.tally.sample(p[None, :])[0]
            info["tally"] = float(val)
        return info

    # ------------------------------------------------------------- painting
    def paintEvent(self, e):
        pal = self.owner.colors_ui
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(pal["slice_bg"]))
        self._grid(p, pal)
        res = self.result
        if res is not None and self.image is not None:
            umin, umax, vmin, vmax = res.extent
            x0, y0 = self.to_screen(umin, vmax)
            x1, y1 = self.to_screen(umax, vmin)
            target = QRectF(x0, y0, x1 - x0, y1 - y0)
            p.setRenderHint(QPainter.SmoothPixmapTransform, False)
            p.drawImage(target, self.image)
            if self.overlay is not None:
                p.setOpacity(self.owner.overlay_opacity)
                p.drawImage(target, self.overlay)
                p.setOpacity(1.0)
            if self.owner.show_labels and self.labels:
                self._labels(p, res, target)
        self._scale_bar(p, pal)
        self._axes_badge(p, pal)
        if self.hover_pt is not None:
            pen = QPen(QColor(255, 255, 255, 120), 1, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(self.hover_pt.x(), 0), QPointF(self.hover_pt.x(), self.height()))
            p.drawLine(QPointF(0, self.hover_pt.y()), QPointF(self.width(), self.hover_pt.y()))
        if self.owner.busy:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(135, 206, 235, 200))
            p.drawRoundedRect(QRectF(self.width() - 96, 10, 86, 22), 11, 11)
            p.setPen(QColor("#0B2540"))
            p.drawText(QRectF(self.width() - 96, 10, 86, 22), Qt.AlignCenter, "computing…")
        p.end()

    def _grid(self, p: QPainter, pal):
        umin, umax, vmin, vmax = self.world_extent()
        step = _nice_step(max(umax - umin, vmax - vmin))
        col = QColor(pal["border"])
        col.setAlpha(90)
        p.setPen(QPen(col, 1))
        u = math.floor(umin / step) * step
        while u <= umax:
            x, _ = self.to_screen(u, 0)
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
            u += step
        v = math.floor(vmin / step) * step
        while v <= vmax:
            _, y = self.to_screen(0, v)
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))
            v += step

    def _labels(self, p: QPainter, res: SliceResult, target: QRectF):
        h, w = res.labels.shape
        sx = target.width() / w
        sy = target.height() / h
        font = QFont()
        font.setPointSizeF(8.0)
        font.setBold(True)
        p.setFont(font)
        model = self.owner.model
        mode = self.owner.label_mode
        for uid, col, row in self.labels:
            c = model.cell_list[uid]
            if self.owner.visible is not None and not self.owner.visible[uid]:
                continue
            text = str(c.id) if mode == "cell" else (f"m{c.material}" if c.material else "void")
            x = target.left() + (col + 0.5) * sx
            y = target.top() + (row + 0.5) * sy
            path = QPainterPath()
            path.addText(QPointF(0, 0), font, text)
            br = path.boundingRect()
            path.translate(x - br.center().x(), y - br.center().y())
            p.setPen(QPen(QColor(255, 255, 255, 230), 3))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(15, 23, 36))
            p.drawPath(path)

    def _scale_bar(self, p: QPainter, pal):
        target_px = 120
        cm = target_px * self.scale
        step = _nice_step(cm * 5)
        px = step / self.scale
        x0, y0 = 18, self.height() - 22
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawRoundedRect(QRectF(x0 - 8, y0 - 22, px + 16, 34), 8, 8)
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + px, y0))
        p.drawLine(QPointF(x0, y0 - 5), QPointF(x0, y0 + 5))
        p.drawLine(QPointF(x0 + px, y0 - 5), QPointF(x0 + px, y0 + 5))
        label = f"{step:g} cm" if step >= 0.1 else f"{step * 10:g} mm"
        p.drawText(QRectF(x0, y0 - 20, px, 16), Qt.AlignCenter, label)

    def _axes_badge(self, p: QPainter, pal):
        a, b = PLANE_AXES[self.owner.axis]
        x0, y0 = self.width() - 60, self.height() - 18
        p.setPen(QPen(QColor("#FF6B6B"), 2))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + 34, y0))
        p.drawText(QPointF(x0 + 38, y0 + 4), AX[a])
        p.setPen(QPen(QColor("#7CFC9A"), 2))
        p.drawLine(QPointF(x0, y0), QPointF(x0, y0 - 34))
        p.drawText(QPointF(x0 - 4, y0 - 38), AX[b])


class SliceView(QWidget):
    """Toolbar + canvas. Owner (main window) sets model/colours/visibility."""

    hovered = Signal(object)
    picked = Signal(int)
    plane_changed = Signal(int, float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.model = None
        self.colors = None
        self.visible = None
        self.highlight = None
        self.tally = None
        self.tally_rgba = None
        self.overlay_opacity = 0.6
        self.axis = 2
        self.position = 0.0
        self.extent_full = None
        self.show_labels = True
        self.show_edges = True
        self.label_mode = "cell"
        self.busy = False
        self.needs_fit = True
        self.auto_fit = True  # keep the model fitted while the user has not zoomed or panned
        self.colors_ui = {}
        self._task = None
        self._generation = 0
        self._build()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(70)
        self._timer.timeout.connect(self._recompute)

    # ------------------------------------------------------------- UI
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("SliceBar")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(8, 6, 8, 6)
        hl.setSpacing(6)
        self.axis_group = QButtonGroup(self)
        for k in range(3):
            b = QToolButton()
            b.setText(f"{AX[k].upper()}")
            b.setToolTip(f"Slice perpendicular to the {AX[k]} axis")
            b.setCheckable(True)
            b.setMinimumWidth(30)
            self.axis_group.addButton(b, k)
            hl.addWidget(b)
        self.axis_group.button(2).setChecked(True)
        self.axis_group.idClicked.connect(self.set_axis)
        self.pos_label = QLabel("z =")
        hl.addWidget(self.pos_label)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setMinimumWidth(50)
        self.slider.valueChanged.connect(self._slider_moved)
        hl.addWidget(self.slider, 1)
        self.spin = QDoubleSpinBox()
        self.spin.setDecimals(3)
        self.spin.setRange(-1e9, 1e9)
        self.spin.setSuffix(" cm")
        self.spin.setKeyboardTracking(False)
        self.spin.valueChanged.connect(self.set_position)
        self.spin.setMaximumWidth(120)
        hl.addWidget(self.spin)
        self.cb_labels = QToolButton()
        self.cb_labels.setIcon(icon("label", "#4FA9D6"))
        self.cb_labels.setToolTip("Show cell numbers")
        self.cb_labels.setCheckable(True)
        self.cb_labels.setChecked(True)
        self.cb_labels.toggled.connect(self._toggle_labels)
        hl.addWidget(self.cb_labels)
        self.cb_edges = QToolButton()
        self.cb_edges.setIcon(icon("slice", "#4FA9D6"))
        self.cb_edges.setToolTip("Draw cell boundaries")
        self.cb_edges.setCheckable(True)
        self.cb_edges.setChecked(True)
        self.cb_edges.toggled.connect(self._toggle_edges)
        hl.addWidget(self.cb_edges)
        fit = QToolButton()
        fit.setIcon(icon("fit", "#4FA9D6"))
        fit.setToolTip("Fit the model in the view (double-click also works)")
        fit.clicked.connect(self.fit)
        hl.addWidget(fit)
        lay.addWidget(bar)
        self.canvas = SliceCanvas(self)
        self.canvas.view_changed.connect(self.schedule)
        self.canvas.hovered.connect(self.hovered)
        self.canvas.picked.connect(self.picked)
        lay.addWidget(self.canvas, 1)

    def set_ui_colors(self, pal: dict):
        self.colors_ui = pal
        self.canvas.update()

    # ------------------------------------------------------------- state
    def set_model(self, model):
        self.model = model
        self.canvas.result = None
        self.canvas.image = None
        self.canvas.labels = []
        if model is None:
            self.canvas.update()
            return
        b = model.bounds()
        self.bounds = b
        self._sync_slider_range()
        self.set_position(float(b.center[self.axis]), recompute=False)
        self.fit()

    def _sync_slider_range(self):
        if self.model is None:
            return
        b = self.bounds
        a, c = PLANE_AXES[self.axis]
        self.extent_full = (b.lo[a], b.hi[a], b.lo[c], b.hi[c])
        self.pos_label.setText(f"{AX[self.axis]} =")

    def set_axis(self, axis: int):
        self.axis = int(axis)
        if self.axis_group.checkedId() != axis:
            self.axis_group.button(axis).setChecked(True)
        if self.model is None:
            return
        self._sync_slider_range()
        self.set_position(float(self.bounds.center[self.axis]), recompute=False)
        self.fit()

    def _slider_moved(self, v):
        if self.model is None:
            return
        lo, hi = self.bounds.lo[self.axis], self.bounds.hi[self.axis]
        self.set_position(lo + (hi - lo) * v / 1000.0)

    def set_position(self, pos: float, recompute: bool = True):
        self.position = float(pos)
        for w, val in ((self.spin, self.position),):
            w.blockSignals(True)
            w.setValue(val)
            w.blockSignals(False)
        if self.model is not None:
            lo, hi = self.bounds.lo[self.axis], self.bounds.hi[self.axis]
            self.slider.blockSignals(True)
            self.slider.setValue(int(round(1000 * (self.position - lo) / max(hi - lo, 1e-12))))
            self.slider.blockSignals(False)
        self.plane_changed.emit(self.axis, self.position)
        if recompute:
            self.schedule()

    def fit(self):
        if self.extent_full is None:
            return
        if not self.canvas.isVisible() or self.canvas.width() < 60:
            self.needs_fit = True
            return
        self.needs_fit = False
        self.auto_fit = True
        self.canvas.fit(self.extent_full)

    def _toggle_labels(self, on):
        self.show_labels = on
        self.canvas.update()

    def _toggle_edges(self, on):
        self.show_edges = on
        self.recolor()

    def set_colors(self, colors, visible, highlight=None):
        self.colors = colors
        self.visible = visible
        self.highlight = highlight
        self.recolor()

    def set_tally(self, tally):
        self.tally = tally
        self.schedule()

    # ------------------------------------------------------------- compute
    def schedule(self):
        if self.model is not None:
            self._timer.start()

    def _recompute(self):
        if self.model is None or not self.isVisible():
            return
        if self._task is not None:
            self._task.cancel()
        self._generation += 1
        gen = self._generation
        ext = self.canvas.world_extent()
        w, h = max(self.canvas.width(), 2), max(self.canvas.height(), 2)
        dpr = min(self.devicePixelRatioF(), 2.0)
        w, h = int(w * dpr), int(h * dpr)
        model, axis, pos, tally = self.model, self.axis, self.position, self.tally
        want_labels = True

        def job(task):
            res = compute_slice(model, axis, pos, ext, w, h, cancel=task.is_cancelled)
            if res is None:
                return None
            labels = label_positions(res, min_pixels=int(120 * dpr * dpr)) if want_labels else []
            tvals = None
            if tally is not None:
                from ..render.slicer import slice_points

                tvals = tally.sample(slice_points(axis, pos, ext, w, h)).reshape(h, w)
            return gen, res, labels, tvals

        task = workers.Task(job)
        task.signals.done.connect(self._on_done)
        self._task = task
        self.busy = True
        self.canvas.update()
        workers.start(task)

    def _on_done(self, out):
        if out is None:
            return
        gen, res, labels, tvals = out
        if gen != self._generation:
            return
        self.busy = False
        self.canvas.result = res
        self.canvas.labels = labels
        self._tvals = tvals
        self.recolor()

    def recolor(self):
        res = self.canvas.result
        if res is None or self.colors is None:
            self.canvas.update()
            return
        rgba = colorize(res, self.colors, self.visible, edges=self.show_edges, highlight=self.highlight,
                        background=(0, 0, 0, 0))
        self._rgba = np.ascontiguousarray(rgba)
        h, w = rgba.shape[:2]
        self.canvas.image = QImage(self._rgba.data, w, h, 4 * w, QImage.Format_RGBA8888)
        tv = getattr(self, "_tvals", None)
        if tv is not None and self.tally is not None:
            from ..render.colors import colormap

            over, _ = colormap(tv, "turbo", log=True)
            self._over = np.ascontiguousarray(over)
            self.canvas.overlay = QImage(self._over.data, w, h, 4 * w, QImage.Format_RGBA8888)
        else:
            self.canvas.overlay = None
        self.canvas.update()

    def current_image(self) -> Optional[QImage]:
        return self.canvas.grab().toImage()

    def showEvent(self, e):
        super().showEvent(e)
        if self.needs_fit:
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(0, self.fit)
        self.schedule()
