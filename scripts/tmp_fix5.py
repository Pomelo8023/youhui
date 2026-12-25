# -*- coding: utf-8 -*-
"""删除重复插入的视角下拉框，并修局部被截断的标签文案。"""
import io

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\views\ShortDrama.vue"
lines = io.open(PATH, encoding="utf-8").read().split("\n")

# 定位三段重复的 cameraAngle 块，保留第一段，删除后两段
idx = [i for i, ln in enumerate(lines) if 'v-model="activeShot.cameraAngle"' in ln]
print("cameraAngle 出现行:", [i + 1 for i in idx])
assert len(idx) == 3, "预期 3 段，实际 %d" % len(idx)

# 从第二段所在 form-item 起点删到第三段所在 form-item 结尾
start = idx[1]
while '<div class="form-item">' not in lines[start]:
    start -= 1
end = idx[2]
while '</div>' not in lines[end]:
    end += 1
del lines[start : end + 1]
print("已删除行:", start + 1, "-", end + 1)

text = "\n".join(lines)

PAIRS = [
    ('<label class="form-label">视频</label>\n            <select v-model="activeShot.cameraAngle"',
     '<label class="form-label">视角</label>\n            <select v-model="activeShot.cameraAngle"'),
    ('<!-- 台词和动-->', '<!-- 台词和动作 -->'),
    ('placeholder="台词或旁.."', 'placeholder="台词或旁白..."'),
    ('<!-- 音设置 -->', '<!-- 音效设置 -->'),
    ('<h4 class="section-title">音设置</h4>', '<h4 class="section-title">音效设置</h4>'),
    ('<label class="form-label"></label>\n              <input v-model="activeShot.ambientSound"',
     '<label class="form-label">环境音</label>\n              <input v-model="activeShot.ambientSound"'),
    ('placeholder="雨声、声.."', 'placeholder="雨声、风声..."'),
]
miss = []
for old, new in PAIRS:
    if old not in text:
        miss.append(old)
    text = text.replace(old, new)

io.open(PATH, "w", encoding="utf-8", newline="").write(text)
print("应用:", len(PAIRS) - len(miss), "/", len(PAIRS))
for m in miss:
    print("  未命中:", repr(m))
