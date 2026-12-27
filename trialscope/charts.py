"""Plotly figures and country matching for dashboard reports."""

import json
from collections import Counter
from dataclasses import dataclass
from functools import cache
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import pycountry

MAP_FILE = Path(__file__).resolve().parents[1] / "static" / "world_110m.json"
COUNTRY_ALIASES = {
    "bolivia": "BOL",
    "brunei": "BRN",
    "iran": "IRN",
    "ivory coast": "CIV",
    "laos": "LAO",
    "moldova": "MDA",
    "north korea": "PRK",
    "palestine": "PSE",
    "russia": "RUS",
    "south korea": "KOR",
    "syria": "SYR",
    "taiwan": "TWN",
    "tanzania": "TZA",
    "turkey": "TUR",
    "turkey (türkiye)": "TUR",
    "united states of america": "USA",
    "venezuela": "VEN",
    "vietnam": "VNM",
}
FRIENDLY_COUNTRIES = {
    "KOR": "South Korea", "PRK": "North Korea", "RUS": "Russia",
    "TWN": "Taiwan", "VNM": "Vietnam",
}


@dataclass
class Geography:
    counts: Counter
    unmapped: Counter
    missing: int


@cache
def boundary_ids():
    with MAP_FILE.open(encoding="utf-8") as file:
        boundaries = json.load(file)
    return {shape["id"] for shape in boundaries["objects"]["countries"]["geometries"] if "id" in shape}


@cache
def country_code(label):
    standard = pycountry.countries.get(name=label)
    if standard is None:
        standard = pycountry.countries.get(official_name=label) or pycountry.countries.get(common_name=label)
    code = COUNTRY_ALIASES.get(label.casefold(), standard.alpha_3 if standard else None)
    return code if code in boundary_ids() else None


def geography(studies, selected=()):
    counts, unmapped = Counter(), Counter()
    missing = 0
    for study in studies:
        labels = study["country"]
        if not labels and (not selected or "" in selected):
            missing += 1
        codes = set()
        for label in labels:
            if selected and label not in selected:
                continue
            code = country_code(label)
            if code:
                codes.add(code)
            else:
                unmapped[label] += 1
        counts.update(codes)
    return Geography(counts, unmapped, missing)


def label_for(dimension, value):
    if not value:
        return "Missing"
    if dimension == "status":
        return value.replace("_", " ").capitalize()
    if dimension == "phase":
        if value == "NA":
            return "Not applicable"
        if value == "EARLY_PHASE1":
            return "Early phase 1"
        if value.startswith("PHASE") and value[5:].isdigit():
            return f"Phase {value[5:]}"
    return value


def country_map(counts):
    codes = sorted(counts)
    names = [FRIENDLY_COUNTRIES.get(code) or pycountry.countries.get(alpha_3=code).name for code in codes]
    maximum = max(counts.values(), default=1)
    figure = go.Figure(go.Choropleth(
        locations=codes, locationmode="ISO-3", z=[counts[code] for code in codes], text=names,
        colorscale=[[0, "#BFE5D8"], [0.45, "#54AA95"], [1, "#0D544B"]],
        zmin=0, zmax=maximum,
        marker_line_color="#FCFDFC", marker_line_width=0.6,
        colorbar={"title": {"text": "Studies", "side": "top"}, "orientation": "h",
                  "x": 0.5, "y": -0.06, "len": 0.44, "thickness": 8, "tickformat": "d",
                  "dtick": 1 if maximum <= 5 else None, "outlinewidth": 0},
        hovertemplate="<b>%{text}</b><br>%{z:,} studies<extra></extra>",
    ))
    figure.update_geos(
        projection_type="natural earth", showframe=False, showcoastlines=False,
        showcountries=True, countrycolor="#FCFDFC", showland=True, landcolor="#DCE8E3",
        showocean=True, oceancolor="#F4F8F7", bgcolor="#F4F8F7",
        lataxis_range=[-61, 87],
    )
    figure.update_layout(height=340, margin={"l": 8, "r": 8, "t": 6, "b": 38},
                         paper_bgcolor="#F4F8F7", font_color="#28443F")
    return figure


def breakdown_chart(counts, dimension, *, limit=10, height=300):
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].casefold()))[:limit]
    ranked.reverse()
    raw_labels, values = zip(*ranked, strict=True)
    labels = [label_for(dimension, label) for label in raw_labels]
    tick_labels = [escape(label[:35] + "…" if len(label) > 36 else label) for label in labels]
    categories = list(range(len(labels)))
    figure = go.Figure(go.Bar(
        x=values, y=categories, orientation="h", customdata=[escape(label) for label in labels],
        marker_color="#218575" if dimension == "status" else "#427F95",
        text=values, textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{customdata}</b><br>%{x:,} studies<extra></extra>",
    ))
    figure.update_layout(
        height=height, margin={"l": 4, "r": 32, "t": 8, "b": 33}, bargap=0.34,
        paper_bgcolor="#FCFDFC", plot_bgcolor="#FCFDFC", font_color="#28443F",
        xaxis={"rangemode": "tozero", "gridcolor": "#E6EFEB", "zeroline": False, "automargin": True,
               "dtick": 1 if max(values) < 6 else None, "tickformat": "d"},
        yaxis={"tickvals": categories, "ticktext": tick_labels, "automargin": True, "fixedrange": True},
    )
    return figure
