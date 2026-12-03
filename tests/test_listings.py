from datetime import date

import pandas as pd

from ingest.listings import diff_snapshots, new_listings_since_start


def snap(rows, day=None):
    df = pd.DataFrame(rows, columns=["symbol", "status", "base_asset", "quote_asset"])
    if day is not None:
        df["snapshot_date"] = day
    return df


YESTERDAY = snap(
    [
        ("BTCUSDT", "TRADING", "BTC", "USDT"),
        ("ETHUSDT", "TRADING", "ETH", "USDT"),
        ("GONEUSDT", "TRADING", "GONE", "USDT"),
        ("SLEEPUSDT", "BREAK", "SLEEP", "USDT"),
    ]
)
TODAY = snap(
    [
        ("BTCUSDT", "TRADING", "BTC", "USDT"),
        ("ETHUSDT", "BREAK", "ETH", "USDT"),  # moved to BREAK -> delisting
        ("SLEEPUSDT", "TRADING", "SLEEP", "USDT"),  # resumed, was already known -> not new
        ("NEWUSDT", "TRADING", "NEW", "USDT"),  # brand new and trading -> new listing
        ("PREUSDT", "BREAK", "PRE", "USDT"),  # brand new but not trading yet -> not new
    ]
)


def test_new_listing_needs_trading_and_absent_yesterday():
    new, _ = diff_snapshots(YESTERDAY, TODAY)
    assert new["symbol"].tolist() == ["NEWUSDT"]


def test_delistings_cover_removed_and_break():
    _, gone = diff_snapshots(YESTERDAY, TODAY)
    got = dict(zip(gone["symbol"], gone["new_status"], strict=True))
    assert got == {"ETHUSDT": "BREAK", "GONEUSDT": "REMOVED"}


def test_already_break_symbol_that_disappears_is_still_reported():
    _, gone = diff_snapshots(snap([("X", "BREAK", "X", "USDT")]), snap([]))
    assert gone.iloc[0]["previous_status"] == "BREAK"
    assert gone.iloc[0]["new_status"] == "REMOVED"


def test_identical_snapshots_have_no_changes():
    new, gone = diff_snapshots(YESTERDAY, YESTERDAY)
    assert new.empty and gone.empty


def test_first_snapshot_is_baseline_only():
    hist = snap([("BTCUSDT", "TRADING", "BTC", "USDT")], date(2026, 12, 1))
    assert new_listings_since_start(hist).empty


def test_listing_date_is_first_day_seen_and_gaps_use_previous_snapshot():
    d1, d2, d4 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 4)  # 3 Dec missing
    hist = pd.concat(
        [
            snap([("BTCUSDT", "TRADING", "BTC", "USDT")], d1),
            snap([("BTCUSDT", "TRADING", "BTC", "USDT"), ("AUSDT", "TRADING", "A", "USDT")], d2),
            snap(
                [
                    ("BTCUSDT", "TRADING", "BTC", "USDT"),
                    ("AUSDT", "TRADING", "A", "USDT"),
                    ("BUSDT", "TRADING", "B", "USDT"),
                ],
                d4,
            ),
        ]
    )
    out = new_listings_since_start(hist).set_index("symbol")["listing_date"].to_dict()
    assert out == {"AUSDT": d2, "BUSDT": d4}
