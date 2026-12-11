# SketchedGears for FreeCAD

**Parametric gears in real FreeCAD sketches.**

An early FreeCAD port of [SketchedGears](https://github.com/Krillegeddon/SketchedGears). Create an involute spur gear profile, change its dimensions, and use an ordinary Part Design **Pad** to give it width.

Version **0.4.0** creates a new gear sketch at the end of the **active Body**, following a selected sketch point and the reference sketch's plane. A subsequent Pad can join the gear to an existing shaft or other solid. Profiles use **one parametric master tooth and a constrained circular pattern**. This prototype supports external gears with **8–32 teeth**. It targets FreeCAD **26.3 on Linux**; other versions and platforms have not been verified.

![A SketchedGears profile padded in FreeCAD](docs/freecad-gear.png)

## Install

1. Download or build `dist/SketchedGearsFc-0.4.0.zip`.
2. In FreeCAD's Python console, find the correct addon directory:

   ```python
   import FreeCAD, os
   print(os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
   ```

3. Extract the ZIP into that directory. The result should be `Mod/SketchedGearsFc/package.xml` and `Mod/SketchedGearsFc/freecad/sketchedgears/init_gui.py`.
4. Restart FreeCAD and select **SketchedGears** from the workbench selector.

For development, a symlink named `SketchedGearsFc` from the user `Mod` directory to this checkout works too. This addon is not yet listed in Addon Manager. No pip dependencies or compilation are needed inside FreeCAD.

When upgrading, overwrite the installed addon folder with the new ZIP's contents and restart FreeCAD. Existing sketches keep their construction and placement and can still be edited. Point placement applies when creating a **new gear**; changing the placement reference of an existing gear is not supported yet.

## Create a gear

1. Create or open a document, finish any active sketch edit, and **activate the Body that should contain the gear** (double-click it in the tree).
2. Make your reference sketch visible (select it in the tree and press Space), then select the point you want to use as the centre. It must belong to the sketch, not the extruded solid. You can also select a circular sketch edge to use its centre.
3. Switch to **SketchedGears**, click **Create gear** and check **Center point**. You can also select a sketch point in the 3D view while the panel is open, or click **Use selection**. Set tooth count, module, root fillet, pressure angle and backlash.
4. Click **OK** and wait for FreeCAD to calculate the sketch.
5. Select the resulting sketch and use **Part Design → Pad**.

The command appends a **new sketch to the active Body**. Its origin follows the selected point, its axes follow the reference sketch's axes, and its normal matches the reference sketch's plane. The Body's own Placement stays unchanged. Use an ordinary Pad to join the profile to an existing shaft or other solid; the new material must touch the existing solid. A Body is created only when none is active. To make a separate gear part, create and activate a separate Body yourself before running the command. Translated and rotated sketch planes, Bodies and parent Parts are supported. There is no automatic offset to the plate's top face: the gear starts on the **reference sketch's plane**.

Standalone sketch points, straight-line endpoints and circular sketch edges are supported. Selecting a solid face/vertex or an unsupported element shows an error rather than silently placing the gear at the origin. A circle's seam vertex is not its centre; choose the circle's edge or add an explicit point at its centre.

For the original origin workflow, click **Origin** or open the panel without a subelement selected. This creates a new XY sketch at the active Body's origin, or creates a Body if none is active. The command always creates a separate sketch and does not insert geometry into the reference sketch. Add shaft holes using ordinary FreeCAD tools.

| Input | Default | Meaning |
| --- | --- | --- |
| Teeth | 16 | Integer, 8–32; fixed after creation. |
| Module | 1 mm | Pitch diameter = module × tooth count. |
| Root fillet | 0.15 mm | Approximate circular rounding; must fit the adjacent segments. |
| Pressure angle | 20° | Greater than 0° and less than 45°, subject to profile validity. |
| Backlash | 0 mm | Nonnegative tooth thinning along this gear's pitch circle. |

The tooth profile matches the original project's unshifted, full-depth model: addendum `m`, dedendum `1.25m`. Backlash is per gear. This prototype does not simulate undercut, manufacturing tools or interference between a pair of gears.

## Edit dimensions

Select the generated **sketch** in the tree and click **Edit gear**. Module, fillet, angle and backlash update the same sketch and the existing Pad. Tooth count changes topology, so this version requires creating a new gear for a different count.

The sketch's **Gear Parameters** link points to a native **VarSet** with the input properties. You can also edit them in FreeCAD's Data tab or use the standard expression editor to link them to other parameters. Expression-controlled fields are read-only in the SketchedGears panel so that editing the gear preserves those links.

All geometry, constraints and equations are saved in the FCStd document. There are **no addon Python proxies or recompute callbacks** in the document. The saved model can continue recomputing from its VarSet and driving constraints without SketchedGears installed. The addon supplies the creation and editing panels.

Only the master tooth has driving coordinate expressions. The circular pattern links each copied line to its master with native **Equal** and oriented **Angle** constraints; coincidence constraints join the teeth into one closed profile. This is a constrained pattern inside the sketch, rather than a separate editable pattern feature in the model tree. All teeth follow the master on recompute. Tooth count remains fixed in this version.

Direct invalid edits in the Data tab cause a FreeCAD recompute error; the last displayed geometry can remain cached. Restore valid input values and recompute. The SketchedGears panel checks dimensions before applying them.

## Current limits

- **Performance is the main limitation.** Native coordinate expressions are expensive to recompute. Start with the 16-tooth default; larger gears can take considerably longer. See [verification](docs/verification.md) for measurements.
- Flanks, tips and fillets are **line approximations**, with four flank samples, two fillet segments and two tip segments per tooth. This produces 16 lines per tooth. This is prototype geometry, not a certified manufacturing profile.
- Profiles are fully constrained. Their shape is controlled by the gear parameters; dragging individual teeth is not the editing workflow.
- There is no live geometric preview, rack, internal gear, timing belt, pulley, centre-distance command or assembly support yet.
- Point placement requires a finished sketch in the same document. App Links, cross-document references, changing an existing gear's centre reference and reorganizing its source container hierarchy after creation are not supported. Keep the referenced geometry; deleting/reordering it can break placement expressions.
- Point-placed sketches have expression-controlled Placement; the Body keeps its existing Placement. A reference from another Body or a standalone sketch uses a native hidden ShapeBinder inside the target Body to convert coordinate frames. Origin-mode sketches retain ordinary manual Placement. Arbitrary downstream face references after edits are not comprehensively tested.
- Undo/redo is handled through document transactions. Changing dimensions may still invalidate downstream operations that depend on individual edges or faces; the integration test covers the existing Pad.

## Development and verification

Run the API-free geometry tests and build the distributable ZIP:

```bash
python3 -m unittest discover -s tests -v
python3 tools/package.py
```

Run integration tests with a Python interpreter compatible with the installed FreeCAD libraries:

```bash
python tools/verify_freecad.py --freecad-lib /path/to/FreeCAD/usr/lib
python -I tools/verify_reopen.py test-output/gear-16t.FCStd --freecad-lib /path/to/FreeCAD/usr/lib
python tools/verify_placement.py --freecad-lib /path/to/FreeCAD/usr/lib
python -I tools/verify_placement.py --freecad-lib /path/to/FreeCAD/usr/lib --reopen
python tools/verify_body_join.py --freecad-lib /path/to/FreeCAD/usr/lib
python -I tools/verify_body_join.py --freecad-lib /path/to/FreeCAD/usr/lib --reopen
```

The reopen commands open and change saved documents without importing this addon. `tools/verify_gui.FCMacro` checks actual workbench discovery, task panels and Pad creation. `tools/verify_gui_placement.FCMacro` checks preselection, in-panel selection, reuse of the active Body and a joining Pad. Use an isolated user profile for these macros; they close their test documents and window when finished.

See [architecture and sources](docs/architecture.md) and [verification](docs/verification.md).
