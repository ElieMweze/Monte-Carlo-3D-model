import numpy as np

from mwezemc3d.geometry import load_model
from mwezemc3d.geometry.openmc_xml import parse_region


def cell_at(m, x, y, z):
    lab, mat = m.classify(np.array([[x, y, z]], float))
    return (m.cell_list[lab[0]].id if lab[0] >= 0 else None), int(mat[0])


def test_region_parser():
    assert str(parse_region("-1 2 (3 | ~4)")) in ("-1 +2 (+3 : #(-4))", "-1 +2 (+3 : #(+4))")


def test_pin_lattice(examples):
    m = load_model(examples / "openmc" / "pin_lattice")
    assert m.code == "OpenMC"
    assert m.materials[1].name.startswith("UO2")
    p = 1.26
    # lattice is 7x7 centred on the origin: element (3,3) is the centre guide tube
    assert cell_at(m, 0, 0, 0) == (5, 3)
    assert cell_at(m, p, 0, 0) == (1, 1)
    # guide tubes at (1,1) and (5,5) in x/y element indices: rows listed from the top
    assert cell_at(m, -2 * p, -2 * p, 0) == (5, 3)
    assert cell_at(m, 2 * p, 2 * p, 0) == (5, 3)
    assert cell_at(m, 0, 0, 55) == (102, 4)  # plenum ball
    assert cell_at(m, 3, 3, 55) == (101, 5)
    assert cell_at(m, 0, 0, 70)[0] is None


def test_hex_lattice(examples):
    m = load_model(examples / "openmc" / "hex_assembly" / "model.xml")
    assert cell_at(m, 0, 0, 0)[0] == 7  # central tube (universe 3)
    assert cell_at(m, 0, 1.275, 0)[0] == 1  # ring 1, top
    # ring 2 starts at the top and has a gadolinia pin every 4 positions
    assert cell_at(m, 0, 2 * 1.275, 0)[0] == 4
    assert cell_at(m, 0, 0, 50)[0] == 102
    assert m.bounds().is_finite
    assert m.bounds().size[0] < 12


def test_hex_layout_matches_openmc_ordering():
    """Universes are a picture of the lattice: rows from the top (port of OpenMC's fill_lattice_*)."""
    import math

    from mwezemc3d.geometry.openmc_xml import hex_layout

    words = [str(i) for i in range(7)]
    c, u = hex_layout(2, 1, "y", words, 1.0, (0.0, 0.0))
    # orientation y: a single element on the top row, at (0, pitch)
    assert np.allclose(c[0], (0.0, 1.0)) and u[0, 0] == 0
    # the centre element is listed 4th (rows: 1, 2, 1, 2, 1)
    k = int(np.argmin(np.hypot(c[:, 0], c[:, 1])))
    assert u[0, k] == 3
    c, u = hex_layout(2, 2, "x", words * 2, 1.0, (0.0, 0.0))
    # orientation x: top row has n_rings elements, at y = sqrt(3)/2 * pitch
    assert np.isclose(c[0, 1], math.sqrt(3) / 2) and np.isclose(c[1, 1], math.sqrt(3) / 2)
    assert u.shape == (2, 7)
