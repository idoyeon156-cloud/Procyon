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


def plot_comparison(comparison):
    """Render first-channel cleaning before/after on the original source timeline."""
    if not comparison:
        return None
    import numpy as np

    fig, ax = plt.subplots(figsize=(9, 3.6))
    before, after, fps = comparison["before"], comparison["after"], comparison["fps"]
    ax.plot(
        np.arange(len(before)) / fps, before, color="#e17c54", alpha=0.8, label="Before cleaning"
    )
    ax.plot(
        (comparison["start"] + np.arange(len(after))) / fps,
        after,
        color="#008c86",
        linewidth=2.5,
        label="After cleaning",
    )
    ax.axvspan(0, comparison["start"] / fps, color="#94a3b8", alpha=0.16, label="Trimmed idle")
    ax.axvspan(comparison["stop"] / fps, len(before) / fps, color="#94a3b8", alpha=0.16)
    ax.set(
        xlabel="Original synchronized time (s)",
        ylabel="Joint position (source units)",
        title=f"{comparison['key']} / channel 0 - before and after cleaning",
    )
    ax.legend(loc="upper left")
    ax.grid(alpha=0.15)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=160)
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def render(root, provenance):
    """Regenerate escaped standalone HTML from committed provenance."""
    template = Environment(autoescape=True).from_string(
        """<!doctype html><html lang="en"><meta charset="utf-8"><title>Procyon report</title><style>body{font:16px system-ui;max-width:1100px;margin:40px auto;background:#f8fafc;color:#172033}pre{white-space:pre-wrap}article{background:white;padding:20px;margin:16px 0}img{max-width:100%}td,th{padding:8px;border-bottom:1px solid #ddd}</style><p style="color:#008c86;font-weight:700;letter-spacing:3px">PROCYON / DATA QUALITY</p><h1>From raw demonstrations to training data.</h1><p>Preparation report - LeRobot v2.1 - Auditable episode transformations</p><p>Accepted: {{accepted}} · Dropped: {{dropped}}</p><table><tr><th>Source episode</th><th>Status</th><th>Reason</th></tr>{% for r in records %}<tr><td>{{r.source_id}}</td><td>{{r.status}}</td><td>{{r.reason|default('')}}</td></tr>{% endfor %}</table>{% for r in records %}<article><h2>Episode {{r.source_id}}</h2><p>{{r.status}} - {{r.reason|default("Synchronized, cleaned and normalized")}}</p>{% if r.comparison_plot %}<img alt="Before and after cleaning on the same episode" src="data:image/png;base64,{{r.comparison_plot}}">{% endif %}<details><summary>Checks, transformations and parameters</summary><pre>{{r.details}}</pre></details>{% if r.plot %}<img alt="Trajectory and distribution" src="data:image/png;base64,{{r.plot}}">{% endif %}</article>{% endfor %}</html>"""
    )
    records = [
        {
            **r,
            "details": json.dumps(
                {k: v for k, v in r.items() if k not in ("plot", "comparison_plot")},
                indent=2,
                sort_keys=True,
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
