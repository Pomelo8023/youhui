# -*- coding: utf-8 -*-
"""
柚绘 - 领域模型：模型信息
"""
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class ModelType(str, Enum):
    T2I = "t2i"
    I2I = "i2i"
    T2V = "t2v"
    I2V = "i2v"
    FL2V = "fl2v"
    TTS = "tts"
    LORA = "lora"
    CLOUD = "cloud"
    LOCAL = "local"


class ModelParam(BaseModel):
    name: str
    type: str
    label: str = ""
    default: Any = None
    description: str = ""
    required: bool = False
    options: Optional[List[str]] = None
    min: Optional[float] = None
    max: Optional[float] = None
    max_length: Optional[int] = None
    max_count: Optional[int] = None


class ModelCapability(BaseModel):
    name: str = ""
    type: ModelType = ModelType.T2I
    description: str = ""
    params: Dict[str, ModelParam] = Field(default_factory=dict)
    supports_lora: bool = False
    supports_controlnet: bool = False
    supports_img2img: bool = False
    max_resolution: str = "1024x1024"
    output_type: str = "video"
    output_format: str = "mp4"
    has_audio: bool = False
    supported_modes: List[str] = Field(default_factory=lambda: ["text"])
    requirements: Any = Field(default_factory=list)


class ModelInfo(BaseModel):
    id: str = ""
    name: str = ""
    type: ModelType = ModelType.T2I
    path: str = ""
    display_name: str = ""
    description: str = ""
    capability: Optional[ModelCapability] = None
    capabilities: ModelCapability = Field(default_factory=ModelCapability)
    params: List[ModelParam] = Field(default_factory=list)
    vram_required_gb: float = 0
    installed: bool = False
    is_enabled: bool = True
    is_available: bool = True
    use_count: int = 0
    requirements: Any = Field(default_factory=list)
