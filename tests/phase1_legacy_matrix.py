#!/usr/bin/env python3
"""Phase 1 legacy integration: real ELF bytes, real FAT32, real QEMU.

All mutations occur in disposable image copies. No host disk/device access.
Poll exact serial milestones instead of sleeping for the full timeout.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def variant(kernel, kind):
    image = bytearray(kernel)
    if image[:6] != b"\x7fELF\x02\x01":
        raise ValueError("canonical kernel is not little-endian ELF64")
    phoff = struct.unpack_from("<Q", image, 32)[0]
    phsize, phnum = struct.unpack_from("<HH", image, 54)
    if kind == "missing":
        raise ValueError("missing is a filesystem operation")
    if kind == "corrupt":
        image[0] = 0
    elif kind in ("pie", "relocatable"):
        struct.pack_into("<H", image, 16, 3 if kind == "pie" else 1)
    elif kind in ("dynamic", "interpreter"):
        # Preserve a valid executable load segment; an old parser would
        # simply ignore this unsupported non-PT_LOAD program header.
        header = next(phoff + i * phsize for i in range(phnum)
                      if struct.unpack_from("<II", image, phoff + i * phsize)[0] == 1
                      and not struct.unpack_from("<II", image, phoff + i * phsize)[1] & 1)
        struct.pack_into("<I", image, header, 2 if kind == "dynamic" else 3)
    elif kind == "allocated-relocation":
        shoff = struct.unpack_from("<Q", image, 40)[0]
        shsize, shnum = struct.unpack_from("<HH", image, 58)
        header = next(shoff + i * shsize for i in range(1, shnum)
                      if struct.unpack_from("<Q", image, shoff + i * shsize + 8)[0] & 2)
        struct.pack_into("<I", image, header + 4, 4)  # SHT_RELA, SHF_ALLOC retained
    elif kind == "staging-overlap":
        # The BIOS fixed physical base is 2 MiB. Shift the whole virtual
        # image by 14 MiB so it would overwrite its 16 MiB staging buffer.
        shift = 14 * 1024 * 1024
        struct.pack_into("<Q", image, 24, struct.unpack_from("<Q", image, 24)[0] + shift)
        for i in range(phnum):
            pos = phoff + i * phsize
            if struct.unpack_from("<I", image, pos)[0] == 1:
                struct.pack_into("<Q", image, pos + 16,
                                 struct.unpack_from("<Q", image, pos + 16)[0] + shift)
    else:
        raise ValueError(kind)
    return image


def ordered(lines, expected):
    i = 0
    for marker in expected:
        try:
            i = lines.index(marker, i) + 1
        except ValueError as exc:
            raise AssertionError(f"missing or out-of-order marker: {marker}") from exc


def execute_case(case, base, kernel_bytes, loader_source, kernel_source, evidence):
    name, ram, changes, accepted, rejects = case
    terminal = "JOSHOS_BOOT_OK" if accepted else "JOSHBOOT_ERROR_FILESYSTEM_LOAD"
    with tempfile.TemporaryDirectory(prefix="josh-phase1-") as tmp:
        tmp = Path(tmp)
        disk = tmp / "boot.img"
        shutil.copyfile(base, disk)
        run("build/josh-healthctl", "init", disk)
        media = f"{disk}@@1048576"
        for slot, kind in changes.items():
            fat_path = f"::/BOOT/JOSH/{slot}.ELF"
            if kind == "missing":
                run("mdel", "-i", media, fat_path)
            else:
                malformed = tmp / f"{slot}.elf"
                malformed.write_bytes(variant(kernel_bytes, kind))
                run("mcopy", "-o", "-i", media, malformed, fat_path)
        # Prove the intact fallback slot contains the exact canonical binary.
        if accepted and accepted not in changes:
            intact = tmp / "accepted.elf"
            run("mcopy", "-i", media, f"::/BOOT/JOSH/{accepted}.ELF", intact)
            if intact.read_bytes() != kernel_bytes:
                raise AssertionError(f"{name}: fallback kernel bytes differ")

        log = evidence / f"{name}.log"
        command = [
            "qemu-system-x86_64", "-accel", "tcg", "-machine", "pc",
            "-m", str(ram), "-nic", "user,model=e1000",
            "-drive", f"format=raw,file={disk}", "-boot", "c",
            "-display", "none", "-serial", f"file:{log}", "-monitor", "none",
            "-no-reboot",
        ]
        if os.environ.get("QEMU_BIOS"):
            command += ["-bios", os.environ["QEMU_BIOS"]]
        with (evidence / f"{name}.qemu.log").open("wb") as stderr:
            proc = subprocess.Popen(command, stdout=stderr, stderr=stderr)
            try:
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    lines = log.read_text(errors="replace").splitlines() if log.exists() else []
                    if terminal in lines:
                        # Keep observing a rejected image briefly: it must
                        # remain halted, not jump to the candidate afterwards.
                        if not accepted:
                            time.sleep(0.25)
                        break
                    if proc.poll() is not None:
                        raise AssertionError(f"{name}: QEMU exited {proc.returncode} before {terminal}")
                    time.sleep(0.05)
                else:
                    raise AssertionError(f"{name}: timeout waiting for {terminal}")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
        lines = log.read_text(errors="replace").splitlines()
        ordered(lines, [
            f"JOSHBOOT_SOURCE={loader_source}", "JOSHBOOT_CPU_LONG_MODE_OK",
            "JOSHBOOT_PARTITION_OK", "JOSHBOOT_FAT32_OK", "JOSHBOOT_CONFIG_OK",
            "JOSHBOOT_SLOT_CURRENT",
        ] + rejects)
        if accepted:
            slot = {"KERNEL": "CURRENT", "KRNLPrev".upper(): "PREVIOUS", "RECOVERY": "RECOVERY"}[accepted]
            ordered(lines, [
                f"JOSHBOOT_SLOT_{slot}", "JOSHBOOT_KERNEL_PATH_OK",
                "JOSHBOOT_KERNEL_FILE_LOADED", "JOSHBOOT_ELF64_DETECTED",
                "JOSHBOOT_HANDOFF_READY", "JOSHOS_KERNEL_ENTERED",
                f"JOSHOS_KERNEL_SOURCE={kernel_source}", "JOSHOS_BOOT_ADAPTER_OK",
                "JOSHOS_BOOT_LOADER=JoshBootloader BIOS", "JOSHOS_RSDP_OK",
                "JOSHOS_SMBIOS_OK", "JOSHOS_CMDLINE_OK",
                "JOSHOS_PAGING_OWNED_OK", "JOSHOS_BOOT_OK",
            ])
            if any(x.startswith(("JOSHBOOT_ERROR_", "JOSHOS_ERROR_")) for x in lines):
                raise AssertionError(f"{name}: error on accepted path")
            geometry = next(x for x in lines if re.fullmatch(r"JOSHBOOT_FRAMEBUFFER=[0-9a-f]{8}x[0-9a-f]{8}", x))
            width, height = (int(v, 16) for v in geometry.split("=")[1].split("x"))
            if not width or not height:
                raise AssertionError("invalid geometry")
        else:
            ordered(lines, ["JOSHBOOT_ERROR_KERNEL_CANDIDATES", terminal])
            if any(x in lines for x in ("JOSHBOOT_HANDOFF_READY", "JOSHOS_KERNEL_ENTERED", "JOSHOS_BOOT_OK")):
                raise AssertionError(f"{name}: rejected image reached handoff")
            width = height = None
        result = {"case": name, "ram_mib": ram, "mutations": changes,
                  "accepted_slot": accepted, "framebuffer": [width, height],
                  "serial_sha256": digest(log), "status": "pass"}
        print(f"PHASE1 PASS {name} ({ram} MiB, {width}x{height})", flush=True)
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--kernel", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    kernel = args.kernel.resolve()
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    kernel_bytes = kernel.read_bytes()
    kernel_source = subprocess.check_output(["git", "-C", str(kernel.parents[2]), "rev-parse", "HEAD"], text=True).strip()
    loader_source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    base = Path("build/joshbios-joshos.img")
    run("make", f"JOSHOS_KERNEL={kernel}", "bridge-image")
    run("make", "BUILD=build/phase1-vbe", "STAGE2_ASFLAGS=-DJOSH_TEST_VBE_640",
        f"JOSHOS_KERNEL={kernel}", "bridge-image")
    alt = Path("build/phase1-vbe/joshbios-joshos.img")
    fallback = ["JOSHBOOT_FALLBACK_PREVIOUS", "JOSHBOOT_SLOT_PREVIOUS"]
    cases = [
        ("ram128", 128, {}, "KERNEL", []),
        ("ram512", 512, {}, "KERNEL", []),
        ("vbe640", 256, {}, "KERNEL", []),
        ("missing-current", 256, {"KERNEL": "missing"}, "KRNLPREV", ["JOSHBOOT_REJECT_KERNEL_PATH"] + fallback),
        ("corrupt-current", 256, {"KERNEL": "corrupt"}, "KRNLPREV", ["JOSHBOOT_REJECT_ELF64"] + fallback),
        ("staging-overlap", 256, {"KERNEL": "staging-overlap"}, "KRNLPREV", ["JOSHBOOT_REJECT_KERNEL_RANGE"] + fallback),
    ]
    for kind in ("pie", "relocatable", "dynamic", "interpreter", "allocated-relocation"):
        cases.append((kind + "-current", 256, {"KERNEL": kind}, "KRNLPREV",
                      ["JOSHBOOT_REJECT_RELOCATION_MODEL"] + fallback))
    cases += [
        ("all-unsupported", 256, {"KERNEL": "pie", "KRNLPREV": "dynamic", "RECOVERY": "interpreter"}, None,
         ["JOSHBOOT_REJECT_RELOCATION_MODEL"] + fallback +
         ["JOSHBOOT_REJECT_RELOCATION_MODEL", "JOSHBOOT_FALLBACK_RECOVERY",
          "JOSHBOOT_SLOT_RECOVERY", "JOSHBOOT_REJECT_RELOCATION_MODEL"]),
        ("all-missing", 256, dict.fromkeys(("KERNEL", "KRNLPREV", "RECOVERY"), "missing"), None,
         ["JOSHBOOT_REJECT_KERNEL_PATH"] + fallback +
         ["JOSHBOOT_REJECT_KERNEL_PATH", "JOSHBOOT_FALLBACK_RECOVERY",
          "JOSHBOOT_SLOT_RECOVERY", "JOSHBOOT_REJECT_KERNEL_PATH"]),
        ("all-corrupt", 256, dict.fromkeys(("KERNEL", "KRNLPREV", "RECOVERY"), "corrupt"), None,
         ["JOSHBOOT_REJECT_ELF64"] + fallback +
         ["JOSHBOOT_REJECT_ELF64", "JOSHBOOT_FALLBACK_RECOVERY",
          "JOSHBOOT_SLOT_RECOVERY", "JOSHBOOT_REJECT_ELF64"]),
    ]
    results = []
    for case in cases:
        results.append(execute_case(case, alt if case[0] == "vbe640" else base,
                                    kernel_bytes, loader_source, kernel_source, evidence))
    if results[0]["framebuffer"] == results[2]["framebuffer"] or results[2]["framebuffer"] != [640, 480]:
        raise AssertionError("alternate VBE test did not exercise a distinct 640x480 framebuffer")
    report = {"loader_source": loader_source, "kernel_source": kernel_source,
              "kernel_sha256": hashlib.sha256(kernel_bytes).hexdigest(),
              "normal_stage2_sha256": digest("build/stage2.bin"),
              "alternate_stage2_sha256": digest("build/phase1-vbe/stage2.bin"),
              "cases": results}
    (evidence / "matrix.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PHASE1 LEGACY MATRIX PASS {len(results)}/{len(cases)}", flush=True)


if __name__ == "__main__":
    main()
