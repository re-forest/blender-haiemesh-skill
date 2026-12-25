# Blender Hair Heuristic & HairMesh Skills

適用於 **Blender 5.3 + HairMesh 1.2.0 外掛**，並搭配 **標準 Blender MCP（`execute_blender_code`）** 使用的動漫與次世代角色髮型雙層技能組。

## 架構與內含技能

本倉庫採**「上層結構與風格啟發式決策 ＋ 下層外掛精確執行」**雙技能協同設計：

1. **`skills/blender-hair-heuristic/`（上層：複雜髮型與風格啟發式底座）**
   - 四大髮型風格光譜（賽璐珞 NPR／次世代 NPR×PBR／半寫實 Hair Cards／原生 `hair_curves`）的幾何、截面與貼圖著色職責分流。
   - 複雜髮型 6 大張力分區拆解座標（顱頂分線／瀏海姬髮切與鬢角／多層披散波浪／馬尾與盤髮髻束口奇異點／麻花辮與空腔螺旋鑽頭捲／碎髮呆毛）。
   - 構面路線選型（母殼撕裂流 vs HairMesh 截面束／扁束共根分岔／曲面牆＋導引盤 vs Blender 5.3 原生 Geometry Nodes 鎖向與 SDF 邊界）。
   - 局部法線代理、反殼描邊與透眉解耦、glTF `COLOR_0` 邊界、過肩防穿肩配權與雙法線視覺診斷回退。

2. **`skills/hairmesh/`（下層：HairMesh 1.2.0 完整操作索引與執行器）**
   - `SKILL.md`：操作選用與 Blender MCP 連線工作流程。
   - `references/routes.tsv`：HairMesh 1.2.0 完整繁體中文操作表（191 項算子用途、限制與模式分類）。
   - `references/catalog.json`：來自 Blender 5.3.0 與 HairMesh 1.2.0 的完整 RNA 快照。
   - `references/*.json`：12+ 份可重跑的造型範例（共根分岔、扁束翻面、髮冠、截面、螺旋、導引盤、曲面牆、體積束等）。
   - `scripts/bridge.py`：搭配 Blender MCP（`execute_blender_code`）使用的情境檢查與安全呼叫橋接模組。
   - `scripts/hm.py`：本機查詢工具（`find` / `show`）與無頭隔離批次執行器。

## 安裝方式

將 `skills/` 下的兩個資料夾複製到你的專案或全域技能目錄，例如：

```text
.agents/skills/
├── blender-hair-heuristic/
└── hairmesh/
```
（或 `.claude/skills/`、`.codex/skills/`）

## 搭配使用方式

1. **規劃與拆解複雜髮型**：先載入 `blender-hair-heuristic` 判讀風格、拆解髮流張力分區並選定各區構面路線。
2. **搭配標準 Blender MCP 即時操作**：在已安裝 HairMesh 1.2.0 的 Blender 5.3 中，透過標準 Blender MCP（如 `blender-mcp`）的 `execute_blender_code` 載入 `hairmesh/scripts/bridge.py` 檢查情境，再呼叫 `bpy.ops.hairmesh.<id>('EXEC_DEFAULT', **args)`。
3. **本機查詢與離線隔離批次測試**：使用 `python -B -I ".agents/skills/hairmesh/scripts/hm.py" find / show / run` 檢索參數或在隔離實例中驗證操作序列。
