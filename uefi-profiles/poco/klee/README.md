# POCO X8 Pro (`poco/klee`) U-Boot profile

RAM-only U-Boot profile (`v2026.07`, pinned at `ece349ade2973e220f524ce59e59711cc919263f`) for the
**POCO X8 Pro (`klee`, MediaTek MT6899)**. Derived from
[`YuriRinkashime/hakios-rodin`](https://github.com/YuriRinkashime/hakios-rodin) `432c86d`, whose board bring-up runs
XNU on the same SoC.

Everything below was read from **this phone** on 2026-12-11 (root + `/proc/device-tree` + `/proc/iomem`), not copied
from rodin.

## Board values

| | klee (this phone) | rodin (template) |
|---|---|---|
| Framebuffer base | **`0xfc990000`** (`atag,videolfb-fb_base_l`) | `0xfcc20000` |
| Framebuffer size | **`0x03660000`** (`atag,videolfb-vramSize`) | `0x033d0000` |
| Panel | **1268 × 2756**, `panel-p10-36-02-0a-dsc-vdo`, 120 Hz | 1220 × 2712 |
| Stride | **1280 × 4 = 5120** (width aligned to 32 px; TODO: confirm on first boot) | 1248 × 4 |
| DRAM | **8 GiB at `0x40000000`**, one DT memory node | 12 GiB |
| `CONFIG_MTK_MEM_MAP_DDR_SIZE` | **`0x200000000`** | `0x300000000` |
| MemTotal (Android) | **7,460,520 kB** | — |

Clean DRAM banks exposed to U-Boot/Darwin, from `/proc/iomem`:

```
0x48a00000..0x6cc00000   578 MiB   low DRAM (HKUB staging 0x60000000, SYS_LOAD_ADDR)
0xa0000000..0xb8000000   384 MiB   mid DRAM (ram_top 0xb7000000, payload 0xac000000)
0x101000000..0x233d80000 4.79 GiB  high DRAM
```

Reserved and *not* exposed: `0xfc990000..0xffffffff` (framebuffer + LK), `0x100000000..0x100ffffff`,
`0x233d80000..0x23dffffff`, plus the modem/ADSP/SCP/GPU/TEE holes visible in `docs/device-proc-iomem-full.txt`.

## What is not verified

- The **stride** (`1280*4`) assumes the same 32-pixel OVL alignment rodin needed; if the console is skewed on the
  first boot, try `1268*4`.
- **No serial console**: `CONFIG_REQUIRE_SERIAL_CONSOLE` is off and the board has no UART exposed. Debug output is the
  framebuffer header strip plus ASCII breadcrumbs in `pmsg-ramoops-0` (`0x6ee10000`).
- **USB gadget is off** (`CONFIG_EFI_HAKIOS_USB_DEVICE` not set). The USB transport has not been brought up on klee.
- **`fastboot boot` does not exist on this LK** (`Booting FAILED (remote: 'unknown command')`, 2026-12-11), so this
  image cannot be RAM-booted the way rodin's is. It has to go to **slot B** (`fastboot flash boot_b`), which is
  unproven on klee.
- **Touch** is Novatek `NVT-ts-spi` on `spi1@11011800` (IRQ EINT pin 9), not rodin's Goodix GT9916K. No driver yet.

## Upstream fixes needed on Linux

The rodin profile referred to its files with uppercase `KLEE` while the files are lowercase. That works on macOS's
case-insensitive filesystem but not on Linux, so `profile.env`, the defconfig's `CONFIG_DEFAULT_DEVICE_TREE` /
`CONFIG_ENV_DEFAULT_ENV_TEXT_FILE`, and the DTS were normalised to `klee`.

## Build

```sh
cd hakios-uefi
source ./env.sh
export KERNEL_ROOT=~/hakios-kernel
export HAKIOS_PROFILE_ROOT=/path/to/hakios-klee/uefi-profiles
u-boot/build.sh poco/klee
```

Produces `build/u-boot-klee/u-boot.bin` (AArch64 `ARMd` image) and `u-boot.dtb`.
