"""Results files, DXF, inputs provenance and repository hygiene."""
import csv
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


@pytest.mark.golden
@pytest.mark.parametrize("name", ["alignment", "earthwork", "pavement", "retaining_wall", "culvert"])
def test_results_files_are_current(computed, name):
    on_disk = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
    assert on_disk == computed[1][name], "results are stale: run python -m hwcalc.run"


@pytest.mark.golden
def test_chainage_table_matches_alignment(computed):
    hz, res = computed
    rows = list(csv.DictReader((RESULTS / "chainage_table.csv").open(encoding="utf-8")))
    assert len(rows) == res["earthwork"]["stations"]
    assert rows[0]["chainage"] == "K0+000.000" and rows[-1]["chainage"] == res["alignment"]["end_label"]
    keys = [r["key_point"] for r in rows if r["key_point"]]
    assert keys == ["ZH1", "HY1", "QZ1", "YH1", "HZ1", "ZH2", "HY2", "QZ2", "YH2", "HZ2"]
    by_key = {r["key_point"]: r for r in rows if r["key_point"]}
    assert by_key["QZ2"]["element"] == "arc2" and by_key["QZ2"]["widening_m"] == "0.80"
    assert by_key["QZ2"]["outer_lane_slope_pct"] == "5.50"
    assert by_key["ZH1"]["outer_lane_slope_pct"] == "-2.00" and rows[1]["element"] == "tangent"
    assert float(rows[-1]["x_m"]) == pytest.approx(2810, abs=1e-3)
    assert float(rows[-1]["y_m"]) == pytest.approx(60, abs=1e-3)
    earth = list(csv.DictReader((RESULTS / "earthwork_table.csv").open(encoding="utf-8")))
    assert len(earth) == len(rows)
    assert sum(float(r["fill_volume_m3"]) for r in earth) == pytest.approx(
        res["earthwork"]["fill_volume_m3"], abs=10)


@pytest.mark.golden
@pytest.mark.parametrize("name", ["chainage_table.csv", "earthwork_table.csv"])
def test_csv_tables_are_current(tmp_path, monkeypatch, name):
    from hwcalc import run

    monkeypatch.setattr(run, "RESULTS", tmp_path)
    run.compute(write=True)
    assert (RESULTS / name).read_text(encoding="utf-8") == (tmp_path / name).read_text(encoding="utf-8")


@pytest.mark.golden
def test_dxf_reads_back(computed):
    import ezdxf

    hz, _ = computed
    doc = ezdxf.readfile(RESULTS / "alignment.dxf")
    assert {"CENTERLINE", "PI_LINES", "STATIONS", "KEYPOINTS"} <= {l.dxf.name for l in doc.layers}
    msp = doc.modelspace()
    centre = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "CENTERLINE"]
    assert len(centre) == 1
    pts = [(p[0], p[1]) for p in centre[0].get_points()]
    assert pts[0] == pytest.approx((0, 0)) and pts[-1] == pytest.approx((2810, 60), abs=1e-3)
    # polyline length is within a few millimetres of the alignment length (5 m chords)
    length = sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(pts, pts[1:]))
    assert length == pytest.approx(hz.length, abs=0.05)
    labels = [t.dxf.text for t in msp.query("TEXT") if t.dxf.layer == "KEYPOINTS"]
    assert len(labels) == 10 and labels[0].startswith("ZH1 K0+")


def test_every_input_states_its_basis():
    raw = json.loads((ROOT / "data" / "inputs.json").read_text(encoding="utf-8"))
    count = 0

    def walk(node, path):
        nonlocal count
        assert isinstance(node, dict), f"{path}: bare value without a basis"
        if set(node) == {"v", "basis"}:
            assert re.match(r"(S1 |S2 |assumption|design choice)", node["basis"]), path
            count += 1
            return
        for k, v in node.items():
            if k != "_note":
                walk(v, f"{path}.{k}")

    walk(raw, "inputs")
    assert count > 80


def test_sources_file_lists_both_standards_and_unverified_items():
    text = (ROOT / "docs" / "sources.md").read_text(encoding="utf-8")
    for needle in ("S1", "S2", "JTG D20", "JTG D50", "xxgk.mot.gov.cn", "2026-11-14", "未能核实"):
        assert needle in text


def test_ci_workflow_parses_and_runs_pytest():
    import yaml

    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    steps = wf["jobs"]["test"]["steps"]
    runs = " ".join(s.get("run", "") for s in steps)
    assert "pip install -r requirements.txt" in runs and "pytest" in runs
    assert True in wf or "on" in wf   # PyYAML reads the key `on` as boolean True


def test_requirements_are_pinned_and_licence_is_mit():
    lines = [l for l in (ROOT / "requirements.txt").read_text().splitlines() if l.strip()]
    assert lines and all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*", l) for l in lines)
    assert (ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")


def test_no_absolute_local_paths_in_tracked_text():
    bad = re.compile(r"[A-Za-z]:[\\/]+(?:Users|Documents)|[\\/]Users[\\/]|/home/[a-z]")
    for sample in ("C:" + "\\Users\\x", "C:" + "\\\\Users\\\\x", "/c" + "/Users/x", "/home" + "/x"):
        assert bad.search(sample), sample
    skip = {".venv", ".git", "__pycache__", ".pytest_cache"}
    for p in ROOT.rglob("*"):
        if p.is_file() and p.name != "test_repo.py" and not (set(p.parts) & skip) and p.suffix in {".py", ".md", ".json", ".csv", ".yml", ".txt", ".toml", ".ini", ".dxf"}:
            assert not bad.search(p.read_text(encoding="utf-8")), p.name
