# Governance of AI Recommendations and Operational Alerts

**Hospital:** Demo General Hospital (synthetic document for the HospitalOps AI demo)
**Owner:** Director of Operations and Information Governance
**Review:** Every 12 months

## 1. Principle

HospitalOps AI is an operational decision-support tool. It forecasts demand, runs what-if simulations and proposes bed and resource plans. It does not diagnose, prescribe, or decide on individual patients, and it does not change anything in the hospital by itself.

## 2. Human approval

Every recommendation from the monitoring agent waits for a person:
- **Approve:** the plan is accepted as written.
- **Modify:** the plan is accepted with changes; the changed actions are recorded.
- **Reject:** the plan is not followed.

A reason is required for every decision. Only operations managers and administrators can decide. Doctors can view recommendations and alerts.

## 3. Audit

Each decision is written to the audit log with: the agent's conclusion, the tools it used, the recommended actions, the human decision, the reason, the person's name and the time. Audit entries are not edited or deleted.

## 4. Response times

| Alert severity | Review within |
|---|---|
| Critical | 30 minutes |
| High | 2 hours |
| Medium | Next bed meeting |

## 5. Understanding the numbers

Forecasts are statistical estimates with an uncertainty range. Simulations are hypothetical scenarios. Optimizer plans are proposals based on the data in the system. All three are shown with their assumptions and must be checked against the situation on the wards before acting.
