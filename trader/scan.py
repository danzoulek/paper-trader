"""Pre-market scan: pick extra symbols for the day's live trading.

The scheduled pre-market task runs Daniel's saved Robinhood scan (stocks in
an uptrend: 20-day average above the 50-day, price above the 20-day, $1-$200,
10-day average volume over 3M, market cap over $1B), saves the raw result to
a JSON file, and runs:

    python -m trader.scan --scan scan.json --holdings holdings.json

This keeps the top `scan.max_new` names by today's pre-market move (only
names that are up), plus any earlier scan pick still held so the bot can
exit it on its own signal, and writes them to `scan.symbols` in
config.json. `trader.plan` trades `symbols` + `scan.symbols` with the same
strategy and the same hard limits.
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

from .market_hours import NY

ROOT = Path(__file__).resolve().parent.parent


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pick(rows, core, held, previous, max_new, min_price=1.0, max_price=200.0):
    """Return (new scan list, ranked candidates used)."""
    ranked = []
    for r in rows:
        sym = (r.get("ticker") or "").upper()
        cols = r.get("columns", {})
        price, change = _num(cols.get("Last")), _num(cols.get("% Change"))
        if not sym or sym in core or price is None or change is None:
            continue
        if not (min_price <= price <= max_price) or change <= 0:
            continue
        ranked.append((change, sym))
    ranked.sort(reverse=True)
    top = [s for _, s in ranked[:max_new]]
    keep = [s for s in previous if s in held and s not in core]
    return sorted(set(top) | set(keep)), ranked


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scan", required=True, help="raw run_scan JSON from the Robinhood connector")
    ap.add_argument("--holdings", required=True)
    ap.add_argument("--config", default=str(ROOT / "config.json"))
    a = ap.parse_args()
    cfg_path = Path(a.config)
    cfg = json.loads(cfg_path.read_text())
    scan_cfg = cfg.setdefault("scan", {"enabled": True, "max_new": 10, "symbols": []})
    body = json.loads(Path(a.scan).read_text())
    rows = body.get("data", body).get("result", body).get("results", [])
    held = set(json.loads(Path(a.holdings).read_text()).get("positions", {}))
    previous = scan_cfg.get("symbols", [])
    new, ranked = pick(rows, set(cfg["symbols"]), held, previous, scan_cfg.get("max_new", 10))
    scan_cfg["symbols"] = new
    scan_cfg["updated"] = datetime.now(NY).isoformat(timespec="seconds")
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n")
    added, dropped = sorted(set(new) - set(previous)), sorted(set(previous) - set(new))
    print(f"Scan matched {len(rows)}; {len(ranked)} up pre-market; list: {', '.join(new) or 'none'}")
    print(f"Added: {', '.join(added) or 'none'}; dropped: {', '.join(dropped) or 'none'}")


if __name__ == "__main__":
    main()
