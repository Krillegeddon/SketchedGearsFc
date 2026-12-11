"""A native constrained polar pattern of one open, connected master tooth.

FreeCAD's GUI polar transform creates copies, not a persistent pattern feature.
Equal length and oriented angle constraints link each copied line to its master;
coincidence constraints anchor the copied chain to the preceding tooth.
Only the master tooth needs dimensional expressions.
"""

import math


def add_polar_pattern(sketch, master_ids, occurrences):
    import FreeCAD as App
    import Part
    import Sketcher

    master = [sketch.Geometry[i] for i in master_ids]
    geometry, constraints = [], []
    first_copy = sketch.GeometryCount
    previous = master_ids[-1]
    for occurrence in range(1, occurrences):
        angle = math.tau * occurrence / occurrences
        c, s = math.cos(angle), math.sin(angle)

        def rotate(point):
            return App.Vector(c*point.x-s*point.y, s*point.x+c*point.y, 0)

        for master_id, line in zip(master_ids, master):
            index = first_copy + len(geometry)
            geometry.append(Part.LineSegment(rotate(line.StartPoint), rotate(line.EndPoint)))
            constraints.extend([
                Sketcher.Constraint("Coincident", previous, 2, index, 1),
                Sketcher.Constraint("Equal", master_id, index),
                Sketcher.Constraint("Angle", master_id, index, angle),
            ])
            previous = index
    sketch.addGeometry(geometry, False)
    sketch.addConstraint(constraints)
    sketch.addProperty("App::PropertyInteger", "MasterGeometryCount", "Gear")
    sketch.MasterGeometryCount = len(master_ids)
    sketch.setEditorMode("MasterGeometryCount", 1)
    sketch.addProperty("App::PropertyInteger", "PatternOccurrences", "Gear")
    sketch.PatternOccurrences = occurrences
    sketch.setEditorMode("PatternOccurrences", 1)
