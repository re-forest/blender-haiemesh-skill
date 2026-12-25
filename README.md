# Blender Hair Heuristic & HairMesh Skills

適用於 **Blender 5.3 + HairMesh 1.2.0 外掛**，並搭配 **標準 Blender MCP（`execute_blender_code`）** 使用的動漫與次世代角色髮型雙層技能組。

## 架構與內含技能

本倉庫採**「上層結構與風格啟發式決策 ＋ 下層外掛精確執行與確定性幾何體檢」**雙技能協同設計：

1. **`skills/blender-hair-heuristic/`（上層：複雜髮型與風格啟發式底座，單檔高密度免附錄漏讀）**
   - `SKILL.md`：
     - 多視角包絡與 AI 生成 3D 粗模三大病理邊界定位。
     - 四大髮型風格光譜（賽璐珞 NPR／次世代 NPR×PBR／半寫實 Hair Cards／原生 `hair_curves`）的幾何、截面與貼圖著色職責分流。
     - 複雜髮型 6 大張力分區拆解座標（顱頂分線／正側與 ~60° 俯視露眼瀏海／回翹髮尾弧長法平面截面／馬尾與盤髮髻束口分三件／Blender 5.3 無縫 `1.5` 週期裁切麻花辮與空腔螺旋鑽頭捲／碎髮呆毛）。
     - 原圖法線讀線三鐵律（T 型遮擋 vs 成對弱峰谷、大角度反折防誤濾）、母殼撕裂流 vs HairMesh（無頭模外框中心漂移陷阱、`Weld` 前雙側重合邊 `crease_edge`、`hairmesh_wall` 弧長還原 UV）vs 原生 Geometry Nodes 鎖向與 SDF 極限。
     - 局部法線代理、分岔雙尖獨立亮線、反殼描邊與透眉解耦、glTF `COLOR_0` 邊界、過肩防穿肩／共鏈分支／同位異 UV 點配權，以及四步控制變數消去診斷法。
   - `scripts/check_hair_geometry.py`：搭配標準 Blender MCP（`execute_blender_code`）或無頭 CLI 的確定性幾何體檢腳本，自動驗算開放邊、非流形邊、負縮放、單束內部自交（`BVHTree`）、跨束交疊、頭臉／肩領碰撞穿插對數與 UV 範圍。

2. **`skills/hairmesh/`（下層：HairMesh 1.2.0 完整操作索引與跨環境隔離執行器）**
   - `SKILL.md`：操作選用與 Blender MCP 連線工作流程。
   - `references/routes.tsv`：HairMesh 1.2.0 完整繁體中文操作表（191 項算子用途、限制與模式分類）。
   - `references/catalog.json`：來自 Blender 5.3.0 與 HairMesh 1.2.0 的完整 RNA 快照。
   - `references/*.json`：12+ 份可重跑的造型範例（共根分岔、扁束翻面、髮冠、截面、螺旋、導引盤、曲面牆、體積束等）。
   - `scripts/bridge.py`：搭配 Blender MCP（`execute_blender_code`）使用的情境檢查與安全呼叫橋接模組。
   - `scripts/hm.py`：本機查詢工具（`find` / `show`）與無頭隔離批次執行器（自動偵測 Blender 5.3 標準外掛目錄，亦支援 `--blender`、`--addon-dir`、`--out-dir`）。

## 安裝方式

將 `skills/` 下的兩個資料夾複製到你的專案或全域技能目錄，例如：

```text
.agents/skills/
├── blender-hair-heuristic/
└── hairmesh/
```
（或 `.claude/skills/`、`.codex/skills/`）

## 搭配使用方式

1. **規劃與拆解複雜髮型**：載入 `blender-hair-heuristic` 判讀風格、拆解髮流張力分區並選定各區構面路線。
2. **搭配標準 Blender MCP 即時操作與幾何體檢**：
   - 在已啟用 HairMesh 1.2.0 的 Blender 5.3 中，透過標準 Blender MCP（如 `blender-mcp`）的 `execute_blender_code` 載入 `hairmesh/scripts/bridge.py` 檢查情境，再呼叫 `bpy.ops.hairmesh.<id>('EXEC_DEFAULT', **args)`。
   - 造型轉換後，透過 `execute_blender_code` 載入 `blender-hair-heuristic/scripts/check_hair_geometry.py` 執行 `check_hair(["Hair_Object"], colliders=["Head", "Body"])` 進行確定性幾何與穿插驗算。
3. **本機查詢與離線隔離批次測試**：使用 `python -B -I ".agents/skills/hairmesh/scripts/hm.py" find / show / run` 檢索參數或在隔離實例中驗證操作序列。
