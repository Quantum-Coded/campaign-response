# Campaign Response Dashboard (Power BI)

A four-page Power BI report on 45,211 phone-campaign leads (UCI Bank Marketing). It sits on a
star-schema model with a separate DAX measures table, plus the per-lead test scores of the
two models trained in this repo (logistic regression = champion, XGBoost = challenger).
It is saved as a Power BI Project (`.pbip`), so the model (TMDL) and the report (PBIR JSON)
are plain text and diff cleanly in git.

## Pages

**1. Executive Overview**: KPI cards, four slicers, a dynamic title that lists the current slicer selection, response by channel, monthly trend, and a what-if "max calls per lead" parameter.

![Executive Overview](screenshots/01_executive_overview.png)

**2. Segments**: job x age band matrix with a colour-scale on response rate, a decomposition tree (channel > job > age band), and jobs ranked by response rate. The bar chart uses a report-page tooltip and drills through to Job Detail.

![Segments](screenshots/02_segments.png)

**3. Model Performance**: lift by score decile, cumulative gains vs a random baseline, the champion vs challenger table for both test splits, and a key influencers visual on `Responded`.

![Model Performance](screenshots/03_model_performance.png)

**4. Job Detail (drill-through)**: right-click any job on the Segments page and pick *Drill through > Job Detail*. Shows the KPIs, rank, trend, and age band and channel splits for that one job.

![Job Detail](screenshots/04_job_detail_drillthrough.png)

## Power BI features used

| Feature | Where it is used |
|---|---|
| Star schema, many-to-one single-direction relationships | `Fact Leads` joins to `Dim Channel`, `Dim Job`, `Dim Age Band`, `Dim Calls` and `Calendar`; `Model Scores` joins to `Fact Leads` on `row_idx` |
| Calendar table (DAX `CALENDAR`, marked as date table) | `Calendar`; month axis on the trend charts and the month slicer |
| Sort by column | `Month` sorted by `Month Key`, `Age Band` by `Age Band Order`, `Calls Bucket` by `Calls Order` |
| Hidden technical columns | Join keys (`row_idx`, raw codes, `campaign_month`) and sort keys are hidden |
| Measures table with display folders | `_Measures`: Core, Benchmark, Titles, What-if, Model |
| `RANKX` | `Job Rank`, in the Segments tooltip, the tooltip page and the Job Detail page |
| Benchmark vs average (`REMOVEFILTERS`) | `Rate vs Avg (pp)` and `Rate Index` (100 = portfolio average) |
| Cumulative gains and lift | `Cum Responders %`, `Gains XGBoost`, `Gains Logistic`, `Random Baseline`, `Lift`, `Top-10% Lift` |
| What-if parameter (`GENERATESERIES` + `SELECTEDVALUE`) | `Max Calls` table and slicer; `Leads within Call Cap`, `Responders Retained %`, `Calls Avoided` |
| Dynamic titles (`CONCATENATEX`, `ISFILTERED`) | `Dashboard Title` (Overview header), `Trend Title` (bound to the line chart's title), `Job Detail Title` |
| Custom theme | `CampaignTheme.json` (navy / amber / teal palette, Segoe UI type, rounded borders, no gridlines) |
| Slicers | Channel, job, age band and campaign month (dropdowns); the what-if slicer is single-select |
| Conditional formatting (colour scale) | Background gradient on `Response Rate` in the job x age band matrix |
| Decomposition tree | Segments: response rate split by channel > job > age band |
| Key influencers (AI visual) | Model Performance: drivers of `Responded` |
| Drill-through page | Job Detail, bound to `Dim Job[Job]` |
| Report-page tooltip | `Job Tooltip` page (rate, rank, leads, index) on the job bar chart |
| Page navigation buttons | Overview / Segments / Model buttons at the top of each main page |
| Page-level filter | Model Performance charts are filtered to the random 80/20 test split |

## Data model

```mermaid
erDiagram
    "Dim Channel" ||--o{ "Fact Leads" : "Channel Key = contact"
    "Dim Job" ||--o{ "Fact Leads" : "Job Key = job"
    "Dim Age Band" ||--o{ "Fact Leads" : "Age Band = age_band"
    "Dim Calls" ||--o{ "Fact Leads" : "Calls Key = campaign_bucket"
    "Calendar" ||--o{ "Fact Leads" : "Date = campaign_month"
    "Fact Leads" ||--o{ "Model Scores" : "row_idx"
```

The disconnected tables are `Model Metrics` (champion vs challenger table), `Max Calls`
(what-if parameter) and `_Measures`.

## Key DAX measures

```dax
Leads         = COUNTROWS ( 'Fact Leads' )
Responders    = SUM ( 'Fact Leads'[y] )
Response Rate = DIVIDE ( [Responders], [Leads] )

Portfolio Response Rate = CALCULATE ( [Response Rate], REMOVEFILTERS () )
Rate vs Avg (pp)        = [Response Rate] - [Portfolio Response Rate]
Rate Index              = DIVIDE ( [Response Rate], [Portfolio Response Rate] ) * 100

Job Rank =
IF (
    HASONEVALUE ( 'Dim Job'[Job] ),
    RANKX ( ALL ( 'Dim Job'[Job] ), [Response Rate], , DESC, DENSE )
)

-- Model performance (Model Scores = per-lead test-set scores and deciles)
Lift =
DIVIDE ( [Scored Response Rate], CALCULATE ( [Scored Response Rate], REMOVEFILTERS ( 'Model Scores'[Decile] ) ) )
Top-10% Lift = CALCULATE ( [Lift], 'Model Scores'[Decile] = 1 )

Cum Responders % =
VAR _d = MAX ( 'Model Scores'[Decile] )
VAR _total = CALCULATE ( [Scored Responders], REMOVEFILTERS ( 'Model Scores'[Decile] ) )
VAR _upto = CALCULATE ( [Scored Responders], 'Model Scores'[Decile] <= _d, REMOVEFILTERS ( 'Model Scores'[Decile] ) )
RETURN
    DIVIDE ( _upto, _total )

-- What-if parameter: Max Calls = GENERATESERIES ( 1, 20, 1 )
Max Calls Value = SELECTEDVALUE ( 'Max Calls'[Max Calls], 99 )   -- 99 = no cap
Leads within Call Cap =
VAR _cap = [Max Calls Value]
RETURN
    CALCULATE ( [Leads], 'Fact Leads'[campaign] <= _cap )
Calls Avoided =
VAR _cap = [Max Calls Value]
RETURN
    SUMX ( 'Fact Leads', MAX ( 0, 'Fact Leads'[campaign] - _cap ) )

-- Dynamic title (excerpt)
Dashboard Title =
VAR _ch = IF ( ISFILTERED ( 'Dim Channel'[Channel] ),
               CONCATENATEX ( VALUES ( 'Dim Channel'[Channel] ), 'Dim Channel'[Channel], ", " ),
               "All channels" )
...
RETURN
    "Showing: " & _ch & "  |  " & _job & "  |  " & _age & "  |  " & _mon
```

All 26 measures are in
[`CampaignResponse.SemanticModel/definition/tables/_Measures.tmdl`](CampaignResponse/CampaignResponse.SemanticModel/definition/tables/_Measures.tmdl).

## Data

The CSVs in [`data/`](data/) are written by `src/export_powerbi.py`:

| File | Rows | Content |
|---|---|---|
| `leads_clean.csv` | 45,211 | One row per lead. `campaign_month` is inferred from row order: the UCI file is documented as date-ordered, May 2008 to Nov 2010 |
| `scored_leads.csv` | 36,172 | Test-set score and decile per lead, for each split (time, random) and model (LR, XGBoost), from `src/train.py` |
| `model_metrics.csv` | 4 | ROC-AUC, PR-AUC and top-10% lift per split and model, from `reports/metrics.json` |

The headline 4.47x top-10% lift is XGBoost on the random 80/20 split. On the stricter
out-of-time split it is 1.74x (see the champion vs challenger table).

## Open it

1. Install **Power BI Desktop** (free, Microsoft Store).
2. Open [`CampaignResponse/CampaignResponse.pbip`](CampaignResponse/CampaignResponse.pbip).
3. **Transform data > Edit parameters**: set `DataFolder` to your local path of `campaign-response/powerbi/data`.
4. Click **Refresh**.

Data: UCI Bank Marketing (Moro, Cortez & Rita, 2014), CC BY 4.0. Channel = the dataset's
`contact` field. All results are correlation, not causation.
