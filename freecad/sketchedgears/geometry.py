"""A fixed-topology, line-approximated involute tooth and Fusion expressions.

Lengths are centimetres internally. No Autodesk imports: this module can be tested
outside Fusion. The expression graph is expanded into native sketch dimensions;
there is no callback which deletes and redraws the sketch on parameter changes.
"""

from dataclasses import dataclass
import math
import re


# Reduced from the Fusion port's 12/6/4 for native FreeCAD expression performance.
# This changes polygon sampling, not the underlying involute/fillet equations.
FLANK_SEGMENTS = 4
FILLET_SEGMENTS = 2
TIP_SEGMENTS = 2
MIN_TEETH = 8  # Low tooth counts retain the approximate root, without undercut.
MAX_TEETH = 128  # Practical first-version sketch solver limit.


@dataclass(frozen=True)
class Parameter:
    name: str
    unit: str
    expression: str


LEGACY_INPUT_KEYS = ("teeth", "pitch", "fillet")
PITCH_INPUT_KEYS = LEGACY_INPUT_KEYS + ("pressure_angle", "backlash")
INPUT_KEYS = ("teeth", "module", "fillet", "pressure_angle", "backlash")
DEFAULT_PRESSURE_ANGLE = math.radians(20)


def substitute_identifiers(expression, replacement):
    """Replace parameter identifiers while preserving quoted text literals."""
    tokens = r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|\b[A-Za-z_][A-Za-z0-9_]*\b"
    return re.sub(tokens, lambda m: m[0] if m[0][0] in "'\"" else replacement(m[0]), expression)


class InlineExpressions:
    """Expand calculation nodes, retaining inputs and existing sketch dimensions.

    Identifier substitution (not string replacement) and parentheses preserve
    names and precedence. Reusing native coordinate dimensions keeps the fillet
    expressions short instead of expanding the same calculation exponentially.
    """

    def __init__(self, parameters, inputs):
        self.definitions = {p.name: p.expression for p in parameters}
        self.references = {name: name for name in inputs}

    def bind(self, name, model_parameter):
        self.references[name] = model_parameter

    def expression(self, name, expand_self=False):
        cache = {}
        visiting = set()

        def expand(key):
            if key in self.references and not (expand_self and key == name):
                return self.references[key]
            if key in cache:
                return cache[key]
            if key in visiting:
                raise ValueError("Circular calculation dependency: " + key)
            visiting.add(key)
            result = substitute_identifiers(
                self.definitions[key],
                lambda token: "(" + expand(token) + ")" if token in self.definitions else token)
            visiting.remove(key)
            cache[key] = result
            return result

        return expand(name)


class ParametricShape:
    def __init__(self, prefix):
        self.prefix = prefix
        self.parameters = []
        self.values = {}
        self.points = []
        self.wedge = []

    def name(self, key):
        return self.prefix + "_" + key

    def add(self, key, unit, expression):
        name = self.name(key)
        # Only our own generated mathematical expressions are evaluated here.
        # User-entered expressions are evaluated by Fusion's UnitsManager instead.
        local = re.sub(r"(\d+(?:\.\d+)?)\s+(cm|mm|rad|deg)\b", r"(\1 * \2)", expression)
        functions = {k: getattr(math, k) for k in ("sin", "cos", "tan", "acos", "sqrt")}
        functions.update(PI=math.pi, cm=1.0, mm=0.1, rad=1.0, deg=math.pi / 180,
                         max=max, min=min)
        value = eval(local.replace(";", ","), {"__builtins__": {}}, functions | self.values)
        if not math.isfinite(value):
            raise ValueError("The parameters produce non-finite geometry.")
        self.parameters.append(Parameter(name, unit, expression))
        self.values[name] = value
        return name

    def point(self, key, x, y):
        return (self.add(key + "x", "cm", x), self.add(key + "y", "cm", y))

    def polar(self, key, radius, angle):
        return self.point(key, f"{radius} * cos({angle})", f"{radius} * sin({angle})")

    def xy(self, point):
        return tuple(self.values[name] for name in point)


class Tooth(ParametricShape):
    def __init__(self, prefix, teeth, size, root_fillet, pressure_angle, backlash, pitch_driven):
        super().__init__(prefix)
        self.fillet_points = []
        self.add("teeth", "", str(teeth))
        self.add("pitch" if pitch_driven else "module", "cm" if pitch_driven else "mm", f"{size:.17g} cm")
        self.add("fillet", "cm", f"{root_fillet:.17g} cm")
        self.add("pressure_angle", "deg", f"{pressure_angle:.17g} rad")
        self.add("backlash", "cm", f"{backlash:.17g} cm")


def _round_root(g, previous, corner, following):
    """Tangent circular rounding between the two polygon segments at the root.

    Samples a true radius-f circle, but emits lines. This is not a hob-generated
    trochoidal root and does not claim to be one.
    """
    ax, ay = previous
    bx, by = corner
    cx, cy = following
    length = lambda dx, dy: f"sqrt((({dx}) / (1 cm)) * (({dx}) / (1 cm)) + (({dy}) / (1 cm)) * (({dy}) / (1 cm))) * (1 cm)"
    la = g.add("root_la", "cm", length(f"{ax}-{bx}", f"{ay}-{by}"))
    lb = g.add("root_lb", "cm", length(f"{cx}-{bx}", f"{cy}-{by}"))
    ux = g.add("root_ux", "", f"({ax}-{bx})/{la}")
    uy = g.add("root_uy", "", f"({ay}-{by})/{la}")
    vx = g.add("root_vx", "", f"({cx}-{bx})/{lb}")
    vy = g.add("root_vy", "", f"({cy}-{by})/{lb}")
    theta = g.add("root_theta", "rad", f"acos({ux}*{vx}+{uy}*{vy})")
    trim = g.add("root_trim", "cm", f"{g.name('fillet')}/tan({theta}/2)")
    limit = g.add("fillet_limit", "cm", f"0.9*min({la};{lb})*tan({theta}/2)")
    # Retain at least 10% of each neighbouring segment. External edits must obey
    # this limit too; invalid values are not silently clamped.
    if g.values[g.name("fillet")] >= g.values[limit]:
        raise ValueError(f"Root Fillet Radius is too large. Use less than {g.values[limit]*10:.5g} mm for these dimensions.")
    bisector = g.add("root_bisector", "", f"sqrt(({ux}+{vx})*({ux}+{vx})+({uy}+{vy})*({uy}+{vy}))")
    h = g.add("root_h", "cm", f"{g.name('fillet')}/sin({theta}/2)")
    center = g.point("root_c", f"{bx}+({ux}+{vx})/{bisector}*{h}",
                     f"{by}+({uy}+{vy})/{bisector}*{h}")
    a = g.point("root_a", f"{bx}+{ux}*{trim}", f"{by}+{uy}*{trim}")
    b = g.point("root_b", f"{bx}+{vx}*{trim}", f"{by}+{vy}*{trim}")
    phi = g.add("root_phi", "rad", f"180 deg - {theta}")
    points = [a]
    for i in range(1, FILLET_SEGMENTS):
        t = i / FILLET_SEGMENTS
        s = g.add(f"root_s{i}", "", f"sin({1-t:.17g}*{phi})/sin({phi})")
        v = g.add(f"root_t{i}", "", f"sin({t:.17g}*{phi})/sin({phi})")
        points.append(g.point(f"round{i}_", *[
            f"{c}+{s}*({a0}-{c})+{v}*({b0}-{c})"
            for c, a0, b0 in zip(center, a, b)]))
    points.append(b)
    g.fillet_points = points
    return points


def _build_tooth(teeth, size, root_fillet, prefix, pressure_angle, backlash, pitch_driven):
    """Generate one open sector, from the low-angle root to high-angle root.

    Metric, unshifted, full-depth spur gear: d=m*z; ha=m; hf=1.25m;
    Pressure angle is in radians; backlash is pitch-circle tooth thinning in cm
    for this gear (not a pair-wide allowance). Orient at 45 degrees so both
    coordinate dimensions stay positive throughout the supported tooth range.
    """
    if not all(math.isfinite(v) for v in (teeth, size, root_fillet, pressure_angle, backlash)):
        raise ValueError("All parameters must be finite numbers.")
    if int(teeth) != teeth or not MIN_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f"Number Of Teeth must be an integer from {MIN_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.")
    if size <= 0 or root_fillet <= 0:
        raise ValueError(("Pitch Diameter" if pitch_driven else "Module") + " and Root Fillet Radius must be greater than zero.")
    if not 0 < pressure_angle < math.pi/4:
        raise ValueError("Pressure Angle must be greater than 0° and less than 45°.")
    if backlash < 0:
        raise ValueError("Backlash must be zero or greater.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", prefix):
        raise ValueError("Invalid parameter prefix.")
    g = Tooth(prefix, teeth, size, root_fillet, pressure_angle, backlash, pitch_driven)
    z, d, m = g.name("teeth"), g.name("pitch"), g.name("module")
    alpha, b = g.name("pressure_angle"), g.name("backlash")
    if pitch_driven:
        g.add("module", "cm", f"{d}/{z}")
    else:
        g.add("pitch", "cm", f"{m}*{z}")
    rp = g.add("rp", "cm", f"{d}/2")
    rb = g.add("rb", "cm", f"{rp}*cos({alpha})")
    rf = g.add("rf", "cm", f"{rp}-1.25*{m}")
    ra = g.add("ra", "cm", f"{rp}+{m}")
    start = g.add("start", "cm", f"max({rb};{rf})")
    inv_alpha = g.add("inv_alpha", "", f"tan({alpha}) - {alpha}/(1 rad)")

    def half_angle(key, radius):
        t = g.add(key + "t", "", f"sqrt(max(0;({radius}/{rb})*({radius}/{rb})-1))")
        return g.add(key + "a", "rad", f"(PI/(2*{z})-{b}/{d}+{inv_alpha}-{t})*(1 rad)+acos({rb}/{radius})")

    root_angle = half_angle("base_", start)
    top_angle = half_angle("tip_", ra)
    if g.values[top_angle] <= 0:
        raise ValueError("Pressure Angle and Backlash leave no tooth thickness at the tip. Reduce either value.")
    if not 0 < g.values[root_angle] < math.pi/teeth:
        raise ValueError("The tooth root does not fit inside its sector. Reduce Pressure Angle or adjust Backlash.")
    boundary = g.polar("boundary_", rf, f"45 deg - (PI/{z})*(1 rad)")
    corner = g.polar("corner_", rf, f"45 deg - {root_angle}")
    flank = []
    for i in range(1, FLANK_SEGMENTS + 1):
        r = g.add(f"flank{i}_r", "cm", f"{start}+({ra}-{start})*{i}/{FLANK_SEGMENTS}")
        angle = half_angle(f"flank{i}_", r)
        flank.append(g.polar(f"flank{i}_", r, f"45 deg - {angle}"))
    rounding = _round_root(g, boundary, corner, flank[0])
    left = [boundary] + rounding + flank
    tip_angle = g.name(f"flank{FLANK_SEGMENTS}_a")
    tip = [g.polar(f"tip{i}_", ra, f"45 deg - {tip_angle} + 2*{tip_angle}*{i}/{TIP_SEGMENTS}")
           for i in range(1, TIP_SEGMENTS)]
    # Reflection in y=x is exact, including the fillet circle and root boundary.
    right = [g.point(f"mirror{i}_", p[1], p[0]) for i, p in enumerate(reversed(left))]
    g.points = left + tip + right
    g.wedge = [g.polar("wedge_left_", rp, f"45 deg - (PI/{z})*(1 rad)"),
               g.polar("wedge_right_", rp, f"45 deg + (PI/{z})*(1 rad)")]
    return g


def build_tooth(teeth, module, root_fillet, prefix="GS01", *,
                pressure_angle=DEFAULT_PRESSURE_ANGLE, backlash=0):
    """Module and all other lengths are in cm; pressure_angle is in radians."""
    return _build_tooth(teeth, module, root_fillet, prefix, pressure_angle, backlash, False)


def build_tooth_from_inputs(values, prefix="GS01"):
    """Current module-based inputs, with optional default angle/backlash."""
    if len(values) == len(LEGACY_INPUT_KEYS):
        return build_tooth(*values, prefix=prefix)
    if len(values) != len(INPUT_KEYS):
        raise ValueError("Expected three or five module-based gear inputs.")
    return build_tooth(*values[:3], prefix=prefix, pressure_angle=values[3], backlash=values[4])


def build_legacy_tooth_from_inputs(values, prefix="GS01"):
    """Explicit pitch-based adapter, only for documents/callers from 0.1–0.4."""
    if len(values) not in (len(LEGACY_INPUT_KEYS), len(PITCH_INPUT_KEYS)):
        raise ValueError("Expected three or five legacy pitch-based inputs.")
    angle, backlash = (values[3], values[4]) if len(values) == len(PITCH_INPUT_KEYS) else (DEFAULT_PRESSURE_ANGLE,0)
    return _build_tooth(*values[:3], prefix, angle, backlash, True)
