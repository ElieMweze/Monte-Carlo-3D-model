from mwezemc3d import desktop


def test_install_and_remove(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(desktop, "_desktop_dir", lambda: tmp_path / "Desktop")
    written = desktop.install(shortcut=True, quiet=True)
    entry = tmp_path / "data" / "applications" / "mwezemc3d.desktop"
    assert entry in written
    text = entry.read_text()
    assert "Icon=mwezemc3d" in text and "Exec=" in text and " gui %f" in text
    assert "Categories=Science;Physics;" in text
    icons = tmp_path / "data" / "icons" / "hicolor"
    assert (icons / "scalable" / "apps" / "mwezemc3d.svg").exists()
    assert (icons / "256x256" / "apps" / "mwezemc3d.png").exists()
    assert (tmp_path / "Desktop" / "mwezemc3d.desktop").exists()
    removed = desktop.remove(quiet=True)
    assert entry in removed and not entry.exists()
