import unittest

from planning.business import projection
from planning.optimizer import Demand, Proposal, RateCard, solve


class OptimizerTests(unittest.TestCase):
    def test_boundaries(self):
        for amount, selected, gap in [(650, "plus", 0), (580, "base", 0),
                                      (540, "base", 0), (500, None, 4000)]:
            result = solve(Proposal(budget_minor=amount * 100, objective="reserve"), RateCard())
            self.assertEqual(result["selected"], selected)
            self.assertEqual(result["budget_gap_minor"], gap)
            self.assertEqual([i["cost_minor"] for i in result["options"]], [54000, 64000])

    def test_infeasible_skips_quote(self):
        result = solve(Proposal(demand=Demand(available=4), budget_minor=65000), RateCard())
        self.assertEqual(result["trace"], ["capacity", "manual_review"])
        self.assertEqual(result["staff_gap"], 1)

    def test_business_input_is_minimal(self):
        data = projection(solve(Proposal(budget_minor=65000), RateCard()))
        self.assertEqual(data["selected"], "base")
        self.assertEqual(set(data), {"selected", "objective", "candidates"})
        self.assertEqual(set(data["candidates"][0]), {"id", "headcount", "reserve"})

    def test_against_brute_force(self):
        for staff in range(3, 9):
            for budget in range(42000, 70001, 500):
                for objective in ("min_cost", "reserve"):
                    proposal = Proposal(budget_minor=budget, demand=Demand(available=staff),
                                        objective=objective)
                    feasible = [n for n in range(staff + 1) if 5 <= n <= 6 and 4000 + n*10000 <= budget]
                    target = (min(feasible) if objective == "min_cost" else max(feasible)) if feasible else 0
                    result = solve(proposal, RateCard())
                    self.assertEqual(result["selected"], {0: None, 5: "base", 6: "plus"}[target])
