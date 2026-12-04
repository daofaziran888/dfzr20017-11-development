"""数字档案领域服务：将文献档案转换为数字格式，关联文献档案。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.business import get_document_titles


class DigitalArchiveService(BaseModuleService):
    MODULE = "digital_archive"
    ENTITY = "数字化"
    OPERATION_TERM = "提交归档"
    ACTION_HOLD = None
    LIST_FIELDS = ["源文件", "格式转换", "分辨率", "归档日期", "选用单号", "索引编号",
                   "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["源文件", "格式转换", "分辨率"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交归档": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        source = values.get("源文件", "")
        if source and source not in get_document_titles():
            values["备注说明"] = (values.get("备注说明", "") +
                                   f"[提醒：源文件「{source}」未在已确认文献档案中找到]").strip()
        return super()._create_entry(values)