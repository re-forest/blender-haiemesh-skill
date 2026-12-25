---
name: hairmesh
description: "用 Blender HairMesh 外掛搭配 Blender MCP 製作或調整可編輯髮束、髮旋、瀏海分岔、髮片截面、導引和四邊形佈線。處理 .hairmesh 檔、查外掛功能、選用操作或實測批次流程。只改材質、骨架或一般粒子毛髮時略過。"
---

# HairMesh ｜ 選工具與操作

先依本輪原件辨認要改與要保留的髮流、轉面、負空間及層距。沿用專案髮型技能、階段計畫及視覺審查。唯讀需求只查詢和判讀。既有模型只有成品網格時，先找原生專案或根物件的 `hairmesh_text`，不可假定成品含有可逆推的控制曲線。

## 依造型需求挑工具

每次遇到新的造型問題，先用中文目標與英文識別名稱查下方索引。比較相關方法能保住的形狀、是否仍可編輯，以及會牽動哪些鄰束。若既有流程只用了移點和複製，特別查有沒有直接調整截面、共根、分支或邊環的工具。以實際效果決定，不追求操作數量。

在專案根目錄執行。已安裝時使用下列相對路徑。其他位置以本檔所在目錄為準。

```powershell
$hm = '.agents/skills/hairmesh'
python -B -I "$hm/scripts/hm.py" find 共根 分岔
python -B -I "$hm/scripts/hm.py" show draw_curve
python -B -I "$hm/scripts/hm.py" show tube_rot2
```

`find` 可查中文、API、參數或多個以空格分隔的關鍵字。`show` 查參數、範圍、列舉和範例步號。箭頭後的檔名對應下表的可執行範例。[繁中操作表](references/routes.tsv)列出每項用途與限制。[RNA 快照](references/catalog.json)來自本機 Blender 5.3.0 與 HairMesh 1.2.0。自訂 getter 的 default 是登錄值，要讀取當前選取內容確認實值。

| 要解決的問題 | 從這裡查操作順序 | 注意事項 |
|---|---|---|
| 髮束保留走向，只改寬度、扭轉或收尖 | [截面與遮罩](references/profile.json)、[螺旋](references/curl.json) | 選曲線套用截面，再選 tube 改參數。噪波、捲度與要塗權重的扭轉效果分開處理 |
| 薄瀏海保留中心線，局部改寬或翻面 | [扁束](references/ribbon.json) | 轉出邊界會移除中線，需保留中線時停在 rib_convert 前 |
| 髮尾共根分支、相接或分離 | [分岔](references/branch.json)、[接線](references/join.json)、[剪切](references/trim.json) | 共點和共位不同。只剪牆的一側可能使牆消失 |
| 局部反折、鄰束、方向與間距 | [錨點](references/edit.json)、[群組與對稱](references/group.json) | 複製後可直接移動副本錨點。重新選曲線會改變選取類型。鏡射實體化另留前版 |
| 頭頂分線、冠部密度 | [髮冠](references/crown.json) | 無頭模範例只驗操作。實際造型要查頭模比例與分線 |
| 髮片隆起、厚度、環線方向 | [轉曲面牆](references/wall.json)、[投影加點與擠厚](references/projected.json)、[導引盤](references/guide.json) | wall_bulge 與 wall_segs 作用在最後選取的牆，逐面選取。wall_clean 另會影響複選範圍 |
| 封口與四邊形轉換 | [體積束](references/volume.json)、[局部拓樸設定](references/density.json) | 閉合側壁後另查端面。密度、等距與代理殼需塗權重。代理殼另需轉換。核對實際面型 |

扁束局部翻面時先選分支上的自由錨點，附著根不接受寬度與旋轉調整。需要局部擠厚時，可用 3D 視窗的扁束 Extrude 筆刷，滿權重深度 `rib_ext_h` 以半束寬為單位。需要帶動邊環時，導引線至少穿過兩條可見曲線。只影響被穿越的束可試 `guide_local=True`。優先度達 0.5 時可能改變 Y 接點的邊環方向，另查共根過渡。

## Blender MCP 與工作副本

已有 Blender 工作階段時，先用 `execute_blender_code` 查目標。此段只讀取情境，不安裝外掛。

```python
import runpy
hm = runpy.run_path(".agents/skills/hairmesh/scripts/bridge.py")
result = hm["inspect_context"](["select", "apply_modifier", "create_walls"])
```

- 比對 PID、檔案、場景、模式、根物件、來源雜湊與操作前選取。`operators=0` 表示該實例未登錄。多個專案時外掛可能記住上次的根，核對 target。確認可編輯副本的文字、網格與外部路徑獨立，單純 Shift+D 可能仍共用資料。
- 在已確認的工作副本用 `bpy.ops.hairmesh.<id>('EXEC_DEFAULT', **args)`。先核對 `poll()`、實際 ID、參數與模式。操作回傳後重查選取，滑桿要等 `pending` 為假。屬性依 `show` 的 owner、group 存取，例如 `bpy.context.window_manager.hairmesh_tube.tube_rot2`。直接用 bpy 傳入 `points_json` 等需先做 `json.dumps`。
- `批次候選` 有程式執行入口，各自仍有情境限制。`互動` 需視窗事件。`專用流程` 包含另存、偏好、依賴先前互動的動作等。依[操作表](references/routes.tsv)選擇 GUI 或具參數的等效入口。只讀查詢不動選取，`select(toggle=True)` 可能拆焊。避免在原件上執行 `save_project`，`export_project` 也會更新下次寫回路徑。

## 隔離試作

在 MCP 無法連線、未載入外掛、或需隔離新用法時，按[批次操作與回讀](references/batch.md)執行。這個例子從空白專案建立一條可調截面的髮束和鄰束。

```powershell
pyright "$hm/scripts"
python -B -I "$hm/scripts/hm.py" run "$hm/references/profile.json"
```

讀回新增、刪除和改變的項目、錨點及網格，並核對應保留的區域。實際角色造型在完整副本同機位渲染，對照原圖與改前版，另查重建後的 UV、材質與鄰束。工具測試只回答操作效果，使用者造型驗收分開記錄。
