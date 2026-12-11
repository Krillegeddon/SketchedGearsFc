import math
import unittest

from freecad.sketchedgears.model import GearSpec, profile, expression


class ProfileTests(unittest.TestCase):
    def test_metric_size_and_closed_polygon(self):
        for teeth in (8, 16, 24, 32):
            spec = GearSpec(teeth=teeth, fillet=.05)
            _, points = profile(spec)
            self.assertEqual(len(points) % teeth, 0)
            radii = [math.hypot(*p[:2]) for p in points]
            self.assertAlmostEqual(max(radii), (teeth + 2) / 2, places=10)
            # Root fillets round polygon corners; the sector boundary remains
            # exactly on the nominal root circle.
            self.assertAlmostEqual(math.hypot(*points[0][:2]), teeth / 2 - 1.25, places=10)
            area = 0
            for i, p in enumerate(points):
                q = points[(i+1) % len(points)]
                self.assertGreater(math.dist(p[:2], q[:2]), 1e-8)
                area += p[0]*q[1] - p[1]*q[0]
            self.assertGreater(area, 0)

    def test_module_scales_every_point_when_fillet_scales(self):
        _, a = profile(GearSpec())
        _, b = profile(GearSpec(module=2, fillet=.3))
        for p, q in zip(a, b):
            self.assertAlmostEqual(2*p[0], q[0], places=10)
            self.assertAlmostEqual(2*p[1], q[1], places=10)

    def test_pressure_angle_and_backlash_change_the_profile(self):
        _, a = profile(GearSpec())
        for spec in (GearSpec(pressure_angle=25), GearSpec(backlash=.1)):
            _, b = profile(spec)
            self.assertEqual(len(a), len(b))
            self.assertGreater(max(math.dist(p[:2], q[:2]) for p, q in zip(a,b)), .01)

    def test_invalid_inputs_fail_before_cad_mutations(self):
        for changes in ({"teeth":7}, {"teeth":33}, {"teeth":24.5}, {"teeth":True}, {"module":0},
                        {"module":float("nan")}, {"pressure_angle":45},
                        {"backlash":-1}, {"backlash":10}, {"fillet":10}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                profile(GearSpec(**changes))

    def test_expression_adapter_keeps_units_and_references(self):
        self.assertEqual(expression("SG_module*SG_teeth"), "Module*Teeth")
        self.assertEqual(expression("PI * (1 rad) + SG_root_phi"), "pi * (1 rad) + SG_root_phi")


if __name__ == "__main__":
    unittest.main()
