"""Smoke test cho skeleton: đảm bảo package được cài đặt và import được.

Test này sẽ được thay bằng test thật khi các module bắt đầu được implement.
"""

from __future__ import annotations

import rag


def test_package_importable() -> None:
    assert rag.__name__ == "rag"
