# RACI Matrix

| | |
|---|---|
| **Document** | Roles and Responsibilities (RACI) |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Status** | Baselined |

**R** = Responsible (does the work) · **A** = Accountable (owns the outcome, one per activity)
· **C** = Consulted (input sought) · **I** = Informed (kept updated)

---

## 1. Stakeholders

| Code | Role | Remit |
|---|---|---|
| **CRO** | Chief Revenue Officer (Business Sponsor) | Funds the initiative, owns the revenue outcome |
| **RM** | Retention Manager | Owns the save list, the team working it, and the save rate |
| **CSL** | Customer Support Lead | Owns agent scripting, call handling and capacity |
| **MKT** | Marketing Manager | Owns offer design, consent and contact policy |
| **DA** | Data Analyst | Owns the analysis, the model interpretation and the dashboard |
| **DML** | Data / ML Team | Owns the model in production, retraining and monitoring |
| **IT** | IT / Engineering | Owns data pipelines, CRM integration and access control |
| **FIN** | Finance | Owns the business case, cost validation and benefit realisation |

## 2. Delivery phase

| # | Activity | CRO | RM | CSL | MKT | DA | DML | IT | FIN |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Define the business problem and success metrics | **A** | C | C | C | R | I | I | C |
| 2 | Approve scope and funding | **A/R** | C | I | I | C | I | C | C |
| 3 | Source and validate customer data | I | I | I | I | **A/R** | C | R | I |
| 4 | Data quality assessment and cleaning | I | I | I | I | **A/R** | C | C | I |
| 5 | SQL customer, churn and revenue analysis | I | C | I | C | **A/R** | I | I | I |
| 6 | Exploratory analysis and driver identification | I | C | C | C | **A/R** | C | I | I |
| 7 | Build and validate the churn model | I | I | I | I | **A/R** | C | I | I |
| 8 | Define the revenue-at-risk methodology | C | C | I | I | **A/R** | C | I | **C** |
| 9 | Agree the cost and save-rate assumptions | C | C | C | C | R | I | I | **A** |
| 10 | Design the risk/value segmentation and treatments | C | **A** | C | R | R | I | I | I |
| 11 | Build the prioritised save list | I | **A** | C | C | R | C | I | I |
| 12 | Produce the business case | **A** | C | I | I | R | I | I | **R** |
| 13 | Specify functional requirements | C | C | C | C | **A/R** | C | C | I |
| 14 | Build the Power BI dashboard | I | C | I | C | **A/R** | I | C | I |
| 15 | CRM integration of the save list | I | C | C | I | C | C | **A/R** | I |
| 16 | Define acceptance criteria | C | **A** | C | C | R | C | C | C |
| 17 | Execute UAT | I | **A** | R | C | R | C | C | I |
| 18 | Agent training and playbook | I | **A** | R | C | C | I | I | I |
| 19 | Change impact assessment and rollout plan | **A** | R | R | C | C | I | C | I |
| 20 | Go-live approval | **A/R** | C | C | I | C | C | C | C |

## 3. Steady-state operation

| # | Activity | Frequency | CRO | RM | CSL | MKT | DA | DML | IT | FIN |
|---|---|---|---|---|---|---|---|---|---|---|
| 21 | Monthly scoring run | Monthly | I | I | I | I | C | **A/R** | R | I |
| 22 | Publish the save list to the CRM | Monthly | I | **A** | I | I | C | R | R | I |
| 23 | Work the save list (customer contact) | Daily | I | **A** | R | I | I | I | I | I |
| 24 | Maintain the randomised holdout group | Monthly | I | **A** | C | C | **R** | C | I | I |
| 25 | Record retention outcomes | Daily | I | **A** | R | I | C | I | C | I |
| 26 | Measure the realised save rate | Quarterly | I | C | I | C | **A/R** | C | I | **C** |
| 27 | Monitor model calibration and drift | Monthly | I | I | I | I | C | **A/R** | I | I |
| 28 | Retrain and revalidate the model | Half-yearly | I | C | I | I | C | **A/R** | C | I |
| 29 | Review offer effectiveness by segment | Quarterly | I | C | I | **A/R** | R | I | I | C |
| 30 | Report benefit realisation against the case | Quarterly | **A** | C | I | I | R | I | I | **R** |
| 31 | Review and re-baseline assumptions | Annually | **A** | C | I | C | R | C | I | **R** |

## 4. Decision rights

| Decision | Owner | Consulted | Notes |
|---|---|---|---|
| Churn risk threshold | **RM** | DA, DML, FIN | A business trade-off between wasted contacts and missed churners, not a statistical choice. DA supplies the precision/recall table; RM decides. |
| Retention incentive value and structure | **MKT** | FIN, RM | Bounded by the cost envelope in the business case |
| Save-list length and capacity allocation | **RM** | CSL, FIN | Constrained by FR-06 (economic threshold) and FR-07 (capacity) |
| Save-rate assumption used for planning | **FIN** | DA, RM | Must be replaced by the measured value once FR-11 outcome data exists |
| Model algorithm and specification | **DML** | DA | Interpretability is a stated requirement (NFR-04), so a change away from a directly interpretable model requires CRO agreement |
| Which customers are excluded from contact | **MKT** | RM, IT | Consent and contact-frequency policy sits with Marketing |
| Definition of revenue at risk | **DA** | FIN, CRO | Locked by FR-02 and FR-03; changing it changes every figure in the business case |
| Go-live and rollback | **CRO** | RM, IT, DML | |

## 5. Escalation

| Trigger | Escalates to | Response |
|---|---|---|
| Calibration gap exceeds 10 points in any risk band (FR-12) | DML → DA → RM | Suspend the affected band's alerts, investigate, retrain if confirmed |
| Realised save rate falls below the 13.6% break-even | RM → FIN → CRO | Re-run the business case with the measured rate; revise or stop the programme |
| Monthly scoring run fails or data arrives late | IT → DML → RM | Work the previous cycle's list; flag the gap in the dashboard |
| Save list exceeds team capacity for two consecutive cycles | RM → CSL → CRO | Rebalance capacity or raise the economic threshold |
| Complaint volume rises on contacted customers | CSL → MKT → RM | Review scripting and contact frequency; consider suppressing low-value contacts |

## 6. Note on the analyst's accountability boundary

The Data Analyst is accountable for the integrity of the analysis - the definition of revenue
at risk, the model's validity, and the honesty of the distinction between measured and assumed
values. The Analyst is **not** accountable for the save rate achieved, which depends on agent
execution and offer quality, nor for the decision on how many customers to contact, which is a
capacity and appetite judgement owned by the Retention Manager.

That boundary matters in practice: it is what keeps the analyst free to report a break-even
save rate of 13.6% and an unverified planning assumption of 25% without being pressed to
defend a number that the data cannot support.
