"""Reconstruct the two pinned OEM APKs from selected byte ranges of the official full OTA."""
import hashlib
import http.client
import json
import lzma
from pathlib import Path
import urllib.error
import urllib.request

from build import HASHES, ROOT, ROM

FILENAME = f"dada-ota_full-{ROM}-user-16.0-135abb5f28.zip"
HOSTS = ("cdnorg.d.miui.com", "bn.d.miui.com")
OTA_SIZE = 8_474_789_452
OP_SIZE = 2 * 1024 * 1024
CLUSTER = 4096


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_range(open_url, host, start, length):
    if start < 0 or not 0 < length <= 5 * 1024 * 1024 or start + length > OTA_SIZE:
        raise ValueError("OTA 范围超出预期")
    end = start + length - 1
    request = urllib.request.Request(f"https://{host}/{ROM}/{FILENAME}", headers={
        "Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"})
    with open_url(request, timeout=45) as response:
        expected = f"bytes {start}-{end}/{OTA_SIZE}"
        if response.status != 206 or response.headers.get("Content-Range") != expected:
            raise ValueError(f"服务器没有返回指定区间（HTTP {response.status}）")
        if response.headers.get("Content-Encoding", "identity").lower() != "identity":
            raise ValueError("服务器改变了响应的编码")
        size = response.headers.get("Content-Length")
        if size is not None and int(size) != length:
            raise ValueError("响应长度不符")
        data = response.read(length + 1)
        if len(data) != length:
            raise ValueError("OTA 分段下载不完整")
        return data


def operation_groups(ops):
    group = []
    for op in ops:
        if group and op["offset"] != group[-1]["offset"] + group[-1]["length"]:
            yield group
            group = []
        group.append(op)
    if group:
        yield group


def decode_group(data, group):
    blocks = {}
    position = 0
    for op in group:
        blob = data[position:position + op["length"]]
        if hashlib.sha256(blob).hexdigest() != op["sha256"]:
            raise ValueError("OTA 数据块 SHA-256 不匹配")
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=96 * 1024**2)
        raw = decoder.decompress(blob, max_length=OP_SIZE + 1)
        if len(raw) != OP_SIZE or not decoder.eof or decoder.unused_data:
            raise ValueError("OTA 数据块解压校验失败")
        blocks[op["product_offset"]] = raw
        position += len(blob)
    return blocks


def download_blocks(ops):
    opener = urllib.request.build_opener(NoRedirect())
    blocks = {}
    for group in operation_groups(ops):
        first = group[0]["offset"]
        size = sum(item["length"] for item in group)
        errors = []
        for host in HOSTS:
            try:
                data = read_range(opener.open, host, first, size)
                blocks.update(decode_group(data, group))
            except (OSError, ValueError, lzma.LZMAError, http.client.HTTPException, EOFError) as error:
                errors.append(f"{host}: {error}")
                continue
            print(f"{host}  HTTP 206  {first}..{first+size-1}  {size:,} bytes", flush=True)
            break
        else:
            raise OSError("小米 CDN 分段读取失败：" + " / ".join(errors))
    return blocks


def expand_cluster(cluster, wanted):
    """EROFS LZ4 block with leading zero padding; stop at the indexed logical size."""
    if not 0 < wanted <= 1024 * 1024:
        raise ValueError("无效的 EROFS 逻辑簇大小")
    src = cluster.lstrip(b"\x00")
    pos = 0
    output = bytearray()

    def extended(n):
        nonlocal pos
        if n == 15:
            while pos < len(src):
                value = src[pos]
                pos += 1
                n += value
                if value != 255:
                    return n
            raise ValueError("不完整的 LZ4 长度")
        return n

    while pos < len(src) and len(output) < wanted:
        token = src[pos]
        pos += 1
        size = extended(token >> 4)
        if pos + size > len(src):
            raise ValueError("不完整的 LZ4 字面量")
        output.extend(src[pos:pos + size])
        pos += size
        if len(output) >= wanted:
            break
        if pos + 2 > len(src):
            raise ValueError("不完整的 LZ4 匹配")
        distance = int.from_bytes(src[pos:pos + 2], "little")
        pos += 2
        count = min(4 + extended(token & 15), wanted - len(output))
        if not 0 < distance <= len(output):
            raise ValueError("无效的 LZ4 匹配距离")
        pattern = output[-distance:]
        output.extend((pattern * ((count + distance - 1) // distance))[:count])
    if len(output) < wanted:
        raise ValueError("EROFS 簇解压不完整")
    return output[:wanted]


def official_apks(work):
    plan = json.loads((ROOT / "official-ota.json").read_text(encoding="utf-8"))
    blocks = download_blocks(plan["operations"])
    apks = {}
    for name in HASHES:
        layout = plan["files"][name]
        position = layout["product_offset"]
        apk = bytearray()
        for logical_size in layout["lengths"]:
            base = position - position % OP_SIZE
            offset = position - base
            cluster = blocks[base][offset:offset + CLUSTER]
            if len(cluster) != CLUSTER:
                raise ValueError("缺少 EROFS 簇")
            apk.extend(expand_cluster(cluster, logical_size) if logical_size else cluster)
            position += CLUSTER
        if hashlib.sha256(apk).hexdigest() != HASHES[name]:
            raise ValueError(f"还原的 {name}.apk 哈希不匹配")
        path = work / (name + ".apk")
        path.write_bytes(apk)
        apks[name] = path
    return apks
