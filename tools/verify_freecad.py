"""Native FreeCAD verification of every object kind.

Run with FreeCAD's Python, or pass --freecad-lib /path/to/FreeCAD/usr/lib.
For each case: create in a Body, check structure, every calculation node against
the Python graph, the profile area against the exact area of the drawn curves,
a Pad, a moderate native VarSet edit, a redraw through backend.update (tooth
count change included), an invalid native edit and its recovery.
"""

import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]

CASES = {
    "gear": [({"Teeth": 8}, {"Module": 1.1}, {"Teeth": 24, "Module": 2, "RootFillet": .3, "PressureAngle": 25}),
             ({"Teeth": 24, "RootFillet": .05}, {"PressureAngle": 22}, {"Teeth": 40, "Backlash": .1})],
    "internal": [({"Teeth": 40}, {"Module": 1.1}, {"Teeth": 36, "PressureAngle": 22, "BackThickness": 3})],
    "pulley": [({"Teeth": 12}, {"Clearance": .2}, {"Teeth": 30, "Pitch": 3, "FlankAngle": 30}),
               ({"Teeth": 100}, {"Pitch": 5.2}, {"Teeth": 60})],
    "belt": [({"Teeth": 64}, {"Thickness": 2.2}, {"Teeth": 99, "Pitch": 2, "ToothHeight": .75}),
             ({"Teeth": 100}, {"FlankAngle": 25}, {"Teeth": 8})],
    "rack": [({"Teeth": 10}, {"Module": 1.1}, {"Teeth": 1, "BackHeight": 5}),
             ({"Teeth": 128}, {"PressureAngle": 25}, {"Teeth": 30, "Backlash": .05})],
}


def expected_area(profile):
    """mm^2 enclosed by the drawn profile (ring kinds: the ring)."""
    from freecad.sketchedgears.profiles.shape import drawn_area, trapezoid_area
    g, z, key = profile.graph, profile.teeth, profile.kind.key
    if key in ("gear", "internal"):
        teeth = 100*drawn_area(g, z)
    elif key in ("pulley", "belt"):
        teeth = 100*trapezoid_area(g, z)
    else:
        from freecad.sketchedgears.pattern import RACK_CHAIN
        p = profile.master_points()
        pitch = 10*profile.value("linear_pitch")
        poly = [p[k] for k in RACK_CHAIN[:-1]]
        poly = [(x+k*pitch, y) for k in range(z) for x, y in poly]
        end = (p["period_end"][0]+(z-1)*pitch, p["period_end"][1])
        poly += [end, (end[0], p["back_left"][1]), p["back_left"]]
        return abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(poly, poly[1:]+poly[:1])))/2
    if profile.kind.outer:
        return math.pi*(10*profile.value(profile.kind.outer))**2 - teeth
    return teeth


def face_area(sketch):
    import Part
    return Part.makeFace(sketch.Shape.Wires, "Part::FaceMakerBullseye").Area


def check_nodes(sketch, profile):
    """Every hidden calculation property against the Python graph."""
    from freecad.sketchedgears.model import input_map
    parameters = sketch.Parameters
    inputs = input_map(profile)
    worst = 0.0
    for node in profile.nodes:
        if node.name in inputs:
            continue
        value = getattr(parameters, node.name)
        expected = profile.graph.values[node.name]
        if node.unit in ("cm", "mm"):
            actual, expected = value.Value, 10*expected
        elif node.unit in ("rad", "deg"):
            actual = math.radians(value.Value)
        else:
            actual = float(value)
        error = abs(actual-expected)/max(1.0, abs(expected))
        # acos near 1 (S on the base circle) amplifies rounding to ~1e-8 rad,
        # carried into lengths near 0 as ~1e-7 mm.
        assert error < 1e-6, (node.name, actual, expected)
        worst = max(worst, error)
    return worst


def verify_profile(sketch, profile, tolerance=1e-7):
    from freecad.sketchedgears.backend import check
    check(sketch)
    area, expected = face_area(sketch), expected_area(profile)
    assert abs(area-expected) <= tolerance*expected, (area, expected)
    return area


def run_case(App, kind, create, native, redraw):
    from freecad.sketchedgears import backend
    from freecad.sketchedgears.model import build
    result = {"kind": kind, "create": create, "native": native, "redraw": redraw}
    doc = App.newDocument("SketchedGearsVerification")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        start = time.monotonic()
        sketch = backend.create(doc, kind, create, body=body)
        result["create_seconds"] = round(time.monotonic()-start, 2)
        assert all(not hasattr(obj, "Proxy") for obj in doc.Objects)
        assert sketch.Parameters.TypeId == "App::VarSet"
        assert sketch.ToothSketch.TypeId == "Sketcher::SketchObject"
        assert not sketch.ExpressionEngine, "the profile sketch has no expressions"
        profile = build(kind, create)
        result["geometry"] = sketch.GeometryCount
        result["node_error"] = check_nodes(sketch, profile)
        result["area"] = verify_profile(sketch, profile)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 5
        doc.recompute()
        assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
        assert abs(pad.Shape.Volume-5*result["area"]) < 1e-6*pad.Shape.Volume

        # Native edit through the VarSet: FreeCAD's solver moves every tooth.
        values = {**backend.read_values(sketch)}
        for prop, value in native.items():
            setattr(sketch.Parameters, prop, value)
            values[prop] = value
        start = time.monotonic()
        doc.recompute()
        result["native_seconds"] = round(time.monotonic()-start, 2)
        profile = build(kind, values)
        check_nodes(sketch, profile)
        verify_profile(sketch, profile)
        assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1

        # Panel edit: redraw from exact positions, tooth count included.
        name = sketch.Name
        start = time.monotonic()
        backend.update(sketch, redraw)
        result["redraw_seconds"] = round(time.monotonic()-start, 2)
        assert doc.getObject(name) is sketch and pad.Profile[0] is sketch
        values.update(redraw)
        profile = build(kind, values)
        check_nodes(sketch, profile)
        verify_profile(sketch, profile)
        assert backend.read_values(sketch) == profile.values
        assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
        assert abs(pad.Shape.Volume-5*face_area(sketch)) < 1e-6*pad.Shape.Volume

        # A native tooth count change is refused: Teeth must match the drawing.
        parameters = sketch.Parameters
        parameters.setEditorMode("Teeth", 0)
        parameters.Teeth = profile.teeth + 1
        doc.recompute()
        assert parameters.SG_valid == 0 and "Invalid" in sketch.ToothSketch.State
        parameters.Teeth = profile.teeth
        parameters.setEditorMode("Teeth", 1)
        doc.recompute()
        verify_profile(sketch, profile)
        result["passed"] = True
        return result, doc
    except Exception:
        App.closeDocument(doc.Name)
        raise


def main():
    global json, math, Path, sys, time
    import os
    import tempfile
    parser = argparse.ArgumentParser()
    parser.add_argument("--freecad-lib")
    parser.add_argument("kinds", nargs="*", default=list(CASES))
    parser.add_argument("--save", action="store_true", help="save the first gear case for verify_reopen.py")
    args = parser.parse_args()
    if args.freecad_lib:
        sys.path.insert(0, args.freecad_lib)
    sys.path.insert(0, str(ROOT))
    isolated_profile = tempfile.TemporaryDirectory(prefix="sketchedgears-source-test-")
    os.environ["FREECAD_USER_HOME"] = isolated_profile.name
    os.environ["FREECAD_USER_DATA"] = isolated_profile.name
    import FreeCAD as App
    # FreeCAD's start-up cleans module names out of __main__: import them again.
    import json, math, sys, time
    from pathlib import Path
    from freecad.sketchedgears import backend
    assert Path(backend.__file__).resolve().is_relative_to(ROOT), backend.__file__
    output = ROOT / "test-output"
    output.mkdir(exist_ok=True)
    report = {"freecad": App.Version(), "cases": []}
    failures = 0
    for kind in args.kinds:
        for case in CASES[kind]:
            try:
                result, doc = run_case(App, kind, *case)
                if args.save and kind == "gear" and not (output / "gear.FCStd").exists():
                    doc.saveAs(str(output / "gear.FCStd"))
                App.closeDocument(doc.Name)
            except Exception as error:
                import traceback
                traceback.print_exc()
                result = {"kind": kind, "create": case[0], "passed": False, "error": repr(error)}
                failures += 1
            report["cases"].append(result)
            print(json.dumps(result), flush=True)
    (output / "freecad-verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(report['cases'])} cases, {failures} failures", flush=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
