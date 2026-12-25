# -*- coding: utf-8 -*-
"""乱码修复 第一批：模板顶部工具栏与参数区（约 L120-760）。"""
import io
import sys

PATH = r"C:\Users\Pomelo\Downloads\项目\项目\柚绘\src\views\ShortDrama.vue"

PAIRS = [
    ('点击右上+"按钮创建笸丈', '点击右上角「+」按钮创建新项目'),
    ('（和漉的添加格子卡片保持一致）', '（和漫剧的添加格子卡片保持一致）'),
    ('<!-- 丠：分镜编辑器 -->', '<!-- 区块一：分镜编辑器 -->'),
    ('"矉创作"', '"短剧创作"'),
    ('title="丢锈片：臊 TTS 配音 + 准扢有镜', 'title="一键成片：加 TTS 配音并合成全部镜头'),
    ('<span>丢锈</span>', '<span>一键成片</span>'),
    ('把所有已完成的镜头合成为丢丮整', '把所有已完成的镜头合成为一条整片'),
    ('title="链式生成：1镜常生成，镜起臊以上丢镜尾帧为首帧"',
     'title="链式生成：第 1 镜正常生成，第 2 镜起以上一镜尾帧作为首帧"'),
    ('title="全局种子：开吐扢有镜头继承同丢 seed，防止色跨镜头漂移"',
     'title="全局种子：开启后所有镜头继承同一个 seed，防止角色跨镜头漂移"'),
    ('title="查看朢近生成历"', 'title="查看最近生成历史"'),
    ('title="重做已撤锢的操"', 'title="重做已撤销的操作"'),
    ('title="导出扢有数捸JSON备份"', 'title="导出所有数据为 JSON 备份"'),
    ('title="字幕臊生成"', 'title="字幕自动生成"'),
    ('title="agnes-3.0-flash 多模态自动查这丢镜是否合提示词、有无畸"',
     'title="agnes-3.0-flash 多模态自动检查这一镜是否符合提示词、有无畸变"'),
    ('title="把当前结果保存为丢三朼方便对比"', 'title="把当前结果存为一张版本图，方便对比"'),
    ('title="臊提取角色，生成参考图，绑定分镜，批量生成，合成成"',
     'title="一键提取角色、生成参考图、绑定分镜、批量生成并合成成片"'),
    ('<p class="empty-title">请择丢丕</p>', '<p class="empty-title">请选择一个镜头</p>'),
    ('从左侧分镜列表中选择丢丕头进行编', '从左侧分镜列表中选择一个镜头进行编辑'),
    ('预剩余时间：算中...', '预估剩余时间：计算中...'),
    ('参图片（朢张）', '参考图片（多张）'),
    ('>H3 忢（8步）<', '>H3 快速（8 步）<'),
    ('>H3 高画贼20步）<', '>H3 高画质（20 步）<'),
    ('<optgroup label="机智罗精">', '<optgroup label="H3 精选">'),
    ('<option value="local">朜</option>', '<option value="local">本地</option>'),
    ('<!-- 镜头诨 -->', '<!-- 镜头参数 -->'),
    ('<label class="form-label">晈</label>', '<label class="form-label">景别</label>'),
    ('<option>丙</option>', '<option>中近景</option>'),
    ('<option>玻</option>', '<option>跟随</option>'),
    ('placeholder="爆炸、枪声玻璃..."', 'placeholder="爆炸、枪声、玻璃碎裂..."'),
    ('<p>请择丢丕头进行编</p>', '<p>请选择一个镜头进行编辑</p>'),
    ('<span class="intel-bar-hint">臊提取角色卡，生成参图，绑定分</span>',
     '<span class="intel-bar-hint">一键提取角色卡、生成参考图、绑定分镜</span>'),
    ('title="粘贴丢段小说，臊拆成多个镜头"', 'title="粘贴一段小说，一键拆成多个镜头"'),
    ('<span>粘贴小臊拆分</span>', '<span>粘贴小说拆分</span>'),
    ("'丢锔成参考图'", "'一键生成参考图'"),
    ('title="根据声音描述臊匹配音色"', 'title="根据声音描述匹配音色"'),
    ('>臊匹配音色<', '>匹配音色<'),
    ('title="诹级查色混代词指代/名称漂移"', 'title="高级检查角色代词指代/名称漂移"'),
    ("'棢查中...' : '剧本棢'", "'检查中...' : '剧本检查'"),
    ('title="用H3七层规范优化扢有分镜提示词"', 'title="用 H3 七层规范优化所有分镜提示词"'),
    ('title="吔后N镜自动使用N-1镜尾帧作为"', 'title="开启后第 N 镜自动使用第 N-1 镜尾帧作为首帧"'),
    ("帧中{ frameRelayEnabled ? '弢' : '' }}", "帧中继{{ frameRelayEnabled ? '开' : '' }}"),
    ("'角色轐'", "'角色转面表'"),
    ("'场景玻'", "'场景转面表'"),
    ('title="臊把场景/道具编号Picture 1/2/3"', 'title="把场景/道具编号为 Picture 1/2/3"'),
    ('title="预估丢锇片的API费用"', 'title="预估一键成片的 API 费用"'),
    ('title="粘贴剧本文本臊拆分为镜"', 'title="粘贴剧本文本拆分为镜头"'),
    ('>剘导出<', '>剪映导出<'),
    ('>准入棢<', '>准入检查<'),
    ('title="查看剧集规划和账"', 'title="查看剧集规划和账本"'),
    ('>项目摘<', '>项目摘要<'),
    ('<span class="summary-label">棢查镜</span>', '<span class="summary-label">检查镜头</span>'),
    ('<!-- 朢近生成历史弹-->', '<!-- 最近生成历史弹窗 -->'),
    ('提示词模板（臮义AI 行为', '提示词模板（定义 AI 行为'),
    ("'拆分..' : '弢始拆'", "'拆分中...' : '开始拆分'"),
    ('>朢近生成历<', '>最近生成历史<'),
    ('<option value="short">矉</option>', '<option value="short">短剧</option>'),
    ('<option value="comic">漉</option>', '<option value="comic">漫剧</option>'),
    ("item.title || '朑'", "item.title || '未命名'"),
    ('<span>丢锇</span>', '<span>一键成片</span>'),
    ('预（{{ storyboardShots.length }}丈镜）', '预检（{{ storyboardShots.length }} 个镜头）'),
    ('placeholder="输入新项盐"', 'placeholder="输入新项目名称"'),
    ('{{ project.shot_count }}丕·', '{{ project.shot_count }} 个镜头 ·'),
    ('{{ template.shot_count }}丕', '{{ template.shot_count }} 个镜头'),
    ('<h3>字幕臊生成</h3>', '<h3>字幕自动生成</h3>'),
    ('<option value="commercial">广告</option>', '<option value="commercial">广告</option>'),
    ('<option value="documentary">纽</option>', '<option value="documentary">纪录片</option>'),
    ('// 丢锈', '// 一键成片'),
    ('// 剧本棢/ 提示词优/ 轐表生成状', '// 剧本检查 / 提示词优化 / 转面表生成状态'),
]

text = io.open(PATH, encoding="utf-8").read()
miss = []
for old, new in PAIRS:
    if old not in text:
        miss.append(old)
        continue
    text = text.replace(old, new, 1 if text.count(old) == 1 else text.count(old))

io.open(PATH, "w", encoding="utf-8", newline="").write(text)
print("应用:", len(PAIRS) - len(miss), "/", len(PAIRS))
if miss:
    print("未命中:")
    for m in miss:
        print("  ", m)
