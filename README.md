# OpenG2P operations and knowledge analytics

This repository packages analytics for OORU’s OpenG2P implementation. **Dashboard code and definitions are in `dashboards/`.** The collector and reporting APIs are in `analytics/`. The two reporting streams share a reporting database while retaining their own scopes.

| Stream | Available measures |
| --- | --- |
| Operations | Intake, application status, review backlog, integration exceptions, native Registry and PBMS status, completed approval turnaround, Bridge instruction status, and configured service measures. |
| Knowledge | Live guidance, editorial backlog, versioned guide opens, searches with no results, helpfulness, review turnaround and the most opened contextual guides at their current published version. |

[Illustrated implementation guide](docs/OORU-OpenG2P-Analytics-Implementation-Guide.pdf) · [Using the dashboards](#using-the-dashboards) · [Metrics and acceptance checklist](docs/metrics-and-acceptance.md)

## Repository map

| Folder | Role |
| --- | --- |
| `dashboards/native/` | React service dashboards, accessible Jinja detailed report, destination link template and frontend build. |
| `dashboards/native/src/` | Shared charts, service catalogue, navigation and dashboard styles. |
| `dashboards/native/templates/` | Gateway pages for the interactive dashboard and tabular reporting. |
| `dashboards/superset/` | Chart and dataset manifest plus a setup utility for an existing Apache Superset instance. |
| `dashboards/pbms/` | PBMS programme coverage view, map styles, state/FCT boundaries and attribution. |
| `analytics/` | Gateway blueprint, collector, source metric definitions and aggregate geography adapter. |
| `analytics/static/` | Optional article-view and helpfulness instrumentation for the Knowledge Library. |
| `analytics/pbms/` | Programme-scoped, read-only Odoo coverage methods for the compatible PBMS addon. |
| `deployment/` | Aggregate-schema SQL, source-view migration generator and destination connection example. |
| `deployment/systemd/` | Example scheduled collector service and 15-minute timer. |
| `docs/` and `docs/assets/` | Illustrated implementation guide, metric acceptance plan and figures. |
| `tests/` | Staging-independent API, source contract and collector checks. |

## 1. Confirm the OpenG2P baseline

Use a staging branch. Record the installed Registry, PBMS, approvals, Bridge, registration gateway and identity revisions. Start with the source groups your team wants to reconcile. The application overlay uses the [full OpenG2P lab source](https://github.com/ssathvick/iqs-nigeria-g2p/tree/main/latest-source/lab) and the [KMS package](https://github.com/ssathvick/g2p_KMS).

The native dashboard targets an existing Flask registration gateway mounted at `/registration`. It reads the gateway’s SQLite intake/KMS tables and uses its authenticated session and CSRF enforcement. Stock OpenG2P installations must adapt the service schemas, role claims, navigation and gateway interface to match their versions. An existing Superset instance can use the PostgreSQL aggregate schema independently of the dashboard frontend. Install upstream services via the [OpenG2P deployment documentation](https://github.com/OpenG2P/openg2p-documentation/blob/latest/deployment/README.md).

## 2. Create a staging build

Use Git, Python 3.10 or newer, Node.js 22 or newer and PostgreSQL client tools. Use the registration gateway’s tested dependency environment when installing into an existing gateway. The examples use Bash on Linux.

```bash
git clone https://github.com/ssathvick/github_analytics.git
cd github_analytics
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix dashboards/native ci
npm --prefix dashboards/native run build
```

The build creates `dashboards/native/dist/dashboard.js` and `dashboard.css`. The Python dependencies are for the extracted runtime and checks. Superset uses its own environment with its PostgreSQL driver installed.

## 3. Prepare the reporting database and source views

1. In the dedicated reporting PostgreSQL database, provision **`g2p_analytics_writer`** for the collector and **`g2p_analytics_reader`** for Superset. Create each login with the database administration process and credentials from the destination secret store. Give the reader a read-only default transaction. Use distinct credentials for each database instance.
2. Run the schema migration as its owner against the reporting database. Use a configured libpq service profile to resolve the actual endpoint and credentials.

   ```bash
   psql "service=analytics_reporting_owner" -v ON_ERROR_STOP=1 -f deployment/reporting-schema.sql
   ```

3. On each selected OpenG2P source database, provision **`g2p_analytics_reader`** as a source reader. Generate and inspect the SQL before applying it under an approved view owner with access to the named tables. The collector’s account reads the aggregate views in `nsipa_reporting`. Confirm it cannot query record tables or write to the source.

   ```bash
   python deployment/source_views.py --list
   python deployment/source_views.py --database register --source "Modern registry" > /tmp/registry-analytics.sql
   psql "service=registry_reporting_owner" -v ON_ERROR_STOP=1 -f /tmp/registry-analytics.sql
   ```

   Repeat for the groups you enable. Older deployments can need column or table mapping changes. The restricted **Geographic record data** source depends on the existing aggregate `public.ng2p_geography_record_counts` view. Enable it only with that approved aggregate available. Record expected count definitions and reconciliation queries before deployment.

4. Copy `deployment/analytics-connections.example.json` to a private configuration file. Set the destination hosts and database names and keep `enabled_sources` aligned to provisioned views. Set `G2P_ANALYTICS_CONFIG` for both the gateway worker and collector. Use a private libpq password file via `PGPASSFILE` and keep connection files out of Git. Provide the service account with the CA needed for `sslmode=verify-full`. An empty `enabled_sources` array supports a gateway-only pilot while native sources are being prepared.

## 4. Install the gateway analytics

1. Back up the gateway code, templates and a consistent SQLite copy. Stop writers for the initial deployment if needed by the receiving gateway. Copy the Python modules beside `registration_app.py` and install the two native templates and compiled assets.

   ```bash
   REG=/opt/openg2p/registration   # Set this to the receiving gateway directory.
   sudo install -m 0644 analytics/*.py "$REG/"
   sudo install -m 0644 dashboards/native/templates/*.html "$REG/templates/"
   sudo install -m 0644 dashboards/native/dist/dashboard.{js,css} "$REG/static/"
   sudo install -m 0644 analytics/static/knowledge-analytics.js "$REG/static/"
   ```

2. Keep the existing call to `platform_analytics.install(gateway)` when present. For a new compatible gateway, call it once after intake and KMS initialization. A module-style adapter supplies `app`, `ROOT`, `PREFIX='/registration'`, transactional `db()`, dictionary `rows()` and `one()`, `execute()`, UTC `stamp()`, `page()` and `require_user()`. The request context supplies `g.sid`, `g.user`, session mode and a CSRF check for every analytics POST. The blueprint creates additive analytics tables. The existing `profiles`, `applications`, `programs`, `km_articles` and `km_history` schemas must already exist.
3. Load the destination link map as Flask config `ANALYTICS_DASHBOARD_LINKS`. Use the example under `dashboards/native`. Keys may be `service`, `service:metric` or `service:metric:category`. Use verified platform paths or absolute HTTPS service URLs. A missing mapping opens the detailed report. Verify the intended category, portal and identity checks on each drill-down.
4. Map staff roles at the gateway. The native analytics page uses the established registration officer, verification officer, supervisor and intake-reviewer claims. **CSV export, staff access administration and geographic reporting** require supervisor or intake-reviewer scope. Programme and state selectors filter intake data. Enforce any required programme or geographic access boundary in the source and gateway before exposing the dashboard to those audiences.
5. Restart the service and open `/registration/analytics` and `/registration/analytics?view=details`. Confirm that unauthenticated and unauthorized users cannot retrieve `/registration/api/analytics`. The legacy personal dashboard is off by default. Enable `ANALYTICS_PERSONAL_REPORT` only after verifying the citizen-owned view and its dedicated partner-scoped query in the target environment.

## 5. Enable Knowledge Library usage

The gateway connects the existing KMS search callback to a count-only event. For guide opens and optional feedback, include `knowledge-analytics.js` once in the Knowledge Library or public article template. Adapt the following markup to the gateway’s Jinja context:

```html
<section data-analytics-library data-csrf="{{ csrf }}"
         data-endpoint="{{ prefix }}/api/analytics/events">
  {% if article.visibility == 'public' %}
  <article data-article-id="{{ article.id }}" data-version="{{ article.version }}">
    <!-- Existing approved article content -->
    <button type="button" data-helpful="1">Helpful</button>
    <button type="button" data-helpful="0">Needs improvement</button>
    <p role="status" data-feedback-status></p>
  </article>
  {% endif %}
</section>
<script defer src="{{ prefix }}/static/knowledge-analytics.js"></script>
```

Use the published version, even when a newer draft exists. When attaching the data attributes to a `details` element, the script records the first expansion per page load. Retries reuse the event UUID. Stale and staff-only article events are rejected. The contextual-demand table groups recorded public article opens using their exact current guide mapping and Help level. Opens of a Help panel on another domain require separate instrumentation. The package neither reconstructs historical usage nor measures login duration from workflow timestamps.

## 6. Run collection and configure Superset

1. Update `deployment/systemd` examples for the service identity, gateway location, Python environment and private configuration paths. Use the gateway environment for the one-shot collector run. On the target Linux system, then install the units and enable the timer.

   ```bash
   sudo systemctl daemon-reload
   sudo systemctl start g2p-analytics.service
   sudo journalctl -u g2p-analytics.service -n 30 --no-pager
   sudo systemctl enable --now g2p-analytics.timer
   ```

   Schedule collection every 15 minutes. Confirm failures preserve the last good source snapshot and display its age. The cache and reporting database can be recovered separately from intake data.

2. In the tested Superset baseline (4.0.1), supply `G2P_SUPERSET_REPORTING_URI` through the secret store as a PostgreSQL URI for `g2p_analytics_reader`, e.g. `postgresql+psycopg2://g2p_analytics_reader@reporting-db.example.org/g2p_analytics?sslmode=verify-full`. Configure credential resolution separately. Run `python dashboards/superset/configure.py` from the target Superset Python environment with `dashboard.json` beside it. The installer registers one draft dashboard and three charts. If the dashboard already exists, export its metadata before reapplying the bundled layout.
3. On other Superset versions, create the database connection, three datasets and table charts through its UI using `dashboards/superset/dashboard.json`. Use the dataset columns and put all three charts on one dashboard. Assign the intended audience through the instance’s access controls, verify with an unauthorized test account, and publish when accepted. The installer also supports `--publish`. [Superset first dashboard guide](https://superset.apache.org/docs/using-superset/creating-your-first-dashboard/)
4. Check the repository’s [PBMS integration instructions](dashboards/pbms/README.md) if OORU uses the matching programme approval-flow addon and wants the separate programme coverage map.

## Using the dashboards

### Native OpenG2P operations

1. Sign in to the OORU registration gateway with a staff account and open **Analytics** at `/registration/analytics`. Start in **Platform overview**, or use **Find a service** to open the authorized service you want to review.
2. On the overview and intake views, select **Intake state / FCT** or **Intake programme** to focus the registration, application and backlog counts. Use **Clear filters** to return to the full intake view. Each connected service keeps its own reporting scope.
3. Read the source timestamp before acting on a number. **Refresh report** requests a fresh collection. If the source is stale or its refresh failed, record the timestamp shown and check with the reporting owner.
4. Select **Table** on supported charts to compare exact values. Select a linked chart category or **Explore** card to open the related workflow. The destination applies its own permissions and filters.

### Knowledge analytics and CSV

1. In **Analytics**, choose **Knowledge library** to see published guides, the review backlog, recent guide opens and recorded helpfulness.
2. Open **Detailed reports & exports**, or go to `/registration/analytics?view=details`. Set **Knowledge service**, **Knowledge events from**, and **Through**, then select **Apply filters**. The dates apply to usage and editorial decisions. The live guidance and backlog cards show current counts.
3. Use **Usage by published version** to compare guide opens and votes for an exact article and version. Use **Most opened contextual guides** to see the context key and Help level for the current published version.
4. If your account has supervisor or intake reviewer access, choose **Export aggregate CSV** from the detailed report. The export contains aggregate measures for the selected filters.

### Superset reporting

1. In the OORU Superset instance, open **OpenG2P operations and knowledge analytics** from **Dashboards**, or use **Superset reporting** from the native detailed report if the link is configured.
2. Read **Operational source measures** by source, metric and label. Check `refreshed_at` and `stale` before using the value. Use **Knowledge publishing status** to compare editorial states by service.
3. In **Knowledge daily usage and feedback**, match the UTC day, article ID and version before comparing recorded events. For service and date filtering on the knowledge report, use the native detailed report.

### PBMS programme coverage

1. Open **Programme analytics** in PBMS using an account authorized for the programme. Select the **Programme** and **Cycle** to load its list snapshot.
2. Use **Included beneficiaries** as the map measure, or choose **Calculated entitlement · NGN** for a disbursement cycle. Use **Refresh analytics** to reload the selected cycle.
3. Select a state on the map, with the **State / FCT** selector, or in **State breakdown**. Compare mapped beneficiaries plus **Unmapped location** with the included total. Use the reconciliation workflow for settlement status.

## 7. Verify and roll back

```bash
python -m unittest discover -s tests -v
npm --prefix dashboards/native run build
```

Run the [staging checks](docs/metrics-and-acceptance.md) using destination test records and the intended staff roles. Reconcile one operational count, one approval turnaround calculation and one guide version through the relevant sources and dashboard. Use the approved rollout channel to expose the dashboards after staging acceptance.

To roll back, stop the reporting timer and restore the previous gateway analytics modules, templates and static assets. Unpublish the added Superset dashboard or restore the exported metadata if necessary. Preserve the transaction records accepted since the backup. The local analytics schema is additive and can stay dormant while the prior application release runs.
