# Firmware CI acceleration — exact-input ROM reuse

Baseline: [run 50594359625](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50594359625) spent 738 seconds rebuilding coreboot (including its cross-compiler) and 240 seconds in QEMU boot/recovery tests, about 17 minutes total despite a roughly four-second normal boot.

Only successful main push builds may publish a verified ROM cache, after all coreboot integration and recovery gates pass. Main and manual runs continue rebuilding from pinned source. PRs may restore only the exact firmware input fingerprint, incorporating all firmware sources/configuration, the build workflow, cache helper, pinned coreboot revision, runner image and installed package versions, architecture and VGA ROM hash. No broad restore keys, no host compiler or executable cache, and no physical flashing. Cache misses or invalid contents cause a fresh build. The manifest records original source/run and exact file digests; these are integrity/provenance checks, not cryptographic attestation.

Current JoshOS kernel and JoshBootloader are rebuilt in every run; source prerequisite check, timing markers, actual boot, malformed config, recovery and rollback tests all remain mandatory. A cached ROM is used only inside QEMU; the cache does not certify a new bootloader/kernel pair. Firmware changes invalidate the key. Fresh main builds also provide ongoing reproducibility evidence.

## Measured result

The verified ROM cache was populated by successful main run [50597974950](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50597974950). PR #21 then ran with that cache:

| Lane | Cold reference | Warm result |
| --- | --- | --- |
| Coreboot integration | 1008s (16m48s), PR #16 [run 50596179088](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50596179088) | **231s (3m51s)**, [run 50599990248](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50599990248) |
| Build-and-boot | not cache-dependent | 295s (4m55s), same run |
| Boot ABI producer | not cache-dependent | 248s (4m8s), same run |

All gates passed. The measured warm coreboot lane is **4.4x faster** than the 1008s cold baseline (77% reduction) and below the 4–6 minute target. The coreboot build step (12m14s cold) is skipped on a cache hit; the remaining time is dependency setup, cache validation/restore, kernel and bridge builds, the happy-path boot and the failure/recovery fixtures.

The happy-path QEMU early-stop in PR #21 contributes to this result: the timing harness terminates the QEMU process group after all ordered markers are captured, with a 0.2s grace. The failure/recovery fixtures still use their fixed timeouts; early-terminating those is a possible follow-up, not a completed claim.

Cache key for the measured run: `coreboot-verified-rom-v1-b029b3d2ac2a72cf40eaa99ac750b2d12799cf414b96b4f73f6d8d459d30e594`. Cold runs remain full builds and remain mandatory verification. A cache hit is used only inside QEMU and is not attestation.
