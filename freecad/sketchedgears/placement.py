"""Resolve finished-sketch selections and persist native placement expressions."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class CenterReference:
    sketch: object
    subelement: str
    geometry: int
    member: str

    @property
    def label(self):
        return f"{self.sketch.Label} · {self.subelement}"

    def coordinates(self):
        if self.sketch.Document.getObject(self.sketch.Name) is not self.sketch:
            raise ValueError("The selected reference sketch has been deleted.")
        if "Invalid" in self.sketch.State:
            raise ValueError("Fix the reference sketch before creating a gear.")
        members = "XYZ" if self.member == "" else [f"{self.member}.{axis}" for axis in "xyz"]
        return tuple(self.sketch.evalExpression(f"Geometry[{self.geometry}].{member}") for member in members)


def reference_from_selection(sketch, subelement):
    """Use actual finished-sketch topology, not Sketcher's edit-mode vertex IDs.

    A circle's topological seam vertex is not its centre. Standalone points and
    line endpoints are matched against the selected local position instead.
    """
    import Part
    objects = sketch.getSubObjectList(subelement)
    if any(obj.isDerivedFrom("App::Link") for obj in objects):
        raise ValueError("Choose the original sketch, not an App Link instance.")
    if objects and objects[-1] is not sketch:
        sketch = objects[-1]
        subelement = subelement.split(".")[-1]
    if not sketch.isDerivedFrom("Sketcher::SketchObject"):
        raise ValueError("Choose a point in a finished sketch, or a sketch circle's edge.")
    if "Invalid" in sketch.State:
        raise ValueError("The reference sketch needs to be repaired first.")
    name = subelement.split(".")[-1]
    if not re.fullmatch(r"(?:Vertex|Edge)[1-9][0-9]*", name):
        raise ValueError("Choose a sketch point or a circular sketch edge.")
    shape = sketch.getSubObject(subelement)
    if shape is None or shape.isNull():
        raise ValueError("The selected sketch element no longer exists.")
    inverse = sketch.Placement.inverse()
    candidates = []
    if name.startswith("Vertex") and shape.ShapeType == "Vertex":
        position = inverse.multVec(shape.Point)
        # Prefer an explicit sketch point over a coincident line endpoint.
        for i, geometry in enumerate(sketch.Geometry):
            if isinstance(geometry, Part.Point):
                point = sketch.getPoint(i, 1)
                if (position-point).Length < 1e-7:
                    candidates.append(CenterReference(sketch, subelement, i, ""))
        if not candidates:
            for i, geometry in enumerate(sketch.Geometry):
                if isinstance(geometry, Part.LineSegment):
                    for member in ("StartPoint", "EndPoint"):
                        if (position-getattr(geometry, member)).Length < 1e-7:
                            candidates.append(CenterReference(sketch, subelement, i, member))
            # Multiple coincident line endpoints refer to the same sketch vertex.
            candidates = candidates[:1]
    elif name.startswith("Edge") and shape.ShapeType == "Edge" and isinstance(shape.Curve, Part.Circle):
        position = inverse.multVec(shape.Curve.Location)
        for i, geometry in enumerate(sketch.Geometry):
            if (isinstance(geometry, Part.Circle) and (position-geometry.Location).Length < 1e-7
                    and abs(shape.Curve.Radius-geometry.Radius) < 1e-7):
                candidates.append(CenterReference(sketch, subelement, i, "Location"))
    if len(candidates) != 1:
        raise ValueError("Choose one standalone sketch point, line endpoint, or circular edge for its centre.")
    result = candidates[0]
    if abs(result.coordinates()[2]) > 1e-7:
        raise ValueError("The selected point must lie in its sketch plane.")
    return result


def attach_to_reference(gear, center):
    """Place the new sketch without moving its owning Body.

    Same-Body sketches share a coordinate system, so the source Placement is
    sufficient. A native tracing ShapeBinder converts a foreign source frame
    into the active Body's frame and tracks both sets of parent placements.
    """
    center.coordinates()
    source = center.sketch
    if source.Document is not gear.Document:
        raise ValueError("The centre point must belong to the same document.")
    body = gear.getParentGeoFeatureGroup()
    if body is None or body.TypeId != "PartDesign::Body":
        raise ValueError("The gear sketch must belong to a Body.")
    frame = source
    if source.getParentGeoFeatureGroup() is not body:
        frame = body.newObject("PartDesign::ShapeBinder", "GearReferencePlane")
        frame.Label = "Gear reference plane"
        frame.Support = [(source, [""])]
        frame.TraceSupport = True
        gear.Document.recompute()
        # Keep the new sketch at the end of the feature history.
        body.Group = [obj for obj in body.Group if obj is not gear] + [gear]
        if frame.ViewObject is not None:
            frame.Visibility = False
    gear.addProperty("App::PropertyLinkGlobal", "CenterFrame", "Gear placement")
    gear.CenterFrame = frame
    gear.setEditorMode("CenterFrame", 2)
    gear.addProperty("App::PropertyLinkGlobal", "CenterSketch", "Gear placement")
    gear.CenterSketch = source
    gear.setEditorMode("CenterSketch", 1)
    gear.addProperty("App::PropertyLinkSubGlobal", "CenterReference", "Gear placement")
    gear.CenterReference = (source, [center.subelement])
    gear.setEditorMode("CenterReference", 1)
    gear.addProperty("App::PropertyPlacement", "CenterOffset", "Gear placement")
    for lower, upper in zip("xy", "XY"):
        member = upper if center.member == "" else f"{center.member}.{lower}"
        gear.setExpression(f"CenterOffset.Base.{lower}", f"CenterSketch.Geometry[{center.geometry}].{member}")
    gear.setEditorMode("CenterOffset", 2)
    gear.setExpression("Placement", "CenterFrame.Placement * CenterOffset")
