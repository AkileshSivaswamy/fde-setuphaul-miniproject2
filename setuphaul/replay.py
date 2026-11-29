"""Scripted demo and export of real workflow states for the hosted walkthrough."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from dispatch import Dispatch


def replay(engine):
    steps = [dict(title='Start at the command board', board=engine.board())]

    def go(title, action, **payload):
        result = engine.command(action, dict(key=f'step-{len(steps)}', **payload))
        steps.append(dict(title=title, board=engine.board(), input=payload, result=result))
        return result

    def chat(title, driver, shipment, text):
        return go(title, 'chat', driver=driver, shipment=shipment, text=text)

    chat('Resolve driver identity', 'DRV-01', '', 'I need a later dock slot.')
    chat('Clarify repair versus arrival', 'DRV-01', 'DEMO-101',
         'Tyre damaged near Neemrana. Around 90 minutes late. I have another pickup.')
    chat('Capture the latest finish', 'DRV-01', 'DEMO-101', 'Tyre fixed. ETA 16:50. I have a next pickup.')
    first = chat('Compare windows', 'DRV-01', 'DEMO-101', 'Anything after 17:00. I need to leave by 19:00.')
    second = chat('Add a competing truck', 'DRV-02', 'DEMO-102', 'Can I see options after 17:00?')
    assert len(first['options']) >= 2
    for result in (first, second):
        s = result['shipment']
        same = next(o['id'] for o in result['options'] if o['slot'] == 'JAI-1700')
        go(f'Queue {s} for D1 at 17:00', 'request', shipment=s, offer=same)
    verdicts = go('Allocate the contested window', 'process')
    assert [v['shipment'] for v in verdicts] == ['DEMO-102', 'DEMO-101']
    assert [v['state'] for v in verdicts] == ['confirmed', 'retry']
    fresh = go('Refresh after the preferred slot disappears', 'refresh', shipment='DEMO-101')
    assert [x['slot'] for x in fresh['options']] == ['JAI-1800']
    go('Request the remaining D2 window', 'request', shipment='DEMO-101', offer=fresh['options'][0]['id'])
    assert go('Confirm the second truck', 'process')[0]['state'] == 'confirmed'
    go('Record the simulated customer update', 'deliver', shipment='DEMO-102')
    last = chat('Escalate the reefer exception', 'DRV-03', 'DEMO-103',
                'ETA 17:10. Please reschedule. I need to leave by 19:00.')
    assert last['state'] == 'escalated'
    assert sum(c['state'] == 'escalated' for c in steps[-1]['board']['cards']) == 1
    return steps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--export', type=Path)
    options = parser.parse_args()
    with TemporaryDirectory() as temp:
        engine = Dispatch(Path(temp) / 'demo.sqlite')
        engine.create()
        start = perf_counter()
        steps = replay(engine)
        elapsed = (perf_counter() - start) * 1000
    if options.export:
        options.export.write_text(json.dumps(steps, ensure_ascii=False, indent=2) + '\n')
    for index, step in enumerate(steps[1:], 1):
        print(f'{index:02d}. {step["title"]}')
        if step['input']:
            print('    input  ', json.dumps(step['input'], ensure_ascii=False))
        print('    output ', json.dumps(step['result'], ensure_ascii=False))
    packet = next(c['packet'] for c in steps[-1]['board']['cards'] if c['packet'])
    print('Escalation packet:', json.dumps(packet, ensure_ascii=False))
    print(f'Executed {len(steps)-1} commands in {elapsed:.1f} ms locally (no human typing or network time).')


if __name__ == '__main__':
    main()
