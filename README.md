# SketchedGears for FreeCAD

**Parametric gears, racks, timing pulleys and timing belts in real FreeCAD sketches.**

A FreeCAD port of [SketchedGears](https://github.com/Krillegeddon/SketchedGears). Create a profile, change its dimensions, and use an ordinary Part Design **Pad** to give it width.

Version **0.5.0** uses the same construction as the Fusion add-in. **Half a tooth** is defined by a few named points dimensioned to the centre. The other half comes from **symmetry about a centre line**, and the remaining teeth from a **constrained circular pattern**. The profile contains exact arcs and cubic B-splines, not line approximations. It targets FreeCAD **26.3 on Linux**; other versions and platforms have not been verified.

![SketchedGears profiles in FreeCAD](docs/freecad-gear.png)

## Install

1. Download or build `dist/SketchedGearsFc-0.5.0.zip`.
2. In FreeCAD's Python console, find the correct addon directory:

   ```python
   import FreeCAD, os
   print(os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
   ```

3. Extract the ZIP into that directory. The result should be `Mod/SketchedGearsFc/package.xml` and `Mod/SketchedGearsFc/freecad/sketchedgears/init_gui.py`.
4. Restart FreeCAD and select **SketchedGears** from the workbench selector.

For development, a symlink named `SketchedGearsFc` from the user `Mod` directory to this checkout works too. This addon is not yet listed in Addon Manager. No pip dependencies or compilation are needed inside FreeCAD.

Version 0.5.0 uses a new document structure. Gears created with 0.4.x are still ordinary sketches, but the 0.5.0 **Edit object** command does not recognize them. Create new objects instead.

## Commands

| Command | Creates |
| --- | --- |
| **Cogwheel** | External involute spur gear |
| **Internal gear** | Ring gear: internal involute teeth with an outer circle |
| **Rack** | Straight involute rack with a back |
| **Timing pulley** | Pulley for a trapezoidal timing belt |
| **Timing belt** | Closed belt loop with teeth on the inside |
| **Edit object** | Opens the panel for a selected SketchedGears object |
| **Length constraint** | Sets an open-belt centre distance on a selected sketch line |

### Create an object

1. Create or open a document, finish any active sketch edit, and **activate the Body** that should contain the object (double-click it in the tree).
2. Optional: to use a centre point, make your reference sketch visible and select a sketch point, line endpoint or circular sketch edge.
3. Click a create command, check **Center point** if you want it, and enter the dimensions.
4. Click **OK** and wait for FreeCAD to calculate the sketches.
5. Select the profile sketch **SketchedGear** and use **Part Design → Pad**.

With a centre point, the object's origin follows the selected point, its axes follow the reference sketch's axes, and its plane is the reference sketch's plane. A Pad can join the profile to an existing shaft or solid if the new material touches it. Without a centre point, the object is placed at the active Body's origin in the XY plane. A Body is created only when none is active. Selecting a solid face, a solid vertex or an unsupported element shows an error. A circle's seam vertex is not its centre: select the circle's edge instead.

The internal gear and the timing belt are **rings**: the profile includes an outer circle, so a Pad produces the ring directly.

### Inputs and limits

| Object | Inputs (defaults) | Teeth |
| --- | --- | --- |
| Cogwheel | Module 1 mm, root fillet 0.15 mm, pressure angle 20°, backlash 0 mm | 8–48 (24) |
| Internal gear | Same as cogwheel, plus back thickness 2 mm | 8–48 (40) |
| Rack | Module 1 mm, pressure angle 20°, backlash 0 mm, back height 3 mm | 1–128 (10) |
| Timing pulley | Belt pitch 5 mm, belt thickness 2 mm, tooth height 1.2 mm, flank angle 20°, clearance 0.1 mm | 8–100 (12) |
| Timing belt | Pitch 5 mm, thickness 2 mm, tooth height 1.2 mm, flank angle 20° | 8–100 (64) |

Notes:

- **Gears and racks** use the original project's unshifted, full-depth profile: addendum `m`, dedendum `1.25m`. The root fillet is an exact tangent arc.
- **Backlash** is the pair's total circular backlash. Each gear is thinned by half of it.
- **Internal gears** need enough teeth for their tips to clear the base circle. At 20° that means at least 34.
- **Rack back height** is measured from the pitch line and must exceed 1.25 × module.
- **Timing pulleys** take the belt's dimensions. Clearance lowers the lands and groove floors and widens each groove on both sides.
- The panel checks every value before it changes the document.

Tooth limits are set by solver performance, not geometry (see below).

## Document structure

Each object consists of three ordinary FreeCAD objects:

- **SketchedGearsParameters**: a native **VarSet** holding the inputs as properties, plus hidden derived quantities and a validity flag.
- **SketchedGearsTooth**: a hidden **master sketch** containing the named half-tooth points. These are dimensioned to the centre with expressions on the VarSet; the other half is a Symmetric copy about the vertical axis. This is the only sketch with expressions.
- **SketchedGear**: the **profile sketch** to pad. It is attached to the master sketch and contains no expressions. Each tooth mirrors the master's points (external geometry) about its own construction line at a fixed angle. Arcs and B-spline poles are pinned with Symmetric constraints; neighbouring segments are joined with Coincident and Tangent constraints.

The rack uses one master tooth and a chain of copies kept parallel to it with Equal and Angle constraints.

Everything is saved in the FCStd document. There are **no addon Python proxies or recompute callbacks**: a saved model keeps recomputing from its VarSet without SketchedGears installed.

## Editing

### Edit panel

Select the profile sketch, the master sketch or the VarSet, and click **Edit object**. Every input can be changed, **including tooth count**. The panel writes the values, then redraws the profile from exact positions; an existing Pad follows. Inputs bound to expressions are shown read-only and keep their expressions.

### Data tab

The VarSet's input properties can be edited directly in the Data tab or linked to other parameters with FreeCAD's expression editor. The sketches then re-solve natively.

- This works for **moderate changes**: about ±25 % at 40 teeth was tested.
- Large jumps at high tooth counts can fail to converge, because the solver starts from the old shape. Use the Edit panel for big changes.
- Tooth count cannot be changed in the Data tab: the object goes invalid until it matches **CreatedTeeth** again. Use the Edit panel.
- Invalid values make the validity flag zero, which produces a recompute error. Restore valid values and recompute.

### Length constraint

Select a straight line in a finished sketch and click **Length constraint**. Enter pitch, belt tooth count, both pulleys' tooth counts and an optional adjustment. The line's driving Distance dimension (existing or new) gets the open-belt centre-distance formula as an expression. Fields accept expressions such as `Parameters.Pitch`.

## Performance

FreeCAD's sketch solver rebuilds and analyses a dense matrix over the whole sketch whenever an expression-driven constraint changes. Its cost therefore grows roughly with the cube of the profile's size. Measured creation times (Edit-panel redraws and native Data-tab edits take about the same):

| Object | Time |
| --- | --- |
| Cogwheel, 8 teeth | 0.4 s |
| Cogwheel, 24 teeth | 2 s |
| Cogwheel, 40 teeth | 10 s |
| Internal gear, 40 teeth | 10 s |
| Timing belt or pulley, 64 teeth | 1.8 s |
| Timing belt or pulley, 100 teeth | 7.4 s |
| Rack, 128 teeth | 3.4 s to create, 10 s to edit natively |

Gear teeth contain B-splines, which cost about four times as much as the trapezoidal belt teeth. That is why the gear limit is lower.

## Current limits

- Tooth counts are capped for performance, as listed above.
- To move an object created without a centre point, change the **master sketch**'s Placement. The profile sketch is attached to it.
- The Edit panel cannot change an existing object's centre reference.
- Point placement requires a finished sketch in the same document. App Links and cross-document references are not supported. Keep the referenced geometry, because deleting or reordering it can break placement expressions.
- Profiles are fully constrained. They are controlled by their parameters; dragging individual teeth is not the editing workflow.
- Downstream features that refer to individual edges or faces may break after a tooth-count change, as in any parametric model. The existing Pad is covered by the integration tests.
- There is no live preview, pair simulation, undercut modelling or assembly support. The profiles are design geometry, not a certified manufacturing profile.

## Development and verification

Run the API-free geometry tests and build the distributable ZIP:

```bash
python3 -m unittest discover -s tests -v
python3 tools/package.py
```

Run the integration tests with FreeCAD's own Python and libraries (an extracted AppImage works). Use an isolated user profile (`FREECAD_USER_HOME`, `FREECAD_USER_DATA`), so that an installed copy of the addon does not shadow the checkout:

```bash
python tools/verify_freecad.py --freecad-lib /path/to/FreeCAD/usr/lib --save
python -I tools/verify_reopen.py test-output/gear.FCStd --freecad-lib /path/to/FreeCAD/usr/lib
python tools/verify_placement.py --freecad-lib /path/to/FreeCAD/usr/lib
python -I tools/verify_placement.py --freecad-lib /path/to/FreeCAD/usr/lib --reopen
python tools/verify_body_join.py --freecad-lib /path/to/FreeCAD/usr/lib
python -I tools/verify_body_join.py --freecad-lib /path/to/FreeCAD/usr/lib --reopen
```

`verify_freecad.py` creates every object type, checks every node against the reference geometry, compares face area with the exact reference area, pads the profile, and tests native edits, Edit-panel redraws and the refused Data-tab tooth change. The reopen commands open and change saved documents without importing this addon.

`tools/verify_gui.FCMacro` checks the workbench, every task panel, Edit with a tooth change, undo/redo and the Length constraint. `tools/verify_gui_placement.FCMacro` checks preselection, in-panel selection and a joining Pad. Run both macros with `freecad <macro>`, with the profile's `Mod/SketchedGearsFc` pointing to this checkout. They also run headless with `QT_QPA_PLATFORM=offscreen`.

The tooth geometry in `freecad/sketchedgears/profiles/` is copied unchanged from the Fusion add-in. See [architecture and sources](docs/architecture.md) and [verification](docs/verification.md).
