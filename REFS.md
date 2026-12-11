# References gathered for the klee port

Cloned side by side under `refs/`. Pins are the default-branch heads on 2026-12-11.

| Local | Repo | Pin | Why it is here |
|---|---|---|---|
| `refs/hakios-rodin` | YuriRinkashime/hakios-rodin | `432c86d6047e` (main, 2026-11-27) | **Base template.** HakiOS device package for the same SoC: boots XNU 12377.121.6 bare-metal to `launchd` on MT6899, UFS RO, MT6363 buttons, panel scanout, touch. Files: `board.dts`, `soc.dtsi`, `uefi-profiles/poco/rodin/*` (u-boot `poco_rodin_defconfig`, `mt6899-poco-rodin.dts`, `hakios.c`, `efi_gop.c`), `BUILDING.md`. |
| `refs/unixnu-rodin` | nvhv460-sketch/UniXNU-rodin | `224c29a530c4` (main, 2026-11-14) | Second base candidate (UEFI + DarwinBoot). Device-verified UEFI on rodin, and the source of the hard rules: **never flash lk/preloader/vbmeta; debug with one-shot `fastboot boot`**; UFS refclk is a known hazard (rothko incident). |
| `refs/arch-klee` | emir34-34/arch-poco-x8-pro | `36f3c00b2b0e` (main) | klee-specific hardware inventory: panel/touch/UFS/PMIC notes, own kernel + initrd work, dual boot next to HyperOS. Same author also has One UI 9 (DSU) and Ubuntu Touch klee ports with a per-minute changelog. |
| — | oosexgang/hakios-xnu-kernel | `63fc2b4633ba` (main) | The common kernel, loader, drivers, `tools/device.py`, `Documentation/porting.md`. `make phone FROM=<pkg> DEVICE=klee`. |
| — | oosexgang/hakios-uefi | `93e98ee8f8b9` (main) | Mu-Silicium-derived firmware that starts the loader (Qualcomm today; the MTK path is rodin's `Silicium-Rothko`). |
| — | dianjianhang/UniXNU-mt6899-common | `1908553791d7` (main) | SoC layer (`mt6899.dtsi`) from the vendor DTB — GIC/timer/topology values. |
| — | woaphone/UniXNU-rothko | `d5808a2aec90` (main) | K70 Ultra (MT6989) — the furthest-along MediaTek UEFI effort, ancestor of everything above. |
| — | xiaomi-klee-devs (org) | manifests `android/lineage-24.0` (device), `kernel/lineage-23.2` (kernel) | Android/Lineage klee sources: `android_kernel`, `android_kernel_device_modules`, `android_vendor_mediatek_kernel_modules`, TWRP tree. Hardware reference for panel/Novatek touch/PMIC details when those drivers come up; not part of the XNU build. |
| — | klee-devs/device_xiaomi_klee-kernel | *(exists; API 422 on pin — check by clone)* | klee vendor kernel tree: panel LCM driver, Novatek touch driver, DTBs. Primary source for plan steps 1/3/4. |
| — | rakarizaldy-id/android_device_xiaomi_klee-recovery | — | klee device tree (TWRP 16) — partitions, fstab, DTBs. |

## Tracker records used (hackios.appaiproxy.com)

- device `poco-x7-pro` — closes listed device on MT6899/Mali-G720; areas recorded `works`: audio, battery, bluetooth, gpu, modem, touch, wifi; `boot`: in-progress. GPU family "Mali 5th gen and later", open driver **Panthor**.
- `porting-get rodin-nvhv460-sketch` — firmware **device-verified**, display/input implemented, memory map from `/proc/iomem`.
- `porting-get rodin` — UniXNU skeleton, MTK UFS/panel notes.
- `references --area metal` — Mali Metal via **HakiosMetal / AIR→NIR→Panfrost** on Mali-G71/G77/G57 (`note8`, `s20`, `realme-8i`); PanVK route exists (`s9`, `pixel-6a` on G78). G720 is CSF, so **Panthor/PanVK**, not Panfrost.

- device `poco-x8-pro` — this port (registered 2026-12-11, repo `andrewgpq-afk/hakios-klee`); `boot` in-progress (checkpoint 91, `execve` 0; see `docs/validation.md`).
