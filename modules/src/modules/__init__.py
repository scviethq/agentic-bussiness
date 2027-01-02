"""Code của các tool đã khai trong schemas/module. Tool đã khai mà chưa có ở đây thì cổng tool báo là chưa làm."""

from . import accounting, crm, inventory, manufacturing, sales
from .base import NoWrite, Read, ReadTool, ToolRefused, WriteTool

TOOLS: dict[str, ReadTool | WriteTool] = {**sales.TOOLS, **inventory.TOOLS, **accounting.TOOLS, **crm.TOOLS, **manufacturing.TOOLS}

#: Tool cần biết giờ làm việc của doanh nghiệp. Cổng tool tự điền vào args["working_time"], người gọi không đưa được.
KEEPS_HOURS = manufacturing.KEEPS_HOURS

__all__ = ["KEEPS_HOURS", "TOOLS", "NoWrite", "Read", "ReadTool", "ToolRefused", "WriteTool"]
