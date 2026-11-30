from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class PageTicket:
    """一次检索的翻页进度。凭证即状态：中断后凭最近一次凭证恢复，无需服务端会话。"""
    query: dict[str, Any]
    emitted: tuple[str, ...]
    groups: dict[str, int]
    waiting: dict[str, int]
    page: int
    stamp: str
