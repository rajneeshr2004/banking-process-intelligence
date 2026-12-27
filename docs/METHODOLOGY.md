# Technical methodology

## Preparation

The original scripts and reports were retained. Existing processed application, event, task and segment tables underpin the baseline. Application outcomes are classified from recorded application events. The dashboard cube counts distinct applications by type, goal, outcome and UTC creation month. Requested amount medians are calculated within cells and cannot be summed or averaged to recover a population median.

## Workflow reconstruction

The source does not provide a reliable task instance identifier for this analysis. The original reconstruction groups workflow lifecycle events by application and activity in chronological order until a terminal event. A schedule begins an inferred instance. Overlapping or unusual sequences can affect matching. Unclosed instances are retained in counts and excluded from closed-task duration statistics.

Queue wait runs from schedule to first start. Recorded active time sums start/resume-to-suspend or terminal segments. Elapsed time runs from schedule to terminal. Recorded suspension covers suspend-to-resume or suspend-to-terminal intervals where observed. The duration report reconciles these components within timestamp precision. Use the same cohort when comparing them.

## Transitions and variants

Lifecycle transitions count consecutive lifecycle records within inferred tasks. The separate activity-edge table counts adjacent distinct activities within an application across event origins. Timestamp ties retain source order. The top 20 application-origin variants are descriptive sequences and omit other origins.

## Contact analysis

The descriptive table reports applications with two or more inferred tasks. Its denominator includes all applications in each outcome group. The adjusted models restrict eligibility to applications with at least one task for the activity and classified outcomes. The original model compares two or more tasks with one, using positive outcome as the reference. Models adjust for application type, loan goal and requested amount according to the existing scripts. Rare goals are pooled as documented in the model audit.

The strict definition uses completed tasks and the one-second tolerance tests near-identical timing. Consult the original sensitivity scripts for exact eligibility rules. All six activity-definition models converged. Results are associations, with selection and time-at-risk limitations.
