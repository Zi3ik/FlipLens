# FlipLens

[Latest report](MARKET.md) · [24-hour review](history/REVIEW.md) · [Recent samples](observations.json) · [Daily archive](history/) · [GitHub Actions](https://github.com/Zi3ik/FlipLens/actions/workflows/flip.yml)

FlipLens records public asking prices for watch research. No AI, buyer account, payment details or personal computer are required.

## Schedule

The workflow requests a run every five minutes at :02, :07, :12 and so on through :57 UTC. GitHub may delay or drop runs. The report shows the actual time between successful catalogue observations. Gaps over seven minutes are flagged. The workflow can also run manually or when collector code, retailers or the workflow change.

On the first sample or after a gap over seven minutes, the same job saves the first sample immediately and aims to take one more five minutes after the first started. This cannot recover missed auctions. The report counts runs with known triggers separately from samples. Older snapshots have no trigger metadata.

Each pass checks the first public watch page plus selected brand catalogues. It merges exact prices by auction ID. Only watch reference patterns are accepted from mixed brand pages. The shop list covers 42 models. Up to ten checks per sample prioritize active models, refreshing successful matches after four hours and retrying unavailable quotes after one hour. A failed refresh removes the model from current comparisons until the next successful check. The workflow serializes runs, executes offline tests and updates only the report and price data. Failed catalogue reads leave the previous report intact. Check its timestamp and run history before relying on any number.

## Interpreting the report

The 24-hour review joins the main and Google archives by auction ID. It uses the lowest sampled price of each lot and current available retail quotes. It shows how estimates change at 70%, 80% and 90% of retail. The lower-price check also tests 80% of the lowest quote recorded within seven days, including the initial German reference while it remains in range. It never revives a model without a valid current comparison. This is a retrospective screen with hindsight. Positive scenarios are neither verified profits nor necessarily achievable trades.

- New and missing refer to the difference between two snapshots by auction ID. A listing may have moved off the first page. Disappearance cannot establish a closing price or a sale. Short auctions may go entirely unseen.
- Change compares the same auction across two consecutive samples. The previous median needs at least three other auctions for that SKU, using one last observed ask per auction.
- Only a visible, unambiguous EUR closing label in the catalogue can populate the separate closed field. No individual auction pages are polled. A displayed closing price does not prove a completed purchase.
- The collector checks a limited set of direct Christ and Valmano product pages for a matching reference, availability and EUR price. Older quotes, including the initial Idealo Germany reference snapshot, expire after seven days. The report marks cached prices with a dagger and shows their timestamps in the retail table. A reused price is never added as a new retail observation.
- Break-even sale = (ask + €18) / 0.86. Scenarios are ranked by estimated surplus, assuming resale at 80% of retail, 14% fees and EUR 18 in costs. Taxes, SVS, labour and unsold inventory are excluded. This does not measure resale demand.

## Storage and operation

The latest 12 snapshots are in observations.json. Daily UTC files in history/ contain one JSON object per line. Calculations use a rolling 30-day window. Older days are pruned from the working tree, while earlier Git commits remain public.

Use Python 3.11+ with no third-party packages. Run `python3 -m unittest` for offline checks or `python3 collect.py` from the repository root to sample prices. Disable the workflow in Actions to pause. Verify source permissions before commercial use. FlipLens never bids, reserves or purchases items.

## Independent five-minute collector

The [Apps Script](google/Code.gs) samples the public watch category even when Actions is delayed. It has no GitHub credentials, payment integration or access to personal files. It keeps up to 180 compressed snapshots with a size cap. Its read-only endpoint serves only timestamps, auction IDs, references and EUR prices in cents. Repeated reads do not trigger requests to Sweetspot.

Activation requires installing the script in a standalone Google Apps Script project, running `install` once and authorizing the timer and external requests. Deploy as a web app running as owner with anonymous read access only for this public feed. Place the resulting Apps Script /exec URL in `google/feed.txt`. Without that file the GitHub importer stays off. Use `pause` to remove this project's sampling trigger. Archive the web deployment to disable reads.

When configured, GitHub imports the buffer at each successful scan. The report shows the backup's actual timing separately. Daily files named history/google-YYYY-MM-DD.jsonl retain unique backup timestamps for 30 days. Backup samples cover the first page only and stay separate from the broader main scan to avoid false disappearances. A delayed GitHub report can catch up only while the data remains in the buffer. Neither timer guarantees capture of every auction.
