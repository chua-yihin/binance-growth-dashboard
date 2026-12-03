"""The fallback path: when the API fails, klines come from the zip archive and are labelled so."""

from datetime import date

from ingest import client, run


def test_fallback_used_when_api_fails(monkeypatch):
    def broken_api(*args, **kwargs):
        raise ConnectionError("simulated outage")

    zip_rows = [[1796083200000000, "1", "2", "0.5", "1.5", "10", 1796169599999999, "15", 3, "5", "7", "0"]]
    monkeypatch.setattr(client, "get_klines_api", broken_api)
    monkeypatch.setattr(client, "get_klines_zip", lambda *a, **k: zip_rows)
    df, src = run.fetch_symbol_klines(None, "BTCUSDT", date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3), False)
    assert src == "zip"
    assert df["source"].tolist() == ["data.binance.vision"]


def test_force_fallback_skips_api(monkeypatch):
    called = []
    monkeypatch.setattr(client, "get_klines_api", lambda *a, **k: called.append(1) or [])
    monkeypatch.setattr(client, "get_klines_zip", lambda *a, **k: [])
    _, src = run.fetch_symbol_klines(None, "BTCUSDT", date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3), True)
    assert src == "zip" and not called


def test_blocked_host_is_refused():
    import pytest

    with pytest.raises(ValueError):
        client._get(client.make_session(), "https://api.binance.com/api/v3/ping")
