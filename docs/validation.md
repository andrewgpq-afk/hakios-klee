# Validation

## 2026-12-11 — the kernel's own tools accept this package

In a checkout of `oosexgang/hakios-xnu-kernel` at `f6255b6` (branch `common`), on Ubuntu (WSL2, clang 21.1.8,
Python 3.14.4):

``
$ python3 tools/device.py add --from /mnt/c/Users/User/klee-port/hakios-klee
arch/arm64/boot/dts/klee: from /mnt/c/Users/User/klee-port/hakios-klee
next: tools/boards.py status klee; the builds make their tables themselves

$ python3 tools/boards.py check
3 boards, 3 SoCs: ok

$ python3 tools/device.py list
klee           mt6899     POCO X8 Pro    [from /mnt/c/Users/User/klee-port/hakios-klee]
``

`tools/boards.py status klee` then reports what this board can and cannot turn on:

``
klee: POCO X8 Pro (mt6899)

  loader             known by its framebuffer
  backlight          the picture is darkened in software
  thermal            no thermal { } section: needs thermal { } and cpufreq { } or scmi-perf { } in soc.dtsi first
  rtc                no rtc { } section: the time is not read from the PMIC; needs spmi { } in soc.dtsi first
  ...
``

This proves the package is structurally valid — nothing more. **It has not been built, flashed or booted on klee.**
The feature list is still Qualcomm-shaped (`cpufreq-epss`, `rpmh`, `adreno`, `wcn6750`): the MediaTek blocks that klee
actually needs (`spmi`, `pins`, `clocks`, `display`, `thermal`) are not described in `soc.dtsi` yet, and several of those
drivers do not exist for MTK in the kernel at all.

## 2026-12-11 — `fastboot boot` is not implemented on klee's LK

``
$ fastboot boot images/boot_a.img
Sending 'boot.img' (65536 KB)                      OKAY [  1.411s]
Booting                                            FAILED (remote: 'unknown command')
``

The image downloads and the command is rejected: this is a missing fastboot command, not a lock refusal. The port
therefore goes to slot `b` and Android stays on slot `a`.

## 2026-12-11 — partition backups

21 partitions read through root (KernelSU) before any write: `boot_a/b`, `init_boot_a/b`, `vendor_boot_a/b`, `dtbo_a/b`,
`vbmeta_a/b`, `vbmeta_system_a/b`, `vbmeta_vendor_a/b`, `lk_a/b`, `preloader_raw_a/b`, `nvram`, `nvdata`, `persist`
(576 MB, SHA-256 manifest). Kept outside the repository.

## 2026-12-11 — loader identity, U-Boot and the slot-B images

The iOS 27.2 (24B119) device tree was taken from the owner's IPSW
(`iPhone13,2,iPhone13,3_27.2_24B119_Restore.ipsw`, `d53gap`) and decoded to `~/ios27/DeviceTree.bin`; it stays
local, outside the repository. The loader rebuilt with it (97,280 bytes, no placeholder warning).

`make phone` for klee then produced:

`
kernel   mach.development.bcm2837   19,489,560 bytes
loader   loader.efi                     97,280 bytes
payload  klee.payload               19,587,160 bytes (XNUP)
`

U-Boot `v2026.07` at `ece349ade2973e220f524ce59e59711cc919263f`, with the klee profile:

`
u-boot.bin    395,896 bytes  (AArch64 ARMd header)
u-boot.dtb      6,256 bytes  (framebuffer 0xfc990000, 1268x2756, stride 0x1400; 3 DRAM banks)
`

`tools/mkimages.py` packed the two slot-B images, Android boot image **v4** like the phone's own boot_a:

`
boot.img       7,208,960 bytes  SHA256 3a1c63479998e39edc386d78fc0b77ad7472a0af28e8ae7d12da2e3c16c171e1
init_boot.img  7,020,544 bytes  SHA256 dd0fa08424912066a4188fe6663030fe65567566113fc8123dff15063566e93c
`

Verified host-side: the gzip kernel expands to exactly `u-boot.bin` (ARMd at 0x38) plus the 6,256-byte DTB, and
both HKUB entries (`payload.gz` 6,911,796 bytes, `loader` 97,280 bytes) have correct CRC-32. `init_boot.img` is
below the 8 MiB partition. **This section is host-side only; the first slot-B flash is recorded below.**

## 2026-12-11 — the blocker is a missing AVB footer, not LK enforcement

The first slot-B flash booted nothing. `tools/mkimages.py` wrote `boot.img` and `init_boot.img` as plain Android
boot images and stopped there — neither has an AVB footer. `lk_b` then logged, in `expdb`:

``
avb_slot_verify.c:888: ERROR: vbmeta_b: Public key used to sign data rejected.
avb_slot_verify.c:790: ERROR: boot_b: Error verifying vbmeta image: invalid vbmeta header
[PROFILE] ::: load boot image takes 4 ms
``

U-Boot never ran (`load boot image takes 4 ms`; a normal boot is 326 ms). The second line is the fatal one: the
`boot` chain descriptor in `vbmeta_b` points at the partition, and the tail of the partition no longer contains a
parseable vbmeta.

The read-only backups taken before the flash show what slot B held and what this device already boots:

| partition | bytes | SHA-256 |
| --- | ---: | --- |
| `boot_b` | 67,108,864 | `26c154956169aef4d155e4a7ddeb44f96de1f6ad530aca8ff300d238e57fb340` |
| `init_boot_b` | 8,388,608 | `db0dbea75c5c7170897ba44f58464d0b8194900becc8c487adb99861bb7d1ce0` |
| `vbmeta_b` | 8,388,608 | `e335b17197c76d95055c8ce177e25960eae5a09412f0e0ea9081d78aaf0eb06c` |

`boot_b` is a 64 MiB Android boot v4 image whose kernel is the LZ4 U-Boot payload; `init_boot_b` is an 8 MiB image
whose ramdisk is the HKUB container. Both carry a `SHA256_RSA4096` AVB hash footer made with the AOSP test key
(`testkey_rsa4096.pem`, public-key SHA-1 `2597c218aae470a130f61162feaae70afd97f011`):

``
$ avbtool info_image --image boot_b.img
Footer version:           1.0
Image size:               67108864 bytes
Original image size:      262144 bytes
VBMeta offset:            262144
VBMeta size:              2240 bytes
Algorithm:                SHA256_RSA4096
Descriptors:
    Hash descriptor:
      Image Size:            262144 bytes
      Partition Name:        boot
``

These exact bytes were on slot B before this flash, and the local prior workspace records that chain booting to
checkpoint 91 (its captured pstore console contains `--- pstore: checkpoint 88 ---`,
`hakios: execve(/sbin/launchd) returned 0` and `--- pstore: checkpoint 91 ---`). `vbmeta_b` was never written — its
SHA-256 still matches the pre-flash baseline above. So `lk_b` is not rejecting the *key*: the device is unlocked and
was already booting test-key-signed images. It rejects a boot image whose chained vbmeta is missing or malformed.

Correction to the earlier note in this file: the failure was not "stock `lk_b` enforces OEM AVB". The images simply
lacked a footer. Rebuilding both with `avbtool add_hash_footer --partition_size` (64 MiB for `boot`, 8 MiB for
`init_boot`) and the same test key reproduces the shape the phone has already booted. That is the next step and it
involves no `lk`, `preloader` or `vbmeta` write.

## 2026-12-11 — slot-B readback, and signed images from `mkimages.py --avb`

Read back from the phone after the failed flash (root, read-only; on-device hashes re-checked locally):

| partition | full-partition SHA-256 | content |
| --- | --- | --- |
| `boot_b` | `c4385d5972b0589de9ecb65611fa49f95465bfe079e9cc2213bfaa86e13fe690` | this repo's footer-less `boot.img` (first 7,208,960 bytes) + the old proven footer still at the partition tail |
| `init_boot_b` | `ea0928cc9a81e0febfc08750e0ec9c8a23db6eb21555f09305a59793493ec563` | this repo's footer-less `init_boot.img` (first 7,020,544 bytes) + the old proven tail |
| `vbmeta_b` | `e335b17197c76d95055c8ce177e25960eae5a09412f0e0ea9081d78aaf0eb06c` | unchanged from the pre-flash baseline |

So two things were wrong with the first flash, not one: the images had no footer, **and** flashing a short file did
not erase the partition tail, so the stale footer from the previously installed chain still sat at the end pointing
into unrelated bytes. A correct image must be partition-sized with its own footer at the end. (The `expdb` LK log's
last slot-B attempts are the two `invalid vbmeta header` failures at `load boot image takes 6 ms`; the Android
pstore rings were overwritten by Android's next boot, as before, so no XNU log survives from those attempts.)

`tools/mkimages.py` now does this itself with `--avb` (adds the `SHA256_RSA4096` test-key hash footer and pads to
the partition size). Rebuilt host-side from the same U-Boot/payload inputs — the plain image parts are unchanged
(SHA-256 `3a1c6347…` / `dd0fa084…`), the signed files are:

``
boot.img       67,108,864 bytes  SHA256 d210c07820c754fbabcd21524bb687b7115cbb9066610f5f333d2775d8c671df
init_boot.img   8,388,608 bytes  SHA256 271cec733b0d0ca25b23c950b5cda4a2e5643ca25ac1e8fde6b9c2c3456bd2e0
``

``
$ avbtool verify_image --image boot.img --key testkey_rsa4096.pem
vbmeta: Successfully verified footer and SHA256_RSA4096 vbmeta struct in boot.img
boot: Successfully verified sha256 hash of boot.img for image of 7208960 bytes
$ avbtool verify_image --image init_boot.img --key testkey_rsa4096.pem
vbmeta: Successfully verified footer and SHA256_RSA4096 vbmeta struct in init_boot.img
init_boot: Successfully verified sha256 hash of init_boot.img for image of 7020544 bytes
``

**These signed images have not been flashed yet** — slot B still holds the footer-less pair above. Flashing them
(and confirming the chain reaches XNU) is the next step; it writes only `boot_b`/`init_boot_b`, never `lk`,
`preloader` or `vbmeta`.

## 2026-12-11 (later) — signed images flashed: LK + U-Boot + HKUB staging work, hang before bootcmd

The signed pair above (v1) was flashed to slot B and booted. LK accepted `boot_b` and jumped to U-Boot — the
footer fix works. U-Boot's pmsg breadcrumbs (recovered from Android after each attempt) show:

``
[KLEE-uboot] stage2: reloc=0x6cb82000 top=0x6cc00000 wdt=0x0000017c->0x0000017c
[KLEE-uboot] fdt=0x47c80000 rd=0x66f00000..0x693eea28 w0=0x184c2102
[KLEE-uboot] hkub=0x6794129b -> stage=0x60000000 sz=0x6b0c00 (7015424 B)
``

then nothing: no `stage3` ok/fail line, screen frozen on the diagnostic strip. A v2 pair built to the proven
Dec 8–10 shape (LZ4-legacy U-Boot kernel, loader-first packed HKUB, `mkpayload.py` XNUP with kernel-first entry,
loader rebuilt with `PAYLOAD_BASE=0xAC000000`, checkpoint 50; `boot.img` SHA-256 `88cedb16…`, `init_boot.img`
`9a6dc58b…`, both `avbtool verify_image`-clean) behaved identically.

Two differences from the proven chain were found and fixed in the U-Boot profile:

- **DRAM bank order.** `fdtdec_setup_mem_size_base` takes ram_base/ram_size from the *first* memory bank, so with
  low-DRAM first `gd->ram_top` was `0x6cc00000` and U-Boot relocated into the low bank, outside the payload
  window's bank. The proven DTS lists the mid-DRAM bank first (`top=0xb7000000`, `reloc=0xb6f82000`). Bank order
  fixed to match (verified in the embedded DTB of the rebuilt binary).
- **Breadcrumbs.** `board_late_init` done (`stage2b`), bootcmd start (`stage2c`), and per-step `hakios load`
  markers now write to pmsg.

With both fixes (v4 `boot_b`, SHA-256 `d5851769…`), the trail reaches `stage2b` — `board_late_init` completes —
but `stage2c` never appears: **bootcmd never starts**, and no `hakios load` breadcrumb is ever written. The hang
is between `board_late_init` returning and autoboot, in the U-Boot built from the `hakios-uefi` tree
(`bootdelay=0`, no USB/PCI/NET/MMC in the defconfig). The Dec 8–10 proven binary (built in the `android-tools`
U-Boot tree, same `2026.07-dirty` version string) does not have this hang.

Next experiment (built, host-verified, **not yet flashed** — awaiting the owner's go-ahead): `boot_b` carrying the
proven Dec-8 U-Boot binary (`9c36b62a…`) with the v2 loader/payload (SHA-256 `b427116a…`). If that reaches
`STOPPED AT CHECKPOINT 50`, the `hakios-uefi` build/config is at fault and future U-Boot builds should use the
`android-tools` tree; if it also stops at the strip, the difference is on the image/env side.

Phone state after these tests: Android on slot `a` (recovered each time with `fastboot --set-active=a`); slot B
holds v4 `boot_b` + v2 `init_boot_b`. `lk`, `preloader` and `vbmeta` were never written.

## 2026-12-11 (later still) — proven U-Boot binary boots the chain into XNU

`boot_b` rebuilt with the proven Dec-8 U-Boot binary (SHA-256 `9c36b62a…`, built in the `android-tools` tree)
carrying the v2 loader/payload flashed cleanly, and the phone booted into the XNU environment (seen on screen).
pmsg after recovery confirms the whole chain with this repo's images:

``
[klee-uboot] stage2: reloc=0xb6f82000 top=0xb7000000 wdt=0x0000017c->0x0000017c
[klee-uboot] fdt=0x47c80000 rd=0x66f00000..0x693efc78 w0=0x184c2102
[klee-uboot] hkub=0x6794129b -> stage=0x60000000 sz=0x6b224a (7021130 B)
[klee-uboot] stage3: hakios load OK -> launching loader.efi
``

So the post-`board_late_init` hang is specific to the U-Boot built from the `hakios-uefi` tree; the `android-tools`
build of the same `2026.07-dirty` sources passes through it. Future U-Boot rebuilds should use the `android-tools`
tree (the scratch workspace's `build-uboot-klee.sh` recipe) until the tree difference is bisected. The XNU console
ring was overwritten by Android's next boot, so checkpoint 50 itself is evidenced by the on-screen XNU environment
and the `stage3` line, not a recovered XNU log.

Next: a checkpoint-0 (full-run) payload with `loader_return_after=90` in `init_boot_b` (signed, `avbtool`-verified),
`boot_b` unchanged — aiming for the Dec-10 frontier (checkpoint 91, `/sbin/launchd` `execve` returns 0) with this
repo's kernel build.

## 2026-12-11 (evening) — full run faults in the loader return path

The checkpoint-0 payload (same command line plus `loader_return_after=90`; `init_boot_b` SHA-256 `52bd748a…`)
booted through the same proven chain — pmsg again ends at `stage3: hakios load OK -> launching loader.efi` — and
then faulted. The screen showed a U-Boot exception dump from inside the UEFI loader image (photo captured by the
owner): ESR `0xbe000011`, faulting code around `MSR TTBR0_EL1` / `MOV X0,#1` (the loader-return sequence),
`UEFI image [0x232865000:0x2337ff16f]`, ending `### ERROR ### Please RESET the board ###`. The XNU console ring
was overwritten by Android's next boot before it could be pulled, so how far XNU itself got past the handoff is
not log-confirmed — only that the fault is on the loader side of the return, not in U-Boot or LK.

Next step: retry the full run without `loader_return_after` (plain boot to launchd attempt or hang, screen log as
the channel), or stop at checkpoint 88/91 to separate kernel progress from the return path. Phone recovered to
Android on slot `a` afterwards; slot B holds v5 `boot_b` + v6 `init_boot_b`.

## 2026-12-11 (evening) — checkpoint 91 reproduced with this repo's packaging

Bisecting the f6255b6 kernel/loader builds (cp50 and cp57 hold; cp73/cp83/full go blank after the loader screen)
showed three separate gaps vs the proven Dec-8–10 chain, all in *builds*, not in this repo's packaging:

- **Loader:** the `f6255b6`-built `loader.efi` faults in its return trampoline (`MSR TTBR0_EL1` sequence, ESR
  `0xbe000011`) on the first `loader_return`; the proven loader (94,208 bytes, extracted from the Dec-10 image)
  returns cleanly. Same kernel, same payload — only the loader binary swapped.
- **Kernel:** the `f6255b6` kernel has no checkpoint sites past 57 (`loader_checkpoint` calls end in
  `video_console.c`) and lacks the recount CPU-kind fix, so it runs blind after cp57 and blanks. The proven
  scratch kernel has crumb sites 70–91 and the fix (`recount_topo_count(RCT_TOPO_CPU_KIND)` →
  `RECOUNT_CPU_KIND_COUNT`).
- **U-Boot:** the `hakios-uefi`-built binary hangs after `board_late_init`, before bootcmd (pmsg `stage2b` with
  no `stage2c`); the proven `android-tools` build does not.

With proven U-Boot + proven loader + proven kernel packaged by this repo's `tools/mkimages.py --avb`
(`init_boot.img` SHA-256 `e17bdf24…`, checkpoint-91 payload), the phone reproduced the Dec-10 frontier — loader
screen photo, `STOPPED AT CHECKPOINT 91`, pstore log tail:

``
--- pstore: checkpoint 88 ---
--- pstore: checkpoint 90 ---
hakios: execve(/usr/appleinternal/sbin/launchd.development) returned 2
--- pstore: checkpoint 90 ---
HAKIOS_EXEC_DEBUG load_machfile lret=0 error=0 path=/sbin/launchd magic=0xfeedfacf cputype=16777228 cpusubtype=0 filetype=2 ncmds=12
hakios: execve(/sbin/launchd) returned 0
--- pstore: checkpoint 91 ---
--- pstore: return to loader ---
``

(`cpus=1 bootcpu=0`, 2026-12-11, POCO X8 Pro 2511FPC34G.) Open work: port the proven kernel patches (crumbs,
recount fix, loader pstore) into the `hakios-xnu-kernel` build so this repo's own kernel reaches cp91, bisect
the `hakios-uefi` U-Boot hang, and find why the `f6255b6` loader build's return trampoline faults. Launchd
userspace past `execve` remains unproven (screen goes black; dyld/libSystem boundary per the prior workspace).

## 2026-12-11 (late) — crumbs ported: this repo's kernel build reaches checkpoint 91

The blank-after-57 behaviour of the `hakios-xnu-kernel@f6255b6` build was simply missing checkpoint sites past
57 — the kernel ran blind into the next segment. Ported from the proven scratch tree into the local XNU tree
(`/home/andrew/xnu-12377-hakios`, on its `hakios` branch; to be upstreamed via `kernel/export.sh`):

- `osfmk/arm/arm_init.c`: `loader_checkpoint(70)` before the `/chosen` dram lookups, `(71)` after, `(72)` past
  `arm_vm_init`, `(73)` past `PE_consistent_debug_inherit`.
- `bsd/dev/board/drivers.c`: `extern` decl + `loader_checkpoint(84)` at the end of `hakios_drivers_init`
  (the proven 80–83 sites sit inside MTK-gated blocks this build doesn't have).
- `bsd/kern/bsd_init.c`: `extern` decl + `(85)` after `hakios_drivers_init()`, `(86)` before `siginit`,
  `(87)` before the "done" kprintf, `(88)` after `vm_init_before_launchd()`.
- `bsd/kern/kern_exec.c`: `extern` decl + `(90)` before the init `execve`, the execve wrapped to
  `loader_log_line("hakios: execve(%s) returned %d")`, `(91)` when the path is `/sbin/launchd`.

The recount CPU-kind fix needs no port: the `f6255b6` tree already carries the equivalent upstream variant
(`_recount_cpu_kind_count = highest kind bit + 1`, so the tracks allocation matches the slot indexing).

Rebuilt (`kernel/build.sh`, mach SHA-256 `e3791be4…`, same 19,489,560 bytes) and tested with the proven
loader/U-Boot: **cp73 holds** (`STOPPED AT CHECKPOINT 73`), then **cp91 holds** — loader-screen log:

``
GenericARMPE: all 1 processors are running (R): the scheduler is told
MiniFairPlay: the service is up
board: klee (POCO X8 Pro, mt6899): no features listed
rtc: this board's board file names no clock of a PMIC (rtc { }): none read
backlight: board klee, backend none, level 600
thermal: this board's file has no thermal { } (...board.dts): nothing read
hakios: execve(/usr/appleinternal/sbin/launchd.development) returned 2
hakios: execve(/sbin/launchd) returned 0
``

So this repo's own kernel build now reaches the proven frontier. Remaining build gaps: the `f6255b6` loader's
return-trampoline fault and the `hakios-uefi` U-Boot hang (both bisected to build-tree differences; proven
binaries work for both). Next: bisect those two, then display scanout / console input for userspace.

## 2026-12-11 (late) — loader fault fixed: stale fb_base + missing hold loop

The `f6255b6` loader fault bisected to two build-tree differences, neither in `return.c` (identical):

- **Platform mis-detection.** The kernel-tree copy of `board.dts` was stale (`fb-base = 0xfcc20000`, the rodin
  value), so the generated `platform_klee.fb_base` never matched the GOP framebuffer at `0xfc990000` and the
  loader ran as `qemu-virt` (no watchdog line, `serial=3` added, cores "not the kernel's to take"). Syncing the
  repo's current `board.dts`/`soc.dtsi` into the kernel tree fixed detection (`platform klee`, all 8 cores).
- **No hold loop.** The `f6255b6` `loader.c` calls `reboot()` after `run_kernel()` returns; the proven loader
  holds forever petting the watchdog (`kernel handoff returned; holding in loader`). With platform fixed but no
  hold, the phone bootlooped through the reset. Restoring the hold loop fixed that.

(The `clean_mapped_dcache` rename in `run.c` was exonerated by a single-variable revert test — still dumped —
and is currently reverted to `clean_dcache` in the local tree; either is fine.)

Result: cp50 holds with our loader (screen identical to proven), then **cp91 holds with our loader + our
rebuilt kernel** (`init_boot.img` SHA-256 `b317656b…`, log tail identical to the proven run:
`execve(/sbin/launchd) returned 0`). The only remaining build gap is the `hakios-uefi`-built U-Boot hang after
`board_late_init` (proven `android-tools` build works); bisecting that tree difference is next, then display
scanout / console input.

## 2026-12-11 (night) — U-Boot hang root-caused: CRLF in the env text file

The `hakios-uefi`-built U-Boot freezes after `board_late_init` (pmsg `stage2b` present, `stage2c` bootcmd-start
absent, no `hakios load` breadcrumb). Tree/config diffs against the proven `android-tools` build turned up
nothing load-bearing (effective configs identical except the dead `MTK_MEM_MAP_DDR_SIZE`; the hakios-uefi-only
patches are compiled out with `CONFIG_USB` off). The cause is in this repo: `hakios-klee.env` had CRLF line
endings on disk (Windows checkout). U-Boot's default-env text parser keeps the `\r`, so the last token of
`bootcmd` is `done\r`, hush rejects the whole line at parse time, and autoboot drops to a silent prompt
(`stdin=nulldev`) — frozen strip, nothing runs.

Fix: env file converted to LF and `.gitattributes` now pins `*.env text eol=lf` (the git blob was already LF;
the Windows checkout's `autocrlf` was re-adding CRs, which the WSL build then copied verbatim). U-Boot rebuilt
from the `hakios-uefi` tree with the LF env and repacked (v22: `boot.img` SHA-256 `2830f1d9…`,
`init_boot.img` `a4e297ef…`, both `avbtool`-verified) — **flash verification pending** (phone disconnected
mid-session). Expected on flash: strip → bootcmd → loader screen → `STOPPED AT CHECKPOINT 50`.

## 2026-12-11 (night) — all-repo-built images prepared; loader FB fallback restored

While the phone was disconnected, the fully repo-built chain was packaged and host-verified, ready to flash:

- `slot-b-repo-cp91`: our U-Boot (LF env) + our loader (v20: fb_base sync + hold loop) + our rebuilt kernel
  (cp91 payload). `boot.img` `85127f19…`, `init_boot.img` `52d8695e…`.
- `slot-b-repo-full`: same builds, checkpoint-0 payload with `loader_return_after=120`.
  `boot.img` `bb7a686e…`, `init_boot.img` `8458acdf…`.
- `slot-b-v23`: as repo-cp91 but with the proven loader's klee framebuffer fallback restored into the
  `f6255b6` loader.c (GOP-null check, pixel-format print, `SCREEN.base == 0` → klee platform FB at
  `0xfc990000`, stride 5120) — loader now 98,816 bytes. `boot.img` `6af43937…`, `init_boot.img` `a82548af…`.

None of these has been flashed yet (phone offline). Flash order when it returns: v22 (U-Boot LF proof, cp50)
→ v23 (all-repo cp91) → repo-full. `video_console.c` differs between proven and `f6255b6` trees only by the
boot-logo bar hunk, so the blank-after-handoff display behaviour is shared with the proven chain (scanout
frontier), not a build regression.

Display hypothesis (host-side, 2026-12-11 night): the kernel maps the framebuffer `VM_WIMG_WCOMB`
(write-combining) for BCM2837 builds and the console path contains no cache flush at all, so console writes
can sit in combining buffers the panel's DMA never reads — consistent with text being present in cache
(Dec-10 FB-memory snapshot) while the panel stays black, and with the loader's own screen (flushed) working.
Prepared v25 (all-repo builds, kernel framebuffer mapped `VM_WIMG_IO` instead — one-line flags change in
`initialize_screen`, included in `0008-klee-crumbs.patch`, regenerated and verified to apply clean) to test
whether kernel console text reaches the panel in a full run. Images: `boot.img` `9200d76d…`,
`init_boot.img` `4f1d87da…`, both `avbtool`-verified. Flash pending phone return.

## 2026-12-11 (late evening) — U-Boot fix proven; all-repo cp91; display still blank on IO mapping

- **v22** (our LF-env U-Boot + proven loader, cp50): loader screen `platform klee`, `STOPPED AT CHECKPOINT 50`
  held. The CRLF hypothesis is proven — pmsg on the later v25 run shows `stage2c: bootcmd start` where every
  previous our-U-Boot attempt showed nothing past `stage2b`.
- **v23** (all-repo builds, cp91): `STOPPED AT CHECKPOINT 91`, identical 487-byte log,
  `execve(/sbin/launchd) returned 0` — photo-verified. Every build gap is now closed.
- **v25** (IO-mapped framebuffer, full run): text flashed (loader) then blank, same as WCOMB — cache
  visibility is *not* the display issue. Scanout/backlight stops at handoff regardless of mapping (shared
  with the proven chain). Also: this kernel build does not persist its log to the ramoops console (no
  `_loader_pstore_write` integration), so after v25 no XNU log survived in pstore — porting that from the
  proven `loader_return.c` is the next bounded item, since log persistence is the only reliable channel
  past the black screen.

## 2026-12-11 (night) — loader_return pstore persistence ported; v26 prepared

Ported from the proven tree into the local XNU tree (`osfmk/arm64/loader_return.c`, in
`0008-klee-crumbs.patch`, regenerated + verified `git apply --check` clean on the assembled tag):

- `loader_pstore_write()`/`loader_pstore_copy()`: linearize the loader log ring into the ramoops console
  zone (`0x6ec10000`, persistent_ram_buffer header, sig `0x43474244`), DSB after.
- Called at every checkpoint past the ready point (`--- pstore: checkpoint N ---` markers), at
  `loader_return` entry, at `loader_jump`, and on the `loader_return_after` timer; `loader_pstore_ready`
  is set where `loader_return_after` is armed (VM up).
- Bonus correctness port: the `PE_state.bootArgs != NULL` guard before parsing `bootcpu` in `loader_jump`
  (the proven cp30 fix — without it a checkpoint-30 stop dereferences NULL; v26 kernel never tested cp30).

Kernel rebuilt (mach SHA-256 `12197771…`). v26 images (all-repo builds, full-run payload with the pstore
kernel): `boot.img` `e90cde57…`, `init_boot.img` `7bdd7448…`, both `avbtool`-verified, flash script staged.
Verification on return: flash v26, full run (screen will blank as before), recover to Android, pull
`/sys/fs/pstore/console-ramoops-0` — the XNU log tail (through cp91 and beyond) should now survive, which
is the channel for all further userspace/display debugging.

**Verified 2026-12-11 (late evening):** v26 full run reached `execve(/sbin/launchd) returned 0` and the log
survived in the ramoops console (checkpoints 56, 84–88, 90, 91 + both execve lines; no panic). Screen still
blank after handoff on the IO-mapped build — display scanout/backlight stops at kernel entry by something
other than cache visibility (next: audit what kernel/GZ init touches around the display clocks/power).
With log persistence working, the init shell's post-`execve` behaviour can be debugged from code+log
instead of photos.

**v28 mirrored-console test (negative for banner):** console chars mirrored into the RAM loader log only;
no init banner survived, because nothing rewrites the ramoops zone after userspace starts (no checkpoint
past 91 in a full run, and the 120 s `loader_return_after` timer never reclaimed the loader either —
still unexplained). v29 therefore mirrors each console char straight into the ramoops ring as well
(`loader_console_mirror()` in `loader_return.c`, called from `gc_putchar` for plain text; the next
`loader_pstore_write` rewrites the zone from the RAM ring, which holds the same characters). Kernel
rebuilt (`ca5986a4…`), patch regenerated + clean-apply verified; v29 images (`boot 052d69b8…`,
`init 8716f7a7…`) prepared, flash pending. Expected on verification: banner + `about()` output in the
recovered pstore log, or silence proving userspace never wrote to the console.

**v32 crash (fixed):** the first scripted-init build passed string literals to `run()`, whose `split()`
edits lines in place — the first space-containing command (`echo …`) wrote into a read-only text page
(SIGBUS, then the `initproc failed to start` panic). Fix: copy literals to a writable stack buffer first
(`tools/qemu-init/main.c`, in the local kernel checkout).

**v33 verified (2026-12-11 night): scripted userspace commands all pass.** Panel shows the full sequence —
banner + `about`, `klee bringup: scripted commands`, `about` again, `hello from pid1`,
`up 0 min 0 s, since 1796989072 (seconds since 1970)`, `ps` listing pid 1 `launchd` + `kernel_task`,
`kern.version` sysctl — ending at the interactive `#` prompt. Remaining frontiers: console input
(buttons/touch/USB HID — the shell currently blocks on read), multi-core, persistent storage, and the
real launchd/dyld root.

**v34 (2026-12-11 night): deeper tests pass.** Extended scripted sequence (buffer-copied literals):
`mount ramfs ramfs /mnt` ✓, `mkdir`+`write` 20 bytes, `cat` reads back `hello-klee-scripted`,
`stat` shows mode/inode/size correctly, `fork` proves copy-on-write (`child 2 saw 2 in its copy, the
parent still 1`), en route to `threads 2` + `bench syscall 2000` and the `#` prompt (photo-verified
through fork; no panic). Kernel/userspace basics (VFS ramfs, exec, fork/COW, sysctl, time) all work on
klee with the repo-built stack. Next: console input, multi-core, persistent rootfs, real launchd.

**v35 (2026-12-11 night): ring-append fix + trimmed script completes to prompt.** The v34 log lacked
`threads`/`bench` output — either hung there or lost to a bug in my ramoops mirror (it appended at the
ring `start` instead of `start+size`, clobbering the log head). Fixed the append to true ring semantics,
trimmed the script to end at `fork` + `echo scripted-end`: full sequence completes on panel
(`scripted-end`, `interactive shell follows`, prompt). `threads`/`bench` retest is queued separately.

**v36–v39 (2026-12-11 night→late): threads hang; SMP hangs on SMC, refused on HVC.**
`threads 2` (isolated, v36) hangs silently after `threads-start` on 1 CPU (no panic; log tail ends there).
`cpus=8` via SMC (v37) and `cpus=2` via SMC (v38) both freeze right after `cpu 0 registered` — the
kernel's PSCI `CPU_ON` SMC never returns under GenieZone (the loader's own SMC `AFFINITY_INFO` calls work).
Forcing HVC in the kernel (v39, `cpus=2`): `CPU_ON` returns -1 immediately
(`psci: cpu 1 (MPIDR 0x100) was not started: the firmware answers 4294967295`), boot continues on the boot
core, full scripted sequence passes, `hw.ncpu` still reports 2 from the DT. So secondaries can only be
started by whoever GenieZone allows — next test is `bootcpu=7` (loader's own `run_on_other_cpu` CPU_ON
path, which the proven chain never exercised either since it always booted core 0).

**v40 (2026-12-11 late): loader CPU_ON works, kernel secondary entry faults.** `bootcpu=7 cpus=8`: loader
starts core 700 (`the firmware answers 0 to the request to start it`), PAC probe runs, then
`EARLY KERNEL EXCEPTION: esr=8600000a elr=0 far=0` and back to loader hold — the identical signature to
the December main-kernel attempt. Secondary entry (trampoline → kernel reset vector) is the open SMP
problem; 1-CPU boot remains the stable path. Parked here pending a trampoline/register-contract audit
(loader `othercore.c` vs kernel `start.s` secondary path) — not blocking userspace work on core 0.

**v36/v37 (2026-12-11 night): threads hang on 1 CPU; multi-core hangs at secondary bring-up.**
v36 (`threads 2` isolated): freezes at `threads-start` — no panic, no output; the thread create/join
path never completes with `cpus=1`. v37 (`cpus=8`, same builds): boot stops right after
`GenericARMCPU: cpu 0 (phys id 0x0) registered` — secondary-core PSCI bring-up never acknowledges
(no errors logged, spin-wait). Both point at SMP/scheduling bring-up: next is auditing the kernel's
PSCI `cpu_on` path against the loader's othercore handoff (spin-table vs SMC under GenieZone).

**v29 verified:** banner recovered from pstore (`user space: /sbin/launchd, pid 1 … memory 4863 MB …
a shell on the console`) — userspace runs and blocks on console input. The same run's white-flash paint
(top 200 rows at framebuffer map) **was visible** on the panel before blanking: scanout is alive at
console init and dies later. v30 adds white bands at cp84 (rows 800–1000, after `drivers_init`) and cp88
(rows 1800–2000, before execve) to bracket the death point in one run (kernel `c33f76e1…`, images
`boot 8e605363… / init 1fe7c546…`, flash pending).

**v30/v31 (2026-12-11 night): display solved — it was the alpha byte.** v30 bands (cp84 + cp88) both
visible simultaneously: scanout alive through drivers_init and execve prep. Reading the gc color path
then pinpointed it: the depth-32 column of `vc_colors` has alpha `0x00` for every scheme, and the panel
blends by alpha — console text was written fully transparent (invisible on black), while direct
`0xFFFFFFFF` test paints (alpha `FF`) showed. Fix in `vc_update_color`: force `0xFF000000` when depth is
32 (test paints removed; IO mapping kept from v25). **v31 full run: kernel boot log scrolls on the panel,
banner prints (`Darwin Kernel Version 12377.121.6`, board klee (POCO X8 Pro), processors 1,
memory 4863 MB, machine iPhone13,2), and the init shell sits at its `#` prompt** — photo-verified.
Remaining: console input (no keyboard/touch/buttons driver yet) and real launchd userland.

**v29 verified (2026-12-11 night): userspace runs.** Recovered pstore log contains the mirrored console
text: `user space: /sbin/launchd, pid 1, a program of this repository`, `processors 1`,
`memory     4863 MB`, `the kernel ran exec, devfs and the console for it: all is well.`,
`a shell on the console: help lists what it can do` — then silence (the shell blocks reading
`/dev/console`; no input device yet). Also seen on screen during the run: the white-flash test paint
(top rows) **was visible** — scanout is alive at framebuffer-map time; console text after it is not
(fg-color/format suspect, under investigation). The kernel+userspace stack is functionally complete;
remaining frontiers are display output and console input.

Display audit (host-side): no GenieZone, IOMMU, or clock-gating code in the kernel's early path; the board
backlight driver is SOFT/none on klee and never touches DSI registers. Discriminator prepared (v27): the
kernel paints the top 200 framebuffer rows solid white right after mapping the framebuffer in
`initialize_screen` (temporary bring-up hack, in `0008-klee-crumbs.patch`). If the panel flashes white
during a full run, scanout is alive and the issue is in the console write path; if it stays black, scanout
or backlight is dead before the console ever writes — pointing at GenieZone/hypervisor or clock/power
state inherited from LK that the kernel must explicitly keep. Images `boot d31b8338… / init 66580282…`,
flash pending phone return.

## 2026-12-11 (evening) — full run: silent after `execve`, pstore log ends at checkpoint 91

Checkpoint-0 payload (proven kernel/loader, `loader_return_after=120`, `init_boot.img` SHA-256 `02606d8f…`):
screen flashed the loader text then went blank and never came back within 150 s (no loader return, no error
dump). After recovery to Android, the proven kernel's pstore log was recovered from the ramoops console ring —
it ends at checkpoint 91 with `hakios: execve(/sbin/launchd) returned 0` and nothing after: no panic, no dyld
lines. So the kernel completes the process replacement and then runs silent with the display off; whether the
stub launchd in the RAM root exits, blocks, or faults silently is the next question (its log would only appear
if it could print). `loader_return_after` does not fire on this path — no return to the loader within 150 s.