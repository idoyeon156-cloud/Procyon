"""Deterministic pipeline orchestration and provenance-based resume."""

import csv
import hashlib
import json
from pathlib import Path

from .. import __version__
from ..adapters.readers import episodes
from ..core.episode import STEPS
from ..profiles.loader import load
from ..report.html import plot_comparison, plot_episode, render
from ..steps import processing  # noqa: F401
from ..steps.write_lerobot import dump, finalize, write_episode


def hashes(root):
    """Hash input files in bounded chunks without modifying the source."""
    result = {}
    paths = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
    for path in paths:
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for block in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(block)
        result[path.name if root.is_file() else path.relative_to(root).as_posix()] = (
            digest.hexdigest()
        )
    return result


def process(ep, config):
    """Execute registered steps for a single episode; return a serializable result."""
    try:
        for name in config.get("steps", ["sync", "validate", "clean", "normalize"]):
            STEPS[name](ep, config)
        return ep, None
    except (ValueError, KeyError) as error:
        if not ep.metadata.get("validation"):
            ep.metadata["validation"] = [
                {
                    "check": str(error).split(":")[0],
                    "status": "FAIL",
                    "evidence": {"reason": str(error)},
                    "on_fail": "drop_episode",
                }
            ]
        return ep, str(error)


def run(
    input_dir, output_dir, reference, config_path, input_format="auto", dry_run=False, workers=1
):
    """Prepare an immutable input dataset, checkpointing completed episodes."""
    source, out = Path(input_dir).resolve(), Path(output_dir).resolve()
    if source == out or source in out.parents or out in source.parents:
        raise ValueError("Input and output directories must not overlap")
    config = load(Path(reference), Path(config_path))
    order = config.get("steps", [])
    required = ["sync", "validate", "clean", "normalize"]
    if any(s not in order for s in required) or [order.index(s) for s in required] != sorted(
        order.index(s) for s in required
    ):
        raise ValueError("Step order must contain sync, validate, clean, normalize in that order")
    if any(s not in STEPS for s in order):
        raise ValueError("Unknown step plugin")
    if workers < 1:
        raise ValueError("workers must be >= 1")
    identity = {"input_hashes": hashes(source), "config": config, "tool_version": __version__}
    if config.get("sidecar"):
        sidecar_path = Path(config["sidecar"])
        identity["sidecar_hash"] = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
    manifest = out / "provenance.json"
    provenance = {**identity, "records": []}
    if manifest.exists() and not dry_run:
        provenance = json.loads(manifest.read_text(encoding="utf-8"))
        if any(provenance[k] != identity[k] for k in identity):
            raise ValueError("Resume refused: input/config/tool fingerprint changed")
    elif out.exists() and any(out.iterdir()) and not dry_run:
        raise ValueError("Nonempty output without provenance; choose a new output directory")
    completed = {r["source_id"] for r in provenance["records"]}
    accepted = [r for r in provenance["records"] if r["status"] == "accepted"]
    tasks = list(dict.fromkeys(r["episode"]["tasks"][0] for r in accepted))
    offset = sum(r["episode"]["length"] for r in accepted)
    executor = None
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context

        # Forking after PyAV/BLAS threads started can deadlock on Linux.
        executor = ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"))
    try:
        # Bounded batches prevent eager loading of every episode into worker queues.
        iterator = iter(episodes(source, config, input_format))
        while True:
            batch = []
            for _ in range(workers):
                ep = next(iterator, None)
                if ep is not None:
                    batch.append(ep)
            if not batch:
                break
            pending = [ep for ep in batch if ep.id not in completed]
            results = [executor.submit(process, ep, config) for ep in pending] if executor else None
            for i, ep in enumerate(pending):
                ep, error = results[i].result() if results else process(ep, config)
                # Ambiguous semantic schema is a run-level error, never a silent drop.
                if error and any(
                    text in error for text in ("unresolved source", "Unresolved source")
                ):
                    raise ValueError(error)
                record = {
                    "source_id": ep.id,
                    "status": "dropped" if error else "accepted",
                    "changes": ep.changes,
                    "checks": ep.metadata.get("validation", []),
                    "sidecar_defaulted": ep.metadata.get("sidecar_defaulted", True),
                    "source_metadata": {
                        k: v
                        for k, v in ep.metadata.items()
                        if k not in ("validation", "smoothing_before")
                    },
                }
                if error:
                    record["reason"] = error
                elif not dry_run:
                    task = ep.metadata.get("instruction", "unspecified task")
                    if task not in tasks:
                        tasks.append(task)
                    metadata, stats = write_episode(
                        ep, out / "dataset", config, len(accepted), offset, tasks.index(task)
                    )
                    record.update(
                        episode=metadata,
                        stats=stats,
                        plot=plot_episode(ep),
                        comparison_plot=plot_comparison(ep.metadata.get("cleaning_comparison")),
                    )
                    accepted.append(record)
                    offset += metadata["length"]
                provenance["records"].append(record)
                if not dry_run:
                    dump(manifest, provenance)
    finally:
        if executor:
            executor.shutdown()
    if not dry_run:
        dump(manifest, provenance)
        finalize(out / "dataset", config, accepted, tasks)
        dump(
            out / "validation.json",
            [{"episode_id": r["source_id"], "checks": r["checks"]} for r in provenance["records"]],
        )
        with (out / "dropped_episodes.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["episode_id", "reason"])
            writer.writerows(
                (r["source_id"], r["reason"])
                for r in provenance["records"]
                if r["status"] == "dropped"
            )
        (out / "next_steps.md").write_text(
            "# Training handoff\n\nUse dataset/ as the local LeRobot root and select your own repo_id in your Kai0/openpi data configuration. Map features using the official checkout's data configuration. Run that checkout's own normalization-statistics command before training. Procyon does not calculate model normalization statistics. No unverified training command is provided.\n",
            encoding="utf-8",
        )
        render(out, provenance)
    return provenance
