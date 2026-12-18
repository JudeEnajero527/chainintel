"""A stale snapshot is returned at once and refreshed in the background."""
import json
import time
from datetime import datetime, timedelta, timezone


def test_stale_snapshot_served_then_refreshed(database, monkeypatch):
    import chainintel_core as cc, db
    eng = cc.RiskEngine()
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    stale = {t: {"ticker": t, "price": 1.0, "assessed_at": old} for t in cc.ASSETS}
    with db.connect() as conn:
        conn.execute("INSERT INTO snapshots (created, payload) VALUES (?, ?)",
                     ((datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(), json.dumps(stale)))
    calls = []
    for name in ("get_all_prices", "_llama_history", "_llama_supply", "_sentiment_model"):
        monkeypatch.setattr(eng, name, lambda *a, **k: None)
    def fake_assess(t, with_sentiment=True):
        calls.append(t); time.sleep(0.05)
        return {"ticker": t, "price": 1.0, "assessed_at": datetime.now(timezone.utc).isoformat()}
    monkeypatch.setattr(eng, "assess", fake_assess)
    cc.RiskEngine.assess_all.cache_clear()

    t0 = time.time()
    first = eng.assess_all()
    assert time.time() - t0 < 0.5                       # returned the stale snapshot immediately
    assert all(d["assessed_at"] == old for d in first.values())
    for _ in range(100):                                # background refresh finishes and saves
        if not eng._refreshing and calls:
            break
        time.sleep(0.05)
    assert set(calls) == set(cc.ASSETS)
    fresh = eng.assess_all()
    assert all(d["assessed_at"] != old for d in fresh.values())
