from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import PlainTextResponse

from models_schemas import (
    ApiResponse,
    BinCategory,
    BinCreate,
    BinItem,
    BinStatus,
    BinUpdate,
    CategoryStats,
    CollectorTask,
    DisposeRequest,
    IncidentLog,
    ResidentRanking,
)
from patterns_engine import (
    AutoDispatchObserver,
    CommunityAlertLogObserver,
    SmartBinManager,
    suggest_category_by_item,
)

router = APIRouter(prefix="/api", tags=["智慧社區回收桶管理"])

alert_observer = CommunityAlertLogObserver()
dispatch_observer = AutoDispatchObserver()
bin_manager = SmartBinManager(
    dispatch_observer=dispatch_observer,
    alert_observer=alert_observer,
)
bin_manager.attach_observer(alert_observer)
bin_manager.attach_observer(dispatch_observer)


@router.get("/bins", response_model=List[BinItem])
def get_all_bins(
    status_filter: Optional[BinStatus] = Query(default=None),
    category_filter: Optional[BinCategory] = Query(default=None),
    keyword: Optional[str] = Query(default=None),
):
    """1. 取得回收桶資料列表（支援類別/狀態篩選與關鍵字搜尋，並依使用率排序）"""
    return bin_manager.list_bins(
        status_filter=status_filter,
        category_filter=category_filter,
        keyword=keyword,
    )


@router.get("/bins/{bin_id}", response_model=BinItem)
def get_single_bin(bin_id: int):
    """2. 取得單筆回收桶詳細資料與完整投入歷史紀錄"""
    item = bin_manager.get_bin(bin_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="查無此回收桶")
    return item


@router.post("/bins", response_model=BinItem, status_code=status.HTTP_201_CREATED)
def add_bin(payload: BinCreate):
    """3. 新增智慧回收桶"""
    return bin_manager.create_bin(payload)


@router.put("/bins/{bin_id}", response_model=BinItem)
def modify_bin(bin_id: int, payload: BinUpdate):
    """4. 更新回收桶位置、容量上限、狀態或執行清運歸零"""
    updated = bin_manager.update_bin(bin_id, payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到要更新的回收桶")
    return updated


@router.patch("/bins/{bin_id}/dispose", response_model=ApiResponse)
def dispose_item(bin_id: int, payload: DisposeRequest):
    """5. 模擬垃圾投入分類，計算點數、偵測誤投、更新重量並觸發觀察者通知"""
    ok, message, alert_triggered, is_misclassified, suggested, pts, updated = bin_manager.dispose_waste(
        bin_id=bin_id,
        item_name=payload.item_name,
        weight_kg=payload.weight_kg,
        confidence=payload.confidence,
        resident_card=payload.resident_card,
        detected_category=payload.detected_category,
    )
    if not ok and updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=message)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)

    return ApiResponse(
        message=message,
        alert_triggered=alert_triggered,
        is_misclassified=is_misclassified,
        suggested_category=suggested,
        earned_points=pts,
        data=updated,
    )


@router.delete("/bins/{bin_id}", response_model=dict)
def remove_bin(bin_id: int):
    """6. 刪除指定回收桶"""
    deleted = bin_manager.delete_bin(bin_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到要刪除的回收桶")
    return {"message": f"已刪除編號 {bin_id} 的回收桶"}


@router.get("/classify-suggestion", response_model=dict)
def get_classification_suggestion(item_name: str = Query(..., min_length=1)):
    """輔助端點：依物品名稱提供智慧分類建議（未命中則回傳 null，不預設為一般垃圾）"""
    suggested = suggest_category_by_item(item_name)
    if suggested is None:
        return {
            "item_name": item_name,
            "suggested_category": None,
            "message": "關鍵字庫未收錄此物品，請手動選擇垃圾種類",
        }
    return {
        "item_name": item_name,
        "suggested_category": suggested.value,
        "message": f"建議投放至 {suggested.value}",
    }

@router.get("/overview", response_model=dict)
def get_overview():
    """輔助端點：取得社區回收站總覽 KPI、準確率與點數統計"""
    return bin_manager.get_summary_overview()


@router.get("/stats", response_model=List[CategoryStats])
def get_stats():
    """輔助端點：取得各垃圾類別統計、誤投次數與分類準確率"""
    return bin_manager.get_category_stats()


@router.get("/residents", response_model=List[ResidentRanking])
def get_residents():
    """輔助端點：取得住戶環保點數與投入排行榜"""
    return bin_manager.get_resident_rankings()


@router.get("/incidents", response_model=List[IncidentLog])
def get_incidents():
    """輔助端點：取得超載、維護中或誤投異常事件紀錄"""
    return bin_manager.get_incidents()


@router.get("/alerts", response_model=List[str])
def get_alerts():
    """輔助端點：查看 Observer 觸發的社區清運告警紀錄"""
    return alert_observer.alerts


@router.get("/tasks", response_model=List[CollectorTask])
def get_tasks():
    """輔助端點：查看 AutoDispatchObserver 自動產生的清運派單"""
    return dispatch_observer.tasks


@router.patch("/tasks/{task_id}/complete", response_model=CollectorTask)
def complete_collector_task(task_id: int):
    """輔助端點：標記清運派單已完成並寫入儲存檔"""
    task = bin_manager.complete_task_and_save(task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到指定的清運派單")
    return task


@router.post("/bins/batch-clear-alerts", response_model=dict)
def batch_clear_alerts():
    """輔助端點：一鍵清運所有警示或滿載回收桶"""
    return bin_manager.batch_clear_alert_bins()


@router.post("/reset-demo", response_model=dict)
def reset_demo():
    """輔助端點：重設為預設種子資料"""
    return bin_manager.reset_demo_data()


@router.get("/export", response_model=dict)
def export_report():
    """輔助端點：匯出完整系統監測與統計 JSON 報表"""
    return bin_manager.export_report_data()


@router.get("/export/csv", response_class=PlainTextResponse)
def export_csv():
    """輔助端點：匯出回收桶狀態 CSV 報表"""
    lines = ["id,code,location,category,current_kg,max_kg,remaining_kg,usage_rate,status,history_count"]
    for b in bin_manager.list_bins():
        lines.append(
            f"{b.id},{b.code},{b.location},{b.category.value},{b.current_kg},{b.max_kg},{b.remaining_kg},{b.usage_rate},{b.status.value},{len(b.history)}"
        )
    return PlainTextResponse("\n".join(lines), media_type="text/csv; charset=utf-8")