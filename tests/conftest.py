from __future__ import annotations

from collections.abc import Iterator

import pytest

from rag.core.config import get_settings
from rag.core.logging import clear_request_context


@pytest.fixture(autouse=True)
def reset_runtime_state() -> Iterator[None]:
    """Đảm bảo settings cache và log context không rò rỉ giữa các test."""
    get_settings.cache_clear()
    clear_request_context()
    yield
    get_settings.cache_clear()
    clear_request_context()
