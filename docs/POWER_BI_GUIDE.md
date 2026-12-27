# Power BI guide

Open `dashboard/Banking_Process_Intelligence_Complete.pbix` in Power BI Desktop. The report contains Executive overview, Bottleneck diagnosis, Customer follow-up and Lifecycle transitions. Overview slicers filter the application cube. Other pages use their own aggregates and are not cross-filtered by those slicers.

The editable project is `dashboard/pbi_verified/BI.pbip` with its report and semantic-model folders. Tables are imported independently at their documented grains. No relationships are required for these visuals. Counts are additive within their source grain. Medians and percentiles must not be aggregated across groups.

Power Query reads CSV files from `data/dashboard_ready`. The portable PBIP uses a placeholder path. Close the PBIP, then run `python src/configure_powerbi_paths.py` from the project root to set the current checkout path. Open the PBIP and refresh. Close it and run `python src/configure_powerbi_paths.py --portable` before committing. The native PBIX contains imported data and can be viewed before refresh. If it moves, update its source paths in Power Query before refreshing.

Reusable measures are in `dashboard/dax/measures.dax`. Source examples are in `dashboard/power_query`. The native report was opened and refreshed in Desktop, and all four pages were inspected. Table visuals may require horizontal scrolling to see all columns.


