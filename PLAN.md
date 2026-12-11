# Plan — iOS (XNU) on the POCO X8 Pro (`klee`)

Status: **proposal, nothing changed on the phone and no repo created yet.**

## 1. What the research found

There is no `klee` port, no `klee` repo on GitHub, and no tracker entry. The closest work is one chip away in naming and
exactly the same in silicon: **POCO X7 Pro / Redmi Turbo 4 (`rodin`)**, also **MT6899**, 8× Cortex-A725, UFS at
`0x112b0000`, MT6363 PMIC, MT6368 audio, Connac2x Wi-Fi, `Mali-G720` (rodin MC7, klee MC8).

Three different attempts exist on rodin:

| Project | State | What it gives us |
|---|---|---|
| `YuriRinkashime/hakios-rodin` (HakiOS) | **XNU 12377.121.6 boots bare-metal to `/sbin/launchd`** on rodin; 8 cores via PSCI, 5 GB mapped, panel scanout (software), UFS read-only at `0x112b0000`, MT6363 buttons, Goodix touch. Brings its own U-Boot + `HKUB` payload loader. | The working boot chain and the device-package format (`board.dts` + `soc.dtsi` + `uefi-profiles/`). GPU/Wi-Fi/audio still *planned* there. |
| `nvhv460-sketch/UniXNU-rodin` (UniXNU) | UEFI (Silicium‑Rothko) **verified on the device**: boot menu renders on the panel, volume/power keys navigate; display/input "implemented". GPU/network planned. | The UEFI side, the `/proc/iomem` method, and the safety rules. |
| `dianjianhang/UniXNU-rodin` (UniXNU skeleton) | Config only; battery/UFS/panel untouched. | `mt6899.dtsi` transcribing vendor DTB values. |

Tracker data for `poco-x7-pro` reports audio/battery/bluetooth/gpu/modem/touch/wifi `works`, `boot` `in-progress`,
GPU open driver **Panthor**; the Mali Metal evidence elsewhere in the tracker is `HakiosMetal` (AIR→NIR→Panfrost) on
G71/G77/G57 and PanVK on G78 — klee's G720 is **CSF**, so Panthor/PanVK is the matching path, not Panfrost.

**Conclusion: base = HakiOS.** Native XNU, `fastboot boot` of a RAM-only image (nothing flashed), and the rodin port
already reaches `launchd` on this exact SoC. UniXNU stays as the second reference for the UEFI/GOP stage and its
hard rules.

## 2. Repository and branch

- New repo under your account: **`<you>/hakios-klee`**, default branch `main`.
- Lineage on the tracker: `repo-lineage --base YuriRinkashime/hakios-rodin --relation derived-from` (device package copied
  and adapted), `--base oosexgang/hakios-xnu-kernel --relation fork-of` is **wrong** (we do not fork the kernel) — instead
  `--relation uses` for `oosexgang/hakios-xnu-kernel`, `oosexgang/hakios-uefi`, `nvhv460-sketch/UniXNU-rodin`,
  `emir34-34/arch-poco-x8-pro`.
- Contents at first commit: `board.dts`, `soc.dtsi` (copied from rodin — same chip), `uefi-profiles/poco/klee/`,
  `README.md`, `BUILDING.md`, `docs/device-proc-iomem.txt`, `docs/hardware-inventory.md`,
  `REFS.md` + `HARDWARE.md` (from this directory), `AGENTS.md`, `.claude/skills/iosonand-tracker/SKILL.md`,
  `.gitignore`, and the `kleetool` crate (see §5).

## 3. Order of work

### Step 0 — bootloader reality check (DONE 2026-12-11, **unlocked, spoofed by Fenrir**)
Ran `adb reboot bootloader` → `fastboot getvar all` → `fastboot reboot`; phone came back to Android, nothing written.

```
unlocked: no          secure: yes         current-slot: a      slot-count: 2
version-bootloader: klee_09b28c573_202605280327     tokenversion: 2
partition-size:boot_a / boot_b: 0x04000000 (64 MiB)  init_boot_a: 0x00800000 (8 MiB)
partition-size:userdata: 0x3a016d8000
Android side: ro.boot.flash.locked=1  ro.boot.verifiedbootstate=green
              ro.boot.vbmeta.device_state=locked  ro.boot.veritymode=enforcing
              ro.oem_unlock_supported=0
```

`fastboot oem device-info` is not implemented on this LK (unknown command).

**Why it still says locked:** the phone runs
[`R0rt1z2/fenrir`](https://github.com/R0rt1z2/fenrir), a MediaTek `bl2_ext` PoC. It patches `sec_get_vfy_policy()` to
return 0 — so the Preloader/LK stop verifying images — and, by design, **spoofs the reported lock state as locked** so
strong-integrity checks pass on an unlocked phone. The values above are that spoof, not a locked bootloader.

**Consequences for us:**
- **`fastboot boot` does not exist on this LK.** Proven 2026-12-11 with the phone's own stock `boot_a.img`:
  `Sending 'boot.img' (65536 KB) OKAY` then `Booting FAILED (remote: 'unknown command')`. The image downloads fine and
  the command is rejected — so this is a missing command, not a lock refusal. **The RAM-only boot path (HakiOS
  `fastboot boot`, UniXNU `fastboot boot`) is unavailable on klee.**
- Therefore the native route is **slot B**: flash `boot_b`/`init_boot_b`, `fastboot set_active b`, `fastboot reboot`;
  recover with `fastboot set_active a`. Every boot iteration costs one flash, so the debug log (step 5) matters more,
  and a bad image must always be recoverable from slot A.
- Fenrir's supported list has `dash` (POCO X8 Pro **Max**) and `rodin`; the build on this phone is reported by the owner
  to support `klee`. Treat LK behaviour as "verify each step" anyway.
- We did not flash `lk`. Do not flash a stock or re-patched `lk` casually: it is what keeps verification off, and a
  wrong one can relock or brick.
- Keep a full `lk_a`/`lk_b`, `preloader_raw`, `vbmeta`, `boot` backup before anything writes.

### Step 0b — slot layout (owner decision, 2026-12-11)
**Android stays on slot `a`; the port goes to slot `b`; switch with `fastboot set_active a|b`.**
That is the rodin layout (iRinOS): HyperOS on `a` untouched, the port on `b`.

Before the first write to slot `b`, back up (read via root/KernelSU, store outside the repo):
`boot_b`, `init_boot_b`, `vendor_boot_b`, `dtbo_b`, `vbmeta_b`, `vbmeta_system_b`, `vbmeta_vendor_b`, `lk_b`,
`preloader_raw`, `nvram`, `nvdata`, `persist`. Verify each dump's size against the GPT before trusting it.

`fastboot flash boot_b` needs a 64 MiB-max image (`partition-size:boot_b = 0x04000000`); `init_boot_b` is 8 MiB.
Nothing is written until the image exists and has been through a host test.

### Step 0c — build environment (open)
The kernel/UEFI build needs Linux (`make phone`, clang, u-boot build). On this Windows machine the practical options are
WSL2, a Linux VM, or the project's GitHub Actions workflow. Decide before step 2.


- Files: `docs/device-proc-iomem.txt` ← `/proc/iomem` (already readable here), `board.dts` (`loader.fb-base`,
  `boot.bootargs`, `boot.cpus`), `soc.dtsi` (copy as-is: GIC `0x0c400000/0x0c440000`, UFS `0x112b0000`, PSCI smc,
  8 cores, `small-cores = 0x70`).
- Follow: `nvhv460-sketch/UniXNU-rodin@224c29a:docs/device-proc-iomem.txt` and
  `YuriRinkashime/hakios-rodin@432c86d:board.dts`.
- klee specifics: 8 GiB (DRAM `0x40000000`–`0x23FFFFFFF`), LK framebuffer base **must be read from LK** (rodin uses
  `0xfcc20000`; do not assume).
- **Risk:** wrong `fb-base` = no console; wrong high-memory extent = translation faults on the first boot.

### Step 2 — loader + UEFI, first boot from RAM
- `uefi-profiles/poco/klee/`: `poco_klee_defconfig`, `mt6899-poco-klee.dts`, `files/board/mediatek/hakios-klee.env`,
  `profile.env`, `README.md`.
- Copy from `hakios-rodin@432c86d:uefi-profiles/poco/rodin/` (u-boot board/DRAM bring-up in
  `arch/arm/mach-mediatek/*`, `cmd/hakios.c`, `efi_gop.c`, `video-uclass.c`).
- Build: `make phone FROM=<you>/hakios-klee DEVICE=klee` in a `hakios-xnu-kernel` checkout → `boot.img` → `fastboot boot`.
- **Risk:** this is where it hangs; see §5 (debug wired in from the first image).

### Step 3 — screen
- Panel `p10_36_02_0a` 1268×2756 DSC+VDO, 120 Hz. Sources: `klee-devs/device_xiaomi_klee-kernel` LCM driver,
  vendor `dtbo.img`, `emir34-34/arch-poco-x8-pro` panel notes; rodin's `o10_42_02_0a` as the shape to follow.
- Start with the LK framebuffer + `GopFramebuffer` (software draw, `gpu=0`), exactly like rodin's verified stage.

### Step 4 — storage
- UFS host `0x112b0000` (identical to rodin). Read-only probe first (`ufs_ro_probe=0x112b0000`), then `LUN 2` Darwin
  partition only after you approve repartitioning.
- **Risk (high):** UFS reference-clock misconfiguration caused an incident on rothko; do not enable writes until the RO
  probe and GPT read are verified. Carving a `darwin` partition shrinks and reformats `userdata` = **data loss**.

### Step 5 — touch and buttons
- Buttons: MT6363 PMIC keys, same route as rodin (`buttons=1`) — expect this to work early.
- Touch: **Novatek `NVT-ts-spi` on spi1** — klee differs from rodin's Goodix GT9916K, so a new driver is required.
  Read `klee-devs/device_xiaomi_klee-kernel` (`drivers/input/touchscreen/novatek/*`), map IRQ/reset/AVDD GPIOs from
  `/sys/bus/spi/devices/spi1.0/of_node/*`, then implement behind the HakiOS input component (C shim + thin Rust where
  the framework allows).

### Step 6 — GPU acceleration (Mali-G720 MC8, CSF)
- Nothing to reuse from rodin (GPU is "planned" there). Path: **Panthor** kernel driver + `PanVK`/`hakios-metal`, and
  the tracker's Mali Metal precedents (`note8` HakiosMetal AIR→NIR→Panfrost is Valhall; G720 is CSF so Panthor).
- First milestone that is verifiable: GPU MMU + firmware (`mali_csffw.bin` from the vendor image) loading, a command
  stream that clears the screen; then Metal on top.
- Known issues to pre-empt: white widgets (no HW HEVC → CMPhoto `-12900`), black UI (refused Metal heap/format),
  GPU fault recovery (log and recover, cf. Tab S7+).

### Step 7 — Wi-Fi and audio
- Wi-Fi: Connac2x/MT7902-class, firmware from your own vendor image (`connsys_wifi` partition); rodin's UniXNU record
  lists the same chip. Start with scan/assoc over the HakiOS net component, virtio-net for host tests.
- Audio: MT6368 (`mt6899-mt6368` ALSA card), smart PA. Reference: rodin record (audio "implemented" at DT level) and
  `oosexgang/hakios-xnu-kernel` audio drivers.

## 4. What is risky or destructive (needs your explicit yes)

| Action | Effect |
|---|---|
| `fastboot boot <image>` | RAM only, nothing written. Safe. |
| `fastboot flash boot_b` / `init_boot_b` | Writes slot B; reversible, but a mistake can leave the phone unbootable until reflashed. |
| `fastboot flash lk` / `preloader` / `vbmeta` | **Never.** A stock `lk` relocks the bootloader. |
| Repartition for a `darwin` APFS partition | **Wipes `userdata`** and needs a full GPT/partition backup first. |
| Flashing a full IPSW-derived userland | Needs your own IPSW; nothing Apple-owned goes in the repo. |

## 5. Debug from the first image (before the first boot)

- Install the reference CLIs: `cargo install --git https://github.com/akshaynexus/iOSPlus10 op10tool` and
  `cargo install --git https://github.com/akshaynexus/OneiOS oneios-tool` (MIT).
- New tool in the repo: **`kleetool`** (Rust, one binary) wrapping both instead of reimplementing:
  - `kleetool boot-log` — capture + decode the boot log (`op10tool bootlog` over USB; `oneios-tool` over adb when hosted)
  - `kleetool log --follow` — live console (UDP 5140 over USB on a native boot; adb `xnuhost.log`/`dmesg` otherwise)
  - `kleetool panic` — fetch and symbolize the last panic (`op10tool`, `oneios-tool sym kernel`)
  - `kleetool ctl` — USB command server (`op10tool ctl`, UDP 5141)
  - `kleetool phone` — stage/check images over adb (`oneios-tool phone`, `oneios-image`)
- Port into the first image: `0367-negroni-bootlog.patch` (console of the last boots kept on `userdata`, survives losing
  USB), `0360-negroni-panic-usb.patch` (USB stays alive after a panic), and the negroni USB-Ethernet gadget
  (`scripts/debug/usblog.sh`, UDP 5140). Sources: `akshaynexus/iOSPlus10@main:patches/xnu/README-bootlog.md`,
  `README-panic.md`, `README-usb.md`.
- Dependencies come from crates.io first (`uefi`, `android-sparse`, `plist`, `object`, `gimli`, `addr2line`, `clap`, …)
  and from `akshaynexus/OneiOS` crates as git dependencies (`oneios-image`, `oneios-ksym`, `oneios-phone`, …).

## 6. Tracker

1. `login` (GitHub gist proof, needs `gh auth login` once).
2. `repo-add <you>/hakios-klee --new-device "POCO X8 Pro" --model klee --soc "Dimensity 8400 Ultra (MT6899)"`.
3. `repo-lineage` as in §2; `status-set klee boot in-progress --detail "board.dts/soc.dtsi + UEFI profile; no boot yet" --source <repo>`.
4. Keep the page current per the skill; ask before every image/video upload; only claim what a log shows.

## 7. First session commits

1. `chore: scaffold hakios-klee from hakios-rodin` (board/soc/uefi-profiles/docs + REFS/HARDWARE)
2. `feat(kleetool): unified boot-log/panic/ctl/phone wrapper`
3. `chore: tracker skill + AGENTS.md + .gitignore`
