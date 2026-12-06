"""Matthews correlation coefficient, distributed separately from the core."""

import math

from experimentlens import ConfusionCounts


class MccCalculator:
    name = "mcc"

    def calculate(self, counts: ConfusionCounts) -> dict[str, float]:
        numerator = counts.tp * counts.tn - counts.fp * counts.fn
        factors = ((counts.tp + counts.fp), (counts.tp + counts.fn),
                   (counts.tn + counts.fp), (counts.tn + counts.fn))
        denominator = math.sqrt(math.prod(factors))
        return {"mcc": numerator / denominator if denominator else 0.0}
