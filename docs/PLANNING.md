# Planning workspace

Two staffed desks need at least three and two people for four hours. The sample
contract bills S$25 per person-hour plus S$40 per shift. A separate relief
position is optional. This is a simulation with synthetic contract data.

## Try it locally

From the repository root with Docker Compose, run `docker compose up --build --wait`.
Open [the workspace](http://127.0.0.1:8088). Stop it with `docker compose down`.
The local volume retains simulation records. The image bundles the planning UI,
rules and sample handbook. The Compose sandbox binds to loopback and exposes
synthetic identities. Never expose demo credentials to a shared network.

Alternatively use the [full demo](../README.md#run-the-mission-simulation) and
select **Staffing** in the dashboard. Run the frontend and backend from this
same branch. For Windows, use two PowerShell terminals with Python 3.12 and Node 22.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEMO_MODE="true"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm ci
npm run dev
```

1. Start as Mei. At S$650 change the objective to prefer relief. Both quotes
   fit and the S$640 option includes one extra person. **Explain choice**
   shows the rule and a versioned handbook passage.
2. Try S$500. The S$40 gap blocks submission. At S$580 only S$540 fits.
   Set staff available to four and verify the capacity check skips pricing.
3. Restore six staff and submit. Switch to Lee. The other company cannot
   read the submitted plan. Switch to Alex to review and approve.
4. Return to Mei and submit a revision. The previous approval no longer
   applies. Approve again as Alex. Sam can now simulate once and see a
   persistent receipt. No actual staff assignment, message or payment occurs.

## Components and trust boundaries

| Component | Decision | Access |
| --- | --- | --- |
| Resource function | Enumerate minimum and relief allocations | Desk requirements, hours and total supply |
| Quote service | Integer-cent costs, feasibility and objective | Synthetic rate card and candidate headcounts |
| Retrieval | Scope by company and venue before ranking | Active passages in the server-controlled corpus |
| Optional ADK planner | Classify explanation emphasis and cite an allowed candidate | Objective, candidate IDs, headcounts, relief flags and reference ID |
| Reviewer | Approve or reject a pending version | Same-venue proposal, quote and history |
| Executor | Simulate an approved version | Option ID, timeline and receipt, no detailed budget |

The backend validates the planner's constrained response against the solver.
The model cannot set prices, authorize an action or write data. Missing evidence
produces a manual-review message. Demo explanations use templates. The solver
does not estimate wait-time savings. The rate card and available counts are
synthetic and do not represent live inventory.

The separate `workspace:app` entrypoint exposes only planning routes. It denies
anonymous requests by default. Configure PLANNING_IDENTITIES as a server-side
JSON mapping of SHA-256 token digests to objects with tenant, venue, subject
and role (planner, reviewer or executor). Provision unique high-entropy random
tokens outside the repository and send them as bearer credentials over TLS.
The UI holds the active token in memory. Restart processes for environment
rotations. Use a real identity provider before a company deployment.

For standalone API testing use `python -m uvicorn workspace:app --port 8000`
in backend and open the frontend at /#planning. PLANNING_CORPUS points to a
trusted server-side JSON file matching [the fixture](../backend/planning/demo_playbooks.json).
Only the Python installation with full backend dependencies supports the optional
PLANNING_MODEL and provider credentials. The Docker sandbox has no provider SDK.
The legacy dashboard API (`main:app`) is a development surface. Its mission,
MongoDB, WebSocket and legacy approval routes are outside the planning
authorization boundary. Do not expose them as multi-tenant endpoints.

SQLite stores immutable proposal snapshots, state changes and simulation
receipts. The server checks tenant, venue, author, revision, content digest,
30-minute expiry, rate version and role in a write transaction. Concurrent
retries return the same receipt. Only simulation is implemented. No guarantee
is made about exactly-once execution in an external system. Use one application
instance and a persistent disk. Back up the database before upgrading, stop
writes, and restore a matched application image and snapshot for rollback.
The audit table is local history, not a tamper-proof external ledger.

Planning request logs include a generated request ID, route template, method,
status and latency. Do not enable body or authorization header capture. The
request identifier also appears in X-Request-ID.

## Reproduce the evaluation

From backend, run `python eval_planning.py`. The [checked-in report](../backend/planning/evaluation.json)
covers 60 synthetic budget, supply and objective combinations. All match the
fixture oracle. Eight qualify for an optional model explanation. This count
does not measure provider savings. The retrieval diagnostic compares lexical
ranking to a combination of lexical scoring and cosine similarity on curated
binary intent features. On 15 hand-authored questions top-1 matches rise from
7 to 15. Both abstain on three unrelated questions. The examples overlap
the development vocabulary. These are regression fixtures, not independent
evidence of generalization or neural embedding quality.

Run the explicit suites in [CI](../.github/workflows/checks.yml). Browser tests
start temporary loopback services, use their own database and exercise widths
1280 and 390. With the backend virtual environment activated and dependencies
installed, run `npx playwright install chromium` then `npx playwright test`
inside frontend. Never use live credentials for these tests.

## Branch review order

Each branch includes its predecessors. Compare adjacent branches to review
one feature at a time. Use the final branch for integration testing.

| Branch suffix under feat/ | Scope |
| --- | --- |
| footfall-forecast-replay | Existing baseline |
| agent-contracts | ADK session and DTO boundaries |
| tenant-workspaces | Server-controlled identity and data scope |
| resource-budget-planner | Solver, quote, selective explanation |
| approval-audit | Revisions, independent decisions and receipts |
| planning-console | React and browser journeys |
| grounded-playbooks | Scoped evidence and abstention |
| forecast-validation | Seven rolling forecast diagnostics |
| agent-evals | Routing, retrieval and provider fallback regression |
| workspace-delivery | Container, telemetry, operator guide and CI smoke tests |

The [original roadmap](AI_ENGINEER_ROADMAP.zh-CN.md) remains a design baseline.
Open items include live provider integration tests, OIDC, tenant-scoped legacy
MCP and WebSocket access, independent labeled evaluations, cloud rollout,
retention automation and distributed tracing. Computer vision, partner A2A
and fine-tuning remain optional research projects.
