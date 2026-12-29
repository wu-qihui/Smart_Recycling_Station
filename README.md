# 智慧社區 — 智慧垃圾分類與回收站監測管理系統

- **課程**：程式設計(三)
- **班級組別**：乙班 第十一組
- **組員**：吳奇徽（C114156237）
- **GitHub 儲存庫**：https://github.com/wu-qihui/Smart_Recycling_Station

## 專案簡介

本系統模擬智慧社區的垃圾分類與回收站管理流程，結合 **FastAPI** 後端 API、分頁式前端管理儀表板與 **JSON 本地持久化**，解決人工巡檢難即時掌握滿載狀態、住戶分類混淆及維護/超載仍被投入等問題。

## 核心功能

- **回收桶即時監測與管理（CRUD）**：支援新增、查詢列表/單筆明細、條件篩選與關鍵字搜尋、狀態切換（正常／接近滿載／已滿載／維護中）、清運歸零與刪除。
- **垃圾投入、智慧建議與點數回饋**：
  - 可於網頁明確選擇投入的垃圾種類，或套用關鍵字智慧建議。
  - 針對關鍵字未收錄的物品回傳 `null`（不預設歸類為一般垃圾），避免未知物品被誤判。
  - 自動比對投入種類與桶別是否一致：分類正確核發環保點數並累計住戶排行；誤投則記錄異常並扣回點數（0 點），同步更新分類準確率。
- **超標告警與自動清運派單**：達警示或滿載門檻時自動寫入告警日誌並建立待處理派單（避免重複派單），可於營運分頁標記完成清運。
- **統計分析與報表匯出**：提供各回收桶使用率圖表、類別統計與誤投準確率、住戶環保點數排行，並支援匯出 **JSON** 與 **CSV** 報表。

## 設計模式應用

1. **Strategy 模式（容量警示門檻策略）**：
   - `StandardBinStrategy`（資源回收、一般垃圾）：80% 警示 / 100% 滿載
   - `FoodWasteBinStrategy`（廚餘回收）：70% 警示 / 90% 滿載
   - `HazardousBinStrategy`（有害回收）：60% 警示 / 80% 滿載
2. **Factory 模式（`CapacityStrategyFactory`）**：依回收桶類別動態建立對應的容量評估策略，降低耦合度。
3. **Observer 模式（超標告警與自動派單）**：由 `CommunityAlertLogObserver` 與 `AutoDispatchObserver` 接收超標通知並自動記錄與派單。

## 專案架構

```text
智商二乙_第十一組_智慧社區垃圾分類系統/
├── main.py                  # 主程式：FastAPI 啟動入口與 /static 掛載
├── models_schemas.py        # 資料模型（Enum / Pydantic）與 lambda 運算
├── patterns_engine.py       # 核心邏輯、智慧分類、Strategy/Factory/Observer 與 JSON 持久化
├── routes.py                # RESTful API 路由定義
├── requirements.txt         # 套件清單
├── .gitignore               # Git 忽略設定
└── static/                  # 前端靜態資源（模組化拆分）
    ├── index.html           # 分頁式介面結構
    ├── style.css            # 獨立樣式表
    └── js/
        ├── api.js           # 除錯狀態列、API 封裝與總覽 KPI
        ├── bins.js          # 回收桶 CRUD、垃圾投入與智慧建議
        ├── stats_ops.js     # 圖表、統計、住戶排行、派單與異常紀錄
        └── main.js          # 分頁切換與初始化