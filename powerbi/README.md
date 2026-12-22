# Campaign Response Dashboard (Power BI)

![Campaign Response Dashboard](screenshots/dashboard.png)

One-page Power BI dashboard built on the outputs of this repo's PySpark + model pipeline
(UCI Bank Marketing, 45,211 phone-campaign leads).

## What each visual shows

| Visual | What it answers |
|---|---|
| **Total leads** / **Overall response rate** | Size of the campaign (45K leads) and the base rate (11.7% opened a term deposit) |
| **Response rate by contact channel** | Cellular 14.9% vs telephone 13.4% vs unknown 4.1%. "Channel" here is the dataset's `contact` field, not SMS / WhatsApp / field visits |
| **Response rate by job** | Students (28.7%) and retirees (22.8%) respond most; blue-collar (7.3%) least |
| **Response rate by age band** | U-shaped: 18-24 (25.6%) and 65+ (42.1%) respond far above the middle bands |
| **Response rate by number of calls this campaign** | Response falls from 14.6% on the 1st call to 4.2% at 10+ calls. Correlation, not causation |
| **XGBoost lift by score decile (random test split)** | The top-scored 10% of leads respond at **4.47x** the average; lift falls below 1 from decile 3 onward |

## Data model

- Five tables, each loaded from a CSV in [`data/`](data/) (produced by `src/export_powerbi.py`).
- DAX measures: `Total Leads`, `Overall Response Rate`, `Rate by Channel`, `Rate by Job`, `Rate by Age Band`, `Rate by Calls`, `Decile Lift`.
- The lift visual shows the XGBoost model on the random test split. The stricter out-of-time split (lift 1.7x) is in [`../reports/metrics.json`](../reports/metrics.json).

## Open it

1. Install **Power BI Desktop** (free, Microsoft Store).
2. Open [`CampaignResponse/CampaignResponse.pbip`](CampaignResponse/CampaignResponse.pbip) (Power BI Project format).
3. **Transform data → Edit parameters**: set `DataFolder` to your local path of `campaign-response/powerbi/data`, then **Refresh**.

Data: UCI Bank Marketing (Moro, Cortez & Rita, 2014), CC BY 4.0.
