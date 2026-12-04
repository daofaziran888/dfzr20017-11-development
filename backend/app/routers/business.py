"""跨模块业务接口：提供模块间关联查询和工作流数据。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.business import (
    aggregate_annual_data,
    calculate_funding_priority,
    count_master_trainings,
    find_document_candidates,
    get_endangerment_level,
    get_inheritor_names,
    get_heritage_item_names,
    get_restoration_recommendations,
    get_training_quota,
    get_workshop_names,
    get_document_titles,
)
from app.schemas import ActionResult, CorrectIndexPayload, EligibilityPayload, EntryPayload
from app.services import service_for
from app.services.documentation import DocumentationService
from app.services.source_selection import SourceSelectionService

router = APIRouter(prefix="/api/business", tags=["跨模块业务"])


def _documentation_service() -> DocumentationService:
    service = service_for("documentation")
    assert isinstance(service, DocumentationService)
    return service


def _selection_service() -> SourceSelectionService:
    service = service_for("source_selection")
    assert isinstance(service, SourceSelectionService)
    return service


@router.get("/heritage-items")
def list_heritage_items() -> list[str]:
    """已确认的非遗项目名称列表，供传承人、技艺实录等模块引用。"""
    return get_heritage_item_names()


@router.get("/inheritors")
def list_inheritors() -> list[str]:
    """已确认的传承人姓名列表，供授徒、展演等模块引用。"""
    return get_inheritor_names()


@router.get("/workshops")
def list_workshops() -> list[str]:
    """已确认传习所名称列表。"""
    return get_workshop_names()


@router.get("/document-titles")
def list_document_titles() -> list[str]:
    """已确认文献档案标题列表。"""
    return get_document_titles()


# ---- 底本选用 ----

@router.get("/document-candidates")
def list_document_candidates(
    title: str = Query(default=""),
    doc_type: str | None = Query(default=None),
) -> list[dict]:
    """同题文献检索：命中条目按各自索引编号分列，只有已编目的可选用。"""
    return find_document_candidates(title, doc_type)


@router.post("/selection-slips", response_model=ActionResult)
def create_selection_slip(payload: EntryPayload) -> ActionResult:
    """登记底本选用单：绑定具体文献条目并留存当时的索引号快照。"""
    entry, message = _selection_service().create_slip(payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/selection-slips/{slip_no}/conversion")
def selection_slip_conversion(slip_no: str) -> dict:
    """按选用单号核实格式转换是否已启动，供未收到响应时查证。"""
    info = _selection_service().conversion_status(slip_no)
    if info is None:
        raise HTTPException(status_code=404, detail=f"底本选用单 {slip_no} 不存在")
    return info


@router.post("/documentation/{doc_id}/correct-index", response_model=ActionResult)
def correct_document_index(doc_id: int, payload: CorrectIndexPayload) -> ActionResult:
    """更正文献条目索引号；在途选用单保留原快照并留作待重新核对。"""
    entry, message = _documentation_service().correct_index(doc_id, payload.new_index)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/documentation/{doc_id}/eligibility", response_model=ActionResult)
def adjust_document_eligibility(doc_id: int, payload: EligibilityPayload) -> ActionResult:
    """调整底本使用资格；核对选用单在途引用后再生效。"""
    entry, message = _documentation_service().set_eligibility(doc_id, payload.eligibility)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/funding-priority")
def funding_priority(project: str) -> dict:
    """根据项目名称查询拨款优先级和建议金额。"""
    return calculate_funding_priority(project)


@router.get("/endanger-level")
def endanger_level(project: str) -> dict:
    """查询项目的濒危等级。"""
    level = get_endangerment_level(project)
    return {"project": project, "endanger_level": level or "未评估"}


@router.get("/training-quota")
def training_quota(master: str) -> dict:
    """查询传承人的授徒名额上限和已用名额。"""
    quota = get_training_quota(master)
    used = count_master_trainings(master)
    return {"master": master, "quota": quota, "used": used, "remaining": max(0, quota - used)}


@router.get("/restoration-recommendations")
def restoration_recommendations() -> list[dict]:
    """从田野调查中提取的修复建议列表。"""
    return get_restoration_recommendations()


@router.get("/aggregate/{year}")
def aggregate_report(year: str) -> dict:
    """聚合所有模块数据，用于生成年度报告。"""
    return aggregate_annual_data(year)