# FlipLens

[Latest price report](MARKET.md) · [30-day observations](observations.json) · [Run history](https://github.com/Zi3ik/FlipLens/actions/workflows/flip.yml)

FlipLens records public EUR watch offers for price research. The Python collector runs on GitHub Actions at minute 17 of every fourth UTC hour, on demand and on changes to the collector or workflow. Runs can be delayed. No personal computer, AI model, API subscription, customer login or payment information is needed.

## Reading the report

- Each run samples the first page of the Sweetspot watch catalogue. Only identifiable EUR cards are included. Prices can change before a report is saved. Neither a missing listing nor the last observed price proves a sale.
- Austrian retail prices come from a short list of direct Christ and Valmano product pages. The collector requires an exact model match in the product name, an in-stock offer and a EUR price. Retail coverage is limited. An empty cell means no usable observation.
- Previously observed quotes can be reused for up to seven days. The report labels cached data and its date. The initial reference snapshot is from Idealo Germany product pages linked in sources.json. A cached price is never counted again as a fresh observation.
- A scenario is shown only when the model also has a recent retail quote. Assumptions are 80% of retail, 14% fees and EUR 18 for shipping, packaging and return risk. Taxes, insurance, labour and unsold stock are excluded. This is a sensitivity estimate. Completed sales are not measured.
- To avoid overweighting repeated observations, the auction baseline uses one observation per other auction ID and requires three independent lots. The JSON file retains 30 days. Older commits remain public in Git history.

## Operation

Run with Python 3.11 or newer from the project root using `python3 collect.py`. No dependencies are required. The collector writes only MARKET.md and observations.json. To pause, disable the FlipLens price log workflow in Actions. Check the original product and applicable site permissions before any commercial use. No checkout, bidding or reservation is implemented.
