"""Nối tới phần mềm nguồn. Odoo chỉ đọc; NetSuite chưa có."""

from .base import Adapter, ResultUnknown, SourceDown, SourceRefused

__all__ = ["Adapter", "ResultUnknown", "SourceDown", "SourceRefused"]
