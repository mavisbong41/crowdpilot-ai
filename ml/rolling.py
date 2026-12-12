"""Expanding-window diagnostics. These folds revisit known history."""
import json

import numpy as np
from sklearn.ensemble import RandomForestRegressor

from forecast import WEEK, ROOT, features, load

REPORT = ROOT.parent / "frontend/src/replay/rolling.json"


def folds():
    for week in range(9, 16):
        end = (week - 1) * WEEK
        yield week, end - 2 * WEEK, end, end + WEEK


def run():
    y, out = load()
    x = np.array([features(y, out, t) for t in range(WEEK, len(y))])
    results = []
    for week, train, start, end in folds():
        model = RandomForestRegressor(n_estimators=150, min_samples_leaf=5, random_state=41)
        model.fit(x[:train-WEEK], y[WEEK:train])
        pred = model.predict(x[train-WEEK:end-WEEK])
        calibration = abs(pred[:start-train] - y[train:start])
        radius = np.sort(calibration)[int(np.ceil(.9 * (len(calibration) + 1))) - 1]
        actual = y[start:end]
        mask = actual >= np.quantile(y[WEEK:train], .95, method="higher")
        forest = pred[start-train:]
        errors = abs(forest - actual)
        estimates = {
            "forest": forest, "last": y[start-1:end-1],
            "median": np.median(y[:start].reshape(-1, WEEK), axis=0),
        }
        results.append({
            "week": week, "peakCount": int(mask.sum()),
            "coverage": round(float(np.mean(errors <= radius)), 4),
            "peakCoverage": round(float(np.mean(errors[mask] <= radius)), 4) if mask.any() else None,
            "width": round(float(np.mean(forest + radius - np.maximum(0, forest - radius))), 3),
            "mae": {k: round(float(np.mean(abs(v - actual))), 3) for k, v in estimates.items()},
        })
    return results


if __name__ == "__main__":
    REPORT.write_text(json.dumps(run(), indent=2) + "\n")
