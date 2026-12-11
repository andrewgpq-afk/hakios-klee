#!/usr/bin/env python3
"""Build the two slot-B images for klee from a U-Boot build and the kernel payload.

The stock bootloader on the POCO X8 Pro has no `fastboot boot` (proven 2026-12-11),
so the RAM-boot image cannot be used: the port boots from slot B instead.

  boot.img       Android boot image v4
                 kernel  = gzip(u-boot.bin) [+ u-boot.dtb]
                 ramdisk = HKUB(loader.efi, payload.gz)
  init_boot.img  Android boot image v4
                 kernel  = none
                 ramdisk = HKUB(loader.efi, payload.gz)

The same HKUB is in both ramdisks on purpose: MediaTek LK decides which initrd it
passes in /chosen (it concatenates vendor_boot and init_boot), and U-Boot's
`hakios load` scans all of them for the first valid HKUB. Putting it in both
removes that guess.

The payload is gzipped because the XNUP kernel bundle is larger than the 8 MiB
init_boot/boot partitions; U-Boot's take_payload_gz() expands it into
PAYLOAD_BASE (0xac000000) and checks the XNUP magic.

This is a build-time tool. Nothing of Apple's is read or written: the payload
comes from the kernel build, the loader's identity is baked in there.

Header layout (AOSP boot image v4, header_size 1584, page 4096):
  0 magic[8] | 8 kernel_size | 12 ramdisk_size | 16 os_version
  20 header_size | 24 reserved[4] | 40 header_version
  44 cmdline[1536] | 1580 signature_size
"""
import argparse
import gzip
import hashlib
import struct
import zlib
from pathlib import Path

MAGIC = b"ANDROID!"
PAGE = 4096
HEADER_SIZE = 1584
HEADER_VERSION = 4
OS_VERSION = 0x220001AB  # what the phone's own boot_a/init_boot_a use (Android 17)
HKUB_MAGIC = b"HKUB"
HKUB_VERSION = 1
PAYLOAD_MAGIC = b"XNUP"


def hkub(entries):
    """HKUB v1: 16-byte header + 32 bytes per entry, entries 4 KiB aligned, CRC-32 each."""
    header_size = 16 + 32 * len(entries)
    first = (header_size + 0xFFF) & ~0xFFF
    table = bytearray()
    body = bytearray()
    for name, data in entries:
        encoded = name.encode("ascii")
        if len(encoded) >= 16:
            raise ValueError(f"HKUB entry name too long: {name}")
        table += struct.pack("<16sIIII", encoded, first + len(body), len(data),
                             zlib.crc32(data), 0)
        body += data
        body += b"\0" * (-len(body) % 0x1000)
    head = struct.pack("<4sIII", HKUB_MAGIC, HKUB_VERSION, len(entries), header_size) + table
    return head + b"\0" * (first - len(head)) + body


def boot_image(kernel, ramdisk):
    """Android boot image v4 (no load addresses in the header; LK picks them)."""
    header = struct.pack("<8sIIIII", MAGIC, len(kernel), len(ramdisk), OS_VERSION,
                         HEADER_SIZE, 0)                    # + reserved[0] = 0
    header += b"\0" * 12                                     # reserved[1..3]
    header += struct.pack("<I", HEADER_VERSION)              # offset 40
    header += b"\0" * 1536                                   # cmdline
    header += struct.pack("<I", 0)                           # signature_size (v4)
    assert len(header) == HEADER_SIZE, len(header)

    def page(data):
        return data + b"\0" * (-len(data) % PAGE)

    return page(header) + page(kernel) + page(ramdisk)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--u-boot", type=Path, required=True, help="u-boot.bin (AArch64 ARMd image)")
    p.add_argument("--dtb", type=Path, help="u-boot.dtb, appended after the gzipped U-Boot")
    p.add_argument("--loader", type=Path, required=True, help="loader.efi from the kernel build")
    p.add_argument("--payload", type=Path, required=True, help="klee.payload (XNUP)")
    p.add_argument("--out-dir", type=Path, default=Path("build/images"))
    p.add_argument("--partition-limit", type=int, default=8 * 1024 * 1024,
                   help="init_boot partition size in bytes (default 8 MiB)")
    a = p.parse_args()

    ub = a.u_boot.read_bytes()
    if len(ub) < 64 or ub[0x38:0x3C] != b"ARM\x64":
        p.error(f"{a.u_boot}: not an AArch64 Linux image (no ARMd header)")
    loader = a.loader.read_bytes()
    if not loader.startswith(b"MZ"):
        p.error(f"{a.loader}: not a UEFI application")
    payload = a.payload.read_bytes()
    if payload[:4] != PAYLOAD_MAGIC:
        p.error(f"{a.payload}: not an XNUP payload")

    payload_gz = gzip.compress(payload, compresslevel=9, mtime=0)
    disk = hkub([("payload.gz", payload_gz), ("loader", loader)])

    kernel = gzip.compress(ub, compresslevel=6, mtime=0)
    if a.dtb:
        kernel += a.dtb.read_bytes()

    init_boot = boot_image(b"", disk)
    boot = boot_image(kernel, disk)

    a.out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (("init_boot.img", init_boot), ("boot.img", boot)):
        path = a.out_dir / name
        path.write_bytes(data)
        print(f"{path}: {len(data)} bytes  SHA256 {hashlib.sha256(data).hexdigest()}")

    print(f"payload: {len(payload)} -> {len(payload_gz)} bytes gzipped")
    print(f"HKUB ramdisk: {len(disk)} bytes")
    if len(init_boot) > a.partition_limit:
        p.error(f"init_boot.img is {len(init_boot)} bytes, larger than the "
                f"{a.partition_limit}-byte partition")


if __name__ == "__main__":
    main()
