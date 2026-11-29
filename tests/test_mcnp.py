import numpy as np
import pytest

from mwezemc3d.geometry import load_model
from mwezemc3d.geometry.mcnp import expand_numbers, parse_mcnp


def cell_at(m, x, y, z):
    lab, mat = m.classify(np.array([[x, y, z]], float))
    return (m.cell_list[lab[0]].id if lab[0] >= 0 else None), int(mat[0])


def test_expand_numbers():
    assert expand_numbers(["1", "2R"]) == ["1", "1", "1"]
    assert [float(v) for v in expand_numbers(["0", "3I", "4"])] == [0, 1, 2, 3, 4]
    assert expand_numbers(["5", "2J", "6"]) == ["5", "j", "j", "6"]


SIMPLE = """title line
c a comment card
1  1 -1.0  -1 2 -3   imp:n=1   $ inside
2  0       #1 -10            &
           imp:n=1
3  0  10  imp:n=0

1  cz 2.0
2  pz -5
3  pz  5
10 so 50

m1 1001.80c 2 8016.80c 1   $ Water
"""


def test_simple_blocks_and_continuation():
    m = parse_mcnp(SIMPLE)
    assert m.title == "title line"
    assert set(m.cells) == {1, 2, 3}
    assert m.materials[1].name == "Water"
    assert m.cells[3].graveyard
    assert cell_at(m, 0, 0, 0) == (1, 1)
    assert cell_at(m, 3, 0, 0) == (2, 0)
    assert cell_at(m, 0, 0, 7) == (2, 0)
    assert cell_at(m, 60, 0, 0)[0] == 3
    b = m.bounds()
    assert np.allclose(b.lo, -50, atol=1e-3) or b.is_finite


def test_pwr_lattice(examples):
    m = load_model(examples / "mcnp" / "pwr_assembly.i")
    assert not m.warnings
    # centre pin: control rod above z=0, water below
    assert cell_at(m, 0, 0, 30) == (8, 4)
    assert cell_at(m, 0, 0, -30) == (9, 3)
    # neighbouring fuel pin at (1.26, 0)
    assert cell_at(m, 1.26, 0, 0) == (1, 1)
    assert cell_at(m, 1.26 + 0.45, 0, 0) == (3, 2)  # cladding
    # guide tube positions (+-2, +-2) -> universe 2
    assert cell_at(m, 2 * 1.26, 2 * 1.26, 0) == (5, 3)
    assert cell_at(m, 0, 3 * 1.26, 0) == (5, 3)
    # nozzles and reflector
    assert cell_at(m, 0, 0, 64) == (32, 5)
    assert cell_at(m, 7, 7, 0) == (33, 3)


def test_cask_like_but_and_trcl(examples):
    m = load_model(examples / "mcnp" / "cask.i")
    assert not m.warnings
    assert cell_at(m, 0, 0, 100)[0] == 1
    assert cell_at(m, 12, 0, 100)[0] == 2
    assert cell_at(m, -6, -10.392, 100)[0] == 6
    assert cell_at(m, 50, 0, 140)[0] == 16  # trunnion +x
    assert cell_at(m, -50, 0, 140)[0] == 17  # rotated copy -x
    assert cell_at(m, 14, 0, 196)[0] == 15  # torus handle
    assert cell_at(m, 70, 60, 40)[0] == 19  # sphere
    assert cell_at(m, 0, 0, -20)[0] == 18  # concrete
    assert cell_at(m, 25, 0, 100)[0] == 12  # lead
    assert cell_at(m, 0, 41, 40)[0] == 20  # TRC ring outside the cask
    assert cell_at(m, 0, 0, 1000)[0] == 99


def test_hex_lattice(examples):
    m = load_model(examples / "mcnp" / "hex_core.i")
    assert not m.warnings
    assert cell_at(m, 0, 0, 0)[0] == 4  # central water channel
    assert cell_at(m, 1.275, 0, 0)[0] == 1  # first ring along x
    assert cell_at(m, 1.275 * 0.5, 1.275 * 0.8660254, 0)[0] == 1  # along the 60 deg vector
    assert cell_at(m, 1.275 * 0.5 + 0.42, 1.275 * 0.8660254, 0)[0] == 2  # its cladding


def test_surfaces_and_macrobodies():
    text = """surfaces
1 0 -1 imp:n=1
2 0 -2 imp:n=1
3 0 -3 imp:n=1
4 0 -4 imp:n=1
5 0 -5 imp:n=1
6 0 -6 imp:n=1
7 0 -7 imp:n=1
8 0 -8 imp:n=1
9 0 1 2 3 4 5 6 7 8 imp:n=0

1 sq 1 1 1 0 0 0 -4  100 0 0
2 gq 1 1 0 0 0 0 0 0 0 -1
3 1 rpp -1 1 -1 1 -1 1
4 box 50 50 50  2 0 0  0 2 0  0 0 2
5 rhp 0 50 0  0 0 2  1 0 0
6 trc 0 -50 0  0 0 10  3 1
7 ell -50 0 0  -46 0 0  5
8 wed 0 -20 50  2 0 0  0 2 0  0 0 2

tr1 0 0 30
"""
    m = parse_mcnp(text)
    assert not m.warnings, m.warnings
    assert cell_at(m, 101, 0, 0)[0] == 1
    assert cell_at(m, 0.5, 0.5, 0)[0] == 2
    assert cell_at(m, 0.9, 0.9, 30.5)[0] == 3  # TR1 shifts the RPP by 30 in z
    assert cell_at(m, 0.9, 0.9, 0.5)[0] == 9
    assert cell_at(m, 51, 51, 51)[0] == 4
    assert cell_at(m, 0.8, 50, 1)[0] == 5
    assert cell_at(m, 1.2, 50, 1)[0] == 9
    assert cell_at(m, 0, -50, 1)[0] == 6
    assert cell_at(m, -48, 0, 3)[0] == 7
    assert cell_at(m, 0.5, -19.5, 51)[0] == 8
    assert cell_at(m, 1.5, -18.5, 51)[0] == 9


def test_rotation_transform_and_degrees():
    text = """rot
1 0 -1 imp:n=1
2 0 1 -2 imp:n=1
3 0 2 imp:n=0

1 1 rcc 0 0 0  10 0 0  1
2 so 100

*tr1 0 0 0  90 0 90  180 90 90  90 90 0
"""
    m = parse_mcnp(text)
    # x' axis maps to main +y : the cylinder lies along y
    assert cell_at(m, 0, 5, 0)[0] == 1
    assert cell_at(m, 5, 0, 0)[0] == 2
