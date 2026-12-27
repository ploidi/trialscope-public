# Data use and attribution

## ClinicalTrials.gov

TrialScope retrieves publicly accessible study registration metadata from the
ClinicalTrials.gov API v2, operated by the U.S. National Library of Medicine at
the National Institutes of Health.

If you distribute registry data, credit ClinicalTrials.gov, keep the data
current, display the registry processing timestamp, and describe the changes
made to the data. The registry processing timestamp is the API's
`dataTimestamp`. The local retrieval timestamp records when TrialScope captured
that upstream release. ClinicalTrials.gov also describes restrictions on
asserting proprietary rights and notes that some material may carry third-party
rights. TrialScope's MIT license applies to its original code and technical
documentation. ClinicalTrials.gov records are governed by the source terms.
[Terms and conditions](https://www.clinicaltrials.gov/about-site/terms-conditions) ·
[API documentation](https://clinicaltrials.gov/data-api/api)

### Fields and transformations

- The importer requests NCT ID, brief title, overall recruitment status,
  last posted update date, lead sponsor name, condition labels, phases, and
  study-location countries. It stores no contact, facility-level, or outcome
  fields.
- It trims surrounding whitespace, omits blank labels, and deduplicates
  study-label pairs. For duplicate study IDs, it prefers the newest posted
  record. Conflicting records with the same posted date fail validation.
- The dashboard computes study counts over the selected cohort. The country
  map matches source labels to ISO country codes using names and explicit
  aliases. A study appears once in each mapped country, even when multiple
  source labels resolve to one code. The table and CSV keep source labels.
- CSV exports store multivalued labels as JSON arrays. Text that could be
  interpreted as a spreadsheet formula receives a leading apostrophe.
- Snapshot comparisons match study IDs across two captures with the same
  source, condition query, and cap. A study contributes to a transition only
  when it appears in both captures. A cap can change membership across
  captures regardless of registry status.

Each live snapshot stores the source, processing timestamp, retrieval time,
condition query, API version, record cap, and truncation flag. The dashboard's
data-source menu and CSV exports carry provenance. Keep that metadata with
shared exports. The bundled demo uses fictional study records.

## Map and demo media

- The offline map uses Plotly.js v2.35.3's Natural Earth-based world topology.
  Natural Earth makes its map data available in the public domain. The
  bundled Plotly license is retained alongside the boundary file.
  [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/) ·
  [Plotly topology](https://github.com/plotly/plotly.js/blob/v2.35.3/dist/topojson/world_110m.json) ·
  [Bundled Plotly license](../static/PLOTLY-LICENSE.txt)
- The English demo narration is synthetic and uses Piper's LJ Speech medium
  voice. The model card identifies its training data as public domain.
  [Voice model card](https://huggingface.co/rhasspy/piper-voices/blob/v1.0.0/en/en_US/ljspeech/medium/MODEL_CARD)
