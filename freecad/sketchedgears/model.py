"""API-free object model: inputs, the calculation graph and the drawn half tooth.

Public lengths are millimetres and angles degrees. The profile graphs from
profiles/ use centimetres and radians internally; explicit units in the native
expression graph handle the conversion. Every kind builds one ParametricShape
named with the prefix SG; its input nodes become user-facing VarSet properties.
"""

from dataclasses import dataclass, field
import math
import re

from .profiles.geometry import build_tooth, substitute_identifiers
from .profiles.internal_geometry import build_internal_gear, minimum_teeth
from .profiles.pulley_geometry import build_pulley
from .profiles.belt_arc_geometry import build_arc_belt
from .profiles.rack_geometry import build_rack
from .profiles.shape import hermite_handles, belt_half_tooth

PREFIX = "SG"
VERSION = "0.5.0"


@dataclass(frozen=True)
class Field:
    prop: str          # VarSet property name
    label: str
    unit: str          # "", "mm" or "deg"
    default: float
    low: float
    high: float
    tooltip: str = ""


@dataclass(frozen=True)
class Kind:
    key: str
    title: str
    fields: tuple
    inputs: dict        # graph input key -> VarSet property, or a derived expression
    min_teeth: int
    max_teeth: int
    rotational: bool = True
    keys: tuple = ()    # named half-tooth points, left side, in the master sketch
    outer: str = ""     # graph node of an outer circle radius ("" for none)

    def field(self, prop):
        return next(f for f in self.fields if f.prop == prop)

    def defaults(self):
        return {f.prop: f.default for f in self.fields}


def _teeth(low, high, default, tip=""):
    return Field("Teeth", "Number of teeth", "", default, low, high,
                 tip or f"{low}–{high}. Changing it redraws the tooth sketch.")


_GEAR = (
    Field("Module", "Module", "mm", 1.0, 1e-3, 1000, "Metric module. Pitch diameter = module × teeth."),
    Field("RootFillet", "Root fillet radius", "mm", 0.15, 1e-5, 1000, "Exact tangent root fillet arc."),
    Field("PressureAngle", "Pressure angle", "deg", 20.0, 0.01, 44.99, "Above 0° and below 45°."),
    Field("Backlash", "Backlash", "mm", 0.0, 0.0, 1000,
          "Total circular backlash of the gear pair: this gear is thinned by half of it."),
)
_BELT = (
    Field("Pitch", "Pitch", "mm", 5.0, 1e-3, 1000, "Distance between teeth along the pitch line."),
    Field("Thickness", "Thickness", "mm", 2.0, 1e-3, 1000, "Continuous backing, excluding the teeth."),
    Field("ToothHeight", "Tooth height", "mm", 1.2, 1e-3, 1000, "Radial height below the backing."),
    Field("FlankAngle", "Flank angle", "deg", 20.0, 0.0, 89.99, "Angle to the inward radius at the tooth root."),
)

KINDS = {
    "gear": Kind(
        "gear", "Cogwheel", (_teeth(8, 48, 24),) + _GEAR,
        {"teeth": "Teeth", "module": "Module", "fillet": "RootFillet",
         "pressure_angle": "PressureAngle", "backlash": "Backlash"},
        8, 48, keys=("X", "R", "L", "S", "HS", "HQ", "Q")),
    "internal": Kind(
        "internal", "Internal gear", (_teeth(8, 48, 40),) + _GEAR + (
            Field("BackThickness", "Back thickness", "mm", 2.0, 1e-3, 1000,
                  "Radial material outside the tooth roots."),),
        {"teeth": "Teeth", "module": "Module", "fillet": "RootFillet",
         "pressure_angle": "PressureAngle", "backlash": "Backlash", "back_thickness": "BackThickness"},
        8, 48, keys=("X", "R", "L", "S", "HS", "HQ", "Q"), outer="outer_radius"),
    "pulley": Kind(
        "pulley", "Timing pulley", (_teeth(8, 100, 12),) + (
            Field("Pitch", "Pitch", "mm", 5.0, 1e-3, 1000, "The belt's pitch."),
            Field("BeltThickness", "Belt thickness", "mm", 2.0, 1e-3, 1000, "The belt's backing thickness."),
            Field("ToothHeight", "Tooth height", "mm", 1.2, 1e-3, 1000, "The belt's tooth height."),
            Field("FlankAngle", "Flank angle", "deg", 20.0, 0.0, 89.99, "The belt's flank angle."),
            Field("Clearance", "Clearance", "mm", 0.1, 0.0, 1000,
                  "Lowers lands and groove floors and widens each groove by this much per side."),),
        {"teeth": "Teeth", "clearance": "Clearance", "module": "Pitch / pi", "thickness": "BeltThickness",
         "tooth_height": "ToothHeight", "flank_angle": "FlankAngle"},
        8, 100, keys=("G", "B", "A")),
    "belt": Kind(
        "belt", "Timing belt", (_teeth(8, 100, 64),) + _BELT,
        {"teeth": "Teeth", "module": "Pitch / pi", "thickness": "Thickness",
         "tooth_height": "ToothHeight", "flank_angle": "FlankAngle"},
        8, 100, keys=("G", "B", "A"), outer="outer_radius"),
    "rack": Kind(
        "rack", "Rack", (_teeth(1, 128, 10),) + (
            Field("Module", "Module", "mm", 1.0, 1e-3, 1000, "Metric module. Pitch = π × module."),
            Field("PressureAngle", "Pressure angle", "deg", 20.0, 0.01, 44.99, "Above 0° and below 45°."),
            Field("Backlash", "Backlash", "mm", 0.0, 0.0, 1000, "Tooth thinning along the pitch line for this rack."),
            Field("BackHeight", "Back height", "mm", 3.0, 1e-3, 10000,
                  "Distance from the pitch line to the back; more than 1.25 × module."),),
        {"teeth": "Teeth", "module": "Module", "pressure_angle": "PressureAngle",
         "backlash": "Backlash", "height": "BackHeight"},
        1, 128, rotational=False,
        keys=("corner", "pitch_start", "top_left", "top_right", "pitch_end", "right_root", "period_end", "back_left")),
}


def kind_of(key):
    try:
        return KINDS[key]
    except KeyError:
        raise ValueError(f"Unknown SketchedGears object kind {key!r}.") from None


@dataclass
class Profile:
    kind: Kind
    values: dict           # VarSet property -> public value (mm, deg, int)
    graph: object
    nodes: list = field(default_factory=list)  # graph nodes stored in the VarSet

    @property
    def teeth(self):
        return int(self.values["Teeth"])

    def node(self, key):
        return self.graph.name(key)

    def value(self, key):
        return self.graph.values[self.node(key)]

    def left_nodes(self, key):
        """(x node, y node) of a named point; x is the left point's magnitude."""
        if self.kind.rotational:
            return self.graph.left[key]
        return self.graph.rack_points[key]

    def position(self, key):
        """Master point in mm. Rotational kinds: key for the left, key' for the right."""
        if self.kind.rotational:
            name, right = key.rstrip("'"), key.endswith("'")
            x, y = self.graph.xy(self.graph.left[name])
            return (10*x if right else -10*x, 10*y)
        x, y = self.graph.xy(self.graph.rack_points[key])
        return (10*x, 10*y)

    def master_points(self):
        if not self.kind.rotational:
            return {k: self.position(k) for k in self.kind.keys}
        keys = self.kind.keys + (("F",) if self.kind.key in ("gear", "internal") else ())
        return {k+side: self.position(k+side) for k in keys for side in ("", "'")}


def _check_teeth(kind, teeth):
    if type(teeth) is bool or int(teeth) != teeth:
        raise ValueError("Number of teeth must be an integer.")
    if not kind.min_teeth <= teeth <= kind.max_teeth:
        raise ValueError(f"{kind.title}: number of teeth must be {kind.min_teeth}–{kind.max_teeth} "
                         "(FreeCAD's sketch solver gets slow beyond that).")


def build(kind, values):
    """Validate inputs (public units) and return the Profile. Raises ValueError."""
    kind = kind_of(kind) if isinstance(kind, str) else kind
    v = kind.defaults()
    v.update(values)
    for f in kind.fields:
        number = v[f.prop]
        if not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError(f"{f.label} must be a finite number.")
    teeth = v["Teeth"]
    _check_teeth(kind, teeth)
    teeth = v["Teeth"] = int(teeth)
    cm, rad = (lambda p: v[p]/10), (lambda p: math.radians(v[p]))
    if kind.key == "gear":
        g = hermite_handles(build_tooth(teeth, cm("Module"), cm("RootFillet"), prefix=PREFIX,
                                        pressure_angle=rad("PressureAngle"), backlash=cm("Backlash")), inward=False)
    elif kind.key == "internal":
        alpha = rad("PressureAngle")
        if 0 < alpha < math.pi/4 and teeth < minimum_teeth(alpha):
            raise ValueError(f"The internal tooth tip must be outside its base circle: use at least "
                             f"{minimum_teeth(alpha)} teeth at this pressure angle, or increase it.")
        g = hermite_handles(build_internal_gear(teeth, cm("Module"), cm("RootFillet"), alpha, cm("Backlash"),
                                                cm("BackThickness"), prefix=PREFIX), inward=True)
    elif kind.key == "pulley":
        g = build_pulley(teeth, cm("Clearance"), cm("Pitch")/math.pi, cm("BeltThickness"), cm("ToothHeight"),
                         rad("FlankAngle"), prefix=PREFIX)
    elif kind.key == "belt":
        g = belt_half_tooth(build_arc_belt(teeth, cm("Pitch")/math.pi, cm("Thickness"), cm("ToothHeight"),
                                           rad("FlankAngle"), prefix=PREFIX))
    else:
        g = build_rack(teeth, cm("Module"), cm("BackHeight"), PREFIX,
                       pressure_angle=rad("PressureAngle"), backlash=cm("Backlash"))
        names = ("corner", "pitch_start", "top_left", "top_right", "pitch_end", "right_root", "period_end")
        g.rack_points = dict(zip(names, g.points))
        g.rack_points["back_left"] = g.back_points[0]
    profile = Profile(kind, v, g)
    profile.nodes = _closure(profile)
    return profile


def _identifiers(expression):
    found = []
    substitute_identifiers(expression, lambda token: found.append(token) or token)
    return found


def _closure(profile):
    """Graph nodes needed by the master points and the outer radius, in graph order."""
    g, kind = profile.graph, profile.kind
    definitions = {p.name: p.expression for p in g.parameters}
    wanted = [n for key in kind.keys for n in profile.left_nodes(key)]
    if kind.outer:
        wanted.append(profile.node(kind.outer))
    needed, stack = set(), list(wanted)
    while stack:
        name = stack.pop()
        if name in needed or name not in definitions:
            continue
        needed.add(name)
        stack.extend(_identifiers(definitions[name]))
    return [p for p in g.parameters if p.name in needed]


def input_map(profile):
    """Graph input node -> VarSet property name or derived FreeCAD expression."""
    return {profile.node(key): target for key, target in profile.kind.inputs.items()}


def native(profile, expression):
    """Graph expression -> FreeCAD expression inside the VarSet."""
    inputs = input_map(profile)

    def replace(token):
        if token == "PI":
            return "pi"
        target = inputs.get(token)
        if target is None:
            return token
        return target if re.fullmatch(r"[A-Za-z]\w*", target) else f"({target})"
    return substitute_identifiers(expression, replace)


def property_type(unit):
    return {"cm": "App::PropertyDistance", "mm": "App::PropertyDistance",
            "rad": "App::PropertyAngle", "deg": "App::PropertyAngle"}.get(unit, "App::PropertyFloat")


def validity_checks(profile):
    """Native checks, multiplied into SG_valid. The panel validates fully in Python."""
    kind = profile.kind
    checks = ["Teeth == CreatedTeeth"]
    for f in kind.fields:
        if f.prop == "Teeth":
            continue
        unit = {"mm": "mm", "deg": "deg", "": ""}[f.unit]
        low = f"{f.low!r} {unit}".strip()
        checks.append(f"{f.prop} {'>=' if f.low == 0 else '>'} {low}")
        if f.unit == "deg":
            checks.append(f"{f.prop} < {90 if kind.key in ('pulley', 'belt') else 45} deg")
    names = {p.name for p in profile.nodes}
    for node, condition in (("fillet_u2", "> 0"), ("Q_a", "> 0 rad"), ("tip_angle", "> 0 rad")):
        name = profile.node(node)
        if name in names:
            checks.append(f"{name} {condition}")
    return checks
