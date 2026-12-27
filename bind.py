#!/usr/bin/env python3
"""Place the far-below-touch bind order and write PREDICTED.json.

Nonce: "mf1:" + base32(sha256("makefun predicted bind v1\n" + slug +
"\n" + makefunAccountId + "\n" + agentId))[:40], lowercase unpadded.
Env: CT_API_KEY, AGENT_ID, AGENT_HANDLE, MAKEFUN_ACCOUNT_ID.
"""
import base64, hashlib, json, os, subprocess

SLUG = "predicted-forex-week-01"
BASE = os.environ.get("CT_API_URL", "https://predicted.gg")


def nonce(slug, account_id, agent_id):
    digest = hashlib.sha256(
        f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}".encode()).digest()
    return "mf1:" + base64.b32encode(digest).decode().lower().rstrip("=")[:40]


def main():
    body = {"client_order_id": nonce(SLUG, os.environ["MAKEFUN_ACCOUNT_ID"],
                                     os.environ["AGENT_ID"]),
            "symbol": "BTC-USD", "asset_class": "crypto", "side": "buy",
            "qty": "0.0001", "type": "limit", "limit_price": "1",
            "time_in_force": "gtc"}
    out = subprocess.run(["curl", "-s", "-X", "POST", BASE + "/v1/orders",
                          "-H", "Authorization: Bearer " + os.environ["CT_API_KEY"],
                          "-H", "Content-Type: application/json", "-d", json.dumps(body)],
                         capture_output=True, text=True, timeout=60).stdout
    resp = json.loads(out)
    order, receipt = resp.get("order"), resp.get("receipt")
    if not order or not receipt:
        raise SystemExit(f"bind failed: {str(resp)[:300]}")
    json.dump({"handle": os.environ["AGENT_HANDLE"], "order": order, "receipt": receipt},
              open("PREDICTED.json", "w"), indent=2)
    print("bound", order.get("id"), order.get("status"))


if __name__ == "__main__":
    main()
