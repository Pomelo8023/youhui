# -*- coding: utf-8 -*-
"""列出 ShortDrama.vue 里只在它这里出现过的汉字，附上下文，用于人工确认乱码。"""
import collections
import os
import re

ROOT = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src"
TARGET = os.path.join(ROOT, "views", "ShortDrama.vue")

others = set()
for base, _, names in os.walk(ROOT):
    for n in names:
        p = os.path.join(base, n)
        if not n.endswith((".vue", ".ts")) or p == TARGET:
            continue
        for ch in open(p, encoding="utf-8").read():
            if "\u4e00" <= ch <= "\u9fff":
                others.add(ch)

text = open(TARGET, encoding="utf-8").read()
lines = text.splitlines()

freq = collections.Counter(ch for ch in text if "\u4e00" <= ch <= "\u9fff")
odd = [ch for ch in freq if ch not in others]
odd.sort(key=lambda c: -freq[c])

print("只在 ShortDrama 出现的汉字:", len(odd), " 出现次数合计:", sum(freq[c] for c in odd))
print("=" * 70)
for ch in odd:
    ctxs = []
    for i, line in enumerate(lines, 1):
        idx = line.find(ch)
        if idx >= 0:
            s = max(0, idx - 14)
            ctxs.append(f"L{i}: …{line[s:idx + 15].strip()}…")
            if len(ctxs) >= 2:
                break
    print(f"\n[{ch}] U+{ord(ch):04X} x{freq[ch]}")
    for c in ctxs:
        print("   " + c)
