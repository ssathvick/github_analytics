"""Print a reviewable PostgreSQL migration for a destination source database."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'analytics'))
from analytics_sources import SOURCE_QUERIES
from geographic_reporting import GEOGRAPHY_AGGREGATES_SQL
from service_reporting import view_name


def source_sql(database, selected=()):
    sources = {
        name: (service, queries)
        for name, (service, db, queries) in SOURCE_QUERIES.items()
        if db == database and (not selected or name in selected)
    }
    if not sources or set(selected) - sources.keys():
        raise ValueError('Select source names belonging to the requested database')
    statements = [
        'BEGIN;',
        'SET LOCAL search_path = pg_catalog, public;',
        'CREATE SCHEMA IF NOT EXISTS nsipa_reporting;',
        'REVOKE CREATE ON SCHEMA nsipa_reporting FROM PUBLIC;',
        'GRANT USAGE ON SCHEMA nsipa_reporting TO g2p_analytics_reader;',
    ]
    if 'Geographic record data' in sources:
        statements.append(GEOGRAPHY_AGGREGATES_SQL.strip())
    for service, queries in sources.values():
        for metric, query in queries.items():
            view = 'nsipa_reporting.' + view_name(service, metric)
            statements.extend([
                f'CREATE OR REPLACE VIEW {view} (label, value) AS {query};',
                f'REVOKE ALL ON {view} FROM PUBLIC;',
                f'GRANT SELECT ON {view} TO g2p_analytics_reader;',
            ])
    return '\n'.join([*statements, 'COMMIT;', ''])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--list', action='store_true', help='List source names and their logical database aliases')
    cli.add_argument('--database', help='Logical database alias from --list')
    cli.add_argument('--source', action='append', default=[], help='Name to include in the migration; repeat as needed')
    args = cli.parse_args()
    if args.list:
        for name, (_, database, _) in SOURCE_QUERIES.items():
            print(f'{database:20} {name}')
    elif not args.database:
        cli.error('Supply --database or --list')
    else:
        try:
            print(source_sql(args.database, args.source), end='')
        except ValueError as error:
            cli.error(str(error))
