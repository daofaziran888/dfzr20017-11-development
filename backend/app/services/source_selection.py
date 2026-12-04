"""底本选用单领域服务：数字化人员在文献档案的同题资料里按索引编号和文献类型
定位真正要转换的底本，送出转换用单后由数字档案消耗。

要点：
- 选用单登记时绑定具体文献条目（documentation_id）并留存当时的索引号快照，
  档案员事后更正索引号也不会把已提交的选用记录静默归到另一件；
- 送出转换与数字档案登记在同一事务里完成，未收到响应时按原选用单核实，
  重试不会为另一个索引创建副本；
- 底本资格（编目状态、使用资格、索引号）在送出时已失效的，选用单留作待重新核对。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.services.digital_archive import DigitalArchiveService
from app.store import store


class SourceSelectionService(BaseModuleService):
    MODULE = "source_selection"
    ENTITY = "底本选用单"
    OPERATION_TERM = "送出转换"
    ACTION_HOLD = None
    LIST_FIELDS = ["文献标题", "索引编号", "文献类型", "目标格式", "分辨率",
                   "登记编号", "负责人", "备注说明"]
    REQUIRED_FIELDS = ["文献标题", "索引编号", "文献类型"]
    STATUS_ORDER = ["有效", "已消耗", "待重新核对", "已作废"]
    ACTION_RULES = {"送出转换": "已消耗", "重新核对": "有效", "作废选用单": "已作废"}
    NEGATIVE_ACTIONS = ["作废选用单"]

    # ---- 定位与登记 ----

    def locate(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """按标题+索引号+文献类型定位底本；只允许选用已编目（已确认）的条目。

        同一索引系列命中多件时，必须凭 documentation_id 指定具体条目。
        """
        title = str(values.get("文献标题") or "").strip()
        index = str(values.get("索引编号") or "").strip()
        doc_type = str(values.get("文献类型") or "").strip()
        if not title or not index or not doc_type:
            return None, "缺少必填字段：文献标题、索引编号、文献类型"
        candidates = [
            row for row in store.rows("documentation")
            if row.get("文献标题") == title
            and row.get("索引编号") == index
            and row.get("文献类型") == doc_type
        ]
        doc_id = values.get("documentation_id")
        if doc_id not in (None, ""):
            try:
                doc_id = int(doc_id)
            except (TypeError, ValueError):
                return None, "documentation_id 必须是整数"
            doc = next((row for row in candidates if row.get("id") == doc_id), None)
            if doc is None:
                return None, f"定位失败：条目{doc_id}与「{title}／{index}／{doc_type}」不符"
        elif len(candidates) > 1:
            ids = "、".join(str(row.get("id")) for row in candidates)
            return None, (f"「{title}／{index}」命中{len(candidates)}件同题底本（条目{ids}），"
                          "请在定位结果中指定具体条目")
        else:
            doc = candidates[0] if candidates else None
        if doc is None:
            return None, f"未在文献档案中找到「{title}／{index}／{doc_type}」"
        if doc.get("status") != "已确认":
            return None, f"底本「{title}／{index}」尚未编目入库，只允许选用已编目的底本"
        return doc, ""

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """通用登记入口：与专用接口同一套定位规则。"""
        with store.edit(self.MODULE):
            doc, error = self.locate(values)
            if doc is None:
                return None, [error]
            return self._append_slip(values, doc), []

    def create_slip(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        """专用登记入口：返回可读的回执信息。"""
        with store.edit(self.MODULE):
            doc, error = self.locate(values)
            if doc is None:
                return None, error
            entry = self._append_slip(values, doc)
            return entry, (f"底本选用单{entry['登记编号']}已登记，绑定文献条目#{doc['id']}"
                           f"（索引号快照{entry['索引编号']}）")

    def _append_slip(self, values: dict[str, Any], doc: dict[str, Any]) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        for field in self.LIST_FIELDS:
            entry[field] = values.get(field) or ""
        # 以文献条目当前值为准留存快照，事后更正索引号也不改这张单
        entry["文献标题"] = doc.get("文献标题", "")
        entry["索引编号"] = doc.get("索引编号", "")
        entry["文献类型"] = doc.get("文献类型", "")
        entry["登记编号"] = str(values.get("登记编号") or "").strip() or self._next_number(rows)
        entry["documentation_id"] = doc["id"]
        entry["关联归档"] = None
        entry["status"] = "有效"
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry

    @staticmethod
    def _next_number(rows: list[dict[str, Any]]) -> str:
        seq = max(
            (int(number[4:]) for row in rows
             if (number := str(row.get("登记编号", ""))).startswith("SEL-")
             and number[4:].isdigit()),
            default=0,
        )
        return f"SEL-{seq + 1:04d}"

    # ---- 送出转换（幂等） ----

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "送出转换":
            return self._dispatch(entry_id)
        return super().run_action(entry_id, action)

    def _dispatch(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """消耗有资格的选用单并登记数字档案；重复请求按原单核实，不另建副本。"""
        with store.edit(self.MODULE, "digital_archive"):
            slip = store.find(self.MODULE, entry_id)
            if slip is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if slip.get("status") == "已消耗":
                archive = self._linked_archive(slip)
                if archive is not None:
                    return slip, (f"转换已启动（数字档案#{archive['id']}），"
                                  f"本次按原选用单{slip.get('登记编号')}核实，未创建副本")
                return None, f"选用单{slip.get('登记编号')}已消耗但找不到关联数字档案，请人工核查"
            if slip.get("status") != "有效":
                return None, f"选用单当前状态为「{slip.get('status')}」，不能送出转换"
            reason = self._stale_reason(slip)
            if reason is not None:
                self._mark_recheck(slip, reason)
                return slip, f"底本资格已失效（{reason}），选用单留作待重新核对"
            archive = self._start_conversion(slip)
            return slip, (f"已消耗选用单{slip.get('登记编号')}，"
                          f"启动格式转换并登记数字档案#{archive['id']}")

    def _linked_archive(self, slip: dict[str, Any]) -> dict[str, Any] | None:
        archive_id = slip.get("关联归档")
        if archive_id:
            archive = store.find("digital_archive", int(archive_id))
            if archive is not None:
                return archive
        return next(
            (row for row in store.rows("digital_archive")
             if row.get("选用单号") == slip.get("登记编号")),
            None,
        )

    def _stale_reason(self, slip: dict[str, Any], *, include_index: bool = True) -> str | None:
        """核对选用单绑定的底本当前是否仍有资格；返回失效原因或 None。

        include_index=False 用于重新核对：索引号不一致正是待核对事项，
        由人工核对后显式对齐快照，不作为拦截原因。
        """
        doc = store.find("documentation", slip.get("documentation_id"))
        if doc is None:
            return "底本条目已不存在"
        if doc.get("status") != "已确认":
            return f"底本条目当前为{doc.get('status')}，未在编目状态"
        if doc.get("使用资格", "可用") != "可用":
            return "底本使用资格已停用"
        if include_index and doc.get("索引编号") != slip.get("索引编号"):
            return f"底本索引号已更正为{doc.get('索引编号')}"
        return None

    @staticmethod
    def _mark_recheck(slip: dict[str, Any], reason: str) -> None:
        slip["status"] = "待重新核对"
        slip["pending"] = True
        slip["备注说明"] = (str(slip.get("备注说明") or "") + f"[{reason}，待重新核对]").strip()

    def _start_conversion(self, slip: dict[str, Any]) -> dict[str, Any]:
        rows = store.rows("digital_archive")
        archive = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        for field in DigitalArchiveService.LIST_FIELDS:
            archive[field] = ""
        archive.update({
            "源文件": slip.get("文献标题", ""),
            "索引编号": slip.get("索引编号", ""),
            "选用单号": slip.get("登记编号", ""),
            "格式转换": slip.get("目标格式") or "PDF/A",
            "分辨率": slip.get("分辨率") or "600dpi",
            "归档日期": date.today().isoformat(),
            "负责人": slip.get("负责人", ""),
            "备注说明": f"由底本选用单{slip.get('登记编号')}启动格式转换",
        })
        archive["status"] = "待确认"
        archive["pending"] = True
        archive["abnormal"] = False
        rows.append(archive)
        slip["status"] = "已消耗"
        slip["pending"] = False
        slip["关联归档"] = archive["id"]
        slip["备注说明"] = (str(slip.get("备注说明") or "")
                           + f"[已启动格式转换：数字档案#{archive['id']}]").strip()
        return archive

    def conversion_status(self, number: str) -> dict[str, Any] | None:
        """按选用单号核实转换是否已启动，供未收到响应时查证。"""
        slip = next((row for row in store.rows(self.MODULE)
                     if row.get("登记编号") == number), None)
        if slip is None:
            return None
        archive = self._linked_archive(slip) if slip.get("status") == "已消耗" else None
        return {
            "登记编号": number,
            "选用单状态": slip.get("status"),
            "已启动": archive is not None,
            "数字档案ID": archive.get("id") if archive else None,
            "数字档案状态": archive.get("status") if archive else None,
        }

    # ---- 重新核对 / 作废 ----

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        slip = store.find(self.MODULE, entry_id)
        if slip is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "重新核对":
            if slip.get("status") != "待重新核对":
                return None, f"选用单当前状态为「{slip.get('status')}」，无需重新核对"
            reason = self._stale_reason(slip, include_index=False)
            if reason is not None:
                return None, f"重新核对未通过：{reason}"
            doc = store.find("documentation", slip.get("documentation_id"))
            if doc and doc.get("索引编号") != slip.get("索引编号"):
                # 人工核对后显式把快照对齐到更正后的索引号，不是静默改挂
                slip["备注说明"] = (str(slip.get("备注说明") or "")
                    + f"[重新核对：索引号快照{slip.get('索引编号')}→{doc.get('索引编号')}]").strip()
                slip["索引编号"] = doc.get("索引编号", "")
            slip["status"] = "有效"
            slip["pending"] = True
            slip["abnormal"] = False
            return slip, "选用单已重新核对，恢复有效"
        if action == "作废选用单":
            if slip.get("status") == "已消耗":
                return None, "选用单已消耗并启动转换，不能作废"
            if slip.get("status") == "已作废":
                return None, "选用单已是已作废状态"
            slip["status"] = "已作废"
            slip["pending"] = False
            slip["abnormal"] = True
            return slip, f"{self.ENTITY}已作废"
        return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
