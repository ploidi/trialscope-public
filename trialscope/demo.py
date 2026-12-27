"""Deterministic fictional registry records for local development."""


def demo_studies():
    cases = [
        ("RECRUITING", ["PHASE1", "PHASE2"], ["Türkiye", "Türkiye", "Germany"]),
        ("COMPLETED", ["PHASE3"], ["France", "Canada"]),
        ("ACTIVE_NOT_RECRUITING", [], ["Germany"]),
        ("COMPLETED", ["NA"], ["Canada"]),
        ("RECRUITING", ["PHASE2"], ["United States"]),
        ("TERMINATED", ["PHASE1"], ["Japan"]),
        ("COMPLETED", ["PHASE4"], ["Türkiye"]),
        ("RECRUITING", ["PHASE3"], ["Brazil"]),
        ("NOT_YET_RECRUITING", ["PHASE2"], ["Australia"]),
        ("COMPLETED", ["PHASE2"], ["France"]),
        ("WITHDRAWN", ["PHASE1"], ["Spain"]),
        ("COMPLETED", ["PHASE3"], []),
    ]
    return [
        {
            "protocolSection": {
                "identificationModule": {"nctId": f"DEMO-{i:03}", "briefTitle": f"Fictional study {i:02}"},
                "statusModule": {
                    "overallStatus": status, "lastUpdatePostDateStruct": {"date": "2026-01-15"},
                },
                "designModule": {"phases": phases},
                "conditionsModule": {
                    "conditions": ["Type 2 diabetes", "Hypertension"] if i == 1 else ["Asthma"],
                },
                "sponsorCollaboratorsModule": {
                    "leadSponsor": {"name": "Example University" if i % 2 else "Example Research Group"},
                },
                "contactsLocationsModule": {"locations": [{"country": country} for country in countries]},
            }
        }
        for i, (status, phases, countries) in enumerate(cases, 1)
    ]


def earlier_demo_studies():
    records = demo_studies()
    records[0]["protocolSection"]["statusModule"]["overallStatus"] = "NOT_YET_RECRUITING"
    records[1]["protocolSection"]["statusModule"]["overallStatus"] = "RECRUITING"
    identity = records[-1]["protocolSection"]["identificationModule"]
    identity.update(nctId="DEMO-013", briefTitle="Fictional study 13")
    return records
