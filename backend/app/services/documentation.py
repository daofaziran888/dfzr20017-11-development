"""文献档案领域服务：编目入库非遗相关文献，为数字化和修复提供基础。

档案员可更正索引号、调整底本使用资格；两类操作都要核对底本选用单
产生的在途引用，受影响的在途选用单留作待重新核对，而不是静默改挂。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

ELIGIBILITY_VALUES = ("可用", "停用")


class DocumentationService(BaseModuleService):
    MODULE = "documentation"
    ENTITY = "文献条目"
    OPERATION_TERM = "编目入库"
    ACTION_HOLD = None
    LIST_FIELDS = ["文献标题", "文献类型", "索引编号", "入库日期", "使用资格",
                   "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["文献标题", "文献类型", "索引编号"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"编目入库": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        values = dict(values)
        if not str(values.get("使用资格") or "").strip():
            values["使用资格"] = "可用"
        return super()._create_entry(values)

    def correct_index(self, entry_id: int, new_index: str) -> tuple[dict[str, Any] | None, str]:
        """更正索引号：已提交的选用单保留原快照与条目绑定，在途的留作待重新核对。"""
        new_index = (new_index or "").strip()
        if not new_index:
            return None, "新索引编号不能为空"
        with store.edit(self.MODULE, "source_selection"):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            old_index = entry.get("索引编号", "")
            if old_index == new_index:
                return entry, f"索引编号已为{new_index}，无需更正"
            entry["索引编号"] = new_index
            entry["备注说明"] = (str(entry.get("备注说明") or "")
                                 + f"[索引更正：{old_index}→{new_index}]").strip()
            affected = self._recheck_inflight(entry_id,
                                              f"底本索引号已由{old_index}更正为{new_index}")
            return entry, f"索引编号已更正为{new_index}，{affected}张在途选用单留作待重新核对"

    def set_eligibility(self, entry_id: int, eligibility: str) -> tuple[dict[str, Any] | None, str]:
        """调整底本使用资格：核对选用单在途引用，停用时在途单留作待重新核对。"""
        eligibility = (eligibility or "").strip()
        if eligibility not in ELIGIBILITY_VALUES:
            return None, f"使用资格只能调整为「{'」或「'.join(ELIGIBILITY_VALUES)}」"
        with store.edit(self.MODULE, "source_selection"):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            old = entry.get("使用资格", "可用")
            if old == eligibility:
                return entry, f"使用资格已为「{eligibility}」，无需调整"
            entry["使用资格"] = eligibility
            entry["备注说明"] = (str(entry.get("备注说明") or "")
                                 + f"[使用资格调整：{old}→{eligibility}]").strip()
            if eligibility == "停用":
                affected = self._recheck_inflight(entry_id, "底本使用资格已停用")
                return entry, f"使用资格已停用，{affected}张在途选用单留作待重新核对"
            inflight = self._inflight_slips(entry_id)
            recheck = sum(1 for slip in store.rows("source_selection")
                          if slip.get("documentation_id") == entry_id
                          and slip.get("status") == "待重新核对")
            return entry, (f"使用资格已恢复可用；在途选用单{len(inflight)}张、"
                           f"待重新核对{recheck}张（需逐张重新核对后生效）")

    @staticmethod
    def _inflight_slips(entry_id: int) -> list[dict[str, Any]]:
        """该条目被底本选用单引用的在途（有效）记录。"""
        return [slip for slip in store.rows("source_selection")
                if slip.get("documentation_id") == entry_id and slip.get("status") == "有效"]

    def _recheck_inflight(self, entry_id: int, reason: str) -> int:
        """把该条目的在途选用单留作待重新核对；选用单仍绑定原条目、保留原快照。"""
        affected = 0
        for slip in self._inflight_slips(entry_id):
            slip["status"] = "待重新核对"
            slip["pending"] = True
            slip["备注说明"] = (str(slip.get("备注说明") or "")
                               + f"[{reason}，待重新核对]").strip()
            affected += 1
        return affected
