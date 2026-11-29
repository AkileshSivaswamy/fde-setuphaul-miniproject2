"""Competing HTTP requests against the same server and SQLite file."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from urllib.request import Request, urlopen

from app import Handler, ThreadingHTTPServer
from dispatch import Dispatch, InputError
from replay import replay


class QuietHandler(Handler):
    def log_message(self, *_):
        pass


def race(fn, count):
    ready = Barrier(count, timeout=10)

    def start(i):
        ready.wait()
        return fn(i)

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(start, range(count)))


def competition(engine):
    count = 10
    with engine.connection(write=True) as db:
        for i in range(count):
            driver, sid = f'RACE-{i}', f'DEMO-{200+i}'
            db.execute('INSERT INTO drivers VALUES (?)', (driver,))
            db.execute("INSERT INTO shipments VALUES (?,?,'JAI','standard',18,45,?,1100,1150,0)",
                       (sid, driver, 1 if i == 9 else 2))
            db.execute('INSERT INTO cases(shipment) VALUES (?)', (sid,))
    with ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler) as server:
        server.dispatch = engine
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def post(action, **payload):
                target = f'http://127.0.0.1:{server.server_port}/api/{action}'
                req = Request(target, data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
                with urlopen(req, timeout=15) as response:
                    return json.load(response)

            offers = []
            for i in range(count):
                sid = f'DEMO-{200+i}'
                result = post('chat', key=f'chat-{i}', driver=f'RACE-{i}', shipment=sid,
                              text='ETA 16:55. Options after 17:00?')
                offers.append(next(o['id'] for o in result['options'] if o['slot'] == 'JAI-1700'))
            receipts = race(lambda i: post('request', key=f'request-{i}', shipment=f'DEMO-{200+i}', offer=offers[i]), count)
            assert all(r['state'] == 'queued' for r in receipts)
            assert post('request', key='request-9', shipment='DEMO-209', offer=offers[9]) == receipts[9]
            batches = race(lambda i: post('process', key=f'process-{i}'), 2)
        finally:
            server.shutdown()
            thread.join()
    results = [r for batch in batches for r in batch]
    assert len(results) == count
    assert sorted(len(b) for b in batches) == [0, count]
    winners = [r['shipment'] for r in results if r['state'] == 'confirmed']
    losers = [r for r in results if r['state'] == 'retry']
    with engine.connection() as db:
        booked = db.execute("SELECT count(*) FROM active_bookings WHERE slot='JAI-1700'").fetchone()[0]
        double_slots = db.execute('SELECT count(*) FROM (SELECT slot FROM active_bookings GROUP BY slot HAVING count(*)>1)').fetchone()[0]
        double_shipments = db.execute('SELECT count(*) FROM (SELECT shipment FROM active_bookings GROUP BY shipment HAVING count(*)>1)').fetchone()[0]
        overlap = db.execute('''SELECT count(*) FROM active_bookings a JOIN active_bookings b
            ON a.id<b.id AND a.dock=b.dock AND a.start<b.end AND b.start<a.end''').fetchone()[0]
        outbox = db.execute("SELECT count(*) FROM outbox WHERE shipment LIKE 'DEMO-20%'").fetchone()[0]
    assert winners == ['DEMO-209'] and len(losers) == 9
    assert booked == outbox == 1 and double_slots == double_shipments == overlap == 0
    print(json.dumps(dict(requests_sent=count, duplicate_http_retries=1, simultaneous_batch_processors=2,
                          bookings_made=booked, winner=winners[0], declined=len(losers),
                          double_bookings=double_slots, duplicate_active_shipments=double_shipments,
                          overlapping_active_dock_pairs=overlap, confirmation_records=outbox), indent=2))
    try:
        with engine.connection(write=True) as db:
            db.execute("INSERT INTO appointments(shipment,slot,state) VALUES ('DEMO-200','JAI-1730','confirmed')")
    except sqlite3.IntegrityError as error:
        assert str(error) == 'overlapping dock booking'
        print('PASS: direct insert of distinct JAI-1730 slot is rejected by the interval trigger.')
    else:
        raise AssertionError('Expected overlap trigger to reject the insert.')
    for sql, expected in [
        ("INSERT INTO appointments(shipment,slot,state) VALUES ('DEMO-209','JAI-1800','confirmed')", 'appointments.shipment'),
        ("UPDATE slots SET start=1015 WHERE id='JAI-1700'", 'active slot timing is immutable'),
    ]:
        try:
            with engine.connection(write=True) as db:
                db.execute(sql)
        except sqlite3.IntegrityError as error:
            assert expected in str(error)
        else:
            raise AssertionError(expected)
    print('PASS: current shipment uniqueness and active slot timing protections reject direct writes.')


def failures(engine):
    i = 0

    def go(action, **payload):
        nonlocal i
        i += 1
        return engine.command(action, dict(key=str(i), **payload))

    def chat(driver='DRV-01', shipment='DEMO-101', text='ETA 16:50. Reschedule after 17:00.'):
        return go('chat',driver=driver,shipment=shipment,text=text)

    assert chat(shipment='DEMO-105',driver='DRV-02')['state'] == 'clarify'
    assert chat(text='Tyre not fixed and ETA 17:10.')['state'] == 'clarify'
    first = chat(text='Tyre fixed. ETA 16:50. Reschedule after 17:00.')
    stale = first['options'][0]['id']
    current = go('refresh',shipment='DEMO-101')['options'][0]['id']
    assert go('request',shipment='DEMO-101',offer=stale)['state'] == 'stale'
    go('request',shipment='DEMO-101',offer=current)
    assert go('cancel',shipment='DEMO-101')['state'] == 'retry'
    assert go('process') == []
    assert next(c for c in engine.board()['cards'] if c['shipment']=='DEMO-101')['current_slot'] == 'OLD-101'
    fresh = go('refresh',shipment='DEMO-101')['options'][0]
    go('request',shipment='DEMO-101',offer=fresh['id'])
    with engine.connection(write=True) as db:
        db.execute('UPDATE slots SET blocked=1 WHERE id=?',(fresh['slot'],))
    result = go('process')[0]
    assert result['state']=='retry' and 'Slot blocked' in result['message']
    with engine.connection() as db:
        assert engine.current(db,'DEMO-101')['slot']=='OLD-101'
        assert db.execute('SELECT count(*) FROM outbox').fetchone()[0]==0
    print('PASS: invalid driver link, ambiguous repair, stale offer, withdrawal, dock change and preserved appointment.')
    eve = chat(text='2 hours late. Reschedule please.')
    assert eve['state']=='offered'
    card = next(c for c in engine.board()['cards'] if c['shipment']=='DEMO-101')
    assert card['eta_label']=='17:45' and card['confidence']=='Estimate + 15 min buffer'
    queued = chat(text='The first one works.')
    assert queued['state']=='queued'
    go('cancel',shipment='DEMO-101')
    expired = go('refresh',shipment='DEMO-101')['options'][0]['id']
    with engine.connection(write=True) as db:
        db.execute('UPDATE offers SET issued=0 WHERE id=?',(expired,))
    assert go('request',shipment='DEMO-101',offer=expired)['state']=='stale'
    print('PASS: buffered ETA, ordinal selection and offer expiration.')


def main():
    with TemporaryDirectory() as temp:
        for scenario in (competition,failures,replay):
            engine = Dispatch(Path(temp)/f'{scenario.__name__}.sqlite')
            engine.create()
            scenario(engine)
    print('PASS: scripted workflow ends with exactly one escalation.')


if __name__ == '__main__':
    main()
