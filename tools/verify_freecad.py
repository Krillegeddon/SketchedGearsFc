"""Run with FreeCAD's Python, or pass --freecad-lib /path/to/FreeCAD/lib."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    import sys
    import os
    import tempfile
    parser = argparse.ArgumentParser()
    parser.add_argument("--freecad-lib")
    parser.add_argument("--teeth", type=int, default=16)
    args = parser.parse_args()
    if args.freecad_lib:
        sys.path.insert(0, args.freecad_lib)
    sys.path.insert(0, str(ROOT))
    isolated_profile = tempfile.TemporaryDirectory(prefix="sketchedgears-source-test-")
    os.environ["FREECAD_USER_HOME"] = isolated_profile.name
    os.environ["FREECAD_USER_DATA"] = isolated_profile.name
    import FreeCAD as App
    import time
    import json
    from pathlib import Path
    from freecad.sketchedgears.backend import create_gear
    from freecad.sketchedgears.model import GearSpec, profile
    assert Path(sys.modules[create_gear.__module__].__file__).resolve().is_relative_to(ROOT)

    output = ROOT / "test-output"
    output.mkdir(exist_ok=True)
    report = {"freecad": App.Version(), "teeth": args.teeth, "checks": []}
    doc = App.newDocument("SketchedGearsVerification")
    body = doc.addObject("PartDesign::Body", "Body")
    spec = GearSpec(teeth=args.teeth)
    start = time.monotonic()
    sketch = create_gear(doc, spec, body=body)
    report["create_seconds"] = round(time.monotonic() - start, 3)
    print(f"Created {spec.teeth}-tooth master/pattern in {report['create_seconds']} s", flush=True)
    assert sketch.TypeId == "Sketcher::SketchObject"
    assert sketch.GearParameters.TypeId == "App::VarSet"
    assert sketch.FullyConstrained and sketch.solve() == 0
    assert sketch.Shape.isValid() and sketch.Shape.isClosed()
    assert len(sketch.Shape.Wires) == 1
    assert all(not hasattr(obj, "Proxy") for obj in doc.Objects)
    report["geometry_count"] = sketch.GeometryCount
    master_count = sketch.MasterGeometryCount
    assert sketch.PatternOccurrences == spec.teeth
    assert sketch.GeometryCount == master_count * spec.teeth
    assert len(sketch.ExpressionEngine) == 2 * (master_count + 1)
    assert all(int(path.split("[")[1].split("]")[0]) < 3*master_count+1
               for path, _ in sketch.ExpressionEngine)
    for kind in ("Equal", "Angle"):
        links = [c for c in sketch.Constraints if c.Type == kind]
        assert len(links) == master_count * (spec.teeth-1)
        assert all(0 <= c.First < master_count and c.Second >= master_count for c in links)
    report["master_geometry_count"] = master_count
    report["coordinate_expression_count"] = len(sketch.ExpressionEngine)
    report["constraint_count"] = sketch.ConstraintCount
    report["checks"].append("one dimensioned master tooth; all polar copies link to it through Equal and Angle constraints")
    report["checks"].append("native, fully constrained, valid, single closed wire, no Python proxies")

    def compare(expected_spec):
        _, expected = profile(expected_spec)
        assert len(expected) == sketch.GeometryCount
        error = max(abs(v-e) for point, geometry in zip(expected, sketch.Geometry)
                    for v, e in zip((geometry.StartPoint.x, geometry.StartPoint.y), point[:2]))
        assert error < 1e-7, error

    compare(spec)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 5
    assert doc.recompute()
    assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
    report["checks"].append("Part Design Pad produces a valid solid")
    initial_volume = pad.Shape.Volume

    changed = replace(spec, module=1.2, fillet=.18, pressure_angle=25, backlash=.05)
    for prop, value in (("Module", changed.module), ("RootFillet", changed.fillet),
                        ("PressureAngle", changed.pressure_angle), ("Backlash", changed.backlash)):
        setattr(sketch.GearParameters, prop, value)
    start = time.monotonic()
    assert doc.recompute()
    report["edit_seconds"] = round(time.monotonic() - start, 3)
    print(f"Edited four dimensions in {report['edit_seconds']} s", flush=True)
    assert sketch.solve() == 0 and sketch.FullyConstrained
    compare(changed)
    assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
    assert pad.Shape.Volume > initial_volume
    report["checks"].append("module, fillet, angle and backlash update every vertex and the existing Pad")

    # Invalid direct property edits must fail instead of silently publishing
    # invalid geometry. The user-facing panel validates before applying changes.
    sketch.GearParameters.Backlash = 10
    doc.recompute()
    assert sketch.GearParameters.SG_valid == 0
    assert "Invalid" in sketch.State
    sketch.GearParameters.Backlash = changed.backlash
    assert doc.recompute()
    assert "Invalid" not in sketch.State
    compare(changed)
    report["checks"].append("invalid direct property edit fails; restoring valid input recovers")

    path = output / f"gear-{args.teeth}t.FCStd"
    doc.saveAs(str(path))
    report["document"] = str(path)
    report["volume"] = pad.Shape.Volume
    App.closeDocument(doc.Name)
    (output / f"freecad-{args.teeth}t.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
