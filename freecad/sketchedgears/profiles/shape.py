"""What SketchedGears for FreeCAD draws, on top of the frozen Fusion references.

`hermite_handles` adds the flank Bezier control points HS and HQ to a cogwheel
or internal gear tooth, `belt_half_tooth` the named points G, B, A of a timing
belt tooth. The area functions are the exact areas of the drawn contours; the
verification tools compare FreeCAD's measured faces with them.

Magnitude convention as in geometry.Tooth: g.left[key] holds (x, y) with the
left point at (-x, y) and its mirror image at (+x, y); the tooth points along +Y.
"""
import math

# Flank spline: one cubic B-spline segment (a Bezier curve) S, HS, HQ, Q. Hermite
# in the involute roll angle t gives the exact end tangents and handle lengths
# r_b*t*|dt|/3 (|dP/dt| = r_b*t). At the base circle t = 0, so the S handle keeps
# at least 2 % of the Q handle; the deviation from the involute stays below about
# 2 um per mm of module.
MIN_START_HANDLE = 0.02


def hermite_handles(g, inward):
    n = g.name
    rb, st, qt = n('rb'), n('S_t'), n('Q_t')
    dt = g.add('spline_dt', '', f'{st}-{qt}' if inward else f'{qt}-{st}')
    start = g.add('HS_length', 'cm', f'{rb}*max({st};{MIN_START_HANDLE!r}*{qt})*{dt}/3')
    end = g.add('HQ_length', 'cm', f'{rb}*{qt}*{dt}/3')
    (sx, sy), (qx, qy) = g.left['S'], g.left['Q']
    (dsx, dsy), (dqx, dqy) = g.handle_direction['S'], g.handle_direction['Q']
    # handle_direction is the unit tangent from S towards Q (magnitude convention).
    g.left['HS'] = g.point('HS_', f'{sx}+{start}*{dsx}', f'{sy}+{start}*{dsy}')
    g.left['HQ'] = g.point('HQ_', f'{qx}-{end}*{dqx}', f'{qy}-{end}*{dqy}')
    return g


def belt_half_tooth(g):
    """Belt tooth centred on +Y, as the pulley: G root middle, B root corner, A tip corner.

    The Fusion belt's sector is land (half), flank, tip arc, flank. Turned so the
    tooth tip arc is centred on +Y, the land middle G lies at half from +Y, the
    root corner B at half/2 and the tip corner A at half/2 - delta.
    """
    n = g.name
    root, tip, half, delta = (n(k) for k in ('root_radius', 'tip_radius', 'root_angle', 'flank_delta'))
    g.left = {}

    def polar(key, radius, angle):
        g.left[key] = g.point(key+'_', f'{radius}*sin({angle})', f'{radius}*cos({angle})')

    polar('G', root, half)
    polar('B', root, f'{half}/2')
    polar('A', tip, f'{half}/2-{delta}')
    return g


# --- exact areas: 1/2 of the integral of x dy - y dx along the drawn chain -----

def _line(p, q):
    return p[0]*q[1] - p[1]*q[0]


def _arc(centre, p, q):
    """Minor arc around `centre` from p to q (every drawn arc is under 180 deg)."""
    cx, cy = centre
    a0 = math.atan2(p[1]-cy, p[0]-cx)
    sweep = (math.atan2(q[1]-cy, q[0]-cx) - a0 + math.pi) % (2*math.pi) - math.pi
    r = math.hypot(p[0]-cx, p[1]-cy)
    a1 = a0 + sweep
    return r*r*sweep + r*(cx*(math.sin(a1)-math.sin(a0)) - cy*(math.cos(a1)-math.cos(a0)))


_GAUSS = ((-math.sqrt(3/5), 5/9), (0., 8/9), (math.sqrt(3/5), 5/9))  # exact to degree 5


def _bezier(p0, p1, p2, p3):
    def at(t):
        u = 1-t
        x = u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0]
        y = u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]
        dx = 3*(u*u*(p1[0]-p0[0]) + 2*u*t*(p2[0]-p1[0]) + t*t*(p3[0]-p2[0]))
        dy = 3*(u*u*(p1[1]-p0[1]) + 2*u*t*(p2[1]-p1[1]) + t*t*(p3[1]-p2[1]))
        return x*dy - y*dx
    return sum(w*at((s+1)/2)/2 for s, w in _GAUSS)


def _sides(g, keys):
    def left(k):
        x, y = g.xy(g.left[k])
        return (-x, y)

    def right(k):
        x, y = g.xy(g.left[k])
        return (x, y)
    return [(tuple(left(k) for k in keys), 1), (tuple(right(k) for k in keys), -1)]


def drawn_area(g, teeth):
    """Area (cm^2) enclosed by the drawn cogwheel or internal gear tooth chain:
    root arc X-R, fillet arc R-L, line L-S, flank S-HS-HQ-Q, tip arc Q-Q' and the
    mirror image back to X', repeated `teeth` times around the centre."""
    o = (0., 0.)
    total = 0.
    for (x, r, f, l, s, hs, hq, q), sign in _sides(g, ('X', 'R', 'F', 'L', 'S', 'HS', 'HQ', 'Q')):
        total += sign*(_arc(o, x, r) + _arc(f, r, l) + _line(l, s) + _bezier(s, hs, hq, q))
    (ql,), (qr,) = (keys for keys, _ in _sides(g, ('Q',)))
    total += _arc(o, ql, qr)
    return teeth*abs(total)/2


def trapezoid_area(g, teeth):
    """Area (cm^2) enclosed by a pulley or belt tooth chain G-B-A-A'-B'-G'."""
    o = (0., 0.)
    total = 0.
    for (gp, b, a), sign in _sides(g, ('G', 'B', 'A')):
        total += sign*(_arc(o, gp, b) + _line(b, a))
    (al,), (ar,) = (keys for keys, _ in _sides(g, ('A',)))
    total += _arc(o, al, ar)
    return teeth*abs(total)/2
