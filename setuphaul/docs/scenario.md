# Scenario run script

**Setup.** From the project folder, run `python3 replay.py`. For an on-screen walkthrough start `python3 app.py` and open the scripted walkthrough in the footer. In local interactive mode the same steps can be performed in the Driver and All parties boards. To show the identity-only interaction (step 1), use the scripted walkthrough because local card selection already supplies a shipment ID.

| Step | What to show |
|---|---|
| 1 | Driver DRV-01 says “I need a later dock slot.” Two shipments match. Ask for the shipment. |
| 2–3 | DEMO-101 reports tyre damage and 90 minutes late. Ask about vehicle availability and revised ETA. Driver replies “Tyre fixed. ETA 16:50. I have a next pickup.” Ask for latest finish. |
| 4 | Driver says “Anything after 17:00. I need to leave by 19:00.” Compare D1 17:00, D1 17:30 and D2 18:00. No window is booked by the search. |
| 5–7 | DEMO-102 asks for options after 17:00. Gate-in supplies the arrival fact. Both drivers request D1 at 17:00. Show both cards in Requested. |
| 8 | Run allocation. The priority-1 truck DEMO-102 wins. DEMO-101 sees a refusal and its earlier appointment remains on record. |
| 9–11 | Refresh DEMO-101. D1 at 17:00 and 17:30 disappear because their physical intervals conflict with the winning booking. Request D2 at 18:00 and confirm it. Existing D6 work remains fixed. |
| 12 | Open Consignee and show the recorded simulated notice for DEMO-102. Open the shared shipment timeline to trace the same case across boards. |
| 13 | Reefer DEMO-103 reports ETA 17:10 and must finish by 19:00. D5 at 17:30 is blocked by a breakdown. The 20:00 window fails the receiving cutoff. End on the one Operations-owned escalation and its packet. |

[Executed transcript with exact request and response fields](scenario-output.txt)

**Measured in this scripted fixture.** Three unique exception shipments, two automated resolutions, one safe handoff. Three clarification prompts for DEMO-101 and none for the other two. Of the two claims on the contested slot, one goes stale at allocation due to the newly committed booking. Both commitments obey the priority and feasibility policy. No priority violation in the two batches. In the synthetic demo’s initially serviceable replacement windows on D1/D2 (17:00–19:00), both physically non-overlapping hours are allocated. Actual post-rebooking gate-to-dock wait is unavailable: replay stops before those trucks dock. The transcript reports local execution time for scripted operations and omits network and driver response time.
