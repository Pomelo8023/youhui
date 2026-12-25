# -*- coding: utf-8 -*-
"""
柚绘 - 红果爆款剧本模板
3秒钩子 + 15秒反转 + 悬念结尾
"""

SCRIPT_TEMPLATES = {
    "revenge_short": {
        "name": "复仇短剧（3秒钩子型）",
        "description": "第一秒冲突，每15秒反转，结尾悬念",
        "structure": [
            {"shot": 1, "type": "hook", "duration": 3, "desc": "3秒钩子：巴掌/滴血/下跪（强冲突开场）"},
            {"shot": 2, "type": "setup", "duration": 15, "desc": "背景交代：主角被欺凌/背叛"},
            {"shot": 3, "type": "turn", "duration": 15, "desc": "第一次反转：隐藏身份揭晓"},
            {"shot": 4, "type": "turn", "duration": 15, "desc": "第二次反转：对手反扑"},
            {"shot": 5, "type": "climax", "duration": 20, "desc": "高潮：主角反击"},
            {"shot": 6, "type": "cliffhanger", "duration": 5, "desc": "悬念结尾：下集预告"},
        ],
        "example": "开局：女人跪在雨里，男人把离婚协议甩在她脸上。\n第15秒：女人抬头，眼神变冷。\n第30秒：她拿出手机，一个电话打给神秘人。\n第45秒：对手发现自己的公司被收购了。\n第60秒：女人冷笑：'该我了。'\n结尾：下集预告——男人跪求复合。",
    },
    "ceo_contract": {
        "name": "总裁契约（甜虐型）",
        "description": "先虐后甜，身份差+契约关系",
        "structure": [
            {"shot": 1, "type": "hook", "duration": 3, "desc": "3秒钩子：醉酒认错人/意外吻"},
            {"shot": 2, "type": "setup", "duration": 15, "desc": "契约关系签订"},
            {"shot": 3, "type": "turn", "duration": 15, "desc": "心动瞬间"},
            {"shot": 4, "type": "turn", "duration": 15, "desc": "前女友/白月光出现"},
            {"shot": 5, "type": "climax", "duration": 20, "desc": "真相大白"},
            {"shot": 6, "type": "cliffhanger", "duration": 5, "desc": "求婚/新危机"},
        ],
        "example": "开局：她走错房间，吻了不该吻的人。\n第15秒：第二天，男人递来一份契约。\n第30秒：她动心了，却发现他心里有白月光。\n第45秒：白月光回国，她默默离开。\n第60秒：男人追出来：'站住，我爱的是你。'\n结尾：她转身，泪流满面。",
    },
    "rebirth": {
        "name": "重生逆袭（爽文型）",
        "description": "重生回到关键节点，改变命运",
        "structure": [
            {"shot": 1, "type": "hook", "duration": 3, "desc": "3秒钩子：死亡/重生瞬间"},
            {"shot": 2, "type": "setup", "duration": 15, "desc": "回到过去，认清仇人"},
            {"shot": 3, "type": "turn", "duration": 15, "desc": "第一桶金/第一次打脸"},
            {"shot": 4, "type": "turn", "duration": 15, "desc": "仇人警惕"},
            {"shot": 5, "type": "climax", "duration": 20, "desc": "全面碾压"},
            {"shot": 6, "type": "cliffhanger", "duration": 5, "desc": "新的敌人出现"},
        ],
        "example": "开局：她从高楼跳下，睁眼回到三年前。\n第15秒：这一次，她不再相信渣男。\n第30秒：她用前世记忆赚到第一桶金。\n第45秒：渣男发现她变了，开始警惕。\n第60秒：她站在落地窗前，冷笑：'游戏才刚开始。'\n结尾：暗处，一双眼睛盯着她。",
    },
}


def list_templates():
    """列出所有剧本模板"""
    return [{"id": k, "name": v["name"], "description": v["description"], "structure": v["structure"]} for k, v in SCRIPT_TEMPLATES.items()]


def get_template(template_id: str):
    """获取单个模板"""
    return SCRIPT_TEMPLATES.get(template_id)


if __name__ == "__main__":
    for t in list_templates():
        print(f"{t['id']}: {t['name']} - {len(t['structure'])} 个镜头")
