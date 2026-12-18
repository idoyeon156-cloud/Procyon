"""Regression tests for the installed-package demo and cleaning comparison."""

import base64
import json

import numpy as np
import pyarrow.parquet as pq
from typer.testing import CliRunner

from robodata_prep.cli import app


def test_demo_command(tmp_path):
    """Generate defects, process them, retain comparison, and refuse overwriting."""
    output = tmp_path / "demo"
    runner = CliRunner()
    result = runner.invoke(app, ["demo", "--out", str(output)])
    assert result.exit_code == 0, result.output
    assert "2 accepted, 1 dropped" in result.output
    prepared = output / "prepared"
    provenance = json.loads((prepared / "provenance.json").read_text())
    record = provenance["records"][1]
    assert record["status"] == "accepted"
    assert any(c["operation"] == "spike_interpolation" for c in record["changes"])
    comparison = record["source_metadata"]["cleaning_comparison"]
    assert max(comparison["before"]) > max(comparison["after"]) + 1
    assert comparison["start"] > 0 and comparison["stop"] < len(comparison["before"])
    assert base64.b64decode(record["comparison_plot"]).startswith(b"\x89PNG")
    assert "Before and after cleaning" in (prepared / "report.html").read_text()
    data = pq.read_table(next((prepared / "dataset/data").rglob("*.parquet")))
    assert np.allclose(np.asarray(data["action"].to_pylist())[:, [6, 13]], 0.05)
    original = (prepared / "provenance.json").read_bytes()
    retry = runner.invoke(app, ["demo", "--out", str(output)])
    assert retry.exit_code == 2
    assert (prepared / "provenance.json").read_bytes() == original
