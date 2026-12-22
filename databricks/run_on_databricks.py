"""Upload the notebook and run it once as a serverless Databricks job.

Needs DATABRICKS_HOST and DATABRICKS_TOKEN in the environment (never commit them).
Writes the notebook's JSON result to reports/databricks_metrics.json.
Usage: python databricks/run_on_databricks.py
"""
import base64
import json
from datetime import timedelta
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service import compute, jobs
from databricks.sdk.service import workspace as ws

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "databricks" / "campaign_response_notebook.py"

w = WorkspaceClient()
path = f"/Users/{w.current_user.me().user_name}/campaign_response_notebook"
w.workspace.import_(path=path, format=ws.ImportFormat.SOURCE, language=ws.Language.PYTHON,
                    content=base64.b64encode(NB.read_bytes()).decode(), overwrite=True)
# Serverless environment version 4 routes pyspark.ml through Spark Connect;
# older versions block the JVM ML constructors.
run = w.jobs.submit(
    run_name="campaign_response_spark_ml",
    environments=[jobs.JobEnvironment(environment_key="e", spec=compute.Environment(environment_version="4"))],
    tasks=[jobs.SubmitTask(task_key="nb", environment_key="e", notebook_task=jobs.NotebookTask(notebook_path=path))],
).result(timeout=timedelta(minutes=30))
out = w.jobs.get_run_output(run.tasks[0].run_id)
result = json.loads(out.notebook_output.result)
result["databricks_run_id"] = run.run_id
result["serverless_environment_version"] = "4"
(ROOT / "reports" / "databricks_metrics.json").write_text(json.dumps(result, indent=2))
print(json.dumps(result["metrics"], indent=2))
