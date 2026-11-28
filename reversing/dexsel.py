# -*- coding: utf-8 -*-
"""从 APK 的 dex 里抽取字符串池，按关键词过滤（无需 jadx）"""
import re, sys, zipfile, io, os

APK = sys.argv[1] if len(sys.argv) > 1 else None
KEYWORDS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["QRLogin"]

def uleb128(b, p):
    result = shift = 0
    while True:
        byte = b[p]; p += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, p
        shift += 7

def dex_strings(buf):
    if buf[:4] != b"dex\n":
        return []
    size = int.from_bytes(buf[0x38:0x3C], "little")
    off = int.from_bytes(buf[0x3C:0x40], "little")
    if size > 2_000_000 or off <= 0 or off >= len(buf):
        return []
    out = []
    for i in range(size):
        p = off + i * 4
        if p + 4 > len(buf):
            break
        data_off = int.from_bytes(buf[p:p + 4], "little")
        if data_off >= len(buf):
            continue
        try:
            _, q = uleb128(buf, data_off)
            end = buf.index(b"\x00", q)
            out.append(buf[q:end].decode("utf-8", "replace"))
        except Exception:
            continue
    return out

def main():
    z = zipfile.ZipFile(APK)
    dexes = [n for n in z.namelist() if re.match(r"classes\d*\.dex$", n)]
    print("APK entries:", len(z.namelist()), " dex:", dexes)
    total = 0
    hits = {}
    allmatches = []
    for n in dexes:
        buf = z.read(n)
        ss = dex_strings(buf)
        total += len(ss)
        for s in ss:
            for k in KEYWORDS:
                if k.lower() in s.lower():
                    allmatches.append((n, s))
                    break
    print("字符串总数:", total, " 命中:", len(allmatches))
    seen = set()
    for n, s in allmatches:
        key = (n, s)
        if key in seen:
            continue
        seen.add(key)
        print("%-16s %s" % (n, s))

if __name__ == "__main__":
    main()
