"""Register the bundled dashboard inside the target Superset Python environment."""

import argparse
import json
import os
from pathlib import Path

from sqlalchemy.engine.url import make_url
from superset import create_app, db
from superset.connectors.sqla.models import SqlaTable
from superset.models.core import Database
from superset.models.dashboard import Dashboard
from superset.models.slice import Slice

DB_NAME = 'OpenG2P Aggregate Reporting'
SPEC = Path(__file__).with_name('dashboard.json')


def chart_for(definition, dataset):
    name, columns = definition['title'], definition['columns']
    chart = db.session.query(Slice).filter_by(slice_name=name, datasource_id=dataset.id,
                                             datasource_type='table').one_or_none()
    if chart is None:
        chart = Slice(slice_name=name, datasource_id=dataset.id, datasource_type='table')
        db.session.add(chart)
    form = {
        'viz_type': 'table', 'datasource': f'{dataset.id}__table', 'query_mode': 'raw',
        'all_columns': columns, 'row_limit': 10000, 'time_range': 'No filter',
        'order_by_cols': [], 'adhoc_filters': [], 'server_pagination': False,
    }
    query = {
        'columns': columns, 'metrics': [], 'filters': [], 'time_range': 'No filter',
        'row_limit': 10000, 'order_desc': True, 'extras': {'having': '', 'where': ''},
    }
    chart.viz_type = 'table'
    chart.cache_timeout = 0
    chart.params = json.dumps(form)
    chart.query_context = json.dumps({
        'datasource': {'id': dataset.id, 'type': 'table'}, 'force': False,
        'queries': [query], 'form_data': form, 'result_format': 'json', 'result_type': 'full',
    })
    return chart


def position(title, charts):
    layout = {
        'DASHBOARD_VERSION_KEY': 'v2',
        'ROOT_ID': {'id': 'ROOT_ID', 'type': 'ROOT', 'children': ['GRID_ID']},
        'GRID_ID': {'id': 'GRID_ID', 'type': 'GRID', 'children': [], 'parents': ['ROOT_ID']},
        'HEADER_ID': {'id': 'HEADER_ID', 'type': 'HEADER', 'meta': {'text': title}},
    }
    for index, chart in enumerate(charts):
        row, cell = f'ROW-{index}', f'CHART-{chart.id}'
        layout['GRID_ID']['children'].append(row)
        layout[row] = {'id': row, 'type': 'ROW', 'children': [cell], 'parents': ['ROOT_ID', 'GRID_ID'],
                       'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
        layout[cell] = {'id': cell, 'type': 'CHART', 'children': [], 'parents': ['ROOT_ID', 'GRID_ID', row],
                        'meta': {'chartId': chart.id, 'sliceName': chart.slice_name, 'width': 12, 'height': 42}}
    return layout


def configure(uri, spec, publish):
    parsed = make_url(uri)
    if not parsed.drivername.startswith('postgresql') or parsed.username != 'g2p_analytics_reader':
        raise ValueError('Use the read-only g2p_analytics_reader PostgreSQL account')
    database = db.session.query(Database).filter_by(database_name=DB_NAME).one_or_none()
    if database is None:
        database = Database(database_name=DB_NAME)
        db.session.add(database)
    database.set_sqlalchemy_uri(uri)
    database.expose_in_sqllab = False
    database.allow_dml = False
    database.allow_ctas = False
    database.allow_cvas = False
    database.allow_file_upload = False
    db.session.flush()

    charts = []
    schema = spec['schema']
    for definition in spec['charts']:
        name = definition['dataset']
        dataset = db.session.query(SqlaTable).filter_by(database_id=database.id, table_name=name,
                                                        schema=schema).one_or_none()
        if dataset is None:
            dataset = SqlaTable(table_name=name, schema=schema, database=database)
            db.session.add(dataset)
            db.session.flush()
        dataset.fetch_metadata(commit=False)
        dataset.cache_timeout = 0
        charts.append(chart_for(definition, dataset))
    db.session.flush()

    dashboard = db.session.query(Dashboard).filter_by(slug=spec['slug']).one_or_none()
    if dashboard is None:
        dashboard = Dashboard(slug=spec['slug'], dashboard_title=spec['title'], published=False)
        db.session.add(dashboard)
    dashboard.slices = charts
    if publish:
        dashboard.published = True
    dashboard.description = 'UTC source freshness, operational totals and versioned knowledge usage.'
    dashboard.position_json = json.dumps(position(spec['title'], charts))
    dashboard.json_metadata = json.dumps({
        'refresh_frequency': spec['refresh_seconds'], 'timed_refresh_immune_slices': [],
        'expanded_slices': {}, 'default_filters': '{}', 'color_scheme': 'supersetColors',
    })
    db.session.commit()
    print(f"Configured {spec['slug']} with {len(charts)} charts")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish', action='store_true', help='Publish after staging access checks')
    args = parser.parse_args()
    uri = os.environ.get('G2P_SUPERSET_REPORTING_URI')
    if not uri:
        parser.error('Set G2P_SUPERSET_REPORTING_URI through the deployment secret store')
    spec = json.loads(SPEC.read_text(encoding='utf-8'))
    app = create_app()
    with app.app_context():
        try:
            configure(uri, spec, args.publish)
        except Exception as error:
            db.session.rollback()
            raise SystemExit(f'Configuration failed ({type(error).__name__}). Check the read-only connection, schema and Superset version.')
