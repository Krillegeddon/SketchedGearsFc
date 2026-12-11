"""API-free adapter from the original centimetre model to FreeCAD millimetres."""

from dataclasses import dataclass
import math
import re

from .geometry import build_tooth


@dataclass(frozen=True)
class GearSpec:
    teeth: int = 16
    module: float = 1.0
    fillet: float = 0.15
    pressure_angle: float = 20.0
    backlash: float = 0.0

    def tooth(self):
        if type(self.teeth) is not int:
            raise ValueError("Number of teeth must be an integer.")
        if not 8 <= self.teeth <= 32:
            raise ValueError("This prototype supports 8–32 teeth. Larger native sketches are too slow.")
        return build_tooth(
            self.teeth, self.module / 10, self.fillet / 10,
            prefix="SG", pressure_angle=math.radians(self.pressure_angle),
            backlash=self.backlash / 10,
        )


INPUTS = {
    "SG_teeth": "Teeth", "SG_module": "Module", "SG_fillet": "RootFillet",
    "SG_pressure_angle": "PressureAngle", "SG_backlash": "Backlash",
}


def expression(text):
    """FreeCAD uses semicolon separators and explicit angular units, as upstream."""
    return re.sub(r"\bSG_[A-Za-z0-9_]+\b", lambda m: INPUTS.get(m[0], m[0]), text).replace("PI", "pi")


def profile(spec):
    """Return the original tooth graph and an ordered, non-duplicated closed loop.

    Each item is (x_mm, y_mm, native_x_expression, native_y_expression).
    Shared sector boundaries are emitted once, avoiding zero-length edges.
    """
    tooth = spec.tooth()
    result = []
    for i in range(spec.teeth):
        angle = 2 * math.pi * i / spec.teeth
        c, s = math.cos(angle), math.sin(angle)
        for px, py in tooth.points[:-1]:
            x, y = tooth.xy((px, py))
            ex, ey = expression(px), expression(py)
            result.append((10 * (c*x-s*y), 10 * (s*x+c*y),
                           f"({c:.17g})*{ex}-({s:.17g})*{ey}",
                           f"({s:.17g})*{ex}+({c:.17g})*{ey}"))
    return tooth, result
