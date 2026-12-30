"""Code của các tool đã khai trong schemas/module. Tool đã khai mà chưa có ở đây thì cổng tool báo là chưa làm."""

from . import accounting, crm, inventory, manufacturing, sales
from .base import NoWrite, Read, ReadTool, ToolRefused, WriteTool

TOOLS: dict[str, ReadTool | WriteTool] = {**sales.TOOLS, **inventory.TOOLS, **accounting.TOOLS, **crm.TOOLS, **manufacturing.TOOLS}

__all__ = ["TOOLS", "NoWrite", "Read", "ReadTool", "ToolRefused", "WriteTool"]
