-- Q1 Unavailable dock windows marked open in slot inventory.
SELECT s.id AS slot,d.id AS dock,e.id AS event,e.kind
FROM slots s JOIN docks d ON d.id=s.dock JOIN events e ON e.dock=d.id
AND e.start<s.end AND s.start<e.end WHERE s.blocked=0 ORDER BY s.id;

-- Q2 Different slot IDs offer overlapping physical capacity on one dock.
SELECT a.dock,a.id AS slot_a,b.id AS slot_b,MAX(a.start,b.start) AS overlap_start,
 MIN(a.end,b.end) AS overlap_end
FROM slots a JOIN slots b ON a.dock=b.dock AND a.id<b.id
AND a.start<b.end AND b.start<a.end ORDER BY a.dock,a.id,b.id;

-- Q3 Conflicting same-observation ETA values by source.
SELECT a.shipment,a.source,a.eta,b.source AS other_source,b.eta AS other_eta,
 ABS(a.eta-b.eta) AS difference_minutes
FROM eta_updates a JOIN eta_updates b ON a.shipment=b.shipment
AND a.observed=b.observed AND a.id<b.id AND a.eta<>b.eta;

-- Q4 Driver identity alone is ambiguous across active shipments.
SELECT s.driver,COUNT(*) AS active_shipments,GROUP_CONCAT(s.id) AS shipments
FROM shipments s JOIN active_bookings a ON a.shipment=s.id
GROUP BY s.driver HAVING COUNT(*)>1;

-- Q5 Missing data required for truck/dock feasibility.
SELECT id,kind,tonnes,unload FROM shipments WHERE tonnes IS NULL OR unload IS NULL OR unload<=0;

-- Q6 Open inventory after local receiving cutoff or outside facility hours.
SELECT f.id AS facility,s.id AS slot,s.start,s.end,f.cutoff
FROM slots s JOIN docks d ON d.id=s.dock JOIN facilities f ON f.id=d.facility
WHERE s.blocked=0 AND (s.start>f.cutoff OR s.start<f.opens OR s.end>f.closes);

-- Q7 Driver ETA is not evidence of physical arrival. Gate-in, when present, controls release.
SELECT s.id,s.planned_eta,i.gate_in,i.dock_in
FROM shipments s JOIN checkins i ON s.id=i.shipment AND s.facility=i.facility
WHERE i.gate_in<>s.planned_eta ORDER BY s.id;
