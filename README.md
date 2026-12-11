<div align="center">

<img src="docs/assets/poco-x8-pro.png" alt="POCO X8 Pro" width="300">

# hakios-klee

**HakiOS / Darwin XNU on the POCO X8 Pro (`klee`, MediaTek MT6899)**

Apple's open-source Darwin/XNU kernel, booting bare-metal on this phone from slot B — Android stays on slot A.

![XNU](https://img.shields.io/badge/XNU-12377.121.6-4479d4?style=for-the-badge)
![Boot](https://img.shields.io/badge/boot-checkpoint%2091%20%C2%B7%20execve%200-brightgreen?style=for-the-badge)
![SoC](https://img.shields.io/badge/SoC-MT6899-8957e5?style=for-the-badge)
![GPU](https://img.shields.io/badge/GPU-Mali--G720%20MC8-2ea043?style=for-the-badge)
![Device](https://img.shields.io/badge/device-2511FPC34G-d29922?style=for-the-badge)

Derived from [`YuriRinkashime/hakios-rodin`](https://github.com/YuriRinkashime/hakios-rodin) (POCO X7 Pro, same MT6899),
which boots XNU bare-metal to `/sbin/launchd` on that phone.

</div>

## Status

**Checkpoint 91 reproduced with this repo's signed packaging (2026-12-11): LK → U-Boot → loader → XNU runs to
`execve(/sbin/launchd) returned 0`, kernel text + init shell prompt visible on the panel.** Launchd userspace
past `execve` is being brought up (init shell runs; no input device yet). See `docs/validation.md` for the
full evidence trail.

| Area | State | Note |
|---|---|---|
| Boot chain | ![cp91](https://img.shields.io/badge/checkpoint-91-brightgreen) | Repo-built U-Boot + loader + kernel: cp73/cp91 hold, `execve` 0, log survives in pstore |
| Memory map | ![verified](https://img.shields.io/badge/verified-brightgreen) | `/proc/iomem` + `/chosen`: 8 GiB, 5.87 GiB exposed in 3 clean banks |
| Display | ![console visible](https://img.shields.io/badge/console-visible-brightgreen) | Kernel text + shell prompt on panel (alpha fix); framebuffer `0xfc990000`, 1268×2756, stride 5120 |
| Storage | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | UFS `0x112b0000` (same controller as rodin) |
| Touch | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | **Novatek** `NVT-ts-spi` on spi1 — differs from rodin's Goodix |
| Buttons | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | MT6363 PMIC keys |
| GPU | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | Mali-G720 MC8 (CSF, Panthor/PanVK) |
| Wi-Fi | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | MediaTek Connac2x (MT7902 class) |
| Audio | ![not started](https://img.shields.io/badge/not%20started-lightgrey) | MT6368 (`mt6899-mt6368`) |

## Building

In a checkout of the kernel (`oosexgang/hakios-xnu-kernel`):

```sh
make phone FROM=https://github.com/OWNER/hakios-klee DEVICE=klee
make image DEVICE=klee DEFCONFIG=phone_look
```

The image lands in `build/images/klee/` of the kernel checkout. On klee `fastboot boot` **does not exist**, so the
port boots from slot B:

```sh
# U-Boot for boot_b: build poco/klee from this repo's uefi-profiles (hakios-uefi tree).
# Keep hakios-klee.env LF (.gitattributes pins it): CRLF breaks hush's bootcmd parse
# and U-Boot hangs after board_late_init — see docs/validation.md.
HAKIOS_PROFILE_ROOT=/path/to/hakios-klee/uefi-profiles u-boot/build.sh poco/klee

# XNUP payload (mkpayload form: kernel= + ramdisk= entries) and the loader built for this
# phone's payload window at 0xAC000000 (the default 0xF0000000 is TEE-reserved on klee):
python3 arch/arm64/boot/mkpayload.py -o payload.bin \
  kernel=/path/to/mach.development.bcm2837 ramdisk=/path/to/klee-root.apfs \
  --cmdline "-v gpu=0 debug=0x144 startup_debug=1 -enable_kprintf_spam rd=md0 small_cores_after=0 cpus=1 bootcpu=0 identity=<seed>"
LOADER_CFLAGS="-DPAYLOAD_BASE=0xAC000000ULL -DPAYLOAD_MAX_SIZE=0x04000000ULL" arch/arm64/boot/build.sh

# the two slot-B images (this repo's tool; --avb adds the LK chain footer,
# without it LK rejects the boot image before U-Boot runs)
python3 tools/mkimages.py \
  --u-boot build/u-boot-klee/u-boot.bin \
  --loader arch/arm64/boot/loader.efi --payload payload.bin \
  --out-dir images/slot-b --avb

fastboot flash boot_b images/slot-b/boot.img
fastboot flash init_boot_b images/slot-b/init_boot.img
fastboot set_active b && fastboot reboot     # recover: fastboot set_active a
```

`FROM=` also accepts the directory of this checkout, for work that is not pushed yet.

## Safety rules for this phone

- **Never flash `lk`, `preloader` or `vbmeta`.** A stock `lk` relocks the bootloader; the current unlock state is the
  only one we have.
- Debug with one-shot `fastboot boot` only. Flash a slot only after a step is stable on the phone for days.
- Before any partition write: full backup of `boot`, `init_boot`, `vbmeta`, `lk`, `nvram`, `nvdata`, `persist`.
- UFS reference clock is a known hazard (a wrong value bricked a rothko during bring-up).
- Nothing of Apple's is in this repository: no IPSW, no system image, no decryption keys. You supply your own.

## Files

- `board.dts` — what this phone has and where (unverified values marked `TODO(klee)`)
- `soc.dtsi` — the MT6899 platform values (copied from rodin, same silicon)
- `uefi-profiles/poco/klee/` — the U-Boot board bring-up and the EFI/GOP stage
- `docs/` — `device-proc-iomem.txt`, `hardware-inventory.md`
- `HARDWARE.md`, `REFS.md`, `PLAN.md` — the research this port starts from
