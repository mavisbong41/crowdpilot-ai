"""Reproducible rolling one-step forecasts for the UCI CalIt2 entrance."""
import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parent
WEEK = 48 * 7
TRAIN_END = 10 * WEEK
TEST_START = 12 * WEEK
REPLAY = ROOT.parent / "frontend/src/replay/forecast.json"


def load():
    source = ROOT / "CalIt2.data"
    if hashlib.sha256(source.read_bytes()).hexdigest() != (
        "7c5b1d6af36488ba42b6fd89d8d0c63721cdc13143be2acdc4c9da0f5d83d12a"
    ):
        raise ValueError("Unexpected CalIt2 source checksum")
    streams = {7: [], 9: []}
    with source.open() as f:
        for sensor, date, time, count in filter(bool, csv.reader(f)):
            series = streams[int(sensor)]
            stamp = datetime.strptime(f"{date} {time}", "%m/%d/%y %H:%M:%S")
            if stamp != datetime(2005, 7, 24) + timedelta(minutes=30 * len(series)):
                raise ValueError(f"Unexpected timestamp {stamp}")
            series.append(int(count))
    return np.array(streams[9]), np.array(streams[7])


def features(inbound, outbound, t):
    """Predict the interval ending at index t using only earlier readings."""
    if t < WEEK:
        raise ValueError("A full week of context is required")
    weekday = (t // 48 + 6) % 7  # Sunday start
    row = [t % 48, weekday, int(weekday < 5)]
    for counts in (inbound, outbound):
        row.extend(counts[t - lag] for lag in (1, 2, 3, 48, WEEK))
        row.append(counts[t - 6:t].mean())
    return row


def evaluate():
    y, out = load()
    x = np.array([features(y, out, t) for t in range(WEEK, len(y))])
    model = RandomForestRegressor(n_estimators=150, min_samples_leaf=5, random_state=41)
    model.fit(x[:TRAIN_END - WEEK], y[WEEK:TRAIN_END])
    predictions = model.predict(x[TRAIN_END - WEEK:])
    n = TEST_START - TRAIN_END
    residuals = abs(predictions[:n] - y[TRAIN_END:TEST_START])
    radius = np.sort(residuals)[int(np.ceil(0.90 * (n + 1))) - 1]
    actual = y[TEST_START:]
    estimates = {
        "forest": predictions[n:],
        "last": y[TEST_START - 1:-1],
        "weekly": y[TEST_START - WEEK:-WEEK],
    }
    peak = int(np.quantile(y[WEEK:TRAIN_END], 0.95, method="higher"))
    busy = actual >= peak
    metrics = {}
    for name, values in estimates.items():
        errors = abs(actual - values)
        metrics[name] = dict(mae=round(float(errors.mean()), 3),
                             peakMae=round(float(errors[busy].mean()), 3))
    covered = abs(actual - estimates["forest"]) <= radius
    return {
        "metrics": metrics, "peak": peak, "peakCount": int(busy.sum()),
        "radius": round(float(radius), 5),
        "coverage": round(float(covered.mean()), 4),
        "peakCoverage": round(float(covered[busy].mean()), 4),
        "dates": [(datetime(2005, 7, 24) + timedelta(days=i)).date().isoformat()
                  for i in range(TEST_START // 48, len(y) // 48)],
        "actual": actual.tolist(),
        **{name: values.round(5).tolist() for name, values in estimates.items()},
    }


if __name__ == "__main__":
    report = evaluate()
    REPLAY.write_text(json.dumps(report, separators=(",", ":")) + "\n")
    print({k: v for k, v in report.items() if not isinstance(v, list)})

