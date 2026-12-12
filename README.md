# CrowdPilot AI

A decision-support prototype for event operators. Explore the errors of a
half-hour entrance forecast, then follow a simulated event through a multi-agent
planning workflow and review individual recommendations.

**[Forecast methodology](ml/README.md)** · [Training pipeline](ml/forecast.py) · [Mission runtime](backend/services/mission_runtime.py) · [API tests](backend/test/test_demo_api.py)

## Staffing and budget workspace

Run `docker compose up --build --wait` and visit [localhost:8088](http://127.0.0.1:8088)
for the standalone simulation. For the full local app, select **Staffing** after
starting the demo backend. Compare S$500, S$580 and S$650 budgets, switch
between company identities and check how a revision invalidates approval.

**[Demo script, architecture, evaluation and branch order](docs/PLANNING.md)** ·
[中文路线图](docs/AI_ENGINEER_ROADMAP.zh-CN.md)

## Try the forecast in two minutes

With Node.js 22 or newer, run the following from the repository root.

```sh
cd frontend
npm ci
npm run dev
```

Open [localhost:5173](http://localhost:5173) and select **Forecast lab**.
Drag the time slider, switch the comparison series, then select **Jump to
largest miss**. This view uses a checked-in evaluation artifact and works
without a backend, cloud account or API key.

## What the model learned

The random forest forecasts entries at one building entrance for the next
30 minutes. The last three weeks of the [UCI CalIt2 dataset](https://doi.org/10.24432/C5NG78)
were held out chronologically. Each forecast has access to prior measurements
through the preceding interval.

| Method | MAE across 1,008 intervals | MAE across 99 peaks |
| --- | ---: | ---: |
| Random forest | **2.106** | 9.869 |
| Previous interval | 2.258 | **8.343** |
| Same time last week | 2.555 | 11.071 |

Errors are measured in entries per half hour. The forest reduced overall MAE
by **6.7%** against persistence and **17.6%** against the weekly baseline.
At peaks (17+ actual entries), persistence won. The residual band calibrated
for 90% coverage covered 87.7% overall and just 29.3% at peaks. This is a
reason to investigate surge-specific models before using forecasts for alerts.

A separate rolling diagnostic over seven historical folds found mean weekly
MAE of 1.903 for the seasonal median, 1.938 for the forest and 2.208 for
persistence. The median slightly outperformed the forest in this comparison.
These folds reuse known history. Open **Rolling validation** in Forecast lab.

The replay and stadium planner are independent. The building data does not
validate stadium crowd risk. The map is illustrative and utilization is
expected attendance divided by venue capacity.

## Run the mission simulation

Keep the frontend running. In a second terminal, use Python 3.12 in a virtual
environment and run the following from the repository root.

```sh
cd backend
python -m pip install -r requirements.txt
# macOS or Linux
DEMO_MODE=true python -m uvicorn main:app --port 8000
```

In PowerShell, use these last two lines after installing dependencies.

```powershell
$env:DEMO_MODE = "true"
python -m uvicorn main:app --port 8000
```

Select **Execute Mission**, watch the handoffs and review each proposed action.
Demo mode uses scripted agent responses and in-memory decisions. Database-backed
CRUD endpoints require a configured database. No real-world action is dispatched.

## Mission architecture

```mermaid
flowchart LR
  UI[React dashboard] -->|POST start| API[FastAPI]
  API --> Runtime[Mission runtime]
  Runtime -->|WebSocket replay and updates| UI
  Runtime -->|Demo| Fixtures[Scripted scenario]
  Runtime -->|Live| F[Forecast] --> I[Incident] --> R[Resource] --> P[Operation plan]
  F & I & R & P --> Tools[ADK tools / MongoDB MCP]
  UI -->|Review decision| API
```

The live path uses Google ADK runners, Gemini and MongoDB MCP. It requires
provider credentials, MongoDB collections and a working MCP server. See
[environment settings](backend/.env.example) and the [MCP client](backend/mcp_tools/mongodb_mcp_client.py).
The live path depends on model availability and quotas. Mission state and
socket subscriptions are process-local. Run a single worker for the demo.
This prototype is for evaluation and human review only.

## Verification

From the repository root with the backend dependencies installed, run the
following to reproduce the model and exercise the API without cloud services.

```sh
python -m pip install -r ml/requirements.txt
python -m unittest discover -s ml
cd backend
python -m unittest test.test_stream test.test_demo_api
cd ../frontend
npm run build
```

The tests check feature cutoffs, baseline alignment, replay reproducibility,
background failures, WebSocket delivery, approvals and reconnection.

## License

[MIT](LICENSE) for code. Jon Hutchins (2006), CalIt2 Building People Counts,
UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See [data provenance and transformations](ml/README.md).
