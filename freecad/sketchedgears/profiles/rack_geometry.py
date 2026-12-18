"""Metric rack contour and a placement frame, independent of Autodesk.

Local x is travel, local y points towards the teeth. Lengths are cm and angles
are radians. The chosen start point is the first rising flank's pitch crossing.
"""

from dataclasses import dataclass
import math
import re

from .geometry import ParametricShape, DEFAULT_PRESSURE_ANGLE


MIN_RACK_TEETH = 1
MAX_RACK_TEETH = 128
TOLERANCE = 1e-6
RACK_INPUT_KEYS = ("teeth","module","pressure_angle","backlash")


@dataclass(frozen=True)
class RackFrame:
    origin: tuple
    travel: tuple
    tooth_side: tuple
    back_height: float
    back_projection: float

    def world(self, point):
        return tuple(o + x*point[0] + y*point[1]
                     for o,x,y in zip(self.origin,self.travel,self.tooth_side))


def rack_frame(line_start, line_end, start, back):
    coordinates = tuple(line_start)+tuple(line_end)+tuple(start)+tuple(back)
    if len(coordinates) != 8 or not all(math.isfinite(v) for v in coordinates):
        raise ValueError("Rack references must be finite 2D points.")
    dx,dy = line_end[0]-line_start[0],line_end[1]-line_start[1]
    length = math.hypot(dx,dy)
    if length <= TOLERANCE:
        raise ValueError("Pitch Line must have a nonzero length.")
    u = (dx/length,dy/length)
    normal = (-u[1],u[0])
    on_line = sum((s-a)*n for s,a,n in zip(start,line_start,normal))
    if abs(on_line) > TOLERANCE:
        raise ValueError("Start Point must lie on the Pitch Line.")
    delta = (back[0]-start[0],back[1]-start[1])
    along = sum(v*a for v,a in zip(delta,u))
    across = sum(v*n for v,n in zip(delta,normal))
    if abs(along) <= TOLERANCE:
        raise ValueError("Move Back Point along the Pitch Line direction to choose forward or backward travel.")
    if abs(across) <= TOLERANCE:
        raise ValueError("Back Point must be off the Pitch Line, on the back side of the rack.")
    travel = tuple((1 if along > 0 else -1)*v for v in u)
    side = tuple((-1 if across > 0 else 1)*v for v in normal)
    return RackFrame(tuple(start),travel,side,abs(across),abs(along))


def build_rack(teeth, module, back_height, prefix="Rack01", *,
               pressure_angle=DEFAULT_PRESSURE_ANGLE, backlash=0):
    if not all(math.isfinite(v) for v in (teeth,module,back_height,pressure_angle,backlash)):
        raise ValueError("All rack inputs must be finite numbers.")
    if int(teeth) != teeth or not MIN_RACK_TEETH <= teeth <= MAX_RACK_TEETH:
        raise ValueError(f"Number Of Teeth must be an integer from {MIN_RACK_TEETH} to {MAX_RACK_TEETH}; evaluated value: {teeth!r}.")
    if module <= 0:
        raise ValueError("Module must be greater than zero.")
    if not 0 < pressure_angle < math.pi/4:
        raise ValueError("Pressure Angle must be greater than 0° and less than 45°.")
    if backlash < 0:
        raise ValueError("Backlash must be zero or greater.")
    if back_height <= 1.25*module:
        raise ValueError("Back Point must be farther than 1.25 × Module from the Pitch Line to leave material behind the tooth roots.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",prefix):
        raise ValueError("Invalid rack name.")

    g = ParametricShape(prefix)
    g.add("teeth","",str(teeth))
    g.add("module","mm",f"{module:.17g} cm")
    g.add("pressure_angle","deg",f"{pressure_angle:.17g} rad")
    g.add("backlash","cm",f"{backlash:.17g} cm")
    m,alpha,b = g.name("module"),g.name("pressure_angle"),g.name("backlash")
    pitch = g.add("linear_pitch","cm",f"PI*{m}")
    thickness = g.add("tooth_thickness","cm",f"{pitch}/2-{b}")
    depth = g.add("dedendum","cm",f"1.25*{m}")
    height = g.add("height","cm",f"{back_height:.17g} cm")
    top_width = g.values[thickness]-2*module*math.tan(pressure_angle)
    gap = g.values[pitch]-g.values[thickness]-2*g.values[depth]*math.tan(pressure_angle)
    if top_width <= TOLERANCE:
        raise ValueError("Pressure Angle and Backlash leave no tooth thickness at the rack tip.")
    if gap <= TOLERANCE:
        raise ValueError("Pressure Angle leaves no space between the rack tooth roots.")
    corner = g.point("corner_",f"-{depth}*tan({alpha})",f"-{depth}")
    top_left = g.point("top_left_",f"{m}*tan({alpha})",m)
    top_right = g.point("top_right_",f"{thickness}-{m}*tan({alpha})",m)
    start = g.point("pitch_start_","0 cm","0 cm")
    right_pitch = g.point("pitch_end_",thickness,"0 cm")
    right_root = g.point("right_root_",f"{thickness}+{depth}*tan({alpha})",f"-{depth}")
    end = g.point("period_end_",f"{corner[0]}+{pitch}",f"-{depth}")
    g.points = [corner,start,top_left,top_right,right_pitch,right_root,end]
    g.anchor = start
    g.helper_points = []
    # Normal closure geometry is not patterned. It follows the total tooth count.
    total_end = g.point("total_end_",f"{corner[0]}+{pitch}*{g.name('teeth')}",f"-{depth}")
    back_left = g.point("back_left_",corner[0],f"-{height}")
    back_right = g.point("back_right_",total_end[0],f"-{height}")
    g.back_points = [back_left,back_right,total_end]
    return g


def build_rack_from_inputs(values, back_height, prefix="Rack01"):
    if len(values) != len(RACK_INPUT_KEYS):
        raise ValueError("Expected four rack inputs: teeth, module, pressure angle and backlash.")
    return build_rack(*values[:2],back_height,prefix,pressure_angle=values[2],backlash=values[3])
