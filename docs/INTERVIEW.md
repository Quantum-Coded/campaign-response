# Interview notes: campaign-response

All numbers below come from `reports/metrics.json` / `reports/lift_table.csv`.

## Each part, why, and its limits

| Part | What it does | Why | Limit |
|---|---|---|---|
| `download_data.py` | Fetches UCI zip, checks 45,211 rows | Reproducible; raw data not committed | Depends on UCI URL staying up |
| `prep_spark.py` | PySpark: cast types, drop `duration`, label `y`, `age_band`, `previously_contacted`, `campaign_bucket`, `row_idx` | Same code runs on Databricks at scale | Final write via pandas (`toPandas`) because Spark writes on Windows need winutils |
| `train.py` | LogReg champion vs XGBoost challenger, time + random split | Tests if complexity pays; time split is the honest test | No tuning, one seed, no calibration |
| `export_powerbi.py` | CSV extracts + matplotlib previews | Business view of response rates and lift | `.pbix` not built yet |
| `databricks/` notebook | Same Spark prep + Spark ML LogReg/GBT on Databricks | Shows the scale-out path | Ran on Databricks Free Edition serverless (2026-12-22) |

## Headline results

- Random split: XGBoost ROC-AUC 0.803, PR-AUC 0.464, top-10% lift 4.47x; LogReg 0.772 / 0.409 / 4.14x.
- Time split: LogReg ROC-AUC 0.685, PR-AUC 0.489, lift 1.61x; XGBoost 0.651 / 0.464 / 1.74x.
- Base yes-rate: 11.7% overall; time split train 6.7%, test 31.6%.

## Likely questions

**1. What is leakage and why drop `duration`?**
Leakage = a feature that would not be available at prediction time. `duration` is the call length,
known only after the call. It strongly predicts "yes", so keeping it inflates scores but the model
could not be used to decide whom to call.

**2. What is lift?**
Response rate in a chosen group / response rate overall. Random split, XGBoost: top 904 of 9,043 test
leads had 473 yeses = 52.3%, vs 11.7% base, so 4.47x. Those 10% of calls reach 44.7% of all test responders.

**3. Why PR-AUC and not accuracy?**
Only 11.7% say yes. A model that predicts "no" for everyone gets about 88% accuracy and is useless.
PR-AUC focuses on how well the model finds the rare positives; its baseline equals the positive rate
(0.117 random split, 0.316 time split), so compare it against that.

**4. Why both a time split and a random split?**
Random split mixes periods, so test leads look like train leads: optimistic. Time split trains on older
calls and tests on newer ones, like real deployment. Here the time split is much harder (lift 4.47x falls
to 1.74x for XGBoost) because the yes-rate jumped from 6.7% to 31.6%.

**5. Why champion/challenger?**
Keep a simple, explainable model in production (champion) and only replace it if a new model
(challenger) wins clearly on the same honest test. Here XGBoost wins on the random split but the time
split is mixed, so I would keep logistic regression.

**6. How did you handle class imbalance?**
`class_weight="balanced"` for LogReg, `scale_pos_weight = negatives/positives` for XGBoost, stratified
random split, and metrics that ignore the threshold (ROC-AUC, PR-AUC, lift) rather than accuracy.

**7. Why did XGBoost lose on the time split's AUC?**
Likely distribution shift: trees fit the train period's patterns (e.g. month, contact type mix) closely,
and those patterns changed. A simpler linear model generalised slightly better on ROC/PR-AUC. I did not
tune either model, so this is one run, not a final verdict.

**8. What would an NBFC like Mahindra Finance do with lift?**
Rank its lead list (e.g. existing customers for a top-up loan or a new product) by score, call the top
deciles first, and size the call budget from the cumulative-responders curve: e.g. "10% of calls reach X%
of likely responders". It would retrain on its own data, track lift per month, and A/B test against
random or rule-based targeting before trusting it.

**9. Is "more calls lowers response" causal?**
No. Response rate falls from 14.6% at 1 call to 4.2% at 10+ calls (`powerbi/data/response_by_calls_in_campaign.csv`),
but customers who say yes early stop being called. That is selection, not proof that calls hurt.

**10. Why PySpark for 45k rows?**
45k rows fit in pandas. Spark is there to show the same cleaning code can run on Databricks on millions
of leads. I am upfront that on this size it is not needed for speed.

**11. What does "channel" mean in your dashboard?**
Only the `contact` field: cellular, telephone or unknown. Cellular 14.9% yes, telephone 13.4%, unknown 4.1%.
It is not SMS/WhatsApp/branch.

**12. What would you improve next?**
Tune with time-based cross-validation, calibrate probabilities, add SHAP explanations, run the Databricks
notebook with MLflow tracking, build the `.pbix`, and monitor lift drift monthly.

**13. Why is the top decile worse than the 2nd for LogReg on the time split?**
The ranking is imperfect under shift: decile 1 = 50.9% yes, decile 2 = 64.2%. It is a sign that the
score order learned on old data does not fully hold on new data; it supports not over-trusting one split.
