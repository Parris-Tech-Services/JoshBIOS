"""Timestamp serial evidence from the QEMU process using a host monotonic clock."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


MARKERS = (
    "coreboot", "JOSHBOOT_PARTITION_OK", "JOSHBOOT_FAT32_OK",
    "JOSHBOOT_HANDOFF_READY", "JOSHOS_BOOT_ADAPTER_OK", "JOSHOS_BOOT_OK",
)


def _stop_after_markers(child):
    """Let a naturally exiting child finish, then stop its process group."""
    if child.poll() is not None:
        return False
    try:
        child.wait(timeout=0.2)
        return False
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        return False
    try:
        child.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
    return True


def capture(command, output):
    start = time.monotonic_ns()
    events = []
    previous = start
    terminated = False
    with (output / "coreboot-boot.log").open("wb") as log:
        with subprocess.Popen(command, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT,
                              start_new_session=True) as child:
            for line in child.stdout:
                log.write(line)
                if len(events) == len(MARKERS):
                    continue
                marker = MARKERS[len(events)]
                flags = re.IGNORECASE if not events else 0
                if re.search(rb"\b" + marker.encode() + rb"\b", line, flags):
                    now = time.monotonic_ns()
                    events.append({"marker": marker, "elapsed_ns": now - start,
                                   "delta_ns": now - previous})
                    previous = now
                    if len(events) == len(MARKERS):
                        terminated = _stop_after_markers(child)
    report = {"clock": "host_monotonic_ns", "exit_status": child.returncode,
              "terminated_after_markers": terminated,
              "events": events, "missing_in_order": MARKERS[len(events):]}
    (output / "firmware-timings.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return (not report["missing_in_order"] and
            (terminated or child.returncode in (0, 124)))


if __name__ == "__main__":
    sys.exit(0 if capture(sys.argv[1:], Path("build")) else 1)
