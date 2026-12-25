# -*- coding: utf-8 -*-
"""找出 src 里所有疑似编码损坏的中文，按字符聚合打印上下文，便于人工核对改法。"""
import collections
import os
import re

ROOT = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src"

# 常见字基线：从所有文件里收集，但只用频率较高的字（>=2 次）作为"正常字"
files = []
for base, _, names in os.walk(ROOT):
    for n in names:
        if n.endswith((".vue", ".ts")):
            files.append(os.path.join(base, n))

texts = {f: open(f, encoding="utf-8").read() for f in files}

freq = collections.Counter()
for f, t in texts.items():
    for ch in t:
        if "\u4e00" <= ch <= "\u9fff":
            freq[ch] += 1

common = {ch for ch, c in freq.items() if c >= 3}

suspect = collections.defaultdict(list)
for f, t in texts.items():
    for line_no, line in enumerate(t.splitlines(), 1):
        for i, ch in enumerate(line):
            if "\u4e00" <= ch <= "\u9fff" and ch not in common:
                ctx = line[max(0, i - 12):i + 13].strip()
                key = (os.path.basename(f), ch)
                if len(suspect[key]) < 3:
                    suspect[key].append((line_no, ctx))

total_lines = 0
print("可疑字符种类:", len(suspect))
for (fname, ch), items in sorted(suspect.items(), key=lambda kv: -len(kv[1])):
    total = freq[ch]
    print(f"\n[{ch}] U+{ord(ch):04X} 次数={total} 文件={fname}")
    for ln, ctx in items:
        print(f"   L{ln}: …{ctx}…")
print("\n合计可疑字符出现次数:", sum(freq[ch] for _, ch in suspect))
