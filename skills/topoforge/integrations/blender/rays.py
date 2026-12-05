"""Run in background Blender. Trace an orthographic map of a saved terrain mesh."""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def light_angles(scene):
    suns = [o for o in scene.objects if o.type == "LIGHT" and o.data.type == "SUN" and not o.hide_render]
    if not suns:
        return 315., 45.
    sun = next((o for o in suns if o.name == "Terrain sun"), suns[0])
    direction = sun.matrix_world.to_quaternion() @ Vector((0, 0, 1))
    return round(math.degrees(math.atan2(direction.x, direction.y)) % 360, 5) % 360, round(
        math.degrees(math.asin(max(-1, min(1, direction.z)))), 5)


def mesh_arrays(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise ValueError("The terrain object has no evaluated faces.")
        local = np.empty((len(mesh.vertices), 3), dtype="float32")
        triangles = np.empty((len(mesh.loop_triangles), 3), dtype="int32")
        mesh.vertices.foreach_get("co", local.ravel())
        mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
        matrix = np.array(evaluated.matrix_world, dtype="float64")
        world = (local @ matrix[:3, :3].T + matrix[:3, 3]).astype("float32")
        polygon = np.empty(len(triangles), dtype="int32")
        smooth = np.empty(len(mesh.polygons), dtype=bool)
        mesh.loop_triangles.foreach_get("polygon_index", polygon)
        mesh.polygons.foreach_get("use_smooth", smooth)
        # Transform the actual surface before computing normals, including a flattened Z scale.
        faces = world[triangles]
        area_normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
        normals = np.zeros_like(world)
        for corner in triangles.T:
            np.add.at(normals, corner, area_normals)
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-20)
        return world, triangles, local[:, 2].copy(), normals, smooth[polygon]
    finally:
        evaluated.to_mesh_clear()


def trace(work, grid, origin, geometry, azimuth, altitude):
    world, faces, local_z, normals, smooth = geometry
    tree = BVHTree.FromPolygons(world.tolist(), faces.tolist(), all_triangles=True)
    az, alt = map(math.radians, (azimuth, altitude))
    sun = Vector((math.sin(az) * math.cos(alt), math.cos(az) * math.cos(alt), math.sin(alt)))
    down = Vector((0, 0, -1))
    span = max(float(np.ptp(world, axis=0).max()), 1.)
    epsilon = max(span * 2e-7, 1e-6)
    top = float(world[:, 2].max()) + span
    a, _, west, _, e, north = grid["transform"]
    h, w = grid["height"], grid["width"]
    xs = (west - origin[0]) + (np.arange(w) + .5) * a
    # BVH's half-open triangle edges can drop samples exactly on outer mesh vertices.
    # Probe only a tiny fraction of a pixel around a miss, including diagonal corners.
    step = min(min(a, -e) * .001, max(span * 1e-6, 1e-5))
    offsets = [(step, 0), (-step, 0), (0, step), (0, -step),
               (step, step), (-step, step), (step, -step), (-step, -step)]
    xmin, ymin = world[:, :2].min(axis=0) - step
    xmax, ymax = world[:, :2].max(axis=0) + step
    layers = np.lib.format.open_memmap(work / "layers.npy", mode="w+", dtype="float32", shape=(3, h, w))
    for row in range(h):
        y = (north - origin[1]) + (row + .5) * e
        layers[:, row, :] = np.nan
        if y < ymin or y > ymax:
            continue
        indices = np.full(w, -1, dtype="int32")
        sample_x, sample_y = xs.copy(), np.full(w, y)
        for col in range(xs.searchsorted(xmin), xs.searchsorted(xmax, side="right")):
            x = xs[col]
            face = tree.ray_cast((x, y, top), down)[2]
            if face is None:
                for dx, dy in offsets:
                    face = tree.ray_cast((x + dx, y + dy, top), down)[2]
                    if face is not None:
                        sample_x[col], sample_y[col] = x + dx, y + dy
                        break
            if face is not None:
                indices[col] = face
        # Interpolate unexaggerated, edited mesh heights even at zero display exaggeration.
        cols = np.flatnonzero(indices >= 0)
        tri = faces[indices[cols]]
        p0, p1, p2 = world[tri].astype("float64").transpose(1, 0, 2)
        dx, dy = sample_x[cols] - p0[:, 0], sample_y[cols] - p0[:, 1]
        u, v = p1 - p0, p2 - p0
        det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        keep = det != 0
        b = (dx * v[:, 1] - dy * v[:, 0])[keep] / det[keep]
        c = (u[:, 0] * dy - u[:, 1] * dx)[keep] / det[keep]
        cols, tri = cols[keep], tri[keep]
        z0, z1, z2 = local_z[tri].T
        layers[0, row, cols] = origin[2] + z0.astype("float64") + b * (z1 - z0) + c * (z2 - z0)
        # Reconstruct the surface in double precision before launching a nearly grazing ray.
        # Subtracting Blender's float ray distance from camera height can put it inside the face.
        hit_z = p0[keep, 2] + b * u[keep, 2] + c * v[keep, 2]
        normal = np.cross(u[keep], v[keep])
        outward = normal @ np.asarray(sun) > 0
        blocked = np.zeros(len(cols), dtype=bool)
        for j, col in enumerate(cols):
            start = (sample_x[col], sample_y[col], hit_z[j] + epsilon)
            blocker = tree.ray_cast(start, sun)[2]
            if blocker == indices[col] and outward[j]:
                blocker = tree.ray_cast((start[0], start[1], start[2] + 4 * epsilon), sun)[2]
                if blocker == indices[col]:
                    blocker = None
            blocked[j] = blocker is not None
        curved = smooth[indices[cols]]
        n0, n1, n2 = normals[tri[curved]].transpose(1, 0, 2)
        normal[curved] = n0 + b[curved, None] * (n1 - n0) + c[curved, None] * (n2 - n0)
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-20)
        layers[1, row, cols] = np.where(blocked, 0, np.clip(normal @ np.asarray(sun), 0, 1))
        layers[2, row, cols] = blocked
    layers.flush()


def main():
    work = Path(sys.argv[sys.argv.index("--") + 1])
    opts = json.loads((work / "request.json").read_text())
    scene = bpy.context.scene
    obj = scene.objects.get(opts["object"])
    if obj is None or obj.type != "MESH" or "origin_m" not in obj or "crs_wkt" not in obj:
        raise ValueError("Select a TopoForge terrain mesh with origin_m and crs_wkt using --object.")
    grid = opts.get("grid")
    if grid is None:
        if "grid_transform" in obj and "grid_shape" in obj:
            h, w = obj["grid_shape"]
            grid = dict(width=w, height=h, transform=list(obj["grid_transform"]), crs=obj["crs_wkt"])
        else:
            grid = opts.get("fallback_grid")
        if grid is None:
            raise ValueError("This scene needs its original projected GeoTIFF beside it or supplied with --grid.")
    az, alt = light_angles(scene)
    scene_defaults = dict(azimuth=az, altitude=alt, z_factor=float(obj.scale.z))
    az = az if opts["azimuth"] is None else opts["azimuth"]
    alt = alt if opts["altitude"] is None else opts["altitude"]
    if opts["z_factor"] is not None:
        obj.scale.z = opts["z_factor"]
        bpy.context.view_layer.update()
    if not 0 <= alt <= 90 or not math.isfinite(obj.scale.z) or obj.scale.z < 0:
        raise ValueError("Set a sun altitude of 0–90 degrees and a nonnegative terrain Z scale.")
    origin = list(obj["origin_m"])
    geometry = mesh_arrays(obj)
    trace(work, grid, origin, geometry, az, alt)
    meta = dict(grid=grid, object=obj.name, crs_wkt=obj["crs_wkt"], origin_m=origin, triangles=len(geometry[1]),
                scene_defaults=scene_defaults,
                azimuth=az, altitude=alt, z_factor=float(obj.scale.z), title=obj.get("title", ""),
                source=obj.get("source", ""), source_sha256=obj.get("source_sha256", ""),
                credit=obj.get("credit", ""), source_url=obj.get("source_url", ""))
    (work / "scene.json").write_text(json.dumps(meta, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
