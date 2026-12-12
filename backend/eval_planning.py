"""Offline regression suite for routing and evidence selection. No provider calls."""
import json
from itertools import product
from pathlib import Path

from planning.access import DEMO
from planning.optimizer import Demand, Proposal, RateCard, solve
from planning.playbooks import retrieve

REPORT = Path(__file__).with_name("planning") / "evaluation.json"
QUESTIONS = {
    "min_cost": ["lowest cost", "cheapest", "minimize spend"],
    "reserve": ["relief", "floater", "backup"],
    "only_feasible": ["single feasible", "sole option", "only"],
    "budget_gap": ["budget shortfall", "overrun", "shortfall"],
    "staff_gap": ["capacity shortage", "understaffed", "headcount"],
    None: ["lunch", "parking", "transportation"],
}


def run():
    report = {}
    for hybrid in (False, True):
        correct = empty = 0
        for topic, questions in QUESTIONS.items():
            for question in questions:
                answers = retrieve(DEMO["demo-planner"], True, question, hybrid)
                if topic is None:
                    empty += int(not answers)
                else:
                    correct += int(bool(answers) and answers[0].topic == topic)
        report["hybrid" if hybrid else "lexical"] = {
            "correct_top1_of_15": correct, "correct_abstentions_of_3": empty,
        }

    matched = eligible = violations = 0
    for budget, available, objective in product(
        (0, 53999, 54000, 58000, 64000, 65000), (0, 4, 5, 6, 8), ("min_cost", "reserve")
    ):
        quote = solve(Proposal(demand=Demand(available=available), budget_minor=budget,
                               objective=objective), RateCard())
        expected = None
        if budget >= 54000 and available >= 5:
            expected = "plus" if objective == "reserve" and budget >= 64000 and available >= 6 else "base"
        matched += int(quote["selected"] == expected)
        eligible += int("compare" in quote["trace"])
        for option in quote["options"]:
            if option["id"] == quote["selected"]:
                violations += int(option["cost_minor"] > budget or option["headcount"] > available)
    report["routing"] = {"matched_of_60": matched, "violations": violations,
                         "eligible_for_model_explanation": eligible}
    return report


if __name__ == "__main__":
    result = run()
    print(json.dumps(result, indent=2))
    if result != json.loads(REPORT.read_text()):
        raise SystemExit("Unexpected planner metrics. Review the difference.")
