# -*- coding: utf-8 -*-
"""柚绘工作流仓库自动更新器

机制与「音源自动更新」同级但更严格：
- 冷启动 / 回前台自动检查（后端节流 15 秒），失败指数退避重试（10 分钟起，2 小时封顶），设置页可手动强制检查；
- 清单 + 模板均支持 GitHub raw / jsDelivr 等多镜像竞速下载，限制体积并强校验 SHA256；
- 下载后先走嫁接层（格式识别 + 归一化 + 按名称分类），再校验合同/可执行性/依赖；
- 写入临时文件后原子替换，保留上一版备份并支持一键回滚；任何失败保留旧版；
- 只更新清单白名单内的官方/社区模板，不碰用户导入或本地修改过的模板。
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, urlsplit

from core.runtime_paths import app_root, writable_dir, workflow_templates_dir

from .adapter import (
    CATEGORY_LABELS,
    MODEL_FAMILY_LABELS,
    classify_category,
    detect_format,
    is_safe_template_path,
    normalize_category,
    normalize_template,
    slugify,
)
from .http_client import FetchError, HttpResponse, UrllibFetcher
from .validator import (
    MAX_MANIFEST_BYTES,
    MAX_TEMPLATE_BYTES,
    ManifestError,
    check_dependencies,
    compare_versions,
    is_entry_compatible,
    is_version_newer,
    scan_installed_models,
    sha256_bytes,
    sha256_file,
    validate_entry_basic,
    validate_manifest_schema,
    validate_normalized_template,
    version_key,
)

log = logging.getLogger("workflow-updater")

DEFAULT_REPO = "Pomelo8023/youhui"
DEFAULT_BRANCH = "main"
DEFAULT_MANIFEST_PATH = "workflows/manifest.json"
DEFAULT_MANIFEST_URL = f"https://raw.githubusercontent.com/{DEFAULT_REPO}/{DEFAULT_BRANCH}/{DEFAULT_MANIFEST_PATH}"
DEFAULT_MANIFEST_MIRRORS = [
    f"https://cdn.jsdelivr.net/gh/{DEFAULT_REPO}@{DEFAULT_BRANCH}/{DEFAULT_MANIFEST_PATH}",
    f"https://github.com/{DEFAULT_REPO}/raw/refs/heads/{DEFAULT_BRANCH}/{DEFAULT_MANIFEST_PATH}",
]
DEFAULT_TEMPLATE_BASES = [
    f"https://raw.githubusercontent.com/{DEFAULT_REPO}/{DEFAULT_BRANCH}/",
    f"https://cdn.jsdelivr.net/gh/{DEFAULT_REPO}@{DEFAULT_BRANCH}/",
    f"https://github.com/{DEFAULT_REPO}/raw/refs/heads/{DEFAULT_BRANCH}/",
]

FOREGROUND_COOLDOWN_SECONDS = 15
RETRY_BASE_SECONDS = 10 * 60
RETRY_MAX_SECONDS = 2 * 60 * 60
BACKUPS_KEEP = 5
MANIFEST_RACE_TIMEOUT = 10.0
TEMPLATE_RACE_TIMEOUT = 20.0


def _utc_now_iso(ts: Optional[float] = None) -> str:
    dt = datetime.fromtimestamp(ts if ts is not None else time.time(), tz=timezone.utc)
    return dt.isoformat()


def _parse_iso_ts(value: Any) -> Optional[float]:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:  # noqa: BLE001
        return None


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None
    return None


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """同目录临时文件 + os.replace，避免半截文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp-{os.getpid()}-{threading.get_ident()}"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def atomic_write_json(path: Path, data: Any) -> None:
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    atomic_write_bytes(path, raw)


def _short_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def is_allowed_download_url(value: Any) -> bool:
    """更新器只允许从未带账号密码的 http/https 地址下载内容。"""
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    try:
        parsed = urlsplit(text)
        hostname = parsed.hostname
    except ValueError:
        return False
    return (
        parsed.scheme.lower() in ("http", "https")
        and bool(hostname)
        and not parsed.username
        and not parsed.password
    )


def normalize_subscription_url(value: Any) -> str:
    """校验并规范化用户填写的自定义订阅源链接（仅允许 http/https）。"""
    url = str(value or "").strip()
    if not url:
        raise ValueError("请输入订阅链接")
    if len(url) > 2048:
        raise ValueError("订阅链接过长")
    if any(ch.isspace() for ch in url):
        raise ValueError("订阅链接不能包含空格或换行")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
    except ValueError as exc:
        raise ValueError("订阅链接格式不正确") from exc
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("订阅链接只支持 http:// 或 https://")
    if not hostname:
        raise ValueError("订阅链接缺少域名")
    if parsed.username or parsed.password:
        raise ValueError("订阅链接请勿包含账号或密码")
    return url


def _guess_template_version_from_file(path: Path) -> str:
    data = _read_json(path)
    if data and data.get("version"):
        return str(data["version"])
    return "0.0.0"


class WorkflowUpdater:
    """工作流自动更新器（每个进程单例，也可独立实例化用于测试）。"""

    def __init__(
        self,
        *,
        templates_dir: Optional[str] = None,
        state_dir: Optional[str] = None,
        manifest_url: Optional[str] = None,
        manifest_mirrors: Optional[List[str]] = None,
        template_bases: Optional[List[str]] = None,
        comfyui_url: Optional[str] = None,
        comfyui_base_dir: Optional[str] = None,
        app_version: Optional[str] = None,
        http: Any = None,
        now_fn: Optional[Callable[[], float]] = None,
    ):
        self.templates_dir = Path(templates_dir) if templates_dir else workflow_templates_dir()
        self.templates_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir = Path(state_dir) if state_dir else writable_dir("data/workflow_updates")
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.state_dir / "state.json"
        self.manifest_cache_path = self.state_dir / "manifest_cache.json"
        self.subscription_cache_path = self.state_dir / "subscription_cache.json"

        env_url = os.environ.get("YOUHUI_WORKFLOW_MANIFEST_URL", "").strip()
        self.manifest_url = (manifest_url or env_url or DEFAULT_MANIFEST_URL).strip()
        self._explicit_manifest_mirrors = list(manifest_mirrors) if manifest_mirrors is not None else None
        self._explicit_template_bases = list(template_bases) if template_bases is not None else None
        self._comfyui_url_override = comfyui_url
        self._comfyui_base_override = comfyui_base_dir
        self._app_version_override = app_version
        self.http = http or UrllibFetcher()
        self._now_fn = now_fn or time.time
        self._lock = threading.RLock()
        self._state = self._load_state()

    # ------------------------------------------------------------------
    # 状态读写
    # ------------------------------------------------------------------
    def _now(self) -> float:
        return float(self._now_fn())

    def _default_state(self) -> Dict[str, Any]:
        return {
            "schema_version": 1,
            "preferences": {"auto_check": True, "auto_apply": True},
            "last_check_at": None,
            "last_check_trigger": None,
            "last_success_at": None,
            "last_error": None,
            "fail_count": 0,
            "next_retry_at": None,
            "etag": None,
            "manifest_url": None,
            "manifest_generated_at": None,
            "subscriptions": [],
            "templates": {},
            "pending": {},
            "backups": {},
            "holds": {},
            "last_result": None,
            "last_transaction": None,
            "last_rollback": None,
        }

    def _load_state(self) -> Dict[str, Any]:
        state = self._default_state()
        loaded = _read_json(self.state_path)
        if isinstance(loaded, dict):
            for key, value in loaded.items():
                if key in ("preferences", "templates", "pending", "backups", "holds") and isinstance(value, dict):
                    if key == "preferences":
                        merged = dict(state["preferences"])
                        merged.update({k: bool(v) for k, v in value.items() if k in merged})
                        state["preferences"] = merged
                    else:
                        state[key] = value
                elif key == "subscriptions" and isinstance(value, list):
                    state[key] = [
                        dict(item) for item in value
                        if isinstance(item, dict) and item.get("id") and item.get("url")
                    ]
                else:
                    state[key] = value
        return state

    def _save_state(self) -> None:
        atomic_write_json(self.state_path, self._state)

    def _load_manifest_cache(self) -> Optional[Dict[str, Any]]:
        return _read_json(self.manifest_cache_path)

    def _save_manifest_cache(self, cache: Dict[str, Any]) -> None:
        try:
            atomic_write_json(self.manifest_cache_path, cache)
        except OSError as exc:
            log.warning("写入 manifest 缓存失败: %s", exc)

    def _load_subscription_cache(self) -> Dict[str, Any]:
        data = _read_json(self.subscription_cache_path)
        return data if isinstance(data, dict) else {}

    def _save_subscription_cache(self, cache: Dict[str, Any]) -> None:
        try:
            atomic_write_json(self.subscription_cache_path, cache)
        except OSError as exc:
            log.warning("写入自定义订阅缓存失败: %s", exc)

    # ------------------------------------------------------------------
    # 运行时配置解析
    # ------------------------------------------------------------------
    def _runtime_defaults(self) -> Tuple[str, Optional[str], str]:
        comfy_url = self._comfyui_url_override
        comfy_path = self._comfyui_base_override
        app_version = self._app_version_override
        cfg = None
        if comfy_url is None or comfy_path is None or not app_version:
            try:
                from utils import get_config
                cfg = get_config()
            except Exception:  # noqa: BLE001
                cfg = None
        if comfy_url is None:
            comfy_url = str(getattr(cfg, "comfyui_url", "") or "http://127.0.0.1:8188") if cfg else "http://127.0.0.1:8188"
        if comfy_path is None:
            comfy_path = str(getattr(cfg, "comfyui_path", "") or "") if cfg else ""
        if not app_version:
            app_version = str(getattr(cfg, "version", "") or "0.0.0") if cfg else "0.0.0"
        return str(comfy_url).rstrip("/"), (str(comfy_path).strip() or None), str(app_version)

    def _manifest_source_bases(self, manifest: Dict[str, Any], manifest_url: Optional[str] = None) -> List[str]:
        bases: List[str] = []
        source = manifest.get("source") if isinstance(manifest.get("source"), dict) else {}
        for key in ("raw_base", "mirrors"):
            val = source.get(key)
            if isinstance(val, str) and val.strip():
                bases.append(val.strip())
            elif isinstance(val, list):
                bases.extend(str(x).strip() for x in val if isinstance(x, str) and x.strip())
        if manifest_url:
            # 订阅清单没有写 raw_base 时，默认按清单所在目录解析 repo_path
            parsed = urlsplit(manifest_url)
            path = parsed.path or "/"
            parent_path = path.rsplit("/", 1)[0] + "/" if "/" in path else "/"
            if parsed.scheme and parsed.netloc:
                bases.append(f"{parsed.scheme}://{parsed.netloc}{parent_path}")
        deduped: List[str] = []
        for base in bases:
            if base and base not in deduped:
                deduped.append(base)
        return deduped

    def _template_urls(self, entry: Dict[str, Any], manifest: Dict[str, Any]) -> List[str]:
        urls: List[str] = []
        for u in entry.get("urls") or []:
            if is_allowed_download_url(u):
                normalized = str(u).strip()
                if normalized not in urls:
                    urls.append(normalized)
        repo_path = str(entry.get("repo_path") or "").lstrip("/")
        encoded = quote(repo_path, safe="/")
        bases: List[str] = []
        if entry.get("_subscription_id"):
            # 自定义订阅源只允许从该源声明的地址下载，绝不回落官方仓库
            bases.extend(str(x).strip() for x in (entry.get("_source_bases") or []) if isinstance(x, str) and x.strip())
        elif self._explicit_template_bases is not None:
            bases.extend(self._explicit_template_bases)
        else:
            bases.extend(self._manifest_source_bases(manifest))
            bases.extend(DEFAULT_TEMPLATE_BASES)
        for base in bases:
            if not is_allowed_download_url(base):
                continue
            url = base.rstrip("/") + "/" + encoded
            if url not in urls:
                urls.append(url)
        return urls

    def _manifest_urls(self) -> List[str]:
        if self._explicit_manifest_mirrors is not None:
            return [self.manifest_url] + [u for u in self._explicit_manifest_mirrors if u and u != self.manifest_url]
        urls = [self.manifest_url]
        env_mirrors = os.environ.get("YOUHUI_WORKFLOW_MANIFEST_MIRRORS", "")
        for item in env_mirrors.split(","):
            item = item.strip()
            if item and item not in urls:
                urls.append(item)
        if self.manifest_url == DEFAULT_MANIFEST_URL:
            for item in DEFAULT_MANIFEST_MIRRORS:
                if item not in urls:
                    urls.append(item)
        return urls

    # ------------------------------------------------------------------
    # 多镜像竞速下载
    # ------------------------------------------------------------------
    def _race_get(
        self,
        urls: List[str],
        *,
        headers: Optional[Dict[str, str]] = None,
        timeout: float,
        max_bytes: int,
        validator: Callable[[HttpResponse], Any],
    ) -> Any:
        """并发请求多个 URL，返回第一个通过 validator 的结果；全部失败抛 FetchError。"""
        safe_urls = [u.strip() for u in urls if is_allowed_download_url(u)]
        if not safe_urls:
            raise FetchError("没有可用的下载地址")
        errors: List[str] = []
        executor = ThreadPoolExecutor(max_workers=min(len(safe_urls), 4), thread_name_prefix="wf-update-dl")
        futures = {
            executor.submit(self.http.get, url, headers=headers, timeout=timeout, max_bytes=max_bytes): url
            for url in safe_urls
        }
        try:
            for fut in as_completed(futures):
                url = futures[fut]
                try:
                    resp = fut.result()
                    value = validator(resp)
                    if value is not None:
                        return value
                    errors.append(f"{url}: 响应无效")
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{url}: {exc}")
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        raise FetchError("所有下载地址均失败：" + "; ".join(errors[:4]))

    def _fetch_manifest_document(
        self,
        urls: List[str],
        *,
        cache: Dict[str, Any],
        fallback_url: str,
    ) -> Tuple[Dict[str, Any], Optional[str], str, bool]:
        """拉取一份 manifest 文档；返回 (manifest, etag, source_url, from_cache_304)。"""
        cached_manifest = cache.get("manifest") if isinstance(cache.get("manifest"), dict) else None
        # ETag 不绑定某一个镜像：所有镜像都会收到 If-None-Match，
        # 不匹配的镜像自然返回 200，匹配的返回 304，避免 jsDelivr 抢先时缓存失效
        cached_etag = cache.get("etag") if cached_manifest is not None else None
        headers: Dict[str, str] = {}
        if cached_etag and cached_manifest is not None:
            headers["If-None-Match"] = str(cached_etag)

        def _validate(resp: HttpResponse) -> Any:
            if resp.status == 304 and cached_manifest is not None:
                merged = copy.deepcopy(cached_manifest)
                merged["_cached"] = True
                return ("cached", merged, cached_etag, cache.get("url") or fallback_url)
            if resp.status != 200:
                return None
            if len(resp.body) > MAX_MANIFEST_BYTES:
                raise ManifestError("manifest 超过大小限制")
            try:
                payload = json.loads(resp.body.decode("utf-8"))
            except Exception as exc:  # noqa: BLE001
                raise ManifestError(f"manifest 不是合法 JSON: {exc}") from exc
            manifest = validate_manifest_schema(payload)
            etag = resp.headers.get("etag") if isinstance(resp.headers, dict) else None
            if not etag and cached_manifest is not None and cached_etag and manifest == cached_manifest:
                # 有些镜像不带 ETag；内容没变时沿用旧 ETag，下一次仍有机会 304
                etag = cached_etag
            return ("fresh", manifest, etag, resp.url or fallback_url)

        result = self._race_get(
            urls,
            headers=headers,
            timeout=MANIFEST_RACE_TIMEOUT,
            max_bytes=MAX_MANIFEST_BYTES,
            validator=_validate,
        )
        kind, manifest, etag, source_url = result
        unchanged = kind == "cached" or bool(manifest.pop("_cached", False))
        return manifest, etag, source_url, unchanged

    def fetch_manifest(self) -> Tuple[Dict[str, Any], Optional[str], str, bool]:
        """拉取官方 manifest；返回 (manifest, etag, source_url, from_cache_304)。"""
        return self._fetch_manifest_document(
            self._manifest_urls(),
            cache=self._load_manifest_cache() or {},
            fallback_url=self.manifest_url,
        )

    def _fetch_subscription_manifest(self, subscription: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str], str, bool]:
        cache = self._load_subscription_cache()
        sub_id = str(subscription.get("id") or "")
        entry_cache = cache.get(sub_id) if isinstance(cache.get(sub_id), dict) else {}
        manifest, etag, source_url, unchanged = self._fetch_manifest_document(
            [str(subscription.get("url") or "")],
            cache=entry_cache,
            fallback_url=str(subscription.get("url") or ""),
        )
        cache[sub_id] = {
            "etag": etag,
            "url": source_url,
            "manifest": manifest,
            "fetched_at": _utc_now_iso(self._now()),
        }
        self._save_subscription_cache(cache)
        return manifest, etag, source_url, unchanged

    def _download_entry(self, entry: Dict[str, Any], manifest: Dict[str, Any]) -> bytes:
        expected = str(entry.get("sha256") or "").lower()
        max_bytes = MAX_TEMPLATE_BYTES
        size_hint = entry.get("size")
        if isinstance(size_hint, int) and size_hint > max_bytes:
            raise FetchError("清单声明的大小超过上限")
        urls = self._template_urls(entry, manifest)
        if not urls:
            raise FetchError("没有可用的模板下载地址")

        def _validate(resp: HttpResponse) -> Any:
            if resp.status != 200:
                return None
            if len(resp.body) > max_bytes:
                raise FetchError(f"模板超过大小上限 {max_bytes} bytes")
            actual = sha256_bytes(resp.body)
            if expected and actual != expected:
                raise FetchError(f"SHA256 不匹配（{actual[:12]} != {expected[:12]}）")
            return resp.body

        return self._race_get(
            urls,
            timeout=TEMPLATE_RACE_TIMEOUT,
            max_bytes=max_bytes,
            validator=_validate,
        )

    # ------------------------------------------------------------------
    # 路径与状态辅助
    # ------------------------------------------------------------------
    def _target_path(self, template_id: str) -> Path:
        if not is_safe_template_path(template_id):
            raise ValueError(f"不安全的模板 ID: {template_id!r}")
        root = self.templates_dir.resolve()
        target = (self.templates_dir / (template_id + ".json")).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"模板路径越界: {template_id}") from exc
        return target

    def _rel_state_path(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.state_dir.resolve())).replace("\\", "/")
        except ValueError:
            return str(path)

    def _resolve_state_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        if p.is_absolute():
            return p
        return self.state_dir / p

    def _store_pending(
        self,
        entry: Dict[str, Any],
        template: Dict[str, Any],
        out_bytes: bytes,
        *,
        reason: str,
        missing_models: Optional[List[str]] = None,
        missing_nodes: Optional[List[str]] = None,
        detail: str = "",
    ) -> Dict[str, Any]:
        tid = entry["id"]
        rel = f"pending/{_short_hash(tid)}.json"
        atomic_write_bytes(self.state_dir / rel, out_bytes)
        info: Dict[str, Any] = {
            "id": tid,
            "name": str(template.get("name") or entry.get("name") or tid),
            "version": str(entry.get("version") or ""),
            "source_sha256": str(entry.get("sha256") or ""),
            "installed_sha256": sha256_bytes(out_bytes),
            "staged_file": rel,
            "author": str(entry.get("author") or template.get("author") or ""),
            "category": str(template.get("category") or entry.get("category") or ""),
            "category_label": CATEGORY_LABELS.get(str(template.get("category") or entry.get("category") or ""), str(template.get("category") or "")),
            "model_id": str(template.get("model_id") or entry.get("model_id") or ""),
            "subscription_id": str(entry.get("_subscription_id") or ""),
            "reason": reason,
            "missing_models": list(missing_models or []),
            "missing_nodes": list(missing_nodes or []),
            "detail": detail,
            "updated_at": _utc_now_iso(self._now()),
        }
        self._state.setdefault("pending", {})[tid] = info
        return {"status": "pending", "id": tid, "info": info}

    def _clear_pending(self, template_id: str, *, delete_file: bool = True) -> None:
        info = self._state.setdefault("pending", {}).pop(template_id, None)
        if delete_file and info and info.get("staged_file"):
            path = self._resolve_state_path(info["staged_file"])
            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                pass

    def _new_installed_record(
        self,
        entry: Dict[str, Any],
        template: Dict[str, Any],
        *,
        installed_sha256: str,
        old_version: Optional[str] = None,
        adopted: bool = False,
    ) -> Dict[str, Any]:
        tid = entry["id"]
        category = normalize_category(template.get("category") or entry.get("category"))
        return {
            "id": tid,
            "version": str(entry.get("version") or "1.0.0"),
            "name": str(template.get("name") or entry.get("name") or tid),
            "source_sha256": str(entry.get("sha256") or "").lower(),
            "installed_sha256": installed_sha256,
            "path": f"{tid}.json",
            "source": str(entry.get("source") or template.get("source") or ""),
            "author": str(entry.get("author") or template.get("author") or ""),
            "license": str(entry.get("license") or template.get("license") or ""),
            "category": category,
            "category_label": CATEGORY_LABELS.get(category, category),
            "model_id": str(template.get("model_id") or entry.get("model_id") or ""),
            "format": str(entry.get("format") or ""),
            "community": bool(template.get("community")),
            "subscription_id": str(entry.get("_subscription_id") or ""),
            "source_url": str(entry.get("source_url") or ""),
            "installed_at": _utc_now_iso(self._now()),
            "updated_from": old_version,
            "adopted": adopted,
            "user_modified": False,
        }

    def _deps_context(self) -> Dict[str, Any]:
        comfy_url, comfy_base, _app_version = self._runtime_defaults()
        installed_models = scan_installed_models(comfy_base)
        object_info: Optional[Dict[str, Any]] = None
        if comfy_url:
            try:
                from core.diagnostics import fetch_object_info
                object_info = fetch_object_info(comfy_url, timeout=2.0)
            except Exception:  # noqa: BLE001
                object_info = None
        return {
            "installed_models": installed_models,
            "object_info": object_info,
            "comfyui_url": comfy_url,
            "comfyui_base_dir": comfy_base,
        }

    def _validate_and_gate(
        self,
        entry: Dict[str, Any],
        manifest: Dict[str, Any],
        template: Dict[str, Any],
        out_bytes: bytes,
        deps_ctx: Optional[Callable[[], Dict[str, Any]]],
        *,
        target_exists: bool,
    ) -> Dict[str, Any]:
        tid = entry["id"]
        _comfy_url, _comfy_base, app_version = self._runtime_defaults()

        # 1) 应用版本兼容性：老版本 App 不吃新模板，挂起等升级
        if not is_entry_compatible(entry, manifest, app_version):
            required = str(entry.get("min_app_version") or manifest.get("app_min_version") or "")
            outcome = self._store_pending(entry, template, out_bytes, reason="app_version", detail=f"需要应用版本 >= {required}")
            outcome["info"]["min_app_version"] = required
            return outcome

        # 2) 结构 / 合同 / 可执行性
        check = validate_normalized_template(template, entry)
        if not check.get("ok"):
            return {"status": "failed", "id": tid, "error": str(check.get("error") or "模板校验失败")}
        template["contract"] = check.get("contract") or template.get("contract")

        # 3) 依赖预检（模型扫描 + ComfyUI 在线时查节点；拿不到 inventory 视为未验证，不阻断）
        ctx = deps_ctx() if deps_ctx else {"installed_models": None, "object_info": None}
        deps = check_dependencies(
            template,
            installed_models=ctx.get("installed_models"),
            object_info=ctx.get("object_info"),
        )
        if deps.get("missing_models") or deps.get("missing_nodes"):
            outcome = self._store_pending(
                entry,
                template,
                out_bytes,
                reason="missing_dependencies",
                missing_models=deps.get("missing_models"),
                missing_nodes=deps.get("missing_nodes"),
                detail="本机缺少节点或模型，旧版保持启用",
            )
            return outcome

        installed_sha = sha256_bytes(out_bytes)
        category = normalize_category(template.get("category") or entry.get("category"))
        info = {
            "id": tid,
            "name": str(template.get("name") or entry.get("name") or tid),
            "version": str(entry.get("version") or ""),
            "old_version": (self._state.get("templates", {}).get(tid) or {}).get("version"),
            "action": "update" if target_exists else "install",
            "author": str(entry.get("author") or template.get("author") or ""),
            "category": category,
            "category_label": CATEGORY_LABELS.get(category, category),
            "model_id": str(template.get("model_id") or entry.get("model_id") or ""),
            "source_sha256": str(entry.get("sha256") or "").lower(),
            "installed_sha256": installed_sha,
            "changelog": str(entry.get("changelog") or ""),
            "dependency_verified": bool(deps.get("verified")),
            "dependency_warning": "" if deps.get("verified") else "ComfyUI 未连接或未配置路径，节点/模型依赖尚未验证",
        }
        return {
            "status": "ready",
            "id": tid,
            "entry": entry,
            "template": template,
            "out_bytes": out_bytes,
            "info": info,
        }

    def _process_entry(
        self,
        entry: Dict[str, Any],
        manifest: Dict[str, Any],
        *,
        apply: bool,
        deps_ctx: Callable[[], Dict[str, Any]],
    ) -> Dict[str, Any]:
        state = self._state
        tid = entry["id"]
        target = self._target_path(tid)
        local_exists = target.is_file()
        local_sha = sha256_file(target) if local_exists else None
        st = state.get("templates", {}).get(tid)
        hold = state.get("holds", {}).get(tid)
        entry_version = str(entry.get("version") or "")
        entry_sha = str(entry.get("sha256") or "").lower()

        # 回滚保护：用户回滚过的版本不自动重复覆盖，直到仓库发布更新版本
        if isinstance(hold, dict) and not is_version_newer(entry_version, hold.get("hold_version")):
            return {
                "status": "skipped",
                "id": tid,
                "reason": "rolled_back",
                "detail": f"用户已回滚至 {hold.get('version') or '旧版'}，跳过 {entry_version}",
            }

        # 本地文件存在性 / 用户修改保护
        if st:
            if not local_exists:
                return {"status": "skipped", "id": tid, "reason": "local_missing", "detail": "本地模板已被删除，不自动恢复"}
            if st.get("installed_sha256") and local_sha != st["installed_sha256"]:
                return {"status": "skipped", "id": tid, "reason": "user_modified", "detail": "本地模板被修改过，保留用户版本"}
            if compare_versions(entry_version, st.get("version") or "0.0.0") <= 0:
                return {"status": "up_to_date", "id": tid, "version": st.get("version"), "name": st.get("name")}
        else:
            if local_exists:
                if local_sha == entry_sha:
                    # 本地已经是最新上游文件（首次接管已有模板），直接登记，避免重复下载/覆盖
                    try:
                        raw = json.loads(target.read_text(encoding="utf-8"))
                    except Exception:  # noqa: BLE001
                        raw = {}
                    template = {}
                    try:
                        if isinstance(raw, dict) and raw.get("workflow"):
                            template = normalize_template(raw, entry)
                    except Exception:  # noqa: BLE001
                        template = {}
                    state.setdefault("templates", {})[tid] = self._new_installed_record(
                        entry, template, installed_sha256=local_sha or "", adopted=True,
                    )
                    return {"status": "up_to_date", "id": tid, "version": entry_version, "name": entry.get("name")}
                base_sha = str(entry.get("base_sha256") or "").lower()
                if not base_sha or local_sha != base_sha:
                    return {"status": "skipped", "id": tid, "reason": "user_modified", "detail": "本地存在同名但来源不同的模板，保留本地版本"}

        # 只检查不应用：返回可用更新，不下载
        if not apply:
            raw_category = str(entry.get("category") or "").strip()
            if raw_category:
                category = normalize_category(raw_category)
                category_label = str(entry.get("category_label") or CATEGORY_LABELS.get(category, category))
            else:
                cls = classify_category(
                    name=str(entry.get("name") or ""),
                    path_text=tid,
                    tags=entry.get("tags") if isinstance(entry.get("tags"), list) else None,
                )
                category = str(cls.get("category") or "other")
                category_label = str(entry.get("category_label") or cls.get("label") or CATEGORY_LABELS.get(category, category))
            return {
                "status": "available",
                "id": tid,
                "info": {
                    "id": tid,
                    "name": str(entry.get("name") or tid),
                    "current_version": (st or {}).get("version"),
                    "version": entry_version,
                    "author": str(entry.get("author") or ""),
                    "category": category,
                    "category_label": category_label,
                    "model_id": str(entry.get("model_id") or ""),
                    "changelog": str(entry.get("changelog") or ""),
                    "action": "update" if local_exists else "install",
                },
            }

        # 之前挂起过同版本同源文件：不重复下载，直接复检依赖
        pending = state.get("pending", {}).get(tid)
        if pending and pending.get("version") == entry_version and pending.get("source_sha256") == entry_sha:
            staged_path = self._resolve_state_path(str(pending.get("staged_file") or ""))
            if staged_path.is_file():
                try:
                    staged_bytes = staged_path.read_bytes()
                    template = json.loads(staged_bytes.decode("utf-8"))
                    if not isinstance(template, dict):
                        raise ValueError("pending 模板不是对象")
                    template["id"] = tid
                    outcome = self._validate_and_gate(
                        entry, manifest, template, staged_bytes, deps_ctx, target_exists=local_exists,
                    )
                    if outcome.get("status") in ("ready", "pending", "failed"):
                        if outcome["status"] == "failed":
                            self._clear_pending(tid)
                        return outcome
                except Exception:  # noqa: BLE001
                    self._clear_pending(tid)

        # 下载 + 嫁接归一化
        body = self._download_entry(entry, manifest)
        try:
            raw = json.loads(body.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            return {"status": "failed", "id": tid, "error": f"下载内容不是合法 JSON: {exc}"}
        if not isinstance(raw, dict):
            return {"status": "failed", "id": tid, "error": "下载内容不是 JSON 对象"}
        fmt = detect_format(raw, entry.get("format"))
        try:
            template = normalize_template(raw, entry)
        except Exception as exc:  # noqa: BLE001
            return {"status": "failed", "id": tid, "error": f"嫁接层归一化失败: {exc}"}
        template["id"] = tid
        out_bytes = body if fmt == "youhui-template" else json.dumps(template, ensure_ascii=False, indent=2).encode("utf-8")
        outcome = self._validate_and_gate(entry, manifest, template, out_bytes, deps_ctx, target_exists=local_exists)
        if outcome.get("status") in ("pending", "failed"):
            return outcome
        return outcome

    # ------------------------------------------------------------------
    # 原子应用与回滚
    # ------------------------------------------------------------------
    def _backup_dir(self, template_id: str) -> Path:
        return self.state_dir / "backups" / _short_hash(template_id)

    def _prune_backups(
        self,
        template_id: str,
        *,
        deferred_deletions: Optional[List[Path]] = None,
    ) -> List[Dict[str, Any]]:
        backups = list(self._state.get("backups", {}).get(template_id) or [])
        backups.sort(key=lambda b: str(b.get("backed_up_at") or ""), reverse=True)
        keep, drop = backups[:BACKUPS_KEEP], backups[BACKUPS_KEEP:]
        for item in drop:
            try:
                path = self._resolve_state_path(str(item.get("path") or ""))
                if not path.is_file():
                    continue
                if deferred_deletions is not None:
                    deferred_deletions.append(path)
                else:
                    path.unlink()
            except OSError:
                pass
        self._state.setdefault("backups", {})[template_id] = keep
        return keep

    def _apply_planned(self, planned: List[Dict[str, Any]]) -> Dict[str, Any]:
        state = self._state
        now = self._now()
        before_state = copy.deepcopy(state)
        tx_entries: List[Dict[str, Any]] = []
        updated: List[Dict[str, Any]] = []
        file_snapshots: Dict[str, Optional[bytes]] = {}
        newly_created_backups: List[Path] = []
        deferred_deletions: List[Path] = []
        try:
            # 先对本次会触碰的所有目标文件拍快照；任何失败都按快照完整恢复
            for act in planned:
                tid = act["entry"]["id"]
                if tid in file_snapshots:
                    continue
                target = self._target_path(tid)
                file_snapshots[tid] = target.read_bytes() if target.is_file() else None

            for act in planned:
                entry = act["entry"]
                tid = entry["id"]
                target = self._target_path(tid)
                old_bytes = file_snapshots.get(tid)
                old_existed = old_bytes is not None
                old_state = copy.deepcopy(before_state.get("templates", {}).get(tid))
                old_version = None
                backup_path: Optional[Path] = None
                old_sha = None
                if old_existed:
                    old_sha = sha256_bytes(old_bytes or b"")
                    old_version = (old_state or {}).get("version") or _guess_template_version_from_file(target)
                    backup_dir = self._backup_dir(tid)
                    backup_file = backup_dir / f"{slugify(old_version, 'old', 24)}__{int(now * 1000)}__{(old_sha or '')[:8]}.json"
                    atomic_write_bytes(backup_file, old_bytes or b"")
                    newly_created_backups.append(backup_file)
                    backup_path = backup_file
                    state.setdefault("backups", {}).setdefault(tid, []).append({
                        "version": old_version,
                        "sha256": old_sha,
                        "path": self._rel_state_path(backup_file),
                        "backed_up_at": _utc_now_iso(now),
                        "state": copy.deepcopy(old_state),
                    })
                # 原子写入目标文件
                atomic_write_bytes(target, act["out_bytes"])
                new_record = self._new_installed_record(
                    entry,
                    act["template"],
                    installed_sha256=act["info"]["installed_sha256"],
                    old_version=old_version,
                    adopted=False,
                )
                state.setdefault("templates", {})[tid] = new_record
                pending_info = (state.get("pending") or {}).get(tid)
                if isinstance(pending_info, dict) and pending_info.get("staged_file"):
                    deferred_deletions.append(self._resolve_state_path(str(pending_info["staged_file"])))
                self._clear_pending(tid, delete_file=False)
                state.setdefault("holds", {}).pop(tid, None)
                self._prune_backups(tid, deferred_deletions=deferred_deletions)
                tx_entries.append({
                    "id": tid,
                    "name": act["info"].get("name"),
                    "target_path": str(target),
                    "old_existed": old_existed,
                    "old_version": old_version,
                    "old_sha256": old_sha,
                    "backup_path": self._rel_state_path(backup_path) if backup_path else None,
                    "old_state": old_state,
                    "new_version": str(entry.get("version") or ""),
                    "new_source_sha256": str(entry.get("sha256") or ""),
                    "new_installed_sha256": act["info"]["installed_sha256"],
                    "action": "update" if old_existed else "install",
                    "summary": act["info"],
                })
                updated.append({
                    "id": tid,
                    "name": act["info"].get("name"),
                    "version": str(entry.get("version") or ""),
                    "old_version": old_version,
                    "action": "update" if old_existed else "install",
                    "author": act["info"].get("author"),
                    "category": act["info"].get("category"),
                    "category_label": act["info"].get("category_label"),
                    "model_id": act["info"].get("model_id"),
                    "changelog": act["info"].get("changelog") or "",
                    "dependency_warning": act["info"].get("dependency_warning") or "",
                })
            if tx_entries:
                state["last_transaction"] = {"at": _utc_now_iso(now), "entries": tx_entries}
            self._save_state()
            # 状态落盘成功后再删除旧备份/待启用暂存文件，避免回滚时引用丢失
            for path in deferred_deletions:
                try:
                    if path.is_file():
                        path.unlink()
                except OSError as exc:
                    log.warning("清理旧更新文件失败 %s: %s", path, exc)
            self._reload_workflow_manager()
            return {"updated": updated, "failed": []}
        except Exception as exc:  # noqa: BLE001
            log.error("应用工作流更新失败，开始回滚本次事务: %s", exc, exc_info=True)
            # 按事务开始前快照恢复所有目标文件，避免只更新一半
            for tid, old_bytes in file_snapshots.items():
                try:
                    target = self._target_path(tid)
                    if old_bytes is None:
                        if target.is_file():
                            target.unlink()
                    else:
                        atomic_write_bytes(target, old_bytes)
                except Exception as restore_exc:  # noqa: BLE001
                    log.error("回滚 %s 失败: %s", tid, restore_exc)
            self._state = before_state
            try:
                self._save_state()
            except Exception as save_exc:  # noqa: BLE001
                log.error("保存回滚后的更新状态失败: %s", save_exc)
            # 清理失败事务中新写出的备份文件（状态已恢复到事务前）
            for backup_file in newly_created_backups:
                try:
                    if backup_file.is_file():
                        backup_file.unlink()
                except OSError:
                    pass
            self._reload_workflow_manager()
            return {
                "updated": [],
                "failed": [{
                    "id": planned[0]["id"] if planned else "",
                    "error": f"写入失败，已回滚本次更新: {exc}",
                }],
            }

    def _reload_workflow_manager(self) -> None:
        try:
            from workflow_engine.workflow_manager import get_workflow_manager
            manager = get_workflow_manager()
            if hasattr(manager, "reload"):
                manager.reload()
        except Exception as exc:  # noqa: BLE001
            log.warning("刷新工作流模板管理器失败: %s", exc)

    # ------------------------------------------------------------------
    # 自动检查 / 应用
    # ------------------------------------------------------------------
    def _should_skip_auto(self, trigger: str, force: bool, now: float) -> Optional[Dict[str, Any]]:
        if trigger == "manual" or force:
            return None
        state = self._state
        prefs = state.get("preferences") or {}
        if not prefs.get("auto_check", True):
            return {"success": True, "skipped": True, "reason": "auto_check_disabled", "message": "自动检查已关闭"}
        last_ts = _parse_iso_ts(state.get("last_check_at"))
        next_retry_ts = _parse_iso_ts(state.get("next_retry_at"))
        fail_count = int(state.get("fail_count") or 0)
        if trigger in ("startup", "foreground"):
            if last_ts is not None and now - last_ts < FOREGROUND_COOLDOWN_SECONDS:
                return {"success": True, "skipped": True, "reason": "cooldown", "message": "15 秒内已检查过，跳过"}
            if fail_count > 0 and next_retry_ts is not None and now < next_retry_ts:
                return {"success": True, "skipped": True, "reason": "backoff", "message": "上次检查失败，等待重试时间"}
        elif trigger == "retry":
            if fail_count <= 0:
                return {"success": True, "skipped": True, "reason": "no_retry_needed", "message": "无需重试"}
            if next_retry_ts is not None and now < next_retry_ts:
                return {"success": True, "skipped": True, "reason": "backoff_wait", "message": "未到重试时间"}
        return None

    # ------------------------------------------------------------------
    # 自定义订阅源
    # ------------------------------------------------------------------
    @staticmethod
    def _subscription_view(sub: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": str(sub.get("id") or ""),
            "name": str(sub.get("name") or "自定义源"),
            "url": str(sub.get("url") or ""),
            "enabled": bool(sub.get("enabled", True)),
            "added_at": sub.get("added_at"),
            "last_check_at": sub.get("last_check_at"),
            "last_success_at": sub.get("last_success_at"),
            "last_error": sub.get("last_error"),
            "template_count": int(sub.get("template_count") or 0),
            "manifest_generated_at": sub.get("manifest_generated_at"),
            "manifest_source_url": sub.get("manifest_source_url"),
        }

    def _find_subscription(self, subscription_id: str) -> Optional[Dict[str, Any]]:
        for sub in self._state.get("subscriptions") or []:
            if isinstance(sub, dict) and str(sub.get("id") or "") == str(subscription_id):
                return sub
        return None

    def add_subscription(self, url: str, name: Optional[str] = None) -> Dict[str, Any]:
        """添加自定义 manifest 订阅源；添加时立即预检一次，失败也保留以便后续重试。"""
        normalized = normalize_subscription_url(url)
        with self._lock:
            subs = self._state.setdefault("subscriptions", [])
            if any(isinstance(s, dict) and str(s.get("url") or "") == normalized for s in subs):
                raise ValueError("该订阅源已存在")
            now = self._now()
            sub: Dict[str, Any] = {
                "id": f"sub-{_short_hash(normalized)}",
                "name": (name or "").strip(),
                "url": normalized,
                "enabled": True,
                "added_at": _utc_now_iso(now),
                "last_check_at": None,
                "last_success_at": None,
                "last_error": None,
                "template_count": 0,
                "manifest_generated_at": None,
                "manifest_source_url": None,
            }
            subs.append(sub)
            preview: Dict[str, Any] = {"success": False, "template_count": 0, "error": ""}
            try:
                manifest, _etag, source_url, _unchanged = self._fetch_subscription_manifest(sub)
                source = manifest.get("source") if isinstance(manifest.get("source"), dict) else {}
                repo = str(source.get("repo") or "").strip()
                if not sub["name"]:
                    sub["name"] = repo or (urlsplit(normalized).hostname or "自定义源")
                sub["last_check_at"] = _utc_now_iso(now)
                sub["last_success_at"] = _utc_now_iso(now)
                sub["last_error"] = None
                sub["template_count"] = len(manifest.get("templates") or [])
                sub["manifest_generated_at"] = manifest.get("generated_at")
                sub["manifest_source_url"] = source_url
                preview = {"success": True, "template_count": sub["template_count"], "error": ""}
            except Exception as exc:  # noqa: BLE001
                if not sub["name"]:
                    sub["name"] = urlsplit(normalized).hostname or "自定义源"
                sub["last_check_at"] = _utc_now_iso(now)
                sub["last_error"] = str(exc)
                preview = {"success": False, "template_count": 0, "error": str(exc)}
            self._save_state()
            return {"subscription": self._subscription_view(sub), "preview": preview}

    def update_subscription(
        self,
        subscription_id: str,
        *,
        enabled: Optional[bool] = None,
        name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._lock:
            sub = self._find_subscription(subscription_id)
            if sub is None:
                return None
            if enabled is not None:
                sub["enabled"] = bool(enabled)
            if name is not None:
                trimmed = str(name).strip()
                sub["name"] = trimmed or (urlsplit(str(sub.get("url") or "")).hostname or "自定义源")
            self._save_state()
            return self._subscription_view(sub)

    def remove_subscription(self, subscription_id: str) -> bool:
        with self._lock:
            subs = self._state.get("subscriptions") or []
            kept = [s for s in subs if not (isinstance(s, dict) and str(s.get("id") or "") == str(subscription_id))]
            if len(kept) == len(subs):
                return False
            self._state["subscriptions"] = kept
            cache = self._load_subscription_cache()
            if subscription_id in cache:
                cache.pop(subscription_id, None)
                self._save_subscription_cache(cache)
            # 清理该订阅源留下的待启用暂存项，已安装的模板保持不动
            for tid, info in list((self._state.get("pending") or {}).items()):
                if isinstance(info, dict) and str(info.get("subscription_id") or "") == str(subscription_id):
                    self._clear_pending(tid)
            self._save_state()
            return True

    def _decorate_subscription_entries(
        self,
        manifest: Dict[str, Any],
        subscription: Dict[str, Any],
        manifest_url: str,
    ) -> List[Dict[str, Any]]:
        source_bases = self._manifest_source_bases(manifest, manifest_url)
        decorated: List[Dict[str, Any]] = []
        for raw in manifest.get("templates") or []:
            if not isinstance(raw, dict):
                continue
            entry = copy.deepcopy(raw)
            entry["_subscription_id"] = str(subscription.get("id") or "")
            entry["_subscription_url"] = str(subscription.get("url") or "")
            entry["_source_manifest_url"] = manifest_url
            entry["_source_bases"] = list(source_bases)
            if not entry.get("min_app_version"):
                entry["min_app_version"] = str(manifest.get("app_min_version") or "0.0.0")
            decorated.append(entry)
        return decorated

    def check(self, trigger: str = "manual", *, apply: Optional[bool] = None, force: bool = False) -> Dict[str, Any]:
        with self._lock:
            now = self._now()
            state = self._state
            skip = self._should_skip_auto(trigger, force, now)
            if skip is not None:
                skip["trigger"] = trigger
                return skip
            if apply is None:
                apply = bool((state.get("preferences") or {}).get("auto_apply", True))

            state["last_check_at"] = _utc_now_iso(now)
            state["last_check_trigger"] = trigger

            source_errors: List[Dict[str, str]] = []
            combined_entries: List[Dict[str, Any]] = []
            seen_ids: set = set()
            early_failed: List[Dict[str, str]] = []
            official_manifest: Optional[Dict[str, Any]] = None
            official_manifest_url: Optional[str] = None
            official_unchanged = False
            official_loaded = False
            subscription_loaded = False

            try:
                manifest, etag, manifest_url, unchanged = self.fetch_manifest()
                official_manifest = manifest
                official_manifest_url = manifest_url
                official_unchanged = unchanged
                official_loaded = True
                state["etag"] = etag
                state["manifest_url"] = manifest_url
                state["manifest_generated_at"] = manifest.get("generated_at")
                self._save_manifest_cache({
                    "etag": etag,
                    "url": manifest_url,
                    "manifest": manifest,
                    "fetched_at": _utc_now_iso(now),
                })
                for entry in manifest.get("templates") or []:
                    if isinstance(entry, dict):
                        tid = str(entry.get("id") or "")
                        if tid in seen_ids:
                            early_failed.append({"id": tid, "error": "manifest 中 ID 重复"})
                            continue
                        seen_ids.add(tid)
                        combined_entries.append(entry)
            except Exception as exc:  # noqa: BLE001
                source_errors.append({"source": "官方仓库", "error": str(exc)})

            # 追加所有启用的自定义订阅源；单个源失败不影响其他源
            for sub in state.get("subscriptions") or []:
                if not isinstance(sub, dict) or not sub.get("enabled", True):
                    continue
                if not str(sub.get("url") or "").startswith(("http://", "https://")):
                    sub["last_error"] = "订阅链接无效"
                    source_errors.append({"source": str(sub.get("name") or "自定义源"), "error": "订阅链接无效"})
                    continue
                sub["last_check_at"] = _utc_now_iso(now)
                try:
                    sub_manifest, _sub_etag, sub_url, _sub_unchanged = self._fetch_subscription_manifest(sub)
                    subscription_loaded = True
                    sub["last_success_at"] = _utc_now_iso(now)
                    sub["last_error"] = None
                    sub["template_count"] = len(sub_manifest.get("templates") or [])
                    sub["manifest_generated_at"] = sub_manifest.get("generated_at")
                    sub["manifest_source_url"] = sub_url
                    for entry in self._decorate_subscription_entries(sub_manifest, sub, sub_url):
                        tid = str(entry.get("id") or "")
                        if tid in seen_ids:
                            early_failed.append({
                                "id": tid,
                                "error": f"与已有模板 ID 冲突，已跳过（{sub.get('name') or sub.get('url')}）",
                            })
                            continue
                        seen_ids.add(tid)
                        combined_entries.append(entry)
                except Exception as exc:  # noqa: BLE001
                    sub["last_error"] = str(exc)
                    source_errors.append({"source": str(sub.get("name") or sub.get("url") or "自定义源"), "error": str(exc)})

            loaded_any = official_loaded or subscription_loaded
            if not loaded_any:
                # 所有源都失败：进入与原来一致的失败退避
                error_text = "；".join(f"{item['source']}: {item['error']}" for item in source_errors) or "没有可用的更新源"
                fail_count = int(state.get("fail_count") or 0) + 1
                delay = min(RETRY_BASE_SECONDS * (2 ** (fail_count - 1)), RETRY_MAX_SECONDS)
                result = {
                    "success": False,
                    "trigger": trigger,
                    "error": error_text,
                    "source_errors": source_errors,
                    "fail_count": fail_count,
                    "retry_in_seconds": delay,
                    "next_retry_at": _utc_now_iso(now + delay),
                    "checked_at": _utc_now_iso(now),
                }
                state["last_error"] = error_text
                state["fail_count"] = fail_count
                state["next_retry_at"] = result["next_retry_at"]
                state["last_result"] = result
                self._save_state()
                return result

            # 至少有一个源拉取成功
            state["last_error"] = None
            state["fail_count"] = 0
            state["next_retry_at"] = None
            state["last_success_at"] = _utc_now_iso(now)

            result: Dict[str, Any] = {
                "success": True,
                "trigger": trigger,
                "checked_at": _utc_now_iso(now),
                "manifest": {
                    "generated_at": official_manifest.get("generated_at") if official_manifest else None,
                    "source_url": official_manifest_url,
                    "unchanged_304": bool(official_unchanged),
                    "entry_count": len(combined_entries),
                },
                "source_errors": source_errors,
                "updated": [],
                "pending": [],
                "available": [],
                "skipped": [],
                "failed": list(early_failed),
                "up_to_date": 0,
                "started_at": _utc_now_iso(now),
            }

            planned: List[Dict[str, Any]] = []
            deps_cache: Dict[str, Any] = {}
            deps_loaded = False

            def _deps_ctx() -> Dict[str, Any]:
                nonlocal deps_loaded, deps_cache
                if not deps_loaded:
                    deps_ctx = self._deps_context()
                    deps_cache.update(deps_ctx)
                    deps_loaded = True
                return deps_cache

            for entry in combined_entries:
                if not isinstance(entry, dict):
                    continue
                errs = validate_entry_basic(entry, manifest=official_manifest or {})
                tid = str(entry.get("id") or "")
                if errs:
                    result["failed"].append({"id": tid, "error": "; ".join(errs)})
                    continue
                try:
                    outcome = self._process_entry(entry, official_manifest or {}, apply=apply, deps_ctx=_deps_ctx)
                except Exception as exc:  # noqa: BLE001
                    log.error("处理工作流更新条目 %s 失败: %s", tid, exc, exc_info=True)
                    result["failed"].append({"id": tid, "error": str(exc)})
                    continue
                status = outcome.get("status")
                if status == "up_to_date":
                    result["up_to_date"] += 1
                elif status == "skipped":
                    result["skipped"].append({k: outcome.get(k) for k in ("id", "reason", "detail")})
                elif status == "available":
                    result["available"].append(outcome.get("info") or {"id": tid})
                elif status == "pending":
                    # pending 列表最后统一从 state 汇总，这里只记 id
                    pass
                elif status == "ready":
                    planned.append(outcome)
                elif status == "failed":
                    result["failed"].append({"id": tid, "error": outcome.get("error") or "未知错误"})
                else:
                    result["skipped"].append({"id": tid, "reason": str(status), "detail": ""})

            if apply and planned:
                applied = self._apply_planned(planned)
                result["updated"] = applied.get("updated") or []
                result["failed"].extend(applied.get("failed") or [])
            elif (not apply) and planned:
                # 理论上不会走到（apply=False 时已直接返回 available），留作兜底
                result["available"].extend(p.get("info") or {} for p in planned)

            # 汇总当前仍挂起的模板
            pending_map = state.get("pending") or {}
            result["pending"] = sorted(
                [copy.deepcopy(v) for v in pending_map.values()],
                key=lambda x: str(x.get("id") or ""),
            )
            result["finished_at"] = _utc_now_iso(self._now())
            result["summary"] = self._summarize_result(result)
            result["message"] = self._result_message(result)
            state["last_result"] = result
            self._save_state()
            return result

    @staticmethod
    def _summarize_result(result: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "updated": len(result.get("updated") or []),
            "pending": len(result.get("pending") or []),
            "failed": len(result.get("failed") or []),
            "skipped": len(result.get("skipped") or []),
            "available": len(result.get("available") or []),
            "up_to_date": int(result.get("up_to_date") or 0),
        }

    @staticmethod
    def _result_message(result: Dict[str, Any]) -> str:
        parts: List[str] = []
        updated = len(result.get("updated") or [])
        pending = len(result.get("pending") or [])
        failed = len(result.get("failed") or [])
        available = len(result.get("available") or [])
        if updated:
            parts.append(f"已更新 {updated} 个模板")
        if pending:
            parts.append(f"{pending} 个待启用（缺依赖或版本不兼容）")
        if available:
            parts.append(f"发现 {available} 个可用更新")
        if failed:
            parts.append(f"{failed} 个失败")
        if not parts:
            parts.append("所有工作流模板均为最新")
        return "；".join(parts)

    # ------------------------------------------------------------------
    # 回滚
    # ------------------------------------------------------------------
    def rollback(self, template_id: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            state = self._state
            now = self._now()
            tx = state.get("last_transaction")
            entries_to_restore: List[Dict[str, Any]] = []
            single = bool(template_id)
            if template_id:
                if not is_safe_template_path(template_id):
                    return {"success": False, "error": "模板 ID 不合法"}
                backups = list((state.get("backups") or {}).get(template_id) or [])
                if not backups:
                    # 可能是本次新安装的模板（无旧备份）
                    tx_entry = next((e for e in (tx or {}).get("entries", []) if e.get("id") == template_id), None)
                    if tx_entry and not tx_entry.get("old_existed"):
                        entries_to_restore.append({**tx_entry, "_remove_only": True})
                    else:
                        return {"success": False, "error": "没有可回滚的备份"}
                else:
                    backup = sorted(backups, key=lambda b: str(b.get("backed_up_at") or ""), reverse=True)[0]
                    current_state = copy.deepcopy(state.get("templates", {}).get(template_id))
                    current_version = (current_state or {}).get("version")
                    entries_to_restore.append({
                        "id": template_id,
                        "target_path": str(self._target_path(template_id)),
                        "backup_path": backup.get("path"),
                        "old_existed": True,
                        "old_state": copy.deepcopy(backup.get("state")) if backup.get("state") else None,
                        "old_version": backup.get("version"),
                        "new_version": current_version,
                        "backup_record": backup,
                    })
            else:
                if not tx or not tx.get("entries"):
                    return {"success": False, "error": "没有可回滚的更新记录"}
                entries_to_restore = list(reversed(tx.get("entries") or []))

            # 先校验所有要用的备份都存在，避免回滚到一半才发现缺文件
            for item in entries_to_restore:
                if item.get("_remove_only"):
                    continue
                backup_rel = item.get("backup_path")
                if not backup_rel:
                    return {"success": False, "error": "回滚失败: 缺少备份路径"}
                backup_file = self._resolve_state_path(str(backup_rel))
                if not backup_file.is_file():
                    return {"success": False, "error": f"回滚失败: 备份文件不存在: {backup_rel}"}

            before_state = copy.deepcopy(state)
            file_snapshots: List[Tuple[Path, Optional[bytes]]] = []
            consumed_backups: List[Path] = []
            rolled: List[Dict[str, Any]] = []
            rolled_ids = {str(item["id"]) for item in entries_to_restore}
            try:
                for item in entries_to_restore:
                    tid = str(item["id"])
                    target = self._target_path(tid)
                    file_snapshots.append((target, target.read_bytes() if target.is_file() else None))
                    backup_rel = item.get("backup_path")
                    if not item.get("_remove_only") and backup_rel:
                        backup_file = self._resolve_state_path(str(backup_rel))
                        atomic_write_bytes(target, backup_file.read_bytes())
                        consumed_backups.append(backup_file)
                        restored_sha = sha256_file(target)
                        old_state = copy.deepcopy(item.get("old_state")) if item.get("old_state") else None
                        if not old_state:
                            try:
                                restored_raw = json.loads(target.read_text(encoding="utf-8"))
                            except Exception:  # noqa: BLE001
                                restored_raw = {}
                            old_state = {
                                "id": tid,
                                "version": str(item.get("old_version") or restored_raw.get("version") or "0.0.0"),
                                "name": str(restored_raw.get("name") or tid),
                                "installed_sha256": restored_sha,
                                "source_sha256": restored_raw.get("source_sha256") or "",
                                "path": f"{tid}.json",
                                "author": str(restored_raw.get("author") or ""),
                                "category": normalize_category(restored_raw.get("category")),
                                "category_label": CATEGORY_LABELS.get(normalize_category(restored_raw.get("category")), ""),
                                "model_id": str(restored_raw.get("model_id") or ""),
                            }
                        state.setdefault("templates", {})[tid] = old_state
                        # 消耗这一份备份，连续回滚可以继续往前退（单模板回滚和整批回滚都要清掉记录）
                        backups = list((state.get("backups") or {}).get(tid) or [])
                        removed = False
                        if item.get("backup_record") and item["backup_record"] in backups:
                            backups.remove(item["backup_record"])
                            removed = True
                        elif backup_rel:
                            for idx, rec in enumerate(backups):
                                if str(rec.get("path") or "") == str(backup_rel):
                                    backups.pop(idx)
                                    removed = True
                                    break
                        if removed:
                            state.setdefault("backups", {})[tid] = backups
                        rolled.append({
                            "id": tid,
                            "name": old_state.get("name") or tid,
                            "version": old_state.get("version"),
                            "from_version": item.get("new_version"),
                            "action": "restore_backup",
                        })
                    else:
                        if target.is_file():
                            target.unlink()
                        state.setdefault("templates", {}).pop(tid, None)
                        rolled.append({
                            "id": tid,
                            "name": item.get("name") or tid,
                            "version": None,
                            "from_version": item.get("new_version"),
                            "action": "remove_new_install",
                        })
                    state.setdefault("pending", {}).pop(tid, None)
                    # 记住回滚位置：下次自动检查不要再把同一版本装回来
                    if item.get("new_version"):
                        state.setdefault("holds", {})[tid] = {
                            "hold_version": str(item.get("new_version")),
                            "version": (state.get("templates", {}).get(tid) or {}).get("version"),
                            "at": _utc_now_iso(now),
                        }
                # 单模板回滚只移除这一项，保留同批其他更新可继续“全部回滚”
                if single:
                    if isinstance(tx, dict) and tx.get("entries"):
                        remaining = [e for e in tx["entries"] if str(e.get("id")) not in rolled_ids]
                        state["last_transaction"] = {**tx, "entries": remaining} if remaining else None
                else:
                    state["last_transaction"] = None
                state["last_rollback"] = {"at": _utc_now_iso(now), "entries": rolled}
                self._save_state()
                self._reload_workflow_manager()
                # 状态落盘后再清理已消费的备份文件；删除失败不影响回滚结果
                for backup_file in consumed_backups:
                    try:
                        if backup_file.is_file():
                            backup_file.unlink()
                    except OSError:
                        pass
                return {"success": True, "rolled_back": rolled, "message": f"已回滚 {len(rolled)} 个模板"}
            except Exception as exc:  # noqa: BLE001
                log.error("回滚工作流失败: %s", exc, exc_info=True)
                # 回滚到一半出错：恢复被改动的文件和内存状态，避免文件与状态不一致
                for target, old_bytes in reversed(file_snapshots):
                    try:
                        if old_bytes is None:
                            if target.is_file():
                                target.unlink()
                        else:
                            atomic_write_bytes(target, old_bytes)
                    except Exception as restore_exc:  # noqa: BLE001
                        log.error("恢复回滚前文件失败 %s: %s", target, restore_exc)
                self._state = before_state
                return {"success": False, "error": f"回滚失败: {exc}"}

    # ------------------------------------------------------------------
    # 偏好与状态
    # ------------------------------------------------------------------
    def set_preferences(self, *, auto_check: Optional[bool] = None, auto_apply: Optional[bool] = None) -> Dict[str, Any]:
        with self._lock:
            prefs = self._state.setdefault("preferences", {"auto_check": True, "auto_apply": True})
            if auto_check is not None:
                prefs["auto_check"] = bool(auto_check)
            if auto_apply is not None:
                prefs["auto_apply"] = bool(auto_apply)
            self._save_state()
            return self.status()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            state = self._state
            templates = state.get("templates") or {}
            pending = sorted(
                [copy.deepcopy(v) for v in (state.get("pending") or {}).values()],
                key=lambda x: str(x.get("id") or ""),
            )
            installed = list(templates.values())
            by_model: Dict[str, int] = {}
            by_category: Dict[str, int] = {}
            for item in installed:
                m = str(item.get("model_id") or "unknown")
                c = str(item.get("category") or "other")
                by_model[m] = by_model.get(m, 0) + 1
                by_category[c] = by_category.get(c, 0) + 1
            rollback_available: List[Dict[str, Any]] = []
            for tid, backups in (state.get("backups") or {}).items():
                if not backups:
                    continue
                latest = sorted(backups, key=lambda b: str(b.get("backed_up_at") or ""), reverse=True)[0]
                current = templates.get(tid) or {}
                rollback_available.append({
                    "id": tid,
                    "name": current.get("name") or tid,
                    "current_version": current.get("version"),
                    "backup_version": latest.get("version"),
                    "backed_up_at": latest.get("backed_up_at"),
                })
            last_tx = state.get("last_transaction") or None
            recent_updates = []
            if isinstance(last_tx, dict):
                for item in last_tx.get("entries") or []:
                    summary = item.get("summary") if isinstance(item.get("summary"), dict) else {}
                    recent_updates.append({
                        "id": item.get("id"),
                        "name": item.get("name"),
                        "old_version": item.get("old_version"),
                        "new_version": item.get("new_version"),
                        "action": item.get("action"),
                        "category": summary.get("category"),
                        "category_label": summary.get("category_label"),
                        "model_id": summary.get("model_id"),
                        "author": summary.get("author"),
                    })
            return {
                "success": True,
                "source": {
                    "repo": DEFAULT_REPO,
                    "branch": DEFAULT_BRANCH,
                    "manifest_url": self.manifest_url,
                    "mirrors": self._manifest_urls()[1:],
                },
                "subscriptions": [
                    self._subscription_view(sub)
                    for sub in (state.get("subscriptions") or [])
                    if isinstance(sub, dict)
                ],
                "preferences": dict(state.get("preferences") or {"auto_check": True, "auto_apply": True}),
                "last_check_at": state.get("last_check_at"),
                "last_check_trigger": state.get("last_check_trigger"),
                "last_success_at": state.get("last_success_at"),
                "last_error": state.get("last_error"),
                "fail_count": int(state.get("fail_count") or 0),
                "next_retry_at": state.get("next_retry_at"),
                "manifest_generated_at": state.get("manifest_generated_at"),
                "installed_count": len(installed),
                "installed_by_model": by_model,
                "installed_by_category": by_category,
                "community_installed": [
                    {k: item.get(k) for k in ("id", "name", "version", "author", "category", "category_label", "model_id", "installed_at")}
                    for item in installed if item.get("community")
                ],
                "pending": pending,
                "recent_updates": recent_updates,
                "recent_updates_at": last_tx.get("at") if isinstance(last_tx, dict) else None,
                "rollback_available": rollback_available,
                "last_result": copy.deepcopy(state.get("last_result")),
                "last_rollback": copy.deepcopy(state.get("last_rollback")),
            }

    # ------------------------------------------------------------------
    # 调度辅助
    # ------------------------------------------------------------------
    def run_due_retry(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            state = self._state
            prefs = state.get("preferences") or {}
            if not prefs.get("auto_check", True):
                return None
            if int(state.get("fail_count") or 0) <= 0:
                return None
            next_ts = _parse_iso_ts(state.get("next_retry_at"))
            if next_ts is not None and self._now() < next_ts:
                return None
        return self.check(trigger="retry", apply=None, force=False)

    def wait_for_initial_check(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            state = self._state
            prefs = state.get("preferences") or {}
            if not prefs.get("auto_check", True):
                return None
        # 启动检查仍走 15 秒节流：前端刚查过就跳过，间隔够久则补查一次
        return self.check(trigger="startup", apply=None, force=False)


# ----------------------------------------------------------------------
# 单例与后台调度（冷启动检查 + 失败退避重试）
# ----------------------------------------------------------------------
_updater_singleton: Optional[WorkflowUpdater] = None
_updater_singleton_lock = threading.Lock()
_scheduler_lock = threading.Lock()
_scheduler_started = False
_scheduler_stop = threading.Event()


def get_workflow_updater() -> WorkflowUpdater:
    global _updater_singleton
    with _updater_singleton_lock:
        if _updater_singleton is None:
            _updater_singleton = WorkflowUpdater()
        return _updater_singleton


def reset_workflow_updater_singleton() -> None:
    """测试用：清空单例，下次取到全新实例。"""
    global _updater_singleton
    with _updater_singleton_lock:
        _updater_singleton = None


def _scheduler_loop() -> None:
    if _scheduler_stop.wait(4):
        return
    try:
        updater = get_workflow_updater()
        updater.wait_for_initial_check()
    except Exception as exc:  # noqa: BLE001
        log.warning("工作流更新启动检查失败: %s", exc)
    while not _scheduler_stop.wait(60):
        try:
            updater = get_workflow_updater()
            updater.run_due_retry()
        except Exception as exc:  # noqa: BLE001
            log.warning("工作流更新重试检查失败: %s", exc)


def start_workflow_update_scheduler() -> None:
    """在 FastAPI startup 中调用；启动失败绝不阻塞应用启动。"""
    global _scheduler_started
    if os.environ.get("YOUHUI_DISABLE_WORKFLOW_UPDATE_SCHEDULER", "").strip() in ("1", "true", "yes"):
        return
    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True
        _scheduler_stop.clear()
        thread = threading.Thread(target=_scheduler_loop, name="youhui-workflow-updater", daemon=True)
        thread.start()


def stop_workflow_update_scheduler() -> None:
    global _scheduler_started
    with _scheduler_lock:
        _scheduler_started = False
        _scheduler_stop.set()