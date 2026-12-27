#!/usr/bin/env python3
"""Quiet Harbor FX: small mean-reversion basket on predicted.gg forex.

Four Kraken-quoted majors, target weight per pair from the z-score of the
log price against its 20-day mean, scaled by 20-day volatility. Gross
exposure is capped near 12% of equity and floored near 6% so the race
records steady activity; slices are at most 2% of equity per tick.
Hard stops: 0.8% peak drawdown or 0.45% daily loss flatten everything.
The book is flattened before the New Year closure and before the race end.
Only asset_class "fx" orders are ever sent, tagged mf1.<commit8>.<n>.
"""
import json, math, os, subprocess, sys, time
from datetime import datetime, timezone

BASE = os.environ.get("CT_API_URL", "https://predicted.gg")
KEY = os.environ.get("CT_API_KEY", "")
COMMIT8 = os.environ.get("RACE_COMMIT8", "00000000")
STATE_PATH = os.environ.get("BOT_STATE", "bot-state.json")
PAIRS = [  # symbol, kraken pair, usd value of one unit at price p
    ("EUR-USD.KRAKEN", "EURUSD", lambda p: p),
    ("GBP-USD.KRAKEN", "GBPUSD", lambda p: p),
    ("AUD-USD.KRAKEN", "AUDUSD", lambda p: p),
    ("USD-CAD.KRAKEN", "USDCAD", lambda p: 1.0),
]
CAP_PAIR, CAP_GROSS, FLOOR_GROSS = 0.04, 0.12, 0.06
SLICE, MIN_TRADE = 0.02, 0.003
CLOSE_START = datetime(2026, 12, 31, 20, 0, tzinfo=timezone.utc)  # flatten pre-holiday
REOPEN = datetime(2027, 1, 3, 22, 0, tzinfo=timezone.utc)
FLATTEN_AT = datetime(2027, 1, 4, 20, 0, tzinfo=timezone.utc)  # 15:00 ET race day


def api(method, path, body=None):
    cmd = ["curl", "-s", "-X", method, BASE + path,
           "-H", "Authorization: Bearer " + KEY, "-H", "Content-Type: application/json"]
    if body is not None:
        cmd += ["-d", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    return json.loads(out) if out.strip() else {}


def kraken_closes(pair):
    out = subprocess.run(["curl", "-s",
        f"https://api.kraken.com/0/public/OHLC?pair={pair}&interval=1440"],
        capture_output=True, text=True, timeout=60).stdout
    result = json.loads(out)["result"]
    key = [k for k in result if k != "last"][0]
    return [float(c[4]) for c in result[key]]


def zscore(closes, window=20):
    logs = [math.log(c) for c in closes[-window - 1:]]
    mean = sum(logs[:-1]) / window
    rets = [logs[i + 1] - logs[i] for i in range(len(logs) - 1)]
    vol = math.sqrt(sum(r * r for r in rets) / len(rets)) or 1e-6
    return (logs[-1] - mean) / (vol * math.sqrt(window / 2))


def target_weights(zs):
    w = [max(-CAP_PAIR, min(CAP_PAIR, -0.03 * math.tanh(z / 1.5))) for z in zs]
    gross = sum(abs(x) for x in w)
    if gross > CAP_GROSS:
        w = [x * CAP_GROSS / gross for x in w]
    elif gross < FLOOR_GROSS:
        if gross < 1e-9:
            w = [0.02, 0.02, 0.02, -0.02]
        else:
            for _ in range(8):  # scale up, clip, redistribute the shortfall
                g = sum(abs(x) for x in w)
                if g >= FLOOR_GROSS - 1e-9:
                    break
                room = [CAP_PAIR - abs(x) for x in w]
                add = min(FLOOR_GROSS - g, sum(room))
                w = [x + (add * r / sum(room)) * (1 if x >= 0 else -1)
                     for x, r in zip(w, room)]
    return w


def load_state():
    try:
        return json.load(open(STATE_PATH))
    except Exception:
        return {"seq": 0, "peak": 100000.0, "day": "", "day_start": 100000.0, "halt_until": 0}


def save_state(s):
    json.dump(s, open(STATE_PATH, "w"))


def positions():
    d = api("GET", "/v1/positions")
    items = d.get("items") or d.get("positions") or []
    pos = {}
    for it in items:
        qty = float(it.get("qty") or it.get("quantity") or 0)
        if str(it.get("side", "")).lower() == "short":
            qty = -abs(qty)
        pos[it.get("symbol")] = qty
    return pos


def place(state, symbol, side, qty):
    state["seq"] += 1
    body = {"client_order_id": f"mf1.{COMMIT8}.{state['seq']}", "symbol": symbol,
            "asset_class": "fx", "side": side, "qty": f"{qty:.8f}".rstrip("0").rstrip("."),
            "type": "market", "time_in_force": "gtc"}
    resp = api("POST", "/v1/orders", body)
    order = resp.get("order") or resp
    print(symbol, side, body["qty"], order.get("status"), order.get("filled_qty"),
          resp.get("code", ""))
    save_state(state)
    return order


def flatten(state, pos):
    for symbol, _, _ in PAIRS:
        qty = pos.get(symbol, 0.0)
        if abs(qty) > 1e-9:
            place(state, symbol, "sell" if qty > 0 else "buy", abs(qty))
            time.sleep(2)


def tick():
    state = load_state()
    now = datetime.now(timezone.utc)
    acct = api("GET", "/v1/account")
    equity = float(acct.get("equity") or 100000)
    today = now.date().isoformat()
    if state["day"] != today:
        state["day"], state["day_start"] = today, equity
    state["peak"] = max(state["peak"], equity)
    pos = positions()
    print("equity", equity, "positions", pos, "seq", state["seq"])
    if CLOSE_START <= now < REOPEN or now >= FLATTEN_AT:
        flatten(state, pos); save_state(state); return
    if equity < state["peak"] * (1 - 0.008) or equity < state["day_start"] * (1 - 0.0045):
        flatten(state, pos); state["halt_until"] = time.time() + 86400
        save_state(state); print("risk flatten"); return
    if time.time() < state.get("halt_until", 0):
        save_state(state); print("halted"); return
    closes = [kraken_closes(p) for _, p, _ in PAIRS]
    zs = [zscore(c) for c in closes]
    weights = target_weights(zs)
    print("z", [round(z, 2) for z in zs], "w", [round(w, 4) for w in weights])
    for (symbol, _, usd), c, w in zip(PAIRS, closes, weights):
        price, unit = c[-1], usd(c[-1])
        cur_usd = pos.get(symbol, 0.0) * unit
        diff = w * equity - cur_usd
        if abs(diff) < MIN_TRADE * equity:
            continue
        trade_usd = max(-SLICE * equity, min(SLICE * equity, diff))
        qty = abs(trade_usd) / unit
        place(state, symbol, "buy" if trade_usd > 0 else "sell", qty)
        time.sleep(2)
    save_state(state)


def status():
    print(json.dumps(api("GET", "/v1/account"))[:400])
    print("positions", positions())
    d = api("GET", "/v1/orders?limit=100")
    items = d.get("items") or d.get("orders") or []
    fills = [o for o in items if float(o.get("filled_qty") or 0) > 0]
    print("orders", len(items), "fills", len(fills),
          [o.get("client_order_id") for o in fills])


if __name__ == "__main__":
    (status if len(sys.argv) > 1 and sys.argv[1] == "status" else tick)()
