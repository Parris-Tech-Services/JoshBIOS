#!/usr/bin/env python3
"""Reuse only an exact-input, previously accepted emulation ROM, never a host tool."""
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

FILES = ("coreboot-qemu.rom", "coreboot-cbfs.txt", "vga-optionrom.sha256")
REQUIRED_CBFS = ("bootorder", "etc/show-boot-menu", "pci1234,1111.rom")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def regular(path):
    return path.is_file() and not path.is_symlink()


def stage(build, key, source, run):
    assert re.fullmatch(r"[0-9a-f]{64}", key)
    assert re.fullmatch(r"[0-9a-f]{40}", source)
    assert re.fullmatch(r"[0-9]+", run)
    for name in FILES:
        if not regular(build / name):
            raise ValueError("Missing fresh firmware output: " + name)
    rom = build / FILES[0]
    if not rom.stat().st_size or not all(x in (build / FILES[1]).read_text() for x in REQUIRED_CBFS):
        raise ValueError("Incomplete ROM or CBFS")
    # Check the hash recorded by the fresh build, rather than merely hashing
    # a potentially changed output at cache publication time.
    if (build / "coreboot-qemu.rom.sha256").read_text().split()[0] != digest(rom):
        raise ValueError("Fresh build ROM checksum mismatch")
    cache = build / "coreboot-verified-cache"
    if cache.exists():
        shutil.rmtree(cache)
    cache.mkdir()
    for name in FILES:
        shutil.copyfile(build / name, cache / name)
    manifest = {"schema": 1, "key": key, "source": source, "run": run,
                "files": {name: digest(cache / name) for name in FILES}}
    (cache / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (build / "coreboot-cache-provenance.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def restore(build, key):
    cache = build / "coreboot-verified-cache"
    if cache.is_symlink() or not regular(cache / "manifest.json"):
        raise ValueError("No valid cache manifest")
    manifest = json.loads((cache / "manifest.json").read_text())
    if manifest.get("schema") != 1 or manifest.get("key") != key:
        raise ValueError("Firmware input mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", manifest.get("source", "")) or not re.fullmatch(r"[0-9]+", manifest.get("run", "")):
        raise ValueError("Missing build provenance")
    if set(manifest.get("files", {})) != set(FILES):
        raise ValueError("Unexpected cache file list")
    for name in FILES:
        if not regular(cache / name) or digest(cache / name) != manifest["files"][name]:
            raise ValueError("Cache checksum mismatch: " + name)
    if not (cache / FILES[0]).stat().st_size or not all(x in (cache / FILES[1]).read_text() for x in REQUIRED_CBFS):
        raise ValueError("Incomplete ROM or CBFS")
    for name in FILES:
        shutil.copyfile(cache / name, build / name)
    rom = (build / FILES[0]).resolve()
    (build / "coreboot-qemu.rom.sha256").write_text(f"{digest(rom)}  {rom}\n")
    (build / "coreboot-cache-provenance.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (build / "coreboot-build.log").write_text(
        f"Reused exact-input firmware ROM from successful main run {manifest['run']}, source {manifest['source']}.\n"
        "Current bootloader and kernel are rebuilt and all integration tests rerun.\n")
    return manifest


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["stage", "restore"])
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--source")
    p.add_argument("--run")
    a = p.parse_args()
    try:
        result = stage(a.build, a.key, a.source, a.run) if a.mode == "stage" else restore(a.build, a.key)
        print(json.dumps(result))
    except (OSError, ValueError, TypeError, KeyError, AssertionError) as error:
        p.exit(1, f"Firmware reuse rejected: {error}\n")
