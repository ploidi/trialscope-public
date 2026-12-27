# TrialScope in 90 seconds

Use the built-in fictional cohort for a repeatable recording. Start the dashboard
from the project root with the virtual environment activated. Open the
**Overview** with filters cleared, and have the verified Actions runs open in
separate tabs if you want to show the evidence links at the end.

```sh
env -u TRIALSCOPE_DB python -m streamlit run streamlit_app.py --server.address 127.0.0.1
```

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00–0:12 | Open **Overview**. Point to **Synthetic demo**, the **12** unique studies, and the country map. | “TrialScope explores ClinicalTrials.gov registrations by location, phase, and recruitment status. These twelve fictional studies make the walkthrough repeatable.” |
| 0:12–0:34 | Select **Türkiye** and **Germany** under **Country**. Point to **3** unique studies and hover over both countries to show **2** studies in each. | “Türkiye and Germany show three unique studies. Each country shows two because one study has sites in both. The headline counts study IDs once. The map counts each study once per country.” |
| 0:34–0:49 | Add **Phase 2**. Scroll to **Study records**, point to **DEMO-001**, and click **Download filtered CSV**. | “Adding Phase Two leaves a single study. The table and CSV use the same filtered records, so the export contains that one row.” |
| 0:49–1:13 | Switch to **Snapshot comparison**. Show fictional snapshot **#1** as baseline and **#2** as later. Point to the cards and the transition from **Recruiting** to **Completed**. | “Here I compare two captures of the same cohort. Two studies changed recruitment status and nine stayed the same. Each capture has one study absent from the other. This transition shows a study moving from Recruiting to Completed.” |
| 1:13–1:30 | End on the comparison and summarize the live validation. | “The live workflow saved two hundred unique registry studies. Repeating the same release left the archive unchanged. This is descriptive registry data. It cannot establish treatment efficacy.” |

## Rehearsal checks

- Türkiye or Germany matches 3 unique studies. The two country counts sum to
  4 because `DEMO-001` belongs to both. Adding Phase 2 yields only `DEMO-001`.
- Snapshot #1 and #2 have 12 studies each and share 11 IDs. `DEMO-001` moves
  from Not yet recruiting to Recruiting. `DEMO-002` moves from Recruiting to
  Completed. `DEMO-013` is baseline only and `DEMO-012` is later only.
- The live job evidence shows ingestion and repeat-run deduplication. The
  transition shown in the demo comes from the fictional captures.
- For a source-link walkthrough after the recording, open a real snapshot in
  the dashboard and use **Open record** in the **Registry** column.

[Automated tests](https://github.com/ploidi/trialscope-public/actions/workflows/tests.yml)
