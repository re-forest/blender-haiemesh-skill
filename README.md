# Blender HairMesh Skill

適用於 **Blender 5.3 + HairMesh 1.2.0 外掛**，並搭配 **標準 Blender MCP（`execute_blender_code`）** 使用的動漫角色頭髮製作技能。

## 內含內容

- `skills/hairmesh/SKILL.md`：操作選用與 Blender MCP 連線工作流程。
- `skills/hairmesh/references/routes.tsv`：HairMesh 1.2.0 完整繁體中文操作表（191 項算子用途、限制與模式分類）。
- `skills/hairmesh/references/catalog.json`：來自 Blender 5.3.0 與 HairMesh 1.2.0 的完整 RNA 快照。
- `skills/hairmesh/references/*.json`：12+ 份可重跑的造型範例（共根分岔、扁束翻面、髮冠、截面、螺旋、導引盤、曲面牆、體積束等）。
- `skills/hairmesh/scripts/bridge.py`：搭配 Blender MCP（`execute_blender_code`）使用的情境檢查與安全呼叫橋接模組。
- `skills/hairmesh/scripts/hm.py`：本機查詢工具（`find` / `show`）與無頭隔離批次執行器。

## 安裝方式

將 `skills/hairmesh/` 複製到你的專案或代理工具的技能目錄，例如：

```text
.agents/skills/hairmesh/
```
（或 `.claude/skills/hairmesh/`、`.codex/skills/hairmesh/`）

## 搭配使用方式

### 1. 搭配標準 Blender MCP 即時操作（主要流程）

前置需求：
- Blender 5.3 並已安裝啟用 **HairMesh 1.2.0** 外掛
- 已連線支援 `execute_blender_code` 的 **Blender MCP**（例如 `blender-mcp`）

透過 `execute_blender_code` 載入 `scripts/bridge.py` 檢查目前 Blender 實例、外掛登錄狀態、根物件與選取內容，確認為工作副本後再呼叫 `bpy.ops.hairmesh.<id>('EXEC_DEFAULT', **args)`。

### 2. 本機查詢外掛操作與參數

```powershell
$hm = '.agents/skills/hairmesh'
python -B -I "$hm/scripts/hm.py" find 共根 分岔
python -B -I "$hm/scripts/hm.py" show draw_curve
python -B -I "$hm/scripts/hm.py" show tube_rot2
```

### 3. 離線隔離批次測試（選用）

若要在不影響目前 Blender 視窗的情況下隔離驗證操作序列，可參考 `skills/hairmesh/references/batch.md` 使用 `scripts/hm.py run` 執行 JSON 操作清單並回讀幾何與錨點變化。
