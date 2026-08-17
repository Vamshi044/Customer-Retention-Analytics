# Change Impact Assessment

| | |
|---|---|
| **Document** | Change Impact Assessment |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Change** | Reactive cancellation handling → proactive, revenue-prioritised retention |
| **Status** | Baselined |

The substance of this change is not the model. It is that the retention team stops waiting for
the phone to ring and starts working a list that the company generates. That inverts who
initiates the conversation, and almost every impact below follows from that inversion.

---

## 1. People

| Group | Size | Impact | Severity | Mitigation |
|---|---|---|---|---|
| Retention agents | ~5 FTE | Shift from inbound cancellation handling to outbound proactive calls. Different conversation: the customer has not asked to leave and may not have consciously decided to. | **High** | Outbound-specific scripting, objection handling for "why are you calling me", and role-play training before go-live |
| Retention Manager | 1 | New accountability for a save rate that is now measured against a holdout, and for allocating capacity against a ranked list rather than a queue | **High** | Dashboard training; explicit agreement that the first cycle is a measurement exercise, not a performance target |
| Customer support agents | Wider team | Inbound cancellations continue. Agents now see a risk score and revenue context on the customer record | Medium | Short briefing on how to read the score; clear rule that the score informs but does not dictate the offer |
| Marketing | 2-3 | Offer design becomes segment-specific and measurable. Existing beliefs about offer performance will be challenged | Medium | Walk through the offer confounding analysis before it is presented more widely; frame it as improved measurement rather than past error |
| Data Analyst | 1 | Ongoing ownership of assumptions, calibration reporting and quarterly benefit reporting | Low | Documented pipeline; single-command re-run |
| Data / ML team | 1-2 | New production model to monitor and retrain | Medium | Interpretable model with a documented monitoring rule (FR-12) |
| Finance | 1 | New benefit-realisation reporting line | Low | Business case regenerates from the assumption register |

### The people risk that matters most

Agents currently succeed by being persuasive at the moment of cancellation. The new process
asks them to call customers who have **not** said they are leaving, roughly 30% of whom would
have stayed anyway at the 0.50 threshold. Agents will experience some of these calls as
pointless, and a precision figure of 70.7% needs to be communicated honestly up front:
**roughly three in ten contacts will be a customer who was never going to leave.** That is
expected, it is priced into the business case, and it is not a sign the model is wrong.

If that is not explained before go-live, agents will conclude the list is unreliable and
quietly stop trusting it, which is the most likely single cause of failure for this initiative.

## 2. Process

| Process | Current state | Future state | Change type |
|---|---|---|---|
| Churn identification | Customer calls to cancel | Monthly model scoring of the active base | **New** |
| Retention prioritisation | Inbound queue order | Ranked by expected retained revenue | **Replaced** |
| Customer contact | Inbound only | Outbound campaign plus inbound | **Extended** |
| Offer decisioning | Agent discretion | Tiered by risk/value segment | **Replaced** |
| Outcome recording | Cancellation reason, unused | Contact, offer and outcome captured against the save list, with a holdout | **New** |
| Save-rate measurement | Not measured | Quarterly, contacted versus holdout | **New** |
| Churn reporting | Monthly backward-looking report | Dashboard with forward-looking exposure | **Replaced** |
| Assumption review | n/a | Annual re-baselining | **New** |

### New operating rhythm

| Cadence | Activity | Owner |
|---|---|---|
| Monthly | Scoring run; save list published to CRM; calibration check | Data/ML team |
| Daily | Agents work the list in priority order; outcomes logged | Retention Manager |
| Monthly | Holdout group assigned and protected from contact | Retention Manager / Data Analyst |
| Quarterly | Realised save rate measured; offer effectiveness reviewed; benefit reported | Data Analyst / Finance |
| Half-yearly | Model retrained and revalidated | Data/ML team |
| Annually | Cost and save-rate assumptions re-baselined | Finance |

### Process risk: the holdout will be under pressure

A randomised holdout means deliberately **not** contacting some at-risk, sometimes valuable,
customers. The first time a holdout customer churns, there will be pressure to abandon the
holdout. Without it the save rate cannot be separated from customers who would have stayed
anyway, and the programme loses the only mechanism that would ever tell it whether it works.
The holdout should be agreed and its purpose documented at sponsor level **before** go-live,
not defended afterwards.

## 3. Technology

| Component | Impact | Effort | Owner |
|---|---|---|---|
| Data pipeline | Monthly extract of customer, billing and service data into the analytical layer | Medium | IT |
| Scoring job | Scheduled monthly execution of the model | Low | Data/ML |
| CRM | New work-queue object for the save list; fields for contact date, offer, outcome and holdout flag | **High** | IT |
| Power BI | Report authored and published to the Service; scheduled refresh | Medium | Data Analyst |
| Access control | Save list contains customer identifiers and revenue - access restricted to retention and analytics roles | Medium | IT |
| Monitoring | Calibration check with alerting on a >10 point gap | Low | Data/ML |

### Honest statement of what is and is not automated

The analytical pipeline runs end to end from one command and regenerates every figure. The
Power BI report file is **authored manually** in Power BI Desktop from the exported data layer
and the supplied measure definitions; only its data refresh is automatic. CRM integration is a
genuine build, not a configuration change, and is the largest single technology item.

## 4. Reporting

| Report | Change | Audience |
|---|---|---|
| Monthly churn report | Superseded by the dashboard | Leadership |
| Executive overview | **New** - churn rate, customers at risk, revenue at risk, high-risk count | CRO, leadership |
| Revenue risk page | **New** - exposure by contract, tenure and segment | CRO, Finance |
| Retention operations page | **New** - save list, segment mix, expected retained revenue | Retention Manager |
| Churn driver report | **New** - odds ratios refreshed each retrain | Marketing, leadership |
| Save-rate report | **New** - contacted versus holdout | Retention Manager, Finance |
| Benefit realisation | **New** - actual against business case | CRO, Finance |

### A reporting change that will need managing

Two published figures will change materially, and both will be noticed:

1. **"Revenue at risk" falls from $3.68M to $968K.** This is a correction, not a deterioration:
   the old figure was the historical revenue of customers who had already left, which no
   programme can recover. Anyone who has quoted the larger number will need the distinction
   explained before the dashboard is circulated, or the correction will look like a downgrade.
2. **Offer performance rankings change.** Offers are almost perfectly ordered by their holders'
   tenure (correlation -0.86), so the existing ranking largely measures who accepted each
   offer. Marketing should see this before it reaches leadership.

## 5. Operations

| Area | Impact | Mitigation |
|---|---|---|
| Agent capacity | 1,321 outbound contacts per annual cycle against a 12,000 capacity - comfortably absorbed | Monitor as list length responds to the measured save rate |
| Call mix | Shift toward outbound, which has different handling times and success patterns | Rebaseline agent metrics; do not judge outbound calls against inbound conversion norms |
| Incentive spend | Up to $66,050 in incentives per cycle at current list size | Bounded by the business case; approval rules per segment |
| Customer experience | Some customers contacted who had no intention of leaving | Contact-frequency caps; suppression list; monitor complaints |
| Consent and compliance | Outbound contact subject to marketing consent | Marketing owns suppression rules; applied before the list reaches agents |
| Data privacy | Save list exposes revenue and risk scores at customer level | Restrict access; do not export beyond the retention function |

## 6. Risks and mitigations

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-1 | Realised save rate falls below the 13.6% break-even | Medium | High | Break-even published up front; first cycle designed as measurement; stop/revise decision point defined in the RACI escalation path |
| R-2 | Agents lose confidence because ~30% of contacts were never going to churn | **High** | High | Communicate precision honestly before go-live; report save rate against holdout, not raw retention |
| R-3 | Holdout group abandoned under pressure | Medium | High | Sponsor-level agreement before go-live; holdout protected in the CRM |
| R-4 | Model degrades unnoticed | Medium | High | FR-12 calibration monitoring with a 10-point alert threshold |
| R-5 | Retention discounts erode the revenue being protected | Medium | Medium | Not modelled in the current business case - flagged as a limitation; track realised revenue per saved customer |
| R-6 | CRM integration slips, leaving the list unusable operationally | Medium | High | Interim manual CSV process from `data/processed/retention_save_list.csv` |
| R-7 | Customers react badly to unsolicited retention calls | Low | Medium | Frequency caps, consent checks, complaint monitoring |
| R-8 | Offer confounding finding is read as blame of past marketing decisions | Medium | Low | Frame as improved measurement; brief Marketing first |

## 7. Readiness checklist

- [ ] Sponsor has agreed the revenue-at-risk definition change and the holdout design
- [ ] Finance has accepted the cost assumptions and the break-even framing
- [ ] Retention Manager has reviewed a live save list and confirmed it is workable
- [ ] Agents trained on outbound scripting, and on why ~30% of contacts will be false positives
- [ ] Marketing has reviewed the offer confounding analysis
- [ ] CRM work queue, outcome fields and holdout flag delivered and tested
- [ ] Consent and suppression rules applied ahead of the list
- [ ] Dashboard published and access granted
- [ ] Calibration monitoring scheduled with an alert owner named
- [ ] Rollback agreed: revert to inbound-only handling; the analysis remains available as reporting
