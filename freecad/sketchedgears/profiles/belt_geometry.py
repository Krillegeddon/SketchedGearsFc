"""Custom trapezoidal timing belt, with pitch on the backing midline.

Inspired by 40-degree T profiles, not an ISO T5/GT2/HTD implementation.
Lengths are cm. Unreinforced TPU midline preservation is an approximation.
"""
import math
import re
from .geometry import ParametricShape

BELT_INPUT_KEYS = ('teeth','module','thickness','tooth_height')
TIMING_WHEEL_INPUT_KEYS = ('teeth','clearance','module','thickness','tooth_height')
TIMING_PROFILE = 'trapezoidal-40-v1'
MIN_TEETH,MAX_TEETH = 8,512
ROOT_WIDTH_RATIO = .53
FLANK_ANGLE = math.radians(20)
FLANK_SAMPLES = 4
ARC_SAMPLES = 4


def _validate(teeth,module,thickness,tooth_height,prefix):
    if not all(math.isfinite(v) for v in (teeth,module,thickness,tooth_height)):
        raise ValueError('All timing inputs must be finite numbers.')
    if int(teeth) != teeth or not MIN_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f'Number Of Teeth must be an integer from {MIN_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.')
    if min(module,thickness,tooth_height) <= 0:
        raise ValueError('Module, Thickness and Tooth Height must be greater than zero.')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',prefix):
        raise ValueError('Invalid timing object name.')
    if ROOT_WIDTH_RATIO*math.pi*module-2*tooth_height*math.tan(FLANK_ANGLE) <= 1e-6:
        raise ValueError('Tooth Height leaves no width at the trapezoidal tooth tip.')
    if module*teeth/2-thickness/2-tooth_height <= 1e-6:
        raise ValueError('The timing profile reaches the centre. Increase Number Of Teeth or reduce Thickness/Tooth Height.')


def _profile(g,teeth,module,thickness,height,clearance=None):
    z,m,t,h = (g.name(k) for k in ('teeth','module','thickness','tooth_height'))
    pitch = g.add('linear_pitch','cm',f'PI*{m}')
    rp = g.add('rp','cm',f'{m}*{z}/2')
    g.add('pitch','cm',f'2*{rp}')
    base = g.add('root_radius','cm',f'{rp}-{t}/2')
    tip = g.add('tip_radius','cm',f'{base}-{h}')
    g.add('outer_radius','cm',f'{rp}+{t}/2')
    width = g.add('tooth_width','cm',f'{ROOT_WIDTH_RATIO}*{pitch}')
    top_width = g.add('tip_width','cm',f'{width}-2*{h}*tan(20 deg)')
    # Centre distance measured on backing neutral line, not tooth-root circle.
    half_root = g.add('half_root','cm',f'{width}/2')
    half_tip = g.add('half_tip','cm',f'{top_width}/2')
    if clearance is not None:
        c = g.name('clearance')
        base = g.add('land_radius','cm',f'{base}-{c}')
        tip = g.add('groove_radius','cm',f'{tip}-{c}')
        half_root = g.add('groove_half_root','cm',f'{half_root}+{c}')
        half_tip = g.add('groove_half_tip','cm',f'{half_tip}+{c}')
        if math.pi*module-g.values[width]-2*clearance <= 1e-6:
            raise ValueError('Clearance leaves no material between pulley grooves.')
        if g.values[tip] <= 1e-6:
            raise ValueError('Clearance makes the timing groove reach the centre.')
    # Root/land arcs, flanks and tip/groove-floor arcs use the same subdivision
    # in both objects, so the zero-clearance virtual wrap is complementary.
    flat = []
    def samples(x0,y0,x1,y1,n):
        for i in range(n):
            flat.append(g.point(f'flat{len(flat)}_',f'({x0})+(({x1})-({x0}))*{i}/{n}',
                                f'({y0})+(({y1})-({y0}))*{i}/{n}'))
    samples(f'-{pitch}/2',base,f'-{half_root}',base,ARC_SAMPLES)
    samples(f'-{half_root}',base,f'-{half_tip}',tip,FLANK_SAMPLES)
    samples(f'-{half_tip}',tip,half_tip,tip,ARC_SAMPLES)
    samples(half_tip,tip,half_root,base,FLANK_SAMPLES)
    samples(half_root,base,f'{pitch}/2',base,ARC_SAMPLES)
    flat.append(g.point('flat_end_',f'{pitch}/2',base))
    g.flat_points = flat  # x: neutral-line arc coordinate; y: absolute radius.
    g.points = [g.polar(f'timing{i}_',p[1],f'45 deg+({p[0]}/{rp})*(1 rad)')
                for i,p in enumerate(flat)]
    g.helper_points = []
    return g


def build_belt(teeth,module,thickness,tooth_height,prefix='Belt01'):
    _validate(teeth,module,thickness,tooth_height,prefix)
    g = ParametricShape(prefix)
    for key,unit,value in zip(BELT_INPUT_KEYS,('','mm','mm','mm'),(teeth,module,thickness,tooth_height)):
        g.add(key,unit,str(teeth) if key == 'teeth' else f'{value:.17g} cm')
    return _profile(g,teeth,module,thickness,tooth_height)


def build_belt_from_inputs(values,prefix='Belt01'):
    if len(values) != 4:
        raise ValueError('Expected teeth, module, thickness and tooth height.')
    return build_belt(*values,prefix=prefix)


def build_timing_wheel(teeth,clearance,module,thickness,tooth_height,prefix='TimingWheel01'):
    _validate(teeth,module,thickness,tooth_height,prefix)
    if not math.isfinite(clearance) or clearance < 0:
        raise ValueError('Clearance must be finite and zero or greater.')
    g = ParametricShape(prefix)
    g.add('teeth','',str(teeth))
    g.add('clearance','mm',f'{clearance:.17g} cm')
    for key,value in (('module',module),('thickness',thickness),('tooth_height',tooth_height)):
        g.add(key,'mm',f'{value:.17g} cm')
    return _profile(g,teeth,module,thickness,tooth_height,clearance)


def build_timing_wheel_from_inputs(values,prefix='TimingWheel01'):
    if len(values) != len(TIMING_WHEEL_INPUT_KEYS):
        raise ValueError('Expected teeth, clearance, module, belt thickness and tooth height.')
    return build_timing_wheel(*values,prefix=prefix)
