"""Self-contained HTML reports with embedded trajectory and velocity plots."""

import base64
import io
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from jinja2 import Environment


def plot_episode(ep):
    """Render aligned trajectories and joint velocity histograms to inline PNG."""
    figure, axes = plt.subplots(2, 1, figsize=(8, 5))
    fps = next((c["fps"] for c in ep.changes if c["operation"] == "sync"), 1)
    for key, array in ep.signals.items():
        axes[0].plot(array[:, 0], label=key)
        axes[1].hist((abs(array[1:] - array[:-1]) * fps).ravel(), bins=30, alpha=0.4, label=key)
        before = ep.metadata.get("smoothing_before", {}).get(key)
        if before:
            axes[0].plot([v[0] for v in before], linestyle="--", label=key + " before smoothing")
    axes[0].set_title("Trajectory (first channel); smoothing before/after when enabled")
    axes[1].set_title("Absolute velocity per second")
    axes[0].legend()
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    plt.close(figure)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def render(root, provenance):
    """Regenerate escaped standalone HTML from committed provenance."""
    template = Environment(autoescape=True).from_string(
        """<!doctype html><html lang="en"><meta charset="utf-8"><title>Procyon report</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;background:#f8fafc;color:#172033}pre{white-space:pre-wrap}article{background:white;padding:20px;margin:16px 0}img{max-width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}</style><h1>Procyon preparation report</h1><p>Accepted: {{accepted}} · Dropped: {{dropped}}</p><table><tr><th>Source episode</th><th>Status</th><th>Reason</th></tr>{% for r in records %}<tr><td>{{r.source_id}}</td><td>{{r.status}}</td><td>{{r.reason|default('')}}</td></tr>{% endfor %}</table>{% for r in records %}<article><h2>Episode {{r.source_id}}</h2><pre>{{r.details}}</pre>{% if r.plot %}<img alt="Trajectory and distribution" src="data:image/png;base64,{{r.plot}}">{% endif %}</article>{% endfor %}</html>"""
    )
    records = [
        {
            **r,
            "details": json.dumps(
                {k: v for k, v in r.items() if k != "plot"}, indent=2, sort_keys=True
            ),
        }
        for r in provenance["records"]
    ]
    (root / "report.html").write_text(
        template.render(
            records=records,
            accepted=sum(r["status"] == "accepted" for r in records),
            dropped=sum(r["status"] == "dropped" for r in records),
        ),
        encoding="utf-8",
    )
