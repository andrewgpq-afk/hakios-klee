# POCO X8 Pro (`klee`) — hardware facts

All values below were read from the device over adb on 2026-12-11, unless marked *(to collect)*.

| Item | Value | How it was read |
|---|---|---|
| Manufacturer / brand | Xiaomi / POCO | `ro.product.manufacturer`, `ro.product.brand` |
| Model | **2511FPC34G** (global; 2511FPC34I = India) | `ro.product.model` |
| Codename | **klee** | `ro.product.device`, `ro.product.name`, `ro.product.mod_device` = `klee_global` |
| Market name | POCO X8 Pro | `ro.product.marketname` |
| SoC | **MediaTek MT6899** ("Dimensity 8400-Ultra" class), `hwcode 0x6899` | `ro.soc.model`, `/proc/device-tree/model` = `MT6899`, `persist.vendor.connsys.chipid` = `0x6899` |
| CPU | 8× **Cortex-A725** (part `0xd87`), no little cores, SVE2 | `/proc/cpuinfo` |
| ISA/features | arm64-v8a, SVE2, BTI/PAC (`paca`, `pacg`), MTE disabled by cmdline (`arm64.nomte`) | `/proc/cpuinfo`, `/proc/cmdline` |
| GPU | **Mali-G720 MC8**, r0p1 (`0x0C080700`), CSF / Gen5 → **Panthor** | `dumpsys SurfaceFlinger`, `/sys/kernel/ged/hal/gpuinfo` |
| RAM | **8 GiB** LPDDR5X | `ro.boot.ddr_size` = 8589934592; `MemTotal` 7,460,520 kB; DRAM window 0x40000000–0x23FFFFFFF |
| Storage | **UFS**, 256 GB, host `112b0000.ufshci` (same controller as rodin) | `ro.boot.boot_devices`, `/sys/devices/platform/soc/112b0000.ufshci`, `df` |
| Display | 1268×2756 AMOLED, 120 Hz (60/90/120 modes), DSC+VDO, HDR10, 490 dpi, rounded corners 190 px, punch-hole 78×102 | `dumpsys display` |
| Panel driver | `panel-p10-36-02-0a-dsc-vdo` (LCM id `p10_36_02_0a`) | `/proc/cmdline` |
| Framebuffer (LK) | **`0xfc990000`**, `vramSize 0x03660000`, 1268×2756 | `/proc/device-tree/chosen/atag,videolfb-fb_base_l` |
| Touch | **Novatek** `novatek,NVT-ts-spi` on `spi1` (0x11011800), MT6368 `vtp` 1.8 V rail | `/sys/bus/spi/devices/spi1.0/of_node/compatible` |
| Touch IC + fw | *(to collect from vendor DT / dmesg `nvt`)* | — |
| Buttons | MT6363 PMIC keys (power/vol-up/vol-down) — same PMIC family as rodin | input device `mtk-pmic-keys` |
| PMIC | MT6363 (SPMI), *(confirm SID/GIC IRQ)* | rodin reference + `input` devices |
| Audio codec | **MT6368** (`mt6899-mt6368` ALSA card), smart PA present | `/proc/asound/cards` |
| Wi-Fi / BT | MediaTek **Connac2x** (MT7902-class) + ADIE `0x6637`; BT driver `bt_drv_6899.ko` | `dmesg` `asicConnac2x*`, `persist.vendor.connsys.*` |
| Modem | integrated MT6899, `MOLY.NR17.R2.MP2.TC8` (NR R17) | `gsm.version.baseband` |
| Battery | 4,448,000 µAh design counter, 4.32 A charging reported | `dumpsys battery` |
| Bootloader | **unlocked, spoofed as locked by [Fenrir](https://github.com/R0rt1z2/fenrir)** — installed per the owner. LK answers `unlocked: no`, `secure: yes`, `tokenversion: 2` by design; verification is off (`sec_get_vfy_policy()` patched), so unsigned `fastboot boot`/`flash` are expected to work. Android side shows `verifiedbootstate=green`, `vbmeta.device_state=locked`. `fastboot oem device-info` unsupported. See PLAN.md step 0 | `fastboot getvar all` (2026-12-11) + owner |
| Android | 17 (SDK 37), HyperOS `OS3.0.309.0.WPJMIXM`, A/B, dynamic partitions | `ro.build.*` |
| Boot partitions | A/B incl. `boot`, `init_boot`, `vendorboot`, `lk`, `preloader_raw`, `vbmeta` | `ro.product.ab_ota_partitions` |
| Mu-Silicium UEFI port | **none** (Mu-Silicium is Qualcomm-only). klee needs a MediaTek UEFI (rodin's Silicium‑Rothko lineage) | Mu-Silicium device list |

## Differences from `rodin` (POCO X7 Pro) that matter for a port

| | rodin | klee |
|---|---|---|
| SoC | MT6899 | MT6899 — **same** |
| Cores | 8× A725 | 8× A725 — **same** |
| GPU | Mali-G720 **MC7** | Mali-G720 **MC8** (one more core) |
| UFS host | 0x112b0000 | 0x112b0000 — **same** |
| PMIC | MT6363 | MT6363 — **same** |
| Audio | MT6368 | MT6368 — **same** |
| Wi-Fi | MT7902 (Connac2x) | MT7902-class (Connac2x) — **same family** |
| RAM | 12 GiB | **8 GiB** (memory map must be trimmed) |
| Panel | 1220×2712, `o10_42_02_0a` | **1268×2756**, `p10_36_02_0a` |
| Touch | Goodix `GT9916K` (Berlin-D) | **Novatek NVT-ts-spi** — different IC, new driver |

## Memory (from `/proc/iomem`, 2026-12-11)

DRAM window `0x40000000`–`0x23FFFFFFF` (8 GiB, one DT memory node). `MemTotal` 7,460,520 kB.
Clean banks used by the port:

```
48a00000-6cbfffff   578 MiB   (HKUB staging 0x60000000, SYS_LOAD_ADDR)
a0000000-b7ffffff   384 MiB   (U-Boot ram_top 0xb7000000, payload 0xac000000)
101000000-233d7ffff 4.79 GiB  (high DRAM for XNU)
```

Everything else is reserved: framebuffer `fc990000-ffffffff`, `100000000-100ffffff`,
`233d80000-23dffffff`, and the modem/ADSP/SCP/GPU/TEE holes.

Full capture (every reserved carve): `docs/device-proc-iomem-full.txt` in the port repo.
