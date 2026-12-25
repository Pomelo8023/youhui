# -*- coding: utf-8 -*-
"""导出 ShortDrama.vue 中所有含可疑汉字的行，便于逐条改写。"""
import os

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

lines = open(TARGET, encoding="utf-8").read().splitlines()
out = []
for i, line in enumerate(lines, 1):
    bad = [ch for ch in line if "\u4e00" <= ch <= "\u9fff" and ch not in others]
    if bad:
        out.append(f"{i}\t{''.join(sorted(set(bad)))}\t{line.strip()}")

open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mojibake_lines.txt"), "w", encoding="utf-8").write("\n".join(out))
print("行数:", len(out))
