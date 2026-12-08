# Metrics and staging acceptance

Record the Git commit, gateway and source service versions, cut-off time, expected source queries, user roles and run outcome before sign-off.

| Metric | Unit and meaning | Check |
| --- | --- | --- |
| Registered profiles | Current intake profiles. State/Programme filters apply only to the intake scope. | Reconcile selected profiles with the intake owner. Keep member entries and applications as separate units. |
| Pending review | Current registrations awaiting a decision. | Compare with the work queue at the same time. |
| Completed approval turnaround | Median and 90th percentile elapsed hours for completed requests with valid timestamps. | Recompute from the Approval Workflows source. |
| Bridge instructions | Current dispatch and instruction states. | Compare with the Bridge source. Use a validated settlement source for settled-payments reporting. |
| Source freshness | UTC timestamp of the last successful collection, with stale or failing states. | Interrupt one source in staging. Its previous data should remain available and marked failed. |
| Live guidance | Current published versions, including the previous live version when a revision is in draft. | Compare with the public Knowledge Library. |
| Guide opens | Public article page views or first expansion per page load. | Open a known guide once and verify the exact article and version after collection. |
| Contextual guide opens | Recorded opens of currently published guides with a registered context key and field/screen/workflow level. | Open the selected guide from its screen Help link and compare the received article version. An unopened panel generates no library event. |
| Zero-result search rate | Searches with zero results divided by counted searches. | Run a matching and a nonmatching query. Analytics stores counts only. |
| Helpfulness | Helpful votes divided by recorded votes. | Submit one vote twice using the same session and article version in one UTC day. It counts once. |
| Editorial turnaround | Median and p90 hours from submission to next review or return for that version. | Compare two known staging decisions with their version history. |
| Programme coverage | Included snapshot entries mapped to state/FCT, plus the unmapped bucket. | Compare mapped plus unmapped with the approved scope of the selected programme cycle. |

## Acceptance run

1. Confirm the collector uses role credentials with only the intended aggregate view grants. Attempt a base-table read and write with the source reader in staging and confirm both are denied.
2. Confirm the gateway rejects anonymous and wrong-role API calls and the restricted geography/staff access reports. Verify CSV with a supervisor. Test Superset’s intended reporting role and an account outside it separately.
3. Reconcile intake and native totals within their own scopes. Validate dashboard filters, drill-down URLs, mobile layout and keyboard navigation.
4. Test one published guide, one draft and one staff-only guide. Verify public-only versioned usage, reject stale versions, and confirm no guide title, search text or beneficiary data from restricted content appears in the reporting dataset.
5. Run a source failure and restart the timer. Record fresh timestamps after recovery. Verify the previous application release and reporting rollback while preserving business records.
6. Keep an evidence packet with the source query IDs, side-by-side counts, timestamps, screenshots and owner approval. Store it in the approved project location.

### Coverage to agree with OORU

Login/logout, demonstrable session duration, and opens of cross-domain Help panels need separately agreed event definitions and instrumentation. Retention, identifiers, programme and geographic visibility, and any additional metrics should be agreed with the destination data owner before publishing those measures.
