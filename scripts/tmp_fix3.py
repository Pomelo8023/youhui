# -*- coding: utf-8 -*-
"""乱码修复 第三批：两个下拉框选项 + 剩余零散文案。"""
import io
import re

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\views\ShortDrama.vue"
text = io.open(PATH, encoding="utf-8").read()

def replace_select(vmodel: str, options: list) -> None:
    """把指定 v-model 的下拉框选项整体重写，保留缩进风格。"""
    global text
    start = text.index(vmodel)
    end = text.index("</select>", start)
    head_end = text.index(">", text.index("<select", start)) + 1
    indent_match = re.search(r"\n([ \t]*)<option", text[head_end:end])
    indent = indent_match.group(1) if indent_match else "              "
    body = "".join(f"\n{indent}<option>{opt}</option>" for opt in options)
    text = text[:head_end] + body + "\n" + text[end:]

replace_select('v-model="activeShot.shotSize"', ["大特", "特写", "近景", "中景", "中近景", "全景", "远景"])
replace_select('v-model="activeShot.cameraAngle"', ["平视", "俯视", "仰视", "背面", "过肩", "正面", "侧面"])

PAIRS = [
    ("'通过' : '朢过'", "'通过' : '未通过'"),
    ('// 项目摘要要', '// 项目摘要'),
    ('生成前校验场景昐有参考图', '生成前校验场景是否有参考图'),
    ("documentary: '纽片格，'", "documentary: '纪录片风格',"),
    ('// 棢查时', '// 检查时'),
    ('// 忍\nfunction handleKeydown', '// 快捷键\nfunction handleKeydown'),
    ('placeholder="爆炸、枪声、玻璃碎裂..."', 'placeholder="爆炸、枪声、玻璃碎裂..."'),
]

miss = []
for old, new in PAIRS:
    if old not in text:
        miss.append(old)
        continue
    text = text.replace(old, new)

io.open(PATH, "w", encoding="utf-8", newline="").write(text)
print("应用:", len(PAIRS) - len(miss), "/", len(PAIRS))
for m in miss:
    print("  未命中:", m)
