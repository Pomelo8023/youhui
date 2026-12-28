# -*- coding: utf-8 -*-
"""更新器 HTTP 下载层：带超时/大小上限/条件请求，可注入假实现做测试。"""

from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, Optional

DEFAULT_USER_AGENT = "YouhuiWorkflowUpdater/1.0 (+https://github.com/Pomelo8023/youhui)"


@dataclass
class HttpResponse:
    status: int
    body: bytes = b""
    headers: Dict[str, str] = field(default_factory=dict)
    url: str = ""


class FetchError(RuntimeError):
    pass


class UrllibFetcher:
    """最小 HTTP GET 实现（不依赖 requests，打包体积不变）。"""

    def __init__(self, user_agent: str = DEFAULT_USER_AGENT):
        self.user_agent = user_agent

    def get(
        self,
        url: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 8.0,
        max_bytes: int = 2 * 1024 * 1024,
    ) -> HttpResponse:
        req_headers = {"User-Agent": self.user_agent, "Accept": "*/*"}
        if headers:
            req_headers.update({str(k): str(v) for k, v in headers.items()})
        req = urllib.request.Request(url, headers=req_headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                final_url = resp.geturl() or url
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                if status == 304:
                    return HttpResponse(status=304, headers=resp_headers, url=final_url)
                content_length = resp_headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > max_bytes:
                            raise FetchError(f"响应过大（{content_length} > {max_bytes} bytes）")
                    except ValueError:
                        pass
                data = resp.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise FetchError(f"响应超过大小上限 {max_bytes} bytes")
                return HttpResponse(status=status, body=data, headers=resp_headers, url=final_url)
        except urllib.error.HTTPError as exc:
            resp_headers = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            if exc.code == 304:
                return HttpResponse(status=304, headers=resp_headers, url=url)
            detail = ""
            try:
                detail = exc.read(256).decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass
            raise FetchError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
        except FetchError:
            raise
        except Exception as exc:  # URLError/socket timeout 等
            raise FetchError(f"请求失败: {exc}") from exc