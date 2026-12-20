# Josh Boot Protocol — bootloader-side plan

The canonical frozen experimental ABI 0.1 specification lives with the Josh kernel in [JoshOS/docs/BOOT_ABI.md](https://github.com/joshuaparris-max/JoshOS/blob/main/docs/BOOT_ABI.md). This repository owns the producer, not a separate specification. See [producer ownership and historical ABI distinction](BOOT_ABI.md).

This document records the bootloader implementation responsibilities.

## Contract rule

JoshBootloader must not make the kernel depend on BIOS, UEFI, coreboot or any one firmware environment.

Firmware-specific information is converted into a common versioned structure before kernel entry.

## Current UEFI implementation

The original September entry-only scaffold has been superseded. [UEFI main](../boot/uefi/main.c) now loads ELF64, captures GOP and the memory map, fills ABI 0.1 metadata, exits boot services and transfers through [the x86-64 handoff stub](../boot/uefi/handoff.S). [Bootloader CI](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50580925785) passed the UEFI and recovery steps. The full pinned cross-repository conformance matrix and physical hardware acceptance are still separate gates.

## Bootloader implementation modules

Target conceptual split:

```text
firmware adapter
      ↓
block/filesystem
      ↓
boot config
      ↓
ELF loader
      ↓
platform memory/framebuffer discovery
      ↓
Josh Boot Protocol builder
      ↓
architecture hand-off
      ↓
kernel entry
```

## Proposed source boundaries

Eventually:

```text
boot/
  arch/x86_64/
  firmware/bios/
  firmware/uefi/
  fs/fat32/
  disk/
  elf/
  config/
  menu/
  protocol/
  recovery/
  security/
  diagnostics/
```

Names may change; responsibilities should not blur.

## Required invariants

Before jumping to kernel:

- kernel ELF validated;
- every loaded segment within allowed physical ranges;
- no critical segment overlap;
- stack valid;
- page tables valid;
- memory map captured at correct firmware lifecycle point;
- framebuffer validated;
- Boot Protocol magic/version set;
- required pointers physical/virtual semantics documented;
- optional fields marked absent explicitly;
- serial/diagnostic hand-off marker emitted.

## BIOS path

Translate:

- INT 13h/block reads → common storage abstraction;
- E820 → Josh memory map;
- VBE/framebuffer → common framebuffer if supported;
- ACPI scan → RSDP field.

## UEFI path

Translate:

- protocols/device handles → local boot-device discovery (ABI 0.1 has no portable UEFI device identity);
- GOP → common framebuffer;
- GetMemoryMap → common memory map;
- configuration tables → ACPI/SMBIOS;
- RNG/entropy is deferred: no entropy field exists in ABI 0.1.

Capture the final memory map and perform `ExitBootServices` correctly before transferring control.

## Compatibility strategy

During transition:

1. Limine path remains canonical reference.
2. Kernel adds internal boot abstraction.
3. JoshBootloader implements protocol v0.
4. QEMU test boots same kernel both ways.
5. compare normalised memory/framebuffer data.
6. only then make JoshBootloader a default development path.

## Remaining conformance tests (P0.08–P0.15)

Create fixtures for:

- smallest valid structure;
- future-minor-version structure;
- unknown optional flags;
- missing required field;
- invalid sizes;
- overlapping memory entries;
- invalid framebuffer pitch;
- absent optional fields;
- unsupported major version.

Both kernel and bootloader should test against the same fixture definitions where practical.
