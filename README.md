# Banking Process Intelligence

An independent portfolio investigation of loan application bottlenecks using the public BPI Challenge 2017 event log. The analysis connects recorded workflow intervals, outcomes and follow-up patterns to a practical improvement plan.

## Findings

- 31,509 applications and 1,202,267 events.
- 17,228 positive proxies, 10,431 cancellations, 3,752 bank declines and 98 unclassified applications.
- 149,104 inferred workflow tasks, including 174 unclosed.
- A long queue-wait tail for complete application tasks and long elapsed times for after-offer tasks warrant case review.

Positive proxy does not establish disbursement. Task timing and repeat counts require careful interpretation. The recommendations are proposed pilots with quality guardrails.

## Explore the work

| Deliverable | Location |
|---|---|
| Power BI report | [Native PBIX](dashboard/Banking_Process_Intelligence_Complete.pbix) |
| Editable Power BI project | [PBIP](dashboard/pbi_verified/BI.pbip) |
| Management workbook | [Excel](reports/management_improvement_plan.xlsx) |
| Executive presentation | [PPTX](presentation/Banking_Process_Intelligence_Executive_Presentation.pptx) · [PDF](presentation/Banking_Process_Intelligence_Executive_Presentation.pdf) |
| Dashboard preview | [Executive overview](dashboard/previews/page-1.png) · [All pages](dashboard/previews/Power_BI_Report.pdf) |
| Current-state map | [Process map](reports/visuals/current_state_process_map.png) |
| Process evidence | [Observed handoffs](reports/visuals/observed_handoffs.png) |
| Bottleneck evidence | [Task elapsed](reports/visuals/task_elapsed.png) · [Queue wait](reports/visuals/queue_wait.png) |
| Analysis | [Findings](docs/KEY_FINDINGS.md) · [Root-cause assessment](docs/ROOT_CAUSE_ANALYSIS.md) |
| Plan | [Decision matrix](docs/DECISION_MATRIX.md) · [Roadmap](docs/IMPLEMENTATION_ROADMAP.md) |

![Executive overview from Power BI](dashboard/previews/page-1.png)

## Use and reproduce

Open the PBIX in Power BI Desktop. Overview slicers apply to overview visuals. Other pages use independent aggregate tables. Refresh requires the local CSV paths to be updated if the project moves. See the [Power BI guide](docs/POWER_BI_GUIDE.md).

Install the Python dependencies and run the validation script from the project root. The [reproducibility guide](docs/REPRODUCIBILITY.md) covers setup and rebuilding. The [methodology](docs/METHODOLOGY.md), [metric definitions](docs/METRIC_DEFINITIONS.md), [data dictionary](docs/DATA_DICTIONARY.md) and [limitations](docs/LIMITATIONS_AND_ASSUMPTIONS.md) explain the analytical boundaries.

## Repository guide

- `src/` contains the original analysis scripts and release utilities.
- `data/dashboard_ready/` contains compact reporting tables and lineage.
- `dashboard/` contains the report, source project, DAX and Power Query examples.
- `reports/` contains analytical outputs, visual evidence and the management workbook.
- `presentation/` contains the executive deck and PDF.
- `docs/` contains the handover, methodology and planning documents.

Raw logs, local environments, case-level reports and backup files are excluded from Git. The [release validation](reports/release_validation.json) records the checks performed.

## Attribution

van Dongen, B. F. (2017). BPI Challenge 2017. Eindhoven University of Technology. [Dataset record](https://research.tue.nl/p/en/datasets/bpi-challenge-2017) · [DOI](https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b).

This independent portfolio project was not undertaken for Genpact, RISE or the bank.

See the [offer and contact analysis](docs/OFFER_AND_CONTACT_ANALYSIS.md) for offer counts and model sensitivity.


[Release readiness](docs/RELEASE_READINESS.md) · [Deliverable checks](reports/deliverable_validation.json)

