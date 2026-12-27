# Reproducibility

## Review the release

Install Python 3.11 or a compatible newer version. Create a virtual environment and install `requirements.txt`. From the project root, run the following commands.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/validate_portfolio_release.py
.\.venv\Scripts\python.exe src/generate_portfolio_visuals.py
~~~

The compact dashboard-ready tables are included. Validation checks their metadata and reconciles counts against local source reports when available.

## Rebuild aggregates

The full processed tables and original reports are needed to rebuild the aggregates. Obtain the public dataset from the attributed source and follow the existing scripts in `src` for the original processing stages. With the processed tables and reports in place, run `src/prepare_dashboard_data.py`. This reads the local data and may take time and substantial memory.

Open the PBIX and update source paths if the folder has moved. Refresh and check the overview totals and model definitions against the validation report. The original raw dataset and local environment are excluded from the release.

Run the additional structural checks from the project root.

~~~powershell
python -m unittest discover -s tests
python src/validate_deliverables.py
~~~
