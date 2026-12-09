# Surge Capacity Activation Policy

**Hospital:** Demo General Hospital (synthetic document for the HospitalOps AI demo)
**Owner:** Director of Operations
**Review:** Every 12 months

## 1. What surge capacity is

Surge beds are extra, temporarily staffed beds opened in a department when demand exceeds normal capacity. They are not permanent beds. Each surge bed needs staff, equipment and a physical space before it can be used.

## 2. Who may approve

| Surge size | Approver |
|---|---|
| Up to 4 beds in one department for up to 48 hours | Operations manager on duty |
| More than 4 beds, or more than 48 hours | Director of Operations |
| Surge in more than two departments at once | Director of Operations and Chief Medical Officer together |

A recommendation from the HospitalOps AI optimizer to open surge beds is advice only. It is not applied until an approver records an Approve or Modify decision with a reason.

## 3. Conditions before opening a surge bed

1. Staff are available at the ratios in the Staffing Escalation SOP. If staffing is the binding limit, fewer beds are opened.
2. Required equipment is available (see the Equipment Allocation SOP). An ICU surge bed needs a ventilator and a patient monitor.
3. Infection-control cleaning of the space is complete.

## 4. Maximum surge per department

| Department | Maximum surge beds |
|---|---|
| ICU | 2 |
| Emergency | 6 |
| General Ward | 8 |
| Cardiology | 3 |
| Surgery | 4 |
| Maternity | 2 |
| Orthopaedics | 3 |
| Paediatrics | 2 |

## 5. Closing surge beds

Surge beds are closed when the department stays below 85% occupancy for 24 hours. The bed manager records the closure.

## 6. Review

Each activation is reviewed at the weekly operations meeting: trigger, beds opened, hours open, and whether the forecast that prompted it was accurate.
