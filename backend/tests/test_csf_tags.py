"""Static audit: every rule's ``.alert(...)`` call carries the CSF ids of contract 24.2."""
import ast
import re
from pathlib import Path

import pytest

from bvl import csf

RULES_DIR = Path(__file__).resolve().parents[1] / "bvl" / "rules"
CONTRACT = Path(__file__).resolve().parents[2] / "docs" / "00-SHARED-CONTRACT.md"

D_FILES = ("badge_vs_body.py", "usb_vs_body.py", "radio.py")
D_ALERTS = {
    "alert.tailgate", "alert.ghost", "alert.after_hours", "alert.badge_denied",
    "alert.linger", "alert.usb_intrusion", "alert.deauth_flood", "alert.rogue_ap",
}
OTHER_ALERTS = {
    "alert.login_no_body", "alert.unlock_no_body", "alert.bruteforce",
    "alert.exfiltration", "alert.sensing_blinded", "alert.node_offline",
}
_ID_RE = re.compile(r"^(GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(-\d{2})?$")
_TICK_RE = re.compile(r"`([^`]+)`")


def contract_tags() -> dict[str, list[str]]:
    text = CONTRACT.read_text(encoding="utf-8")
    start = text.index("### 24.2")
    end = text.index("### 24.3", start)
    tags: dict[str, list[str]] = {}
    for line in text[start:end].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) < 2:
            continue
        events = [t for t in _TICK_RE.findall(cells[0]) if t.startswith("alert.")]
        if not events:
            continue
        ids = [t for t in _TICK_RE.findall(cells[1]) if _ID_RE.match(t)]
        for ev in events:
            tags[ev] = list(ids)
    return tags


def alert_calls(path: Path) -> list[tuple[int, str | None, ast.AST | None]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    calls = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "alert"):
            first = node.args[0] if node.args else None
            etype = first.value if (isinstance(first, ast.Constant)
                                    and isinstance(first.value, str)) else None
            csf_node = next((k.value for k in node.keywords if k.arg == "csf"), None)
            calls.append((node.lineno, etype, csf_node))
    return sorted(calls, key=lambda c: c[0])


def _module_assign(tree: ast.Module, name: str) -> ast.AST | None:
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
                return stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == name:
                return stmt.value
    return None


def resolve_csf(node, module_tree) -> list[str] | None:
    if node is None:
        return None
    if isinstance(node, ast.List):
        if all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
            return [e.value for e in node.elts]
        return None
    if isinstance(node, ast.Name):
        return resolve_csf(_module_assign(module_tree, node.id), module_tree)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "list" and len(node.args) == 1 and not node.keywords):
        # csf=list(CSF) / csf=list([...])
        return resolve_csf(node.args[0], module_tree)
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name)
            and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
        table = _module_assign(module_tree, node.value.id)
        if isinstance(table, ast.Dict):
            for k, v in zip(table.keys, table.values):
                if isinstance(k, ast.Constant) and k.value == node.slice.value:
                    return resolve_csf(v, module_tree)
    return None


def audit_file(path: Path) -> list[str]:
    problems: list[str] = []
    expected = contract_tags()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for lineno, etype, csf_node in alert_calls(path):
        where = f"{path.name}:{lineno}"
        if etype is None or not etype.startswith("alert."):
            problems.append(f"{where}: alert type is not an 'alert.*' string literal")
            continue
        if etype not in expected:
            problems.append(f"{where}: {etype} is not in contract 24.2")
            continue
        if csf_node is None:
            problems.append(f"{where}: {etype} has no csf= keyword")
            continue
        ids = resolve_csf(csf_node, tree)
        if ids is None:
            problems.append(f"{where}: {etype} csf= could not be resolved statically")
            continue
        if ids != expected[etype]:
            problems.append(f"{where}: {etype} csf {ids} != contract {expected[etype]}")
        try:
            csf.check(ids)
        except ValueError as exc:
            problems.append(f"{where}: {etype} {exc}")
    return problems


RULE_FILES = sorted(p for p in RULES_DIR.glob("*.py") if p.name != "__init__.py")


def test_contract_table_parses():
    tags = contract_tags()
    for etype in D_ALERTS | OTHER_ALERTS:
        assert etype in tags, etype
        assert tags[etype], etype
    assert tags["alert.tailgate"] == ["PR.AA-06", "DE.CM-02", "DE.AE-03"]


@pytest.mark.parametrize("path", RULE_FILES, ids=lambda p: p.name)
def test_every_alert_call_is_tagged(path):
    assert audit_file(path) == []


def test_d_alerts_all_present():
    seen = set()
    for name in D_FILES:
        seen |= {t for _, t, _ in alert_calls(RULES_DIR / name) if t}
    assert D_ALERTS <= seen, sorted(D_ALERTS - seen)


def test_csf_unknown_id_rejected():
    with pytest.raises(ValueError):
        csf.check(["PR.AC-1"])


def test_audit_catches_missing_csf(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text('def f(ctx):\n    ctx.alert("alert.ghost", severity="high")\n')
    problems = audit_file(bad)
    assert problems and "no csf=" in problems[0]


def test_audit_catches_wrong_and_dynamic(tmp_path):
    bad = tmp_path / "bad2.py"
    bad.write_text(
        'CSF = ["DE.CM-02"]\n'
        'def f(ctx, t):\n'
        '    ctx.alert("alert.ghost", csf=list(CSF))\n'
        '    ctx.alert(t, csf=list(CSF))\n'
    )
    assert len(audit_file(bad)) == 2


def test_resolve_csf_handles_list_call():
    tree = ast.parse('CSF = ["DE.CM-02"]\nx = list(CSF)\n')
    node = tree.body[1].value
    assert resolve_csf(node, tree) == ["DE.CM-02"]
