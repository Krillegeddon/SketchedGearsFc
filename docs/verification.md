# Verification

Version **0.4.0** tested on 2026-12-09 with the official **FreeCAD 26.3 Linux x86_64 AppImage**, git `bdfd04f951df2520c80ef7229a83e37b1d89d4a2`, on Ubuntu 26.04.1. The AppImage was extracted to a temporary directory, without a system installation. Tests use an explicitly isolated `FREECAD_USER_HOME`/`FREECAD_USER_DATA`; the GUI profile has the repository symlinked into its user Mod directory. Both source tests assert the loaded module path so an installed older addon cannot silently shadow this checkout.

## Automated geometry checks

`python3 -m unittest discover -s tests -v`: five tests pass. They check metric dimensions and sector spacing at 8, 16, 24 and 32 teeth; nonzero edges and polygon winding; module scaling; pressure-angle and backlash effects; and invalid input rejection. These tests run without FreeCAD.

## Native integration

`tools/verify_freecad.py` creates the gear inside a Body, validates the shape and constraints, and creates a 5 mm Pad. It then changes module, fillet, pressure angle and backlash together, compares **every sketch vertex** against the independent numerical geometry adapter, and checks that the original Pad remains a valid solid with updated volume. It also checks that invalid direct parameter edits fail, that valid values recover, and that no object uses a Python proxy.

The 16-tooth run passes. It produces one 16-line master tooth plus 15 polar copies: 256 native line segments and 769 constraints. Only **34 coordinate expressions** drive the master, compared with 512 per-vertex expressions in 0.1.0. Structural assertions check that all copied lines link directly to master lines through Equal and Angle constraints, and no copy has a coordinate expression.

In the 0.2.0 pattern baseline, creation took **0.584 s**, and an edit changing all four dimensions took **5.801 s** in that run. For comparison, 0.1.0 took 9.163 s and 12.298 s respectively in earlier local runs. A separate 0.2.0 probe measured 0.633 s creation and 5.446 s for the same edit. Timings are local observations, not cross-machine guarantees. Invalid direct Data-property edits and recovery can take substantially longer; the panel validates before applying such changes.

The same native integration sequence also passes at 8 teeth, including the pattern's constraint structure, combined four-parameter edit and invalid-input recovery. Native integration has not been exhaustively run across the entire 8–32 range.

`tools/verify_reopen.py` runs in a separate Python process with `-I`, without importing this addon. It opens the saved FCStd, changes the module and fillet through the native VarSet and verifies that the existing Pad recomputes to a larger valid solid. This passes.

The raw reports and documents are generated under ignored `test-output/`; they are not addon runtime dependencies.

## GUI checks

`tools/verify_gui.FCMacro` passes with the source checkout. It exercises real FreeCAD addon discovery and workbench activation, master/pattern structure, task-panel opening and cancel, invalid-form rejection without document mutations, creation in a Body, Pad creation, selecting a gear for editing, and applying edits to the existing Pad. It also exercises unchanged-input acceptance, undo/redo and preservation of expression-controlled inputs.

The generated demo and screenshots are under `test-output/`. The public README's screenshot shows actual FreeCAD geometry, not an illustration.

## Point and plane placement (0.4.0)

`tools/verify_placement.py` passes with a point in a closed plate sketch with a hole, attached to the **YZ plane** with a rotated attachment offset. The source Body and its parent Part have independent translations and rotations. This regression test explicitly supplies a separate target Body to exercise cross-Body references. It verifies an exact matching centre and plane normal, a valid gear Pad and an unchanged source plate when the gear is created. Moving the source point, changing the sketch's attachment, and moving/rotating the source Body and Part all preserve the relationship. Circle-edge centre resolution is checked separately, including rejection of a circle's seam vertex.

The `--reopen` mode opens the saved model in a separate process without importing SketchedGears. It changes the point coordinates and sketch attachment and verifies native recomputation of the gear's centre and plane. This passes.

`tools/verify_gui_placement.FCMacro` passes in the actual FreeCAD GUI. It checks preselection, choosing the point while the panel is open, explicit permission to alter selection, rejection of a selected solid face without document mutations, cancel without changes, a new sketch in the active Body with no extra Body or Body-placement change, and a joining Pad, and following the moved point. The original origin-mode GUI workflow, editing and undo/redo also pass in the prior 0.3.0 baseline; the origin creation path remains unchanged in 0.4.0.

## Existing Body and joining Pad (0.4.0)

`tools/verify_body_join.py` creates a shaft Pad in a translated/rotated Body inside a Part, then appends the gear sketch to that same Body. It verifies that no Body is added, the Body Placement is unchanged, and the gear sketch is last in the feature history. An ordinary Gear Pad uses the shaft Pad as its BaseFeature, forms one valid solid, increases volume, and preserves the entire shaft as verified by a solid intersection.

Point moves, reference-sketch plane changes and Body/Part movements remain cycle-free with a valid joined solid. The separate `--reopen` process repeats point/plane edits without importing the addon. Both modes pass. Cross-Body placement regression also passes when moving both the target Body and its parent Part, using the native tracing ShapeBinder rather than changing the Body Placement.

## Performance and limits

In the original per-vertex implementation, the 12/6/4 sampling from Fusion creates 42 lines per tooth. Even an 8-tooth model took roughly 16–17 seconds to create and around 20 seconds to edit in early probes. A 24-tooth high-resolution probe was stopped after several minutes. This motivated the explicit 4/2/2 sampling, 16-tooth default and 32-tooth creation limit. Version 0.2.0 changes the construction to master/pattern and retains those sampling settings and limits; higher sampling is a separate future investigation.

Moving the calculation graph into a separate VarSet did not eliminate native constraint-expression overhead. Replacing coincidence constraints with independent X/Y coordinates on both ends increased the work further and was discarded. These are measurements of development experiments; only the final implementation is packaged.

The generated polygon is an approximation. Physical meshing, printed fit, tool-generated undercut, pair interference, arbitrary downstream edge/face references, reference deletion/reordering, App Links, source reparenting, large multi-Body documents and other operating systems/FreeCAD versions have not been verified. This is a working first prototype, not a manufacturing validation.
