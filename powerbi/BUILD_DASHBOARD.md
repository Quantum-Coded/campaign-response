# Build the Power BI dashboard (.pbix)

The `.pbix` file is **not in this repo yet**. The CSVs in `powerbi/data/` are produced by
`python src/export_powerbi.py`. The PNGs in `powerbi/preview/` are matplotlib previews, not Power BI.

## 1. Load data (about 5 minutes)
1. Open Power BI Desktop > **Get data** > **Text/CSV**.
2. Load each file in `powerbi/data/`:
   `leads_clean.csv`, `response_by_contact_channel.csv`, `response_by_job.csv`,
   `response_by_age_band.csv`, `response_by_calls_in_campaign.csv`, `decile_lift.csv`.
3. In Power Query, check `response_rate`, `lift`, `cum_responders_pct` are Decimal number. Close & Apply.
4. Sort columns: in Data view select `response_by_age_band[age_band]` > Sort by column is fine as text order.
   For `response_by_calls_in_campaign[campaign_bucket]`, add a column `sort_key = IF([campaign_bucket]="10+",10,VALUE([campaign_bucket]))` and use **Sort by column** = `sort_key`.

## 2. Measures (on `leads_clean`)
```
Leads = COUNTROWS(leads_clean)
Responders = SUM(leads_clean[y])
Response Rate = DIVIDE([Responders], [Leads])
```
Format `Response Rate` as percentage.

## 3. Page 1 - "Campaign overview"
- 3 Card visuals: `Leads`, `Responders`, `Response Rate`.
- Clustered bar: `response_by_contact_channel` - Axis `contact`, Values `response_rate`. Title: "Response rate by contact type (cellular / telephone / unknown)".
- Clustered column: `response_by_calls_in_campaign` - Axis `campaign_bucket`, Values `response_rate`. Title: "Response rate by number of calls this campaign".
- Slicers on `leads_clean`: `age_band`, `job`, `contact`.

## 4. Page 2 - "Who responds"
- Clustered bar: `response_by_job` - Axis `job`, Values `response_rate`, sorted descending.
- Clustered column: `response_by_age_band` - Axis `age_band`, Values `response_rate`.
- Table: `response_by_job` with `job`, `leads`, `responders`, `response_rate`.

## 5. Page 3 - "Model lift"
- Line chart: `decile_lift` - Axis `decile`, Values `lift`, Legend `model`. Add a page/visual filter `split` (time or random).
- Constant line at 1.0 (Analytics pane) labelled "random targeting".
- Table: `decile_lift` with `split`, `model`, `decile`, `leads`, `responders`, `response_rate`, `lift`, `cum_responders_pct`.
- Text box: "Lift = response rate in decile / response rate across all test leads."

## 6. Save
Save as `powerbi/campaign_response.pbix`, then update the Status section of README.md.
