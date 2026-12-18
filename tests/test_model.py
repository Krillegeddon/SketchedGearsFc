import math
import re
import unittest

from freecad.sketchedgears.model import KINDS, build, native, validity_checks, input_map
from freecad.sketchedgears.profiles.geometry import tooth_outline
from freecad.sketchedgears.profiles.pulley_geometry import pulley_area
from freecad.sketchedgears.profiles.shape import drawn_area, trapezoid_area


def polygon_area(points):
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(points, points[1:]+points[:1])))/2


class ModelTests(unittest.TestCase):
    def test_every_kind_builds_at_its_limits_and_defaults(self):
        for kind in KINDS.values():
            for teeth in (kind.min_teeth, kind.defaults()["Teeth"], kind.max_teeth):
                if kind.key == "internal" and teeth < 34:
                    continue
                with self.subTest(kind=kind.key, teeth=teeth):
                    profile = build(kind, {"Teeth": teeth})
                    self.assertEqual(profile.teeth, teeth)
                    points = profile.master_points()
                    for key in kind.keys:
                        self.assertIn(key, points)
                    if kind.rotational:
                        for key in kind.keys:
                            (lx, ly), (rx, ry) = points[key], points[key+"'"]
                            self.assertAlmostEqual(lx, -rx)
                            self.assertAlmostEqual(ly, ry)

    def test_tooth_count_limits_and_invalid_inputs(self):
        for kind, changes in (("gear", {"Teeth": 7}), ("gear", {"Teeth": 49}), ("gear", {"Teeth": 24.5}),
                              ("gear", {"Teeth": True}), ("gear", {"Module": 0}), ("gear", {"Module": math.nan}),
                              ("gear", {"PressureAngle": 45}), ("gear", {"Backlash": -1}),
                              ("gear", {"RootFillet": 10}), ("internal", {"Teeth": 30}),
                              ("pulley", {"Clearance": 2}), ("belt", {"FlankAngle": 90}),
                              ("rack", {"BackHeight": 1}), ("rack", {"Teeth": 0})):
            with self.subTest(kind=kind, changes=changes), self.assertRaises(ValueError):
                build(kind, changes)

    def test_native_expressions_use_inputs_and_freecad_spelling(self):
        for kind in KINDS:
            profile = build(kind, {})
            inputs = input_map(profile)
            for node in profile.nodes:
                text = native(profile, node.expression)
                self.assertNotRegex(text, r"\bPI\b")
                for name in inputs:
                    self.assertNotRegex(text, r"\b%s\b" % re.escape(name))
            checks = validity_checks(profile)
            self.assertIn("Teeth == CreatedTeeth", checks)

    def test_belt_and_pulley_pitch_input_is_linear(self):
        profile = build("pulley", {"Pitch": 5})
        self.assertAlmostEqual(10*profile.value("linear_pitch"), 5)
        self.assertIn("(Pitch / pi)", native(profile, "SG_module*2"))

    def test_exact_areas_match_the_reference_profiles(self):
        belt = build("belt", {"Teeth": 40})
        self.assertAlmostEqual(trapezoid_area(belt.graph, 40), belt.graph.inner_area, places=10)
        pulley = build("pulley", {"Teeth": 30})
        self.assertAlmostEqual(trapezoid_area(pulley.graph, 30), pulley_area(pulley.graph), places=10)
        for kind in ("gear", "internal"):
            profile = build(kind, {"Teeth": 40})
            sampled = profile.teeth*polygon_area([(0, 0)] + tooth_outline(profile.graph, 400))
            self.assertAlmostEqual(drawn_area(profile.graph, 40)/sampled, 1, delta=5e-4)

    def test_module_scales_every_master_point(self):
        a = build("gear", {"Module": 1, "RootFillet": .1}).master_points()
        b = build("gear", {"Module": 2, "RootFillet": .2}).master_points()
        for key in a:
            # The dedendum has a constant 0.0508 mm term, so scaling is not exact.
            self.assertLess(math.dist((2*a[key][0], 2*a[key][1]), b[key]), .06)


if __name__ == "__main__":
    unittest.main()
