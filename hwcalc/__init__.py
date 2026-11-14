"""Worked design calculations for a hypothetical Class-II highway section."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def load_inputs(path=None):
    """Load data/inputs.json and strip the {"v": value, "basis": ...} wrappers."""
    raw = json.loads((path or ROOT / "data" / "inputs.json").read_text(encoding="utf-8"))

    def strip(node):
        if isinstance(node, dict):
            if set(node) == {"v", "basis"}:
                return node["v"]
            return {k: strip(v) for k, v in node.items()}
        return node

    return strip(raw)


def check(name, value, relation, limit, basis):
    """One pass/fail line. relation is '>=' or '<='."""
    ok = value >= limit if relation == ">=" else value <= limit
    return {"name": name, "value": value, "relation": relation, "limit": limit,
            "ok": bool(ok), "basis": basis}
