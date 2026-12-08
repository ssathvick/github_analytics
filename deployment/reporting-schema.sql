-- Run as the schema owner in the dedicated g2p_analytics reporting database.
-- Create the two login roles first using the destination's database administration process.
BEGIN;
CREATE SCHEMA IF NOT EXISTS g2p_reporting;
REVOKE ALL ON SCHEMA g2p_reporting FROM PUBLIC;

CREATE TABLE IF NOT EXISTS g2p_reporting.aggregate_metrics (
    source text NOT NULL,
    metric text NOT NULL,
    label text,
    value double precision,
    refreshed_at timestamptz,
    stale boolean NOT NULL
);
CREATE TABLE IF NOT EXISTS g2p_reporting.knowledge_governance (
    module text NOT NULL,
    status text NOT NULL,
    articles integer NOT NULL,
    live integer NOT NULL,
    refreshed_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS g2p_reporting.knowledge_daily_usage (
    day date NOT NULL,
    module text NOT NULL,
    article integer NOT NULL,
    version integer NOT NULL,
    event_name text NOT NULL,
    helpful integer NOT NULL,
    events integer NOT NULL,
    zero_results integer NOT NULL
);
CREATE OR REPLACE VIEW g2p_reporting.source_freshness AS
SELECT source, metric, label, value, refreshed_at,
       (stale OR refreshed_at IS NULL OR refreshed_at < CURRENT_TIMESTAMP - INTERVAL '30 minutes') AS stale
FROM g2p_reporting.aggregate_metrics;

GRANT USAGE ON SCHEMA g2p_reporting TO g2p_analytics_writer, g2p_analytics_reader;
GRANT SELECT, INSERT, DELETE ON g2p_reporting.aggregate_metrics, g2p_reporting.knowledge_governance,
    g2p_reporting.knowledge_daily_usage TO g2p_analytics_writer;
GRANT SELECT ON g2p_reporting.source_freshness, g2p_reporting.knowledge_governance,
    g2p_reporting.knowledge_daily_usage TO g2p_analytics_reader;
COMMIT;
