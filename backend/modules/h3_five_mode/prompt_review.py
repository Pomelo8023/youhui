# -*- coding: utf-8 -*-
"""
P0-2: 交互式提示词审查 - 后端状态管理

生成流程中暂停，等待用户审查/修改提示词后继续。
不依赖ComfyUI，用全局存储+轮询实现。
"""

import time
import uuid
import threading
import logging
from dataclasses import dataclass, field, asdict
from typing import Dict, Optional, List

logger = logging.getLogger(__name__)


# ============================================================
# 全局审查存储
# ============================================================

@dataclass
class PromptReviewItem:
    """待审查的提示词项"""
    review_id: str
    node_id: str
    shot_index: int
    original_prompt: str
    reviewed_prompt: Optional[str] = None
    status: str = "pending"  # pending / approved / rejected / modified / timeout
    created_at: float = field(default_factory=time.time)
    approved_at: Optional[float] = None
    timeout_seconds: int = 300
    metadata: Dict = field(default_factory=dict)


class PromptReviewStore:
    """全局提示词审查存储（线程安全）"""

    def __init__(self):
        self._items: Dict[str, PromptReviewItem] = {}
        self._lock = threading.Lock()
        self._events: Dict[str, threading.Event] = {}

    def create_review(
        self,
        prompt: str,
        node_id: str = "default",
        shot_index: int = 0,
        timeout: int = 300,
        metadata: Optional[Dict] = None,
    ) -> PromptReviewItem:
        """创建一个待审查项"""
        review_id = str(uuid.uuid4())[:8]
        item = PromptReviewItem(
            review_id=review_id,
            node_id=node_id,
            shot_index=shot_index,
            original_prompt=prompt,
            timeout_seconds=timeout,
            metadata=metadata or {},
        )
        with self._lock:
            self._items[review_id] = item
            self._events[review_id] = threading.Event()
        logger.info(f"创建提示词审查: {review_id}, 镜头{shot_index}")
        return item

    def get_review(self, review_id: str) -> Optional[PromptReviewItem]:
        """获取审查项"""
        with self._lock:
            return self._items.get(review_id)

    def list_pending(self) -> List[PromptReviewItem]:
        """列出所有待审查项"""
        with self._lock:
            return [item for item in self._items.values() if item.status == "pending"]

    def submit_review(
        self,
        review_id: str,
        action: str,  # approve / reject / modify
        modified_prompt: Optional[str] = None,
    ) -> bool:
        """
        提交审查结果
        - approve: 直接通过，用原提示词
        - reject: 拒绝，终止生成
        - modify: 修改后通过，用修改后的提示词
        """
        with self._lock:
            item = self._items.get(review_id)
            if not item or item.status != "pending":
                return False

            if action == "approve":
                item.status = "approved"
                item.reviewed_prompt = item.original_prompt
            elif action == "modify" and modified_prompt:
                item.status = "modified"
                item.reviewed_prompt = modified_prompt
            elif action == "reject":
                item.status = "rejected"
                item.reviewed_prompt = None
            else:
                return False

            item.approved_at = time.time()
            # 唤醒等待的线程
            event = self._events.get(review_id)
            if event:
                event.set()

        logger.info(f"审查提交: {review_id} -> {action}")
        return True

    def wait_for_review(self, review_id: str, timeout: Optional[int] = None) -> Optional[PromptReviewItem]:
        """
        阻塞等待审查结果（生成流程中调用）
        返回审查完成后的item，超时返回None
        """
        item = self.get_review(review_id)
        if not item:
            return None

        event = self._events.get(review_id)
        if not event:
            return item

        wait_timeout = timeout or item.timeout_seconds
        event.wait(timeout=wait_timeout)

        item = self.get_review(review_id)
        if item and item.status == "pending":
            item.status = "timeout"
            logger.warning(f"审查超时: {review_id}")
        return item

    def get_effective_prompt(self, review_id: str) -> Optional[str]:
        """获取最终生效的提示词（审查通过后用）"""
        item = self.get_review(review_id)
        if not item:
            return None
        if item.status in ("approved", "modified"):
            return item.reviewed_prompt or item.original_prompt
        return item.original_prompt  # 超时/拒绝时用原提示词（降级）

    def cleanup(self, max_age: int = 3600):
        """清理过期审查项"""
        now = time.time()
        with self._lock:
            expired = [
                rid for rid, item in self._items.items()
                if now - item.created_at > max_age
            ]
            for rid in expired:
                del self._items[rid]
                self._events.pop(rid, None)


# 全局单例
_review_store = PromptReviewStore()


def get_review_store() -> PromptReviewStore:
    return _review_store


# ============================================================
# 便捷函数
# ============================================================

def request_review(
    prompt: str,
    shot_index: int = 0,
    node_id: str = "default",
    timeout: int = 300,
) -> str:
    """
    请求提示词审查（阻塞等待）。
    返回最终生效的提示词。
    前端通过API轮询/提交审查结果。
    """
    store = get_review_store()
    item = store.create_review(prompt, node_id=node_id, shot_index=shot_index, timeout=timeout)
    result = store.wait_for_review(item.review_id, timeout=timeout)
    if result:
        return store.get_effective_prompt(item.review_id) or prompt
    return prompt


def get_pending_reviews() -> List[dict]:
    """获取所有待审查项（前端轮询用）"""
    store = get_review_store()
    return [asdict(item) for item in store.list_pending()]


def submit_prompt_review(review_id: str, action: str, modified_prompt: Optional[str] = None) -> bool:
    """提交审查结果（前端调用）"""
    store = get_review_store()
    return store.submit_review(review_id, action, modified_prompt)
