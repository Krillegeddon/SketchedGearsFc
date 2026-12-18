"""Timing Pulley tooth: three named points per half tooth, mirrored and patterned.

Matches the Timing Belt of belt_arc_geometry.py. Lengths are cm, angles radians.
No Autodesk imports. See docs/belt-implementation.md, "Timing Pulley".

The pulley's grooves are the belt's teeth, bent around the pulley. The belt's
backing midline keeps its length (pitch line), so a belt point at arc length x
along the midline and depth u below it lands at angle x/rp and radius rp - u on a
pulley with pitch radius rp = z*m/2. Seen along the midline the belt tooth spans
half a pitch at its root (x = +-p/4) and is p/4 - h*tan(flank angle) wide at its
tip when the belt is straight. A belt printed on a circle has a slightly
narrower tip, so the straight belt gives the widest groove floor any belt of
these inputs needs. The belt's straight flank, bent around the pulley, stays on
the groove side of the straight line between the mapped corners (checked in
tests/test_pulley_geometry.py), so the pulley uses straight flanks.

One tooth (the land between two grooves) points along +Y. Its left half:

    G --groove floor arc (centre O)--> B --flank line--> A --land arc (centre O)--> K

    G  middle of the groove, on the floor circle, at angle pi/z from +Y
    B  floor corner: radius rg, angle pi/z - (b + c)/rp from +Y
    A  land corner:  radius rl, angle pi/z - (p/4 + c)/rp = pi/(2z) - c/rp
    K  top of the land, on the centreline (not a dimensioned point)

with rl = rp - t/2 - c, rg = rl - h and b = p/4 - h*tan(flank angle). Clearance c
lowers land and floor radially and widens the groove by c per side along the pitch
line; it does not change the pitch diameter.
"""
import math
import re

from .geometry import Tooth
from .belt_geometry import MIN_TEETH, MAX_TEETH
from .belt_arc_geometry import DEFAULT_FLANK_ANGLE

PULLEY_INPUT_KEYS = ('teeth', 'clearance', 'module', 'thickness', 'tooth_height', 'flank_angle')
PULLEY_PROFILE = 'half-pitch-straight-groove-v1'
_UNITS = ('', 'mm', 'mm', 'mm', 'mm', 'deg')


def pulley_values(values):
    """Five legacy inputs get the belt's default flank angle."""
    values = tuple(values)
    if len(values) == len(PULLEY_INPUT_KEYS)-1:
        values += (DEFAULT_FLANK_ANGLE,)
    if len(values) != len(PULLEY_INPUT_KEYS):
        raise ValueError('Expected teeth, clearance, pitch module, belt thickness, tooth height and flank angle.')
    return values


def build_pulley(teeth, clearance, module, thickness, tooth_height,
                 flank_angle=DEFAULT_FLANK_ANGLE, prefix='TimingWheel01'):
    values = (teeth, clearance, module, thickness, tooth_height, flank_angle)
    if not all(math.isfinite(v) for v in values):
        raise ValueError('All timing pulley inputs must be finite numbers.')
    if int(teeth) != teeth or not MIN_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f'Number Of Teeth must be an integer from {MIN_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.')
    if min(module, thickness, tooth_height) <= 0:
        raise ValueError('Pitch, Belt Thickness and Tooth Height must be greater than zero.')
    if clearance < 0:
        raise ValueError('Clearance must be zero or greater.')
    if not 0 <= flank_angle < math.pi/2:
        raise ValueError('Flank Angle must be at least 0° and less than 90°.')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', prefix):
        raise ValueError('Invalid timing pulley name.')
    pitch = math.pi*module
    if pitch/4-tooth_height*math.tan(flank_angle) <= 1e-6:
        raise ValueError('Tooth Height and Flank Angle leave no belt tooth tip. Reduce either value, or increase Pitch.')
    if clearance >= pitch/4-1e-6:
        raise ValueError('Clearance leaves no material between pulley grooves. Use less than a quarter of the Pitch.')
    if module*teeth/2-thickness/2-clearance-tooth_height <= 1e-6:
        raise ValueError('The grooves reach the centre. Increase Number Of Teeth or reduce Belt Thickness, Tooth Height or Clearance.')

    g = Tooth(prefix)
    for key, unit, value in zip(PULLEY_INPUT_KEYS, _UNITS, values):
        source = str(int(value)) if not unit else f'{value:.17g} {"rad" if unit == "deg" else "cm"}'
        g.add(key, unit, source)
    z, c, m, t, h, phi = (g.name(k) for k in PULLEY_INPUT_KEYS)
    linear_pitch = g.add('linear_pitch', 'cm', f'PI*{m}')
    rp = g.add('rp', 'cm', f'{m}*{z}/2')
    g.add('pitch', 'cm', f'2*{rp}')
    land = g.add('land_radius', 'cm', f'{rp}-{t}/2-{c}')
    floor = g.add('groove_radius', 'cm', f'{land}-{h}')
    # Groove half-widths along the pitch line, at the land and at the floor.
    half_land = g.add('groove_half_land', 'cm', f'{linear_pitch}/4+{c}')
    half_floor = g.add('groove_half_floor', 'cm', f'{linear_pitch}/4-{h}*tan({phi})+{c}')
    middle = g.add('groove_angle', 'rad', f'180 deg/{z}')
    land_angle = g.add('land_angle', 'rad', f'{middle}-({half_land}/{rp})*(1 rad)')
    floor_angle = g.add('floor_angle', 'rad', f'{middle}-({half_floor}/{rp})*(1 rad)')

    def polar(key, radius, angle):
        g.left[key] = g.point(key+'_', f'{radius}*sin({angle})', f'{radius}*cos({angle})')

    polar('A', land, land_angle)
    polar('B', floor, floor_angle)
    polar('G', floor, middle)
    g.points = [g.left[key] for key in ('G', 'B', 'A')]
    return g


def build_pulley_from_inputs(values, prefix='TimingWheel01'):
    return build_pulley(*pulley_values(values), prefix=prefix)


def pulley_outline(g, samples=24):
    """Ideal one-tooth outline from G to G' in sketch coordinates (cm), centre at 0."""
    value = lambda key: g.values[g.name(key)]
    rl, rg = value('land_radius'), value('groove_radius')
    a_land, a_floor, a_mid = value('land_angle'), value('floor_angle'), value('groove_angle')
    left = []

    def arc(radius, start, end):
        for i in range(samples+1):
            a = start+(end-start)*i/samples
            left.append((radius*math.sin(a), radius*math.cos(a)))
    arc(rg, a_mid, a_floor)
    arc(rl, a_land, 0.0)
    outline = [(-x, y) for x, y in left]+[(x, y) for x, y in reversed(left)]
    result = [outline[0]]
    for p in outline[1:]:
        if math.dist(p, result[-1]) > 1e-12:
            result.append(p)
    return result


def pulley_area(g):
    """Exact area of the whole pulley contour (cm²): arcs as sectors, flanks as triangles."""
    value = lambda key: g.values[g.name(key)]
    z = value('teeth')
    rl, rg = value('land_radius'), value('groove_radius')
    a_land, a_floor, a_mid = value('land_angle'), value('floor_angle'), value('groove_angle')
    ax, ay = rl*math.sin(a_land), rl*math.cos(a_land)
    bx, by = rg*math.sin(a_floor), rg*math.cos(a_floor)
    triangle = abs(ax*by-ay*bx)/2
    return z*(rg*rg*(a_mid-a_floor)+rl*rl*a_land+2*triangle)
