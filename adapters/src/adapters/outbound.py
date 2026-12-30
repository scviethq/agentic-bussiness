"""Đường ra ngoài của bản chạy. Địa chỉ do người dùng nhập, nên không cho trỏ vào mạng nội bộ của máy chủ."""

from __future__ import annotations

import ipaddress
import os
import socket

import httpcore
import httpx

from .base import SourceRefused


def private_allowed() -> bool:
    """Bản cài trên máy của chính khách, cạnh Odoo của họ, thì người vận hành bật biến này."""
    return os.environ.get("ALLOW_PRIVATE_SOURCES") == "1"


class _Guarded(httpcore.SyncBackend):
    """Kiểm địa chỉ ngay lúc nối, và nối đúng địa chỉ vừa kiểm: tên miền không kịp đổi sang chỗ khác ở giữa."""

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        try:
            found = [x[4][0] for x in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
        except OSError as e:
            raise httpcore.ConnectError("không tìm thấy tên miền") from e
        if not private_allowed() and any(not ipaddress.ip_address(a).is_global for a in found):
            raise SourceRefused("Địa chỉ này nằm trong mạng nội bộ của máy chủ nên không dùng được")
        return super().connect_tcp(found[0], port, timeout, local_address, socket_options)


def open_client() -> httpx.Client:
    transport = httpx.HTTPTransport(retries=0)
    transport._pool = httpcore.ConnectionPool(ssl_context=httpx.create_ssl_context(), max_connections=5, network_backend=_Guarded())
    return httpx.Client(transport=transport, timeout=httpx.Timeout(20, connect=8), follow_redirects=False, trust_env=False)
