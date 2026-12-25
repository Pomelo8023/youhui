# -*- coding: utf-8 -*-
"""
柚绘 - 网格参考表布局
借鉴ArcReel grid/
把多视角参考图自动拼接到一张网格图，方便查看和传递。
"""
from __future__ import annotations
import os
import math
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent.parent.parent
GRID_DIR = BACKEND_DIR / "data" / "grid_sheets"
GRID_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class GridCell:
    """网格单元格"""
    image_path: str
    label: str = ""
    col: int = 0
    row: int = 0


@dataclass
class GridLayout:
    """网格布局结果"""
    output_path: str = ""
    cells: List[GridCell] = field(default_factory=list)
    cols: int = 0
    rows: int = 0
    cell_width: int = 512
    cell_height: int = 512
    success: bool = False
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "output_path": self.output_path,
            "cell_count": len(self.cells),
            "cols": self.cols,
            "rows": self.rows,
            "cell_size": f"{self.cell_width}x{self.cell_height}",
            "success": self.success,
            "error": self.error,
        }


class GridLayoutGenerator:
    """网格参考表布局生成器"""

    def __init__(self):
        self.default_cell_size = 512
        self.padding = 4
        self.label_height = 32

    def create_character_sheet(
        self,
        character_name: str,
        image_paths: List[str],
        labels: Optional[List[str]] = None,
        cols: int = 3,
    ) -> GridLayout:
        """
        创建角色参考表网格。
        自动排列为 cols列 x N行 的网格。
        """
        result = GridLayout()
        if not image_paths:
            result.error = "没有图片"
            return result

        # 过滤存在的图片
        valid_paths = [p for p in image_paths if Path(p).exists()]
        if not valid_paths:
            result.error = "所有图片文件都不存在"
            return result

        rows = math.ceil(len(valid_paths) / cols)
        result.cols = cols
        result.rows = rows

        # 构建单元格
        for i, img_path in enumerate(valid_paths):
            label = labels[i] if labels and i < len(labels) else f"视角{i+1}"
            result.cells.append(GridCell(
                image_path=img_path,
                label=label,
                col=i % cols,
                row=i // cols,
            ))

        # 尝试用PIL拼接
        try:
            output_path = self._compose_with_pil(result, character_name)
            result.output_path = output_path
            result.success = True
        except ImportError:
            # PIL不可用，生成HTML预览
            output_path = self._compose_html(result, character_name)
            result.output_path = output_path
            result.success = True
            result.error = "PIL未安装，已生成HTML预览"
        except Exception as e:
            result.error = f"拼接失败: {e}"
            logger.error(f"网格拼接失败: {e}", exc_info=True)

        return result

    def create_scene_sheet(
        self,
        scene_name: str,
        image_paths: List[str],
        labels: Optional[List[str]] = None,
    ) -> GridLayout:
        """创建场景参考表网格（默认5视角一排）"""
        return self.create_character_sheet(
            scene_name, image_paths, labels, cols=min(len(image_paths), 5)
        )

    def _compose_with_pil(self, layout: GridLayout, name: str) -> str:
        """用PIL拼接图片"""
        from PIL import Image, ImageDraw, ImageFont

        total_width = layout.cols * (self.default_cell_size + self.padding) + self.padding
        total_height = layout.rows * (self.default_cell_size + self.label_height + self.padding) + self.padding

        canvas = Image.new("RGB", (total_width, total_height), (240, 240, 240))
        draw = ImageDraw.Draw(canvas)

        for cell in layout.cells:
            x = self.padding + cell.col * (self.default_cell_size + self.padding)
            y = self.padding + cell.row * (self.default_cell_size + self.label_height + self.padding)

            # 打开并缩放图片
            img = Image.open(cell.image_path).convert("RGB")
            img.thumbnail((self.default_cell_size, self.default_cell_size))
            # 居中粘贴
            paste_x = x + (self.default_cell_size - img.width) // 2
            paste_y = y + (self.default_cell_size - img.height) // 2
            canvas.paste(img, (paste_x, paste_y))

            # 画标签
            try:
                font = ImageFont.truetype("arial.ttf", 16)
            except Exception:
                font = ImageFont.load_default()
            draw.text((x + 8, y + self.default_cell_size + 8), cell.label, fill=(0, 0, 0), font=font)

        safe_name = "".join(c for c in name if c.isalnum() or c in "_-")
        output_path = GRID_DIR / f"{safe_name}_grid_{int(os.times()[4])}.png"
        canvas.save(str(output_path))
        return str(output_path)

    def _compose_html(self, layout: GridLayout, name: str) -> str:
        """生成HTML预览（PIL不可用时的降级方案）"""
        safe_name = "".join(c for c in name if c.isalnum() or c in "_-")
        output_path = GRID_DIR / f"{safe_name}_grid_{int(os.times()[4])}.html"

        cells_html = ""
        for cell in layout.cells:
            cells_html += f'''
            <div class="cell">
                <img src="{cell.image_path}" alt="{cell.label}">
                <div class="label">{cell.label}</div>
            </div>'''

        html = f'''<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{name} 参考表</title>
<style>
body {{ font-family: sans-serif; background: #f0f0f0; padding: 20px; }}
h2 {{ color: #333; }}
.grid {{ display: grid; grid-template-columns: repeat({layout.cols}, 1fr); gap: 8px; max-width: {layout.cols * 540}px; }}
.cell {{ background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
.cell img {{ width: 100%; height: auto; display: block; }}
.label {{ padding: 8px; text-align: center; font-size: 14px; color: #333; }}
</style></head>
<body>
<h2>{name} 参考表（{len(layout.cells)}视角）</h2>
<div class="grid">{cells_html}</div>
</body></html>'''

        output_path.write_text(html, encoding="utf-8")
        return str(output_path)


# 全局单例
_generator: Optional[GridLayoutGenerator] = None

def get_grid_generator() -> GridLayoutGenerator:
    global _generator
    if _generator is None:
        _generator = GridLayoutGenerator()
    return _generator
