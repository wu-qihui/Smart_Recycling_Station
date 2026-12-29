from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class BinCategory(str, Enum):
    RECYCLABLE = "recyclable"   # 資源回收
    GENERAL = "general"         # 一般垃圾
    FOOD_WASTE = "food_waste"   # 廚餘回收
    HAZARDOUS = "hazardous"     # 有害／電池燈泡回收


class BinStatus(str, Enum):
    NORMAL = "normal"           # 正常
    WARNING = "warning"         # 接近滿載
    FULL = "full"               # 已滿載
    MAINTENANCE = "maintenance" # 維護中


class BinCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=25, examples=["BIN-11-05"])
    location: str = Field(..., min_length=2, max_length=80, examples=["第11棟中庭"])
    category: BinCategory = Field(..., examples=[BinCategory.RECYCLABLE])
    max_kg: float = Field(..., gt=0, le=500, examples=[25.0])


class BinUpdate(BaseModel):
    location: Optional[str] = Field(default=None, min_length=2, max_length=80)
    max_kg: Optional[float] = Field(default=None, gt=0, le=500)
    status: Optional[BinStatus] = Field(default=None)
    reset_weight: bool = Field(default=False, description="是否清運並將目前重量歸零")


class DisposeRequest(BaseModel):
    resident_card: str = Field(default="R-1101", min_length=1, max_length=30, examples=["R-1101"])
    item_name: str = Field(..., min_length=1, max_length=60, examples=["寶特瓶"])
    detected_category: Optional[BinCategory] = Field(
        default=None,
        description="辨識或選擇的垃圾類別；若未指定則由系統依物品名稱智慧推論",
    )
    weight_kg: float = Field(..., gt=0, le=100, examples=[3.5])
    confidence: float = Field(0.95, ge=0.0, le=1.0, examples=[0.96])


class DisposalRecord(BaseModel):
    record_id: int
    resident_card: str
    item_name: str
    suggested_category: BinCategory
    detected_category: BinCategory
    is_misclassified: bool
    earned_points: int
    weight_kg: float
    confidence: float
    created_at: str


class BinItem(BaseModel):
    id: int
    code: str
    location: str
    category: BinCategory
    current_kg: float
    max_kg: float
    usage_rate: float
    remaining_kg: float
    status: BinStatus
    history: List[DisposalRecord] = []


class CollectorTask(BaseModel):
    task_id: int
    bin_id: int
    bin_code: str
    location: str
    category: BinCategory
    reason: str
    status: str  # pending / completed
    created_at: str
    completed_at: Optional[str] = None


class CategoryStats(BaseModel):
    category: BinCategory
    bin_count: int
    total_weight_kg: float
    total_capacity_kg: float
    avg_usage_rate: float
    total_disposals: int
    misclassified_count: int
    accuracy_rate: float


class ResidentRanking(BaseModel):
    resident_card: str
    total_weight_kg: float
    total_disposals: int
    correct_disposals: int
    total_points: int


class IncidentLog(BaseModel):
    incident_id: int
    bin_id: Optional[int]
    bin_code: str
    incident_type: str  # OVERFLOW / MAINTENANCE / MISCLASSIFIED / NOT_FOUND
    detail: str
    created_at: str


class ApiResponse(BaseModel):
    message: str
    alert_triggered: bool = False
    is_misclassified: bool = False
    suggested_category: Optional[BinCategory] = None
    earned_points: int = 0
    data: Optional[BinItem] = None


# 運用 lambda 運算式進行計算、排序、篩選、搜尋與加總
calc_usage_rate = lambda current, maximum: round((current / maximum) * 100, 2) if maximum > 0 else 100.0
calc_remaining_kg = lambda current, maximum: round(max(maximum - current, 0.0), 2)
calc_eco_points = lambda weight_kg, category, is_mis: (
    0 if is_mis else max(1, int(round(weight_kg * (15 if category == BinCategory.HAZARDOUS else 10 if category == BinCategory.RECYCLABLE else 5))))
)
sort_bins_by_usage = lambda bins: sorted(bins, key=lambda b: b.usage_rate, reverse=True)
filter_bins_by_status = lambda bins, target_status: list(filter(lambda b: b.status == target_status, bins))
filter_bins_by_category = lambda bins, target_category: list(filter(lambda b: b.category == target_category, bins))
search_bins_by_keyword = lambda bins, kw: list(
    filter(
        lambda b: kw.lower() in b.code.lower()
        or kw.lower() in b.location.lower()
        or kw.lower() in b.category.value.lower(),
        bins,
    )
)
sum_total_weight = lambda bins: round(sum(map(lambda b: b.current_kg, bins)), 2)