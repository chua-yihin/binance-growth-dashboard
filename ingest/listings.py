"""New-listing and delisting detection by diffing two exchangeInfo snapshots.

Rules (same as the dbt model mart_new_listings / mart_delistings):
- New listing: status TRADING in the current snapshot and absent from the previous snapshot.
- Delisting: present in the previous snapshot and either gone from the current one,
  or moved from TRADING to BREAK.
"""

from __future__ import annotations

import itertools

import pandas as pd


def diff_snapshots(previous: pd.DataFrame, current: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (new_listings, delistings) as DataFrames.

    Both inputs need columns: symbol, status, base_asset, quote_asset.
    """
    prev = previous.set_index("symbol")
    curr = current.set_index("symbol")

    new_mask = (curr["status"] == "TRADING") & (~curr.index.isin(prev.index))
    new_listings = curr.loc[new_mask, ["status", "base_asset", "quote_asset"]].reset_index()

    gone = prev.loc[~prev.index.isin(curr.index), ["status", "base_asset", "quote_asset"]].reset_index()
    gone = gone.rename(columns={"status": "previous_status"})
    gone["new_status"] = "REMOVED"

    both = prev.index.intersection(curr.index)
    moved = (prev.loc[both, "status"] == "TRADING") & (curr.loc[both, "status"] == "BREAK")
    moved_syms = moved[moved].index
    to_break = pd.DataFrame(
        {
            "symbol": moved_syms,
            "previous_status": prev.loc[moved_syms, "status"].values,
            "base_asset": curr.loc[moved_syms, "base_asset"].values,
            "quote_asset": curr.loc[moved_syms, "quote_asset"].values,
            "new_status": "BREAK",
        }
    )
    delistings = pd.concat([gone, to_break], ignore_index=True)
    delistings = delistings[["symbol", "base_asset", "quote_asset", "previous_status", "new_status"]]
    return (
        new_listings.sort_values("symbol").reset_index(drop=True),
        delistings.sort_values("symbol").reset_index(drop=True),
    )


def new_listings_since_start(history: pd.DataFrame) -> pd.DataFrame:
    """Walk every consecutive pair of snapshots and collect new listings with their first date.

    `history` holds all exchangeInfo snapshots (column snapshot_date). The first snapshot
    is the baseline, so nothing is flagged on it.
    """
    dates = sorted(history["snapshot_date"].unique())
    found = []
    for prev_d, curr_d in itertools.pairwise(dates):
        new, _ = diff_snapshots(
            history[history["snapshot_date"] == prev_d], history[history["snapshot_date"] == curr_d]
        )
        new["listing_date"] = curr_d
        found.append(new)
    if not found:
        return pd.DataFrame(columns=["symbol", "status", "base_asset", "quote_asset", "listing_date"])
    out = pd.concat(found, ignore_index=True)
    # A symbol could be removed and re-listed later; keep its first listing.
    return out.sort_values("listing_date").drop_duplicates("symbol", keep="first").reset_index(drop=True)
