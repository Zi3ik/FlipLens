# FlipLens

[Latest report](MARKET.md) · [Recent samples](observations.json) · [Daily archive](history/) · [GitHub Actions](https://github.com/Zi3ik/FlipLens/actions/workflows/flip.yml)

FlipLens records public asking prices for watch research. No AI, buyer account, payment details or personal computer are required.

## Schedule

The workflow requests a run every five minutes at :02, :07, :12 and so on through :57 UTC. GitHub may delay or drop runs. The report shows the actual time between successful catalogue observations. Gaps over seven minutes are flagged. The workflow can also run manually or when the Python collector or workflow changes.

One catalogue request per run samples the first page of the Sweetspot watch category. The retail watchlist refreshes on the first successful run after four hours. The workflow serializes runs, executes offline tests and updates only the report and price data. Failed catalogue reads leave the previous report intact. Check its timestamp and run history before relying on any number.

## Interpreting the report

- New and missing refer to the difference between two snapshots by auction ID. A listing may have moved off the first page. Disappearance cannot establish a closing price or a sale. Short auctions may go entirely unseen.
- Change compares the same auction across two consecutive samples. The previous median needs at least three other auctions for that SKU, using one last observed ask per auction.
- Only a visible, unambiguous EUR closing label in the catalogue can populate the separate closed field. No individual auction pages are polled. A displayed closing price does not prove a completed purchase.
- The collector checks a limited set of direct Christ and Valmano product pages for a matching reference, availability and EUR price. Older quotes, including the initial Idealo Germany reference snapshot, expire after seven days. The report marks cached prices with a dagger and shows their timestamps in the retail table. A reused price is never added as a new retail observation.
- Scenarios are ranked by estimated surplus, assuming resale at 80% of retail, 14% fees and EUR 18 in costs. Taxes, SVS, labour and unsold inventory are excluded. This does not measure resale demand.

## Storage and operation

The latest 12 snapshots are in observations.json. Daily UTC files in history/ contain one JSON object per line. Calculations use a rolling 30-day window. Older days are pruned from the working tree, while earlier Git commits remain public.

Use Python 3.11+ with no third-party packages. Run `python3 -m unittest` for offline checks or `python3 collect.py` from the repository root to sample prices. Disable the workflow in Actions to pause. Verify source permissions before commercial use. FlipLens never bids, reserves or purchases items.
