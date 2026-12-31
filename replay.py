"""Replay fictional one-minute samples against the lab ARM alert."""
import argparse
import json
from collections import deque
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from statistics import mean

TEMPLATE = Path(__file__).with_name("azuredeploy.json")
START = datetime(2026, 3, 3, 8, 0, tzinfo=timezone.utc)
CPU = [15, 98, 18, 19, 20, 92, 94, 90, 93, 91, 87, 30, 25, 20, 21, 17]


def policy(path):
    resources = json.loads(path.read_text(encoding="utf-8"))["resources"]
    alert, = [r["properties"] for r in resources if r["type"] == "Microsoft.Insights/metricAlerts"]
    rule, = alert["criteria"]["allOf"]
    if not (alert["enabled"] and alert["autoMitigate"] and
            alert["evaluationFrequency"] == "PT1M" and alert["windowSize"] == "PT5M" and
            rule["metricName"] == "Percentage CPU" and rule["timeAggregation"] == "Average" and
            rule["operator"] == "GreaterThan" and rule["criterionType"] == "StaticThresholdCriterion"):
        raise ValueError("Only the lab's stateful five-minute average rule is supported")
    return percent(rule["threshold"])


def percent(value):
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 100:
        raise ValueError("Expected a percentage from 0 to 100")
    return value


def replay(samples, threshold):
    percent(threshold)
    window = deque(maxlen=5)
    active = False
    healthy = 0
    for i, cpu in enumerate(samples):
        time = START + timedelta(minutes=i)
        if cpu is None:
            # Missing data cannot count towards recovery in this exercise.
            window.clear()
            healthy = 0
        else:
            window.append(percent(cpu))
        average = mean(window) if len(window) == 5 else None
        if average is None:
            state = "NO DATA" if cpu is None else "WARMUP"
        elif average > threshold:
            state = "ACTIVE" if active else "FIRED"
            active, healthy = True, 0
        elif active:
            healthy += 1
            if healthy == 3:
                state, active = "RESOLVED", False
            else:
                state = f"RECOVERY {healthy}/3"
        else:
            state = "OK"
        yield dict(utc=time.isoformat(), cpu=cpu, average=average, state=state, active=active)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, default=TEMPLATE)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    threshold = policy(args.template)
    rows = list(replay(CPU, threshold))
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f"UTC    CPU   5m avg   State  (threshold > {threshold}%)")
        for r in rows:
            avg = "-" if r["average"] is None else f"{r['average']:.1f}"
            print(f"{r['utc'][11:16]}  {r['cpu']:3}   {avg:>6}   {r['state']}")
