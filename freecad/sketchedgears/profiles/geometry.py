"""Cogwheel tooth mathematics and Fusion expressions, with no Autodesk imports.

Lengths are centimetres internally. A cogwheel tooth consists of named points with
coordinate expressions relative to the centre, joined by arcs, one line and one
fitted spline per flank (see docs/spline-tooth-sketch.md). The expression graph
is expanded into native sketch dimensions; there is no callback which deletes and
redraws the sketch on parameter changes.

`ParametricShape` and `InlineExpressions` are shared with the other objects; the
internal gear (internal_geometry.py) reuses the whole cogwheel construction.
"""

from dataclasses import dataclass
import math
import re


MIN_TEETH = 8  # Low tooth counts keep a radial line below the base circle, no undercut.
MAX_TEETH = 128  # Practical sketch solver limit.


@dataclass(frozen=True)
class Parameter:
    name: str
    unit: str
    expression: str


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
        functions = {k: getattr(math, k) for k in ("sin", "cos", "tan", "acos", "atan", "sqrt")}
        functions.update(PI=math.pi, cm=1.0, mm=0.1, rad=1.0, deg=math.pi / 180,
                         max=max, min=min, abs=abs)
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


# --- Cogwheel: root arc, fillet arc, line, fitted spline and tip arc ----------

PROFILE = "involute-fitted-spline-v1"
BACKLASH_CONVENTION = "total-pair-backlash-half-per-gear"
# Interior involute fit points of each flank spline, evenly spaced in radius
# between S and Q. Change this tuple to try another count.
# Dedendum as in Fusion's shipped SpurGear add-in: 1.2*m + 0.002 in (AGMA fine
# pitch), chosen by the user for a larger root diameter than ISO's 1.25*m when
# m > 1.016 mm (room for a shaft). A user-selectable convention may come later.
DEDENDUM_FACTOR = 1.2
DEDENDUM_EXTRA = 0.00508  # cm (0.002 in)
FIT_POINTS = tuple(f"P{k}" for k in range(1, 8))  # P1..P7 (the spec used A, B, C)
SPLINE_SEGMENTS = len(FIT_POINTS)+1
FILLET_MARGIN = 0.95  # angle(R) <= 0.95*pi/z: the root arc X-R never reaches zero length.
LINE_MARGIN = 0.05  # delta = 0.05*m: minimum length of line LS.
# Spline end handle length = (12/13) * one segment, (12/13)*(ra - rS)/SPLINE_SEGMENTS.
# With 4 segments this is the user's empirical (3/13)*(ra - rS).
HANDLE_RATIO = "12/13"
# Candidate free ends of the tangent handles at S and Q (point key = fit point key
# + suffix, e.g. "Qinhalf"). Which one is dimensioned depends on whether Fusion
# draws the handle centred on its fit point or one-sided.
HANDLE_ENDS = {("out", 1.0): "outfull", ("in", 1.0): "infull",
               ("out", 0.5): "outhalf", ("in", 0.5): "inhalf"}
# Fit points with a dimensioned tangent handle, and which end of a centred handle
# is dimensioned: at S the outer end (clear of the fillet), at Q the inner end
# (clear of the tooth centreline).
HANDLE_POINTS = {"S": "out", "Q": "in"}


def _unitless(length):
    return f"(({length})/(1 cm))"


def _flank_start(teeth, module, fillet, pressure_angle, backlash):
    """Plain-float copy of the generated S/fillet graph, for validation only."""
    rb = module*teeth*math.cos(pressure_angle)/2
    rf = module*teeth/2-(DEDENDUM_FACTOR*module+DEDENDUM_EXTRA)
    theta0 = math.pi/(2*teeth)-backlash/(2*module*teeth)+math.tan(pressure_angle)-pressure_angle
    delta = LINE_MARGIN*module
    r_start = max(rb, math.sqrt(rf*rf+2*rf*fillet)+delta)
    psi = theta0-math.sqrt(max(0.0, (r_start/rb)**2-1))
    angle = psi+math.acos(min(1.0, rb/r_start))
    sx, sy = r_start*math.sin(angle), r_start*math.cos(angle)
    sn = sx*math.cos(psi)-sy*math.sin(psi)
    c = sn+fillet
    return rf, delta, psi, sx, sy, sn, c, (rf+fillet)**2-c*c


def fillet_fits(teeth, module, fillet, pressure_angle, backlash):
    """True if the tangent root fillet fits between the root arc and line LS."""
    rf, delta, psi, sx, sy, _, c, u2 = _flank_start(teeth, module, fillet, pressure_angle, backlash)
    if u2 <= 0:
        return False
    u = math.sqrt(u2)
    fx, fy = c*math.cos(psi)+u*math.sin(psi), u*math.cos(psi)-c*math.sin(psi)
    line_length = sx*math.sin(psi)+sy*math.cos(psi)-u
    return math.atan2(fx, fy) <= FILLET_MARGIN*math.pi/teeth and line_length >= delta/2


def fillet_limit(teeth, module, pressure_angle, backlash):
    """Largest root fillet radius (cm) that fits, found by bisection."""
    low, high = 0.0, module
    if not fillet_fits(teeth, module, high*1e-9, pressure_angle, backlash):
        return 0.0
    for _ in range(60):
        middle = (low+high)/2
        if fillet_fits(teeth, module, middle, pressure_angle, backlash):
            low = middle
        else:
            high = middle
    return low


class Tooth(ParametricShape):
    """One cogwheel tooth along +Y, from X (middle of a tooth space) to its mirror X'.

    `left` maps point keys to coordinate pairs holding unsigned magnitudes: the
    left-flank point lies at (-x, y) from the centre and its right-flank mirror at
    (+x, y). Fusion coordinate dimensions are unsigned, so both halves reuse the
    same expressions.
    """

    def __init__(self, prefix):
        super().__init__(prefix)
        self.left = {}

    def position(self, key, side):
        x, y = self.xy(self.left[key])
        return (side*x, y)


def build_tooth(teeth, module, root_fillet, prefix="GS01", *,
                pressure_angle=DEFAULT_PRESSURE_ANGLE, backlash=0):
    """Metric, unshifted spur tooth (d=m*z, ha=m, hf=1.2m+0.0508mm as Fusion's SpurGear).

    Lengths are cm, pressure_angle radians. Backlash is the TOTAL circular
    backlash of a gear pair: each gear is thinned by backlash/2 at the pitch
    circle, so two gears with the same value mesh with exactly that backlash.
    """
    if not all(math.isfinite(v) for v in (teeth, module, root_fillet, pressure_angle, backlash)):
        raise ValueError("All parameters must be finite numbers.")
    if int(teeth) != teeth or not MIN_TEETH <= teeth <= MAX_TEETH:
        raise ValueError(f"Number Of Teeth must be an integer from {MIN_TEETH} to {MAX_TEETH}; evaluated value: {teeth!r}.")
    if module <= 0 or root_fillet <= 0:
        raise ValueError("Module and Root Fillet Radius must be greater than zero.")
    if not 0 < pressure_angle < math.pi/4:
        raise ValueError("Pressure Angle must be greater than 0° and less than 45°.")
    if backlash < 0:
        raise ValueError("Backlash must be zero or greater.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", prefix):
        raise ValueError("Invalid parameter prefix.")

    g = Tooth(prefix)
    g.add("teeth", "", str(teeth))
    g.add("module", "mm", f"{module:.17g} cm")
    g.add("fillet", "cm", f"{root_fillet:.17g} cm")
    g.add("pressure_angle", "deg", f"{pressure_angle:.17g} rad")
    g.add("backlash", "cm", f"{backlash:.17g} cm")
    z, m, f, alpha, b = (g.name(k) for k in INPUT_KEYS)
    d = g.add("pitch", "cm", f"{m}*{z}")
    rp = g.add("rp", "cm", f"{d}/2")
    rb = g.add("rb", "cm", f"{rp}*cos({alpha})")
    ra = g.add("ra", "cm", f"{rp}+{m}")
    rf = g.add("rf", "cm", f"{rp}-({DEDENDUM_FACTOR!r}*{m}+{DEDENDUM_EXTRA!r} cm)")
    inv_alpha = g.add("inv_alpha", "", f"tan({alpha}) - {alpha}/(1 rad)")
    # Half-tooth angle at the base circle; b/(2d) thins this gear by b/2.
    theta0 = g.add("theta0", "", f"PI/(2*{z}) - {b}/(2*{d}) + {inv_alpha}")
    delta = g.add("delta", "cm", f"{LINE_MARGIN!r}*{m}")
    r_line = g.add("r_line", "cm", f"sqrt({_unitless(rf)}*{_unitless(rf)} + 2*{_unitless(rf)}*{_unitless(f)})*(1 cm)")
    r_start = g.add("rS", "cm", f"max({rb};{r_line}+{delta})")

    def involute(key, radius):
        """Polar angle phi(r) and tangent direction psi(r), both from +Y towards the left."""
        t = g.add(key+"_t", "", f"sqrt(max(0;({radius}/{rb})*({radius}/{rb})-1))")
        psi = g.add(key+"_psi", "rad", f"({theta0}-{t})*(1 rad)")
        return g.add(key+"_a", "rad", f"{psi}+acos({rb}/{radius})"), psi

    def polar(key, radius, angle):
        g.left[key] = g.point(key+"_", f"{radius}*sin({angle})", f"{radius}*cos({angle})")
        return g.left[key]

    tip_angle, tip_direction = None, None
    start_angle, start_direction = involute("S", r_start)
    sx, sy = polar("S", r_start, start_angle)
    if g.values[g.name("ra")] <= g.values[r_start]:
        raise ValueError("The root fillet leaves no involute flank. Reduce Root Fillet Radius.")
    limit = fillet_limit(teeth, module, pressure_angle, backlash)
    g.values[g.name("fillet_limit")] = limit
    if not fillet_fits(teeth, module, root_fillet, pressure_angle, backlash):
        raise ValueError(f"Root Fillet Radius is too large. Use less than {limit*10:.4g} mm for these dimensions.")

    # Later nodes read rS and psi(rS) back from S's own coordinate dimensions, so
    # the expanded Fusion expressions stay short instead of repeating max(...).
    r_start = g.add("S_radius", "cm", f"sqrt({_unitless(sx)}*{_unitless(sx)}+{_unitless(sy)}*{_unitless(sy)})*(1 cm)")
    start_direction = g.add("S_direction", "rad", f"atan({sx}/{sy})-acos(min(1;{rb}/{r_start}))")
    # Fillet tangent to the root circle and to line LS (closed form, see the spec).
    cos_s = g.add("S_cos", "", f"cos({start_direction})")
    sin_s = g.add("S_sin", "", f"sin({start_direction})")
    sn = g.add("fillet_sn", "cm", f"{sx}*{cos_s}-{sy}*{sin_s}")
    c = g.add("fillet_c", "cm", f"{sn}+{f}")
    u2 = g.add("fillet_u2", "", f"{_unitless(rf+'+'+f)}*{_unitless(rf+'+'+f)}-{_unitless(c)}*{_unitless(c)}")
    u = g.add("fillet_u", "cm", f"sqrt({u2})*(1 cm)")
    g.left["F"] = fx, fy = g.point("F_", f"{c}*{cos_s}+{u}*{sin_s}", f"{u}*{cos_s}-{c}*{sin_s}")
    g.left["L"] = g.point("L_", f"{sn}*{cos_s}+{u}*{sin_s}", f"{u}*{cos_s}-{sn}*{sin_s}")
    g.left["R"] = g.point("R_", f"{fx}*{rf}/({rf}+{f})", f"{fy}*{rf}/({rf}+{f})")
    polar("X", rf, f"(PI/{z})*(1 rad)")

    for k, key in enumerate(FIT_POINTS, 1):
        radius = g.add(key+"_r", "cm", f"{r_start}+({ra}-{r_start})*{k}/{SPLINE_SEGMENTS}")
        polar(key, radius, involute(key, radius)[0])
    tip_angle, tip_direction = involute("Q", ra)
    if g.values[tip_angle] <= 0:
        raise ValueError("Pressure Angle and Backlash leave no tooth thickness at the tip. Reduce either value.")
    qx, qy = polar("Q", ra, tip_angle)

    handle = g.add("handle_length", "cm", f"{HANDLE_RATIO}*({ra}-{r_start})/{SPLINE_SEGMENTS}")
    # Unit tangent (outward, magnitude convention) at each handle's fit point.
    g.handle_direction = {
        "S": (sin_s, cos_s),
        "Q": (g.add("Q_dx", "", f"sin({tip_direction})"), g.add("Q_dy", "", f"cos({tip_direction})")),
    }
    for point, (dx, dy) in g.handle_direction.items():
        px, py = g.left[point]
        for (direction, scale), suffix in HANDLE_ENDS.items():
            sign = "+" if direction == "out" else "-"
            key = point+suffix
            g.left[key] = g.point(key+"_", f"{px}{sign}{scale!r}*{handle}*{dx}",
                                  f"{py}{sign}{scale!r}*{handle}*{dy}")
    # Dimensioned profile points of the left flank, from the tooth space to the tip.
    g.points = [g.left[key] for key in ("X", "R", "F", "L", "S", *FIT_POINTS, "Q")]
    return g


def build_tooth_from_inputs(values, prefix="GS01"):
    """Module-based inputs, with optional default angle/backlash."""
    if len(values) == 3:
        return build_tooth(*values, prefix=prefix)
    if len(values) != len(INPUT_KEYS):
        raise ValueError("Expected three or five module-based gear inputs.")
    return build_tooth(*values[:3], prefix=prefix, pressure_angle=values[3], backlash=values[4])


def _angle(x, y):
    """Angle from +Y towards +x (the left, in the magnitude convention)."""
    return math.atan2(x, y)


def tooth_outline(g, samples=48):
    """Ideal one-tooth outline from X to X' in sketch coordinates (cm), centre at 0.

    Works for cogwheel and internal gear teeth (same point names).

    Exact arcs and line, and the analytic involute where Fusion draws the fitted
    spline. Used for tests, smoke-test volumes and the documentation preview.
    """
    value = lambda key: g.values[g.name(key)]
    rf, rb, ra, r_start, theta0 = (value(k) for k in ("rf", "rb", "ra", "rS", "theta0"))
    # phi(r) = theta0 - inv(alpha_r) for a cogwheel, theta0 + inv(alpha_r) for an internal gear.
    sign = getattr(g, "involute_sign", -1)
    at = lambda key: g.xy(g.left[key])
    left = []

    def arc(center, radius, start, end):
        sweep = math.remainder(end-start, 2*math.pi)
        for i in range(samples+1):
            a = start+sweep*i/samples
            left.append((center[0]+radius*math.sin(a), center[1]+radius*math.cos(a)))

    arc((0, 0), rf, _angle(*at("X")), _angle(*at("R")))
    fillet_center = at("F")
    relative = lambda key: (at(key)[0]-fillet_center[0], at(key)[1]-fillet_center[1])
    arc(fillet_center, math.hypot(*relative("R")), _angle(*relative("R")), _angle(*relative("L")))
    left.append(at("L"))
    for i in range(samples+1):
        r = r_start+(ra-r_start)*i/samples
        pressure = math.acos(min(1.0, rb/r))
        angle = theta0+sign*(math.tan(pressure)-pressure)
        left.append((r*math.sin(angle), r*math.cos(angle)))
    arc((0, 0), ra, _angle(*at("Q")), 0.0)
    outline = [(-x, y) for x, y in left]+[(x, y) for x, y in reversed(left)]
    result = [outline[0]]
    for p in outline[1:]:
        if math.dist(p, result[-1]) > 1e-12:
            result.append(p)
    return result
