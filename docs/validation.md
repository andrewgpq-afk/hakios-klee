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

## 2026-12-11 � loader identity, U-Boot and the slot-B images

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
below the 8 MiB partition. **Nothing has been flashed or booted on klee.**