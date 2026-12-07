"""Container memory for the CI "render-free" job: sample, then report and enforce a ceiling.

    python deploy/ci/memory_check.py sample <container> <out.json> &  # until <out.json>.stop
    python deploy/ci/memory_check.py report <container> <out.json> --limit-mib 450

``sample`` reads the container's cgroup v2 files every 0.5 s through ``docker exec`` and keeps
the peak *working set* (``memory.current`` minus ``inactive_file``: what ``docker stats`` shows
and what an OOM decision is about; page cache that the kernel can drop is left out).
``report`` adds the cgroup's own ``memory.peak`` (includes page cache, so an upper bound), the
``OOMKilled`` flag and the restart count, prints one summary line, writes it to the GitHub step
summary when there is one, and exits 1 if the working-set peak exceeds ``--limit-mib``, the
container was OOM-killed or restarted, or no sample was taken.

Standard library only. Research prototype - not for clinical diagnosis.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CGROUP = "/sys/fs/cgroup"
READ = f"cat {CGROUP}/memory.current; grep '^inactive_file ' {CGROUP}/memory.stat"


def _exec(container: str, command: str) -> str:
    return subprocess.run(
        ["docker", "exec", container, "sh", "-c", command],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    ).stdout


def working_set(container: str) -> int:
    """memory.current - inactive_file, in bytes."""
    lines = _exec(container, READ).split()
    current = int(lines[0])
    inactive = int(lines[2]) if len(lines) >= 3 else 0
    return max(current - inactive, 0)


def sample(container: str, out: Path) -> int:
    stop = out.with_name(out.name + ".stop")
    peak, n, last = 0, 0, 0
    while not stop.exists():
        try:
            last = working_set(container)
            peak, n = max(peak, last), n + 1
        except (subprocess.SubprocessError, ValueError, IndexError):
            pass  # not started yet, or briefly busy
        out.write_text(json.dumps({"peak_bytes": peak, "last_bytes": last, "samples": n}))
        time.sleep(0.5)
    return 0


def _inspect(container: str, fmt: str) -> str:
    return subprocess.run(
        ["docker", "inspect", "-f", fmt, container], capture_output=True, text=True, check=False
    ).stdout.strip()


def report(container: str, out: Path, limit_mib: float) -> int:
    data = json.loads(out.read_text()) if out.exists() else {"peak_bytes": 0, "samples": 0}
    mib = 2**20
    peak = data["peak_bytes"] / mib
    try:
        cgroup_peak = int(_exec(container, f"cat {CGROUP}/memory.peak").strip()) / mib
        cgroup = f"{cgroup_peak:.0f} MiB"
    except (subprocess.SubprocessError, ValueError):
        cgroup = "n/a (no memory.peak on this kernel)"
    oom = _inspect(container, "{{.State.OOMKilled}}") == "true"
    restarts = _inspect(container, "{{.RestartCount}}") or "0"
    limit = _inspect(container, "{{.HostConfig.Memory}}")
    limit_txt = f"{int(limit) / mib:.0f} MiB" if limit.isdigit() and int(limit) else "none"
    line = (
        f"working-set peak {peak:.0f} MiB (ceiling {limit_mib:.0f} MiB, container limit "
        f"{limit_txt}); cgroup memory.peak incl. page cache {cgroup}; "
        f"{data['samples']} samples; OOMKilled {oom}; restarts {restarts}"
    )
    print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"Render free profile memory: {line}\n")
    failed = []
    if not data["samples"]:
        failed.append("no memory samples")
    if peak > limit_mib:
        failed.append(f"working-set peak {peak:.0f} MiB > {limit_mib:.0f} MiB")
    if oom:
        failed.append("container was OOM-killed")
    if restarts not in ("", "0"):
        failed.append(f"container restarted {restarts} time(s)")
    for f in failed:
        print(f"FAIL: {f}", file=sys.stderr)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=("sample", "report"))
    ap.add_argument("container")
    ap.add_argument("out", type=Path)
    ap.add_argument("--limit-mib", type=float, default=450.0)
    args = ap.parse_args(argv)
    if args.action == "sample":
        return sample(args.container, args.out)
    return report(args.container, args.out, args.limit_mib)


if __name__ == "__main__":
    raise SystemExit(main())
