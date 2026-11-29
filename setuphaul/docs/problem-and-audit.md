# Problem Definition Sheet and data audit

**SetuHaul Logistics | Akilesh Sivaswamy | FDE Academy**

## Problem definition

When a driver reports a delay, use the driver’s conversation, transport records, gate status and warehouse constraints to identify a viable replacement. Let the driver compare windows and explicitly choose one. Allocate competing requests across the facility without promising one dock to two trucks. An unresolved exception must reach Operations with enough information for a human decision.

| Input class | What the prototype uses |
|---|---|
| Recorded facts | Driver assignment, shipment and destination, dock type/load limit, booked interval, receiving rules, gate-in, dock events, and recorded priority. These still need consistency checks. |
| Estimates | Driver-declared ETA, relative delay based on the planned ETA, and expected unload duration. No GPS. Keep ETA provenance visible. |
| Policy assumptions for approval | Priority 1 ranks ahead of 2 and 3. Earliest shipment due time then acceptance sequence breaks ties. Show up to three windows. A request is closed on allocation or withdrawal. Options expire after 15 minutes. A relative estimate carries a 15-minute buffer. |
| Unknowns | Live labour and equipment, facility-specific exception policies, exact event recovery times, actual post-rebooking waits and source freshness limits. Confirm these before field deployment. |

**Scale from the brief (p. 1).** 280–360 loads daily, 6 destination facilities, 32 dock doors, 190–240 appointments daily, and 20–35 driver messages during a 30-minute disruption spike. Five coordinators work per shift. This is design context. The tests establish correctness for the fixtures and a ten-way collision, not throughput at that operating scale.

**Authority by party.** Driver reports the reason, arrival estimate and constraints. Dispatcher validates the assigned driver and owns follow-up on the revised plan. SetuHaul Operations runs allocation and takes over exceptions. Warehouse planner owns compatibility, local rules and dock status. Consignee sees the arrival update or a pending review. Gate scans are backend evidence feeding warehouse and operations, and the prototype keeps their timestamps distinct from booked times.

## Data audit

**Evidence scope.** The Academy brief (pp. 6–8) describes a separate 4 August 2026 SQLite snapshot with 18 tables, 2 facilities, 9 docks and 21 shipments. Only the PDF was supplied. All results below come from the supplied project’s synthetic fixture (2 facilities, 9 docks, 7 shipments). Every listed finding has a query and measured result. Fixture IDs beginning with DEMO are intentionally different from Academy shipment IDs. See [audit.sql](../audit.sql) for complete queries and [audit-output.txt](audit-output.txt) for exact rows. Run `python3 audit.py`.

| Query | Tested issue and returned evidence | Operational consequence |
|---|---|---|
| Q1 | Two inventory-open windows overlap live dock events. JAI-DOWN overlaps D4 maintenance (E2), and REEFER-1730 overlaps D5 breakdown (E1). | Join event intervals before display and again before commit. This is the top issue: an apparently open reefer slot would create a false promise. |
| Q2 | One overlapping sellable slot pair with distinct IDs. JAI-1700 and JAI-1730 occupy D1 together from 17:30 to 18:00. | Unique slot IDs alone leave an interval gap. Protect the physical dock with half-open interval checks and database triggers. |
| Q3 | Two sources give DEMO-101 ETA values 16:25 and 16:55 at the same observation time, a 30-minute difference. | Ask for a current explicit ETA when no gate evidence exists. Route an unresolved conflict to Operations. |
| Q4 | DRV-01 has two active shipments, DEMO-101 and DEMO-105, at different facilities. | Ask for a shipment ID and validate against the driver assignment. |
| Q5 | DEMO-106 lacks gross tonnes. | Warehouse compatibility cannot be established. Send to Operations for verification. |
| Q6 | REEFER-2000 is inventory-open, but starts at 20:00, after the 19:00 Jaipur local start cutoff. | Enforce facility constraints after joining windows and docks. |
| Q7 | DEMO-102 planned arrival is 15:55, but gate-in is 16:20 and dock-in is missing. | Treat gate-in as factual arrival and avoid treating a booked window as service start or waiting time. |

## Reconcile with the Academy source when available

Run `python3 audit.py --inspect-source path/to/academy.sqlite`. It reports the actual DDL, views, row counts, foreign-key check and quick integrity check in read-only mode. Map the recorded appointment status/current flag to the active predicate, `appointment_slots` to slots, `dock_status_events` to events, and `facility_rules` to gates such as cutoff. Compare all timestamp offsets on one timeline and use the actual view definitions, including `v_latest_eta` and `v_slot_availability`. Rerun the seven checks and record exact Academy IDs and row counts, plus any additional issues. The fixture SQL uses its own schema.
