"""Exercise the analytics routes and source contracts with isolated fixtures."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sqlite3
import sys
from tempfile import TemporaryDirectory
import types
import unittest
from unittest.mock import patch
import uuid

from flask import Flask, abort, g, render_template, request, session
from jinja2 import ChoiceLoader, DictLoader
import psycopg2

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'analytics'), str(ROOT / 'deployment')]
import analytics_sources
import platform_analytics
import source_views


class Gateway:
    PREFIX = '/registration'

    def __init__(self, path):
        self.ROOT = path
        dashboard = ROOT / 'dashboards/native'
        self.app = Flask(__name__, template_folder=str(dashboard / 'templates'),
                         static_folder=str(dashboard / 'dist'), static_url_path=f'{self.PREFIX}/static')
        self.app.config.update(TESTING=True, SECRET_KEY=secrets.token_hex(32))
        self.app.jinja_loader = ChoiceLoader([
            self.app.jinja_loader,
            DictLoader({'base.html': '<!doctype html><meta charset=utf-8>{% block content %}{% endblock %}'}),
        ])
        self.app.before_request(self.prepare_request)
        with self.db() as connection:
            connection.executescript("""
              CREATE TABLE profiles(sub TEXT, data TEXT, status TEXT, sync_status TEXT, error TEXT);
              CREATE TABLE applications(id INTEGER, sub TEXT, program INTEGER, status TEXT, created TEXT, error TEXT);
              CREATE TABLE programs(id INTEGER, name TEXT);
              CREATE TABLE km_articles(id INTEGER, module TEXT, status TEXT, draft TEXT, published TEXT, published_version INTEGER);
              CREATE TABLE km_history(id INTEGER, article INTEGER, version INTEGER, action TEXT, at TEXT);
              INSERT INTO profiles VALUES ('test-1','{"state_name":"Plateau","members":[{},{}]}','pending_review','pending',NULL);
              INSERT INTO applications VALUES (1,'test-1',1,'submitted','2026-01-01',NULL);
              INSERT INTO programs VALUES (1,'Pilot programme');
            """)
            for aid, visibility in enumerate(('public','staff'), start=1):
                article = json.dumps({'module':'register', 'title':f'{visibility} guide', 'visibility':visibility,
                                      'context_key':'context-register-queue', 'help_level':'screen'})
                connection.execute("INSERT INTO km_articles VALUES(?, 'register', 'draft', ?, ?, 2)",
                                   (aid, article, article))
            then = datetime.now(timezone.utc) - timedelta(hours=6)
            connection.executemany("INSERT INTO km_history VALUES(?,1,2,?,?)", [
                (1, 'submit', then.isoformat()), (2, 'review', (then + timedelta(hours=2)).isoformat()),
            ])
        platform_analytics.install(self)

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.ROOT / 'test.sqlite')
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def rows(self, query, values=()):
        with self.db() as connection:
            return [dict(row) for row in connection.execute(query, values)]

    def one(self, query, values=()):
        return next(iter(self.rows(query, values)), None)

    def execute(self, query, values=()):
        with self.db() as connection:
            connection.execute(query, values)

    @staticmethod
    def stamp():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def prepare_request():
        g.sid = 'fixture-session'
        g.user = session.get('user', {})
        g.session = session
        if request.method == 'POST' and request.form.get('csrf') != session.get('csrf', 'missing'):
            abort(403)

    @staticmethod
    def require_user():
        if not g.user:
            abort(401)

    def page(self, name, **context):
        return render_template(name, prefix=self.PREFIX, csrf=session.get('csrf'), **context)


class AnalyticsTest(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.gateway = Gateway(Path(workspace.name))
        self.client = self.gateway.app.test_client()
        module_catalogue = types.SimpleNamespace(MODULES={'register':'Registry','geography':'Geography'})
        patcher = patch.dict(sys.modules, {'knowledge_management': module_catalogue})
        patcher.start()
        self.addCleanup(patcher.stop)

    def login(self, role, mode='staff'):
        with self.client.session_transaction() as identity:
            identity.update(mode=mode,user={'sub':'fixture-staff','roles':[role]},csrf='fixture-csrf')

    def test_roles_and_scopes(self):
        endpoint = '/registration/api/analytics'
        self.assertEqual(self.client.get(endpoint).status_code, 401)
        self.login('unrelated', 'beneficiary')
        self.assertEqual(self.client.get(endpoint+'?service=beneficiary').status_code, 403)
        self.login('iqs-registration-officer')
        self.assertEqual(self.client.get(endpoint+'?service=geography').status_code, 403)
        self.assertEqual(self.client.get(endpoint+'/export.csv').status_code, 403)
        self.assertEqual(self.client.get(endpoint+'?state=unknown').status_code, 400)
        result = self.client.get(endpoint+'?state=Plateau&programme=1').json
        self.assertEqual(result['operations']['profiles'], 1)
        self.assertEqual(result['operations']['members'], 2)
        self.assertEqual(result['knowledge']['live'], 1)
        self.assertEqual(result['knowledge']['review_median_hours'], 2)
        self.assertEqual(self.client.get('/registration/analytics?view=details').status_code, 200)
        self.login('iqs-programme-supervisor')
        self.assertEqual(self.client.get(endpoint+'/export.csv').status_code, 200)

    def test_usage_public_only_and_idempotent(self):
        self.login('iqs-registration-officer')
        endpoint = '/registration/api/analytics/events'
        fields = {'event_id':str(uuid.uuid4()),'event_name':'guide_opened','article_id':1,
                  'version':2,'csrf':'fixture-csrf'}
        self.assertEqual(self.client.post(endpoint,data={**fields,'csrf':'bad'}).status_code, 403)
        self.assertEqual(self.client.post(endpoint,data={**fields,'version':1}).status_code, 409)
        self.assertEqual(self.client.post(endpoint,data={**fields,'article_id':2}).status_code, 409)
        self.assertTrue(self.client.post(endpoint,data=fields).json['accepted'])
        self.assertFalse(self.client.post(endpoint,data=fields).json['accepted'])
        for accepted in (True,False):
            vote = {**fields,'event_id':str(uuid.uuid4()),'event_name':'feedback_submitted','helpful':1}
            self.assertEqual(self.client.post(endpoint,data=vote).json['accepted'], accepted)
        result = self.client.get('/registration/api/analytics').json['knowledge']
        self.assertEqual(result['usage']['guide_opened'], 1)
        self.assertEqual(result['contextual_popular'][0]['context_key'], 'context-register-queue')
        self.assertEqual(result['helpfulness'], 100)

    def test_view_selection_and_reader_boundary(self):
        sql = source_views.source_sql('register', ['Modern registry'])
        self.assertIn('CREATE OR REPLACE VIEW nsipa_reporting.register_registry_records', sql)
        self.assertIn('GRANT SELECT ON nsipa_reporting.register_registry_records TO g2p_analytics_reader', sql)
        self.assertNotIn('GRANT SELECT ON g2p_register_individuals', sql)
        self.assertNotIn('geography_record_counts()', sql)
        with self.assertRaises(ValueError):
            source_views.source_sql('register',['Bridge'])

    def test_refresh_retains_last_good_source(self):
        config = {'enabled_sources':['Modern registry'],'sources':{'register':{}},'reporting':{}}
        payload = {'registry_records':[{'label':'Household records','value':2.0}]}
        with patch.object(analytics_sources,'connection_config',return_value=config), patch.object(
            analytics_sources,'collect',side_effect=[payload,psycopg2.OperationalError()]
        ), patch.object(analytics_sources,'publish') as publish:
            self.assertEqual(analytics_sources.refresh(self.gateway), {'Modern registry':'ok'})
            cached = self.gateway.one('SELECT * FROM analytics_source_cache')
            self.assertEqual(analytics_sources.refresh(self.gateway), {'Modern registry':'failed'})
            after = self.gateway.one('SELECT * FROM analytics_source_cache')
            self.assertEqual(cached['payload'],after['payload'])
            self.assertEqual(cached['refreshed_at'],after['refreshed_at'])
            self.assertEqual(after['error'],'refresh_failed')
            self.assertEqual(publish.call_count, 2)


if __name__ == '__main__':
    unittest.main()
