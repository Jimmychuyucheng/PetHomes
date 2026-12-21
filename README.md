# PetHome 寵物家庭智慧能源管理系統
Smart Energy Management System for Pet-Friendly Homes

人本程式設計期末專題。網頁系統模擬一個有寵物的家庭：多個房間與電器、有限的總用電上限、環境變化與事件，系統依規則自動決定電器要**啟動、降載、延遲、關閉低優先電器或拒絕**，並優先確保寵物相關設備運作。

完整的規格（問題與範圍、架構與領域模型、行為規格、測試指南）請見 [`docs/規格文件.docx`](docs/規格文件.docx)。

| 技術 | 說明 |
| --- | --- |
| 後端 | Python 3.10+、FastAPI、SQLite（內建 `sqlite3`） |
| 前端 | Node.js 20.19+ 或 22+、React 19、Vite |
| 測試 | pytest（52 個自動化測試，對應測試指南的情境） |

---

## How to Run

### 0. 需要的軟體
- **Python 3.10 以上**（`python3 --version`）
- **Node.js 20.19 以上或 22 以上**（`node --version`，含 npm）

### 方法 A：一鍵啟動（建議）
```bash
# macOS / Linux
./start.sh
# Windows
start.bat
```
腳本會建立虛擬環境、安裝依賴、建置前端，並在 **http://127.0.0.1:8000** 啟動系統。

### 方法 B：手動步驟
```bash
# 1. 安裝後端依賴
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. 建置前端
cd ../frontend
npm install
npm run build                      # 產生 frontend/dist，由後端直接提供

# 3. 啟動
cd ../backend
python -m app                      # http://127.0.0.1:8000
```

開發模式（前端熱更新）：後端照上面啟動，另開終端機 `cd frontend && npm run dev`，開啟 http://localhost:5173（`/api` 會自動轉送到 8000）。

### 設定
| 環境變數 | 預設值 | 說明 |
| --- | --- | --- |
| `PORT` | `8000` | 後端埠號 |
| `HOST` | `127.0.0.1` | 監聽位址 |
| `PETHOME_DB` | `backend/data/pethome.db` | SQLite 資料庫路徑 |

### 初始化資料
不需要手動步驟。第一次啟動時，系統依 `backend/schema.sql` 建立資料庫，並寫入 `backend/app/seed.py` 的預設住宅（4 個房間、11 個電器、3 種模式、2 個排程）。
想回到預設資料：在模擬控制面板按「恢復原廠設定並重置」，或刪除 `backend/data/pethome.db` 後重新啟動。

### 使用網頁
| 頁面 | 網址 | 用途 |
| --- | --- | --- |
| 主控台 | http://127.0.0.1:8000/#dashboard | 模式切換、各房間電器狀態、用電、溫濕度、延遲佇列、警告與決策紀錄、手動開關 |
| **模擬控制面板（測試介面）** | http://127.0.0.1:8000/#sim | 重置、快轉時間、觸發事件、調整溫濕度、設定故障、外部負載、用電上限 |
| 設定 | http://127.0.0.1:8000/#settings | 新增／編輯／刪除房間與電器、模式門檻與預設、排程、預設用電上限 |
| 決策紀錄 | http://127.0.0.1:8000/#logs | 依等級篩選所有決策與警告 |

右上角可切換 **中文／EN**。API 文件（Swagger）：http://127.0.0.1:8000/docs

### 執行自動化測試
```bash
cd backend
python -m pytest -q
```

---

## 專案結構
```
backend/
  app/
    core/            # 領域邏輯（不依賴網頁框架，可單獨測試）
      models.py      # 實體：Room, Device, ModeConfig, Schedule, LogEntry
      home.py        # SmartHome：狀態擁有者、裝置管理、故障與備援、排程、模擬
      power.py       # 用電管理器：接受／降載／延遲／關閉低優先／拒絕、佇列、恢復
      rules.py       # 環境規則引擎（遲滯門檻）
      modes.py       # 模式管理
      environment.py # 室內溫濕度模擬
      events.py      # 事件紀錄與通知
    db.py            # SQLite 存取
    seed.py          # 預設住宅資料
    main.py          # FastAPI REST API + 提供前端靜態檔
  schema.sql         # 資料庫結構
  tests/             # pytest
frontend/
  src/
    pages/           # Dashboard, Simulation, Settings, Logs
    components/      # 共用元件
    i18n.js          # 中英文字串與紀錄訊息
docs/
  規格文件.docx
```
