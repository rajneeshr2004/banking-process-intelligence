# Dashboard data dictionary

Each CSV is a separate reporting table. Definitions and lineage also appear in metadata.json.

## application_outcome_cube.csv

Distinct applications by type, goal, outcome and UTC creation month. Amount median is within each cell and is not additive.

Source files

applications.csv; application_outcomes.csv; events.csv

| Field | Meaning |
|---|---|
| `application_type` | Application type |
| `loan_goal` | Loan goal |
| `outcome_label` | Outcome label |
| `creation_month` | Creation month |
| `applications` | Applications |
| `requested_amount_median` | Requested amount median |

## outcomes_by_application_type.csv

Distinct applications grouped by application_type and outcome.

Source files

applications.csv; application_outcomes.csv

| Field | Meaning |
|---|---|
| `application_type` | Application type |
| `outcome_label` | Outcome label |
| `applications` | Applications |

## outcomes_by_loan_goal.csv

Distinct applications grouped by loan_goal and outcome.

Source files

applications.csv; application_outcomes.csv

| Field | Meaning |
|---|---|
| `loan_goal` | Loan goal |
| `outcome_label` | Outcome label |
| `applications` | Applications |

## application_volume_by_month.csv

Applications by UTC A_Create Application month.

Source files

events.csv; applications.csv

| Field | Meaning |
|---|---|
| `creation_month` | Creation month |
| `applications` | Applications |

## workflow_overall_medians.csv

Medians across closed tasks with a recorded start; minutes. Not averages of activity medians.

Source files

workflow_task_instances.csv

| Field | Meaning |
|---|---|
| `median_queue_wait_minutes` | Median queue wait in minutes |
| `median_recorded_active_minutes` | Median recorded active in minutes |
| `median_task_elapsed_minutes` | Median task elapsed in minutes |
| `closed_started_tasks` | Closed started tasks |

## workflow_duration_by_activity.csv

Preserved activity-level task counts and duration statistics in minutes; cohort is encoded in each column name.

Source files

workflow_duration_by_activity.csv

| Field | Meaning |
|---|---|
| `activity` | Activity |
| `total_inferred_task_instances` | Total inferred task instances |
| `closed_task_instances` | Closed task instances |
| `unclosed_task_instances` | Unclosed task instances |
| `closed_started_task_instances` | Closed started task instances |
| `closed_not_started_task_instances` | Closed not started task instances |
| `withdrawn_before_start` | Withdrawn before start |
| `tasks_with_recorded_suspension` | Tasks with recorded suspension |
| `tasks_with_multiple_suspends` | Tasks with multiple suspends |
| `tasks_with_multiple_resumes` | Tasks with multiple resumes |
| `elapsed_all_closed_count` | Elapsed all closed count |
| `elapsed_all_closed_median_minutes` | Elapsed all closed median in minutes |
| `elapsed_all_closed_mean_minutes` | Elapsed all closed mean in minutes |
| `elapsed_all_closed_p90_minutes` | Elapsed all closed p90 in minutes |
| `elapsed_all_closed_p95_minutes` | Elapsed all closed p95 in minutes |
| `elapsed_all_closed_p99_minutes` | Elapsed all closed p99 in minutes |
| `queue_closed_started_count` | Queue closed started count |
| `queue_closed_started_median_minutes` | Queue closed started median in minutes |
| `queue_closed_started_mean_minutes` | Queue closed started mean in minutes |
| `queue_closed_started_p90_minutes` | Queue closed started p90 in minutes |
| `queue_closed_started_p95_minutes` | Queue closed started p95 in minutes |
| `queue_closed_started_p99_minutes` | Queue closed started p99 in minutes |
| `active_closed_started_count` | Active closed started count |
| `active_closed_started_median_minutes` | Active closed started median in minutes |
| `active_closed_started_mean_minutes` | Active closed started mean in minutes |
| `active_closed_started_p90_minutes` | Active closed started p90 in minutes |
| `active_closed_started_p95_minutes` | Active closed started p95 in minutes |
| `active_closed_started_p99_minutes` | Active closed started p99 in minutes |
| `active_closed_started_total_hours` | Active closed started total hours |
| `elapsed_closed_started_count` | Elapsed closed started count |
| `elapsed_closed_started_median_minutes` | Elapsed closed started median in minutes |
| `elapsed_closed_started_mean_minutes` | Elapsed closed started mean in minutes |
| `elapsed_closed_started_p90_minutes` | Elapsed closed started p90 in minutes |
| `elapsed_closed_started_p95_minutes` | Elapsed closed started p95 in minutes |
| `elapsed_closed_started_p99_minutes` | Elapsed closed started p99 in minutes |
| `elapsed_closed_not_started_count` | Elapsed closed not started count |
| `elapsed_closed_not_started_median_minutes` | Elapsed closed not started median in minutes |
| `elapsed_closed_not_started_mean_minutes` | Elapsed closed not started mean in minutes |
| `elapsed_closed_not_started_p90_minutes` | Elapsed closed not started p90 in minutes |
| `elapsed_closed_not_started_p95_minutes` | Elapsed closed not started p95 in minutes |
| `elapsed_closed_not_started_p99_minutes` | Elapsed closed not started p99 in minutes |
| `elapsed_suspension_cohort_count` | Elapsed suspension cohort count |
| `elapsed_suspension_cohort_median_minutes` | Elapsed suspension cohort median in minutes |
| `elapsed_suspension_cohort_mean_minutes` | Elapsed suspension cohort mean in minutes |
| `elapsed_suspension_cohort_p90_minutes` | Elapsed suspension cohort p90 in minutes |
| `elapsed_suspension_cohort_p95_minutes` | Elapsed suspension cohort p95 in minutes |
| `elapsed_suspension_cohort_p99_minutes` | Elapsed suspension cohort p99 in minutes |
| `suspension_cohort_count` | Suspension cohort count |
| `suspension_cohort_median_minutes` | Suspension cohort median in minutes |
| `suspension_cohort_mean_minutes` | Suspension cohort mean in minutes |
| `suspension_cohort_p90_minutes` | Suspension cohort p90 in minutes |
| `suspension_cohort_p95_minutes` | Suspension cohort p95 in minutes |
| `suspension_cohort_p99_minutes` | Suspension cohort p99 in minutes |
| `suspension_cohort_total_hours` | Suspension cohort total hours |

## workflow_transition_overall.csv

Preserved source report, at its original grain.

Source files

workflow_transition_overall.csv

| Field | Meaning |
|---|---|
| `transition_pair` | Transition pair |
| `transition_class` | Transition class |
| `transition_count` | Transition count |
| `unique_tasks` | Unique tasks |
| `median_gap_minutes` | Median gap in minutes |
| `mean_gap_minutes` | Mean gap in minutes |
| `p90_gap_minutes` | P90 gap in minutes |
| `total_gap_hours` | Total gap hours |

## workflow_transition_by_activity.csv

Preserved source report, at its original grain.

Source files

workflow_transition_by_activity.csv

| Field | Meaning |
|---|---|
| `activity` | Activity |
| `transition_pair` | Transition pair |
| `transition_class` | Transition class |
| `transition_count` | Transition count |
| `unique_tasks` | Unique tasks |
| `median_gap_minutes` | Median gap in minutes |
| `mean_gap_minutes` | Mean gap in minutes |
| `p90_gap_minutes` | P90 gap in minutes |
| `total_gap_hours` | Total gap hours |

## contact_followup_summary.csv

Preserved source report, at its original grain.

Source files

contact_followup_repeat_summary.csv

| Field | Meaning |
|---|---|
| `activity` | Activity |
| `outcome_label` | Outcome label |
| `applications` | Applications |
| `applications_with_multiple_tasks` | Applications with multiple tasks |
| `median_task_instances` | Median task instances |
| `p90_task_instances` | P90 task instances |
| `multiple_task_rate_percent` | Multiple task rate percent |

## regression_primary_results.csv

Adjusted odds ratios for two or more versus one inferred task; positive outcome is the reference.

Source files

adjusted_contact_outcome_model_results.csv

| Field | Meaning |
|---|---|
| `definition` | Definition |
| `activity` | Activity |
| `outcome_vs_reference` | Outcome vs reference |
| `predictor` | Predictor |
| `coefficient` | Coefficient |
| `odds_ratio` | Odds ratio |
| `ci_95_lower` | Ci 95 lower |
| `ci_95_upper` | Ci 95 upper |
| `p_value` | P value |
| `model_converged` | Model converged |
| `sample_size` | Sample size |

## regression_robustness_comparison.csv

Repeat-task coefficient under original, strict and one-second definitions.

Source files

adjusted_contact_outcome_model_results.csv; adjusted_contact_outcome_completed_task_sensitivity.csv; adjusted_contact_outcome_1sec_tolerance.csv

| Field | Meaning |
|---|---|
| `definition` | Definition |
| `activity` | Activity |
| `outcome_vs_reference` | Outcome vs reference |
| `predictor` | Predictor |
| `coefficient` | Coefficient |
| `odds_ratio` | Odds ratio |
| `ci_95_lower` | Ci 95 lower |
| `ci_95_upper` | Ci 95 upper |
| `p_value` | P value |
| `model_converged` | Model converged |
| `sample_size` | Sample size |

## process_variant_summary.csv

Top 20 Application-origin activity sequences per case, in timestamp order; ties retain source order. Counts are applications.

Source files

events.csv

| Field | Meaning |
|---|---|
| `application_event_sequence` | Application event sequence |
| `applications` | Applications |

## process_activity_edges.csv

Adjacent distinct activities in timestamp order within a case; event counts, with origin retained. Timestamp ties retain source order.

Source files

events.csv

| Field | Meaning |
|---|---|
| `event_origin` | Event origin |
| `activity` | Activity |
| `next_origin` | Next origin |
| `next_activity` | Next activity |
| `transitions` | Transitions |

## data_dictionary_dashboard.csv

Table-level reporting definitions and source lineage.

Source files

generated table metadata

| Field | Meaning |
|---|---|
| `table` | Table |
| `grain_or_definition` | Grain or definition |
| `source` | Source |
