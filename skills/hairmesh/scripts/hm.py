# pyright: strict
"""Search HairMesh by intent and run plans in a disposable process from the project root."""
from __future__ import annotations

import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from typing import Any, cast

HERE = Path(__file__).resolve().parent
REF = HERE.parent / "references"
ROOT = Path.cwd().resolve()
BLENDER = Path("C:/Program Files/Blender Foundation/Blender 5.3/blender.exe")
Row = dict[str, Any]


def read(path: Path) -> Any:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    json.dumps(value, allow_nan=False)
    return value


def inventory() -> Row:
    data: Row = read(REF / "catalog.json")
    with (REF / "routes.tsv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if len(rows) != len(data["operators"]) or {r["id"] for r in rows} != set(data["operators"]):
        raise ValueError("Operator list and routes disagree")
    for r in rows:
        data["operators"][r["id"]].update(r)
    for path in sorted(REF.glob("*.json")):
        if path.name == "catalog.json":
            continue
        for i, step in enumerate(read(path), 1):
            spec = (data["operators"][step["op"]] if "op" in step else data["settings"][step["set"]])
            spec.setdefault("examples", {}).setdefault(path.name, []).append(i)
    return data


def search(data: Row, query: str, full: bool) -> None:
    key = query.strip().removeprefix("bpy.ops.").removeprefix("hairmesh.")
    names: dict[str, str] = {"exec": "批次候選", "manual": "專用流程", "interactive": "互動"}
    if full:
        detail = data["operators"].get(key) or data["settings"].get(key)
        if not detail:
            raise ValueError(f"Unknown id: {key}")
        print(json.dumps(detail, ensure_ascii=False, indent=2))
        return
    terms = key.casefold().split()
    hits: list[tuple[int, str]] = []
    goals = {"髮冠":"髮旋 分線 頭頂", "截面":"粗細 扭轉 收尖 側髮 輪廓",
             "曲面牆":"髮片 束體 體積 瀏海 分束 谷線", "接合":"共根 分岔 分叉 分束 接合 焊接",
             "導引":"導引線 走線 佈線 疏密 邊環 橫向 重拓樸", "扁束":"髮片 瀏海 髮帶 薄束 翻面",
             "剪切":"分岔 分叉 髮尾 修剪", "拓樸":"重拓樸 佈線 密度 收尖 髮尾",
             "額外效果":"捲髮 波浪 卷髮 遮罩", "變形":"變形 加厚 整束", "錨點":"控制點 髮流",
             "群組":"分層 鏡像", "轉換":"烘焙 網格 四邊形", "顯示":"隔離 隱藏"}
    aliases = {"extrude_wall":"厚度 加厚 薄束 髮片", "draw_curve":"薄束 瀏海 扁束",
               "apply_modifier":"厚度 截面", "add_extra":"粗細 厚度 扭轉 捲髮",
               "guide_stroke":"導引線 邊環方向", "reverse_curves":"顛倒 根尖",
               "split_at_anchor":"共根 分岔 分叉 瀏海", "weld":"共根 分岔 合併",
               "guide_local":"共根 防止連動", "guide_priority":"共根 分岔 交點",
               "rib_anchor_r":"翻面 翻轉 角度 扭轉", "rib_ext_h":"厚度 擠出 深度",
               "rib_ext_inv":"翻面 反向", "rib_anchor_w":"寬度 粗細", "wall_bulge":"厚度 鼓度",
               "wall_flip":"翻面 反向", "wall_b2on":"第二面 加厚 厚度", "wall_b2bulge":"厚度"}
    for name, info in data["operators"].items():
        line = f"{name}  {info['category']} / {info['title']}  [{names[info['mode']]}]  {info['usage']}"
        if info.get("examples"):
            line += "  → " + "、".join(info["examples"])
        haystack = f"{line} {info['label']} {' '.join(info['args'])} {info['source']} {goals.get(info['category'], '')} {aliases.get(name, '')}".casefold()
        if all(q in haystack for q in terms):
            hits.append((0 if key in (name, info["title"]) else 1 if all(q in line.casefold() for q in terms) else 3, line))
    tags = {"tube":"截面 半徑 粗細 厚度 扭轉 翻面 收尖", "x":"額外效果 捲髮 噪波 扭轉", "wall":"曲面牆 髮片 隆起",
            "guide":"導引線 圓盤 密度", "brush":"筆刷 權重", "rib":"扁束 薄束 髮片 瀏海", "curve":"曲線 平滑",
            "cap":"封口", "tip":"髮尾 密度", "shell":"代理殼", "group":"群組 對稱 轉換",
            "conv":"轉換 邊環", "crown":"髮旋 髮冠", "mod":"截面 預設", "skin":"補面",
            "anchor":"錨點 平滑", "draw":"繪製", "even":"等距", "lock":"扁束"}
    for name, info in data["settings"].items():
        line = f"{name}  {info['label']}  [{info['owner']}.{info['group']}]"
        if info.get("examples"):
            line += "  → " + "、".join(info["examples"])
        tag = tags.get(name.split("_")[0], "") + " " + aliases.get(name, "")
        if all(q in f"{line} {tag} {info['help']}".casefold() for q in terms):
            hits.append((0 if name == key else 2, line))
    print("\n".join(x for _, x in sorted(hits)) or "沒有相符項目，請換用功能名或較短的關鍵字。")


def memory() -> tuple[int, int, int]:
    # MEMORYSTATUSEX: 2 DWORD, then 7 DWORDLONG. ullAvailPageFile counts remaining commit.
    status = (ctypes.c_uint64 * 8)()
    status[0] = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx")
    gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.free",
                                   "--format=csv,noheader,nounits"], timeout=8, text=True,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
    return min(int(x) for x in gpu.split()), status[2] >> 20, status[4] >> 20


def launch(work: Path) -> None:
    env = os.environ.copy()
    for key in ("TEMP", "TMP", "BLENDER_USER_RESOURCES", "BLENDER_USER_CONFIG", "BLENDER_USER_DATAFILES",
                "BLENDER_USER_SCRIPTS", "BLENDER_USER_EXTENSIONS"):
        env[key] = str(work / key) if key.startswith("BLENDER") else str(work)
    cmd = [str(BLENDER), "-b", "-t", "2", "--factory-startup", "--offline-mode", "--disable-autoexec",
           "--python-exit-code", "9", "-P", str(HERE / "bridge.py"), "--", str(work)]
    start = time.monotonic()
    with (work / "blender.log").open("xb") as out, (work / "monitor.log").open("x") as log:
        def check() -> None:
            vram, ram, commit = memory()
            print(round(time.monotonic()-start, 1), vram, ram, commit, file=log, flush=True)
            if vram < 2048 or min(ram, commit) < 8192 or time.monotonic()-start > 300:
                raise RuntimeError("Resource threshold or 300 s deadline reached")
        check()
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            while proc.poll() is None:
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    check()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            print("exit", proc.returncode, file=log)
    if proc.returncode:
        raise RuntimeError((work / "blender.log").read_text(encoding="utf-8", errors="replace")[-2200:])


def run(request: Row, src: Path | None) -> None:
    if not (ROOT / "runtime/addons/hairmesh/blender_manifest.toml").is_file():
        raise ValueError("Run from the workspace root containing runtime/addons/hairmesh/")
    base = ROOT / "runs/BlenderTools/HairMesh01/scratch"
    if base.resolve() != base:
        raise ValueError("Unexpected redirected output path")
    work = base / uuid.uuid4().hex
    work.mkdir(parents=True, exist_ok=False)
    print(work, flush=True)
    if src:
        if src.suffix.lower() != ".hairmesh":
            raise ValueError("Expected a .hairmesh file")
        buf = src.read_bytes()
        doc: Row = json.loads(buf)
        json.dumps(doc, allow_nan=False)
        if (doc.get("app") != "anime-hair-modeler" or doc.get("version") != 1 or
                not all(type(doc.get(k)) is list for k in ("anchors", "items", "roots"))):
            raise ValueError("Unsupported project layout")
        for a in doc["anchors"]:
            if (type(a["id"]) is not int or type(a["p"]) is not list or len(a["p"]) != 3 or
                    not all(type(v) in (float, int) for v in a["p"])):
                raise ValueError("Invalid anchor ID or coordinates")
        request.update(input_sha256=hashlib.sha256(buf).hexdigest(), source=str(src.resolve()))
        with (work / "input.hairmesh").open("xb") as dest:
            dest.write(buf)
    request["import"] = bool(src)
    with (work / "request.json").open("x", encoding="utf-8") as f:
        json.dump(request, f, ensure_ascii=False, allow_nan=False, indent=2)
    launch(work)
    result: Row = read(work / "result.json")
    if request["action"] == "catalog":
        print(len(result["operators"]), "operators,", len(result["settings"]), "settings", result["source_sha256"])
        return
    if src and hashlib.sha256(src.read_bytes()).hexdigest() != request["input_sha256"]:
        raise RuntimeError("Source file changed during run")
    if result["output_sha256"] != hashlib.sha256((work / "result.hairmesh").read_bytes()).hexdigest():
        raise RuntimeError("Export digest mismatch")
    print(json.dumps(dict(steps=len(result["steps"]), aliases=result["aliases"], final=result["final"],
                          meshes=result["meshes"]), ensure_ascii=False))


def main() -> None:
    getattr(sys.stdout, "reconfigure")(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("catalog", help="Rebuild an isolated RNA snapshot for comparison")
    for cmd in ("find", "show"):
        sub.add_parser(cmd).add_argument("query", nargs="+")
    batch = sub.add_parser("run", help="Execute a JSON step list on a new or imported copy")
    batch.add_argument("plan", type=Path)
    batch.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.action == "catalog":
        run(dict(action="catalog"), None)
        return
    data = inventory()
    if args.action == "run":
        steps: Any = read(args.plan)
        if type(steps) is not list or not all(type(s) is dict for s in cast(list[Any], steps)):
            raise ValueError("Plan must be an array of objects")
        run(dict(action="run", source_sha256=data["source_sha256"], steps=cast(list[Row], steps)), args.source)
    else:
        search(data, " ".join(args.query), args.action == "show")


if __name__ == "__main__":
    main()
