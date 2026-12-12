# CalIt2 ingress benchmark

Jon Hutchins (2006). [CalIt2 Building People Counts](https://doi.org/10.24432/C5NG78).
UCI Machine Learning Repository. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The original CalIt2.data is included unchanged. The replay contains extracted
inbound counts, predictions and derived statistics. This data retains its own license.

Run from the repository root with Python 3.12 in a virtual environment.

```sh
python -m pip install -r ml/requirements.txt
python ml/forecast.py
python -m unittest discover -s ml
```

Each timestamp ends a 30-minute interval. Flow 9 counts entries and 7 counts exits.
The forest uses time of day, weekday, weekend status and both streams at lags
1, 2, 3, 48 and 336, plus trailing three-hour means. For each target we assume
the previous interval's measurement is available. These are rolling one-step
predictions, not a full-day prediction made at midnight.

| Weeks | Role |
| --- | --- |
| 1 | Lag warm-up |
| 2–10 | Fit the forest and estimate the 95th percentile inbound threshold |
| 11–12 | Calibrate an absolute residual band targeting 90% marginal coverage |
| 13–15 | Frozen model evaluation, 1,008 half-hours |

Peak evaluation selects observations at or above the training threshold using
actual counts after prediction. It diagnoses misses and cannot trigger a live alert.
Temporal dependence and distribution shift preclude a coverage guarantee.
One building in 2005 cannot validate stadium risk, crowd density or interventions.
The mission agents do not consume these forecasts.

## Rolling diagnostics

Run `python ml/rolling.py` to rebuild the seven one-week evaluations (weeks 9–15).
For each fold the two preceding weeks calibrate the forest band. Earlier data
fits the model after one week of lag warm-up. The median baseline uses the same
half-hour and weekday over all weeks preceding each fold. The interval width is
measured after clipping its lower bound to zero. These diagnostics reuse known
history and overlap the fixed benchmark. They do not add new independent data.
