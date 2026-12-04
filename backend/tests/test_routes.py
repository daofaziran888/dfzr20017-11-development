"""API路由集成测试：验证所有HTTP接口正常工作。"""
from __future__ import annotations

import pytest


@pytest.fixture
def client(reset_store):
    """创建测试客户端（在store初始化之后）。"""
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient
    return TestClient(fastapi_app)


def test_health_check(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True


def test_overview(client):
    response = client.get("/api/overview")
    assert response.status_code == 200
    data = response.json()
    assert "cards" in data
    assert "modules" in data


def test_create_and_list(client):
    response = client.post("/api/heritage_item", json={
        "values": {"项目名称": "苏绣", "所属类别": "传统美术", "申报地区": "江苏省"}
    })
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True

    response = client.get("/api/heritage_item")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] > 0


def test_create_missing_fields(client):
    response = client.post("/api/heritage_item", json={
        "values": {"项目名称": "测试"}
    })
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False


def test_run_action(client):
    response = client.post("/api/heritage_item", json={
        "values": {"项目名称": "苏绣", "所属类别": "传统美术", "申报地区": "江苏省"}
    })
    eid = response.json()["entry"]["id"]

    response = client.post(f"/api/heritage_item/{eid}/actions", json={"action": "提交确认"})
    assert response.status_code == 200
    assert response.json()["ok"] is True

    response = client.post(f"/api/heritage_item/{eid}/actions", json={"action": "录入项目"})
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_invalid_module(client):
    response = client.get("/api/nonexistent")
    assert response.status_code == 404


def test_export_csv(client):
    response = client.get("/api/heritage_item/export")
    assert response.status_code == 200
    assert "text/csv" in response.headers.get("content-type", "")


def test_get_entry(client):
    response = client.post("/api/heritage_item", json={
        "values": {"项目名称": "苏绣", "所属类别": "传统美术", "申报地区": "江苏省"}
    })
    eid = response.json()["entry"]["id"]

    response = client.get(f"/api/heritage_item/{eid}")
    assert response.status_code == 200
    assert response.json()["项目名称"] == "苏绣"


# ---- 跨模块API测试 ----

def test_business_heritage_items(client):
    h_resp = client.post("/api/heritage_item", json={
        "values": {"项目名称": "剪纸", "所属类别": "传统美术", "申报地区": "河北省"}
    })
    eid = h_resp.json()["entry"]["id"]
    client.post(f"/api/heritage_item/{eid}/actions", json={"action": "录入项目"})

    response = client.get("/api/business/heritage-items")
    assert response.status_code == 200
    items = response.json()
    assert "剪纸" in items


def test_business_training_quota(client):
    h_resp = client.post("/api/heritage_item", json={
        "values": {"项目名称": "苏绣", "所属类别": "传统美术", "申报地区": "江苏省"}
    })
    eid = h_resp.json()["entry"]["id"]
    client.post(f"/api/heritage_item/{eid}/actions", json={"action": "录入项目"})

    i_resp = client.post("/api/inheritor", json={
        "values": {"姓名": "李秀兰", "代表技艺": "苏绣", "传承谱系": "第四代", "认定级别": "县级"}
    })
    iid = i_resp.json()["entry"]["id"]
    client.post(f"/api/inheritor/{iid}/actions", json={"action": "认定传承人"})

    response = client.get("/api/business/training-quota?master=李秀兰")
    assert response.status_code == 200
    data = response.json()
    assert data["quota"] == 2


def test_business_funding_priority(client):
    h_resp = client.post("/api/heritage_item", json={
        "values": {"项目名称": "皮影戏", "所属类别": "传统戏剧", "申报地区": "陕西省"}
    })
    eid = h_resp.json()["entry"]["id"]
    client.post(f"/api/heritage_item/{eid}/actions", json={"action": "录入项目"})

    e_resp = client.post("/api/endangerment", json={
        "values": {"评估项目": "皮影戏", "濒危等级": "严重濒危", "评估依据": "仅存2人", "评估日期": "2026-01-01"}
    })
    eid2 = e_resp.json()["entry"]["id"]
    client.post(f"/api/endangerment/{eid2}/actions", json={"action": "评定等级"})

    response = client.get("/api/business/funding-priority?project=皮影戏")
    assert response.status_code == 200
    data = response.json()
    assert data["priority"] == "高"
    assert data["recommended_funding"] == 500000


def test_business_aggregate(client):
    response = client.get("/api/business/aggregate/2026")
    assert response.status_code == 200
    data = response.json()
    assert data["report_year"] == "2026"
    assert "module_summary" in data


def test_funding_with_endangerment_flow(client):
    """完整工作流：非遗项目 -> 濒危评估 -> 专项经费"""
    h_resp = client.post("/api/heritage_item", json={
        "values": {"项目名称": "皮影戏", "所属类别": "传统戏剧", "申报地区": "陕西省"}
    })
    eid = h_resp.json()["entry"]["id"]
    client.post(f"/api/heritage_item/{eid}/actions", json={"action": "录入项目"})

    e_resp = client.post("/api/endangerment", json={
        "values": {"评估项目": "皮影戏", "濒危等级": "严重濒危", "评估依据": "仅存2人", "评估日期": "2026-01-01"}
    })
    eeid = e_resp.json()["entry"]["id"]
    client.post(f"/api/endangerment/{eeid}/actions", json={"action": "评定等级"})

    resp = client.post("/api/funding", json={
        "values": {"拨款项目": "皮影戏", "拨付金额": 200000, "用途说明": "抢救性保护", "拨付日期": "2026-02-01"}
    })
    assert resp.json()["ok"] is True
    entry = resp.json()["entry"]
    assert "低于建议" in entry.get("备注说明", "")


def test_heritage_skill_training_flow(client):
    """完整工作流：非遗项目 -> 传承人 -> 技艺实录 -> 授徒"""
    h_resp = client.post("/api/heritage_item", json={
        "values": {"项目名称": "苏绣", "所属类别": "传统美术", "申报地区": "江苏省"}
    })
    hid = h_resp.json()["entry"]["id"]
    client.post(f"/api/heritage_item/{hid}/actions", json={"action": "录入项目"})

    i_resp = client.post("/api/inheritor", json={
        "values": {"姓名": "李秀兰", "代表技艺": "苏绣", "传承谱系": "第四代", "认定级别": "省级"}
    })
    iid = i_resp.json()["entry"]["id"]
    client.post(f"/api/inheritor/{iid}/actions", json={"action": "认定传承人"})

    s_resp = client.post("/api/skill_record", json={
        "values": {"关联项目": "苏绣", "记录日期": "2026-01-15", "记录形式": "视频录像", "存储位置": "/videos/suxiu.mp4"}
    })
    assert s_resp.json()["ok"] is True

    t_resp = client.post("/api/training", json={
        "values": {"师傅姓名": "李秀兰", "徒弟姓名": "学徒A", "传授技艺": "苏绣", "学习周期": "3年"}
    })
    assert t_resp.json()["ok"] is True


# ---- 底本选用单 API ----

def _catalog_doc(client, title="苏绣技法大全", index="DOCU-0001", doc_type="专著"):
    resp = client.post("/api/documentation", json={
        "values": {"文献标题": title, "文献类型": doc_type, "索引编号": index, "入库日期": "2026-01-01"}
    })
    doc_id = resp.json()["entry"]["id"]
    client.post(f"/api/documentation/{doc_id}/actions", json={"action": "编目入库"})
    return doc_id


def test_document_candidates_api(client):
    _catalog_doc(client, index="DOCU-0002")
    _catalog_doc(client, index="DOCU-0001", doc_type="抄本")

    response = client.get("/api/business/document-candidates?title=苏绣技法大全")
    assert response.status_code == 200
    candidates = response.json()
    assert [c["索引编号"] for c in candidates] == ["DOCU-0001", "DOCU-0002"]
    assert all(c["可选用"] for c in candidates)


def test_selection_slip_full_flow_api(client):
    doc_id = _catalog_doc(client)

    # 登记选用单
    resp = client.post("/api/business/selection-slips", json={
        "values": {"文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
                   "documentation_id": doc_id, "目标格式": "PDF/A", "分辨率": "600dpi"}
    })
    assert resp.json()["ok"] is True
    slip = resp.json()["entry"]
    assert slip["documentation_id"] == doc_id

    # 未收到响应时先核实：尚未启动
    status = client.get(f"/api/business/selection-slips/{slip['登记编号']}/conversion").json()
    assert status["已启动"] is False

    # 送出转换并重复请求，不创建副本
    resp = client.post(f"/api/source_selection/{slip['id']}/actions", json={"action": "送出转换"})
    assert resp.json()["ok"] is True
    resp = client.post(f"/api/source_selection/{slip['id']}/actions", json={"action": "送出转换"})
    assert resp.json()["ok"] is True
    assert "未创建副本" in resp.json()["message"]

    status = client.get(f"/api/business/selection-slips/{slip['登记编号']}/conversion").json()
    assert status["已启动"] is True
    archives = client.get("/api/digital_archive", params={"选用单号": slip["登记编号"]}).json()
    assert archives["total"] == 1


def test_correct_index_and_eligibility_api(client):
    doc_id = _catalog_doc(client)
    client.post("/api/business/selection-slips", json={
        "values": {"文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
                   "documentation_id": doc_id}
    })

    resp = client.post(f"/api/business/documentation/{doc_id}/correct-index",
                       json={"new_index": "DOCU-0007"})
    assert resp.json()["ok"] is True
    assert "1张在途选用单" in resp.json()["message"]

    resp = client.post(f"/api/business/documentation/{doc_id}/eligibility",
                       json={"eligibility": "停用"})
    assert resp.json()["ok"] is True

    resp = client.post(f"/api/business/documentation/{doc_id}/eligibility",
                       json={"eligibility": "借用中"})
    assert resp.json()["ok"] is False


def test_selection_slip_rejects_uncataloged_api(client):
    resp = client.post("/api/documentation", json={
        "values": {"文献标题": "苏绣技法大全", "文献类型": "专著", "索引编号": "DOCU-0001"}
    })
    doc_id = resp.json()["entry"]["id"]  # 草稿，未编目
    resp = client.post("/api/business/selection-slips", json={
        "values": {"文献标题": "苏绣技法大全", "索引编号": "DOCU-0001", "文献类型": "专著",
                   "documentation_id": doc_id}
    })
    assert resp.json()["ok"] is False
    assert "已编目" in resp.json()["message"]