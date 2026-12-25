# -*- coding: utf-8 -*-
"""
柚绘 - 角色脸一致性校验器
生成后自动检测角色脸是否与参考图一致，不一致的标记并提示重生成。
使用感知哈希(pHash)做轻量图像相似度比较，无需额外人脸检测模型。
"""
import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent


@dataclass
class ConsistencyCheckResult:
    """一致性校验结果"""
    shot_id: str
    character_name: str
    reference_image: str
    generated_image: str
    similarity: float           # 0-1 相似度
    passed: bool                # 是否通过阈值
    suggestion: str = ""        # 建议

    def to_dict(self) -> dict:
        return {
            "shot_id": self.shot_id,
            "character_name": self.character_name,
            "reference_image": self.reference_image,
            "generated_image": self.generated_image,
            "similarity": round(self.similarity, 3),
            "passed": self.passed,
            "suggestion": self.suggestion,
        }


class FaceConsistencyChecker:
    """角色脸一致性校验器"""

    def __init__(self, threshold: float = 0.65):
        """
        Args:
            threshold: 相似度阈值，低于此值标记为不一致
        """
        self.threshold = threshold
        self._has_pillow = None
        self._has_numpy = None

    def _check_deps(self) -> bool:
        """检查依赖"""
        if self._has_pillow is None:
            try:
                from PIL import Image
                self._has_pillow = True
            except ImportError:
                self._has_pillow = False
                logger.warning("Pillow未安装，脸一致性校验不可用")
        if self._has_numpy is None:
            try:
                import numpy
                self._has_numpy = True
            except ImportError:
                self._has_numpy = False
        return self._has_pillow

    def _phash(self, image_path: str, hash_size: int = 16) -> Optional[str]:
        """
        计算图像感知哈希(pHash)。
        返回十六进制哈希字符串，失败返回None。
        """
        if not self._check_deps():
            return None
        try:
            from PIL import Image
            import numpy as np

            img = Image.open(image_path).convert("L").resize(
                (hash_size + 1, hash_size), Image.LANCZOS
            )
            pixels = np.array(img, dtype=np.float32)
            # DCT近似：比较相邻像素
            diff = pixels[:, 1:] > pixels[:, :-1]
            # 转为比特
            hash_bits = "".join("1" if b else "0" for b in diff.flatten())
            # 转为十六进制
            hash_hex = ""
            for i in range(0, len(hash_bits), 4):
                hash_hex += format(int(hash_bits[i:i+4], 2), "x")
            return hash_hex
        except Exception as e:
            logger.error(f"计算pHash失败: {e}")
            return None

    def _hamming_distance(self, hash1: str, hash2: str) -> int:
        """计算两个哈希的汉明距离"""
        if len(hash1) != len(hash2):
            return max(len(hash1), len(hash2)) * 4
        x = int(hash1, 16) ^ int(hash2, 16)
        return bin(x).count("1")

    def calculate_similarity(self, image1: str, image2: str) -> float:
        """
        计算两张图的相似度（0-1）。
        基于pHash汉明距离。
        """
        hash1 = self._phash(image1)
        hash2 = self._phash(image2)
        if not hash1 or not hash2:
            return 0.5  # 无法计算时返回中性值

        max_dist = len(hash1) * 4  # 最大汉明距离
        dist = self._hamming_distance(hash1, hash2)
        similarity = 1.0 - (dist / max_dist)
        return max(0.0, min(1.0, similarity))

    def check_shot(
        self,
        shot_id: str,
        character_name: str,
        reference_image: str,
        generated_image: str,
    ) -> ConsistencyCheckResult:
        """
        校验单个分镜的角色脸一致性。

        Args:
            shot_id: 分镜ID
            character_name: 角色名
            reference_image: 参考图路径
            generated_image: 生成图路径

        Returns:
            校验结果
        """
        if not os.path.exists(reference_image):
            return ConsistencyCheckResult(
                shot_id=shot_id, character_name=character_name,
                reference_image=reference_image, generated_image=generated_image,
                similarity=0.0, passed=False,
                suggestion="参考图不存在，跳过校验"
            )
        if not os.path.exists(generated_image):
            return ConsistencyCheckResult(
                shot_id=shot_id, character_name=character_name,
                reference_image=reference_image, generated_image=generated_image,
                similarity=0.0, passed=False,
                suggestion="生成图不存在，跳过校验"
            )

        similarity = self.calculate_similarity(reference_image, generated_image)
        passed = similarity >= self.threshold

        suggestion = ""
        if not passed:
            if similarity < 0.3:
                suggestion = "相似度极低，角色可能完全不同，建议重生成"
            elif similarity < 0.5:
                suggestion = "相似度较低，角色外观可能有偏差，建议检查"
            else:
                suggestion = "相似度略低，建议人工确认"

        return ConsistencyCheckResult(
            shot_id=shot_id, character_name=character_name,
            reference_image=reference_image, generated_image=generated_image,
            similarity=similarity, passed=passed, suggestion=suggestion,
        )

    def check_all(
        self,
        shots: List[Dict[str, Any]],
        characters: List[Dict[str, Any]],
        generated_images_dir: str = "",
    ) -> List[ConsistencyCheckResult]:
        """
        批量校验所有分镜的角色一致性。

        Args:
            shots: 分镜列表（含boundCharacters, generated_image_path）
            characters: 角色卡列表（含reference_images）
            generated_images_dir: 生成图目录

        Returns:
            校验结果列表
        """
        results = []
        char_ref_map = {}
        for c in characters:
            name = c.get("name", "")
            refs = c.get("reference_images", [])
            if name and refs:
                char_ref_map[name] = refs[0] if isinstance(refs, list) else refs

        for shot in shots:
            shot_id = shot.get("id", shot.get("shot_id", ""))
            bound_chars = shot.get("boundCharacters", shot.get("characters", []))
            gen_image = shot.get("generated_image_path", "")

            if not gen_image and generated_images_dir:
                # 尝试按分镜ID找生成图
                for ext in [".png", ".jpg", ".jpeg"]:
                    candidate = os.path.join(generated_images_dir, f"{shot_id}{ext}")
                    if os.path.exists(candidate):
                        gen_image = candidate
                        break

            if not gen_image:
                continue

            for char_name in bound_chars:
                ref_image = char_ref_map.get(char_name, "")
                if ref_image:
                    result = self.check_shot(shot_id, char_name, ref_image, gen_image)
                    results.append(result)

        return results

    def get_failed_shots(self, results: List[ConsistencyCheckResult]) -> List[str]:
        """获取未通过校验的分镜ID列表"""
        return list(set(r.shot_id for r in results if not r.passed))


# 全局单例
_checker: Optional[FaceConsistencyChecker] = None


def get_face_consistency_checker() -> FaceConsistencyChecker:
    global _checker
    if _checker is None:
        _checker = FaceConsistencyChecker()
    return _checker
