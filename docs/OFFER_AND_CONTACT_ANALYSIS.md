# Offer and customer follow-up analysis

## Offer records

The preserved application-level report counts distinct offer identifiers. The distribution describes recorded offers per application and does not establish the number of customer conversations.

| Recorded offers | Applications |
|---:|---:|
| 1 | 22,950 |
| 2 | 6,578 |
| 3 | 1,348 |
| 4 | 443 |
| 5 | 126 |
| 6 | 30 |
| 7 | 16 |
| 8 | 13 |
| 9 | 3 |
| 10 | 2 |

## Repeated tasks

Across all applications, 5,686 have two or more inferred incomplete-file tasks. The outcome-group rates use all applications in each group. Adjusted models instead restrict the sample to eligible cases with at least one relevant task and a classified outcome.

## Model sensitivity

The original, strict and one-second definitions are shown below. Each odds ratio compares repeated with single tasks for the stated outcome versus the positive proxy.

| Activity | Outcome | Definition | Odds ratio | 95% interval | N |
|---|---|---|---:|---|---:|
| W_Call after offers | BANK_DECLINED vs POSITIVE_OUTCOME | original | 1.113 | 0.992–1.248 | 31,264 |
| W_Call after offers | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | original | 1.007 | 0.928–1.093 | 31,264 |
| W_Call incomplete files | BANK_DECLINED vs POSITIVE_OUTCOME | original | 0.560 | 0.493–0.636 | 14,958 |
| W_Call incomplete files | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | original | 0.807 | 0.702–0.929 | 14,958 |
| W_Call after offers | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | strict | 0.362 | 0.287–0.456 | 22,812 |
| W_Call after offers | BANK_DECLINED vs POSITIVE_OUTCOME | strict | 1.148 | 1.023–1.289 | 22,812 |
| W_Call incomplete files | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | strict | 0.864 | 0.682–1.095 | 11,651 |
| W_Call incomplete files | BANK_DECLINED vs POSITIVE_OUTCOME | strict | 0.662 | 0.576–0.760 | 11,651 |
| W_Call after offers | BANK_DECLINED vs POSITIVE_OUTCOME | one_second | 1.113 | 0.992–1.248 | 31,251 |
| W_Call after offers | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | one_second | 1.008 | 0.929–1.094 | 31,251 |
| W_Call incomplete files | BANK_DECLINED vs POSITIVE_OUTCOME | one_second | 0.560 | 0.493–0.636 | 14,958 |
| W_Call incomplete files | CUSTOMER_CANCELLED vs POSITIVE_OUTCOME | one_second | 0.807 | 0.702–0.929 | 14,958 |

The strict definition changes eligibility and reduces sample sizes. The one-second rule tests terminal timing tolerance. Models are observational and can reflect time at risk, case complexity and selection. No causal effect is established.
