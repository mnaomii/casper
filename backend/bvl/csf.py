"""NIST CSF 2.0 reference data (ids and official titles).

Source: NIST CSWP 29, "The NIST Cybersecurity Framework (CSF) 2.0",
February 26, 2024, Appendix A (CSF Core).
Date verified: 2026-12-05.
Titles are verbatim from NIST CSF 2.0.
"""

FUNCTIONS = {
    "GV": "Govern",
    "ID": "Identify",
    "PR": "Protect",
    "DE": "Detect",
    "RS": "Respond",
    "RC": "Recover",
}

CATEGORIES = {
    "GV.OC": "Organizational Context",
    "ID.AM": "Asset Management",
    "ID.IM": "Improvement",
    "PR.AA": "Identity Management, Authentication, and Access Control",
    "PR.DS": "Data Security",
    "PR.PS": "Platform Security",
    "PR.IR": "Technology Infrastructure Resilience",
    "DE.CM": "Continuous Monitoring",
    "DE.AE": "Adverse Event Analysis",
    "RS.MI": "Incident Mitigation",
    "RS.AN": "Incident Analysis",
    "RS.CO": "Incident Response Reporting and Communication",
    "RC.RP": "Incident Recovery Plan Execution",
}

SUBCATEGORIES = {
    "PR.AA-03": "Users, services, and hardware are authenticated",
    "PR.AA-06": "Physical access to assets is managed, monitored, and enforced commensurate with risk",
    "PR.DS-02": "The confidentiality, integrity, and availability of data-in-transit are protected",
    "PR.PS-04": "Log records are generated and made available for continuous monitoring",
    "DE.CM-01": "Networks and network services are monitored to find potentially adverse events",
    "DE.CM-02": "The physical environment is monitored to find potentially adverse events",
    "DE.CM-03": "Personnel activity and technology usage are monitored to find potentially adverse events",
    "DE.CM-09": "Computing hardware and software, runtime environments, and their data are monitored to find potentially adverse events",
    "DE.AE-02": "Potentially adverse events are analyzed to better understand associated activities",
    "DE.AE-03": "Information is correlated from multiple sources",
    "DE.AE-08": "Incidents are declared when adverse events meet the defined incident criteria",
    "RS.MI-01": "Incidents are contained",
    "RS.AN-03": "Analysis is performed to establish what has taken place during an incident and the root cause of the incident",
}


def _as_list(ids) -> list:
    return [ids] if isinstance(ids, str) else list(ids)


def check(ids) -> None:
    """Raise ValueError unless ids is non-empty and every id is a known CSF id."""
    items = _as_list(ids)
    if not items:
        raise ValueError("csf list is empty")
    unknown = sorted({str(i) for i in items if i not in SUBCATEGORIES and i not in CATEGORIES})
    if unknown:
        raise ValueError(f"unknown CSF id(s): {unknown}")


def function_of(csf_id: str) -> str:
    """Return the function prefix of an id, e.g. "DE.CM-02" -> "DE"."""
    prefix = csf_id.split(".", 1)[0]
    if prefix not in FUNCTIONS:
        raise ValueError(f"unknown CSF function in id: {csf_id!r}")
    return prefix


def title_of(csf_id: str) -> str:
    """Return the official title; KeyError if the id is unknown."""
    if csf_id in SUBCATEGORIES:
        return SUBCATEGORIES[csf_id]
    return CATEGORIES[csf_id]


def as_dict() -> dict:
    """Plain copies of the data, shaped for GET /api/csf."""
    return {
        "functions": dict(FUNCTIONS),
        "categories": dict(CATEGORIES),
        "subcategories": dict(SUBCATEGORIES),
    }
