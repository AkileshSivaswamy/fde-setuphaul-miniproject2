# SetuHaul Dispatch

FDE Academy mini project by Akilesh Sivaswamy. Driver exception chat, safe dock rebooking and six Kanban views: one for each party and one shared board.

## Run the local prototype

From the extracted project directory:

```bash
python3 app.py
```

Open **http://127.0.0.1:8000**. On Windows, run `py -3 app.py`. Use `--db run/new-demo.sqlite` to start a clean instance without overwriting the original. The local app binds to localhost and saves its run in `run/dispatch.sqlite` by default.

1. Use **All parties** to see the shared board. Click **Driver**, select DEMO-101 and enter “Tyre damaged near Neemrana. Around 90 minutes late. I have another pickup.”
2. Follow the [scenario script](docs/scenario.md). Driver and Dispatcher can withdraw a queued request. Operations runs allocation and acknowledges handoffs. Warehouse reviews capacity and Consignee records a simulated update.
3. Open **Cross-party timeline** on a card to trace the same shipment across the views. All views are demo perspectives, and do not authenticate by role.

**Hosted walkthrough:** [SetuHaul Dispatch](https://setuhaul-dispatch.s-akilesh-3635.chatgpt.site). This private link plays the recorded SQLite states through the same six views, with Next step and Previous step. For free-text input, transactional booking and the proof, run the local prototype.

## Runtime and versions

| Component | Version |
|---|---|
| Python | 3.10+ required. Verified on CPython 3.12.14. |
| SQLite | Python standard-library driver. Verified with SQLite 3.53.1. |
| HTTP / tests | Python standard-library http.server, urllib, and concurrent.futures. Same as CPython above. |
| Frontend | Standard HTML/CSS and ES2022 JavaScript. No frontend library or build dependency. Syntax validated with Node.js 24.22.3. |
| PDF generation | ReportLab 4.4.9 used for submitted PDFs only. No runtime dependency. |

No API key, pip package or external model is required. The message parser supports common delay, ETA, cutoff and ordinal-selection phrases. It asks for missing information. Structured code and SQLite control capacity and commitment. Gmail, WhatsApp and real consignee messaging are simulated or absent.

## Evidence

| Deliverable | File or command |
|---|---|
| Problem definition and data audit | [Problem and audit](docs/problem-and-audit.md), [SQL queries](audit.sql), [query results](docs/audit-output.txt). Run `python3 audit.py`. |
| Thirteen decisions | [Decision register](docs/decisions.md). |
| Scenario run | [Run script](docs/scenario.md), [captured transcript](docs/scenario-output.txt). Run `python3 replay.py`. |
| Integrity proof | [Test](integrity.py), [captured result](docs/integrity-output.txt). Run `python3 integrity.py`. |
| Client readout | [One-page PDF](docs/SetuHaul_Client_Readout.pdf). |
| Submission template | [Submission guide](docs/SetuHaul_Submission.pdf). |

## Data and allocation

The brief's Academy SQLite file was unavailable. The project uses the explicitly synthetic `fixture.sql` and starts the operational clock at 16:30 IST on 4 August 2026. The offer TTL uses real elapsed time. The app shows up to three windows as non-binding options. Warehouse constraints and active assignments are re-read at allocation. An operations batch uses priority tier, recorded deadline, then request ID. `BEGIN IMMEDIATE` serializes writes before the decision reads. Partial unique indexes and half-open interval triggers protect the slot, shipment and dock. Closing the old appointment, inserting the new booking and preparing the notification share one transaction. Confirmed rebookings are terminal in this demo.

A hosted replay is included in `web/replay.json`, generated using `python3 replay.py --export web/replay.json`. No document from the Academy, real driver data or keys are included. The prototype lacks role authentication, live data and notification integrations, a background allocator, SLA monitoring, and a facility-wide optimizer. Use trusted local input only. Real deployments need identity binding, routing of human approvals, facility policy validation and throughput tests.
