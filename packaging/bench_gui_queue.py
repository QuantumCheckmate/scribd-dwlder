"""Measure queue interactions offline in fresh Tk processes, one at a time.

Run with a visible desktop or Xvfb. See --help for the A01 comparison.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve()
ROWS = (500, 1000)
HEARTBEAT_MS = 10
INPUT_MS = 25
SETTLE_MS = 450
LAUNCH_WAIT_S = 20
CASES = ("selection", "folder", "language", "status", "status_with_filter", "search",
         "folder_with_search", "log_filter", "launch_validation")


def _require(condition, description):
    if not condition:
        raise RuntimeError(f"Benchmark fixture failed: {description}")


def _phase(root, actions, probes, *, ready=None):
    """Capture callback and idle timings plus heartbeat gaps in the actual event loop."""
    before = probes.copy()
    callbacks, idle, gaps, errors = [], [], [], []
    heartbeat = None
    last = started = time.perf_counter()

    def beat():
        nonlocal last, heartbeat
        now = time.perf_counter()
        gaps.append((now - last) * 1000)
        last = now
        heartbeat = root.after(HEARTBEAT_MS, beat)

    def finish():
        if ready is None or ready():
            root.after(SETTLE_MS, root.quit)
        elif time.perf_counter() - started > LAUNCH_WAIT_S:
            raise RuntimeError("Offline worker did not start after validating destinations")
        else:
            root.after(HEARTBEAT_MS, finish)

    def run(index):
        if index == len(actions):
            finish()
            return
        start = time.perf_counter()
        actions[index]()
        callbacks.append((time.perf_counter() - start) * 1000)

        def reached_idle():
            idle.append((time.perf_counter() - start) * 1000)
            root.after(INPUT_MS, run, index + 1)

        root.after_idle(reached_idle)

    def report(_kind, exc, traceback):
        errors.append(exc.with_traceback(traceback))
        root.quit()

    with patch.object(root, "report_callback_exception", report):
        heartbeat = root.after(HEARTBEAT_MS, beat)
        root.after(0, run, 0)
        try:
            root.mainloop()
        finally:
            root.after_cancel(heartbeat)
    if errors:
        raise errors[0]
    _require(len(idle) == len(actions) and gaps, "the event loop ran every action and heartbeat")
    return {
        "callback_ms": callbacks, "idle_ms": idle, "heartbeat_gaps_ms": gaps,
        "fixture_fs_calls": dict(probes - before),
    }


def _fixture(folder, count):
    import pymupdf

    shared, saved = folder / "shared", folder / "saved"
    shared.mkdir()
    saved.mkdir()
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 50), "Offline benchmark fixture")
        data = pdf.tobytes()
    queue = []
    for index in range(1, count + 1):
        status = ("Pending", "Done", "Failed", "Cancelled")[(index - 1) % 4]
        title = "Rare" if index % 10 == 0 else "Common"
        row = {
            "id": index, "status": status,
            "url": f"https://www.scribd.com/document/{700000 + index}/Bench-{title}-{index}",
        }
        if status == "Done":
            path = saved / f"fixture-{index:04}.pdf"
            path.write_bytes(data)
            row.update(result_path=str(path), page_count=1)
        elif status == "Pending" and index % 8 == 1:
            row["custom_dir"] = str(folder / f"destination-{index:04}")
        queue.append(row)
    config = folder / "settings.json"
    config.write_text(json.dumps({
        "queue": queue, "shared_folder": str(shared), "language": "en", "theme": "light",
        "preferences": {"clipboard": False, "summary": "never"},
    }), encoding="utf-8")
    return config


def _measure(app, root, folder, count, probes):
    from scribd_dwlder.gui_state import BatchCancelledEvent, ItemProgressEvent, ItemStatusEvent

    rows = list(app.tasks)
    pending = [row for row in rows if row.status == "Pending"]
    saved_ids = [str(row.id) for row in rows if row.status == "Done"]
    all_ids = tuple(str(row.id) for row in rows)
    tree = app.tree
    _require(len(all_ids) == count and tree.get_children() == all_ids, "queue restored in order")
    _require(len(saved_ids) == count // 4, "saved fixture PDFs are available")

    def phase(*actions, **kwargs):
        return _phase(root, actions, probes, **kwargs)

    def show_rows(ids):
        expected = tuple(map(str, ids))
        _require(tree.get_children() == expected, f"queue has {len(expected)} expected visible rows")

    result = dict.fromkeys(CASES)
    one, two, three = saved_ids[:3]
    selections = ((one,), (one, two), (), (two,), (two, three), ())
    result["selection"] = phase(*(lambda ids=ids: tree.selection_set(*ids) for ids in selections))
    _require(not tree.selection(), "selection cleared")

    typed = "typed-folder"
    paths = [str(folder / typed[:i]) for i in range(1, len(typed) + 1)]

    def type_folder():
        return phase(*(lambda path=path: app.shared_folder_var.set(path) for path in paths))

    result["folder"] = type_folder()
    _require(app.shared_folder_var.get() == paths[-1], "shared destination edited")
    app.shared_folder_var.set(str(folder / "shared"))

    result["language"] = phase(*(lambda code=code: app.set_language(code)
                                 for code in ("de", "fr", "ro", "en")))
    _require(app.language == "en", "language changes reached the application")
    show_rows(all_ids)

    def dispatch(events):
        for event in events:
            app.queue.put(event)
        app._dispatch_events()

    def status_workload(running, *, filtered=False):
        run_id = app._run_id + 1
        app._run_id = run_id
        app.run_task_ids = [row.id for row in running]
        app.item_cancel_events = {row.id: threading.Event() for row in running}
        app._set_busy(True)
        started = [ItemStatusEvent(run_id, row.id, "started") for row in running]
        progressing = [ItemProgressEvent(run_id, row.id, 50, "rendering") for row in running]
        events = started + progressing
        sample = phase(*(lambda batch=events[index:index + 8]: dispatch(batch)
                         for index in range(0, len(events), 8)))
        _require(all(row.status == "Running" and row.progress == 50 for row in running),
                 "all status/progress events applied")
        if filtered:
            show_rows(row.id for row in running)
        dispatch((BatchCancelledEvent(run_id),))
        _require(not app.busy, "synthetic run ended")
        if filtered:
            show_rows(())
        return sample

    result["status"] = status_workload(pending[:32])

    if hasattr(app, "queue_search_var"):
        app._set_queue_filter("active")
        result["status_with_filter"] = status_workload(pending[32:64], filtered=True)
        app._set_queue_filter("all")
        query = ("b", "be", "bench", "bench r", "bench ra", "bench rar", "bench rare")
        result["search"] = phase(*(lambda value=value: app.queue_search_var.set(value)
                                   for value in query))
        show_rows(row.id for row in rows if row.id % 10 == 0)
        app.queue_search_var.set(typed)
        result["folder_with_search"] = type_folder()
        show_rows(row.id for row in rows if row.result_path is None and row.custom_dir is None)
        app.queue_search_var.set("")
        root.update()
        show_rows(all_ids)
    app.shared_folder_var.set(str(folder / "shared"))

    if hasattr(app, "activity_errors_check"):
        app._clear_log()
        for row in rows:
            app._append_log(f"Benchmark event {row.id:04}",
                            "error" if row.id % 4 == 0 else "success",
                            run_id=(row.id - 1) % 3 + 1, task_id=row.id)
        if not app.activity_visible:
            app.activity_toggle_btn.invoke()
        root.update()
        toggle = app.activity_errors_check.invoke
        result["log_filter"] = phase(toggle, toggle, toggle, toggle, toggle)
        lines = app.log_text.get("1.0", "end-1c").splitlines()
        _require(len(lines) == count // 4 and all("Benchmark event" in line for line in lines),
                 "Activity shows only the fixture errors")
        toggle()

    launch = pending[-24:]
    worker_started = threading.Event()
    marks = []

    def start():
        marks.append(time.perf_counter())
        app._start_tasks(launch)

    def offline_worker(*_args, **_kwargs):
        marks.append(time.perf_counter())
        worker_started.set()

    with patch.object(app, "_worker", offline_worker):
        result["launch_validation"] = phase(start, ready=worker_started.is_set)
    _require(app.run_task_ids == [row.id for row in launch], "fake worker got the intended batch")
    result["launch_validation"]["worker_ready_ms"] = (marks[-1] - marks[0]) * 1000
    dispatch((BatchCancelledEvent(app._run_id),))
    _require(not app.busy, "offline launch cleaned up")
    return result


def _trial(source, folder, count, delay_ms):
    sys.path.insert(0, str(source))
    from scribd_dwlder.gui import application

    _require(Path(application.__file__).is_relative_to(source), "GUI imported from requested source")
    os.environ["SCRIBD_CONFIG_PATH"] = str(_fixture(folder, count))
    root = application.tk.Tk()
    probes = Counter()
    lock = threading.Lock()
    tk_thread = threading.get_ident()

    def simulate(operation, name):
        def access(path, *args, **kwargs):
            if path.is_relative_to(folder):
                thread = "tk" if threading.get_ident() == tk_thread else "worker"
                with lock:
                    probes[f"{thread}_{name}"] += 1
                if delay_ms:
                    time.sleep(delay_ms / 1000)
            return operation(path, *args, **kwargs)

        return access

    def forbid_dialog(*args, **_kwargs):
        raise RuntimeError(f"Unexpected benchmark dialog: {args}")

    try:
        with (patch.object(application.ScribdDownloaderGUI, "_prefill_from_clipboard"),
              patch.object(application.messagebox, "showerror", forbid_dialog),
              patch.object(application.messagebox, "showwarning", forbid_dialog),
              patch.object(application.messagebox, "showinfo", forbid_dialog)):
            app = application.ScribdDownloaderGUI(root)
            root.geometry("1080x760+0+0")
            root.update()
            # Count and delay real Path calls only on this trial's fixture paths.
            with (patch.object(Path, "stat", simulate(Path.stat, "stat")),
                  patch.object(Path, "mkdir", simulate(Path.mkdir, "mkdir"))):
                phases = _measure(app, root, folder, count, probes)
            return {"tk": str(root.tk.call("info", "patchlevel")), "phases": phases}
    finally:
        root.destroy()


def _git(source, *arguments):
    return subprocess.check_output(
        ["git", "-C", str(source), *arguments], env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )


def _positive(value):
    integer = int(value)
    if integer < 1:
        raise argparse.ArgumentTypeError("expected an integer greater than zero")
    return integer


def _nonnegative(value):
    integer = int(value)
    if integer < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return integer


def _delay(value):
    integer = _nonnegative(value)
    if integer > 50:
        raise argparse.ArgumentTypeError("expected a storage delay from 0 to 50 ms")
    return integer


def _print_summary(label, count, delay, trials):
    print(f"\n{label} | {count} rows | Path delay {delay} ms")
    print("phase                    idle median/max ms   worst heartbeat ms   max callback ms")
    for name in CASES:
        measured = [trial["phases"][name] for trial in trials]
        if measured[0] is None:
            print(f"{name:24} unavailable")
            continue
        idle = statistics.median(statistics.median(row["idle_ms"]) for row in measured)
        worst_idle = max(max(row["idle_ms"]) for row in measured)
        gap = max(max(row["heartbeat_gaps_ms"]) for row in measured)
        callback = max(max(row["callback_ms"]) for row in measured)
        print(f"{name:24} {idle:8.2f}/{worst_idle:<8.2f} {gap:15.2f} {callback:17.2f}")
    launch = [trial["phases"]["launch_validation"]["worker_ready_ms"] for trial in trials]
    print(f"launch to fake worker median/max ms {statistics.median(launch):.2f}/{max(launch):.2f}")


def _run(options):
    source = options.checkout.resolve()
    with tempfile.TemporaryDirectory(prefix="scribd-gui-bench-") as temporary:
        scratch = Path(temporary).resolve()
        revisions = {"checkout": {
            "revision": _git(source, "rev-parse", "HEAD").decode().strip(),
            "package_status": _git(source, "status", "--porcelain", "--", "scribd_dwlder").decode().splitlines(),
        }}
        # Keep the exact same working sources in every subprocess, even when
        # the live checkout is edited while a long comparison is running.
        candidate = scratch / "checkout"
        shutil.copytree(source / "scribd_dwlder", candidate / "scribd_dwlder",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        sources = {"checkout": candidate}
        if options.baseline_ref:
            revision = _git(source, "rev-parse", "--verify", "--end-of-options",
                            f"{options.baseline_ref}^{{commit}}").decode().strip()
            baseline = scratch / "baseline"
            archive = _git(source, "archive", "--format=zip", revision, "scribd_dwlder")
            with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                bundle.extractall(baseline)
            sources["baseline"] = baseline
            revisions["baseline"] = {"revision": revision, "package_status": []}
        report = {
            "revisions": revisions, "python": sys.version, "system": platform.platform(),
            "heartbeat_ms": HEARTBEAT_MS, "input_spacing_ms": INPUT_MS, "settle_ms": SETTLE_MS,
            "repeats": options.repeats, "warmups": options.warmups, "timeout_s": options.timeout,
            "trials": [],
        }
        print(json.dumps(revisions), flush=True)
        for count in options.rows:
            for delay in options.delay_ms:
                measured = {label: [] for label in sources}
                for index in range(options.warmups + options.repeats):
                    order = tuple(sources)
                    for label in order if index % 2 == 0 else reversed(order):
                        warmup = index < options.warmups
                        print(label, count, f"{delay} ms", "warmup" if warmup else "trial",
                              index + 1, flush=True)
                        with tempfile.TemporaryDirectory(dir=scratch, prefix="trial-") as trial_dir:
                            child = subprocess.run(
                                [sys.executable, str(HERE), "--child", str(sources[label]),
                                 trial_dir, str(count), str(delay)],
                                cwd=sources[label], capture_output=True, text=True,
                                timeout=options.timeout, check=False,
                            )
                        if child.returncode:
                            raise RuntimeError(f"GUI benchmark failed ({label}, {count}, {delay} ms)\n"
                                               f"{child.stderr}{child.stdout}")
                        trial = json.loads(child.stdout)
                        if not warmup:
                            trial.update(source=label, rows=count, delay_ms=delay,
                                         trial=index + 1 - options.warmups)
                            measured[label].append(trial)
                            report["trials"].append(trial)
                for label, trials in measured.items():
                    _print_summary(label, count, delay, trials)
        if options.report:
            options.report.parent.mkdir(parents=True, exist_ok=True)
            options.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            print(f"\nSaved measurements to {options.report}")


def main():
    if sys.argv[1:2] == ["--child"]:
        source, folder, rows, delay = sys.argv[2:]
        print(json.dumps(_trial(Path(source), Path(folder), int(rows), int(delay))))
        return
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Use --baseline-ref cfb52dc to compare A01. New controls are unavailable on A01. "
               "No network access, browser or real downloads are used.",
    )
    parser.add_argument("--checkout", type=Path, default=HERE.parent.parent,
                        help="Git checkout to benchmark (default: this repository)")
    parser.add_argument("--baseline-ref", help="compare a local Git revision in a temporary source tree")
    parser.add_argument("--rows", nargs="+", type=int, choices=ROWS, default=ROWS)
    parser.add_argument("--delay-ms", nargs="+", type=_delay, default=(0, 5),
                        help="per fixture Path.stat and Path.mkdir call (default: 0 5)")
    parser.add_argument("--repeats", type=_positive, default=3,
                        help="measured trials per cell (default: 3)")
    parser.add_argument("--warmups", type=_nonnegative, default=1,
                        help="discarded trials per cell (default: 1)")
    parser.add_argument("--timeout", type=_positive, default=120,
                        help="seconds allowed per Tk subprocess (default: 120)")
    parser.add_argument("--report", type=Path, help="write raw samples and revision metadata as JSON")
    _run(parser.parse_args())


if __name__ == "__main__":
    main()
