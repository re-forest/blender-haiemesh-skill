# pyright: strict
"""Deterministic Blender 5.3 hair geometry & collision audit (MCP / headless ready)."""
from __future__ import annotations

import argparse
from collections import deque
from importlib import import_module
import json
import sys
from typing import Any

b: Any = import_module("bpy")
bmesh_mod: Any = import_module("bmesh")
bvh_mod: Any = import_module("mathutils.bvhtree")
BVHTree: Any = bvh_mod.BVHTree
Row = dict[str, Any]


def _build_world_tri_bmesh(obj: Any, dg: Any, evaluated: bool) -> tuple[Any, list[int], Row]:
    target = obj.evaluated_get(dg) if evaluated else obj
    temp_mesh = b.data.meshes.new_from_object(target)
    bm = bmesh_mod.new()
    try:
        bm.from_mesh(temp_mesh)
    finally:
        b.data.meshes.remove(temp_mesh)
    bm.transform(obj.matrix_world)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    total_faces = len(bm.faces)
    quad_faces = sum(len(f.verts) == 4 for f in bm.faces)
    ngon_faces = sum(len(f.verts) > 4 for f in bm.faces)
    degenerate_faces = sum(f.calc_area() < 1e-10 for f in bm.faces)
    open_edges = sum(len(e.link_faces) == 1 for e in bm.edges)
    non_manifold_edges = sum((not e.is_manifold and not e.is_boundary) for e in bm.edges)

    # Connected shells (loose parts) on polygon graph before triangulation
    vert_shell: dict[int, int] = {}
    shell_count = 0
    for v in bm.verts:
        if v.index in vert_shell:
            continue
        q: deque[Any] = deque([v])
        vert_shell[v.index] = shell_count
        while q:
            cur = q.popleft()
            for e in cur.link_edges:
                nxt = e.other_vert(cur)
                if nxt.index not in vert_shell:
                    vert_shell[nxt.index] = shell_count
                    q.append(nxt)
        shell_count += 1

    uv_summary: list[Row] = []
    for layer in bm.loops.layers.uv.values():
        us: list[float] = []
        vs: list[float] = []
        for f in bm.faces:
            for loop in f.loops:
                uv = loop[layer].uv
                us.append(float(uv.x))
                vs.append(float(uv.y))
        if us:
            out_01 = sum((u < -1e-4 or u > 1.0001 or v < -1e-4 or v > 1.0001) for u, v in zip(us, vs))
            uv_summary.append(dict(
                name=str(layer.name),
                u_range=[round(min(us), 4), round(max(us), 4)],
                v_range=[round(min(vs), 4), round(max(vs), 4)],
                outside_01_ratio=round(out_01 / len(us), 4),
            ))
        else:
            uv_summary.append(dict(name=str(layer.name), u_range=None, v_range=None, outside_01_ratio=0.0))

    bmesh_mod.ops.triangulate(bm, faces=list(bm.faces))
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    tri_shells = [vert_shell.get(f.verts[0].index, 0) if f.verts else 0 for f in bm.faces]

    stats: Row = dict(
        vertices=len(bm.verts),
        faces=total_faces,
        triangles=len(bm.faces),
        quad_ratio=round(quad_faces / total_faces, 4) if total_faces else 0.0,
        ngon_faces=ngon_faces,
        degenerate_faces=degenerate_faces,
        open_edges=open_edges,
        non_manifold_edges=non_manifold_edges,
        shells=shell_count,
        uv_layers=uv_summary,
    )
    return bm, tri_shells, stats


def check_hair(
    hair_objects: list[str],
    colliders: list[str] | None = None,
    evaluated: bool = True,
) -> Row:
    """Inspect hair mesh topology, intra/inter-shell self-intersections, UV ranges and collider overlaps."""
    dg = b.context.evaluated_depsgraph_get()
    collider_trees: dict[str, Any] = {}
    collider_bms: list[Any] = []
    try:
        for cname in (colliders or []):
            cobj = b.data.objects.get(cname)
            if cobj is None or cobj.type != "MESH":
                raise ValueError(f"Collider mesh object not found: {cname}")
            cbm, _, _ = _build_world_tri_bmesh(cobj, dg, evaluated)
            collider_bms.append(cbm)
            collider_trees[cname] = BVHTree.FromBMesh(cbm, epsilon=0.0)

        reports: dict[str, Row] = {}
        for hname in hair_objects:
            hobj = b.data.objects.get(hname)
            if hobj is None or hobj.type != "MESH":
                raise ValueError(f"Hair mesh object not found: {hname}")
            det = float(hobj.matrix_world.determinant())
            sx, sy, sz = (float(hobj.scale.x), float(hobj.scale.y), float(hobj.scale.z))
            negative_scale = det < 0.0 or sx < 0.0 or sy < 0.0 or sz < 0.0
            unapplied_scale = any(abs(s - 1.0) > 1e-4 for s in (sx, sy, sz))
            color_attrs = [str(a.name) for a in getattr(hobj.data, "color_attributes", [])]

            bm, tri_shells, stats = _build_world_tri_bmesh(hobj, dg, evaluated)
            try:
                tree = BVHTree.FromBMesh(bm, epsilon=0.0)
                face_verts: list[set[int]] = [{int(v.index) for v in f.verts} for f in bm.faces]
                raw_self: list[tuple[int, int]] = list(tree.overlap(tree))
                intra_shell = 0
                inter_shell = 0
                self_infected_shells: set[int] = set()
                for i, j in raw_self:
                    if i >= j:
                        continue
                    # Ignore adjacent triangles sharing at least one vertex
                    if not face_verts[i].isdisjoint(face_verts[j]):
                        continue
                    si: int = tri_shells[i]
                    sj: int = tri_shells[j]
                    if si == sj:
                        intra_shell += 1
                        self_infected_shells.add(si)
                    else:
                        inter_shell += 1

                col_hits: dict[str, Row] = {}
                for cname, ctree in collider_trees.items():
                    pairs: list[tuple[int, int]] = list(tree.overlap(ctree))
                    hit_shells: set[int] = {tri_shells[i] for i, _ in pairs}
                    col_hits[cname] = dict(
                        overlap_triangle_pairs=len(pairs),
                        intersecting_shells=len(hit_shells),
                    )

                reports[hname] = dict(
                    **stats,
                    negative_scale=negative_scale,
                    unapplied_scale=unapplied_scale,
                    color_attributes=color_attrs,
                    intra_shell_self_intersections=intra_shell,
                    self_intersecting_shells=len(self_infected_shells),
                    inter_shell_overlaps=inter_shell,
                    collider_overlaps=col_hits,
                )
            finally:
                bm.free()

        clean = all(
            r["open_edges"] == 0
            and r["non_manifold_edges"] == 0
            and not r["negative_scale"]
            and r["intra_shell_self_intersections"] == 0
            for r in reports.values()
        )
        return dict(blender=b.app.version_string, evaluated=evaluated, clean_topology=clean, objects=reports)
    finally:
        for cbm in collider_bms:
            cbm.free()


def _cli() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hair", nargs="+", required=True, help="Hair mesh object names")
    parser.add_argument("--colliders", nargs="*", default=[], help="Head / body collider mesh names")
    parser.add_argument("--raw", action="store_true", help="Inspect base mesh without modifiers")
    args = parser.parse_args(argv)
    res = check_hair(args.hair, colliders=args.colliders, evaluated=not args.raw)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _cli()
