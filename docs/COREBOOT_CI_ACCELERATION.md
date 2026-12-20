# Firmware CI acceleration — exact-input ROM reuse

Baseline: [run 50594359625](https://github.com/Parris-Tech-Services/JoshBIOS/actions/runs/50594359625) spent 738 seconds rebuilding coreboot (including its cross-compiler) and 240 seconds in QEMU boot/recovery tests, about 17 minutes total despite a roughly four-second normal boot.

Only successful main push builds may publish a verified ROM cache, after all coreboot integration and recovery gates pass. Main and manual runs continue rebuilding from pinned source. PRs may restore only the exact firmware input fingerprint, incorporating all firmware sources/configuration, the build workflow, cache helper, pinned coreboot revision, runner image and installed package versions, architecture and VGA ROM hash. No broad restore keys, no host compiler or executable cache, and no physical flashing. Cache misses or invalid contents cause a fresh build. The manifest records original source/run and exact file digests; these are integrity/provenance checks, not cryptographic attestation.

Current JoshOS kernel and JoshBootloader are rebuilt in every run; source prerequisite check, timing markers, actual boot, malformed config, recovery and rollback tests all remain mandatory. A cached ROM is used only inside QEMU; the cache does not certify a new bootloader/kernel pair. Firmware changes invalidate the key. Fresh main builds also provide ongoing reproducibility evidence.

Expected saving on a warm PR cache: most of the 738-second compiler/ROM rebuild, less checkout and cache overhead. No measured speedup is claimed until an actual warm-cache PR run has passed. Cold runs remain full builds. Track actual warm/cold duration and preserve evidence in the workflow artifact.
