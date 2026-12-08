"""Collect vetted source aggregates and publish the read-only reporting dataset."""

from contextlib import closing
import json
import os
from pathlib import Path

import psycopg2

from service_reporting import SPECS, view_name

CORE_QUERIES = {
 'Modern registry': ('register', {
  'registry_records': "SELECT 'Individual records',COUNT(*) FROM g2p_register_individuals UNION ALL SELECT 'Household records',COUNT(*) FROM g2p_register_households",
  'change_request_status': "SELECT COALESCE(approval_status,'Unknown'),COUNT(*) FROM g2p_register_change_requests GROUP BY 1"}),
 'PBMS': ('pbmsdb', {
  'programme_status': "SELECT COALESCE(program_status,'Unknown'),COUNT(*) FROM g2p_program_definition GROUP BY 1",
  'beneficiary_list_workflow': "SELECT COALESCE(list_workflow_status,'Unknown'),COUNT(*) FROM g2p_beneficiary_list GROUP BY 1",
  'benefit_calculation_process': "SELECT COALESCE(entitlement_process_status,'Unknown'),COUNT(*) FROM g2p_beneficiary_list GROUP BY 1",
  'bridge_instruction_process': "SELECT COALESCE(disbursement_batch_creation_status,'Unknown'),COUNT(*) FROM g2p_beneficiary_list GROUP BY 1"}),
 'Approval workflows': ('awe', {
  'request_status': "SELECT COALESCE(status,'Unknown'),COUNT(*) FROM approval_request GROUP BY 1",
  'completed_turnaround_hours': "SELECT 'Median completed request hours',percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM (completed_at-created_at))/3600) FROM approval_request WHERE completed_at>=created_at UNION ALL SELECT '90th percentile completed request hours',percentile_cont(0.9) WITHIN GROUP (ORDER BY extract(epoch FROM (completed_at-created_at))/3600) FROM approval_request WHERE completed_at>=created_at"}),
 'Bridge': ('bridge_db', {
  'instructions': "SELECT 'Disbursement instruction records',COUNT(*) FROM disbursements UNION ALL SELECT 'Reconciliation records not validated as settlement',COUNT(*) FROM disbursement_recons",
  'bank_dispatch_status': "SELECT COALESCE(sponsor_bank_dispatch_status,'Unknown'),COUNT(*) FROM disbursement_batch_control GROUP BY 1"})}

CORE_SERVICES = {
    'Modern registry': 'register',
    'PBMS': 'pbms',
    'Approval workflows': 'awe',
    'Bridge': 'bridge',
}

SOURCE_QUERIES = {
    name: (CORE_SERVICES[name], database, queries)
    for name, (database, queries) in CORE_QUERIES.items()
}
SOURCE_QUERIES.update({
    spec['source']: (service, spec['database'], {
        metric: details[0] for metric, details in spec['metrics'].items()
    })
    for service, spec in SPECS.items()
})
RESTRICTED_SOURCES = {item['source'] for item in SPECS.values() if item.get('restricted')}


def connection_config(root):
    path = Path(os.environ.get('G2P_ANALYTICS_CONFIG', root / 'analytics-connections.json'))
    return json.loads(path.read_text(encoding='utf-8'))


def enabled_sources(config):
    configured = config['sources']
    names = config.get('enabled_sources', [
        name for name, (_, database, _) in SOURCE_QUERIES.items() if database in configured
    ])
    if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
        raise ValueError('enabled_sources must contain source names')
    for name in names:
        if name not in SOURCE_QUERIES or SOURCE_QUERIES[name][1] not in configured:
            raise ValueError(f'Missing aggregate source connection for {name}')
    return dict.fromkeys(names)


def collect(source, config):
    service, database, queries = SOURCE_QUERIES[source]
    with closing(psycopg2.connect(**config['sources'][database], connect_timeout=8)) as conn:
        conn.set_session(readonly=True)
        with conn, conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout='10s'")
            metrics = {}
            for name in queries:
                cur.execute('SELECT label,value FROM nsipa_reporting.' + view_name(service, name))
                metrics[name] = [
                    {'label': label, 'value': float(value) if value is not None else None}
                    for label, value in cur.fetchall()
                ]
    return metrics


def publish(r, config, active, operations):
    with closing(psycopg2.connect(**config['reporting'], connect_timeout=8)) as conn:
        with conn, conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout='20s'")
            cur.execute("SET LOCAL search_path TO g2p_reporting, pg_catalog")
            cur.execute('DELETE FROM aggregate_metrics')
            for source in r.rows('SELECT * FROM analytics_source_cache'):
                if source['source'] not in active or source['source'] in RESTRICTED_SOURCES:
                    continue
                metrics = json.loads(source['payload'])
                entries = [
                    (source['source'], metric, row['label'], row['value'],
                     source['refreshed_at'] or None, bool(source['error']))
                    for metric, rows in metrics.items() for row in rows
                ]
                if not entries:
                    entries = [(source['source'], 'source_status', 'No measurements', None,
                                source['refreshed_at'] or None, bool(source['error']))]
                cur.executemany('INSERT INTO aggregate_metrics VALUES(%s,%s,%s,%s,%s,%s)', entries)
            cur.executemany(
                'INSERT INTO aggregate_metrics VALUES(%s,%s,%s,%s,%s,false)',
                [('Intake', key, key, value, r.stamp()) for key, value in operations.items()
                 if isinstance(value, (int, float))],
            )
            cur.execute('DELETE FROM knowledge_daily_usage')
            cur.executemany(
                'INSERT INTO knowledge_daily_usage VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',
                [tuple(row[key] for key in ('day','module','article','version','event_name','helpful','events','zero_results'))
                 for row in r.rows("""SELECT u.* FROM analytics_daily_usage u
                    LEFT JOIN km_articles a ON a.id=u.article
                    WHERE u.article=0 OR (
                      a.published IS NOT NULL AND a.status!='archived'
                      AND COALESCE(json_extract(a.published,'$.visibility'),'public')='public')""")],
            )
            cur.execute('DELETE FROM knowledge_governance')
            cur.executemany(
                'INSERT INTO knowledge_governance VALUES(%s,%s,%s,%s,%s)',
                [(row['module'], row['status'], row['articles'], row['live'], r.stamp())
                 for row in r.rows("""SELECT module,status,COUNT(*) AS articles,
                       SUM(CASE WHEN published IS NOT NULL AND status!='archived' THEN 1 ELSE 0 END) AS live
                    FROM km_articles
                    WHERE COALESCE(json_extract(COALESCE(published,draft),'$.visibility'),'public')='public'
                    GROUP BY module,status""")],
            )


def refresh(r):
    config = connection_config(r.ROOT)
    active = enabled_sources(config)
    results = {}
    for source in active:
        now = r.stamp()
        try:
            payload = collect(source, config)
        except psycopg2.Error:
            # Keep the last good payload and never print a connection error with credentials.
            with r.db() as db:
                db.execute("""INSERT INTO analytics_source_cache VALUES(?,?,?,?,'refresh_failed')
                    ON CONFLICT(source) DO UPDATE SET last_attempt=excluded.last_attempt,error='refresh_failed'""",
                           (source, '', '{}', now))
            results[source] = 'failed'
            continue
        with r.db() as db:
            db.execute("""INSERT INTO analytics_source_cache VALUES(?,?,?,?,NULL)
                ON CONFLICT(source) DO UPDATE SET refreshed_at=excluded.refreshed_at,payload=excluded.payload,
                    last_attempt=excluded.last_attempt,error=NULL""", (source, now, json.dumps(payload), now))
        results[source] = 'ok'
    publish(r, config, active, r.analytics_snapshot())
    return results


if __name__ == '__main__':
    import fcntl
    import registration_app as gateway

    with (gateway.ROOT / 'analytics-refresh.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            outcomes = refresh(gateway)
        except (OSError, ValueError, KeyError, psycopg2.Error):
            raise SystemExit('Analytics collection failed. Inspect the reporting connection and schema.')
    print(json.dumps(outcomes))
    if any(value != 'ok' for value in outcomes.values()):
        raise SystemExit(1)
