# -*- coding: utf-8 -*-
"""按行重写两个下拉框，修复上一脚本的错位。"""
import io

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\views\ShortDrama.vue"
lines = io.open(PATH, encoding="utf-8").read().split("\n")

def rewrite(vmodel: str, options: list) -> None:
    start = next(i for i, ln in enumerate(lines) if vmodel in ln and "<select" in ln)
    end = next(i for i in range(start, len(lines)) if "</select>" in lines[i])
    indent = lines[start][: len(lines[start]) - len(lines[start].lstrip())]
    lines[end] = indent + "</select>"
    lines[start + 1 : end] = [f"{indent}  <option>{o}</option>" for o in options]

rewrite('v-model="activeShot.shotSize"', ["大特", "特写", "近景", "中景", "中近景", "全景", "远景"])
rewrite('v-model="activeShot.cameraAngle"', ["平视", "俯视", "仰视", "背面", "过肩", "正面", "侧面"])

io.open(PATH, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("select open:", sum(1 for ln in lines if "<select" in ln), "close:", sum(1 for ln in lines if "</select>" in ln))
