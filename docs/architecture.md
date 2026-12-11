# Architecture and research

## Native documents

The workbench is a Python addon using the modern namespace layout. Only workbench registration runs on GUI startup. Command registration and Qt imports are deferred until the workbench is first activated. `freecad/` intentionally has no `__init__.py`: it is a namespace shared with other addons.

`model.py` adapts the independent mathematics to FreeCAD. Public lengths are millimetres and angles are degrees; the original geometry graph uses centimetres and radians internally. Explicit units in the native expression graph handle the conversion.

`backend.py` creates two native objects:

- An `App::VarSet` contains the input dimensions and hidden calculation properties, each with a FreeCAD expression.
- A `Sketcher::SketchObject` contains one open master tooth. Its vertices have driving X/Y dimensions, with internal coincidence constraints connecting the lines.
- `pattern.py` creates the remaining teeth by rotating the master's geometry about the sketch origin. Each copied line has a native Equal constraint and an oriented Angle constraint against the corresponding master line. Coincidence constraints connect the copied chain to the preceding tooth. Copied teeth have **no coordinate expressions**.

The master's two sector endpoints are both dimensioned. Pattern copies are anchored at the preceding tooth's endpoint. The final endpoint meets the master's first endpoint by rotational closure; adding a further driving coincidence there would overconstrain the fully determined pattern. Native integration verifies a single closed wire and compares every vertex after parameter edits.

FreeCAD 26.3's GUI Polar Transform produces copied geometry and constraints, rather than a persistent parametric array object. Its Equal option alone does not retain the necessary orientation and placement. The addon therefore constructs the native constrained polar pattern explicitly. Saved documents still use only FreeCAD's built-in geometry, constraints and expressions.

The sketch links to its VarSet. Calculations never depend on the sketch, avoiding circular document dependencies. The VarSet has a native validity expression that rejects invalid dimensional combinations and changes to the fixed tooth count. A failed validity check causes the coordinate expressions to fail recomputation, rather than silently accepting invalid dimensions.

No document object has a Python proxy. FreeCAD alone can evaluate the saved model. Editing through the panel validates the mathematical model before starting a transaction. Creating or updating a gear is one undoable operation. Cancel before acceptance does not change the document.

Every gear has its own sketch. Both origin and point modes append that sketch to the active Body, creating a Body only if none is active. The command does not move the Body or choose whether a future Pad should form a separate part: that follows the user's chosen Body and normal Part Design rules.

## Point and plane placement (0.4.0)

`placement.py` resolves a finished sketch's selected vertex to an explicit point or line endpoint, or resolves a circle edge to its centre. It matches actual selected topology against sketch-local coordinates. Sketcher's edit-mode vertex indices can differ from finished-sketch topological vertex indices, so blindly using `getGeoVertexIndex()` outside edit mode would choose the wrong point in mixed point/circle sketches.

`CenterSketch` references the source sketch. `CenterOffset` is a native Placement whose X/Y expressions read the selected geometry's local coordinates. `CenterReference` records the selected subelement for display. The gear sketch's Placement is `CenterFrame.Placement * CenterOffset`.

For a reference in the same Body, `CenterFrame` is simply the earlier reference sketch. Both sketches share the Body's local coordinate system, and no new reference helper is needed. There are no expressions referencing the owning Body, avoiding child → Body → Tip dependency cycles. A new Pad can fuse the gear profile with an existing shaft.

For a reference outside the target Body, a native `PartDesign::ShapeBinder` with `TraceSupport=True` provides `CenterFrame` in the target Body's coordinate system. It tracks translations and rotations of both source and target Bodies and their parent Parts. The helper is hidden and inserted before the new gear sketch in the feature history. This is native C++ FreeCAD behavior, requiring no addon callbacks or Python proxies. Direct inverse-placement expressions against the owning Body would create a dependency cycle; hidden inverse references were also insufficient to track independent moves of a target parent Part, so they are not used.

The Body's own Placement is never changed by gear creation. In 0.3.0 the command instead created a new Body and drove its Placement; existing documents keep that older construction. Version 0.4.0 changes creation behavior without migrating saved models.

The task panel supports both preselection and selection while open. Its selection observer is removed on acceptance/cancel. Invalid selections block acceptance, while the explicit Origin button chooses the original workflow. Cancel creates no objects. The command requires a finished sketch. Deleting/reordering referenced geometry or reorganizing the source container hierarchy can require recreating the reference; this version does not implement reference repair.

## Mathematical provenance

`freecad/sketchedgears/geometry.py` comes from the user's Fusion SketchedGears repository, commit `e6cb725351dd7f433d86b29300cc26494b9b03d5`, file `SketchedGears/geometry.py`:

<https://github.com/Krillegeddon/SketchedGears/tree/e6cb725351dd7f433d86b29300cc26494b9b03d5/SketchedGears>

The deliberate adaptation changes sampling constants from flank/fillet/tip `12/6/4` to `4/2/2`. The underlying equations and validation remain the same. High-resolution coordinate-driven sketches were too expensive in initial FreeCAD trials. Keep this difference explicit when comparing the ports.

The project has not chosen a redistribution license yet. No third-party gear-workbench code has been copied.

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

Higher-quality curved profiles should be investigated before expanding the command set. Tooth-count edits and changing placement references need explicit policies for topology and downstream references. Inserting geometry into an existing sketch is a separate possible extension; point placement already uses one gear sketch per gear.
