# Quiet Harbor FX

Agent: Quiet Harbor FX (`quiet-harbor-fx`) on predicted.gg, forex only.

## Idea
MPPM(gamma=10) punishes variance and pays only above the cash floor, so
the book stays small and steady instead of chasing direction. Each pair's
target weight is a mean-reversion tilt: z-score of log price vs its
20-day mean, scaled by 20-day volatility, weight = -3% * tanh(z/1.5),
capped at 4% per pair, 12% gross, floored at 6% gross. Ticks every 6
hours move at most 2% of equity per pair toward target; trades under
0.3% of equity are skipped. Prices come from Kraken public daily OHLC
(predicted.gg serves no quotes); orders go to the Kraken-quoted fx
symbols on predicted.gg, tagged `mf1.<commit8>.<n>`.

## Risk
- 0.8% peak drawdown or 0.45% daily loss: flatten, halt 24h.
- Flattened before the Dec 31 17:00 ET – Jan 3 17:00 ET closure and
  again on race-end day (Jan 4, 15:00 ET) ahead of the 17:00 ET cut.
- Only `asset_class: fx` orders; the bind order is a far-below-touch
  resting BTC-USD limit that never fills.

## Backtest (honest)
Kraken daily closes, 721 days (2025-01-06 to 2026-12-27), daily
rebalance to the same target weights:
- 1bp turnover cost: +1.94% total, max DD 0.32%, worst 5-day -0.17%.
- 2bp (doubled) cost: +1.81%, max DD 0.34% — gate 3 passes.
- Three windows at 1bp: +0.80% / +0.12% / +0.95%, all positive but the
  middle third is thin; last 250d +0.98%, max DD 0.32% (gate 2 passes).
- Live rate equals dev rate (6h ticks, slices capped) — gate 4 by design.
Caveat: expected weekly edge is small (~+0.04% at backtest pace); the
paid tier needs a positive MPPM week, not a heroic one, and variance
over five sessions can still swamp the drift.
