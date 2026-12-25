# -*- coding: utf-8 -*-
"""把 global.css 里多份 .dark-mode 变量块合并成一份，去掉 !important 打架。"""
import io
import re

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\styles\global.css"
lines = io.open(PATH, encoding="utf-8").read().split("\n")

def is_comment(line: str) -> bool:
    s = line.strip()
    return s.startswith("/*") or s.startswith("*") or s.endswith("*/") and s.startswith("*") or s == "*/"

# 1) 收集所有 .dark-mode { ... } 块
spans = []
i = 0
while i < len(lines):
    if lines[i].strip() == ".dark-mode {":
        j = i + 1
        while j < len(lines) and lines[j].strip() != "}":
            j += 1
        body = lines[i + 1 : j]
        props = [l.strip() for l in body if l.strip() and not is_comment(l)]
        only_tokens = bool(props) and all(re.match(r"^--[A-Za-z0-9-]+\s*:", p) for p in props)
        spans.append({"start": i, "end": j, "props": props, "only_tokens": only_tokens})
        i = j + 1
    else:
        i += 1

token_blocks = [s for s in spans if s["only_tokens"]]
print("待合并的变量块:", [(s["start"] + 1, len(s["props"])) for s in token_blocks])

# 2) 按文件顺序合并，后出现的覆盖先出现的
merged = {}
for block in token_blocks:
    for prop in block["props"]:
        name, _, value = prop.partition(":")
        value = value.strip().rstrip(";").replace("!important", "").strip()
        merged[name.strip()] = value

merged_block = ["/* 深色模式变量（单一来源；后面直接引用，不要再新增 .dark-mode {} 变量块） */", ".dark-mode {"]
for name, value in merged.items():
    merged_block.append(f"  {name}: {value};")
merged_block.append("}")
merged_block.append("")

# 3) 找到 :root 块结尾，作为插入点
root_end = None
for idx, line in enumerate(lines):
    if line.strip() == ":root {":
        j = idx + 1
        while j < len(lines) and lines[j].strip() != "}":
            j += 1
        root_end = j
        break
assert root_end is not None, ":root 未找到"

# 4) 从后往前删除旧变量块，再插入合并块
removed = 0
for block in sorted(token_blocks, key=lambda b: b["start"], reverse=True):
    del lines[block["start"] : block["end"] + 1]
    removed += 1

lines[root_end + 1 : root_end + 1] = merged_block

io.open(PATH, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("删除变量块:", removed, "合并后变量数:", len(merged))
