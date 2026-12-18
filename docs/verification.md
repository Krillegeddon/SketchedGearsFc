# Verification

Version **0.5.0** was tested on 2026-12-17 with the official **FreeCAD 26.3 Linux x86_64 AppImage** (Libs 26.3.0R20261203), extracted to a temporary directory, on Ubuntu 26.04.1. The tests use an isolated `FREECAD_USER_HOME`/`FREECAD_USER_DATA`; the GUI profile has the repository symlinked into its user Mod directory. The source tests assert the loaded module path, so an installed older addon cannot silently shadow this checkout.

## Automated geometry checks

`python3 -m unittest discover -s tests -v`: six tests pass, without FreeCAD. They cover:

- tooth limits and rejection of invalid inputs;
- native expression spelling and the pulley/belt pitch input;
- module scaling;
- exact areas against the reference modules: belt `inner_area`, pulley `pulley_area`, and the gear's drawn area compared with the sampled `tooth_outline` to within 5·10⁻⁴.

## Native integration

`tools/verify_freecad.py` runs nine cases across all five object types. Each case:

1. creates the object in a Body and checks the sketch state: no degrees of freedom, no redundancies or conflicts, and the expected number of closed wires;
2. compares **every profile vertex** with the reference geometry (tolerance 10⁻⁶ mm);
3. compares the face area with the exact reference area (relative tolerance 10⁻⁷);
4. pads the profile and checks the volume;
5. makes a native Data-tab edit and repeats the checks;
6. makes an Edit-panel redraw with a different tooth count and repeats the checks;
7. checks that a Data-tab tooth change is refused (`SG_valid` = 0).

Result: **9 cases, 0 failures.**

| Case | Geometry | Create | Native edit | Redraw | Max node error (mm) |
| --- | --- | --- | --- | --- | --- |
| Gear 8 → 24 | 143 | 0.38 s | 0.38 s | 2.04 s | 5.6·10⁻⁸ |
| Gear 24 → 40 | 431 | 1.95 s | 2.00 s | 10.1 s | 1.7·10⁻⁷ |
| Internal 40 → 36 | 720 | 9.54 s | 9.19 s | 6.78 s | 1.4·10⁻¹⁴ |
| Pulley 12 → 30 | 71 | 0.07 s | 0.09 s | 0.28 s | 4.4·10⁻¹⁶ |
| Pulley 100 → 60 | 599 | 7.23 s | 7.50 s | 1.54 s | 2.9·10⁻¹⁶ |
| Belt 64 → 99 | 384 | 1.74 s | 1.86 s | 7.59 s | 2.6·10⁻¹⁵ |
| Belt 100 → 8 | 600 | 7.41 s | 7.77 s | 0.08 s | 1.0·10⁻¹⁴ |
| Rack 10 → 1 | 63 | 0.03 s | 0.05 s | 0.01 s | 1.7·10⁻¹⁶ |
| Rack 128 → 30 | 771 | 3.41 s | 9.77 s | 0.34 s | 1.7·10⁻¹⁶ |

The **Geometry** column counts geometry elements in the profile sketch, including construction geometry.

The node errors are solver convergence residuals; the gear profiles, with fillet tangency and B-spline poles, converge iteratively and leave the largest residuals. All are far below the tolerance.

`tools/verify_reopen.py` runs in a separate Python process with `-I`, without importing this addon. It opens the saved gear, scales Module and RootFillet in the VarSet, and verifies that the profile is fully constrained and closed and that the Pad recomputes. This passes (2.1 s).

The raw reports and documents are written to the ignored `test-output/` directory; they are not runtime dependencies.

## GUI checks

`tools/verify_gui.FCMacro` passes, run headless with `QT_QPA_PLATFORM=offscreen`. It covers:

- workbench discovery and every command;
- task-panel cancel and invalid-form rejection without document changes;
- creating a cogwheel and padding it;
- Edit with a tooth change, then undo/redo;
- preservation of expression-bound inputs;
- the other four object types;
- the Length constraint, checked against `centre_distance` for pitch 5, belt 64, pulleys 12/24.

`docs/freecad-gear.png` is that run's actual screenshot.

## Point and plane placement

`tools/verify_placement.py` passes with a point in a closed plate sketch with a hole, attached to the **YZ plane** with a rotated attachment offset. The source Body and its parent Part have independent translations and rotations. This regression test explicitly supplies a separate target Body to exercise cross-Body references. It verifies an exact matching centre and plane normal, a valid gear Pad and an unchanged source plate when the gear is created. Moving the source point, changing the sketch's attachment, and moving/rotating the source Body and Part all preserve the relationship. Circle-edge centre resolution is checked separately, including rejection of a circle's seam vertex.

The `--reopen` mode opens the saved model in a separate process without importing SketchedGears. It changes the point coordinates and sketch attachment and verifies native recomputation of the gear's centre and plane. This passes.

`tools/verify_gui_placement.FCMacro` passes in the actual FreeCAD GUI. It checks preselection, choosing the point while the panel is open, explicit permission to alter selection, rejection of a selected solid face without document mutations, cancel without changes, a new sketch in the active Body with no extra Body or Body-placement change, and a joining Pad, and following the moved point. It passes again in 0.5.0.

## Existing Body and joining Pad

`tools/verify_body_join.py` creates a shaft Pad in a translated/rotated Body inside a Part, then appends the gear's sketches to that same Body. It verifies that no Body is added, the Body Placement is unchanged, and the profile sketch is last in the feature history. An ordinary Gear Pad uses the shaft Pad as its BaseFeature, forms one valid solid, increases volume, and preserves the entire shaft as verified by a solid intersection.

Point moves, reference-sketch plane changes and Body/Part movements remain cycle-free with a valid joined solid. The separate `--reopen` process repeats point/plane edits without importing the addon. Both modes pass. Cross-Body placement regression also passes when moving both the target Body and its parent Part, using the native tracing ShapeBinder rather than changing the Body Placement.

## Performance and limits

FreeCAD 26.3's sketch solver rebuilds a dense Jacobian over the whole sketch on each expression-driven change, so the time grows roughly with the cube of the profile's size. Measurements from development:

- **Gears:** 64 teeth take 44 s, which is why the limit is 48.
- **Belts and pulleys:** 128 teeth take 17 s, which is why the limit is 100.
- **Splines:** B-spline teeth cost about four times as much as line teeth, because FreeCAD needs control-point circles.

Native Data-tab edits re-solve from the previous shape. ±25 % at 40 teeth converged; a ×1.5 module jump at 40 teeth did not. The Edit panel redraws from exact positions and has no such limit.

Not verified: physical meshing, printed fit, pair interference, arbitrary downstream edge and face references after tooth-count changes, reference deletion and reordering, App Links, other operating systems and other FreeCAD versions.
