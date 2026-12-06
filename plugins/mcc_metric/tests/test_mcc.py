import math
import unittest

from experimentlens.predictions import ConfusionCounts
from experimentlens_mcc import MccCalculator


class MccTests(unittest.TestCase):
    def test_hand_calculated(self):
        self.assertTrue(math.isclose(MccCalculator().calculate(ConfusionCounts(2, 1, 2, 0))["mcc"], 2/3))

    def test_zero_denominator(self):
        self.assertEqual(MccCalculator().calculate(ConfusionCounts(0, 0, 5, 0))["mcc"], 0.0)
