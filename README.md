## 1. What air traffic control does that SetupHaul can borrow

The closest analogy is **sequencing access to a scarce resource under changing conditions**. A tower sequences aircraft around runway availability and separation requirements. SetupHaul sequences trucks around dock availability, vehicle compatibility, and receiving rules. Airport teams also coordinate readiness estimates and share updates when the plan changes. [faa.gov](https://www.faa.gov/air_traffic/publications/atpubs/aim_html/chap4_section_4.html?pubDate=20260402\&utm_source=chatgpt.com)

| ATC or airport technique | SetupHaul equivalent |
|---|---|
| **Sequence movements within hard constraints.** Tower controllers adjust the arrival and departure sequence to maintain separation. [faa.gov](https://www.faa.gov/air_traffic/publications/atpubs/aim_html/chap4_section_4.html?pubDate=20260402\&utm_source=chatgpt.com) | Eliminate incompatible, blocked, or overlapping dock windows before ranking any truck. A high priority cannot make an infeasible slot usable. |
| **Meter traffic by time.** The FAA’s Time-Based Flow Management tool schedules aircraft through defined points using estimated arrival times, spacing, and capacity. It supports terminal and en-route traffic management. [faa.gov](https://www.faa.gov/air_traffic/publications/atpubs/foa_html/chap18_section_25.html?utm_source=chatgpt.com) | Use the revised ETA or verified gate-in to judge when a truck can use a dock. Recheck the window when Operations allocates it. |
| **Share milestones across teams.** EUROCONTROL’s Airport Collaborative Decision Making distinguishes estimated aircraft readiness from the target time for start-up approval. Changes to milestones update downstream estimates and alerts. [EUROCONTROL](https://www.eurocontrol.int/publication/eurocontrol-specification-airport-collaborative-decision-making-cdm?trk=public_post_comment-text\&utm_source=chatgpt.com) | Keep **ETA reported**, **option offered**, **request queued**, and **booking confirmed** distinct. Each party sees the milestone it needs to act on. |

For your presentation, I’d describe SetupHaul as **rule-based sequencing with human escalation**. The prototype ranks queued requests by **priority tier → shipment due time → request order**. It then rechecks the requested window and commits the booking in SQLite. That ranking is SetupHaul’s business policy. The ATC inspiration is the discipline of separating capacity checks, sequencing, and confirmation.

## 2. How to assign values manually halfway through a run

You can change values at three different levels:

| What you want to change | Where to change it |
|---|---|
| A driver’s ETA or latest finish | In the **Driver** board, enter a message such as `ETA 17:10. Options after 17:30. I need to leave by 19:00.` |
| The port or which database to use | Pass startup arguments, such as `py -3 app.py --port 8001 --db run/manual-test.sqlite`. |
| A shipment’s priority halfway through the scenario | Update that shipment in the running demo’s SQLite database **after queueing the requests and before clicking Run allocation**. |

**Try it by changing who wins the contested slot.** Start a fresh local test from the `SetupHaul` folder:

```powershell
py -3 app.py --db run/manual-test.sqlite
```

In the browser, use the **Driver** board to ask for `Options after 17:00` for both `DEMO-101` and `DEMO-102`. Give `DEMO-101` an explicit ETA, such as `ETA 16:50. Options after 17:00.` The app already has gate-in evidence for `DEMO-102`. Request **D1 at 17:00** for both, then leave them queued.

Open a **second PowerShell window** in the same folder and run:

```powershell
@'
import sqlite3

with sqlite3.connect("run/manual-test.sqlite") as db:
    db.execute("UPDATE shipments SET priority = ? WHERE id = ?", (1, "DEMO-101"))
    db.execute("UPDATE shipments SET priority = ? WHERE id = ?", (2, "DEMO-102"))
'@ | py -3 -
```

Then click **Run allocation**. I tested this change: **DEMO-101 won D1 at 17:00**, and **DEMO-102 moved to retry**. The allocator reads the priorities when it processes the queue. This makes a good live demonstration that changing policy inputs can change the winner while the one-booking constraint still holds.

If you mean a **Python variable in the code**, you can assign a value before the next line that uses it, such as `priority = 1` in a test script. A PowerShell variable such as `$priority = 1` lives in PowerShell. To affect the app, pass it through an argument the app accepts, enter it through the UI, or update the relevant test data as above.

## 3. How **All parties** relates to the five boards

**All parties is the end-to-end view of the same shipment records.** Each role board groups those records according to the work that party needs to do. Switching views changes the column labels and actions you see. The shipment ID, booking outcome, and cross-party timeline stay linked.

For example, while `DEMO-102` is waiting for allocation:

| Board | Where the same shipment appears |
|---|---|
| **All parties** | **Requested** |
| **Driver** | **Await outcome** |
| **Dispatcher / Carrier** | **Plan pending** |
| **SetupHaul Operations** | **Allocate** |
| **Warehouse Planner** | **Validate capacity** |
| **Consignee / Customer** | **Arrival pending** |

Once the booking commits, **All parties** moves the card to **Confirmed**. The Dispatcher sees **Revised plan**, the Warehouse sees **Dock plan**, and the Consignee sees **Update ready**. If Operations has to take over, the shared board shows **Escalated**, while the Consignee sees **Review pending**. Open **Cross-party timeline** on the card to trace those handoffs in order.

The six boards are role-based views for the demo. Separate logins and access permissions are outside the current prototype.
