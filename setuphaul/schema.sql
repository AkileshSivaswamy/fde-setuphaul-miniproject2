PRAGMA foreign_keys=ON;
CREATE TABLE drivers(id TEXT PRIMARY KEY);
CREATE TABLE facilities(id TEXT PRIMARY KEY, name TEXT, opens INTEGER, closes INTEGER,
    grace INTEGER, cutoff INTEGER);
CREATE TABLE docks(id TEXT PRIMARY KEY, facility TEXT REFERENCES facilities, kind TEXT,
    max_tonnes INTEGER);
CREATE TABLE shipments(id TEXT PRIMARY KEY, driver TEXT REFERENCES drivers, facility TEXT REFERENCES facilities,
    kind TEXT, tonnes INTEGER, unload INTEGER, priority INTEGER, planned_eta INTEGER,
    due INTEGER, regulated INTEGER NOT NULL DEFAULT 0);
CREATE TABLE slots(id TEXT PRIMARY KEY, dock TEXT REFERENCES docks, start INTEGER NOT NULL,
    end INTEGER NOT NULL CHECK(end>start), blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE events(id TEXT PRIMARY KEY, dock TEXT REFERENCES docks, start INTEGER, end INTEGER, kind TEXT);
CREATE TABLE appointments(id INTEGER PRIMARY KEY, shipment TEXT NOT NULL REFERENCES shipments,
    slot TEXT NOT NULL REFERENCES slots, state TEXT NOT NULL CHECK(state IN ('confirmed','unloading','completed','cancelled')));
CREATE UNIQUE INDEX active_slot ON appointments(slot) WHERE state IN ('confirmed','unloading');
CREATE UNIQUE INDEX active_shipment ON appointments(shipment) WHERE state IN ('confirmed','unloading');
CREATE VIEW active_bookings AS SELECT a.*, s.dock,s.start,s.end
    FROM appointments a JOIN slots s ON s.id=a.slot WHERE a.state IN ('confirmed','unloading');
CREATE TRIGGER protect_insert BEFORE INSERT ON appointments WHEN NEW.state IN ('confirmed','unloading')
AND EXISTS(SELECT 1 FROM active_bookings b JOIN slots s ON s.id=NEW.slot
    WHERE b.dock=s.dock AND b.start<s.end AND s.start<b.end)
BEGIN SELECT RAISE(ABORT,'overlapping dock booking'); END;
CREATE TRIGGER protect_update BEFORE UPDATE OF slot,state ON appointments WHEN NEW.state IN ('confirmed','unloading')
AND EXISTS(SELECT 1 FROM active_bookings b JOIN slots s ON s.id=NEW.slot
    WHERE b.id<>OLD.id AND b.dock=s.dock AND b.start<s.end AND s.start<b.end)
BEGIN SELECT RAISE(ABORT,'overlapping dock booking'); END;
CREATE TRIGGER protect_slot_definition BEFORE UPDATE OF dock,start,end ON slots
WHEN EXISTS(SELECT 1 FROM active_bookings WHERE slot=OLD.id)
BEGIN SELECT RAISE(ABORT,'active slot timing is immutable'); END;
CREATE TABLE checkins(shipment TEXT REFERENCES shipments, facility TEXT REFERENCES facilities,
    gate_in INTEGER NOT NULL, dock_in INTEGER, PRIMARY KEY(shipment,facility));
CREATE TABLE eta_updates(id INTEGER PRIMARY KEY, shipment TEXT REFERENCES shipments, eta INTEGER, source TEXT,
    observed INTEGER, confidence TEXT);
CREATE TABLE cases(shipment TEXT PRIMARY KEY REFERENCES shipments, state TEXT NOT NULL DEFAULT 'new',
    reason TEXT, eta INTEGER, earliest INTEGER, leave_by INTEGER, requires_finish INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 0,
    confidence TEXT, outcome TEXT, booked_slot TEXT REFERENCES slots);
CREATE TABLE history(id INTEGER PRIMARY KEY, shipment TEXT REFERENCES shipments, party TEXT, detail TEXT);
CREATE TABLE receipts(key TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE offers(id INTEGER PRIMARY KEY, shipment TEXT REFERENCES shipments, slot TEXT REFERENCES slots,
    version INTEGER, issued REAL);
CREATE TABLE requests(id INTEGER PRIMARY KEY, offer INTEGER REFERENCES offers UNIQUE, shipment TEXT REFERENCES shipments,
    slot TEXT REFERENCES slots, received REAL, status TEXT DEFAULT 'queued');
CREATE UNIQUE INDEX one_pending ON requests(shipment) WHERE status='queued';
CREATE TABLE escalations(shipment TEXT PRIMARY KEY REFERENCES shipments, packet TEXT, acknowledged INTEGER DEFAULT 0);
CREATE TABLE outbox(id INTEGER PRIMARY KEY, shipment TEXT REFERENCES shipments, detail TEXT, state TEXT DEFAULT 'prepared');
