"""Read the verified product_a extent of the supported dada CN fastboot release."""
import hashlib
from pathlib import Path
import shutil
import struct
import tarfile

# LP metadata for OS3.0.307.0.WOCCNXM gives one linear extent on super.
PRODUCT_START = 3593469952
PRODUCT_SIZE = 4214845440
PRODUCT_HASH = "42d8091ad62046eb6f187ff2dc6d90c50b63341ce7e0731f9769dd79c7e29b53"
SUPER_SIZE = 10407594292
BLOCK = 4 * 1024 * 1024


def exact(stream, size):
    data = stream.read(size)
    if len(data) != size:
        raise ValueError("固件不完整")
    return data


def read_product(stream, output):
    header = exact(stream, 28)
    magic, major, _, file_header, chunk_header, block_size, _, count, _ = struct.unpack("<I4H4I", header)
    if (magic, major, file_header, chunk_header, block_size) != (0xED26FF3A, 1, 28, 12, 4096) or count > 100000:
        raise ValueError("不支持的 super.img 稀疏格式")
    end = PRODUCT_START + PRODUCT_SIZE
    digest = hashlib.sha256()
    position = 0
    with output.open("wb") as image:
        for _ in range(count):
            kind, _, blocks, total = struct.unpack("<2H2I", exact(stream, 12))
            size = blocks * block_size
            payload = total - 12
            if kind == 0xCAC4 and payload == 4 and size == 0:
                exact(stream, 4)
                continue
            if {0xCAC1: size, 0xCAC2: 4, 0xCAC3: 0}.get(kind) != payload:
                raise ValueError("无效的稀疏数据块")
            start = max(PRODUCT_START, position)
            length = max(0, min(end, position + size) - start)
            pattern = exact(stream, 4) if kind == 0xCAC2 else bytes(4)
            if kind == 0xCAC1:
                skip = start - position if length else size
                stream.seek(skip, 1)
            left = length
            while left:
                take = min(left, BLOCK)
                data = exact(stream, take) if kind == 0xCAC1 else pattern * (take // 4)
                image.write(data)
                digest.update(data)
                left -= take
            position += size
            # For each overlapping RAW extent we consume up to end or the chunk boundary.
            if position >= end:
                break
        if image.tell() != PRODUCT_SIZE or digest.hexdigest() != PRODUCT_HASH:
            raise ValueError("product_a 与支持的国行版本不匹配")


def extract_partition(source: Path, work: Path):
    target = work / "product.img"
    if shutil.disk_usage(work).free < PRODUCT_SIZE + 32 * 1024**2:
        raise OSError("临时目录至少需要约 4 GiB 可用空间")
    if source.name.lower() == "super.img":
        if source.stat().st_size != SUPER_SIZE:
            raise ValueError("super.img 版本或大小不匹配")
        with source.open("rb") as stream:
            read_product(stream, target)
        return target
    with source.open("rb") as raw:
        compressed = raw.read(2) == b"\x1f\x8b"
        raw.seek(0)
        # Stream .tgz in order. Plain .tar can seek over preceding members.
        mode = "r:gz" if compressed else "r:"
        with tarfile.open(fileobj=raw, mode=mode, bufsize=1024 * 1024) as archive:
            for entry in archive:
                if entry.isfile() and entry.name.endswith("/images/super.img"):
                    if entry.size != SUPER_SIZE:
                        raise ValueError("线刷包版本或 super.img 大小不匹配")
                    with archive.extractfile(entry) as stream:
                        read_product(stream, target)
                    return target
    raise ValueError("线刷包里找不到 images/super.img")
