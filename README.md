# hakios-klee

HakiOS device package for the **POCO X8 Pro (`klee`, MediaTek MT6899)** — Apple's open-source Darwin/XNU kernel on
this phone, booting from RAM.

Derived from [`YuriRinkashime/hakios-rodin`](https://github.com/YuriRinkashime/hakios-rodin) (POCO X7 Pro, same MT6899),
which boots XNU `12377.121.6` bare-metal to `/sbin/launchd` on that phone.

## Status

**Early bring-up. This repo's signed slot-B images boot the full chain LK → U-Boot → loader → XNU; a full run
currently faults in the loader's return path after the XNU handoff.** The prior workspace's chain reached
checkpoint 91 (`/sbin/launchd` `execve` returned 0) on 2026-12-10. See `docs/validation.md` for what is proven
and how.

| Area | State | Note |
|---|---|---|
| Boot chain | **boots to XNU; return-path fault under investigation** | test-key-signed images chain through LK; proven U-Boot binary launches `loader.efi` (`stage3: hakios load OK`); full run faults in loader return (U-Boot ESR dump, photo in validation.md); `hakios-uefi`-built U-Boot hangs before bootcmd |
| Memory map | **verified** | `/proc/iomem` + `/chosen`: 8 GiB, 5.87 GiB exposed in 3 clean banks |
| Display | **U-Boot console prepared** | framebuffer `0xfc990000`, 1268×2756, stride 1280×4 (unconfirmed) |
| Storage | not started | UFS `0x112b0000` (same controller as rodin) |
| Touch | not started | **Novatek** `NVT-ts-spi` on spi1 — differs from rodin's Goodix |
| Buttons | not started | MT6363 PMIC keys |
| GPU | not started | Mali-G720 MC8 (CSF, Panthor/PanVK) |
| Wi-Fi | not started | MediaTek Connac2x (MT7902 class) |
| Audio | not started | MT6368 (`mt6899-mt6368`) |

## Building

In a checkout of the kernel (`oosexgang/hakios-xnu-kernel`):

```sh
make phone FROM=https://github.com/OWNER/hakios-klee DEVICE=klee
make image DEVICE=klee DEFCONFIG=phone_look
```

The image lands in `build/images/klee/` of the kernel checkout. On klee `fastboot boot` **does not exist**, so the
port boots from slot B:

```sh
# U-Boot for boot_b: build poco/klee from this repo's uefi-profiles. NOTE (2026-12-11): the
# hakios-uefi tree build hangs after board_late_init, before bootcmd; the proven binary came
# from the android-tools U-Boot tree (see docs/validation.md). Until that is bisected, prefer
# a known-good u-boot.bin.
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
