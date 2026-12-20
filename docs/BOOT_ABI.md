# Josh boot ABI — producer ownership and frozen 0.1 contract

The canonical x86-64 wire specification is [JoshOS/docs/BOOT_ABI.md](https://github.com/joshuaparris-max/JoshOS/blob/main/docs/BOOT_ABI.md); the [20 December 2026 frozen baseline](https://github.com/joshuaparris-max/JoshOS/blob/1ead5c0ed9a1eac4167a5a96098faa2ee30110f2/docs/BOOT_ABI.md) is the immutable P0.07 reference. This repository does not maintain an independent competing specification.

JoshBIOS owns JoshFirmware, board initialisation, firmware setup/boot policy and JoshBootloader, including firmware adapters, ELF loading, boot metadata and bootstrap page tables. JoshOS owns the canonical native x86-64 kernel, wire specification, consumer adapter and post-handoff memory ownership. Changes to either side of the wire require coordinated cross-repository verification. The local 32-bit kernel is a regression payload only.

## Canonical x86-64 handoff (ABI 0.1)

Producer source: [boot/protocol.h](../boot/protocol.h). The ABI uses packed little-endian fixed-width integers: JoshBootInfo = 224 bytes, JoshMemoryMapEntry = 24 bytes, JoshFramebufferInfo = 48 bytes, all alignment 1. Major=0, minor=1, required flags=0x03. At entry RDI=0x544f4f4248534f4a, RSI=0x0030564f544f5250, RDX=identity-accessible physical boot-info address. Jump to the mapped virtual ELF entry; establish long mode, paging, stack and valid CPU state. BIOS and UEFI both use the 0–4 GiB bootstrap identity mapping. UEFI exits boot services before the final handoff.

Refer to the canonical specification for every field offset, address and lifetime rule, optional flag semantics and exact current validation limitations. Both exact headers were independently compiled with GCC and Clang in 32-bit and 64-bit modes; all eight layout checks passed. Kernel and loader source blob IDs: b5b559f0ebb32bb9c9cfc86203bc9806325a2e06 and 0d7055bf8af4194173a52085605a83039a2ed8b6 respectively. This freezes the current experimental layout, not future extension policy or production conformance. P0.08–P0.15 remain separate.

[BIOS and UEFI bootloader/recovery CI](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50580925785) passed its build-and-boot job. Coreboot and physical firmware verification are separate.

## Historical local 32-bit regression ABI (not the canonical protocol)

The following is the old local test payload convention, retained for historical/reference use only. It must never be confused with the x86-64 ABI 0.1 or used to infer its field offsets.

### Local v1 development ABI

The current legacy-BIOS development path passes a pointer in **EAX** to a packed `JoshBootInfo` structure located at physical address `0x7000`.

```c
typedef struct __attribute__((packed)) {
    uint32_t magic;         // "JOSH" / 0x48534f4a
    uint16_t version;       // 1
    uint16_t size;          // sizeof(JoshBootInfo)
    uint8_t  boot_drive;    // BIOS DL value
    uint8_t  firmware_type; // 1 = legacy BIOS
    uint16_t flags;
    uint32_t reserved;
} JoshBootInfo;
```

This is deliberately small. It proves that the bootloader and kernel communicate through a versioned contract rather than hidden assumptions.

The 32-bit EAX convention is not the x86-64 handoff. The old planned ABI growth is superseded by the actual canonical wire specification linked above.

## Phase 0 producer responsibilities

The canonical contract defines optional extension bits 6–15 and required extension bits 16–31. ABI 0.1 emits only defined presence flags. E820/EFI maps must not silently truncate or wrap; live bootstrap metadata, stacks and page tables stay reserved until kernel ownership. BIOS low memory is outside the PMM allocation range; UEFI loader data is conservatively reserved. No new wire fields are invented. EFI system-table, portable boot-device identity, entropy, modules, health and security fields are deferred versioned extensions.

JOSHBOOT_SOURCE and JOSHUEFI_SOURCE identify the loader source revision at entry; dirty builds are explicitly marked. Artifact SHA-256 is a separate identity, recorded with the kernel and reference firmware. The canonical specification defines failure codes and recovery responsibility. Preserve raw serial logs; BIOS errors halt or use configured fallback, UEFI errors return before handoff. Never treat a missing boot marker as successful. Physical firmware remains outside this acceptance.

Reference VM firmware is explicitly selected by the conformance harness: SeaBIOS through QEMU_BIOS and OVMF through its code image. Record SHA-256 for both ROMs and compare the kernel extracted from each boot disk with the built kernel. This is host-side provenance, not a guest trust/attestation claim.
