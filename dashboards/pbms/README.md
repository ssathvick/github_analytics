# PBMS programme coverage

Use this dashboard with the NSIPA programme approval-flow addon for PBMS/Odoo 17. Its API reads the included beneficiary-list snapshots for an authorized programme and cycle. It supports state/FCT coverage, calculated NGN, excluded and unmapped entries, and approval/submission counts. Submission is an operational state. Settlement evidence belongs in reconciliation.

## Install on the matching PBMS codebase

1. On staging, confirm that the installed addon exposes `g2p.program.definition`, programme access via `nsipa_approval.models.access_program`, and the enrolment and disbursement snapshots referenced by [the analytics addon file](../../analytics/pbms/analytics.py).
2. Copy `analytics/pbms/analytics.py` to `nsipa_approval/analytics.py` in the receiving addon. Import it in that addon's `__init__.py` if the import is absent. Deploy through the receiving PBMS addon/image or manifest process.
3. Copy this folder's JSX, CSS, boundary JSON and boundary license into the receiving React PBMS app's `src/`. The component imports the existing `api` and `programme-names` modules. Add or retain a route/menu item for `ProgrammeAnalytics`. If using a compatible PBMS overlay with this route already wired, deploy the existing route with the updated component.
4. Build the PBMS frontend using the receiving project's lockfile and build command. Publish through the existing tested PBMS static release path.
5. Test **Programme analytics** using an authorized programme role. Select one programme and an enrolment cycle, then a disbursement cycle. Confirm state totals plus **Unmapped location** equal the cycle total. Compare calculated amounts to the same included list snapshots. Verify an unassigned programme and an unrelated cycle are denied.
6. Keep the previous addon and matching frontend release available. Roll those back together if the map or access checks fail.

Boundary data is provided by geoBoundaries / GRID3 under CC BY 4.0. See [boundary attribution](nigeria-states.LICENSE.txt).
