"""A new gear sketch in an existing shaft Body, followed by a joining Pad."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    import os
    import sys
    import tempfile
    parser = argparse.ArgumentParser()
    parser.add_argument("--freecad-lib")
    parser.add_argument("--reopen", action="store_true")
    args = parser.parse_args()
    if args.freecad_lib:
        sys.path.insert(0,args.freecad_lib)
    if not args.reopen:
        sys.path.insert(0,str(ROOT))
    profile = tempfile.TemporaryDirectory(prefix="sketchedgears-body-join-")
    os.environ["FREECAD_USER_HOME"] = profile.name
    os.environ["FREECAD_USER_DATA"] = profile.name
    import FreeCAD as App
    import Part
    import Sketcher
    import json
    from pathlib import Path

    output = ROOT / "test-output"
    path = output / "shaft-gear.FCStd"
    report = {"checks": [], "reopen": args.reopen}
    if args.reopen:
        assert not any("sketchedgears" in name.lower() for name in sys.modules)
        doc = App.openDocument(str(path))
        source, gear, body = doc.ShaftSketch, doc.SketchedGear, doc.ShaftBody
        source.setDatum("CenterX",App.Units.Quantity("9 mm"))
        source.Placement.Base = App.Vector(0,0,12)
        doc.recompute()
    else:
        from freecad.sketchedgears.backend import create
        create_gear = lambda document, **options: create(document, "gear", **options)
        from freecad.sketchedgears.placement import reference_from_selection
        doc = App.newDocument("ShaftGear")
        assembly = doc.addObject("App::Part","Assembly")
        assembly.Placement = App.Placement(App.Vector(10,20,30),App.Rotation(App.Vector(1,1,1),20))
        body = doc.addObject("PartDesign::Body","ShaftBody")
        assembly.addObject(body)
        body.Placement = App.Placement(App.Vector(3,4,5),App.Rotation(App.Vector(1,0,0),35))
        body_before = body.Placement.toMatrix()
        source = body.newObject("Sketcher::SketchObject","ShaftSketch")
        source.Placement.Base = App.Vector(0,0,2)
        source.addGeometry(Part.Circle(App.Vector(5,-3,0),App.Vector(0,0,1),2))
        source.addGeometry(Part.Point(App.Vector(5,-3,0)))
        ids = source.addConstraint([
            Sketcher.Constraint("DistanceX",1,1,5),
            Sketcher.Constraint("DistanceY",1,1,-3),
            Sketcher.Constraint("Coincident",0,3,1,1),
            Sketcher.Constraint("Radius",0,2),
        ])
        source.renameConstraint(ids[0],"CenterX")
        source.renameConstraint(ids[1],"CenterY")
        doc.recompute()
        shaft = body.newObject("PartDesign::Pad","ShaftPad")
        shaft.Profile = source
        shaft.Length = 5
        doc.recompute()
        before = shaft.Shape.Volume
        vertex = next(f"Vertex{i+1}" for i,v in enumerate(source.Shape.Vertexes)
                      if (source.Placement.inverse().multVec(v.Point)-source.getPoint(1,1)).Length < 1e-7)
        center = reference_from_selection(source,vertex)
        gear = create_gear(doc,body=body,center=center)
        assert gear.getParentGeoFeatureGroup() is body
        assert body.Group[-1] is gear
        assert len([obj for obj in doc.Objects if obj.TypeId == "PartDesign::Body"]) == 1
        assert body.Placement.toMatrix() == body_before
        assert not body.ExpressionEngine
        report["checks"].append("new sketch appended to existing shaft Body; no extra Body and no Body placement changes")
        pad = body.newObject("PartDesign::Pad","GearPad")
        pad.Profile = gear
        pad.Length = 3
        doc.recompute()
        assert pad.BaseFeature is shaft
        assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
        assert pad.Shape.Volume > before
        assert abs(pad.Shape.common(shaft.Shape).Volume-before) < 1e-7
        report["checks"].append("ordinary Pad joins gear to shaft as one solid and preserves the entire shaft")
        source.setDatum("CenterX",App.Units.Quantity("6 mm"))
        source.setDatum("CenterY",App.Units.Quantity("-2 mm"))
        source.Placement = App.Placement(App.Vector(0,0,9),App.Rotation(App.Vector(0,0,1),17))
        body.Placement = App.Placement(App.Vector(8,-5,2),App.Rotation(App.Vector(1,2,3),23))
        assembly.Placement.Base = App.Vector(-4,7,10)
        doc.recompute(None,True,True)
        report["checks"].append("point, sketch plane, Body and parent Part moves remain cycle-free with a valid joined solid")
        doc.saveAs(str(path))
    expected = source.Placement.multVec(source.getPoint(1,1))
    assert (gear.Placement.Base-expected).Length < 1e-7
    assert (gear.Placement.Rotation.multVec(App.Vector(0,0,1))-
            source.Placement.Rotation.multVec(App.Vector(0,0,1))).Length < 1e-7
    assert doc.GearPad.Shape.isValid() and len(doc.GearPad.Shape.Solids) == 1
    assert all("Invalid" not in obj.State and not hasattr(obj,"Proxy") for obj in doc.Objects)
    if args.reopen:
        assert not any("sketchedgears" in name.lower() for name in sys.modules)
        report["checks"].append("same-Body point and plane references and joined Pad recompute after reopen without addon")
    report["success"] = True
    (output / ("body-join-reopen.json" if args.reopen else "body-join.json")).write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2),flush=True)
    App.closeDocument(doc.Name)


if __name__ == "__main__":
    main()
