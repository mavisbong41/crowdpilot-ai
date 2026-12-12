import os
import unittest
from unittest.mock import patch

from planning.business import Brief, explain
from planning.optimizer import Proposal, RateCard, solve


class BriefTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_call_for_single_option_or_demo(self):
        with patch.dict(os.environ, PLANNING_MODEL="fixture"), patch("services.agent_steps.invoke") as run:
            for budget, demo in [(58000, False), (65000, True), (50000, False)]:
                quote = solve(Proposal(budget_minor=budget), RateCard())
                self.assertEqual((await explain(quote, demo, "ref"))["source"], "rules")
            run.assert_not_called()

    async def test_provider_contract_and_fallback(self):
        quote = solve(Proposal(budget_minor=65000), RateCard())
        with patch.dict(os.environ, PLANNING_MODEL="fixture"), patch("services.agent_steps.invoke") as run:
            run.side_effect = [Brief(emphasis="cost", evidence="base"),
                               Brief(emphasis="coverage", evidence="plus"), TimeoutError()]
            for expected in ["adk", "fallback", "fallback"]:
                reply = await explain(quote, False, "ref")
                self.assertEqual(reply, {"source": expected, "summary": "cost"})
                self.assertNotIn("budget", str(run.await_args.args[1]))
