# TrialScope

TrialScope helps research analysts explore ClinicalTrials.gov registrations by
country, condition, sponsor, phase, and recruitment status. It combines a
scheduled API importer, a transactional SQLite snapshot history, and an
interactive Streamlit and Plotly dashboard with filtered CSV export.

[Download a release](https://github.com/ploidi/trialscope-public/releases/latest) · [Demo script](docs/demo.md) · [Architecture](docs/architecture.md) · [Interview guide](docs/learning-guide.md)

[![Tests](https://github.com/ploidi/trialscope-public/actions/workflows/tests.yml/badge.svg)](https://github.com/ploidi/trialscope-public/actions/workflows/tests.yml)

## 90-second demo

[Watch the demo video (MP4)](docs/media/trialscope-demo.mp4) for an
English-narrated walkthrough with captions. The video filters studies by
country and phase, exports the matching record to CSV, and compares
recruitment status across two fictional snapshots.

## Dashboard preview

Both screenshots use the built-in fictional cohort, which has 12 studies per
snapshot and runs offline after installation.

### Trial overview

The map counts unique studies within each country. The headline KPI counts
each study once across the filtered cohort.

![TrialScope overview with five filters, 12 unique studies, a world map, and a recruitment-status chart](docs/images/dashboard-overview.jpg)

### Snapshot comparison

Across the two demo captures, two studies changed recruitment status and nine
kept their status. One study appears only in the baseline and one only in the
later capture.

![Two fictional snapshots compared in TrialScope, showing two status changes, nine unchanged studies, one baseline-only study, and one later-only study](docs/images/snapshot-comparison.jpg)

## Run locally

From the project root, use Python 3.14 with its standard SQLite build. The
dashboard starts with 12 fictional studies. Once installed, the demo and map
work offline.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

Filter by country, condition, phase, lead sponsor, or overall recruitment
status. Hover over countries or bars for counts and use the chart toolbar to
zoom, pan or reset the view. Use **Download filtered CSV** to export the same
study rows shown in the table. The **Data source** menu reports provenance for
a registry snapshot.

The data CLI uses the Python standard library. Running the full test suite
requires the dependencies installed above.

```sh
python3 -m trialscope --db demo.sqlite demo
python3 -m trialscope --db demo.sqlite report --country Türkiye --country Germany
python3 -m trialscope --db demo.sqlite report --country Türkiye --phase PHASE2 --csv > studies.csv
python3 -m unittest discover -s tests -v
```

The Türkiye-or-Germany report has three unique studies. Germany and Türkiye
each have two study associations because one study is present in both
countries. The last report returns one row.

## Refresh a registry cohort

```sh
python3 -m trialscope --db registry.sqlite refresh --condition "Type 2 diabetes" --limit 200
python3 -m trialscope --db registry.sqlite report --status RECRUITING
TRIALSCOPE_DB=registry.sqlite python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

Use separate database files for distinct cohorts you want to keep. Each refresh
updates the current cohort and archives a copy in the same transaction. When
retrieval, validation, or publication fails, the previous cohort remains queryable.
On failure the CLI prints the last successful retrieval and source timestamps
when available. A truncated flag identifies a capped retrieval. JSON reports
include provenance even when a filter returns zero records.

Repeat a filter to select any of its values. Different dimensions combine with
AND. Filters match exact stored labels. An empty string selects a missing
value. An explicit registry phase of `NA` is a separate category. CSV rows
contain full study labels in JSON arrays and include provenance. Formula-like
text cells receive a leading apostrophe for spreadsheet import.

## Scheduled updates and snapshot comparison

[Refresh registry snapshots](https://github.com/ploidi/trialscope-public/actions/workflows/registry-refresh.yml)
runs on weekdays at 15:23 UTC in a private repository and can also be started
there with **Run workflow**. A public repository skips the job that stores
registry data. The local refresh command works in either case.
The scheduled cohort uses the condition query `Type 2 diabetes` and a
200-record cap. The workflow validates the database and publishes the history
to the private `registry-data` branch. Identical refreshes reuse the last
capture. A newly processed registry version can create a capture even when
all study statuses remain the same.

If you run the workflow in a private repository, fetch the data branch to
open that database locally. Rerun these commands to retrieve later captures.

```sh
git fetch origin registry-data &&
  git show FETCH_HEAD:registry.sqlite > scheduled-registry.sqlite.tmp &&
  mv scheduled-registry.sqlite.tmp scheduled-registry.sqlite
python -m trialscope --db scheduled-registry.sqlite history
TRIALSCOPE_DB=scheduled-registry.sqlite python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

Select **Snapshot comparison** in the sidebar, choose a later capture and an
earlier capture of the same source, condition query and record limit. The
dashboard shows study-level before and after statuses, a transition chart,
and counts for studies present on only one side. The demo provides two
fictional captures. For an existing pre-history database, the next successful
refresh archives its previously published cohort as the baseline.

Snapshot membership can vary when the API response is capped or when a study
enters or leaves the query results. Membership differences alone cannot
establish that a study was registered, withdrawn or deleted between captures.

## Data source and transformations

Registry records come from the [ClinicalTrials.gov API v2](https://clinicaltrials.gov/data-api/api)
and are governed by [ClinicalTrials.gov's terms of use](https://www.clinicaltrials.gov/about-site/terms-conditions).
Keep the source attribution, source processing timestamp, and transformation
description with any shared results. See [Data use and attribution](docs/data-use.md)
for the stored fields, transformations, and map and media credits.

## Interpretation

- Counts describe the retrieved ClinicalTrials.gov cohort and depend on its
  query, cap and processing date. Coverage and reporting practices vary over
  time and geography.
- Country counts describe recorded study locations. They cannot measure
  participant counts, participant nationality or national disease burden.
- Country, phase and condition categories overlap. A study contributes once
  to each recorded category and once to the overall total.
- Condition and lead-sponsor names are registry labels. Synonyms and naming
  variations can split categories. Missing fields and explicit registry values
  have different meanings.
- Overall recruitment status applies to the study. Registry activity and
  recruitment status cannot establish treatment efficacy, safety or causality.

## Verified behavior

The automated suite covers multinational counting, filtered CSV export,
snapshot rollback, refresh deduplication, and dashboard comparison. A validation run against
ClinicalTrials.gov captured a capped cohort of 200 unique studies. Repeating
the same source release left the snapshot history unchanged.
[Automated tests](https://github.com/ploidi/trialscope-public/actions/workflows/tests.yml)

## License

TrialScope's original source code and technical documentation are available
under the [MIT License](LICENSE). ClinicalTrials.gov records and bundled
third-party material retain their respective terms. [Data use and attribution](docs/data-use.md)
