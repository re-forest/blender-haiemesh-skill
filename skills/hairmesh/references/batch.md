# 離線批次操作與回讀

使用本機 Python、Blender 5.3 與已安裝的 HairMesh 1.2.0 外掛（自動偵測 Blender 5.3 標準 `extensions/user_default/hairmesh`、環境變數 `HAIRMESH_ADDON_DIR` 或 `--addon-dir`，亦支援 `--blender` / `BLENDER_PATH` 與 `--out-dir` / `HAIRMESH_SCRATCH_DIR`）。執行器在新程序以工廠設定、離線模式和停用自動執行啟動，每次使用獨立暫存目錄。只建立原生 `.hairmesh` 工作檔，不儲存 `.blend`、不載入目前視窗或寫入全域偏好。

## 先查原件

執行器沒有 `--source` 時以 `new_project(use_head=False)` 開始。有來源時先複製到新目錄，呼叫 `import_project(scale_mode="MANUAL", scale=1.0, import_head=False)`。只用於已確認單位和來源的 .hairmesh 專案。需帶入頭模物件、共用材質或既有 .blend 配準時回到已確認的 Blender 工作副本。來源內的專案資料仍可能包含頭模。

```powershell
$hm = '.agents/skills/hairmesh'
$cli = "$hm/scripts/hm.py"
pyright "$hm/scripts"
python -B -I $cli run "$hm/references/inspect.json" --source "<path/to/source.hairmesh>"
```

`inspect.json` 是空陣列，這條命令會測試匯入與另存，產生隔離檔。在只能唯讀時，直接讀原檔或查 `find`、`show`。原生 .hairmesh 的 `items[].id` 與 `anchors[].id` 是識別碼，不等於陣列索引。

## 編寫操作清單

建立 UTF-8 JSON 陣列。每步呼叫一個操作或寫入一項設定。未指定的操作參數沿用外掛行為。下例示範如何產生新髮束與引用，適用空白專案。

```json
[
  {"op":"add_group","args":{"name":"Side","parent":-2},"as":"g"},
  {"op":"draw_curve","args":{"group":"@g","points_json":[[0,0.3,0],[0.04,0.16,0.02],[0,0,0]]},"as":"c"},
  {"op":"select","args":{"curve":"@c"}},
  {"set":"mod_preset","value":"Trapezoid"},
  {"op":"apply_modifier","as":"t"},
  {"set":"tube_r1","value":0.018},
  {"set":"tube_rot2","value":22}
]
```

- `as` 綁定當步唯一新增項目，新增數量不是一個時取唯一選取項目。多項可用 `"as":{"surface":["a","b","c"]}` 依新增 ID 遞增綁定。同時查回每面牆的 a、b，別只靠順序。用 `@c.0`、`@c.-1` 取得當下曲線首尾的錨點 ID，插點或反轉後依新順序解析。名稱勿以 @ 起始。
- 執行器自動編碼 `*_json`、`spec`，直接給陣列或物件。其他鍵沿用 RNA 名稱。`set` 用 `show` 查出的屬性名，三個選取儲存欄位 sel_curves、sel_anchors、edge_sel 不開放直接寫入。
- HairMesh 專案座標 Y 朝上。Blender 世界座標先以根物件的逆矩陣轉回局部，再取 `(x,z,-y)`。位移只套用逆矩陣的 3×3 部分。寬度與位移採專案單位。tube_rot0–2、rotate_anchors.value、x_spin 用度，rib_anchor_r 與 gizmo_drag.angle 用弧度。投影工具的 view_matrix 是世界到裁切空間的矩陣，依列攤成 16 個數，region_size 為視窗繪圖區寬高，原點在左下。勿把測試矩陣直接套用角色。
- `select(deselect_all=True)` 可清空，按順序以 `extend=True` 加選。tick_group 要指定開關時傳 `toggle=false` 與 `on`。群組轉換滑桿和專案轉換滑桿的作用對象不同。先讀 checked 與群組階層。
- `convert_tube`、`rib_convert`、`segments_to_curves` 會替換原控制結構。需要可回調的中間版時，先在獨立工作目錄跑到轉換前，另跑完整版本。測試計畫的 confirm_conversion 只確認該次測試預覽，與角色驗收無關。

## 看結果

第一行輸出為本次隔離工作目錄路徑（預設位於系統暫存目錄 `hairmesh-batch/<本次識別碼>`，或由 `--out-dir` 指定）。成功時核對 `result.json`、`result.hairmesh` 及程序退出碼。保留所需的候選到本輪工作目錄。原件不會被覆寫。失敗時看步號和 `blender.log`，修正原計畫後另跑。沒有成功報告的產物留作排錯。監控記錄依序為秒、顯存、可用 RAM 與提交餘裕，容量單位 MiB。

- 每步記錄 items、anchors 的新增、刪除與變更 ID，selected 與 points 分別是選取項目及錨點。readback 是屬性讀回值。網格座標或索引摘要改變時記錄 geometry，面數、四邊面數或 UV 層名稱改變時記錄 meshes。未出現欄位不代表 UV 內容、材質或外觀相同。
- `final.anchors` 是曲線實際引用的不重複錨點數。`cached_anchors` 包含暫存的未引用點。髮冠插線或截面轉牆後兩者可能不同，輸出時以每條曲線的錨點 ID 核對完整性。
- 比對操作前後的內容，尤其注意設定原值已相同、選錯類型與未塗權重。live_rebuild 可成功重建出同一份網格。tube_auto_radius 在已用自動值時也可能沒有變化。Profile 的 MASK 填滿會壓制指定效果，THICK、TWIST 需另外繪製權重。即使封口選了 QUAD，成品仍要查端面與尖端。
- `catalog` 重新讀取外掛登錄，輸出在獨立目錄。更新外掛後，對照版本、source_sha256、參數、欄位路由與互動限制，再更新技能快照和中文表並重測。雜湊涵蓋相對路徑、manifest 及各 .py 內容。程式碼有變動時，既有批次執行器會停止沿用舊快照。
