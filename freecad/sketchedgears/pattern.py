"""Native sketch construction: a small master sketch and the patterned profile.

FreeCAD's sketch solver diagnoses the whole sketch on every change, and each
driving expression in a sketch triggers that diagnosis. So all expressions live
in a small hidden master sketch: one half tooth of named points, dimensioned to
the centre (left half), the right half symmetric about the vertical axis.

The profile sketch takes those points as external geometry. Tooth j is the
mirror image of the master tooth about a construction line through the centre
at 90° + j·180°/z (tooth 0 about the vertical axis): a symmetric tooth mirrored
there is the tooth rotated by j·360°/z. Every tooth refers only to fixed external
points and its own mirror line, never to another tooth, so there is no chain of
dependencies and the profile has no expressions at all.

Each curve gets exactly as many equations as it has degrees of freedom, none
with two nearby solutions:
- an arc centred on the gear centre: both ends symmetric to master points, and
  its centre on the sketch axis most transverse to the arc's chord;
- a line: both ends symmetric, or one end joined to the previous curve;
- a root fillet: its start joined to the root arc, its end tangent to line LS
  at L (a unique circle; no free centre);
- a flank: one cubic B-spline (a Bezier segment) S, HS, HQ, Q, its inner
  control points symmetric, its ends joined to line and tip arc.
A point lying on its own mirror line is joined to the master point instead.

The rack is a linear pattern: the first tooth's lines end on the master points,
every later line is Equal and parallel (Angle 0) to its first-tooth line and
starts where the previous line ends.
"""

import math

MASTER_LINK = "Parameters"
H_AXIS, V_AXIS, ROOT = -1, -2, -1


def _expression_ref(name):
    return f"{MASTER_LINK}.{name}"


def build_master(sketch, profile):
    """Fill the master sketch; return {key: geometry index}."""
    import FreeCAD as App
    import Part
    import Sketcher
    V = App.Vector
    kind = profile.kind
    valid = _expression_ref("SG_valid")
    index, constraints, expressions = {}, [], []

    def dimension(kind_, geo, value, node, sign=""):
        constraints.append(Sketcher.Constraint(kind_, ROOT, 1, geo, 1, value))
        expressions.append((len(constraints)-1, f"{sign}{_expression_ref(node)} / {valid}"))

    points = profile.master_points()
    keys = list(kind.keys)
    for key in keys:
        index[key] = sketch.addGeometry(Part.Point(V(*points[key], 0)))
        if kind.rotational:
            index[key+"'"] = sketch.addGeometry(Part.Point(V(*points[key+"'"], 0)))
    for key in keys:
        x, y = profile.left_nodes(key)
        x_value, y_value = points[key]
        dimension("DistanceX", index[key], x_value, x, "-" if kind.rotational else "")
        dimension("DistanceY", index[key], y_value, y)
        if kind.rotational:
            constraints.append(Sketcher.Constraint("Symmetric", index[key], 1, index[key+"'"], 1, V_AXIS))
    if kind.rotational:
        # Mirror lines end on this circle through the first point.
        first = points[keys[0]]
        index["circle"] = sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), math.hypot(*first)))
        constraints += [Sketcher.Constraint("Coincident", index["circle"], 3, ROOT, 1),
                        Sketcher.Constraint("PointOnObject", index[keys[0]], 1, index["circle"])]
    if kind.outer:
        radius = 10*profile.value(kind.outer)
        index["OUT"] = sketch.addGeometry(Part.Point(V(0, radius, 0)))
        constraints.append(Sketcher.Constraint("PointOnObject", index["OUT"], 1, V_AXIS))
        dimension("DistanceY", index["OUT"], radius, profile.node(kind.outer))
    base = sketch.ConstraintCount
    sketch.addConstraint(constraints)
    for offset, expression in expressions:
        sketch.setExpression(f"Constraints[{base+offset}]", expression)
    return index


def external_names(master, index):
    """Shape element names of the master's points and circle, by geometry."""
    names = {}
    shape = master.Shape
    for key, geo in index.items():
        if key == "circle":
            edges = [i for i, e in enumerate(shape.Edges, 1) if hasattr(e.Curve, "Radius")]
            if len(edges) != 1:
                raise RuntimeError("The master sketch's circle is missing.")
            names[key] = f"Edge{edges[0]}"
            continue
        p = master.getPoint(geo, 1)
        p = master.Placement.multVec(p)
        hits = [i for i, v in enumerate(shape.Vertexes, 1) if (v.Point-p).Length < 1e-7]
        if len(hits) != 1:
            raise RuntimeError(f"Could not identify master point {key}.")
        names[key] = f"Vertex{hits[0]}"
    return names


# --- profile ------------------------------------------------------------------

def _mirror(p, angle):
    c, s = math.cos(2*angle), math.sin(2*angle)
    return (c*p[0]+s*p[1], s*p[0]-c*p[1])


def _axis_across(direction):
    """The sketch axis most transverse to a radial direction (radians)."""
    return H_AXIS if abs(math.cos(direction)) < math.sqrt(.5) else V_AXIS


class _Builder:
    def __init__(self, sketch, externals):
        self.sketch = sketch
        self.ext = externals          # key -> external geometry id
        self.geometry, self.constraints, self.construction = [], [], []

    def add(self, geometry, construction=False):
        index = self.sketch.GeometryCount + len(self.geometry)
        self.geometry.append(geometry)
        if construction:
            self.construction.append(index)
        return index

    def c(self, *args):
        import Sketcher
        self.constraints.append(Sketcher.Constraint(*args))

    def flush(self):
        self.sketch.addGeometry(self.geometry, False)
        for index in self.construction:
            self.sketch.setConstruction(index, True)
        self.sketch.addConstraint(self.constraints)
        self.geometry, self.constraints, self.construction = [], [], []


def _vector(p):
    import FreeCAD as App
    return App.Vector(p[0], p[1], 0)


def _arc(centre, a, b):
    """Counter-clockwise arc from a to b."""
    import FreeCAD as App
    import Part
    r = math.dist(centre, a)
    a0 = math.atan2(a[1]-centre[1], a[0]-centre[0])
    a1 = math.atan2(b[1]-centre[1], b[0]-centre[0])
    while a1 <= a0:
        a1 += 2*math.pi
    return Part.ArcOfCircle(Part.Circle(_vector(centre), App.Vector(0, 0, 1), r), a0, a1)


def _ccw(centre, a, b):
    """True if the short way from a to b around centre is counter-clockwise."""
    return math.remainder(math.atan2(b[1]-centre[1], b[0]-centre[0])
                          - math.atan2(a[1]-centre[1], a[0]-centre[0]), 2*math.pi) > 0


class _Tooth:
    """One rotational tooth: the master's mirror image about line `mirror`."""

    def __init__(self, builder, master, angle, mirror):
        self.b, self.master, self.mirror = builder, master, mirror
        self.p = {k: _mirror(v, angle) for k, v in master.items()}

    def pin(self, key, geo, pos):
        """Point `pos` of `geo` is the image of master point `key`."""
        p, q = self.p[key], self.master[key]
        if math.dist(p, q) <= 1e-9*max(1.0, math.hypot(*q)):
            self.b.c("Coincident", self.b.ext[key], 1, geo, pos)
        else:
            self.b.c("Symmetric", self.b.ext[key], 1, geo, pos, self.mirror)

    def arc_o(self, a, b, pin_a=True, pin_b=True):
        """Arc centred on the origin between images of a and b; returns (geo, pos_a, pos_b)."""
        pa, pb = self.p[a], self.p[b]
        forward = _ccw((0, 0), pa, pb)
        geo = self.b.add(_arc((0, 0), pa, pb) if forward else _arc((0, 0), pb, pa))
        pos_a, pos_b = (1, 2) if forward else (2, 1)
        if pin_a:
            self.pin(a, geo, pos_a)
        if pin_b:
            self.pin(b, geo, pos_b)
        middle = math.atan2(pa[1]+pb[1], pa[0]+pb[0])
        self.b.c("PointOnObject", geo, 3, _axis_across(middle))
        return geo, pos_a, pos_b


def _gear_tooth(t):
    b, p = t.b, t.p
    flank_end = {}
    for side in ("", "'"):
        x, r, f, l, s = (k+side for k in ("X", "R", "F", "L", "S"))
        root, _, root_r = t.arc_o(x, r)
        forward = _ccw(p[f], p[r], p[l])
        fillet = b.add(_arc(p[f], p[r], p[l]) if forward else _arc(p[f], p[l], p[r]))
        fillet_r, fillet_l = (1, 2) if forward else (2, 1)
        b.c("Coincident", root, root_r, fillet, fillet_r)
        line = b.add(_line(p[l], p[s]))
        t.pin(l, line, 1)
        t.pin(s, line, 2)
        b.c("Tangent", fillet, fillet_l, line, 1)
        spline = _spline(b, t, [k+side for k in ("S", "HS", "HQ", "Q")], pinned=(1, 2))
        b.c("Coincident", line, 2, spline, 1)
        flank_end[side] = spline
    tip, pos_q, pos_q2 = t.arc_o("Q", "Q'")
    b.c("Coincident", tip, pos_q, flank_end[""], 2)
    b.c("Coincident", tip, pos_q2, flank_end["'"], 2)


def _trapezoid_tooth(t):
    b = t.b
    lines = {}
    for side in ("", "'"):
        g, bb, a = (k+side for k in ("G", "B", "A"))
        floor, _, pos_b = t.arc_o(g, bb)
        line = b.add(_line(t.p[bb], t.p[a]))
        b.c("Coincident", floor, pos_b, line, 1)
        t.pin(a, line, 2)
        lines[side] = line
    tip, pos_a, pos_a2 = t.arc_o("A", "A'", pin_a=False, pin_b=False)
    b.c("Coincident", tip, pos_a, lines[""], 2)
    b.c("Coincident", tip, pos_a2, lines["'"], 2)


def _line(a, b):
    import Part
    return Part.LineSegment(_vector(a), _vector(b))


def _spline(b, t, keys, pinned):
    """Cubic B-spline through the images of keys; poles in `pinned` are symmetric."""
    import FreeCAD as App
    import Part
    curve = Part.BSplineCurve()
    curve.buildFromPolesMultsKnots([_vector(t.p[k]) for k in keys], [4, 4], [0, 1], False, 3)
    spline = b.add(curve)
    first = None
    for n, key in enumerate(keys):
        circle = b.add(Part.Circle(_vector(t.p[key]), App.Vector(0, 0, 1), 1.0), construction=True)
        b.c("InternalAlignment:Sketcher_BSplineControlPoint", circle, 3, spline, n)
        if first is None:
            b.c("Weight", circle, 1.0)
            first = circle
        else:
            b.c("Equal", first, circle)
        if n in pinned:
            t.pin(key, circle, 3)
    return spline


def build_rotational(sketch, profile, externals):
    """All teeth of a cogwheel, internal gear, pulley or belt, plus an outer circle."""
    import FreeCAD as App
    import Part
    kind, z = profile.kind, profile.teeth
    master = profile.master_points()
    builder = _Builder(sketch, externals)
    radius = math.hypot(*master[kind.keys[0]])
    draw = _gear_tooth if kind.key in ("gear", "internal") else _trapezoid_tooth
    for j in range(z):
        angle = math.pi/2 + math.pi*j/z
        if j == 0:
            mirror = V_AXIS
        else:
            direction = math.remainder(angle, 2*math.pi)
            mirror = builder.add(_line((0, 0), (radius*math.cos(direction), radius*math.sin(direction))),
                                 construction=True)
            builder.c("Coincident", mirror, 1, ROOT, 1)
            builder.c("Angle", mirror, direction)
            builder.c("PointOnObject", mirror, 2, externals["circle"])
        draw(_Tooth(builder, master, angle, mirror))
        if j % 8 == 7:
            builder.flush()
    if kind.outer:
        r = 10*profile.value(kind.outer)
        circle = builder.add(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), r))
        builder.c("Coincident", circle, 3, ROOT, 1)
        builder.c("PointOnObject", externals["OUT"], 1, circle)
    builder.flush()


RACK_CHAIN = ("corner", "pitch_start", "top_left", "top_right", "pitch_end", "right_root", "period_end")


def build_rack(sketch, profile, externals):
    import Sketcher  # noqa: F401  (Constraint construction in _Builder)
    points = profile.master_points()
    pitch = 10*profile.value("linear_pitch")
    builder = _Builder(sketch, externals)
    first = []
    for a, b in zip(RACK_CHAIN, RACK_CHAIN[1:]):
        line = builder.add(_line(points[a], points[b]))
        builder.c("Coincident", externals[a], 1, line, 1)
        builder.c("Coincident", externals[b], 1, line, 2)
        first.append(line)
    previous = first[-1]
    for k in range(1, profile.teeth):
        for master_line, (a, b) in zip(first, zip(RACK_CHAIN, RACK_CHAIN[1:])):
            shift = lambda p: (p[0]+k*pitch, p[1])
            line = builder.add(_line(shift(points[a]), shift(points[b])))
            builder.c("Coincident", previous, 2, line, 1)
            builder.c("Equal", master_line, line)
            builder.c("Angle", master_line, line, 0.0)
            previous = line
        if k % 16 == 15:
            builder.flush()
    end = (points["period_end"][0]+(profile.teeth-1)*pitch, points["period_end"][1])
    back = points["back_left"]
    corner = (end[0], back[1])
    right = builder.add(_line(end, corner))
    builder.c("Coincident", previous, 2, right, 1)
    builder.c("Vertical", right)
    bottom = builder.add(_line(back, corner))
    builder.c("Coincident", externals["back_left"], 1, bottom, 1)
    builder.c("Horizontal", bottom)
    builder.c("Coincident", bottom, 2, right, 2)
    left = builder.add(_line(points["corner"], back))
    builder.c("Coincident", externals["corner"], 1, left, 1)
    builder.c("Coincident", externals["back_left"], 1, left, 2)
    builder.flush()


def build_profile(sketch, profile, externals):
    if profile.kind.rotational:
        build_rotational(sketch, profile, externals)
    else:
        build_rack(sketch, profile, externals)
