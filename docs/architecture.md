# Architecture and research

## Native documents

The workbench is a Python addon using the modern namespace layout. Only workbench registration runs on GUI startup. Command registration and Qt imports are deferred until the workbench is first activated. `freecad/` intentionally has no `__init__.py`: it is a namespace shared with other addons.

`model.py` adapts the Fusion add-in's mathematics to FreeCAD. Public lengths are millimetres and angles are degrees; the original geometry graph uses centimetres and radians internally. Explicit units in the native expression graph handle the conversion. `model.KINDS` describes the five object types (cogwheel, internal gear, rack, timing pulley, timing belt): their fields, limits, how panel inputs map to the reference functions, and which named points make up half a tooth.

## The half-tooth concept (0.5.0)

The concept is the same as in the Fusion add-in. **Half a tooth** pointing north (+Y) is described by as few named points as possible, each dimensioned to the centre. The other half is the mirror image about the vertical centre line, and the remaining teeth are a circular pattern. The construction avoids constraints with two nearby solutions.

Named points:

- **Gear and internal gear:** `X` and `R` (root arc), `L` and `S` (radial line), `HS` and `HQ` (inner B-spline poles), `Q` (tip).
- **Pulley and belt:** `G` and `B` (floor arc) and `A` (tip).
- **Rack:** one period of corner and pitch points, plus the back.

`backend.py` creates three native objects per profile:

- **`SketchedGearsParameters`**: an `App::VarSet` holding the inputs, hidden calculation properties (each a FreeCAD expression) and `SG_valid`. `Teeth` is read-only; `CreatedTeeth` records the drawn tooth count.
- **`SketchedGearsTooth`**: a hidden master sketch.
  - Each left-half point has driving DistanceX/DistanceY expressions (`-x`, `y`), divided by `SG_valid`, so invalid inputs fail recomputation instead of being accepted silently.
  - The right half is Symmetric about the V axis.
  - A circle through the first point gives the pattern lines their length, and an `OUT` point gives the outer radius of ring kinds.
  - This is the only object with coordinate expressions.
- **`SketchedGear`**: the profile sketch.
  - It is attached to the master (`AttachmentSupport`, `MapMode` `ObjectXY`) and has **no expressions**. Its external geometry consists of the master's vertices and circle.
  - Tooth *j* is the mirror image of the master points about a construction line at `90° + j·180°/z`; *j* = 0 uses the V axis. Each mirror line has its start coincident with the origin, a constant Angle and its end on the external circle.
  - Arc centres at the origin lie on the most transverse axis, and both arc ends are Symmetric.
  - Points that map onto themselves use Coincident instead of Symmetric, because Symmetric about a line through the point itself is degenerate.

Gear tooth chain:

1. The root arc runs from `X` to `R`.
2. The fillet starts coincident with `R` and ends **tangent** at the start of the radial line `L`–`S`.
3. The flank is a cubic B-spline whose poles `HS` and `HQ` are pinned. It starts at the line's end and ends at the tip arc.
4. FreeCAD requires B-spline control-point circles (internal alignment, Weight and Equal), which make splines about four times as expensive as lines.

Fillet variants that pinned both fillet ends, or put the fillet end on a circle, flipped or did not converge. The tangent-endpoint variant is robust.

The pulley and belt tooth consists of floor arcs `G`–`B`, lines `B`→`A`, and a tip arc joining the lines.

The rack has no rotation:

- The first tooth's lines are coincident with the master's external points.
- Each copy is a chain joined by Coincident, with Equal and `Angle(master line, copy, 0)` against the corresponding master line.
- The back uses Vertical and Horizontal constraints.

`ToothPoints` (hidden) stores the external-geometry keys so that redraws can locate the master's vertices.

## Editing and solver behaviour

The Edit panel (`backend.update`) handles every change, including the tooth count:

1. It writes the VarSet and respects inputs bound to expressions.
2. It temporarily lifts the read-only flag on `Teeth` and updates `CreatedTeeth`.
3. It calls `deleteAllGeometry` on the profile and redraws it from exact positions.
4. It recomputes and checks state, degrees of freedom, redundancies, conflicts, wire count and closure.

Redrawing from exact positions means the solver always starts at the solution.

A native Data-tab edit re-solves from the previous shape:

- It works for moderate changes; ±25 % at 40 teeth was tested.
- A ×1.5 jump at 40 teeth does not converge.
- Changing the tooth count in the Data tab is refused, because `SG_valid` requires `Teeth == CreatedTeeth`.

FreeCAD 26.3's solver rebuilds a dense Jacobian over the whole sketch (`setUpSketch`/diagnose) whenever a constraint changes, and every expression-driven constraint triggers that. The cost grows roughly cubically with sketch size, whatever the constraint topology: star and chain arrangements measured the same. Keeping the expressions in the small master sketch, with an expression-free profile, is what makes the pattern practical. The tooth limits (gear 8–48, pulley and belt 8–100, rack 1–128) are performance limits.

FreeCAD 26.3's GUI Polar Transform produces copied geometry and constraints, not a persistent parametric array object, so the addon builds the constrained pattern explicitly. Saved documents use only FreeCAD's built-in geometry, constraints and expressions.

No document object has a Python proxy. FreeCAD alone can evaluate the saved model. Editing through the panel validates the mathematical model before starting a transaction. Creating or updating an object is one undoable operation, and Cancel changes nothing.

## Point and plane placement

`placement.py` resolves a finished sketch's selected vertex to an explicit point or line endpoint, or resolves a circle edge to its centre. It matches actual selected topology against sketch-local coordinates. Sketcher's edit-mode vertex indices can differ from finished-sketch topological vertex indices, so blindly using `getGeoVertexIndex()` outside edit mode would choose the wrong point in mixed point/circle sketches.

The placement properties live on the master sketch `SketchedGearsTooth`; the profile sketch follows it by attachment. `CenterSketch` references the source sketch. `CenterOffset` is a native Placement whose X/Y expressions read the selected geometry's local coordinates. `CenterReference` records the selected subelement for display. The master sketch's Placement is `CenterFrame.Placement * CenterOffset`.

For a reference in the same Body, `CenterFrame` is simply the earlier reference sketch. Both sketches share the Body's local coordinate system, and no new reference helper is needed. There are no expressions referencing the owning Body, avoiding child → Body → Tip dependency cycles. A new Pad can fuse the gear profile with an existing shaft.

For a reference outside the target Body, a native `PartDesign::ShapeBinder` with `TraceSupport=True` provides `CenterFrame` in the target Body's coordinate system. It tracks translations and rotations of both source and target Bodies and their parent Parts. The helper is hidden and inserted before the new sketches in the feature history. This is native C++ FreeCAD behavior, requiring no addon callbacks or Python proxies. Direct inverse-placement expressions against the owning Body would create a dependency cycle; hidden inverse references were also insufficient to track independent moves of a target parent Part, so they are not used.

The Body's own Placement is never changed by gear creation.

The task panel supports both preselection and selection while open. Its selection observer is removed on acceptance/cancel. Invalid selections block acceptance, while the explicit Origin button chooses the original workflow. Cancel creates no objects. The command requires a finished sketch. Deleting/reordering referenced geometry or reorganizing the source container hierarchy can require recreating the reference; this version does not implement reference repair.

## Mathematical provenance

`freecad/sketchedgears/profiles/` contains unchanged copies of `geometry.py`, `internal_geometry.py`, `rack_geometry.py`, `belt_geometry.py`, `pulley_geometry.py`, `belt_arc_geometry.py` and `length_geometry.py` from the user's Fusion SketchedGears repository, commit `1899e7d`. `profiles/shape.py` is FreeCAD-specific: it derives the half-tooth points (B-spline handles, belt tooth points) and exact reference areas used by the tests.

The project has not chosen a redistribution licence yet. No third-party gear-workbench code has been copied.

## Official documentation consulted

Research date: 2026-12-09.

- [Modern addon layout](https://www.freecad.org/dev/academy/topics/layout/)
- [Workbench registration](https://www.freecad.org/dev/academy/guides/workbenches/)
- [Qt/PySide and task panels](https://www.freecad.org/dev/academy/guides/qt/)
- [Installing an addon locally](https://www.freecad.org/dev/academy/guides/install/)
- [Sketcher scripting](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Sketcher_scripting.md)
- [Expressions and units](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Expressions.md)
- [Adding a workbench to Addon Manager](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Add_Workbench_to_Addon_Manager.md)

[FreeCAD Gears](https://github.com/looooo/freecad.gears) is useful ecosystem context. This prototype uses the user's own mathematics and a sketch-focused implementation.

## Next steps

- Raise the tooth limits if a future FreeCAD solver stops rebuilding the whole sketch on each expression change.
- Allow the Edit panel to change the placement reference.
- Consider inserting geometry into an existing sketch.
