# Bed Management and Capacity Escalation SOP

**Hospital:** Demo General Hospital (synthetic document for the HospitalOps AI demo)
**Owner:** Operations Manager, Patient Flow
**Applies to:** All inpatient departments (ICU, Emergency, General Ward, Cardiology, Surgery, Maternity, Orthopaedics, Paediatrics)
**Review:** Every 12 months

## 1. Purpose

This SOP sets how the hospital watches bed occupancy and what happens at each escalation level. It covers operational capacity only. Clinical decisions on who is admitted, moved or discharged stay with the treating clinician.

## 2. Occupancy levels

Occupancy is occupied beds divided by usable beds (beds not in maintenance), per department.

| Level | Occupancy | Name |
|---|---|---|
| 1 | below 75% | Normal |
| 2 | 75% to 84% | Moderate pressure |
| 3 | 85% to 94% | High pressure |
| 4 | 95% and above | Critical |

## 3. Actions by level

**Level 1, Normal.** Routine bed meeting once a day at 09:00.

**Level 2, Moderate.** Department charge nurse checks expected discharges for the day and confirms them with the bed manager by 11:00.

**Level 3, High.**
- Bed huddles at 09:00, 13:00 and 17:00.
- Discharge lounge opens and takes patients who are medically ready to leave.
- Bed manager reviews beds in maintenance and asks Facilities for the earliest return to service.
- The operations manager reviews any recommendation raised by the monitoring agent within 2 hours.

**Level 4, Critical.**
- All Level 3 actions.
- Operations manager on call is informed within 30 minutes.
- Surge capacity may be opened under the Surge Capacity Activation Policy.
- Planned (elective) admissions for the next 24 hours are reviewed with the surgical lead. Only a clinician may defer a patient's procedure.

## 4. Forecast and trend triggers

Escalate one level early when either is true:
- the upper range of the 7-day bed forecast reaches usable capacity within 3 days, or
- admissions to the department rose by 20% or more week on week.

## 5. Records

Every escalation, and every decision on an AI recommendation, is recorded in the system audit log with the name of the person and the reason.
