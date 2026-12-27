# Takeover audit

## Scope
Independent portfolio project using the historical BPI Challenge 2017 log. The existing analytical scripts and reports remain the baseline. No new model fitting or raw XES processing is required for this release.

## Inventory
- `src/` contains 14 scripts covering XES inspection and profiling, table construction, semantic auditing, inferred workflow reconstruction, duration and lifecycle analysis, contact analysis, and three adjusted model definitions.
- `data/processed/` contains application, event, task, active-segment and event-to-task tables. Raw XES, an additional extracted dataset and a ZIP are present locally.
- `reports/` contains profiling, reconstruction, transition, contact and regression reports. The original reports are preserved.
- `dashboard/Banking_Process_Intelligence.pbix` is 15,933 bytes. Power BI Desktop displayed an empty report with “Add data to your report” and no loaded tables. It requires rebuilding. The original is preserved.
- `README.md` is an empty directory. The presentation, SQL and notebook folders contain no files.
- No project Git metadata was present at inspection. The virtual environment and large local datasets must remain excluded from the release.

## Baseline
The profile reports 31,509 applications, 1,202,267 events, 26 activities and 149 resources. Outcome counts are 17,228 positive proxies, 10,431 cancellations, 3,752 bank declines and 98 unclassified. Workflow reconstruction reports 149,104 inferred tasks, 148,930 closed and 174 unclosed. The transition report has 619,719 consecutive transitions. These values will be reconciled against source tables in release validation.

## Limitations
A_Pending is a positive proxy and does not prove disbursement. Task IDs are inferred from chronological lifecycle events. Recorded active time is not productive labour time. Repeated tasks do not establish rework or actual calls. Models are observational and sensitive to eligibility and time at risk.

## Completion plan
Prepare aggregate reporting files and validate them against the source reports. Build Power BI source definitions and a report, then test native opening where possible. Create process visuals, management recommendations, a roadmap, a workbook and six-slide presentation. Finish documentation and release checks while retaining all original data and scripts.
