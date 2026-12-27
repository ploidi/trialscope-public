"""TrialScope's interactive study registry dashboard."""

import io
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

import streamlit as st

from trialscope.charts import breakdown_chart, country_map, geography, label_for
from trialscope.core import Dataset, Filter, analyze_snapshot, publish
from trialscope.demo import demo_studies, earlier_demo_studies
from trialscope.export import MODIFICATIONS, write_csv
from trialscope.history import compare_snapshots, list_snapshots, scope

FILTERS = {
    "country": "Country", "condition": "Condition", "phase": "Phase",
    "sponsor": "Lead sponsor", "status": "Recruitment status",
}
PLOT_CONFIG = {"displaylogo": False, "scrollZoom": False}


@contextmanager
def open_cohort():
    path = os.environ.get("TRIALSCOPE_DB")
    if path:
        uri = Path(path).expanduser().resolve().as_uri() + "?mode=ro"
        db = sqlite3.connect(uri, uri=True)
    else:
        db = sqlite3.connect(":memory:")
    with closing(db):
        if not path:
            dataset = Dataset("Synthetic demo", "demo-v1")
            publish(db, dataset, earlier_demo_studies())
            publish(db, dataset, demo_studies())
        db.execute("BEGIN")
        with db:
            yield db


def clear_filters():
    for dimension in FILTERS:
        st.session_state[f"filter_{dimension}"] = []


def filter_controls(report):
    with st.sidebar:
        st.subheader("Filters")
        st.caption("Any selection within a filter. All filters apply together.")
        selected = {}
        for dimension, label in FILTERS.items():
            options = sorted(report["breakdowns"][dimension], key=lambda value: (not value, value.casefold()))
            key = f"filter_{dimension}"
            previous = st.session_state.get(key, [])
            available = [value for value in previous if value in options]
            if previous != available:
                st.session_state[key] = available
            selected[dimension] = tuple(st.multiselect(
                label, options, key=key, placeholder="All",
                format_func=lambda value, name=dimension: label_for(name, value),
            ))
        st.button("Clear filters", on_click=clear_filters, width="stretch",
                  disabled=not any(selected.values()))
        st.divider()
        st.caption("Study registrations describe research activity. They cannot establish treatment efficacy, safety, or causality.")
    return Filter(**selected)


def show_header(dataset):
    title, source = st.columns([3, 1], vertical_alignment="center")
    with title:
        st.caption("TRIALSCOPE / RESEARCH ANALYTICS")
        st.title("Clinical trials explorer")
    with source:
        with st.popover(f"Data source · {dataset['source']}", width="stretch"):
            if dataset["source"] == "ClinicalTrials.gov":
                st.link_button("Open ClinicalTrials.gov", "https://clinicaltrials.gov/")
                st.text(f"Condition query: {dataset['query']}")
                st.text(f"Registry processed: {dataset['source_timestamp']}")
                st.text(f"Retrieved (UTC): {dataset['retrieved_at_utc']}")
                st.text(f"API version: {dataset['api_version']}")
                st.text(f"Record cap: {dataset['record_limit']}")
                st.caption(MODIFICATIONS)
            else:
                st.write("The 12 study records in this demo are fictional.")
    if dataset["truncated"]:
        st.warning(f"This snapshot reached its {dataset['record_limit']:,}-record cap. Counts describe the retrieved cohort.")


def show_metrics(report, total, geo):
    statuses = report["breakdowns"]["status"]
    sponsor_count = sum(bool(value) for value in report["breakdowns"]["sponsor"])
    metrics = st.columns(4)
    metrics[0].metric("Unique studies", f"{report['total']:,}", border=True, help=f"Unfiltered snapshot: {total:,} studies")
    metrics[1].metric("Recruiting", f"{statuses['RECRUITING']:,}", border=True)
    metrics[2].metric("Mapped countries", f"{len(geo.counts):,}", border=True)
    metrics[3].metric("Lead sponsors", f"{sponsor_count:,}", border=True)


def show_geography(geo):
    st.subheader("Study locations")
    st.caption("Unique studies per country. A multinational study appears in each applicable country.")
    if geo.counts:
        base_path = st.get_option("server.baseUrlPath").strip("/")
        static_url = "/" + "/".join(part for part in (base_path, "app", "static") if part) + "/"
        st.plotly_chart(country_map(geo.counts), theme=None, key="country_map",
                        config={**PLOT_CONFIG, "topojsonURL": static_url},
                        alt="World map shaded by unique study counts per mapped country")
    else:
        st.info("No mappable countries for the selected studies.")
    if geo.missing:
        st.caption(f"Country missing for {geo.missing:,} {'study' if geo.missing == 1 else 'studies'}.")
    if geo.unmapped:
        with st.expander(f"Unmapped country labels ({len(geo.unmapped):,})"):
            st.dataframe(
                [{"Country label": label, "Studies": count} for label, count in geo.unmapped.most_common()],
                hide_index=True,
            )


def show_chart(title, report, dimension, *, limit=10, height=290):
    st.subheader(title)
    counts = report["breakdowns"][dimension]
    if len(counts) > limit:
        st.caption(f"Top {limit} labels by study count")
    st.plotly_chart(breakdown_chart(counts, dimension, limit=limit, height=height),
                    theme=None, config=PLOT_CONFIG, key=f"{dimension}_chart",
                    alt=f"Bar chart of unique study counts by {FILTERS[dimension].lower()}")


def show_studies(report):
    heading, export = st.columns([3, 1], vertical_alignment="center")
    heading.subheader("Study records")
    output = io.StringIO()
    write_csv(report, output)
    export.download_button("Download filtered CSV", data=output.getvalue(), file_name="trialscope-studies.csv",
                           mime="text/csv", type="primary", width="stretch", on_click="ignore", key="csv_export")
    rows = [
        {
            "Study ID": study["nct_id"], "Title": study["title"], "Status": label_for("status", study["status"]),
            "Phase": ", ".join(label_for("phase", value) for value in study["phase"]) or "Missing",
            "Conditions": ", ".join(study["condition"]), "Lead sponsor": study["sponsor"],
            "Countries": ", ".join(study["country"]), "Last update posted": study["updated"],
            "Registry": study["source_url"],
        }
        for study in report["studies"]
    ]
    if report["dataset"]["source"] == "Synthetic demo":
        for row in rows:
            row.pop("Registry")
    st.dataframe(rows, hide_index=True, width="stretch", height=min(410, 37 + 35 * len(rows)),
                 column_config={"Title": st.column_config.TextColumn(width="large"),
                                "Registry": st.column_config.LinkColumn(display_text="Open record")})


def show_history(db):
    st.title("Snapshot comparison")
    st.caption("Compare overall recruitment status across two captures of the same cohort.")
    snapshots = {snapshot["id"]: snapshot for snapshot in list_snapshots(db)}
    if len(snapshots) < 2:
        st.info("At least two saved snapshots are needed for a comparison.")
        return

    def snapshot_label(snapshot_id):
        snapshot = snapshots[snapshot_id]
        if snapshot["source"] == "Synthetic demo":
            return f"Fictional snapshot #{snapshot_id} · {snapshot['total']:,} studies"
        retrieved = datetime.fromisoformat(snapshot["retrieved_at_utc"]).strftime("%d %b %Y %H:%M UTC")
        return f"#{snapshot_id} · {retrieved} · {snapshot['query']} · {snapshot['total']:,} studies"

    earlier, current = st.columns(2)
    later_id = current.selectbox("Later snapshot", list(snapshots)[:-1], format_func=snapshot_label, key="later_snapshot")
    later = snapshots[later_id]
    compatible = [snapshot_id for snapshot_id, snapshot in snapshots.items()
                  if snapshot_id < later_id and scope(snapshot) == scope(later)]
    if not compatible:
        st.info("There is no earlier capture with the same source, condition query and record limit.")
        return
    baseline_id = earlier.selectbox("Baseline snapshot", compatible, format_func=snapshot_label, key="baseline_snapshot")
    baseline = snapshots[baseline_id]
    if later["source"] == "ClinicalTrials.gov":
        st.caption(
            f"ClinicalTrials.gov · Registry processed {baseline['source_timestamp']} → {later['source_timestamp']}"
        )
    if baseline["truncated"] or later["truncated"]:
        st.warning("At least one capture reached its record limit. Studies appearing on only one side may be outside the retrieved subset.")

    comparison = compare_snapshots(db, baseline_id, later_id)
    counts = comparison["counts"]
    metrics = st.columns(4)
    for card, label in zip(metrics, ("Status changed", "Unchanged", "Baseline only", "Later only"), strict=True):
        card.metric(label, f"{counts[label]:,}", border=True)

    transitions = comparison["transitions"]
    if transitions:
        with st.container(border=True):
            st.subheader("Recruitment transitions")
            transition_counts = {
                f"{label_for('status', old)} → {label_for('status', new)}": count
                for (old, new), count in transitions.items()
            }
            if len(transition_counts) > 10:
                st.caption("Ten most frequent transitions")
            st.plotly_chart(breakdown_chart(transition_counts, "transition"), theme=None, config=PLOT_CONFIG,
                            key="transition_chart", alt="Study counts by recruitment status transition")
    else:
        st.info("No status changes for studies present in both snapshots.")

    if comparison["studies"]:
        st.subheader("Study differences")
        st.caption("Baseline only and later only indicate which capture contains the study.")
        rows = [
            {
                "Study ID": row["nct_id"], "Title": row["title"], "Difference": row["category"],
                "Before": label_for("status", row["before"]) if row["before"] else None,
                "After": label_for("status", row["after"]) if row["after"] else None,
                "Registry": f"https://clinicaltrials.gov/study/{row['nct_id']}" if row["nct_id"].startswith("NCT") else None,
            }
            for row in comparison["studies"]
        ]
        if later["source"] == "Synthetic demo":
            for row in rows:
                row.pop("Registry")
        st.dataframe(rows, hide_index=True, width="stretch",
                     column_config={"Registry": st.column_config.LinkColumn(display_text="Open record")})


def main():
    st.set_page_config(page_title="TrialScope", page_icon=":material/analytics:", layout="wide")
    try:
        with open_cohort() as db:
            view = st.sidebar.radio("View", ["Overview", "Snapshot comparison"], key="dashboard_view")
            if view == "Snapshot comparison":
                show_history(db)
                return
            full_report = analyze_snapshot(db)
            if full_report["dataset"] is None:
                st.title("Clinical trials explorer")
                st.info("The selected database has no published cohort. Run a TrialScope refresh and reload this page.")
                return
            filters = filter_controls(full_report)
            report = analyze_snapshot(db, filters) if filters != Filter() else full_report
    except sqlite3.Error:
        st.title("Clinical trials explorer")
        st.error("Unable to read the selected database. Set TRIALSCOPE_DB to a published TrialScope database and reload.")
        return

    show_header(report["dataset"])
    geo = geography(report["studies"], filters.country)
    show_metrics(report, full_report["total"], geo)
    if not report["total"]:
        st.info("No studies match the current filters. Change or clear the filters to continue.")
        return

    left, right = st.columns([1.7, 1])
    with left.container(border=True):
        show_geography(geo)
    with right.container(border=True):
        show_chart("Recruitment status", report, "status", limit=12, height=362)

    with st.container(border=True):
        phase, condition, sponsor = st.tabs(["Trial phase", "Conditions", "Lead sponsors"])
        with phase:
            show_chart("Studies by phase", report, "phase")
            st.caption("A multiphase study appears once in each applicable phase.")
        with condition:
            show_chart("Studies by condition", report, "condition")
            st.caption("A study can list more than one condition.")
        with sponsor:
            show_chart("Studies by lead sponsor", report, "sponsor")

    with st.container(border=True):
        show_studies(report)


main()
