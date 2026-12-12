"""Integer arithmetic and bounded enumeration for a two-desk staffing scenario."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Demand(Contract):
    desk_a: int = Field(3, ge=1, le=50)
    desk_b: int = Field(2, ge=1, le=50)
    available: int = Field(6, ge=0, le=100)
    hours: int = Field(4, ge=1, le=12)


class Proposal(Contract):
    demand: Demand = Demand()
    budget_minor: int = Field(ge=0, le=100_000_000)
    objective: Literal["min_cost", "reserve"] = "min_cost"


class RateCard(Contract):
    version: str = "fixture-v1"
    hourly_minor: int = Field(2500, ge=0)
    fixed_minor: int = Field(4000, ge=0)


class Allocation(Contract):
    desk_a: int
    desk_b: int
    reserve: int
    hours: int

    @property
    def headcount(self):
        return self.desk_a + self.desk_b + self.reserve


def resources(demand: Demand):
    # Extra staff can only fill one optional relief position.
    for reserve in (0, 1):
        candidate = Allocation(desk_a=demand.desk_a, desk_b=demand.desk_b,
                               reserve=reserve, hours=demand.hours)
        if candidate.headcount <= demand.available:
            yield candidate


def quote(allocation: Allocation, rates: RateCard):
    return rates.fixed_minor + allocation.hours * allocation.headcount * rates.hourly_minor


def solve(proposal: Proposal, rates: RateCard):
    options = []
    trace = ["capacity"]
    for allocation in resources(proposal.demand):
        cost = quote(allocation, rates)
        options.append({
            "id": "plus" if allocation.reserve else "base",
            "headcount": allocation.headcount, "reserve": allocation.reserve,
            "cost_minor": cost, "balance_minor": proposal.budget_minor - cost,
            "feasible": cost <= proposal.budget_minor,
        })
    if options:
        trace.append("quote")
    feasible = [option for option in options if option["feasible"]]
    if not feasible:
        reason = "budget_gap" if options else "staff_gap"
        chosen = None
        trace.append("manual_review")
    elif len(feasible) == 1:
        reason, chosen = "only_feasible", feasible[0]
        trace.append("single_option")
    else:
        reason = proposal.objective
        chosen = feasible[-1] if reason == "reserve" else feasible[0]
        trace.append("compare")
    demand = proposal.demand
    return {
        "currency": "SGD", "rate_version": rates.version, "options": options,
        "selected": chosen["id"] if chosen else None, "reason": reason, "trace": trace,
        "staff_gap": max(0, demand.desk_a + demand.desk_b - demand.available),
        "budget_gap_minor": max(0, -options[0]["balance_minor"]) if options else None,
    }


def current_rates():
    # Aggregate synthetic contract, never employee pay data.
    return RateCard()
