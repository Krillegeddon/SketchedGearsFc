"""Create and update native objects; saved documents need no Python proxy.

One SketchedGears object is three ordinary FreeCAD objects:
- an App::VarSet with the inputs and the hidden calculation graph;
- a hidden master sketch ("... tooth") with the named half-tooth points, the
  only sketch with expressions;
- the profile sketch, attached to the master sketch, with every tooth as a
  constrained mirror image of the master points (see pattern.py). Pad this one.
"""

import math

from .model import VERSION, build, kind_of, native, property_type, validity_checks
from .pattern import MASTER_LINK, build_master, build_profile, external_names

KIND_PROPERTY = "SketchedGearsKind"
WIRES = {"gear": 1, "internal": 2, "pulley": 1, "belt": 2, "rack": 1}


def _hide(obj, prop, mode=2):
    obj.setEditorMode(prop, mode)


def _add(obj, type_, name, group, doc="", value=None, mode=None):
    obj.addProperty(type_, name, group, doc)
    if value is not None:
        setattr(obj, name, value)
    if mode is not None:
        obj.setEditorMode(name, mode)


def _create_parameters(document, profile, label):
    kind = profile.kind
    parameters = document.addObject("App::VarSet", "SketchedGearsParameters")
    parameters.Label = label + " parameters"
    for f in kind.fields:
        type_ = {"": "App::PropertyInteger", "mm": "App::PropertyLength", "deg": "App::PropertyAngle"}[f.unit]
        note = f.tooltip
        if f.prop == "Teeth":
            note = "Change the tooth count with Edit object: it redraws the tooth sketch."
        _add(parameters, type_, f.prop, kind.title, note, profile.values[f.prop], 1 if f.prop == "Teeth" else None)
    _add(parameters, "App::PropertyInteger", "CreatedTeeth", "Calculation", "", profile.teeth, 2)
    inputs = {profile.node(key) for key in kind.inputs}
    for parameter in profile.nodes:
        if parameter.name in inputs:
            continue
        _add(parameters, property_type(parameter.unit), parameter.name, "Calculation", mode=2)
        parameters.setExpression(parameter.name, native(profile, parameter.expression))
    _add(parameters, "App::PropertyFloat", "SG_valid", "Calculation", mode=2)
    parameters.setExpression("SG_valid", " * ".join(f"({check})" for check in validity_checks(profile)))
    return parameters


def _link(obj, target, name=MASTER_LINK):
    _add(obj, "App::PropertyLinkGlobal", name, "SketchedGears", value=target, mode=1)


def create(document, kind, values=None, *, body=None, label=None, center=None):
    """Create a SketchedGears object; return its profile sketch. Validates first."""
    import FreeCAD as App
    profile = build(kind, values or {})
    kind = profile.kind
    label = label or kind.title
    if center is not None:
        center.coordinates()
        if center.sketch.Document is not document:
            raise ValueError("The centre point must belong to the same document.")
        if body is None:
            raise ValueError("Pass the target Body when creating at a point.")
    created = []

    def new_sketch(name):
        sketch = (body.newObject("Sketcher::SketchObject", name) if body
                  else document.addObject("Sketcher::SketchObject", name))
        created.append(sketch)
        return sketch

    try:
        parameters = _create_parameters(document, profile, label)
        created.append(parameters)
        master = new_sketch("SketchedGearsTooth")
        master.Label = label + " tooth"
        _link(master, parameters)
        index = build_master(master, profile)
        if center is not None:
            from .placement import attach_to_reference
            attach_to_reference(master, center)
            created.extend(o for o in (getattr(master, "CenterFrame", None),) if o not in (None, center.sketch))
        document.recompute()
        if "Invalid" in master.State or master.DoF != 0:
            raise RuntimeError("FreeCAD could not solve the master tooth sketch.")
        sketch = new_sketch("SketchedGear")
        sketch.Label = label
        sketch.AttachmentSupport = [(master, "")]
        sketch.MapMode = "ObjectXY"
        _link(sketch, parameters)
        _link(sketch, master, "ToothSketch")
        _add(sketch, "App::PropertyString", KIND_PROPERTY, "SketchedGears", value=kind.key, mode=1)
        _add(sketch, "App::PropertyString", "SketchedGearsVersion", "SketchedGears", value=VERSION, mode=1)
        _add(sketch, "App::PropertyStringList", "ToothPoints", "SketchedGears", mode=2)
        _draw(sketch, profile, master, index)
        document.recompute()
        check(sketch)
        if App.GuiUp:
            master.Visibility = False
            sketch.ViewObject.LineColor = (0.18, 0.64, 0.79)
        return sketch
    except Exception:
        for obj in reversed(created):
            if document.getObject(obj.Name) is not None:
                document.removeObject(obj.Name)
        raise


def _draw(sketch, profile, master=None, index=None):
    """(Re)draw the whole profile from exact positions for `profile`.
    The first call also links the master points as external geometry."""
    if index is not None:
        names = external_names(master, index)
        keys = list(names)
        for key in keys:
            sketch.addExternal(master.Name, names[key])
        sketch.ToothPoints = keys
    keys = list(sketch.ToothPoints)
    externals = {key: -3-i for i, key in enumerate(keys)}
    build_profile(sketch, profile, externals)


def check(sketch):
    """Raise if the profile is not a solved, closed contour."""
    if ("Invalid" in sketch.State or sketch.DoF != 0
            or sketch.RedundantConstraints or sketch.ConflictingConstraints):
        raise RuntimeError("FreeCAD could not solve the profile sketch.")
    shape = sketch.Shape
    wires = WIRES[getattr(sketch, KIND_PROPERTY)]
    if (shape.isNull() or not shape.isValid() or len(shape.Wires) != wires
            or not all(w.isClosed() for w in shape.Wires)):
        raise RuntimeError("The profile sketch is not a closed contour.")


def find(obj):
    """The profile sketch of a SketchedGears object, from any of its three objects."""
    if obj is None:
        return None
    if KIND_PROPERTY in obj.PropertiesList:
        return obj
    for user in obj.InList:
        if KIND_PROPERTY in user.PropertiesList and obj in (getattr(user, MASTER_LINK, None),
                                                           getattr(user, "ToothSketch", None)):
            return user
    return None


def read_values(sketch):
    parameters = getattr(sketch, MASTER_LINK)
    kind = kind_of(getattr(sketch, KIND_PROPERTY))
    values = {}
    for f in kind.fields:
        value = getattr(parameters, f.prop)
        values[f.prop] = int(value) if f.unit == "" else float(value.Value)
    return values


def bound_inputs(sketch):
    """Inputs controlled by an expression; the panel leaves them alone."""
    parameters = getattr(sketch, MASTER_LINK)
    return {path for path, _ in parameters.ExpressionEngine if "." not in path}


def update(sketch, values):
    """Apply new inputs. Redraws the profile from exact positions, so large changes
    and tooth count changes solve reliably. The sketch object and Pad stay."""
    parameters = getattr(sketch, MASTER_LINK)
    kind = kind_of(getattr(sketch, KIND_PROPERTY))
    current = read_values(sketch)
    bound = bound_inputs(sketch)
    wanted = {k: (current[k] if k in bound else v) for k, v in {**current, **values}.items()}
    profile = build(kind, wanted)
    for f in kind.fields:
        if f.prop in bound:
            continue
        old = current[f.prop]
        new = profile.values[f.prop]
        if f.unit == "" or not math.isclose(old, new, rel_tol=1e-12, abs_tol=1e-12):
            if f.prop == "Teeth":
                parameters.setEditorMode("Teeth", 0)
                parameters.Teeth = new
                parameters.setEditorMode("Teeth", 1)
            else:
                setattr(parameters, f.prop, new)
    parameters.CreatedTeeth = profile.teeth
    sketch.deleteAllGeometry()
    _draw(sketch, profile)
    sketch.Document.recompute()
    check(sketch)
    return sketch

