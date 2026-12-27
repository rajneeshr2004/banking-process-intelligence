# Loan application bottleneck diagnosis

This independent portfolio project examines the public BPI Challenge 2017 event log for Dutch online loan applications. It brings application outcomes, recorded workflow intervals and follow-up patterns together to identify practical questions for an operations team.

The decision is where to investigate first. The proposed starting point is a controlled aged-queue review, supported by suspension reason capture and document completeness checks. The plan includes quality guardrails and an evaluation period. No implementation or realised savings are claimed.

## Scope

The log contains 31,509 applications and 1,202,267 events. Application, offer and workflow records describe different parts of the same cases. The outcome classification uses observable terminal signals, with A_Pending treated as a positive proxy. It does not establish disbursement.

The work is independent and was not undertaken for Genpact, RISE or the bank.

## Data attribution

van Dongen, B. F. (2017). BPI Challenge 2017. Eindhoven University of Technology. [Dataset record](https://research.tue.nl/p/en/datasets/bpi-challenge-2017) and [DOI](https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b). Consult the dataset record for terms and citation requirements.
