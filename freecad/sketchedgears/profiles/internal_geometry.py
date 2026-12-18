"""Internal (ring) gear tooth: the cogwheel's construction, turned inside out.

Lengths are cm and angles radians. No Autodesk imports. Same point names, curves
and sketch builder as the cogwheel (geometry.build_tooth, fusion_backend
._ToothBuilder): one tooth along +Y, here pointing towards the centre.

    X --root arc (centre O)--> R --fillet arc (centre F)--> L --line--> S
      --fitted spline S, P1..P7, Q--> Q --tip arc (centre O)--> Q'

Radii (metric, unshifted): tip ra = rp - m (inside), root rf = rp + 1.2m +
0.0508 mm (outside, the cogwheel's dedendum, so a pinion's tip clearance in the
ring equals the cogwheel pair's). The flank is the involute from ra up to
rS = rp + m, the highest radius a standard pinion's tip reaches at nominal
centre distance. Above rS the tangent line LS and the fillet arc reach the root.

Left flank polar angle from +Y: phi(r) = theta0 + inv(alpha_r), with
theta0 = pi/(2z) - b/(2d) - inv(alpha): the tooth widens outwards (opposite to
the cogwheel). Outward tangent direction: psi(r) = theta0 + tan(alpha_r).
Backlash is the TOTAL backlash of the pair; this gear is thinned by b/2.
The tip must lie outside the base circle: z > 2/(1 - cos(alpha)).
"""
import math
import re

from .geometry import (Tooth, DEFAULT_PRESSURE_ANGLE, MAX_TEETH, DEDENDUM_FACTOR, DEDENDUM_EXTRA,
                       FIT_POINTS, SPLINE_SEGMENTS, FILLET_MARGIN, LINE_MARGIN, HANDLE_RATIO,
                       HANDLE_ENDS, _unitless)

INTERNAL_INPUT_KEYS = ('teeth', 'module', 'fillet', 'pressure_angle', 'backlash', 'back_thickness')
INTERNAL_PROFILE = 'internal-involute-fitted-spline-v1'
MIN_INTERNAL_TEETH = 8


def minimum_teeth(pressure_angle):
    """Fewest teeth with the internal tip outside the base circle."""
    return math.floor(2/(1-math.cos(pressure_angle)))+1


def _fillet(teeth, module, fillet, pressure_angle, backlash):
    """Plain-float copy of the generated fillet graph: (line length, angle of R) or None."""
    rp = module*teeth/2
    rb = rp*math.cos(pressure_angle)
    rf = rp+DEDENDUM_FACTOR*module+DEDENDUM_EXTRA
    theta0 = math.pi/(2*teeth)-backlash/(4*rp)-(math.tan(pressure_angle)-pressure_angle)
    r_start = rp+module
    pressure = math.acos(rb/r_start)
    psi = theta0+math.tan(pressure)
    angle = psi-pressure
    sx, sy = r_start*math.sin(angle), r_start*math.cos(angle)
    sn = sx*math.cos(psi)-sy*math.sin(psi)
    sd = sx*math.sin(psi)+sy*math.cos(psi)
    c = sn+fillet
    u2 = (rf-fillet)**2-c*c
    if fillet >= rf or u2 <= 0:
        return None
    u = math.sqrt(u2)
    fx, fy = c*math.cos(psi)+u*math.sin(psi), u*math.cos(psi)-c*math.sin(psi)
    return u-sd, math.atan2(fx, fy)


def internal_fillet_fits(teeth, module, fillet, pressure_angle, backlash):
    result = _fillet(teeth, module, fillet, pressure_angle, backlash)
    return bool(result) and result[0] >= LINE_MARGIN*module/2 and result[1] <= FILLET_MARGIN*math.pi/teeth


def internal_fillet_limit(teeth, module, pressure_angle, backlash):
    """Largest root fillet radius (cm) that fits, found by bisection."""
    low, high = 0.0, module
    if not internal_fillet_fits(teeth, module, high*1e-9, pressure_angle, backlash):
        return 0.0
    for _ in range(60):
        middle = (low+high)/2
        if internal_fillet_fits(teeth, module, middle, pressure_angle, backlash):
            low = middle
        else:
            high = middle
    return low


def build_internal_gear(teeth, module, root_fillet, pressure_angle=DEFAULT_PRESSURE_ANGLE,
                        backlash=0, back_thickness=.2, prefix='Ring01'):
    values = (teeth, module, root_fillet, pressure_angle, backlash, back_thickness)
    if not all(math.isfinite(v) for v in values):
        raise ValueError('All internal gear inputs must be finite numbers.')
    if int(teeth) != teeth or not MIN_INTERNAL_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f'Number Of Teeth must be an integer from {MIN_INTERNAL_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.')
    if min(module, root_fillet, back_thickness) <= 0:
        raise ValueError('Module, Root Fillet Radius and Back Thickness must be greater than zero.')
    if not 0 < pressure_angle < math.pi/4:
        raise ValueError('Pressure Angle must be greater than 0° and less than 45°.')
    if backlash < 0:
        raise ValueError('Backlash must be zero or greater.')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', prefix):
        raise ValueError('Invalid internal gear name.')
    if teeth < minimum_teeth(pressure_angle):
        raise ValueError(f'The internal tooth tip must be outside its base circle. Use at least '
                         f'{minimum_teeth(pressure_angle)} teeth at this Pressure Angle, or increase Pressure Angle.')

    g = Tooth(prefix)
    g.involute_sign = 1  # phi(r) = theta0 + inv(alpha_r); see geometry.tooth_outline
    for key, unit, value in zip(INTERNAL_INPUT_KEYS, ('', 'mm', 'mm', 'deg', 'mm', 'mm'), values):
        suffix = 'rad' if key == 'pressure_angle' else ('' if key == 'teeth' else 'cm')
        g.add(key, unit, f'{value:.17g} {suffix}'.strip())
    z, m, f, alpha, b, wall = (g.name(k) for k in INTERNAL_INPUT_KEYS)
    d = g.add('pitch', 'cm', f'{m}*{z}')
    rp = g.add('rp', 'cm', f'{d}/2')
    rb = g.add('rb', 'cm', f'{rp}*cos({alpha})')
    ra = g.add('ra', 'cm', f'{rp}-{m}')
    rf = g.add('rf', 'cm', f'{rp}+{DEDENDUM_FACTOR!r}*{m}+{DEDENDUM_EXTRA!r} cm')
    g.add('outer_radius', 'cm', f'{rf}+{wall}')
    inv_alpha = g.add('inv_alpha', '', f'tan({alpha}) - {alpha}/(1 rad)')
    # Half-tooth angle at the base circle; b/(2d) thins this gear by b/2.
    theta0 = g.add('theta0', '', f'PI/(2*{z}) - {b}/(2*{d}) - {inv_alpha}')
    r_start = g.add('rS', 'cm', f'{rp}+{m}')

    def involute(key, radius):
        """Polar angle phi(r) and outward tangent direction psi(r), from +Y towards the left."""
        t = g.add(key+'_t', '', f'sqrt(max(0;({radius}/{rb})*({radius}/{rb})-1))')
        psi = g.add(key+'_psi', 'rad', f'({theta0}+{t})*(1 rad)')
        return g.add(key+'_a', 'rad', f'{psi}-acos({rb}/{radius})'), psi

    def polar(key, radius, angle):
        g.left[key] = g.point(key+'_', f'{radius}*sin({angle})', f'{radius}*cos({angle})')
        return g.left[key]

    start_angle, _ = involute('S', r_start)
    sx, sy = polar('S', r_start, start_angle)
    limit = internal_fillet_limit(teeth, module, pressure_angle, backlash)
    g.values[g.name('fillet_limit')] = limit
    if not internal_fillet_fits(teeth, module, root_fillet, pressure_angle, backlash):
        raise ValueError(f'Root Fillet Radius is too large. Use less than {limit*10:.4g} mm for these dimensions.')

    # Later nodes read rS and psi(rS) back from S's own coordinate dimensions.
    r_start = g.add('S_radius', 'cm', f'sqrt({_unitless(sx)}*{_unitless(sx)}+{_unitless(sy)}*{_unitless(sy)})*(1 cm)')
    direction = g.add('S_direction', 'rad', f'atan({sx}/{sy})+acos(min(1;{rb}/{r_start}))')
    cos_s = g.add('S_cos', '', f'cos({direction})')
    sin_s = g.add('S_sin', '', f'sin({direction})')
    # Fillet tangent to line LS (outwards from S) and inside the root circle:
    # |OF| = rf - f. Same closed form as the cogwheel with rf + f -> rf - f.
    sn = g.add('fillet_sn', 'cm', f'{sx}*{cos_s}-{sy}*{sin_s}')
    c = g.add('fillet_c', 'cm', f'{sn}+{f}')
    inner = f'{rf}-{f}'
    u2 = g.add('fillet_u2', '', f'{_unitless(inner)}*{_unitless(inner)}-{_unitless(c)}*{_unitless(c)}')
    u = g.add('fillet_u', 'cm', f'sqrt({u2})*(1 cm)')
    g.left['F'] = fx, fy = g.point('F_', f'{c}*{cos_s}+{u}*{sin_s}', f'{u}*{cos_s}-{c}*{sin_s}')
    g.left['L'] = g.point('L_', f'{sn}*{cos_s}+{u}*{sin_s}', f'{u}*{cos_s}-{sn}*{sin_s}')
    g.left['R'] = g.point('R_', f'{fx}*{rf}/({inner})', f'{fy}*{rf}/({inner})')
    polar('X', rf, f'(PI/{z})*(1 rad)')

    for k, key in enumerate(FIT_POINTS, 1):
        radius = g.add(key+'_r', 'cm', f'{r_start}+({ra}-{r_start})*{k}/{SPLINE_SEGMENTS}')
        polar(key, radius, involute(key, radius)[0])
    tip_angle, tip_direction = involute('Q', ra)
    if g.values[tip_angle] <= 0:
        raise ValueError('Pressure Angle and Backlash leave no internal tooth thickness at the tip.')
    polar('Q', ra, tip_angle)

    # Handles point along the spline, from S towards Q: inwards here.
    handle = g.add('handle_length', 'cm', f'{HANDLE_RATIO}*({r_start}-{ra})/{SPLINE_SEGMENTS}')
    g.handle_direction = {
        'S': (g.add('S_dx', '', f'-{sin_s}'), g.add('S_dy', '', f'-{cos_s}')),
        'Q': (g.add('Q_dx', '', f'-sin({tip_direction})'), g.add('Q_dy', '', f'-cos({tip_direction})')),
    }
    for point, (dx, dy) in g.handle_direction.items():
        px, py = g.left[point]
        for (towards, scale), suffix in HANDLE_ENDS.items():
            sign = '+' if towards == 'out' else '-'
            key = point+suffix
            g.left[key] = g.point(key+'_', f'{px}{sign}{scale!r}*{handle}*{dx}',
                                  f'{py}{sign}{scale!r}*{handle}*{dy}')
    g.points = [g.left[key] for key in ('X', 'R', 'F', 'L', 'S', *FIT_POINTS, 'Q')]
    return g


def build_internal_gear_from_inputs(values, prefix='Ring01'):
    if len(values) != len(INTERNAL_INPUT_KEYS):
        raise ValueError('Expected six internal gear inputs.')
    return build_internal_gear(*values, prefix=prefix)
