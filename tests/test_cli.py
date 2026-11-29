from mwezemc3d.cli import list_examples, main


def test_info_and_locate(examples, capsys):
    assert main(["info", str(examples / "mcnp" / "cask.i")]) == 0
    assert "Cells" in capsys.readouterr().out
    assert main(["locate", str(examples / "mcnp" / "pwr_assembly.i"), "0", "0", "30"]) == 0
    assert "B4C" in capsys.readouterr().out


def test_slice_png(examples, tmp_path):
    out = tmp_path / "s.png"
    assert main(["slice", str(examples / "openmc" / "pin_lattice"), "--plane", "z=0", "-r", "300", "--labels", "-o", str(out)]) == 0
    assert out.stat().st_size > 1000


def test_examples_listed():
    names = [p.name for p in list_examples()]
    assert "pwr_assembly.i" in names and "pin_lattice" in names
