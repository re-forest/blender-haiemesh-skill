# pyright: strict
"""HairMesh RNA discovery and isolated job execution in Blender 5.3."""
from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sys
import tomllib
from importlib import import_module
from pathlib import Path
from typing import Any, cast

b: Any = import_module("bpy")
Row = dict[str, Any]


def package() -> str:
    cls = getattr(b.types, "HAIRMESH_OT_select", None)
    if cls is None:
        raise RuntimeError("HairMesh is not registered in this Blender instance")
    return str(cls.__module__).split(".blender.")[0]


def module(name: str) -> Any:
    return import_module(package() + "." + name)


def identity() -> Row:
    folder = Path(module("blender").__file__).resolve().parents[1]
    manifest = folder / "blender_manifest.toml"
    info = tomllib.loads(manifest.read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    for path in sorted([manifest, *folder.rglob("*.py")]):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return dict(blender=b.app.version_string, hairmesh=info["version"], source_sha256=digest.hexdigest())


def inspect_context(ops: list[str] | None = None) -> Row:
    """MCP readback. Do not register, load a new file or change the selection."""
    c = b.context
    out: Row = dict(pid=os.getpid(), file=b.data.filepath, scene=c.scene.name,
                    active=getattr(c.active_object, "name", None), mode=c.mode,
                    blender=b.app.version_string, background=b.app.background,
                    operators=len(dir(b.ops.hairmesh)))
    if not out["operators"]:
        return out
    out.update(identity())
    session = module("blender.session")
    roots = session.roots_in(c.scene)
    root = session.find_root(c)
    out.update(roots=[o.name for o in roots], target=getattr(root, "name", None),
               pending=module("blender.deferred").pending())
    if root is not None:
        out["state"] = state(root)
    if ops:
        if not set(ops) <= set(dir(b.ops.hairmesh)):
            raise ValueError("Unknown HairMesh operator")
        out["poll"] = {name: getattr(b.ops.hairmesh, name).poll() for name in ops}
    return out


def schema(p: Any) -> Row:
    result: Row = dict(type=p.type, label=p.name, help=p.description)
    if p.type in ("INT", "FLOAT"):
        result.update(min=p.hard_min, max=p.hard_max)
    if p.type == "ENUM":
        result["choices"] = [x.identifier for x in p.enum_items if x.identifier]
        if p.identifier == "mod_preset":
            result["choices"] = [key for key, _ in module("core.tube").BUILTIN_PROFILES]
            result["dynamic"] = True
    if getattr(p, "is_array", False):
        result.update(size=p.array_length, default=list(p.default_array))
    elif not result.get("dynamic") and hasattr(p, "default"):
        result["default"] = p.default
    return result


# These need a separate decision about files, preferences, UI or project ownership.
MANUAL = set("""enable_updates show_in_workspace keymap_restore selection_colors_reset
save_project export_project import_project migrate_project new_project set_head
save_profile_preset delete_profile_preset undo_step how_to why toggle_tool
delete_ask crown_sym_ask pie frame_selection commit_setting drop_own_selection
expand_all toggle_block open_modifiers set_subtool isolate_sync
guide_pencil_finish wall_cut_remove wall_cut_cancel cut_dismiss weld_dismiss
fill_outline fill_outline_cancel edges_to_curve edges_deselect step_from_object""".split())


def catalog() -> Row:
    operators: dict[str, Row] = {}
    for name in dir(b.ops.hairmesh):
        rna = getattr(b.ops.hairmesh, name).get_rna_type()
        cls = getattr(b.types, rna.identifier)
        methods = [m for m in ("execute", "invoke", "modal") if callable(getattr(cls, m, None))]
        kind = "manual" if name in MANUAL or name.startswith("subtool_") else (
            "exec" if "execute" in methods and name != "select_circle" else "interactive")
        operators[name] = dict(label=rna.name, methods=methods, mode=kind,
                               source=cls.__module__.rsplit(".", 1)[-1] + ".py",
                               args={p.identifier: schema(p) for p in rna.properties if p.identifier != "rna_type"})
    settings: dict[str, Row] = {}
    for owner in ("scene", "window_manager"):
        ctx = getattr(b.context, owner)
        for group in sorted(k for k in dir(ctx) if k == "hairmesh" or k.startswith("hairmesh_")):
            holder = getattr(ctx, group)
            if not hasattr(holder, "bl_rna"):
                continue
            for p in holder.bl_rna.properties:
                if p.identifier in ("rna_type", "name") or p.is_readonly or p.type in ("COLLECTION", "POINTER"):
                    continue
                key = p.identifier
                if key in settings:
                    raise ValueError(f"Ambiguous property {key}")
                settings[key] = dict(owner=owner, group=group, **schema(p))
    return dict(**identity(), operators=operators, settings=settings)


def state(root: Any) -> Row:
    proj = module("blender.session").get_project(root)
    sel = module("blender.select").load(b.context.scene.hairmesh)
    ids: dict[str, list[int]] = {}
    for i, item in proj.items.items():
        ids.setdefault(item.type, []).append(i)
    in_use = {a.id for curve in proj.curves() for a in curve.anchors}
    return dict(ids=ids, anchors=len(in_use), cached_anchors=len(proj.anchors), selected=list(sel.items), points=list(sel.anchors),
                checked=list(proj.settings.convChecked), conversion=bool(proj.conv))


def bootstrap(addon_dir: Path) -> None:
    if not b.app.background or b.data.filepath or b.app.version[:2] != (5, 3) or b.app.online_access:
        raise RuntimeError("Use an isolated offline Blender 5.3 background process")
    if dir(b.ops.hairmesh):
        raise RuntimeError("Unexpected add-on in factory startup")
    if not (addon_dir / "blender_manifest.toml").is_file() or not (addon_dir / "__init__.py").is_file():
        raise ValueError(f"Invalid HairMesh add-on directory: {addon_dir}")
    sys.dont_write_bytecode = True
    b.context.preferences.use_preferences_save = False
    b.context.preferences.filepaths.use_auto_save_temporary_files = False
    parent = addon_dir.parent.resolve()
    pkg_name = addon_dir.name
    sys.path.insert(0, str(parent))
    try:
        hm = import_module(pkg_name)
        if not hm.__file__ or Path(hm.__file__).resolve() != (addon_dir / "__init__.py").resolve():
            raise RuntimeError("Unexpected HairMesh module")
        hm.register()
    finally:
        sys.path.pop(0)


def main() -> None:
    work = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    if not (work / "request.json").is_file():
        raise ValueError("Invalid job directory")
    request: Row = json.loads((work / "request.json").read_text(encoding="utf-8"))
    addon_raw = request.get("addon_dir")
    addon_dir = Path(addon_raw).resolve() if isinstance(addon_raw, str) and addon_raw else (Path.cwd().resolve() / "runtime/addons/hairmesh").resolve()
    bootstrap(addon_dir)
    data = catalog()
    if request["action"] == "catalog":
        result = data
    else:
        result = execute_job(request, data, work)
    with (work / "result.json").open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, allow_nan=False, indent=2)


def vector(value: Any, size: int) -> bool:
    return (type(value) is list and len(cast(list[Any], value)) == size
            and all(type(x) in (float, int) and math.isfinite(x) for x in cast(list[Any], value)))


def validate(label: str, spec: Row, value: Any) -> Any:
    kind = spec["type"]
    if "size" in spec:
        if type(value) is not list or len(cast(list[Any], value)) != spec["size"]:
            raise ValueError(f"{label}: need {spec['size']} components")
        scalar = {k: v for k, v in spec.items() if k != "size"}
        return tuple(validate(label, scalar, x) for x in cast(list[Any], value))
    if kind in ("INT", "FLOAT"):
        if type(value) not in ((int,) if kind == "INT" else (int, float)):
            raise ValueError(f"{label}: expected {kind}")
        if kind == "FLOAT":
            value = struct.unpack("f", struct.pack("f", value))[0]
        if not spec["min"] <= value <= spec["max"]:
            raise ValueError(f"{label}: {kind} outside [{spec['min']}, {spec['max']}]")
    elif kind == "ENUM":
        if value not in spec["choices"]:
            raise ValueError(f"{label}: choose from {spec['choices']}")
    elif type(value) is not {"BOOLEAN": bool, "STRING": str}.get(kind):
        raise ValueError(f"{label}: expected {kind}")
    return value


def embedded(key: str, value: Any, proj: Any) -> str:
    if type(value) is str:
        raise ValueError(f"{key}: provide native JSON, not a string")
    if key in ("points_json", "hits_json"):
        if type(value) is not list or not value or not all(vector(v, 3) for v in cast(list[Any], value)):
            raise ValueError(f"{key}: expected triples")
        if key == "points_json" and len(cast(list[Any], value)) < 2:
            raise ValueError("At least two points required")
        if key == "hits_json":
            for cid, seg, u in cast(list[Any], value):
                if (type(cid) is not int or type(seg) is not int or cid not in proj.items or proj.items[cid].type != "curve"
                        or not 0 <= seg < len(proj.items[cid].anchors) - 1 or not 0 <= u <= 1):
                    raise ValueError("hits_json: invalid curve, segment or fraction")
    else:
        if type(value) is not dict:
            raise ValueError(f"{key}: expected an object")
        d = cast(Row, value)
        if key == "ends_json":
            for side, pair in d.items():
                if side not in ("first", "last"):
                    raise ValueError("Invalid curve end")
                if pair is None:
                    continue
                if type(pair) is not list or len(cast(list[Any], pair)) != 2:
                    raise ValueError("ends_json: expected [action, id]")
                action, target = cast(list[Any], pair)
                if type(target) is not int or not ((action == "weld" and target in proj.anchors) or
                        (action == "attach" and target in proj.items and proj.items[target].type == "curve")):
                    raise ValueError("Invalid weld or attachment")
        elif key == "stroke_json":
            if (type(d.get("pts")) is not list or type(d.get("normals")) is not list
                    or len(d["pts"]) < 2 or len(d["pts"]) != len(d["normals"])
                    or not all(vector(v, 3) for v in d["pts"]) or not all(v is None or vector(v, 3) for v in d["normals"])):
                raise ValueError("stroke_json: need matching 3D points and normals")
        elif key == "lock_json":
            if (not vector(d.get("view"), 3) or not any(d["view"]) or type(d.get("anchors")) is not list
                    or not all(type(i) is int and i in proj.anchors for i in d["anchors"])
                    or not all(type(d.get(k)) in (int, float) and d[k] > 0 for k in ("pixel", "width"))):
                raise ValueError("lock_json: need view, anchors, positive pixel and width")
        elif key == "spec":
            if (type(d.get("wall")) is not int or d["wall"] not in proj.items or proj.items[d["wall"]].type != "surface"
                    or type(d.get("pts")) is not list or not all(vector(v, 2) for v in d["pts"])):
                raise ValueError("Invalid wall or wall coordinates")
            for side in ("start", "end"):
                edge: Row = d[side]
                if type(edge.get("side")) is not int or edge["side"] not in (0, 1) or not (
                    (type(edge.get("anchor")) is int and edge["anchor"] in proj.anchors) or
                    (type(edge.get("seg")) is int and edge["seg"] >= 0 and type(edge.get("u")) in (int, float) and 0 <= edge["u"] <= 1)):
                    raise ValueError(f"Invalid wall cut {side}")
    return json.dumps(value, allow_nan=False)


def resolve(v: Any, refs: dict[str, int], proj: Any) -> Any:
    if isinstance(v, str) and v.startswith("@"):
        label, _, index = v[1:].partition(".")
        iid = refs[label]
        if iid not in proj.items:
            raise ValueError(f"Stale item {label}")
        if index:
            if proj.items[iid].type != "curve":
                raise ValueError(f"Not a curve: {label}")
            return proj.items[iid].anchors[int(index)].id
        return iid
    if isinstance(v, dict):
        return {k: resolve(val, refs, proj) for k, val in cast(Row, v).items()}
    if isinstance(v, list):
        return [resolve(val, refs, proj) for val in cast(list[Any], v)]
    return v


def call(name: str, /, **kwargs: Any) -> None:
    op = getattr(b.ops.hairmesh, name)
    if not op.poll():
        raise ValueError(f"{name}: poll rejected the current context or selection")
    status = op("EXEC_DEFAULT", **kwargs)
    if status != {"FINISHED"}:
        raise RuntimeError(f"{name}: {status}")


def changes(root: Any) -> Row:
    text = b.data.texts[root["hairmesh_text"]].as_string()
    raw = json.loads(text)
    digest = hashlib.sha256()
    meshes: list[Row] = []
    for ob in sorted(root.children_recursive, key=lambda x: x.name):
        if ob.type != "MESH":
            continue
        me = ob.data
        meshes.append(dict(name=ob.name, vertices=len(me.vertices), faces=len(me.polygons),
                           quads=sum(len(face.vertices) == 4 for face in me.polygons),
                           uv=[layer.name for layer in me.uv_layers]))
        from array import array
        coords = array("f", [0]) * (3 * len(me.vertices))
        indices = array("i", [0]) * len(me.loops)
        me.vertices.foreach_get("co", coords)
        me.loops.foreach_get("vertex_index", indices)
        if not all(math.isfinite(n) for n in coords):
            raise ValueError("Non-finite mesh coordinates")
        digest.update(coords.tobytes())
        digest.update(indices.tobytes())
    return dict(text=hashlib.sha256(text.encode()).hexdigest(), geometry=digest.hexdigest(), meshes=meshes,
                items={it["id"]: it for it in raw["items"]}, anchors={a["id"]: a for a in raw["anchors"]})


def apply_step(step: Row, data: Row, proj: Any, refs: dict[str, int]) -> Row:
    if "set" in step:
        key = step["set"]
        if set(step) != {"set", "value"} or key in ("sel_curves", "sel_anchors", "edge_sel"):
            raise ValueError("Invalid setting or internal selection storage")
        spec = data["settings"][key]
        owner = getattr(getattr(b.context, spec["owner"]), spec["group"])
        val = validate(key, spec, step["value"])
        old = getattr(owner, key)
        if "size" in spec:
            old = list(old)
        setattr(owner, key, val)
        new = getattr(owner, key)
        if "size" in spec:
            new = list(new)
            # HairMesh stores group marker colors as #RRGGBB, unlike other sliders.
            expected = [round(x * 255) / 255 for x in val] if key == "group_color" else val
            ok = all(math.isclose(a, x, rel_tol=1e-6, abs_tol=1e-8) for a, x in zip(new, expected, strict=True))
        else:
            ok = math.isclose(new, val, rel_tol=1e-6, abs_tol=1e-8) if spec["type"] == "FLOAT" else new == val
        if not ok:
            raise ValueError(f"{key}: requested {val}, read {new}. Check target selection and limits")
        return dict(old=old, readback=new)
    name = step["op"]
    if not set(step) <= {"op", "args", "as"} or type(step.get("args", {})) is not dict:
        raise ValueError("Expected op, optional args and as")
    op = data["operators"][name]
    if op["mode"] != "exec":
        raise ValueError(f"{name}: {op['mode']} excluded from batch")
    args: Row = resolve(step.get("args", {}), refs, proj)
    if name == "select_item" and args.get("rename"):
        raise ValueError("Use rename_item instead of a dialog")
    if name == "draw_curve" and sum(key in args for key in ("points_json", "stroke_json")) != 1:
        raise ValueError("draw_curve needs either points_json or stroke_json")
    for key, val in args.items():
        if key.endswith("_json") or key == "spec":
            val = embedded(key, val, proj)
        args[key] = validate(key, op["args"][key], val)
    call(name, **args)
    return dict(args=args)


def execute_job(request: Row, data: Row, work: Path) -> Row:
    if request["action"] != "run" or request["source_sha256"] != data["source_sha256"]:
        raise ValueError("HairMesh sources changed. Review a fresh catalog first")
    if request["import"]:
        call("import_project", filepath=str(work / "input.hairmesh"), scale_mode="MANUAL", scale=1.0, import_head=False)
    else:
        call("new_project", name="Study", use_head=False)
    c = b.context
    session = module("blender.session")
    root = session.find_root(c)
    if root is None or len(session.roots_in(c.scene)) != 1 or c.mode != "OBJECT":
        raise RuntimeError("Expected a single project in Object mode")
    report: Row = dict(**identity(), input=state(root), probe=inspect_context(["add_group", "draw_curve"]), steps=[])
    refs: dict[str, int] = {}
    before = changes(root)
    for i, step in enumerate(request["steps"], 1):
        try:
            if session.find_root(c) != root:
                raise RuntimeError("Project changed")
            detail = apply_step(step, data, session.get_project(root), refs)
            c.view_layer.update()
            if module("blender.deferred").pending():
                raise RuntimeError("Uncommitted slider change")
            after = changes(root)
            now = state(root)
            added = sorted(after["items"].keys() - before["items"].keys())
            if "as" in step:
                alias = step["as"]
                chosen = added if len(added) == 1 else now["selected"]
                if type(alias) is dict:
                    for kind, labels in cast(Row, alias).items():
                        matching = [n for n in added if after["items"][n]["type"] == kind]
                        if type(labels) is not list or not matching or len(matching) != len(cast(list[Any], labels)):
                            raise ValueError(f"Need one alias per new {kind} (found {matching})")
                        for key, iid in zip(cast(list[Any], labels), matching, strict=True):
                            if type(key) is not str or not key.isidentifier() or key in refs:
                                raise ValueError("Invalid or repeated alias")
                            refs[key] = iid
                elif type(alias) is str and alias.isidentifier() and alias not in refs and len(chosen) == 1:
                    refs[alias] = chosen[0]
                else:
                    raise ValueError("Alias requires a unique new or selected item and a fresh identifier")
            for key in ("items", "anchors"):
                a, z = before[key], after[key]
                detail[key] = dict(added=sorted(z.keys() - a.keys()), removed=sorted(a.keys() - z.keys()),
                                   changed=sorted(n for n in a.keys() & z.keys() if a[n] != z[n]))
            for key in ("text", "geometry", "meshes"):
                if before[key] != after[key]:
                    detail[key] = after[key]
            detail.update({k: v for k, v in now.items() if k not in ("ids", "anchors")})
            detail["anchor_count"] = now["anchors"]
            report["steps"].append(dict(number=i, action=step.get("op", step.get("set")), **detail))
            before = after
        except Exception as exc:
            raise RuntimeError(f"Step {i} {step}: {exc}") from exc
    out = work / "result.hairmesh"
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    call("export_project", filepath=str(out))
    result = json.loads(out.read_text(encoding="utf-8"))
    json.dumps(result, allow_nan=False)
    for field in ("items", "anchors"):
        if sorted(x["id"] for x in result[field]) != sorted(before[field]):
            raise ValueError(f"Export changed {field} IDs")
    used = {n for it in result["items"] if it["type"] == "curve" for n in it["anchors"]}
    if used != set(before["anchors"]) or any(not vector(a["p"], 3) for a in result["anchors"]):
        raise ValueError("Invalid exported anchor references or coordinates")
    report.update(aliases=refs, final=state(root), meshes=before["meshes"],
                  output_sha256=hashlib.sha256(out.read_bytes()).hexdigest())
    return report


if __name__ == "__main__":
    main()
