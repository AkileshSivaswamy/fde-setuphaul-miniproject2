"""Deterministic dispatch workflow. Time-of-day values refer to 4 August 2026 IST."""
from contextlib import contextmanager
from pathlib import Path
import json
import re
import sqlite3
import time

ROOT = Path(__file__).resolve().parent
NOW = 990  # Frozen operational clock for this replay: 16:30 IST.
OFFER_TTL = 900
ACTIVE = "('confirmed','unloading')"
TEAM = ('Driver', 'Dispatcher', 'Operations', 'Warehouse', 'Consignee')


def clock(value):
    return 'Unknown' if value is None else f'{value // 60:02d}:{value % 60:02d}'


class InputError(ValueError):
    pass


class Dispatch:
    def __init__(self, path):
        self.path = path

    def create(self):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        try:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA foreign_keys=ON')
            schema = (ROOT / 'schema.sql').read_text()
            fixture = (ROOT / 'fixture.sql').read_text()
            db.executescript('BEGIN IMMEDIATE;\n' + schema + fixture + '\nCOMMIT;')
        finally:
            db.close()

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def log(db, sid, party, detail):
        db.execute('INSERT INTO history(shipment,party,detail) VALUES (?,?,?)', (sid, party, detail))

    @staticmethod
    def record(db, sid):
        return db.execute('''SELECT s.*,c.state,c.reason,c.eta,c.earliest,c.leave_by,c.version,
            c.confidence,c.outcome,c.booked_slot,c.requires_finish,f.name AS destination,f.opens,f.closes,f.grace,f.cutoff,
            i.gate_in,i.dock_in
            FROM shipments s JOIN cases c ON c.shipment=s.id JOIN facilities f ON f.id=s.facility
            LEFT JOIN checkins i ON i.shipment=s.id AND i.facility=s.facility
            WHERE s.id=?''', (sid,)).fetchone()

    @staticmethod
    def current(db, sid):
        return db.execute('SELECT * FROM active_bookings WHERE shipment=?', (sid,)).fetchone()

    def candidates(self, db, c):
        return db.execute('''SELECT s.*,d.kind,d.max_tonnes FROM slots s JOIN docks d ON d.id=s.dock
            WHERE d.facility=? ORDER BY s.start,s.dock,s.id''', (c['facility'],)).fetchall()

    def why(self, db, c, slot, retain=False):
        existing = self.current(db, c['id'])
        if existing and existing['state'] == 'unloading':
            return 'Unload in progress'
        if c['regulated'] or c['tonnes'] is None or not c['unload']:
            return 'Load needs validation'
        if slot['kind'] != c['kind'] or slot['max_tonnes'] < c['tonnes']:
            return 'Vehicle or load incompatible'
        if slot['blocked']:
            return 'Slot blocked'
        if slot['start'] < c['opens'] or slot['end'] > c['closes'] or slot['start'] > c['cutoff']:
            return 'Outside receiving hours or cutoff'
        if c['eta'] is None:
            return 'Arrival time unresolved'
        release = max(NOW, c['eta'], c['earliest'] or 0)
        if not retain and slot['start'] < release:
            return 'Before earliest arrival or requested time'
        finish = max(release, slot['start']) + c['unload']
        if finish > min(slot['end'], c['leave_by'] or 1440):
            return 'Insufficient unload time or past latest finish'
        if existing and existing['slot'] == slot['id'] and not retain:
            return 'Existing appointment'
        if db.execute('''SELECT 1 FROM events WHERE dock=? AND start<? AND end>?''',
                      (slot['dock'], slot['end'], slot['start'])).fetchone():
            return 'Dock event blocks this window'
        if db.execute('''SELECT 1 FROM active_bookings WHERE dock=? AND start<? AND end>?
                         AND shipment<>?''', (slot['dock'], slot['end'], slot['start'], c['id'])).fetchone():
            return 'Capacity already booked'
        return None

    def escalate(self, db, c, reason, rejected):
        sid = c['id']
        existing = self.current(db, sid)
        packet = dict(shipment=sid, driver=c['driver'], facility=c['destination'], reason=reason,
                      exception_detail=c['reason'], eta_ist=clock(c['eta']), confidence=c['confidence'],
                      earliest_ist=clock(c['earliest']), leave_by_ist=clock(c['leave_by']),
                      current_appointment=existing['slot'] if existing else None,
                      gate_in_ist=clock(c['gate_in']), priority=c['priority'], load=c['kind'],
                      rejected_options=rejected, owner='Operations', requested_action='Review and contact dispatcher')
        db.execute('INSERT OR IGNORE INTO escalations(shipment,packet) VALUES (?,?)', (sid, json.dumps(packet)))
        db.execute("UPDATE cases SET state='escalated',outcome=? WHERE shipment=?",
                   ('Operations will review: ' + reason + '. Your appointment has not changed.', sid))
        self.log(db, sid, 'Operations', reason)
        self.log(db, sid, 'Dispatcher', 'Handoff created for human follow-up')
        self.log(db, sid, 'Consignee', 'Revised arrival pending Operations review')
        return self.outcome(db, sid)

    @staticmethod
    def outcome(db, sid):
        row = db.execute('SELECT state,outcome FROM cases WHERE shipment=?', (sid,)).fetchone()
        return dict(shipment=sid, state=row['state'], message=row['outcome'])

    def options(self, db, c):
        sid = c['id']
        ready, rejected = [], {}
        for slot in self.candidates(db, c):
            reason = self.why(db, c, slot)
            if reason:
                rejected[slot['id']] = reason
            else:
                ready.append(slot)
        if not ready:
            return self.escalate(db, c, 'No feasible replacement slot', rejected)
        self.log(db, sid, 'Warehouse', f'{len(ready)} feasible windows at search time')
        db.execute("UPDATE cases SET state='offered',outcome=? WHERE shipment=?",
                   ('Choose a window to request it. Availability can change until confirmed.', sid))
        result = self.outcome(db, sid)
        result['options'] = []
        stamp = time.time()
        for slot in ready[:3]:
            offer = db.execute('INSERT INTO offers(shipment,slot,version,issued) VALUES (?,?,?,?)',
                               (sid, slot['id'], c['version'], stamp)).lastrowid
            result['options'].append(dict(id=offer, slot=slot['id'], dock=slot['dock'],
                                          start=clock(slot['start']), end=clock(slot['end'])))
        return result

    def needs_input(self, db, sid, message):
        db.execute("UPDATE cases SET state='clarify',outcome=? WHERE shipment=?", (message, sid))
        self.log(db, sid, 'Driver', message)
        return self.outcome(db, sid)

    def chat(self, db, p):
        driver = str(p.get('driver', '')).strip().upper()
        raw = str(p.get('text', '')).strip()
        if not raw or len(raw) > 500:
            raise InputError('Enter a driver message of 1–500 characters.')
        sid = str(p.get('shipment', '')).strip().upper()
        found = re.findall(r'\bDEMO-\d+\b', raw.upper())
        if len(set(found + ([sid] if sid else []))) > 1:
            return dict(state='clarify', message='Which single shipment do you mean?')
        choices = [r[0] for r in db.execute('SELECT id FROM shipments WHERE driver=? ORDER BY id', (driver,))]
        sid = sid or (found[0] if found else choices[0] if len(choices) == 1 else '')
        if sid not in choices:
            return dict(state='clarify', message='Identify your shipment in this driver session.', choices=choices)
        c = self.record(db, sid)
        if c['state'] in ('confirmed', 'escalated', 'queued'):
            return self.outcome(db, sid)
        self.log(db, sid, 'Driver', raw)
        if c['state'] == 'new':
            self.log(db, sid, 'Dispatcher', 'Driver assignment matched to shipment')
        if c['regulated'] or re.search(r'\b(unsafe|not safe|accident|injured|emergency|hazmat)\b', raw, re.I):
            db.execute('UPDATE cases SET reason=? WHERE shipment=?', (raw, sid))
            return self.escalate(db, self.record(db, sid), 'Safety or regulated load requires human review', {})
        if c['tonnes'] is None:
            db.execute('UPDATE cases SET reason=? WHERE shipment=?', (raw, sid))
            return self.escalate(db, self.record(db, sid), 'Shipment weight missing', {})
        needs_finish = c['requires_finish'] or bool(re.search(r'\b(next pickup|another pickup|leave|finish by)\b', raw, re.I))
        if needs_finish:
            db.execute('UPDATE cases SET requires_finish=1 WHERE shipment=?', (sid,))
        if re.search(r'\b(repair|tyre|breakdown|broke down)\b', raw, re.I) and not drivable(raw):
            db.execute('UPDATE cases SET reason=? WHERE shipment=?', (raw, sid))
            return self.needs_input(db, sid, 'Is the truck drivable? Please give an arrival ETA, including repair and travel.')
        if c['reason'] and re.search(r'\b(repair|tyre|breakdown|broke down)\b', c['reason'], re.I) and not (drivable(c['reason']) or drivable(raw)):
            return self.needs_input(db, sid, 'Please confirm the truck is drivable and give the revised arrival time.')
        earlier = parse_time(raw, r'after|from')
        latest = parse_time(raw, r'leave by|finish by|before')
        declared = set(parse_times(raw, r'eta(?:\s+is)?|arriv(?:e|al)(?:\s+at)?'))
        if c['gate_in'] is None and len(declared) > 1:
            db.execute('UPDATE cases SET reason=? WHERE shipment=?', (raw, sid))
            return self.escalate(db, self.record(db, sid), 'Contradictory arrival estimates', {})
        reported = next(iter(declared), None)
        relative = re.search(r'\b(\d{1,3})\s*(hours?|hrs?|minutes?|mins?)\s+late\b', raw, re.I)
        if re.search(r'\b(after|before|leave by|eta)\s+\d{1,2}\b(?!:)', raw, re.I):
            return self.needs_input(db, sid, 'Please use 24-hour HH:MM for the time you gave.')
        ordinal = re.search(r'\b(first|second|third)\b', raw, re.I)
        if ordinal and c['state'] == 'offered' and all(x is None for x in (earlier, latest, reported, relative)):
            index = ('first', 'second', 'third').index(ordinal[1].lower())
            choices = db.execute('SELECT id FROM offers WHERE shipment=? AND version=? ORDER BY id',
                                 (sid, c['version'])).fetchall()
            if index < len(choices) and re.search(r'\b(take|book|works|request)\b', raw, re.I):
                return self.request(db, dict(shipment=sid, offer=choices[index][0]))
        eta, confidence = c['eta'], c['confidence']
        if c['gate_in'] is not None:
            eta, confidence = c['gate_in'], 'Gate verified'
        elif reported is not None:
            eta, confidence = reported, 'Driver declared'
        elif relative:
            minutes = int(relative[1]) * (60 if relative[2].lower().startswith('h') else 1)
            eta, confidence = c['planned_eta'] + minutes + 15, 'Estimate + 15 min buffer'
        if eta is not None and eta >= 1440:
            return self.needs_input(db, sid, 'Please give a same-day ETA. For next-day capacity, contact Operations.')
        earliest = earlier if earlier is not None else c['earliest']
        leave_by = latest if latest is not None else c['leave_by']
        reason = raw if drivable(raw) else c['reason'] or raw
        db.execute('''UPDATE cases SET reason=?,eta=?,confidence=?,earliest=?,leave_by=?,version=version+1
                      WHERE shipment=?''', (reason, eta, confidence, earliest, leave_by, sid))
        if eta is None:
            if c['state'] == 'clarify' and re.search(r"\b(not sure|don.t know|unknown|can.t estimate)\b", raw, re.I):
                return self.escalate(db, self.record(db, sid), 'Arrival estimate remains unverified', {})
            return self.needs_input(db, sid, 'What time will you arrive at the gate? Reply with ETA HH:MM in IST.')
        if needs_finish and leave_by is None:
            return self.needs_input(db, sid, 'What is the latest time unloading must finish? Reply with leave by HH:MM.')
        if reported is not None or relative:
            db.execute('INSERT INTO eta_updates(shipment,eta,source,observed,confidence) VALUES (?,?,?,?,?)',
                       (sid, eta, 'gate' if c['gate_in'] is not None else 'driver', NOW, confidence))
        existing = self.current(db, sid)
        c = self.record(db, sid)
        if existing and existing['state'] == 'confirmed' and not re.search(r'\b(after|options|reschedule|change|leave by)\b', raw, re.I):
            original = next((x for x in self.candidates(db, c) if x['id'] == existing['slot']), None)
            if original and max(eta, NOW) <= existing['start'] + c['grace'] and not self.why(db, c, original, retain=True):
                msg = 'Your existing appointment still works. Keep ' + existing['slot'] + '.'
                db.execute("UPDATE cases SET state='confirmed',outcome=?,booked_slot=? WHERE shipment=?",
                           (msg, existing['slot'], sid))
                self.log(db, sid, 'Operations', msg)
                return self.outcome(db, sid)
        return self.options(db, c)

    def request(self, db, p):
        offer = db.execute('SELECT * FROM offers WHERE id=? AND shipment=?',
                           (p.get('offer'), p.get('shipment'))).fetchone()
        if offer is None:
            raise InputError('Select an option issued for this shipment.')
        sid = offer['shipment']
        c = self.record(db, sid)
        prior = db.execute('SELECT * FROM requests WHERE offer=?', (offer['id'],)).fetchone()
        if prior:
            return dict(self.outcome(db, sid), request=prior['id'], request_status=prior['status'])
        if c['state'] != 'offered' or offer['version'] != c['version'] or time.time() >= offer['issued'] + OFFER_TTL:
            return dict(shipment=sid, state='stale', message='This option expired or changed. Search again.')
        request_id = db.execute('INSERT INTO requests(offer,shipment,slot,received) VALUES (?,?,?,?)',
                                (offer['id'], sid, offer['slot'], time.time())).lastrowid
        db.execute("UPDATE cases SET state='queued',outcome=? WHERE shipment=?",
                   ('Request received. Keep your existing appointment until confirmed.', sid))
        self.log(db, sid, 'Operations', 'Request queued for the next allocation batch')
        return dict(self.outcome(db, sid), request=request_id)

    def process(self, db):
        requests = db.execute('''SELECT r.*,o.version,o.issued FROM requests r JOIN offers o ON o.id=r.offer
            JOIN shipments s ON s.id=r.shipment WHERE r.status='queued'
            ORDER BY s.priority, s.due, r.id''').fetchall()
        verdicts = []
        for req in requests:
            sid = req['shipment']
            c = self.record(db, sid)
            slot = next((x for x in self.candidates(db, c) if x['id'] == req['slot']), None)
            if time.time() >= req['issued'] + OFFER_TTL or req['version'] != c['version']:
                reason = 'Option expired or changed'
            else:
                reason = 'Slot no longer exists at this facility' if slot is None else self.why(db, c, slot)
            if reason:
                db.execute("UPDATE requests SET status='declined' WHERE id=?", (req['id'],))
                db.execute("UPDATE cases SET state='retry',outcome=? WHERE shipment=?",
                           (f'{req["slot"]} was not granted: {reason}. Your previous appointment is unchanged.', sid))
                self.log(db, sid, 'Warehouse', reason)
                self.log(db, sid, 'Driver', 'Preferred option declined. Refresh to check alternatives.')
                verdicts.append(dict(self.outcome(db, sid), request=req['id']))
                continue
            db.execute("UPDATE appointments SET state='cancelled' WHERE shipment=? AND state='confirmed'", (sid,))
            db.execute("INSERT INTO appointments(shipment,slot,state) VALUES (?,?,'confirmed')", (sid, slot['id']))
            db.execute("UPDATE requests SET status='confirmed' WHERE id=?", (req['id'],))
            msg = f'Confirmed at {c["destination"]}, dock {slot["dock"]}, {clock(slot["start"])}–{clock(slot["end"])} IST.'
            db.execute("UPDATE cases SET state='confirmed',outcome=?,booked_slot=? WHERE shipment=?", (msg, slot['id'], sid))
            db.execute('INSERT INTO outbox(shipment,detail) VALUES (?,?)', (sid, msg))
            for party, detail in [('Warehouse','Replacement booking committed'), ('Driver',msg),
                                  ('Dispatcher','Revised plan available'), ('Consignee','Arrival update prepared')]:
                self.log(db, sid, party, detail)
            verdicts.append(dict(self.outcome(db, sid), request=req['id']))
        return verdicts

    def change(self, db, action, p):
        sid = p.get('shipment')
        c = self.record(db, sid)
        if c is None:
            raise InputError('Choose a shipment.')
        if action == 'refresh' and c['state'] in ('offered', 'retry'):
            db.execute('UPDATE cases SET version=version+1 WHERE shipment=?', (sid,))
            return self.options(db, self.record(db, sid))
        if action == 'cancel' and c['state'] == 'queued':
            db.execute("UPDATE requests SET status='cancelled' WHERE shipment=? AND status='queued'", (sid,))
            db.execute("UPDATE cases SET state='retry',version=version+1,outcome=? WHERE shipment=?",
                       ('Request withdrawn. Your existing appointment is unchanged.', sid))
            self.log(db, sid, 'Dispatcher', 'Pending replacement withdrawn')
            return self.outcome(db, sid)
        if action == 'acknowledge' and c['state'] == 'escalated':
            changed = db.execute('UPDATE escalations SET acknowledged=1 WHERE shipment=? AND acknowledged=0',
                                 (sid,)).rowcount
            if changed:
                self.log(db, sid, 'Operations', 'Human takeover acknowledged')
            return self.outcome(db, sid)
        if action == 'deliver' and c['state'] == 'confirmed':
            changed = db.execute("UPDATE outbox SET state='simulated' WHERE shipment=? AND state='prepared'",
                                 (sid,)).rowcount
            if changed:
                self.log(db, sid, 'Consignee', 'Notification delivery simulated')
            return self.outcome(db, sid)
        raise InputError('This action is unavailable in the current state.')

    def command(self, action, payload):
        key = payload.get('key')
        if not isinstance(key, str) or not 1 <= len(key) <= 100:
            raise InputError('Each command needs a message key.')
        canonical = json.dumps([action, payload], sort_keys=True)
        with self.connection(write=True) as db:
            prior = db.execute('SELECT * FROM receipts WHERE key=?', (key,)).fetchone()
            if prior:
                if prior['payload'] != canonical:
                    raise InputError('This message key already belongs to another command.')
                return json.loads(prior['result'])
            if action == 'chat':
                result = self.chat(db, payload)
            elif action == 'request':
                result = self.request(db, payload)
            elif action == 'process':
                result = self.process(db)
            else:
                result = self.change(db, action, payload)
            db.execute('INSERT INTO receipts VALUES (?,?,?)', (key, canonical, json.dumps(result)))
            return result

    def board(self):
        with self.connection() as db:
            cards = [dict(x) for x in db.execute('''SELECT c.*,s.driver,s.priority,s.kind,
                f.name AS destination, e.packet,e.acknowledged,a.slot AS current_slot,
                CASE WHEN o.state='simulated' THEN 1 ELSE 0 END AS delivered
                FROM cases c JOIN shipments s ON s.id=c.shipment JOIN facilities f ON f.id=s.facility
                LEFT JOIN escalations e ON e.shipment=c.shipment LEFT JOIN active_bookings a ON a.shipment=c.shipment
                LEFT JOIN outbox o ON o.shipment=c.shipment
                ORDER BY CASE c.state WHEN 'escalated' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,s.priority,c.shipment''')]
            history = [dict(x) for x in db.execute('SELECT * FROM history ORDER BY id')]
            for card in cards:
                card['packet'] = json.loads(card['packet']) if card['packet'] else None
                card['eta_label'] = clock(card['eta'])
                card['options'] = []
                if card['state'] == 'offered':
                    for row in db.execute('''SELECT o.id,o.slot,s.dock,s.start,s.end
                        FROM offers o JOIN slots s ON s.id=o.slot
                        WHERE o.shipment=? AND o.version=? AND o.issued>? ORDER BY o.id''',
                        (card['shipment'], card['version'], time.time()-OFFER_TTL)):
                        card['options'].append(dict(row) | dict(start=clock(row['start']), end=clock(row['end'])))
            return dict(cards=cards, history=history)


def parse_times(raw, marker):
    pattern = rf'\b(?:{marker})\s+([01]?\d|2[0-3]):([0-5]\d)\b'
    return [int(h) * 60 + int(m) for h, m in re.findall(pattern, raw, re.I)]


def parse_time(raw, marker):
    return next(iter(parse_times(raw, marker)), None)


def drivable(raw):
    positive = re.search(r'\b(fixed|repaired|drivable)\b', raw, re.I)
    negative = re.search(r"\b(not|never|isn't|wasn't)\s+(?:yet\s+)?(fixed|repaired|drivable)\b", raw, re.I)
    return bool(positive and not negative)
