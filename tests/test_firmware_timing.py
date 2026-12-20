import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import firmware_timing as timing


def check(lines, status, expected):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        fixture = "import sys; sys.stdout.buffer.write(%r); sys.exit(%d)" % (b"".join(lines), status)
        with contextlib.redirect_stdout(io.StringIO()):
            assert timing.capture([sys.executable, "-c", fixture], out) == expected
        report = json.loads((out / "firmware-timings.json").read_text())
        assert report["exit_status"] == status
        events = report["events"]
        if events:
            assert sum(e["delta_ns"] for e in events) == events[-1]["elapsed_ns"]
        assert (out / "coreboot-boot.log").read_bytes() == b"".join(lines)


def check_early_stop(lines):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        fixture = (
            "import sys, time; sys.stdout.buffer.write(%r); "
            "sys.stdout.buffer.flush(); time.sleep(30)"
            % b"".join(lines)
        )
        started = time.monotonic()
        with contextlib.redirect_stdout(io.StringIO()):
            assert timing.capture([sys.executable, "-c", fixture], out) is True
        elapsed = time.monotonic() - started
        assert elapsed < 5, elapsed
        report = json.loads((out / "firmware-timings.json").read_text())
        assert report["terminated_after_markers"] is True
        assert report["missing_in_order"] == []


lines = [(marker + "\r\n").encode() for marker in timing.MARKERS]
check(lines, 0, True)
check(lines, 124, True)
check(lines, 1, False)
check(lines[:-1], 124, False)
check(lines[:-1] + [b"JOSHOS_BOOT_OK_FAKE\n"], 0, False)
check(lines[::-1], 0, False)
check_early_stop(lines)
print("Firmware timing and ordered marker tests passed")
