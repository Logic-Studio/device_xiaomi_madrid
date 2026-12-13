"""Verify and extract the stock Madrid recovery archive on a host, offline."""

import argparse
import bz2
import hashlib
import lzma
from pathlib import Path
import struct

import lz4.block

# OS4.0.31.0.XEOCNXM only. Pin the ZIP prefix through the signed payload
# metadata and the contiguous vendor_boot operation data before decompressing.
PREFIX = 450033
DATA_OFFSET = 12169644115
DATA_SIZE = 62548769
XZ_SIZE = 12232191603 - DATA_OFFSET


def verify(data, digest, label):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{label}: wrong build or corrupt input")


def vendor_boot(package):
    with package.open("rb") as stream:
        verify(stream.read(PREFIX),
               "f0ee6eafd9d09e018489aee54de537a24ccf88c5f975821b51fe7af4922ff2e8",
               "OS4.0.31.0 OTA header")
        stream.seek(PREFIX + DATA_OFFSET)
        data = stream.read(DATA_SIZE)
    verify(data, "828d34be7e03dabcd353436fd29563a3e70ae495d3c67ce496885c7c32729b0d",
           "vendor_boot operations")
    # The pinned manifest has 38 adjacent REPLACE_XZ operations followed
    # by 26 REPLACE_BZ operations, each covering the next 512 blocks.
    image = lzma.decompress(data[:XZ_SIZE]) + bz2.decompress(data[XZ_SIZE:])
    verify(image, "3c5cc98678c678b64c21783eef3c3f349a9c720ef27162f25d0e739f65e14450",
           "vendor_boot")
    return image


def recovery(image):
    magic, version, page, _, _, size = struct.unpack_from("<8s5I", image)
    header, dtb, _, table_size, count, stride = struct.unpack_from("<IIQIII", image, 2096)
    if (magic, version, page) != (b"VNDRBOOT", 4, 4096) or table_size != count * stride:
        raise ValueError("unexpected vendor boot header")

    def align(n):
        return (n + page - 1) // page * page

    base = align(header)
    table = base + align(size) + align(dtb)
    matches = []
    for index in range(count):
        length, offset, kind, name = struct.unpack_from("<III32s", image, table + index * stride)
        if kind == 2 and name.rstrip(b"\0") == b"recovery":
            matches.append(image[base + offset:base + offset + length])
    if len(matches) != 1:
        raise ValueError("expected one recovery ramdisk")
    fragment = matches[0]
    verify(fragment, "a9eed11b9690420e7d28c036617e54b370afb8545a03277ee049722c28e1146b",
           "recovery fragment")

    # Legacy LZ4 uses independent blocks without a decompressed size field.
    pos = 4
    archive = bytearray()
    while pos < len(fragment):
        length, = struct.unpack_from("<I", fragment, pos)
        pos += 4
        if not length:
            break
        archive.extend(lz4.block.decompress(fragment[pos:pos + length],
                                            uncompressed_size=8 << 20))
        pos += length
    verify(archive, "247b2b920209069743115087183413fd4c066fc8f9743ac0cee503ea1aaec80e",
           "recovery CPIO")
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ota", type=Path)
    parser.add_argument("--extract", action="store_true", help="create stock-madrid-31.cpio")
    args = parser.parse_args()
    try:
        archive = recovery(vendor_boot(args.ota))
        if args.extract:
            with Path("stock-madrid-31.cpio").open("xb") as out:
                out.write(archive)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Verified madrid OS4.0.31.0 vendor_boot v4 recovery CPIO ({len(archive)} bytes)")


if __name__ == "__main__":
    main()
