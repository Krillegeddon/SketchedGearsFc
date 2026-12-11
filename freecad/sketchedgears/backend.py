"""Create ordinary native sketches; saved documents need no Python proxy."""

import re

from .model import GearSpec, INPUTS, expression
from .pattern import add_polar_pattern


def create_gear(document, spec=None, *, body=None, label="Sketched gear", center=None):
    import FreeCAD as App
    import Part
    import Sketcher

    spec = spec or GearSpec()
    tooth = spec.tooth()  # Validate before touching the document.
    if center is not None:
        center.coordinates()
        if center.sketch.Document is not document:
            raise ValueError("The centre point must belong to the same document.")
        if body is None:
            raise ValueError("Pass the target Body when creating a point-placed gear.")
    points = [(10*tooth.xy(p)[0], 10*tooth.xy(p)[1], expression(p[0]), expression(p[1]))
              for p in tooth.points]
    sketch = (body.newObject("Sketcher::SketchObject", "SketchedGear") if body
              else document.addObject("Sketcher::SketchObject", "SketchedGear"))
    sketch.Label = label
    parameters = document.addObject("App::VarSet", "GearParameters")
    parameters.Label = label + " parameters"
    # Parameters live outside the Body. A global link explicitly permits that
    # scope, just as native expressions may reference a document-level VarSet.
    sketch.addProperty("App::PropertyLinkGlobal", "GearParameters", "Gear")
    sketch.GearParameters = parameters
    sketch.setEditorMode("GearParameters", 1)
    try:
        for kind, name, value, description in (
            ("App::PropertyInteger", "Teeth", spec.teeth, "Tooth count is fixed at creation; create a new gear to change it."),
            ("App::PropertyLength", "Module", spec.module, "Metric module."),
            ("App::PropertyLength", "RootFillet", spec.fillet, "Approximate circular root fillet."),
            ("App::PropertyAngle", "PressureAngle", spec.pressure_angle, "Involute pressure angle."),
            ("App::PropertyLength", "Backlash", spec.backlash, "Pitch-circle tooth thinning for this gear."),
        ):
            parameters.addProperty(kind, name, "Gear", description)
            setattr(parameters, name, value)
        parameters.setEditorMode("Teeth", 1)
        parameters.addProperty("App::PropertyInteger", "CreatedTeeth", "Gear calculations")
        parameters.CreatedTeeth = spec.teeth
        parameters.setEditorMode("CreatedTeeth", 2)
        sketch.addProperty("App::PropertyString", "SketchedGearsVersion", "Gear")
        sketch.SketchedGearsVersion = "0.4.0"
        sketch.setEditorMode("SketchedGearsVersion", 1)
        # A compact native dependency graph drives every coordinate. Hidden
        # calculation properties are stored in FCStd, including their expressions.
        for parameter in tooth.parameters:
            if parameter.name in INPUTS:
                continue
            kind = {"cm": "App::PropertyLength", "mm": "App::PropertyLength",
                    "rad": "App::PropertyAngle", "deg": "App::PropertyAngle"}.get(
                        parameter.unit, "App::PropertyFloat")
            parameters.addProperty(kind, parameter.name, "Gear calculations")
            parameters.setExpression(parameter.name, expression(parameter.expression))
            parameters.setEditorMode(parameter.name, 2)
        parameters.addProperty("App::PropertyFloat", "SG_valid", "Gear calculations")
        checks = ["Module > 0 mm", "RootFillet > 0 mm", "RootFillet < SG_fillet_limit",
                  "PressureAngle > 0 deg", "PressureAngle < 45 deg", "Backlash >= 0 mm",
                  "SG_tip_a > 0 rad", "SG_base_a > 0 rad", "SG_base_a < pi/Teeth*(1 rad)",
                  "Teeth == CreatedTeeth"]
        parameters.setExpression("SG_valid", " * ".join(f"({check})" for check in checks))
        parameters.setEditorMode("SG_valid", 2)
        document.recompute()
        vectors = [App.Vector(p[0], p[1], 0) for p in points]
        master_count = len(vectors) - 1
        sketch.addGeometry([Part.LineSegment(vectors[i], vectors[i+1])
                            for i in range(master_count)], False)
        constraints, expressions = [], []
        for i, point in enumerate(points):
            first = len(constraints)
            geo, position = (i, 1) if i < master_count else (master_count-1, 2)
            constraints.extend([
                Sketcher.Constraint("DistanceX", geo, position, point[0]),
                Sketcher.Constraint("DistanceY", geo, position, point[1]),
            ])
            expressions.extend([(first, point[2]), (first+1, point[3])])
            if i < master_count-1:
                constraints.append(Sketcher.Constraint("Coincident", i, 2, i+1, 1))
        sketch.addConstraint(constraints)
        for index, value in expressions:
            coordinate = re.sub(r"\bSG_[A-Za-z0-9_]+\b",
                                lambda m: "GearParameters." + m[0], value)
            sketch.setExpression(f"Constraints[{index}]",
                                 f"({coordinate}) / GearParameters.SG_valid")
        document.recompute()
        add_polar_pattern(sketch, list(range(master_count)), spec.teeth)
        document.recompute()
        if ("Invalid" in sketch.State or "Invalid" in parameters.State or sketch.solve() != 0
                or not sketch.Shape.isValid() or not sketch.Shape.isClosed()):
            raise RuntimeError("FreeCAD could not solve a valid closed gear sketch.")
        if center is not None:
            from .placement import attach_to_reference
            attach_to_reference(sketch, center)
            document.recompute()
            if "Invalid" in sketch.State or "Invalid" in body.State:
                raise RuntimeError("FreeCAD could not place the gear on its reference point.")
        if App.GuiUp:
            sketch.ViewObject.LineColor = (0.18, 0.64, 0.79)
        return sketch
    except Exception:
        document.removeObject(sketch.Name)
        document.removeObject(parameters.Name)
        raise


def read_spec(sketch):
    p = sketch.GearParameters
    return GearSpec(p.Teeth, p.Module.Value, p.RootFillet.Value,
                    p.PressureAngle.Value, p.Backlash.Value)
