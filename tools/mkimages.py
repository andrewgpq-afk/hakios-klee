#!/usr/bin/env python3
"""Build the two slot-B images for klee from a U-Boot build and the kernel payload.

The stock bootloader on the POCO X8 Pro has no `fastboot boot` (proven 2026-12-11),
so the RAM-boot image cannot be used: the port boots from slot B instead.

  boot.img       Android boot image v4
                 kernel  = LZ4-legacy(u-boot.bin)   (or gzip + DTB with --kernel-format gzip)
                 ramdisk = HKUB(loader.efi, payload.gz)
  init_boot.img  Android boot image v4
                 kernel  = none
                 ramdisk = HKUB(loader.efi, payload.gz)

The same HKUB is in both ramdisks on purpose: MediaTek LK decides which initrd it
passes in /chosen (it concatenates vendor_boot and init_boot), and U-Boot's
`hakios load` scans all of them for the first valid HKUB. Putting it in both
removes that guess.

The boot kernel is LZ4-legacy compressed, the format LK itself decompresses for
Android's boot_a and the shape this phone is proven to chain-boot (2026-12-08/10
prior workspace); gzip works too but is kept only as an option.

The payload is gzipped because the XNUP kernel bundle is larger than the 8 MiB
init_boot/boot partitions; U-Boot's take_payload_gz() expands it into
PAYLOAD_BASE (0xac000000) and checks the XNUP magic.

This is a build-time tool. Nothing of Apple's is read or written: the payload
comes from the kernel build, the loader's identity is baked in there.

Header layout (AOSP boot image v4, header_size 1584, page 4096):
  0 magic[8] | 8 kernel_size | 12 ramdisk_size | 16 os_version
  20 header_size | 24 reserved[4] | 40 header_version
  44 cmdline[1536] | 1580 signature_size

LK on this phone chains slot B through its own `vbmeta_b`, so each image must also
carry a parseable AVB hash footer at the end of the partition. Use `--avb` to add
one with the AOSP test key (the same footer shape the device already boots); a
plain image is rejected with `boot_b: Error verifying vbmeta image: invalid
vbmeta header` before U-Boot ever runs.
"""
import argparse
import gzip
import hashlib
import os
import struct
import subprocess
import sys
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
    """HKUB v1: 16-byte header + 32 bytes per entry, entries packed after the
    header (16-byte aligned), CRC-32 each — the layout U-Boot's hakios cmd
    reads and the proven slot-B chain used."""
    header_size = 16 + 32 * len(entries)
    table = bytearray()
    body = bytearray()
    for name, data in entries:
        encoded = name.encode("ascii")
        if len(encoded) >= 16:
            raise ValueError(f"HKUB entry name too long: {name}")
        table += struct.pack("<16sIIII", encoded, header_size + len(body), len(data),
                             zlib.crc32(data), 0)
        body += data
        body += b"\0" * (-len(body) % 16)
    head = struct.pack("<4sIII", HKUB_MAGIC, HKUB_VERSION, len(entries), header_size) + table
    return head + body


def lz4_legacy(data):
    """LZ4 legacy frame (magic 0x184C2102) holding one compressed block — the
    format MediaTek LK decompresses a boot kernel from."""
    import ctypes
    import ctypes.util
    libname = ctypes.util.find_library("lz4")
    if not libname:
        raise SystemExit("liblz4 not found: install lz4 (e.g. apt install liblz4-1)")
    lib = ctypes.CDLL(libname)
    lib.LZ4_compressBound.argtypes = [ctypes.c_int]
    lib.LZ4_compressBound.restype = ctypes.c_int
    lib.LZ4_compress_default.argtypes = [ctypes.c_char_p, ctypes.c_char_p,
                                         ctypes.c_int, ctypes.c_int]
    lib.LZ4_compress_default.restype = ctypes.c_int
    bound = lib.LZ4_compressBound(len(data))
    dst = ctypes.create_string_buffer(bound)
    csize = lib.LZ4_compress_default(data, dst, len(data), bound)
    if csize <= 0:
        raise SystemExit("LZ4 compression failed")
    return b"\x02\x21\x4c\x18" + struct.pack("<I", csize) + dst.raw[:csize]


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


def add_avb_footer(avbtool, key, image, partition, partition_size):
    """Append the AVB hash footer LK needs to chain this partition.

    The footer pads the image file to the full partition size, so the flashed
    file and the partition read back with the same SHA-256.
    """
    cmd = [sys.executable, str(avbtool), "add_hash_footer",
           "--image", str(image),
           "--partition_name", partition,
           "--partition_size", str(partition_size),
           "--algorithm", "SHA256_RSA4096",
           "--key", str(key),
           "--prop", f"com.android.build.{partition}.os_version:15",
           "--prop", f"com.android.build.{partition}.security_patch:2026-08-01"]
    subprocess.run(cmd, check=True)
    data = image.read_bytes()
    print(f"{image}: {len(data)} bytes (AVB footer for {partition})"
          f"  SHA256 {hashlib.sha256(data).hexdigest()}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--u-boot", type=Path, required=True, help="u-boot.bin (AArch64 ARMd image)")
    p.add_argument("--dtb", type=Path, help="u-boot.dtb, appended after the gzipped U-Boot (gzip format only)")
    p.add_argument("--kernel-format", choices=("lz4", "gzip"), default="lz4",
                   help="boot kernel compression (default lz4: LZ4 legacy, the proven shape)")
    p.add_argument("--loader", type=Path, required=True, help="loader.efi from the kernel build")
    p.add_argument("--payload", type=Path, required=True, help="klee.payload (XNUP)")
    p.add_argument("--out-dir", type=Path, default=Path("build/images"))
    p.add_argument("--partition-limit", type=int, default=8 * 1024 * 1024,
                   help="init_boot partition size in bytes (default 8 MiB)")
    p.add_argument("--boot-partition-size", type=int, default=64 * 1024 * 1024,
                   help="boot partition size in bytes (default 64 MiB)")
    p.add_argument("--avb", action="store_true",
                   help="add an AVB hash footer with the AOSP test key, so LK can"
                        " chain each image; required for a slot-B flash on klee")
    p.add_argument("--avbtool", type=Path, default=Path.home() / "android-tools/avb/avbtool.py",
                   help="avbtool.py (default ~/android-tools/avb/avbtool.py)")
    p.add_argument("--avb-key", type=Path,
                   default=Path.home() / "android-tools/avb/test/data/testkey_rsa4096.pem",
                   help="RSA4096 test key for the footer signature")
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
    disk = hkub([("loader", loader), ("payload.gz", payload_gz)])

    if a.kernel_format == "lz4":
        kernel = lz4_legacy(ub)
    else:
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

    if a.avb:
        if not a.avbtool.is_file():
            p.error(f"--avbtool not found: {a.avbtool}")
        if not a.avb_key.is_file():
            p.error(f"--avb-key not found: {a.avb_key}")
        # the footer vbmeta (~2.3 KiB) must fit inside the partition too
        if len(init_boot) > a.partition_limit - 8192:
            p.error(f"init_boot.img is {len(init_boot)} bytes; no room for the "
                    f"AVB footer inside the {a.partition_limit}-byte partition")
        add_avb_footer(a.avbtool, a.avb_key, a.out_dir / "boot.img",
                       "boot", a.boot_partition_size)
        add_avb_footer(a.avbtool, a.avb_key, a.out_dir / "init_boot.img",
                       "init_boot", a.partition_limit)


if __name__ == "__main__":
    main()
