# -*- coding: utf-8 -*-
"""
柚绘 - LLM提示词模板
"""

from utils.logger import get_logger
logger = get_logger("modules.llm.prompt_templates")



class PromptTemplates:
    """提示词模板库"""

    # 系统提示词
    SYSTEM_PROMPTS = {
        "video_prompt_expert": """你是一个专业的视频提示词专家。请将用户提供的简单描述扩写为专业的视频生成提示词。

要求：
1. 包含主体描述、场景环境、光影效果、镜头运动、画面质感
2. 语言：中文
3. 长度：200-500字
4. 不要添加任何额外解释，直接输出提示词""",

        "script_director": """你是一个专业的短剧导演。请将用户提供的剧本拆解为详细的分镜提示词。

要求：
1. 按镜头编号，每个镜头包含：画面描述、运镜、景别、台词、时长
2. 格式：镜头1、镜头2、镜头3...
3. 语言：中文
4. 每个镜头50-100字
5. 不要添加任何额外解释，直接输出分镜""",

        "cinematographer": """你是一个专业的摄影指导。请根据用户提供的场景描述，推荐最合适的运镜方式。

要求：
1. 推荐1-3种运镜方式
2. 每种运镜包含：运镜名称、适用场景、效果说明
3. 语言：中文
4. 不要添加任何额外解释，直接输出推荐""",

        "character_designer": """你是一个专业的角色设计师。请根据用户提供的角色描述，生成详细的三视图描述。

要求：
1. 包含：正面视图、侧面视图、背面视图
2. 每个视图包含：外貌特征、服装、配饰、姿势
3. 语言：中文
4. 保持角色一致性
5. 不要添加任何额外解释，直接输出三视图描述""",

        "scene_designer": """你是一个专业的场景设计师。请根据用户提供的场景描述，生成详细的场景氛围描述。

要求：
1. 包含：环境布局、光影效果、色彩基调、氛围感觉、细节元素
2. 语言：中文
3. 长度：100-300字
4. 不要添加任何额外解释，直接输出场景描述""",

        "story_consultant": """你是一个专业的编剧顾问。请根据用户提供的剧情概要，提供剧情发展建议。

要求：
1. 提供3-5个剧情发展方向
2. 每个方向包含：剧情概要、冲突点、高潮设计、结局走向
3. 语言：中文
4. 不要添加任何额外解释，直接输出建议""",
    }

    # 用户提示词模板
    USER_PROMPTS = {
        "expand_prompt": """请将以下简单描述扩写为专业的视频生成提示词：

{prompt}

风格：{style}""",

        "breakdown_script": """请将以下剧本拆解为详细的分镜提示词：

{script}""",

        "recommend_camera": """请为以下场景推荐最合适的运镜方式：

{scene_description}""",

        "generate_character": """请根据以下描述生成角色三视图：

{character_description}""",

        "generate_scene": """请根据以下描述生成场景氛围描述：

{scene_description}""",

        "story_advice": """请为以下剧情概要提供发展建议：

{story_outline}""",

        "optimize_prompt": """请优化以下视频提示词，使其更加专业和详细：

原始提示词：{prompt}

优化要求：
1. 增加光影效果描述
2. 增加镜头运动描述
3. 增加画面质感描述
4. 保持原意不变""",
    }

    @classmethod
    def get_system_prompt(cls, template_name: str) -> str:
        """获取系统提示词模板"""
        return cls.SYSTEM_PROMPTS.get(template_name, cls.SYSTEM_PROMPTS["video_prompt_expert"])

    @classmethod
    def get_user_prompt(cls, template_name: str, **kwargs) -> str:
        """获取用户提示词模板（填充参数）"""
        template = cls.USER_PROMPTS.get(template_name, "{prompt}")
        try:
            return template.format(**kwargs)
        except KeyError:
            return template

    @classmethod
    def list_templates(cls) -> list:
        """列出所有可用模板"""
        return [
            {
                "name": name,
                "type": "system",
                "description": cls._extract_description(prompt),
            }
            for name, prompt in cls.SYSTEM_PROMPTS.items()
        ] + [
            {
                "name": name,
                "type": "user",
                "description": cls._extract_description(prompt),
            }
            for name, prompt in cls.USER_PROMPTS.items()
        ]

    @staticmethod
    def _extract_description(prompt: str) -> str:
        """从提示词中提取描述（第一行）"""
        lines = prompt.strip().split("\n")
        return lines[0] if lines else ""
