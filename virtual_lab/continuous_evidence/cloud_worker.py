"""Single-instance, outbound-only worker for the explicitly exported EVAR package.

No server and no training entry point. A missing identifier in the limited cloud
export remains unresolved; it is never called a new study on that basis.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile
import threading

from . import corpus, monitor, runtime

INTERVAL_SECONDS = 60
PACKAGE = Path(__file__).resolve().parent
DEFAULT_LAB = PACKAGE.parent


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path):
    if path.is_symlink():
        raise ValueError("A state or seed file must not be a symbolic link")
    return corpus.read_json(path)


def copy_once(source: Path, destination: Path) -> None:
    """Seed an absent file exclusively; an existing durable file is never reset."""
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() or not destination.is_file():
            raise ValueError("Invalid persistent seed destination")
        return
    data = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".evar-seed-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temp, destination)
        except FileExistsError:
            if destination.is_symlink() or not destination.is_file():
                raise ValueError("Invalid persistent seed destination")
    finally:
        os.unlink(temp)


def link_directory(link: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        if link.resolve() != target.resolve():
            raise ValueError("Existing state link points to a different data directory")
        return
    if link.exists():
        raise ValueError("Refusing to replace an existing package state directory")
    link.symlink_to(target, target_is_directory=True)


def prepare_layout(lab: Path, data_dir: Path) -> None:
    package = lab / "continuous_evidence"
    if not package.is_dir():
        raise ValueError("Missing exported continuous_evidence package")
    if data_dir.is_relative_to(package.resolve()) or package.resolve().is_relative_to(data_dir):
        raise ValueError("Data directory and application package must be separate")
    seed = lab.parent / "deployment_seed"
    state_dir = data_dir / "state"
    incoming_dir = data_dir / "incoming"
    state_dir.mkdir(parents=True, exist_ok=True)
    incoming_dir.mkdir(parents=True, exist_ok=True)
    monitor_state = state_dir / "metadata_monitor.json"
    if not monitor_state.exists() and not monitor_state.is_symlink():
        initial = read_json(seed / "metadata_monitor.json")
        if not isinstance(initial, dict) or not all(initial.get(k) for k in (
            "next_eligible_date_local", "next_window_start_utc", "last_status"
        )):
            raise ValueError("Missing or incomplete explicit metadata-monitor seed")
        copy_once(seed / "metadata_monitor.json", monitor_state)
    elif monitor_state.is_symlink():
        raise ValueError("Persistent monitor state must be a regular file")
    seed_incoming = seed / "incoming"
    if seed_incoming.exists():
        if seed_incoming.is_symlink():
            raise ValueError("Incoming seed directory must not be a symbolic link")
        for source in sorted(seed_incoming.glob("*.json")):
            if source.is_symlink() or not source.is_file():
                raise ValueError("Incoming seed must be a regular file")
            copy_once(source, incoming_dir / source.name)
    link_directory(package / "state", state_dir)
    link_directory(package / "incoming", incoming_dir)


@contextlib.contextmanager
def service_lock(data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    lockfile = data_dir / "service.lock"
    if lockfile.is_symlink():
        raise ValueError("Service lock must not be a symbolic link")
    with lockfile.open("a", encoding="utf-8") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def identity_scope(lab: Path) -> str:
    return ("project_text_identifier_export_not_live_archive"
            if (lab / "continuous_evidence/public_identity_index.json").is_file()
            else "cloud_export_only_known_identifiers_unknown_is_unresolved")


def exported_identity_check(lab: Path, identifier: str):
    """True = known; False only with a complete exported identifier snapshot.

    This deliberately does not scan old notes or research archives, which are not
    exported. An absent/incomplete index gives None for an unknown identifier.
    A complete snapshot is not a biological-cohort independence assessment.
    """
    try:
        aliases = set()
        index_complete = False
        index_path = lab / "continuous_evidence/public_identity_index.json"
        if index_path.exists():
            index = read_json(index_path)
            if not isinstance(index, dict) or index.get("schema_version") != 1 or not isinstance(index.get("complete"), bool):
                return None
            index_aliases = index.get("aliases")
            if not isinstance(index_aliases, list) or any(not isinstance(a, str) or not a.startswith(("doi:", "pmid:")) for a in index_aliases):
                return None
            for alias in index_aliases:
                if alias.startswith("pmid:"):
                    if not alias[5:].isdigit():
                        return None
                    aliases.add(alias)
                else:
                    doi = corpus.normalized_doi(alias[4:])
                    if not doi or doi != alias[4:].lower():
                        return None
                    aliases.add("doi:" + doi)
            index_complete = index["complete"]
        for relative, _ in corpus.LEDGERS:
            data = corpus.read_json(lab / relative)
            for item in data.get("sources", []):
                if isinstance(item, dict):
                    aliases.update(corpus.aliases(item))
        package = lab / "continuous_evidence"
        active = corpus.read_json(package / "active_model.json")
        version = active.get("version")
        if not isinstance(version, str) or not version or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in version
        ):
            return None
        for item in corpus.read_json(package / "models" / version / "corpus.json"):
            if isinstance(item, dict):
                aliases.update(a for a in item.get("aliases", []) if isinstance(a, str))
        # Unreviewed incoming metadata cannot certify its own identity on a later
        # poll. Confirmed earlier hits are handled by monitor.seen_pmids.
        raw = str(identifier)
        key = "pmid:" + raw if raw.isdigit() else "doi:" + (corpus.normalized_doi(raw) or "")
        return True if key in aliases else (False if index_complete else None)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_deployment_state(lab: Path, *, no_network: bool, stopped: bool = False,
                           error_kind: str | None = None) -> None:
    on_render = os.environ.get("RENDER", "").lower() == "true"
    status = "stopped" if stopped else (
        "started_on_render" if on_render and not no_network else "local_verification"
    )
    runtime.write_json(lab / "continuous_evidence/state/deployment.json", {
        "cloud_status": status,
        "worker_last_cycle_utc": utc_now(),
        "platform": "render" if on_render else "local",
        "network_enabled": not no_network,
        "poll_interval_seconds": INTERVAL_SECONDS,
        "duplicate_check_scope": identity_scope(lab),
        "http_server": False,
        "automatic_training": False,
        "calibration_allowed": False,
        "clinical_validation": False,
        "error_kind": error_kind,
        "scope": "Process status only; not proof of completed literature review or clinical validation.",
    })


def emit_changes(lab: Path, data_dir: Path, failure: Exception | None = None, *,
                 tick_succeeded: bool = False, no_network: bool = False) -> None:
    """Quiet on unchanged healthy state, including across process restarts."""
    store = lab / "continuous_evidence/state"
    old_path = data_dir / "cloud_event_state.json"
    previous = read_json(old_path) if old_path.exists() else {}
    latest = runtime.read_or(store / "latest.json", {})
    monitor_state = runtime.read_or(store / "metadata_monitor.json", {})
    health = runtime.read_or(store / "health.json", {})
    queue = latest.get("queue", [])
    queued = sorted({str(row.get("work_id")) for row in queue
                     if row.get("status") == "manual_review_required"})
    unknown = sorted({"pmid:" + str(row["pmid"])
                      for row in monitor_state.get("pending_identity_checks", []) if row.get("pmid")}
                     | {str(row.get("work_id")) for row in queue
                        if row.get("status") == "manual_identity_conflict" or row.get("identity_review_required") is True
                        or (row.get("status") == "manual_review_required" and not row.get("suggestions"))})
    monitor_failed = monitor_state.get("last_status") in (
        "failed_no_automatic_retry", "interrupted_no_automatic_retry"
    )
    failure_data = {
        "exception": type(failure).__name__ if failure and health.get("status") not in ("error", "input_error")
                     and not monitor_failed else None,
        "health_status": health.get("status"),
        "health_error": health.get("error"),
        "input_errors": health.get("input_errors", []),
        "monitor_status": monitor_state.get("last_status") if monitor_failed else None,
        "monitor_failure": monitor_state.get("last_error") if monitor_failed else None,
    }
    failed = bool(failure or health.get("status") in ("error", "input_error")
                  or monitor_failed)
    failure_key = hashlib.sha256(json.dumps(failure_data, sort_keys=True, ensure_ascii=False).encode()).hexdigest() if failed else None
    ready_version = previous.get("ready_model_version")
    suggestions_run = previous.get("suggestions_run_id")
    model_version = latest.get("model", {}).get("version")
    if tick_succeeded and health.get("status") in ("ok", "input_error") and isinstance(model_version, str):
        if model_version != ready_version:
            print(json.dumps({"at_utc": utc_now(), "event": "worker_ready",
                              "model_version": model_version,
                              "hypothesis_count": len(latest.get("hypotheses", [])),
                              "next_eligible_date_local": monitor_state.get("next_eligible_date_local"),
                              "network_enabled": not no_network,
                              "health_status": health.get("status"),
                              "clinical_cause_confirmed": False}, ensure_ascii=False, allow_nan=False), flush=True)
            ready_version = model_version
        run_id = latest.get("run_id")
        if isinstance(run_id, str) and run_id != suggestions_run:
            if queue:
                for row in queue:
                    suggestions = [
                        {"topic": s["topic"], "score": s["score"]}
                        for s in row.get("suggestions", [])
                        if isinstance(s, dict) and isinstance(s.get("topic"), str)
                        and type(s.get("score")) in (int, float) and math.isfinite(s["score"])
                    ]
                    print(json.dumps({"at_utc": utc_now(), "event": "topic_suggestions", "run_id": run_id,
                                      "work_id": str(row.get("work_id", "")),
                                      "title": str(row.get("title", "")), "suggestions": suggestions,
                                      "identity_review_required": bool(row.get("identity_review_required", False)),
                                      "clinical_cause_confirmed": False,
                                      "scope": "Public bibliographic title and unvalidated topic suggestions only."},
                                     ensure_ascii=False, allow_nan=False), flush=True)
            suggestions_run = run_id
    for event, values, old_key in (("new_metadata", queued, "queued_ids"), ("unknown_requires_review", unknown, "unknown_ids")):
        new_values = sorted(set(values) - set(previous.get(old_key, [])))
        if new_values:
            print(json.dumps({"at_utc": utc_now(), "event": event, "count": len(new_values),
                              "identifiers": new_values, "clinical_cause_confirmed": False}, ensure_ascii=False), flush=True)
    if failure_key and failure_key != previous.get("failure_key"):
        # Do not print helper stderr, query parameters, local paths or credentials.
        print(json.dumps({"at_utc": utc_now(), "event": "failure", "error_kind": type(failure).__name__ if failure else "reported_state_error",
                          "input_error_count": len(health.get("input_errors", [])),
                          "details": "Inspect persistent state; no automatic extra network attempt."}), flush=True)
    runtime.write_json(old_path, {"queued_ids": queued, "unknown_ids": unknown, "failure_key": failure_key,
                                 "ready_model_version": ready_version, "suggestions_run_id": suggestions_run})


def cycle(lab: Path, data_dir: Path, *, no_network: bool) -> bool:
    failure = None
    tick_succeeded = False
    try:
        tick_result = runtime.tick(lab)
        tick_succeeded = tick_result.get("status") in ("updated", "unchanged")
        if not no_network:
            monitor.poll_if_due(lab, duplicate=exported_identity_check)
    except Exception as error:
        failure = error
    write_deployment_state(lab, no_network=no_network, error_kind=type(failure).__name__ if failure else None)
    emit_changes(lab, data_dir, failure, tick_succeeded=tick_succeeded, no_network=no_network)
    return failure is None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(os.environ.get("EVAR_DATA_DIR", "/var/data")))
    parser.add_argument("--lab", type=Path, default=DEFAULT_LAB,
                        help="Exported virtual_lab directory; no project archives are needed")
    parser.add_argument("--once", action="store_true", help="One local cycle, then exit")
    parser.add_argument("--no-network", action="store_true", help="Do not call the metadata monitor or consume its scheduled slot")
    args = parser.parse_args(argv)
    lab, data_dir = args.lab.resolve(), args.data_dir.resolve()
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda _signal, _frame: stop.set())
    try:
        with service_lock(data_dir):
            prepare_layout(lab, data_dir)
            while not stop.is_set():
                ok = cycle(lab, data_dir, no_network=args.no_network)
                if args.once:
                    return 0 if ok else 1
                stop.wait(INTERVAL_SECONDS)
            write_deployment_state(lab, no_network=args.no_network, stopped=True)
        return 0
    except BlockingIOError:
        print(json.dumps({"at_utc": utc_now(), "event": "failure", "error_kind": "service_lock_busy"}), flush=True)
        return 75
    except Exception as error:
        print(json.dumps({"at_utc": utc_now(), "event": "failure", "error_kind": type(error).__name__,
                          "details": "Worker setup failed; persistent data were not reset."}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
