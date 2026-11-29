<p align="center">
  <img src="mwezemc3d/resources/mwezemc3d.svg" alt="MwezeMC3D logo" width="120">
</p>

<h1 align="center">MwezeMC3D</h1>
<p align="center"><b>Mweze Monte Carlo 3D</b> — see your <b>MCNP</b> and <b>OpenMC</b> models in 3D</p>

<p align="center">
  <img alt="Ubuntu" src="https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="Codes" src="https://img.shields.io/badge/reads-MCNP%20%7C%20OpenMC-87CEEB">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-green">
</p>

MwezeMC3D is a desktop application for nuclear engineers. It reads an MCNP input file or an
OpenMC XML model and lets you **look inside it**:

- turn the geometry around in **3D**, with smooth surfaces snapped to the true geometry;
- **cut it open** with a solid, exact cap on the cut;
- browse **cells, universes and materials**, and hide or isolate any of them;
- plot **exact 2D slices** with cell numbers, boundaries and a live read-out under the mouse;
- **click any cell** to see its material, density, universe, importance and region;
- overlay **mesh tally results** (MCNP `meshtal`) in 3D, on the cut and on the slices;
- export **pictures**, **3D surfaces** (VTK, STL, PLY, OBJ, glTF) and a **cell table** (CSV);
- do the same from the **command line** (`info`, `locate`, `slice`, `render`, `export`).

![Cask cut open in 3D](docs/img/cask_cut.png)

| PWR assembly: 3D + exact slice + mesh tally | OpenMC hexagonal bundle |
|---|---|
| ![PWR](docs/img/pwr_split_tally.png) | ![OpenMC hex](docs/img/openmc_hex.png) |

---

## Install (Ubuntu)

Open a terminal (<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>T</kbd>) and run these **three commands**:

```bash
git clone https://github.com/ElieMweze/Monte-Carlo-3D-model.git
```

```bash
cd Monte-Carlo-3D-model
```

```bash
./install.sh
```

The installer asks for your password once (to install the OpenGL/Qt system libraries
with `apt`). Everything else goes into your home folder, and nothing touches your system Python.
The first install downloads about 300 MB and takes a few minutes.

When it says **"MwezeMC3D is installed"**, open a **new terminal** and start it:

```bash
mwezemc3d
```

You can also start **MwezeMC3D** from the application menu (press the <kbd>Super</kbd> key and
type *MwezeMC3D*).

<details>
<summary><b>What does <code>install.sh</code> do?</b></summary>

1. `sudo apt-get install` the system packages: `python3-venv`, OpenGL (`libgl1`, `libegl1`) and the
   X11/XCB libraries Qt needs.
2. Creates a private Python environment in `~/.local/share/mwezemc3d/venv`.
3. `pip install`s MwezeMC3D with NumPy, SciPy, Matplotlib, VTK, PyVista and Qt (PySide6).
4. Adds the `mwezemc3d` command to `~/.local/bin` and the launcher with its icon to the application
   menu (`mwezemc3d desktop`), then checks that everything works.

Already have the system packages? Run `./install.sh --no-apt`.
Want an icon on the Desktop too? Run `./install.sh --desktop-shortcut`.
</details>

<details>
<summary><b>Manual installation (any Linux, or inside your own virtual environment)</b></summary>

```bash
python3 -m venv ~/mwezemc3d-env
```

```bash
source ~/mwezemc3d-env/bin/activate
```

```bash
pip install ./Monte-Carlo-3D-model
```

```bash
mwezemc3d
```
</details>

### Add the MwezeMC3D icon to the Ubuntu menu

`./install.sh` already does this. If the icon is missing, or if you installed MwezeMC3D by hand with
`pip`, run:

```bash
mwezemc3d desktop
```

It installs the launcher (`~/.local/share/applications/mwezemc3d.desktop`) and the icon in every
size (`~/.local/share/icons/hicolor/…/mwezemc3d.png` and `.svg`), then refreshes the menu.
Press the <kbd>Super</kbd> key and type **MwezeMC3D**. To keep it in the dock, start it, right-click its
icon in the dock and choose **Pin to Dash** (Ubuntu 24.04) or **Add to Favorites** (Ubuntu 22.04).

Also want an icon on the Desktop?

```bash
mwezemc3d desktop --shortcut
```

On Ubuntu, right-click the new Desktop icon once and choose **Allow Launching**.
To take the icon out of the menu again:

```bash
mwezemc3d desktop --remove
```

<details>
<summary><b>The same thing with plain shell commands (no MwezeMC3D command needed)</b></summary>

Run these from the `Monte-Carlo-3D-model` folder:

```bash
mkdir -p ~/.local/share/applications ~/.local/share/icons/hicolor/scalable/apps
```

```bash
cp mwezemc3d/resources/mwezemc3d.svg ~/.local/share/icons/hicolor/scalable/apps/
```

```bash
cat > ~/.local/share/applications/mwezemc3d.desktop <<EOF
[Desktop Entry]
Type=Application
Name=MwezeMC3D
Comment=Visualise MCNP and OpenMC geometries in 3D
Exec=$HOME/.local/bin/mwezemc3d gui %f
Icon=mwezemc3d
Terminal=false
Categories=Science;Physics;
StartupWMClass=mwezemc3d
EOF
```

```bash
update-desktop-database ~/.local/share/applications; gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor
```

If the icon does not appear at once, log out and back in.
</details>

**Update** to the latest version: `cd Monte-Carlo-3D-model && git pull && ./install.sh --no-apt`  
**Uninstall**: `./uninstall.sh` (your models and files are not touched).

---

## First steps

1. Start `mwezemc3d`. The welcome screen offers five **example models**; click one.
2. **Rotate** with the left mouse button, **zoom** with the wheel, **pan** with the middle button
   (or <kbd>Shift</kbd> + left).
3. Press <kbd>C</kbd> (or tick **Cut the model open**) and drag the slider to cut the model.
4. Press <kbd>Ctrl</kbd>+<kbd>2</kbd> for the **split view**: 3D on the left, exact slice on the right.
5. **Click** a cell (in 3D, in the slice or in the tree) to see its details. Right-click a cell in the
   tree to *isolate* it, hide its material or zoom to it.
6. Open your own model with <kbd>Ctrl</kbd>+<kbd>O</kbd>, or drag and drop the file onto the window.

| Key | Action | Key | Action |
|---|---|---|---|
| <kbd>Ctrl</kbd>+<kbd>O</kbd> | open a model | <kbd>0</kbd> <kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd> | iso, X, Y, Z views |
| <kbd>F5</kbd> | reload from disk | <kbd>C</kbd> | cut-away on/off |
| <kbd>Ctrl</kbd>+<kbd>1/2/3</kbd> | 3D / split / slice | <kbd>Ctrl</kbd>+<kbd>B</kbd> | rebuild 3D surfaces |
| <kbd>Ctrl</kbd>+<kbd>L</kbd> | locate a point | <kbd>Ctrl</kbd>+<kbd>M</kbd> | load a mesh tally |
| <kbd>Ctrl</kbd>+<kbd>S</kbd> | 3D screenshot | <kbd>Ctrl</kbd>+<kbd>E</kbd> | export 3D surfaces |
| <kbd>Ctrl</kbd>+<kbd>I</kbd> | model information | <kbd>F1</kbd> | quick guide |

### Which files can I open?

| Code | What to open |
|---|---|
| **MCNP** | the input file itself (`.i`, `.inp`, `.mcnp`, any name) |
| **OpenMC** | `geometry.xml` (with `materials.xml` next to it), a single `model.xml`, or the folder containing them. From a Python script, write them with `model.export_to_xml()`. OpenMC does **not** need to be installed. |
| **Results** | MCNP `meshtal` files (rectangular FMESH, column format) |

---

## Command line

```bash
mwezemc3d info   model.i                                # cells, surfaces, extent, warnings
mwezemc3d locate model.i  0 0 30   1.26 0 0             # cell and material at points
mwezemc3d slice  model.i --plane z=30 --labels -o z30.png
mwezemc3d render model.i --clip y=0 --quality High -o cutaway.png
mwezemc3d export model.i -o model.vtm                   # one block per cell, for ParaView
mwezemc3d examples                                      # where the example models are
mwezemc3d desktop                                       # add the icon to the Ubuntu menu
```

`slice` writes an exact, labelled picture with a material legend:

<p align="center"><img src="docs/img/cli_slice_hex.png" width="520" alt="Exact slice of the hexagonal example"></p>

---

## Supported input

**MCNP**
- Comments (`c` cards, `$`), continuation lines (`&` and five blanks), `message:` blocks, tabs.
- Cells: unions `:`, intersections, complements `#n` and `#( … )`, `LIKE n BUT`, `IMP`, `U`,
  `FILL` (also with a transform, `*FILL`, and lattice arrays), `LAT=1` (square/rectangular) and
  `LAT=2` (hexagonal), `TRCL` / `*TRCL`. The same parameters as data cards (`IMP:N 1 1 0 …`).
- Repeat shorthand `nR`, `nI`, `nM`, `nJ`.
- Surfaces: `P` (both forms), `PX PY PZ`, `SO S SX SY SZ`, `C/X C/Y C/Z CX CY CZ`, `K/X K/Y K/Z KX KY KZ`,
  `SQ`, `GQ`, `TX TY TZ`, `X Y Z` (point-defined), reflecting `*` and white `+` surfaces, surface transforms.
- Macrobodies: `RPP`, `SPH`, `BOX`, `RCC`, `RHP`/`HEX`, `REC`, `TRC`, `ELL`, `WED`.
- `TRn` / `*TRn`, materials `Mn` (the inline comment becomes the material name).
- Not yet: `READ` cards, macrobody facets (`5.2`, drawn as the whole body), per-element transforms
  inside `FILL` arrays. Anything that is not understood is listed in **Tools ▸ Warnings**.

**OpenMC**
- Surfaces: `x/y/z-plane`, `plane`, `x/y/z-cylinder`, `sphere`, `x/y/z-cone`, `quadric`, `x/y/z-torus`,
  with their boundary conditions.
- Regions with `|`, `~`, parentheses; cells with `material` (or `void`), `fill`, `translation`, `rotation`.
- Rectangular (2D and 3D) and hexagonal (`x` and `y` orientation, axial layers) lattices with `outer` universes.
- Materials with names, densities and nuclides (from `materials.xml` or `model.xml`).

---

## How it works

```
 MCNP input ─┐                            ┌─► exact 2D slices (every pixel classified)
             ├─► one CSG model ─► exact ──┼─► cut-away caps (exact slice on the cut)
 OpenMC XML ─┘   (surfaces, cells,        └─► voxels ─► SurfaceNets ─► vertices snapped
                  universes, lattices,                                 onto the true surfaces
                  transforms)
```

1. **One geometry engine for both codes.** The MCNP and OpenMC readers build the same
   constructive-solid-geometry model. Every surface is an implicit function; a cell is a boolean
   expression of half-spaces. A vectorised classifier tells, for millions of points at once, which
   cell and material they are in, going down through fills, lattices and transforms. This is what
   MCNP and OpenMC themselves do when they track particles.
2. **Exact pictures.** The 2D slices and the caps of the cut-aways classify every pixel, so they show
   the geometry exactly, including thin gaps and claddings.
3. **Beautiful 3D surfaces.** The model is sampled on a voxel grid, VTK's *SurfaceNets* extracts smooth
   boundaries between all cells in one pass, and then **each vertex is moved onto the true surface**
   by bisection with the exact classifier. Spheres look like spheres and planes are flat. Every cell
   gets its own closed skin, so hiding or showing cells is instant.
4. **Bounds** come from the cells themselves (macrobodies, cylinders, planes; linear programming for
   polyhedra), ignoring the graveyard and large void regions around the model.

Tips for big models: use **Quality ▸ High/Ultra** for more 3D detail, or tick **Region of interest** and
mesh only a box (finer voxels for the same cost). The slices and caps are always exact, whatever the
3D quality.

MwezeMC3D was inspired by [llevant](https://github.com/Fusion4Energy/llevant) from Fusion for
Energy, a fast Rust engine for exact geometry queries on MCNP models. MwezeMC3D is a separate, pure
Python implementation that also reads OpenMC, with a focus on simple installation and an attractive
interactive viewer.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `mwezemc3d: command not found` | Open a **new** terminal (the installer added `~/.local/bin` to your `PATH`). |
| `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"` | Run `./install.sh` again (without `--no-apt`) to install the missing X11 libraries. |
| Black or empty 3D view in a virtual machine or over remote desktop | Start with software OpenGL: `LIBGL_ALWAYS_SOFTWARE=1 mwezemc3d`. |
| Wayland desktop | Handled automatically (MwezeMC3D runs through XWayland). To force it: `QT_QPA_PLATFORM=xcb mwezemc3d`. |
| Holes or "undefined" regions in the slice | These are points in no cell: a gap in the model, or a card MwezeMC3D does not read yet. See **Tools ▸ Warnings**. |
| Thin layers missing in 3D | Raise **Quality** or use a **Region of interest**; the slices are always exact. |

---

## For developers

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

```
mwezemc3d/
├── geometry/      surfaces, regions, transforms, model + classifier, MCNP & OpenMC readers, meshtal
├── render/        colours, exact slicer, voxel/SurfaceNets mesher with surface snapping, scene helpers
├── gui/           Qt main window, 3D viewer (PyVista), slice view, panels, theme, icons
├── examples/      MCNP and OpenMC example models (+ a sample meshtal)
└── cli.py         command line interface
```

---

## License

MIT — see [LICENSE](LICENSE). © 2026 Elie Mweze.
