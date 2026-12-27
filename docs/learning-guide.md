# Learning and interview guide

## Trace the code

| Step | Read | Explain aloud |
| --- | --- | --- |
| 1. Retrieve | `trialscope/registry.py`, especially `fetch_cohort` | How page tokens, the record cap, source-version checks, and bounded retries determine which source records enter a refresh. |
| 2. Normalize | `normalize` and `publish` in `trialscope/core.py` | How validation, NCT IDs, posted update dates, and unique labels determine the stored record. Walk through DEMO-001, which has three site entries across two countries and belongs to two phases. |
| 3. Publish | `publish` in `trialscope/core.py` and `archive` in `trialscope/history.py` | Why the current cohort and its archived records share a SQLite transaction, and how the fingerprint skips an exact repeat while preserving a new source release. |
| 4. Query | `select_studies` and `analyze_snapshot` in `trialscope/core.py` | Why SQL `EXISTS` predicates keep one row per study. Explain OR within a filter and AND across filters. Follow the same filtered records into the table and CSV. |
| 5. Compare | `compare_snapshots` in `trialscope/history.py` | How the full outer join pairs NCT IDs, which status values form a transition, and how one-sided membership reaches the dashboard. |
| 6. Schedule | `.github/workflows/registry-refresh.yml` | Why each runner fetches the latest SQLite file from the private data branch. Explain the concurrency group, integrity checks, and non-force push. |

## Practice with the database

Create the fixture and query its current cohort.

```sh
python -m trialscope --db demo.sqlite demo
python -m trialscope --db demo.sqlite report --country Türkiye --country Germany
```

```sql
SELECT COUNT(*) AS studies FROM study;

SELECT label AS country, COUNT(*) AS studies
FROM study_label
WHERE dimension = 'country' AND label IN ('Türkiye', 'Germany')
GROUP BY label
ORDER BY label;
```

Explain why twelve studies become three after filtering for the two countries,
while the filtered country buckets total four associations. Then add
`--phase PHASE2` and predict which ID is exported. Open **Snapshot comparison**
in the default dashboard and trace `DEMO-001` and `DEMO-002` from their chart
transitions to their before-and-after values in the table.

## Interview prompts

| Prompt | Points to cover |
| --- | --- |
| How do you count a multinational study? | NCT ID is the unit of analysis. The composite study-label key deduplicates multiple sites within one country. Country buckets overlap. |
| How do you tell whether a refresh adds a snapshot? | Compare the current capture's canonical records and source metadata with the incoming capture. The fingerprint excludes local retrieval time. An identical rerun preserves the capture timestamp. A new source processing timestamp can create a snapshot with unchanged study statuses. |
| A refresh fails after history is written. What happens? | The archive insert and replacement of the current cohort are in the same write transaction. An insertion failure rolls back both. Network retrieval and incoming validation occur before publication. |
| Why compare only captures with the same source, query, and cap? | The rule holds retrieval scope constant. A capped response can still change membership across releases, so shared IDs are the basis for status transitions. |
| Can a study in only the baseline be called withdrawn? | Its membership changed between observations. A withdrawal claim requires an explicit registry status for that study. Query matching and truncation can both affect which IDs are captured. |
| Did a status change happen between the exact capture times? | The comparison shows differences in observed registry status. Registry updates can lag real events, and intermediate changes can occur between captures. |
| How do scheduled runs share state? | GitHub runners are ephemeral. The private data branch stores the SQLite file and history between runs. The concurrency group and non-force push protect against overlapping publications. The dashboard reads a local copy. |
| Why distinguish missing phase from `NA`? | Missing means no phase label was available. `NA` is an explicit registry value. Both remain available to filters and reports. |
| What does the map measure? | It counts studies with a mapped study location in each country. It cannot measure enrollment, participant nationality, national disease burden, or treatment efficacy. |
| What would change at higher volume? | Measure fetch time, SQLite growth, and query latency first. Consider streaming to staging tables, moving historical storage out of Git, and adding indexes based on observed query plans. |

### One-minute project answer

> TrialScope is a registry analytics app built around one row per study, keyed
> by its NCT ID. If a study has sites in Türkiye and Germany, it contributes once
> to each country and once to the overall total. I use SQLite membership queries
> to keep that counting rule consistent across the dashboard and CSV export.
> During a refresh, the current cohort and its snapshot are saved in the same
> transaction. The comparison matches IDs across two captures of the same
> query and record cap, then counts recruitment transitions only for studies
> present in both. An earlier-only study tells me that its observed membership
> changed. For a capped cohort, I would check its source record before making
> a claim about why it disappeared.

## Evidence to have open

- [Multinational counting and repeat loads](../tests/test_core.py) test the
  difference between study counts and country associations.
- [Snapshot history tests](../tests/test_history.py) cover status transitions,
  one-sided membership, repeat captures, and rollback after a write failure.
- [Dashboard tests](../tests/test_dashboard.py) check that the comparison
  displays the expected counts and record categories.
- [GitHub Actions](https://github.com/ploidi/trialscope-public/actions/workflows/tests.yml)
  runs the implementation suite on the public repository. Live validation
  captured a capped set of 200 studies. A repeat on the same source release
  preserved the prior capture.

## Rehearse a failure scenario

Extend the test fixture with a later capture containing a shared ID with an
updated recruitment status and a missing baseline study. Predict the dashboard
categories before running the tests. Then inject a write failure using the
existing rollback test. Explain which snapshot the dashboard can still read
and why the earlier-only record is excluded from the transition chart.

Practice the [90-second demo](demo.md) with the dashboard open. Keep the demo
results attributed to the fictional fixture and keep the live ingestion results tied to the scoped validation run.
