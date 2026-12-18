"""Typer entry points for preparation, inspection and read-only validation."""

import json
from pathlib import Path

import typer
import yaml

from .adapters.readers import detect, episodes
from .core.pipeline import run as prepare
from .profiles.loader import load, make_profile
from .report.html import render
from .steps.processing import validate as checks

app = typer.Typer(no_args_is_help=True)


@app.command()
def demo(out: Path = Path("procyon-demo")):
    """Generate synthetic recordings, prepare a dataset, and create a report offline."""
    from .demo import demo as generate

    try:
        result = generate(out)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error
    accepted = sum(r["status"] == "accepted" for r in result["records"])
    typer.echo(f"Synthetic demo: {accepted} accepted, {len(result['records']) - accepted} dropped")
    typer.echo(f"Report: {(out / 'prepared/report.html').resolve()}")
    typer.echo(
        "Open this report in your browser. Synthetic reference only; not official Kai0 data."
    )


@app.command()
def run(
    input_dir: Path,
    out: Path = typer.Option(...),
    reference: Path = typer.Option(...),
    config: Path = typer.Option(...),
    input_format: str = "auto",
    dry_run: bool = False,
    workers: int = 1,
):
    """Prepare data using an authoritative reference and explicit physical semantics."""
    try:
        result = prepare(input_dir, out, reference, config, input_format, dry_run, workers)
        typer.echo(
            json.dumps(
                {
                    "records": [
                        {k: v for k, v in r.items() if k not in ("plot", "comparison_plot")}
                        for r in result["records"]
                    ]
                },
                indent=2,
            )
        )
    except (ValueError, KeyError, FileNotFoundError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error


@app.command()
def inspect(directory: Path):
    """Show manifest summary without reading videos or changing files."""
    kind = detect(directory)
    if kind == "rosbag":
        from .adapters.rosbag import discover, reader

        bags = []
        for path in discover(directory):
            with reader(path, {}) as bag:
                bags.append(
                    {
                        "path": str(path),
                        "duration_seconds": (bag.end_time - bag.start_time) / 1e9,
                        "topics": [
                            {"topic": c.topic, "type": c.msgtype, "messages": c.msgcount}
                            for c in bag.connections
                        ],
                    }
                )
        typer.echo(json.dumps({"format": kind, "bags": bags}, indent=2))
        return
    info = directory / "meta/info.json"
    typer.echo(
        json.dumps(
            {"format": kind, "info": json.loads(info.read_text()) if info.exists() else None},
            indent=2,
        )
    )


@app.command()
def validate(
    directory: Path,
    reference: Path = typer.Option(...),
    config: Path = typer.Option(...),
    input_format: str = "auto",
):
    """Run read-only checks against raw episodes; never apply fixes."""
    settings = load(reference, config)
    for ep in episodes(directory, settings, input_format):
        typer.echo(json.dumps({"episode_id": ep.id, "checks": checks(ep, settings)}))


@app.command("make-profile")
def profile(reference: Path = typer.Option(...), out: Path = typer.Option(...)):
    """Extract reference features and leave ambiguous semantics as YAML nulls."""
    out.write_text(yaml.safe_dump(make_profile(reference), sort_keys=False), encoding="utf-8")


@app.command()
def report(out_dir: Path):
    """Regenerate a standalone report from recorded provenance."""
    render(out_dir, json.loads((out_dir / "provenance.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    app()
