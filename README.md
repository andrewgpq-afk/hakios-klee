# hakios-klee

HakiOS device package for the **POCO X8 Pro (`klee`, MediaTek MT6899)** — Apple's open-source Darwin/XNU kernel on
this phone, booting from RAM.

Derived from [`YuriRinkashime/hakios-rodin`](https://github.com/YuriRinkashime/hakios-rodin) (POCO X7 Pro, same MT6899),
which boots XNU `12377.121.6` bare-metal to `/sbin/launchd` on that phone.

## Status

**Scaffold. Nothing has booted on klee yet.** The bootloader currently reports locked (`fastboot getvar unlocked` → `no`,
`secure: yes`, `verifiedbootstate=green`), so no image has been booted. Everything below is the plan, not a claim.

| Area | State | Note |
|---|---|---|
| Boot chain | not started | blocked on bootloader unlock |
| Memory map | in progress | `/proc/iomem` transcribed; 8 GiB, `0x40000000`–`0x23FFFFFFF` |
| Display | not started | `panel-p10-36-02-0a-dsc-vdo`, 1268×2756 |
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

The image lands in `build/images/klee/` of the kernel checkout. Boot it **from RAM** — nothing written to storage:

```sh
fastboot boot build/images/klee/boot.img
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
