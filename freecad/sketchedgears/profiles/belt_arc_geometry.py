"""Four-curve belt: half-pitch land, straight flanks and a concentric tip arc.

Lengths are cm and angles radians. The flank angle is measured at the root
against the inward radial ray. Its short intersection with the tip circle is
explicit, unlike the older sampled profile. No Autodesk imports.
"""
import math
import re

from .geometry import ParametricShape
from .belt_geometry import MIN_TEETH, MAX_TEETH

ARC_BELT_INPUT_KEYS = ('teeth', 'module', 'thickness', 'tooth_height', 'flank_angle')
ARC_BELT_PROFILE = 'half-pitch-circular-arcs-v1'
DEFAULT_FLANK_ANGLE = math.radians(20)


def belt_values(values):
    values = tuple(values)
    if len(values) == 4:
        values += (DEFAULT_FLANK_ANGLE,)
    if len(values) != 5:
        raise ValueError('Expected teeth, module, thickness, tooth height and flank angle.')
    return values


def build_arc_belt(teeth, module, thickness, tooth_height,
                   flank_angle=DEFAULT_FLANK_ANGLE, prefix='Belt01'):
    if not all(math.isfinite(v) for v in (teeth, module, thickness, tooth_height, flank_angle)):
        raise ValueError('All belt inputs must be finite numbers.')
    if int(teeth) != teeth or not MIN_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f'Number Of Teeth must be an integer from {MIN_TEETH} to {MAX_TEETH}.')
    if min(module, thickness, tooth_height) <= 0:
        raise ValueError('Pitch, Thickness and Tooth Height must be greater than zero.')
    if not 0 <= flank_angle < math.pi/2:
        raise ValueError('Flank Angle must be at least 0° and less than 90°.')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', prefix):
        raise ValueError('Invalid belt name.')
    root = module*teeth/2 - thickness/2
    tip = root-tooth_height
    if tip <= 1e-6:
        raise ValueError('The tooth reaches the centre. Increase Number Of Teeth or reduce Thickness/Tooth Height.')
    if tip <= root*math.sin(flank_angle):
        raise ValueError('The flank does not intersect the tip circle. Reduce Flank Angle or Tooth Height.')
    delta = math.asin(root/tip*math.sin(flank_angle))-flank_angle
    if math.pi/teeth-2*delta <= 1e-8:
        raise ValueError('No tooth tip width remains. Reduce Flank Angle or Tooth Height, or increase Pitch.')

    g = ParametricShape(prefix)
    for key, unit, value in zip(ARC_BELT_INPUT_KEYS, ('', 'mm', 'mm', 'mm', 'deg'),
                               (teeth, module, thickness, tooth_height, flank_angle)):
        source = str(int(value)) if not unit else f'{value:.17g} {"rad" if unit == "deg" else "cm"}'
        g.add(key, unit, source)
    z, m, t, h, phi = (g.name(k) for k in ARC_BELT_INPUT_KEYS)
    rp = g.add('rp', 'cm', f'{z}*{m}/2')
    g.add('linear_pitch', 'cm', f'PI*{m}')
    g.add('pitch', 'cm', f'2*{rp}')
    root = g.add('root_radius', 'cm', f'{rp}-{t}/2')
    tip = g.add('tip_radius', 'cm', f'{root}-{h}')
    outer = g.add('outer_radius', 'cm', f'{rp}+{t}/2')
    sector = g.add('sector_angle', 'rad', f'360 deg/{z}')
    half = g.add('root_angle', 'rad', f'180 deg/{z}')
    delta = g.add('flank_delta', 'rad', f'90 deg-{phi}-acos({root}/{tip}*sin({phi}))')
    tip_angle = g.add('tip_angle', 'rad', f'{half}-2*{delta}')
    # Rationalized near-intersection formula avoids cancellation at large radii.
    disc = g.add('flank_discriminant', '',
                 f'({tip}/(1 cm))*({tip}/(1 cm))'
                 f'-({root}/(1 cm))*({root}/(1 cm))*sin({phi})*sin({phi})')
    g.add('flank_length', 'cm',
          f'{h}*({root}+{tip})/({root}*cos({phi})+sqrt({disc})*(1 cm))')
    angles = ('90 deg', f'90 deg+{half}', f'90 deg+{half}+{delta}',
              f'90 deg+{sector}-{delta}', f'90 deg+{sector}')
    g.points = [g.polar(f'corner{i}_', radius, angle)
                for i, (radius, angle) in enumerate(zip((root, root, tip, tip, root), angles))]
    g.helper_points = []
    g.curve_types = ('arc', 'line', 'arc', 'line')
    p = [g.xy(pair) for pair in g.points]
    cross = lambda a, b: a[0]*b[1]-a[1]*b[0]
    g.inner_area = teeth/2*(g.values[root]**2*g.values[half] + cross(p[1], p[2])
                            + g.values[tip]**2*g.values[tip_angle] + cross(p[3], p[4]))
    g.material_area = math.pi*g.values[outer]**2-g.inner_area
    return g


def build_arc_belt_from_inputs(values, prefix='Belt01'):
    return build_arc_belt(*belt_values(values), prefix=prefix)
