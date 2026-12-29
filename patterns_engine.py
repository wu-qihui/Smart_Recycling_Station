from abc import ABC, abstractmethod
from datetime import datetime
import json
from pathlib import Path
from typing import Dict, List, Optional

from models_schemas import (
    BinCategory,
    BinCreate,
    BinItem,
    BinStatus,
    BinUpdate,
    CategoryStats,
    CollectorTask,
    DisposalRecord,
    IncidentLog,
    ResidentRanking,
    calc_eco_points,
    calc_remaining_kg,
    calc_usage_rate,
    filter_bins_by_category,
    filter_bins_by_status,
    search_bins_by_keyword,
    sort_bins_by_usage,
    sum_total_weight,
)


def suggest_category_by_item(item_name: str) -> Optional[BinCategory]:
    name = item_name.lower()
    if any(k in name for k in ["電池", "燈泡", "藥", "噴霧", "鋰", "hazardous"]):
        return BinCategory.HAZARDOUS
    if any(k in name for k in ["廚餘", "果皮", "菜渣", "剩飯", "骨頭", "food"]):
        return BinCategory.FOOD_WASTE
    if any(
        k in name
        for k in [
            "寶特瓶", "鋁罐", "鐵罐", "紙箱", "紙盒", "紙類", "紙杯", "飲料杯",
            "便當盒", "紙餐盒", "利樂包", "紙碗", "塑膠", "玻璃", "recycle",
        ]
    ):
        return BinCategory.RECYCLABLE
    if any(k in name for k in ["衛生紙", "菸蒂", "塑膠袋", "一般", "general"]):
        return BinCategory.GENERAL
    return None


class CapacityStrategy(ABC):
    @abstractmethod
    def evaluate(self, current_kg: float, max_kg: float) -> BinStatus:
        pass


class StandardBinStrategy(CapacityStrategy):
    def evaluate(self, current_kg: float, max_kg: float) -> BinStatus:
        rate = calc_usage_rate(current_kg, max_kg)
        if rate >= 100.0:
            return BinStatus.FULL
        if rate >= 80.0:
            return BinStatus.WARNING
        return BinStatus.NORMAL


class FoodWasteBinStrategy(CapacityStrategy):
    def evaluate(self, current_kg: float, max_kg: float) -> BinStatus:
        rate = calc_usage_rate(current_kg, max_kg)
        if rate >= 90.0:
            return BinStatus.FULL
        if rate >= 70.0:
            return BinStatus.WARNING
        return BinStatus.NORMAL


class HazardousBinStrategy(CapacityStrategy):
    def evaluate(self, current_kg: float, max_kg: float) -> BinStatus:
        rate = calc_usage_rate(current_kg, max_kg)
        if rate >= 80.0:
            return BinStatus.FULL
        if rate >= 60.0:
            return BinStatus.WARNING
        return BinStatus.NORMAL


class CapacityStrategyFactory:
    _strategy_map: Dict[BinCategory, type] = {
        BinCategory.RECYCLABLE: StandardBinStrategy,
        BinCategory.GENERAL: StandardBinStrategy,
        BinCategory.FOOD_WASTE: FoodWasteBinStrategy,
        BinCategory.HAZARDOUS: HazardousBinStrategy,
    }

    @classmethod
    def create_strategy(cls, category: BinCategory) -> CapacityStrategy:
        strategy_cls = cls._strategy_map.get(category, StandardBinStrategy)
        return strategy_cls()


class BinObserver(ABC):
    @abstractmethod
    def on_capacity_alert(self, bin_item: BinItem, alert_message: str) -> None:
        pass


class CommunityAlertLogObserver(BinObserver):
    def __init__(self, alerts: Optional[List[str]] = None) -> None:
        self.alerts: List[str] = alerts if alerts is not None else []

    def on_capacity_alert(self, bin_item: BinItem, alert_message: str) -> None:
        log_line = (
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
            f"{bin_item.code} ({bin_item.location}, {bin_item.category.value}) -> {alert_message}"
        )
        self.alerts.append(log_line)


class AutoDispatchObserver(BinObserver):
    def __init__(self, tasks: Optional[List[CollectorTask]] = None, next_task_id: int = 1) -> None:
        self.tasks: List[CollectorTask] = tasks if tasks is not None else []
        self._next_task_id: int = next_task_id

    def on_capacity_alert(self, bin_item: BinItem, alert_message: str) -> None:
        has_pending = any(
            t.bin_id == bin_item.id and t.status == "pending" for t in self.tasks
        )
        if has_pending:
            return
        task = CollectorTask(
            task_id=self._next_task_id,
            bin_id=bin_item.id,
            bin_code=bin_item.code,
            location=bin_item.location,
            category=bin_item.category,
            reason=alert_message,
            status="pending",
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            completed_at=None,
        )
        self._next_task_id += 1
        self.tasks.append(task)

    def complete_task(self, task_id: int) -> Optional[CollectorTask]:
        for t in self.tasks:
            if t.task_id == task_id:
                t.status = "completed"
                t.completed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                return t
        return None


class SmartBinManager:
    def __init__(
        self,
        dispatch_observer: Optional[AutoDispatchObserver] = None,
        alert_observer: Optional[CommunityAlertLogObserver] = None,
        storage_path: Optional[Path] = None,
    ) -> None:
        self._bins: Dict[int, BinItem] = {}
        self._incidents: List[IncidentLog] = []
        self._next_bin_id: int = 1
        self._next_record_id: int = 1
        self._next_incident_id: int = 1
        self._observers: List[BinObserver] = []
        self.dispatch_observer = dispatch_observer
        self.alert_observer = alert_observer
        self.storage_path = storage_path or (Path(__file__).resolve().parent / "data" / "community_bins_data.json")
        self._load_or_seed()

    def attach_observer(self, observer: BinObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def _notify_observers(self, bin_item: BinItem, message: str) -> None:
        for obs in self._observers:
            obs.on_capacity_alert(bin_item, message)
        self._save_to_disk()

    def _record_incident(self, bin_id: Optional[int], bin_code: str, inc_type: str, detail: str) -> None:
        self._incidents.insert(
            0,
            IncidentLog(
                incident_id=self._next_incident_id,
                bin_id=bin_id,
                bin_code=bin_code,
                incident_type=inc_type,
                detail=detail,
                created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        self._next_incident_id += 1
        self._save_to_disk()

    def _save_to_disk(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "next_bin_id": self._next_bin_id,
            "next_record_id": self._next_record_id,
            "next_incident_id": self._next_incident_id,
            "next_task_id": self.dispatch_observer._next_task_id if self.dispatch_observer else 1,
            "bins": [b.model_dump() for b in self._bins.values()],
            "incidents": [i.model_dump() for i in self._incidents],
            "tasks": [t.model_dump() for t in self.dispatch_observer.tasks] if self.dispatch_observer else [],
            "alerts": self.alert_observer.alerts if self.alert_observer else [],
        }
        with open(self.storage_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def _load_or_seed(self) -> None:
        if self.storage_path.exists():
            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self._next_bin_id = raw.get("next_bin_id", 1)
                self._next_record_id = raw.get("next_record_id", 1)
                self._next_incident_id = raw.get("next_incident_id", 1)
                self._incidents = [IncidentLog(**i) for i in raw.get("incidents", [])]
                for b_dict in raw.get("bins", []):
                    item = BinItem(**b_dict)
                    self._bins[item.id] = item
                if self.dispatch_observer is not None:
                    self.dispatch_observer.tasks = [CollectorTask(**t) for t in raw.get("tasks", [])]
                    self.dispatch_observer._next_task_id = raw.get("next_task_id", len(self.dispatch_observer.tasks) + 1)
                if self.alert_observer is not None:
                    self.alert_observer.alerts = list(raw.get("alerts", []))
                if self._bins:
                    return
            except Exception:
                pass

        self._seed_sample_data()
        self._save_to_disk()

    def reset_statistics_only(self) -> dict:
        for b in self._bins.values():
            b.current_kg = 0.0
            b.usage_rate = calc_usage_rate(0.0, b.max_kg)
            b.remaining_kg = calc_remaining_kg(0.0, b.max_kg)
            b.history.clear()
            if b.status != BinStatus.MAINTENANCE:
                strategy = CapacityStrategyFactory.create_strategy(b.category)
                b.status = strategy.evaluate(b.current_kg, b.max_kg)

        self._incidents.clear()
        self._next_record_id = 1
        self._next_incident_id = 1

        if self.dispatch_observer is not None:
            self.dispatch_observer.tasks.clear()
            self.dispatch_observer._next_task_id = 1
        if self.alert_observer is not None:
            self.alert_observer.alerts.clear()

        self._save_to_disk()
        return {"message": "已重設所有重量、紀錄、派單與異常數據（保留現有回收桶）"}

    def reset_demo_data(self) -> dict:
        self._bins.clear()
        self._incidents.clear()
        self._next_bin_id = 1
        self._next_record_id = 1
        self._next_incident_id = 1
        if self.dispatch_observer is not None:
            self.dispatch_observer.tasks.clear()
            self.dispatch_observer._next_task_id = 1
        if self.alert_observer is not None:
            self.alert_observer.alerts.clear()
        self._seed_sample_data()
        self._save_to_disk()
        return {"message": "已恢復預設種子資料並清空測試紀錄"}

    def _seed_sample_data(self) -> None:
        samples = [
            BinCreate(code="BIN-11-REC1", location="第11棟一樓回收站", category=BinCategory.RECYCLABLE, max_kg=20.0),
            BinCreate(code="BIN-11-GEN1", location="第11棟地下室梯廳", category=BinCategory.GENERAL, max_kg=30.0),
            BinCreate(code="BIN-11-FOOD1", location="第11棟廚餘回收區", category=BinCategory.FOOD_WASTE, max_kg=15.0),
            BinCreate(code="BIN-11-HAZ1", location="第11棟管理室旁", category=BinCategory.HAZARDOUS, max_kg=10.0),
        ]
        for item in samples:
            self.create_bin(item, persist=False)

    def list_bins(
        self,
        status_filter: Optional[BinStatus] = None,
        category_filter: Optional[BinCategory] = None,
        keyword: Optional[str] = None,
    ) -> List[BinItem]:
        bins_list = list(self._bins.values())
        if status_filter is not None:
            bins_list = filter_bins_by_status(bins_list, status_filter)
        if category_filter is not None:
            bins_list = filter_bins_by_category(bins_list, category_filter)
        if keyword and keyword.strip():
            bins_list = search_bins_by_keyword(bins_list, keyword.strip())
        return sort_bins_by_usage(bins_list)

    def get_bin(self, bin_id: int) -> Optional[BinItem]:
        return self._bins.get(bin_id)

    def create_bin(self, payload: BinCreate, persist: bool = True) -> BinItem:
        rate = calc_usage_rate(0.0, payload.max_kg)
        rem = calc_remaining_kg(0.0, payload.max_kg)
        new_bin = BinItem(
            id=self._next_bin_id,
            code=payload.code,
            location=payload.location,
            category=payload.category,
            current_kg=0.0,
            max_kg=payload.max_kg,
            usage_rate=rate,
            remaining_kg=rem,
            status=BinStatus.NORMAL,
            history=[],
        )
        self._bins[self._next_bin_id] = new_bin
        self._next_bin_id += 1
        if persist:
            self._save_to_disk()
        return new_bin

    def update_bin(self, bin_id: int, payload: BinUpdate) -> Optional[BinItem]:
        target = self._bins.get(bin_id)
        if target is None:
            return None

        if payload.location is not None:
            target.location = payload.location
        if payload.max_kg is not None:
            target.max_kg = payload.max_kg
        if payload.reset_weight:
            target.current_kg = 0.0
            if self.dispatch_observer is not None:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                for t in self.dispatch_observer.tasks:
                    if t.bin_id == target.id and t.status == "pending":
                        t.status = "completed"
                        t.completed_at = now_str

        target.usage_rate = calc_usage_rate(target.current_kg, target.max_kg)
        target.remaining_kg = calc_remaining_kg(target.current_kg, target.max_kg)

        if payload.status is not None:
            target.status = payload.status
        else:
            strategy = CapacityStrategyFactory.create_strategy(target.category)
            target.status = strategy.evaluate(target.current_kg, target.max_kg)

        self._save_to_disk()
        return target

    def batch_clear_alert_bins(self) -> dict:
        cleared = 0
        for b in self._bins.values():
            if b.status in {BinStatus.WARNING, BinStatus.FULL}:
                b.current_kg = 0.0
                b.usage_rate = calc_usage_rate(0.0, b.max_kg)
                b.remaining_kg = calc_remaining_kg(0.0, b.max_kg)
                strategy = CapacityStrategyFactory.create_strategy(b.category)
                b.status = strategy.evaluate(b.current_kg, b.max_kg)
                cleared += 1
        if self.dispatch_observer:
            for t in self.dispatch_observer.tasks:
                if t.status == "pending":
                    t.status = "completed"
                    t.completed_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._save_to_disk()
        return {"message": f"已完成 {cleared} 個警示／滿載回收桶清運並同步更新派單", "cleared_bins": cleared}

    def dispose_waste(
        self,
        bin_id: int,
        item_name: str,
        weight_kg: float,
        confidence: float,
        resident_card: str = "R-1101",
        detected_category: Optional[BinCategory] = None,
    ) -> tuple[bool, str, bool, bool, Optional[BinCategory], int, Optional[BinItem]]:
        target = self._bins.get(bin_id)
        if target is None:
            fallback_suggested = suggest_category_by_item(item_name)
            self._record_incident(None, f"ID-{bin_id}", "NOT_FOUND", f"嘗試投入不存在的回收桶 ID {bin_id}")
            return False, "找不到指定的回收桶編號", False, False, fallback_suggested, 0, None

        suggested = suggest_category_by_item(item_name)

        if target.status == BinStatus.MAINTENANCE:
            self._record_incident(
                target.id,
                target.code,
                "MAINTENANCE",
                f"住戶 {resident_card} 嘗試於維護中桶投入 {item_name} ({weight_kg}kg)",
            )
            return False, "此回收桶目前處於維護中，暫停投入", False, False, suggested, 0, target

        if target.status == BinStatus.FULL or (round(target.current_kg + weight_kg, 2) > target.max_kg):
            self._record_incident(
                target.id,
                target.code,
                "OVERFLOW",
                f"住戶 {resident_card} 投入 {item_name} ({weight_kg}kg) 超出剩餘容量 {target.remaining_kg}kg",
            )
            return False, "回收桶已滿載或投入重量超過剩餘上限，請先通知清運", False, False, suggested, 0, target

        actual_cat = detected_category if detected_category is not None else (suggested or target.category)
        mismatch_with_bin = actual_cat != target.category
        mismatch_with_suggestion = (suggested is not None) and (actual_cat != suggested)
        is_misclassified = mismatch_with_bin or mismatch_with_suggestion
        earned_pts = calc_eco_points(weight_kg, target.category, is_misclassified)

        target.current_kg = round(target.current_kg + weight_kg, 2)
        target.usage_rate = calc_usage_rate(target.current_kg, target.max_kg)
        target.remaining_kg = calc_remaining_kg(target.current_kg, target.max_kg)

        strategy = CapacityStrategyFactory.create_strategy(target.category)
        new_status = strategy.evaluate(target.current_kg, target.max_kg)
        target.status = new_status

        record = DisposalRecord(
            record_id=self._next_record_id,
            resident_card=resident_card.strip() or "R-1101",
            item_name=item_name,
            suggested_category=suggested or target.category,
            detected_category=actual_cat,
            is_misclassified=is_misclassified,
            earned_points=earned_pts,
            weight_kg=weight_kg,
            confidence=confidence,
            created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self._next_record_id += 1
        target.history.append(record)

        if is_misclassified:
            self._record_incident(
                target.id,
                target.code,
                "MISCLASSIFIED",
                f"住戶 {resident_card} 投入 {item_name}（辨識 {actual_cat.value}，桶別 {target.category.value}）",
            )

        alert_triggered = False
        if new_status in {BinStatus.WARNING, BinStatus.FULL}:
            alert_triggered = True
            msg = f"使用率達 {target.usage_rate}%（狀態：{new_status.value}），已自動建立清運派單！"
            self._notify_observers(target, msg)
        else:
            self._save_to_disk()

        tip_target = suggested.value if suggested is not None else target.category.value
        extra_tip = f"（注意：分類或桶別不符，建議投放至 {tip_target}）" if is_misclassified else f"（獲得 +{earned_pts} 環保點數）"
        return True, f"垃圾投入成功{extra_tip}", alert_triggered, is_misclassified, suggested, earned_pts, target

    def complete_task_and_save(self, task_id: int) -> Optional[CollectorTask]:
        if self.dispatch_observer is None:
            return None
        task = self.dispatch_observer.complete_task(task_id)
        if task is not None:
            target_bin = self._bins.get(task.bin_id)
            if target_bin is not None:
                target_bin.current_kg = 0.0
                target_bin.usage_rate = calc_usage_rate(0.0, target_bin.max_kg)
                target_bin.remaining_kg = calc_remaining_kg(0.0, target_bin.max_kg)
                if target_bin.status != BinStatus.MAINTENANCE:
                    strategy = CapacityStrategyFactory.create_strategy(target_bin.category)
                    target_bin.status = strategy.evaluate(target_bin.current_kg, target_bin.max_kg)
            self._save_to_disk()
        return task

    def delete_bin(self, bin_id: int) -> bool:
        if bin_id in self._bins:
            del self._bins[bin_id]
            self._save_to_disk()
            return True
        return False

    def get_incidents(self) -> List[IncidentLog]:
        return self._incidents

    def get_resident_rankings(self) -> List[ResidentRanking]:
        board: Dict[str, dict] = {}
        for b in self._bins.values():
            for r in b.history:
                card = r.resident_card
                if card not in board:
                    board[card] = {
                        "resident_card": card,
                        "total_weight_kg": 0.0,
                        "total_disposals": 0,
                        "correct_disposals": 0,
                        "total_points": 0,
                    }
                board[card]["total_weight_kg"] = round(board[card]["total_weight_kg"] + r.weight_kg, 2)
                board[card]["total_disposals"] += 1
                if not r.is_misclassified:
                    board[card]["correct_disposals"] += 1
                board[card]["total_points"] += r.earned_points
        rows = [ResidentRanking(**v) for v in board.values()]
        return sorted(rows, key=lambda x: x.total_points, reverse=True)

    def get_summary_overview(self) -> dict:
        all_bins = list(self._bins.values())
        total_bins = len(all_bins)
        total_weight = sum_total_weight(all_bins)
        avg_usage = round(sum(b.usage_rate for b in all_bins) / total_bins, 2) if total_bins > 0 else 0.0
        alert_bins = len([b for b in all_bins if b.status in {BinStatus.WARNING, BinStatus.FULL}])
        total_disposals = sum(len(b.history) for b in all_bins)
        misclassified_total = sum(len([r for r in b.history if r.is_misclassified]) for b in all_bins)
        accuracy = round(((total_disposals - misclassified_total) / total_disposals) * 100, 2) if total_disposals > 0 else 100.0
        total_points = sum(r.earned_points for b in all_bins for r in b.history)
        return {
            "total_bins": total_bins,
            "total_weight_kg": total_weight,
            "avg_usage_rate": avg_usage,
            "alert_bins_count": alert_bins,
            "total_disposals": total_disposals,
            "misclassified_total": misclassified_total,
            "classification_accuracy": accuracy,
            "total_points_issued": total_points,
            "incidents_count": len(self._incidents),
        }

    def get_category_stats(self) -> List[CategoryStats]:
        stats_list: List[CategoryStats] = []
        for cat in BinCategory:
            matched = filter_bins_by_category(list(self._bins.values()), cat)
            count = len(matched)
            total_w = sum_total_weight(matched)
            total_cap = round(sum(b.max_kg for b in matched), 2)
            avg_rate = round(sum(b.usage_rate for b in matched) / count, 2) if count > 0 else 0.0
            disposals = sum(len(b.history) for b in matched)
            mis_cnt = sum(len([r for r in b.history if r.is_misclassified]) for b in matched)
            acc = round(((disposals - mis_cnt) / disposals) * 100, 2) if disposals > 0 else 100.0
            stats_list.append(
                CategoryStats(
                    category=cat,
                    bin_count=count,
                    total_weight_kg=total_w,
                    total_capacity_kg=total_cap,
                    avg_usage_rate=avg_rate,
                    total_disposals=disposals,
                    misclassified_count=mis_cnt,
                    accuracy_rate=acc,
                )
            )
        return stats_list

    def export_report_data(self) -> dict:
        return {
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "team": "程式設計(三) 乙班 第十一組 - 吳奇徽 (C114156237)",
            "overview": self.get_summary_overview(),
            "category_stats": [s.model_dump() for s in self.get_category_stats()],
            "resident_rankings": [r.model_dump() for r in self.get_resident_rankings()],
            "bins": [b.model_dump() for b in self.list_bins()],
            "tasks": [t.model_dump() for t in (self.dispatch_observer.tasks if self.dispatch_observer else [])],
            "incidents": [i.model_dump() for i in self._incidents],
            "alerts": self.alert_observer.alerts if self.alert_observer else [],
        }