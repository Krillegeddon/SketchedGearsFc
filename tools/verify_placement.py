"""Native point/plane-following checks, including a separate addon-free reopen."""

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
        sys.path.insert(0, args.freecad_lib)
    isolated = tempfile.TemporaryDirectory(prefix="sketchedgears-placement-")
    os.environ["FREECAD_USER_HOME"] = isolated.name
    os.environ["FREECAD_USER_DATA"] = isolated.name
    if not args.reopen:
        sys.path.insert(0, str(ROOT))
    import FreeCAD as App
    import Part
    import Sketcher
    import json
    from pathlib import Path

    output = ROOT / "test-output"
    output.mkdir(exist_ok=True)
    path = output / "point-placement.FCStd"
    report = {"checks": [], "reopen": args.reopen}
    if args.reopen:
        assert not any("sketchedgears" in name.lower() for name in sys.modules)
        doc = App.openDocument(str(path))
        source = doc.getObject("ReferenceSketch")
        gear = doc.getObject("SketchedGear")
        source.setDatum("CenterX", App.Units.Quantity("-11 mm"))
        source.setDatum("CenterY", App.Units.Quantity("4 mm"))
        source.AttachmentOffset.Base = App.Vector(8, 9, 10)
        doc.recompute()
        report["checks"].append("saved point and plane references recompute without addon imports")
    else:
        sys.path.insert(0, str(ROOT))
        from freecad.sketchedgears.backend import create
        create_gear = lambda document, **options: create(document, "gear", **options)
        from freecad.sketchedgears.placement import reference_from_selection
        assert Path(sys.modules[create.__module__].__file__).resolve().is_relative_to(ROOT)
        doc = App.newDocument("PlacementVerification")
        assembly = doc.addObject("App::Part", "Assembly")
        assembly.Placement = App.Placement(App.Vector(20, 30, 40), App.Rotation(App.Vector(1, 1, 0), 17))
        plate = doc.addObject("PartDesign::Body", "PlateBody")
        assembly.addObject(plate)
        plate.Placement = App.Placement(App.Vector(5, 6, 7), App.Rotation(App.Vector(0, 0, 1), 23))
        source = plate.newObject("Sketcher::SketchObject", "ReferenceSketch")
        source.AttachmentSupport = (doc.getObject("YZ_Plane"), [""])
        source.MapMode = "FlatFace"
        source.AttachmentOffset = App.Placement(App.Vector(2, 3, 4), App.Rotation(App.Vector(0, 0, 1), 11))
        vertices = [App.Vector(-30,-15,0), App.Vector(30,-15,0), App.Vector(30,15,0), App.Vector(-30,15,0)]
        source.addGeometry([Part.LineSegment(p, vertices[(i+1) % 4]) for i,p in enumerate(vertices)])
        for i in range(4):
            source.addConstraint(Sketcher.Constraint("Block", i))
        source.addGeometry(Part.Circle(App.Vector(-15,0,0), App.Vector(0,0,1), 3))
        source.addGeometry(Part.Point(App.Vector(-15,0,0)))
        ids = source.addConstraint([
            Sketcher.Constraint("DistanceX", 5, 1, -15),
            Sketcher.Constraint("DistanceY", 5, 1, 0),
            Sketcher.Constraint("Coincident", 4, 3, 5, 1),
            Sketcher.Constraint("Radius", 4, 3),
        ])
        source.renameConstraint(ids[0], "CenterX")
        source.renameConstraint(ids[1], "CenterY")
        doc.recompute()
        pad = plate.newObject("PartDesign::Pad", "PlatePad")
        pad.Profile = source
        pad.Length = 5
        doc.recompute()
        assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
        source_volume = pad.Shape.Volume
        point = source.getPoint(5,1)
        vertex = next(f"Vertex{i+1}" for i,v in enumerate(source.Shape.Vertexes)
                      if (source.Placement.inverse().multVec(v.Point)-point).Length < 1e-7)
        center = reference_from_selection(source, vertex)
        assert center.geometry == 5
        target_assembly = doc.addObject("App::Part", "TargetAssembly")
        target_assembly.Placement = App.Placement(App.Vector(-2,3,7),App.Rotation(App.Vector(0,1,1),19))
        body = doc.addObject("PartDesign::Body", "GearBody")
        target_assembly.addObject(body)
        gear = create_gear(doc, body=body, center=center)
        gear_pad = body.newObject("PartDesign::Pad", "GearPad")
        gear_pad.Profile = gear
        gear_pad.Length = 7
        doc.recompute()
        assert pad.Shape.Volume == source_volume
        assert gear_pad.Shape.isValid() and len(gear_pad.Shape.Solids) == 1
        assert gear.getParentGeoFeatureGroup() is not source.getParentGeoFeatureGroup()
        report["checks"].append("point in an attached YZ sketch inside rotated Body/Part creates a separate Pad-ready gear")

        def verify_frame():
            expected = assembly.Placement.multiply(plate.Placement).multiply(source.Placement)
            actual = target_assembly.Placement.multiply(body.Placement).multiply(gear.Placement)
            assert (expected.multVec(source.getPoint(5,1))-actual.Base).Length < 1e-7
            assert (expected.Rotation.multVec(App.Vector(0,0,1))-
                    actual.Rotation.multVec(App.Vector(0,0,1))).Length < 1e-7
            assert all("Invalid" not in obj.State for obj in doc.Objects)

        verify_frame()
        body.Placement = App.Placement(App.Vector(-8,9,13), App.Rotation(App.Vector(1,2,0), 27))
        target_assembly.Placement = App.Placement(App.Vector(12,-5,9),App.Rotation(App.Vector(1,1,1),33))
        doc.recompute()
        verify_frame()
        report["checks"].append("target Body moves recompute inverse placement without a dependency cycle")
        source.setDatum("CenterX", App.Units.Quantity("-12 mm"))
        source.setDatum("CenterY", App.Units.Quantity("7 mm"))
        doc.recompute()
        verify_frame()
        source.AttachmentOffset = App.Placement(App.Vector(3,4,5), App.Rotation(App.Vector(0,0,1), 37))
        plate.Placement = App.Placement(App.Vector(10,-5,13), App.Rotation(App.Vector(1,2,3), 29))
        assembly.Placement = App.Placement(App.Vector(-7,8,2), App.Rotation(App.Vector(0,1,0), 31))
        doc.recompute()
        verify_frame()
        report["checks"].append("moving the point, source attachment, Body and parent Part preserves centre and plane")
        circle_edge = next(f"Edge{i+1}" for i,e in enumerate(source.Shape.Edges) if isinstance(e.Curve,Part.Circle))
        circle = reference_from_selection(source, circle_edge)
        assert circle.geometry == 4 and circle.member == "Location"
        assert (App.Vector(*circle.coordinates())-source.getPoint(5,1)).Length < 1e-7
        # A topological circle seam vertex must never be treated as its centre.
        seam = next(f"Vertex{i+1}" for i,v in enumerate(source.Shape.Vertexes)
                    if abs((source.Placement.inverse().multVec(v.Point)-source.getPoint(5,1)).Length-3) < 1e-7)
        try:
            reference_from_selection(source, seam)
        except ValueError:
            pass
        else:
            raise AssertionError("Circle seam was accepted as a centre point")
        report["checks"].append("circle edge resolves its centre; circle seam is rejected")
        # Exercise the actual coordinate-expression paths for the other two
        # supported inputs, not merely their selection resolvers.
        extra = App.newDocument("OtherCenterReferences")
        other = extra.addObject("Sketcher::SketchObject", "SourceSketch")
        other.Placement = App.Placement(App.Vector(3,4,5), App.Rotation(App.Vector(1,1,1), 35))
        other.addGeometry(Part.Circle(App.Vector(8,9,0), App.Vector(0,0,1), 2))
        other.addGeometry(Part.LineSegment(App.Vector(20,0,0), App.Vector(25,4,0)))
        extra.recompute()
        circle_ref = reference_from_selection(other, "Edge1")
        circle_body = extra.addObject("PartDesign::Body", "CircleBody")
        circle_gear = create_gear(extra, body=circle_body, center=circle_ref)
        endpoint = next(f"Vertex{i+1}" for i,v in enumerate(other.Shape.Vertexes)
                        if (other.Placement.inverse().multVec(v.Point)-other.getPoint(1,2)).Length < 1e-7)
        line_ref = reference_from_selection(other, endpoint)
        assert line_ref.member == "EndPoint"
        line_body = extra.addObject("PartDesign::Body", "EndpointBody")
        line_gear = create_gear(extra, body=line_body, center=line_ref)
        other.moveGeometry(0, 3, App.Vector(10,11,0), False)
        other.moveGeometry(1, 2, App.Vector(27,6,0), False)
        extra.recompute()
        for placed, container, point in ((circle_gear,circle_body,other.getPoint(0,3)),
                                         (line_gear,line_body,other.getPoint(1,2))):
            actual_center = container.Placement.multiply(placed.Placement).Base
            assert (actual_center-other.Placement.multVec(point)).Length < 1e-7
        assert all("Invalid" not in obj.State for obj in extra.Objects)
        App.closeDocument(extra.Name)
        report["checks"].append("circle-centre and line-endpoint gears follow subsequent geometry moves")
        doc.saveAs(str(path))
    assembly, plate = doc.getObject("Assembly"), doc.getObject("PlateBody")
    body = doc.getObject("GearBody")
    expected = assembly.Placement.multiply(plate.Placement).multiply(source.Placement)
    actual = doc.getObject("TargetAssembly").Placement.multiply(body.Placement).multiply(gear.Placement)
    assert (expected.multVec(source.getPoint(5,1))-actual.Base).Length < 1e-7
    assert (expected.Rotation.multVec(App.Vector(0,0,1))-actual.Rotation.multVec(App.Vector(0,0,1))).Length < 1e-7
    assert all("Invalid" not in obj.State and not hasattr(obj,"Proxy") for obj in doc.Objects)
    if args.reopen:
        assert not any("sketchedgears" in name.lower() for name in sys.modules)
    report["success"] = True
    (output / ("placement-reopen.json" if args.reopen else "placement.json")).write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2),flush=True)
    App.closeDocument(doc.Name)


if __name__ == "__main__":
    main()
