# -*- coding: utf-8 -*-
"""模板区被截断的可见文案补齐。"""
import io

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\views\ShortDrama.vue"
text = io.open(PATH, encoding="utf-8").read()

PAIRS = [
    ('>AI提示词优<', '>AI 提示词优化<'),
    ('>应用提示词则优<', '>按规则优化提示词<'),
    ('>从JSON文件恢数据<', '>从 JSON 文件恢复数据<'),
    ('>分辨<', '>分辨率<'),
    ('placeholder="工作"', 'placeholder="选择工作流"'),
    ('>工作<', '>工作流<'),
    ('>我的项目（{{ creativeStore.projects.length }}<', '>我的项目（{{ creativeStore.projects.length }} 个）<'),
    ('把小说落粘贴在这里...', '把小说段落粘贴在这里...'),
    ('提示词模板（定义 AI 行为', '提示词模板（定义 AI 行为）'),
    ('>撤销上一步操<', '>撤销上一步操作<'),
    ('>时长(<', '>时长(秒)<'),
    ('生成前查密参数/依赖', '生成前检查参数/依赖'),
    ('生成前查所有参', '生成前检查所有参数'),
    ('生成后校验色脸丢致', '生成后校验角色脸一致性'),
    ('粘贴小/剧本，自动拆分镜', '粘贴小说/剧本，自动拆分镜头'),
    ('脸一致校验结', '脸部一致校验结果'),
    ('AI将自动生成分..', 'AI 将自动生成分镜...'),
    ('placeholder="输入要优化的提示.."', 'placeholder="输入要优化的提示词..."'),
    ('>查看此镜头所有历史版<', '>查看此镜头所有历史版本<'),
    ('placeholder="把小说落', 'placeholder="把小说段落'),
    ('>时长<', '>时长(秒)<'),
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
    print("  未命中:", repr(m))
