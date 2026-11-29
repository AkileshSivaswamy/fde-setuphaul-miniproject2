"""Execute synthetic queries, or inspect an incoming Academy DB without modifying it."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from dispatch import Dispatch, ROOT


def main():
    parser = ArgumentParser()
    parser.add_argument('--inspect-source', type=Path, help='Print raw schema, checks, columns and counts in read-only mode')
    options = parser.parse_args()
    if options.inspect_source:
        with sqlite3.connect(options.inspect_source.resolve().as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            print('quick_check:', [r[0] for r in db.execute('PRAGMA quick_check')])
            print('foreign_key_check:', [tuple(r) for r in db.execute('PRAGMA foreign_key_check')])
            for row in db.execute("SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"):
                print(json.dumps(dict(row)))
                if row['type'] == 'table':
                    table = '"' + row['name'].replace('"', '""') + '"'
                    print('rows:', db.execute(f'SELECT count(*) FROM {table}').fetchone()[0])
        return
    with TemporaryDirectory() as temp:
        engine = Dispatch(Path(temp) / 'audit.sqlite')
        engine.create()
        with engine.connection() as db:
            for query in (ROOT / 'audit.sql').read_text().split(';'):
                if query.strip():
                    print(query.strip().splitlines()[0])
                    print(json.dumps([dict(r) for r in db.execute(query)], indent=2))


if __name__ == '__main__':
    main()
