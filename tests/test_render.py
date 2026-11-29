import numpy as np

from mwezemc3d.geometry import load_model
from mwezemc3d.geometry.meshtal import read_meshtal
from mwezemc3d.render.colors import SCHEMES, cell_colors
from mwezemc3d.render.scene import MeshSettings, cap_mesh, cap_slice, default_visibility, make_cell_mesh
from mwezemc3d.render.slicer import compute_slice, label_positions


def test_slice_and_labels(examples):
    m = load_model(examples / "mcnp" / "pwr_assembly.i")
    res = compute_slice(m, 2, 30.0, (-6, 6, -6, 6), 240, 240)
    assert res.labels.shape == (240, 240)
    assert (res.labels >= 0).all()
    ids = {m.cell_list[u].id for u in np.unique(res.labels)}
    assert {1, 3, 4, 8}.issubset(ids)
    assert len(label_positions(res, min_pixels=20)) > 10


def test_colours(examples):
    m = load_model(examples / "mcnp" / "cask.i")
    for s in SCHEMES:
        c = cell_colors(m, s)
        assert c.shape == (len(m.cell_list), 3)
    real = cell_colors(m, "Realistic")
    lead = m.cells[12].uid
    fuel = m.cells[1].uid
    assert tuple(real[lead]) != tuple(real[fuel])


def test_mesh_is_snapped_to_sphere(examples):
    m = load_model(examples / "mcnp" / "cask.i")
    cm = make_cell_mesh(m, MeshSettings(quality="Draft"))
    assert cm is not None and cm.n_faces > 1000
    sphere = m.cells[19].uid
    faces = cm.faces[cm.face_uid == sphere]
    pts = cm.points[np.unique(faces)].astype(float)
    r = np.linalg.norm(pts - np.array([70, 60, 40]), axis=1)
    assert abs(np.median(r) - 15) < 0.05
    vis = default_visibility(m)
    mesh = cm.submesh(vis)
    assert mesh.n_cells > 0
    res = cap_slice(m, 1, 0.0, cm.grid.box, 200)
    cap = cap_mesh(res, cell_colors(m), vis)
    assert cap is not None and cap.n_cells > 100


def test_meshtal(examples):
    t = read_meshtal(examples / "mcnp" / "pwr_assembly.meshtal")
    assert len(t) == 1
    assert t[0].values.shape == (9, 9, 12)
    v = t[0].sample(np.array([[0, 0, 0], [100, 0, 0]], float))
    assert v[0] > 0 and np.isnan(v[1])
