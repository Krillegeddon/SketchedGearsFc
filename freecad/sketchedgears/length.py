"""Length Constraint: an open-belt centre distance as one ordinary sketch dimension.

The Fusion add-in's formula (profiles/length_geometry.py) goes into a single
driving Distance constraint on a sketch line, as a native expression. Inputs are
FreeCAD expressions, so they may reference VarSet properties, e.g.
``<<Timing belt parameters>>.Pitch``. No helper objects are created.
"""

import re

from .profiles.length_geometry import INPUT_KEYS, centre_distance, length_expression

FIELDS = (("pitch", "Pitch", "5 mm"), ("belt_teeth", "Belt number of teeth", "64"),
          ("wheel_one_teeth", "Pulley 1 number of teeth", "12"),
          ("wheel_two_teeth", "Pulley 2 number of teeth", "24"),
          ("adjustment", "Length adjustment", "0 mm"))


def native_formula(expressions):
    """The Fusion formula with FreeCAD spelling (pi)."""
    return re.sub(r"\bPI\b", "pi", length_expression(expressions))


def line_from_selection(sketch, subelement):
    """Geometry index of the selected straight sketch edge (finished sketch)."""
    import Part
    if not sketch.isDerivedFrom("Sketcher::SketchObject"):
        raise ValueError("Select a line in a sketch.")
    name = subelement.split(".")[-1]
    if not re.fullmatch(r"Edge[1-9][0-9]*", name):
        raise ValueError("Select one straight sketch edge.")
    edge = sketch.getSubObject(subelement)
    if edge is None or not isinstance(edge.Curve, Part.Line):
        raise ValueError("Select one straight sketch edge.")
    inverse = sketch.Placement.inverse()
    ends = {tuple(round(c, 7) for c in inverse.multVec(v.Point)) for v in edge.Vertexes}
    hits = [i for i, g in enumerate(sketch.Geometry) if isinstance(g, Part.LineSegment)
            and {tuple(round(c, 7) for c in g.StartPoint), tuple(round(c, 7) for c in g.EndPoint)} == ends]
    if len(hits) != 1:
        raise ValueError("Could not identify the selected line in its sketch.")
    return hits[0]


def evaluate(sketch, expressions):
    """Evaluate the input expressions in the sketch's context; returns floats (mm, counts)."""
    values = []
    for key in INPUT_KEYS + ("adjustment",):
        quantity = sketch.evalExpression(expressions[key])
        value = float(getattr(quantity, "Value", quantity))
        values.append(value)
    return values


def apply(sketch, line, expressions):
    """Write the formula into the line's driving Distance dimension (reused if present)."""
    import Sketcher
    values = evaluate(sketch, expressions)
    distance = centre_distance(values)  # validates (mm in, mm out)
    blocking = [c for c in sketch.Constraints if c.Type in ("Block",) and c.First == line]
    if blocking:
        raise ValueError("The line is blocked; remove its Block constraint first.")
    existing = [i for i, c in enumerate(sketch.Constraints)
                if c.Type == "Distance" and c.First == line and c.Second == -2000 and c.Driving]
    if existing:
        index = existing[0]
    else:
        index = sketch.addConstraint(Sketcher.Constraint("Distance", line, distance))
    sketch.setExpression(f"Constraints[{index}]", native_formula(expressions))
    return index, distance
