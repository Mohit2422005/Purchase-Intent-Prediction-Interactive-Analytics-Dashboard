"""Run the whole pipeline: raw CSV -> SQL database -> model -> Power BI exports -> web dashboard.

Usage (from the project folder):  python run_pipeline.py
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
STEPS = ["01_build_database.py", "02_train_model.py", "03_export_powerbi.py", "04_build_dashboard.py"]

for step in STEPS:
    print(f"\n=== {step} " + "=" * (60 - len(step)))
    subprocess.run([sys.executable, str(ROOT / "src" / step)], check=True)
print("\nPipeline finished. Open dashboard/dashboard_standalone.html in a browser, or load the CSVs in powerbi/ into Power BI Desktop.")
