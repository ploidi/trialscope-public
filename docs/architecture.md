# Architecture

## Current pipeline

```text
ClinicalTrials.gov API v2 or fictional fixture
  -> field validation and deterministic normalization
  -> SQLite publication transaction
  -> shared filter query
  -> Streamlit / Plotly / JSON / CSV
```

| Component | Responsibility |
| --- | --- |
| `registry.py` | Request projected fields, follow opaque page tokens, limit the retrieved records, verify source version before and after paging. |
| `core.py` | Validate the incoming batch, resolve duplicate identifiers, publish it atomically and derive filtered reports. |
| `demo.py` | Generate deterministic fictional records through the same validation path as live records. |
| `__main__.py` | Parse CLI filters, report refresh failures with saved provenance and serialize results as JSON or CSV. |
| `streamlit_app.py` | Read a published cohort in read-only mode and present filters, charts, study records, provenance and CSV download. |
| `charts.py` | Translate location labels for the bundled country map and build Plotly figures. |
| `export.py` | Generate the same filtered CSV for the command line and dashboard. |
| `history.py` | Archive immutable captures, detect identical repeats and compare recruitment statuses by study ID. |

A study row is keyed by NCT ID for registry data. The `study_label` relation
uses `(nct_id, dimension, label)` as its primary key. It preserves multivalued
country, condition and phase membership. Lead sponsor and overall status live
on the study row. The single dataset row describes the current cohort.

The refresh performs network I/O and input validation before obtaining a
write lock. A SQLite transaction writes the capture and replaces the current
study rows, labels and dataset metadata together. A failed transaction rolls
them all back.
The source timestamp guard rejects an older registry snapshot. A report reads
snapshot metadata and the filtered records in the same read transaction.
The dashboard also reads the unfiltered cohort for its filter options in that
transaction, so concurrent publication cannot mix options and results from
different snapshots. The default dashboard demo creates its own in-memory
database.

SQL uses parameterized `EXISTS` predicates to filter study IDs by label
membership. Each SQL result row represents one study. Breakdowns increment a
bucket once per applicable label in each resulting study. With an active
filter in a label dimension, its breakdown displays the selected labels from
the cohort. The exported study row retains its full label arrays.

## Design choices and next milestones

Python and SQLite fit a laptop workflow and keep ingestion and CI reproducible
without infrastructure. A SQLite database stores the current cohort and an
append-only capture history. Archived records preserve normalized labels and
study metadata as JSON, keyed by capture ID and study ID. The fingerprint
compares canonical study content and source metadata with the last capture,
excluding the local capture time. The source-version check detects a refresh
during pagination. Individual transient API failures receive up to two
retries. Responses with an explicit retry delay terminate the current refresh.

The comparison pairs studies using a full outer join on study ID after verifying
that the source, condition query and record limit match. Studies found in both
captures contribute to a transition only when their statuses differ. One-sided
matches are membership differences. A cap on either capture limits what those
membership differences can say about the registry.

GitHub Actions serializes scheduled and manual updates and uses a dedicated
private data branch for durable state between runs. A validated SQLite file is
published through a non-force push. Failed or conflicting runs leave the
published branch intact. The dashboard reads a local copy of that file.

The dashboard calls the existing query layer in-process. A separate HTTP API
can be introduced when a second client requires a stable network contract.
