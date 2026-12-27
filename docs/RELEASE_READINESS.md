# Release readiness

## Completed and verified

- The original repository, analytical scripts, processed data and reports were inspected. The original blank PBIX and local datasets remain preserved.
- Dashboard aggregates reconcile to 31,509 applications, 1,202,267 events, 149,104 inferred tasks and 619,719 lifecycle transitions. The release data checks passed.
- Power BI Desktop refreshed the source model and saved the native report. The saved PBIX reopened. The overview application-type slicer changed the counts and charts during testing. All four report pages were reviewed through Desktop or its PDF export.
- The six-slide editable presentation and six-page PDF were rendered and visually reviewed.
- The seven-sheet workbook was inspected. Decision-matrix formulas and cached scores matched the proposed scoring method.
- The process map, evidence charts, management recommendations, roadmap and technical documentation are present.
- The structural deliverable checks passed. See the two validation JSON files in reports.

## Completed but not independently verified

- The proposed initiatives, ownership and scoring are planning judgments. A process owner would need to validate the hypotheses and pilot design before implementation.
- The portable PBIP template has the same report and model definitions used for the native build. Its source paths are restored to a neutral placeholder for distribution. Run the path configuration script before refreshing it on a new checkout.

## Release preparation

Git was initialized locally. No remote was created and nothing was published. The ignore rules exclude raw data, case-level reports, local environments, recovery files and superseded report drafts. The proposed release contains no individual file near the standard 100 MB GitHub limit.

Power BI Desktop is a separate application. The native PBIX retains the local CSV source paths used at refresh. Review those paths before public distribution. The editable PBIP and Power Query example use a portable placeholder. Configure the paths locally before refreshing the project and restore the placeholder before committing.

## Analytical boundaries

Positive status is a proxy for A_Pending. Task IDs are inferred, recorded active time does not measure labour, and repeated tasks do not establish actual calls or causal effects. The historical analysis supports investigation and proposed pilots. It does not establish realised savings or service improvements.

The presentation PDF is image-based. Use the editable PPTX when selectable text or slide editing is needed.
