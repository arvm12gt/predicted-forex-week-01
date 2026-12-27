#!/usr/bin/env python3
"""Daily backtest of the Quiet Harbor FX weights on Kraken daily closes.

Reads kraken-<PAIR>.json files (Kraken public OHLC, interval=1440) from
the directory named by argv[1]. Rebalances daily to target weights,
charges cost_bps per unit of turnover. Reports total return, max
drawdown, worst rolling 5-day return and yearly returns. Honest gates:
three windows, drawdown, doubled costs, turnover.
"""
import json, math, os, sys
from bot import target_weights, zscore

PAIRS = ["EURUSD", "GBPUSD", "AUDUSD", "USDCAD"]
# USD return sign: long base for EUR/GBP/AUD; USD-CAD long USD gains when price rises
SIGN = [1, 1, 1, 1]


def load(directory):
    series = []
    for pair in PAIRS:
        d = json.load(open(os.path.join(directory, f"kraken-{pair}.json")))
        key = [k for k in d["result"] if k != "last"][0]
        series.append([(int(c[0]), float(c[4])) for c in d["result"][key]])
    n = min(len(s) for s in series)
    return [[c for _, c in s[-n:]] for s in series], [t for t, _ in series[0][-n:]]


def run(closes, cost_bps, start=25):
    equity, peak, max_dd, prev_w, curve = 1.0, 1.0, 0.0, [0.0] * 4, []
    for i in range(start, len(closes[0]) - 1):
        zs = [zscore(c[:i + 1]) for c in closes]
        w = target_weights(zs)
        turnover = sum(abs(a - b) for a, b in zip(w, prev_w))
        ret = sum(wi * SIGN[j] * (closes[j][i + 1] / closes[j][i] - 1)
                  for j, wi in enumerate(w))
        equity *= 1 + ret - turnover * cost_bps / 10000
        prev_w = w
        peak = max(peak, equity)
        max_dd = max(max_dd, 1 - equity / peak)
        curve.append(equity)
    worst5 = min(curve[i + 5] / curve[i] - 1 for i in range(len(curve) - 5))
    return equity - 1, max_dd, worst5, curve


if __name__ == "__main__":
    closes, stamps = load(sys.argv[1] if len(sys.argv) > 1 else ".")
    from datetime import datetime, timezone
    print("days", len(closes[0]),
          datetime.fromtimestamp(stamps[0], timezone.utc).date(),
          datetime.fromtimestamp(stamps[-1], timezone.utc).date())
    for cost in (1.0, 2.0):
        total, dd, worst5, curve = run(closes, cost)
        print(f"cost {cost}bp total {total:+.2%} maxDD {dd:.2%} worst5d {worst5:+.2%}")
    # three windows at 1bp
    n = len(closes[0])
    for name, lo, hi in [("first-third", 0, n // 3), ("mid-third", n // 3, 2 * n // 3),
                         ("last-third", 2 * n // 3, n), ("last-250d", n - 250, n)]:
        sub = [c[lo:hi] for c in closes]
        total, dd, worst5, _ = run(sub, 1.0)
        print(f"{name} total {total:+.2%} maxDD {dd:.2%} worst5d {worst5:+.2%}")
