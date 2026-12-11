# Agent instructions — hakios-klee

## iOSOnAnd tracker

This port's per-phone status is on the iOSOnAnd tracker: https://hackios.appaiproxy.com/device/poco-x8-pro (device slug
`poco-x8-pro`, repo `andrewgpq-afk/hakios-klee`).
Follow the `iosonand-tracker` skill (`.claude/skills/iosonand-tracker/SKILL.md`; latest at
https://hackios.appaiproxy.com/SKILL.md):

- keep `cli.mjs` outside the repo (`~/.local/share/iosonand/cli.mjs`) and read/verify its sha256 before running;
- the maintainer chose **auto** for tracker updates: after a boot that proves or breaks something, update the area states,
  notable features, the GPU record and GPU issues yourself, with a public `--source`, then report what changed.
  Release/progress posts: **ask** first. Images and videos: **always ask** and show the file and caption before
  uploading, even when updates are auto;
- never include personal data, vendor files or keys; only claim what a log, capture or pushed doc shows.
- anything unproven stays `unknown`. A host test or a successful build does not make an area `works`.

## Language and crate-import rules

- Rust first for boot tools, loaders, host tools, daemons and services. C or C++ only where Rust cannot go: XNU itself,
  IOKit C++ interfaces, patches to existing C/C++ code, and vendor ABIs. No Python in anything that ships or runs on the
  device; Python is fine for small dev scripts.
- Do not rewrite what already exists. Popular crates.io libraries first (`uefi`, `android-sparse`, `lzfse_rust`,
  `lzma-rs`, `flate2`, `zip`, `plist`, `simple_asn1`, `object`, `goblin`, `gimli`, `addr2line`, `clap`, `ureq`, ...).
- Then `akshaynexus/OneiOS` crates as Cargo git dependencies (`oneios-image`, `oneios-ksym`, `oneios-phone`, ...) and the
  `op10tool` / `oneios-tool` binaries (`cargo install --git ...`).
- Only when nothing above covers it, write new code — as subcommands of `kleetool`, in the same style.
- Keep licenses and credit every imported or reused crate. GPL code (most Linux drivers) is a reference unless the
  port's license allows otherwise.

## Debugging

`kleetool` is the single entry point: `boot-log`, `log --follow`, `panic`, `ctl`, `phone`. It wraps `op10tool`
(akshaynexus/iOSPlus10) and `oneios-tool` (akshaynexus/OneiOS) — call them, do not reimplement them.

## Phone safety

- Never flash `lk`, `preloader` or `vbmeta`. The phone runs a patched LK (Fenrir) that reports locked while verification
  is off; a stock or wrongly patched `lk` can relock or brick it.
- Debug with one-shot `fastboot boot` (RAM only). Flash a slot only after a step is stable for days.
- Ask before anything that writes a partition or wipes data.
