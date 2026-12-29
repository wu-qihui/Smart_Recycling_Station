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
    return bin_manager.list_bins(
        status_filter=status_filter,
        category_filter=category_filter,
        keyword=keyword,
    )


@router.get("/bins/{bin_id}", response_model=BinItem)
def get_single_bin(bin_id: int):
    item = bin_manager.get_bin(bin_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="查無此回收桶")
    return item


@router.post("/bins", response_model=BinItem, status_code=status.HTTP_201_CREATED)
def add_bin(payload: BinCreate):
    return bin_manager.create_bin(payload)


@router.put("/bins/{bin_id}", response_model=BinItem)
def modify_bin(bin_id: int, payload: BinUpdate):
    updated = bin_manager.update_bin(bin_id, payload)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到要更新的回收桶")
    return updated


@router.patch("/bins/{bin_id}/dispose", response_model=ApiResponse)
def dispose_item(bin_id: int, payload: DisposeRequest):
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
    deleted = bin_manager.delete_bin(bin_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到要刪除的回收桶")
    return {"message": f"已刪除編號 {bin_id} 的回收桶"}


@router.get("/classify-suggestion", response_model=dict)
def get_classification_suggestion(item_name: str = Query(..., min_length=1)):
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
    return bin_manager.get_summary_overview()


@router.get("/stats", response_model=List[CategoryStats])
def get_stats():
    return bin_manager.get_category_stats()


@router.get("/residents", response_model=List[ResidentRanking])
def get_residents():
    return bin_manager.get_resident_rankings()


@router.get("/incidents", response_model=List[IncidentLog])
def get_incidents():
    return bin_manager.get_incidents()


@router.get("/alerts", response_model=List[str])
def get_alerts():
    return alert_observer.alerts


@router.get("/tasks", response_model=List[CollectorTask])
def get_tasks():
    return dispatch_observer.tasks


@router.patch("/tasks/{task_id}/complete", response_model=CollectorTask)
def complete_collector_task(task_id: int):
    task = bin_manager.complete_task_and_save(task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="找不到指定的清運派單")
    return task


@router.post("/bins/batch-clear-alerts", response_model=dict)
def batch_clear_alerts():
    return bin_manager.batch_clear_alert_bins()


@router.post("/reset-data", response_model=dict)
def reset_data_only():
    return bin_manager.reset_statistics_only()


@router.post("/reset-demo", response_model=dict)
def reset_demo():
    return bin_manager.reset_demo_data()


@router.get("/export", response_model=dict)
def export_report():
    return bin_manager.export_report_data()


@router.get("/export/csv", response_class=PlainTextResponse)
def export_csv():
    lines = ["id,code,location,category,current_kg,max_kg,remaining_kg,usage_rate,status,history_count"]
    for b in bin_manager.list_bins():
        lines.append(
            f"{b.id},{b.code},{b.location},{b.category.value},{b.current_kg},{b.max_kg},{b.remaining_kg},{b.usage_rate},{b.status.value},{len(b.history)}"
        )
    return PlainTextResponse("\n".join(lines), media_type="text/csv; charset=utf-8")