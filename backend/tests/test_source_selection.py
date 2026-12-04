"""底本选用单：同题定位、快照追溯、资格联动与幂等送出转换。"""
from __future__ import annotations

import pytest


def _cataloged_doc(doc_svc, title="苏绣技法大全", index="DOCU-0001", doc_type="专著",
                   eligibility="可用"):
    entry, _ = doc_svc.create_entry({
        "文献标题": title, "文献类型": doc_type, "索引编号": index,
        "入库日期": "2026-01-01", "使用资格": eligibility,
    })
    doc_svc.run_action(entry["id"], "编目入库")
    return entry["id"]


@pytest.fixture
def doc_svc():
    from app.services.documentation import DocumentationService
    return DocumentationService()


@pytest.fixture
def slip_svc():
    from app.services.source_selection import SourceSelectionService
    return SourceSelectionService()


# ---- 同题文献检索 ----

def test_candidates_listed_by_index(doc_svc):
    from app.business import find_document_candidates
    _cataloged_doc(doc_svc, index="DOCU-0002", doc_type="专著")
    _cataloged_doc(doc_svc, index="DOCU-0001", doc_type="抄本")
    doc_svc.create_entry({"文献标题": "苏绣技法大全", "文献类型": "专著",
                          "索引编号": "DOCU-0003"})  # 未编目

    candidates = find_document_candidates("苏绣技法大全")
    assert [c["索引编号"] for c in candidates] == ["DOCU-0001", "DOCU-0002", "DOCU-0003"]
    # 每件各按自己的索引编号分列
    assert len({c["id"] for c in candidates}) == 3
    assert all(c["可选用"] for c in candidates[:2])
    assert not candidates[2]["可选用"]  # 未编目不可选用


def test_candidates_filter_by_type(doc_svc):
    from app.business import find_document_candidates
    _cataloged_doc(doc_svc, index="DOCU-0001", doc_type="专著")
    _cataloged_doc(doc_svc, index="DOCU-0002", doc_type="抄本")

    candidates = find_document_candidates("苏绣技法大全", "抄本")
    assert len(candidates) == 1
    assert candidates[0]["文献类型"] == "抄本"


# ---- 选用单登记 ----

def test_create_slip_binds_document_and_snapshots_index(doc_svc, slip_svc):
    doc_id = _cataloged_doc(doc_svc)
    slip, message = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
        "目标格式": "PDF/A", "分辨率": "600dpi", "负责人": "小王",
    })
    assert slip is not None, message
    assert slip["status"] == "有效"
    assert slip["documentation_id"] == doc_id
    assert slip["索引编号"] == "DOCU-0001"  # 登记当时的索引号快照
    assert slip["登记编号"].startswith("SEL-")


def test_create_slip_rejects_uncataloged(doc_svc, slip_svc):
    doc_svc.create_entry({"文献标题": "苏绣技法大全", "文献类型": "专著",
                          "索引编号": "DOCU-0001"})  # 草稿，未编目
    slip, message = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    assert slip is None
    assert "只允许选用已编目的底本" in message


def test_create_slip_ambiguous_requires_documentation_id(doc_svc, slip_svc):
    # 同一索引系列两件可检索底本（索引号撞车）
    first = _cataloged_doc(doc_svc, index="DOCU-0001")
    second = _cataloged_doc(doc_svc, index="DOCU-0001")

    slip, message = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    assert slip is None
    assert "指定具体条目" in message

    slip, message = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
        "documentation_id": second,
    })
    assert slip is not None, message
    assert slip["documentation_id"] == second
    assert slip["documentation_id"] != first


# ---- 索引更正与资格调整 ----

def test_correct_index_keeps_slip_binding(doc_svc, slip_svc):
    doc_id = _cataloged_doc(doc_svc, index="DOCU-0001")
    other_id = _cataloged_doc(doc_svc, title="苏绣针法图谱", index="DOCU-0009")
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })

    doc, message = doc_svc.correct_index(doc_id, "DOCU-0009")
    assert doc is not None
    assert "1张在途选用单" in message

    slip = slip_svc.get_entry(slip["id"])
    # 选用记录仍追到当时选择的文献与索引，不静默归到另一件
    assert slip["documentation_id"] == doc_id
    assert slip["documentation_id"] != other_id
    assert slip["索引编号"] == "DOCU-0001"
    assert slip["status"] == "待重新核对"


def test_set_eligibility_checks_inflight(doc_svc, slip_svc):
    doc_id = _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })

    doc, message = doc_svc.set_eligibility(doc_id, "停用")
    assert doc is not None
    assert "1张在途选用单" in message
    assert slip_svc.get_entry(slip["id"])["status"] == "待重新核对"

    # 恢复可用不自动恢复选用单，需逐张重新核对
    doc, message = doc_svc.set_eligibility(doc_id, "可用")
    assert "待重新核对1张" in message
    assert slip_svc.get_entry(slip["id"])["status"] == "待重新核对"

    slip, message = slip_svc.run_action(slip["id"], "重新核对")
    assert slip is not None, message
    assert slip["status"] == "有效"


def test_set_eligibility_rejects_unknown_value(doc_svc):
    doc_id = _cataloged_doc(doc_svc)
    doc, message = doc_svc.set_eligibility(doc_id, "借用中")
    assert doc is None
    assert "可用" in message and "停用" in message


# ---- 送出转换：消耗与幂等 ----

def test_dispatch_consumes_slip_and_starts_archive(doc_svc, slip_svc):
    _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
        "目标格式": "TIFF", "分辨率": "1200dpi",
    })

    slip, message = slip_svc.run_action(slip["id"], "送出转换")
    assert slip is not None, message
    assert slip["status"] == "已消耗"

    from app.services.digital_archive import DigitalArchiveService
    archives = [r for r in DigitalArchiveService().list_entries(size=100)[0]
                if r.get("选用单号") == slip["登记编号"]]
    assert len(archives) == 1
    archive = archives[0]
    assert archive["源文件"] == "苏绣技法大全"
    assert archive["索引编号"] == "DOCU-0001"
    assert archive["格式转换"] == "TIFF"
    assert archive["status"] == "待确认"
    assert slip["关联归档"] == archive["id"]


def test_dispatch_retry_creates_no_duplicate(doc_svc, slip_svc):
    _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    slip_svc.run_action(slip["id"], "送出转换")

    # 未收到响应，用原选用单重试
    again, message = slip_svc.run_action(slip["id"], "送出转换")
    assert again is not None
    assert "未创建副本" in message

    from app.store import store
    archives = [r for r in store.rows("digital_archive")
                if r.get("选用单号") == slip["登记编号"]]
    assert len(archives) == 1  # 没有为另一个索引创建副本

    status = slip_svc.conversion_status(slip["登记编号"])
    assert status["已启动"] is True
    assert status["数字档案ID"] == archives[0]["id"]


def test_dispatch_with_lapsed_eligibility_goes_recheck(doc_svc, slip_svc):
    doc_id = _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    # 档案员在送出前停用了资格（在途单已被留作待重新核对）
    doc_svc.set_eligibility(doc_id, "停用")

    result, message = slip_svc.run_action(slip["id"], "送出转换")
    assert result is None
    assert "待重新核对" in message

    from app.store import store
    assert not [r for r in store.rows("digital_archive")
                if r.get("选用单号") == slip["登记编号"]]


def test_dispatch_rechecks_staleness_at_send_time(doc_svc, slip_svc):
    """资格在送出瞬间才失效（绕过在途核对）的，送出时仍被拦下留作待重新核对。"""
    doc_id = _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    from app.store import store
    with store.edit("documentation"):
        store.find("documentation", doc_id)["使用资格"] = "停用"

    result, message = slip_svc.run_action(slip["id"], "送出转换")
    assert result is not None
    assert "资格已失效" in message
    assert result["status"] == "待重新核对"
    assert not [r for r in store.rows("digital_archive")
                if r.get("选用单号") == slip["登记编号"]]


def test_recheck_after_index_correction_refreshes_snapshot(doc_svc, slip_svc):
    doc_id = _cataloged_doc(doc_svc, index="DOCU-0001")
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    doc_svc.correct_index(doc_id, "DOCU-0007")

    slip, message = slip_svc.run_action(slip["id"], "重新核对")
    assert slip is not None, message
    assert slip["status"] == "有效"
    assert slip["索引编号"] == "DOCU-0007"  # 人工核对后显式对齐
    assert slip["documentation_id"] == doc_id  # 仍绑定原条目

    # 核对通过后即可正常送出转换
    slip, message = slip_svc.run_action(slip["id"], "送出转换")
    assert slip["status"] == "已消耗"


def test_void_consumed_slip_rejected(doc_svc, slip_svc):
    _cataloged_doc(doc_svc)
    slip, _ = slip_svc.create_slip({
        "文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
    })
    slip_svc.run_action(slip["id"], "送出转换")
    result, message = slip_svc.run_action(slip["id"], "作废选用单")
    assert result is None
    assert "不能作废" in message
