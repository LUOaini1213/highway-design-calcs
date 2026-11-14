"""README.md and docs/design_note.md must be generated from results/ and contain
no number that is not in a results file."""
import json
import re
from pathlib import Path

import pytest

from hwcalc import report

ROOT = Path(__file__).resolve().parents[1]
NUM = re.compile(r"\d+(?:\.\d+)?")
CODE_BLOCK = re.compile(r"```.*?```", re.S)
CODE_SPAN = re.compile(r"`([^`\n]+)`")


def result_tokens():
    """Every number that appears in results/*.json (numeric leaves and numbers inside strings)."""
    tokens = set()

    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, bool):
            return
        elif isinstance(node, (int, float)):
            tokens.add(report.fmt(abs(node)))
            tokens.add(str(abs(node)))
        elif isinstance(node, str):
            tokens.update(NUM.findall(node))

    for p in (ROOT / "results").glob("*.json"):
        walk(json.loads(p.read_text(encoding="utf-8")))
    return tokens


def numbers_not_in_results(text, tokens):
    body = CODE_SPAN.sub(" ", CODE_BLOCK.sub(" ", text))
    return sorted({n for n in NUM.findall(body) if n not in tokens})


DOCS = {"README.md": report.readme, "docs/design_note.md": report.design_note}


@pytest.mark.parametrize("name", DOCS)
def test_document_is_generated_from_results(name):
    on_disk = (ROOT / name).read_text(encoding="utf-8")
    assert on_disk == DOCS[name](report.load_results()), f"{name} is stale: run python -m hwcalc.report"


@pytest.mark.parametrize("name", DOCS)
def test_every_number_is_in_a_results_file(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    assert numbers_not_in_results(text, result_tokens()) == []


def test_number_checker_catches_a_foreign_number():
    tokens = result_tokens()
    assert "98765.4321" not in tokens
    assert numbers_not_in_results("最大纵坡 98765.4321%", tokens) == ["98765.4321"]
    # a hand-edited value is caught even when it is close to a real one
    text = (ROOT / "docs" / "design_note.md").read_text(encoding="utf-8")
    real = report.fmt(json.loads((ROOT / "results" / "retaining_wall.json").read_text(encoding="utf-8"))["Ka"])
    assert real in text
    assert numbers_not_in_results(text.replace(real, real + "7"), tokens) == [real + "7"]


@pytest.mark.parametrize("name", DOCS)
def test_code_spans_hold_identifiers_only(name):
    # numbers inside code spans are not checked, so a span must look like an identifier
    text = CODE_BLOCK.sub(" ", (ROOT / name).read_text(encoding="utf-8"))
    for span in CODE_SPAN.findall(text):
        assert re.search(r"[A-Za-z]", span), f"code span without letters: {span!r}"


def test_readme_first_line_is_the_disclaimer():
    first = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()[0]
    for phrase in ("个人学习项目", "虚构地形", "不是真实工程项目", "不是经签章的设计文件", "工程建议"):
        assert phrase in first


def test_fmt():
    assert report.fmt(20.0) == "20" and report.fmt(0.8) == "0.8" and report.fmt(12) == "12"
    assert report.fmt(True) == "满足" and report.fmt(False) == "不满足"
