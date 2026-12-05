"""Blender-side writer. Called by blender_export in a separate background process."""

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from camera_view import direction, frame_camera, render_frame


def linear_rgba(hex_color):
    srgb = np.array(list(bytes.fromhex(hex_color[1:]))) / 255
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
    return (*linear, 1.0)


def map_image(material, mesh, xyz, quads, meta, path):
    if not mesh.uv_layers.get("Map coordinates"):
        rows, cols = meta["source_shape"]
        a, _, _, _, e, _ = meta["grid_transform"]
        uv = .5 + xyz[:, :2] / np.array([cols * a, -rows * e])
        layer = mesh.uv_layers.new(name="Map coordinates")
        layer.uv.foreach_set("vector", uv[quads.ravel()].astype("float32").ravel())
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(path))
    texture.image.pack()
    texture.image.filepath = "//" + path.name
    return texture


def elevation_ramp(nodes, links, height, levels, mode, y):
    low, high = levels[0][0], levels[-1][0]
    bounds = nodes.new("ShaderNodeMapRange")
    bounds.location = (-530, y)
    bounds.inputs["From Min"].default_value = low
    bounds.inputs["From Max"].default_value = high
    links.new(height, bounds.inputs["Value"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location, ramp.label = (-280, y), "Elevation colors"
    ramp.color_ramp.interpolation = "CONSTANT" if mode == "bands" else "LINEAR"
    elements = ramp.color_ramp.elements
    elements.remove(elements[1])
    for i, (z, color) in enumerate(levels):
        stop = elements.new((z - low) / (high - low)) if i else elements[0]
        stop.color = linear_rgba(color)
    links.new(bounds.outputs["Result"], ramp.inputs["Fac"])
    return ramp.outputs["Color"]


def color_material(material, shader, mesh, xyz, quads, meta, work):
    spec = meta["color"]
    nodes, links = material.node_tree.nodes, material.node_tree.links
    if spec["method"] == "white":
        return
    if spec["method"] == "imagery":
        texture = map_image(material, mesh, xyz, quads, meta, work / "imagery.png")
        links.new(texture.outputs["Color"], shader.inputs["Base Color"])
        links.new(texture.outputs["Alpha"], shader.inputs["Alpha"])
        material.name = "Map imagery"
        material["imagery_credit"] = spec.get("credit", "")
        return
    material.name = "Terrain tint"
    stops = spec["stops"]
    material.diffuse_color = linear_rgba(stops[0][1])
    if len(stops) == 1:
        shader.inputs["Base Color"].default_value = material.diffuse_color
        return
    attribute = nodes.new("ShaderNodeAttribute")
    attribute.attribute_name = "elevation_m"
    attribute.location = (-760, 100)
    low, high = spec["range_m"]
    if low == high:
        low, high = low - .5, high + .5
    levels = spec.get("stops_m") or [(low + (high - low) * pos, rgb) for pos, rgb in stops]
    height = attribute.outputs["Fac"]
    color = None
    # Blender allows 32 stops per Color Ramp. Adjacent ramps share their boundary stop.
    for start in range(0, len(levels) - 1, 31):
        y = 100 - (start // 31) * 340
        part = levels[start:start + 32]
        next_color = elevation_ramp(nodes, links, height, part, spec.get("mode", "linear"), y)
        if color is not None:
            cutoff = nodes.new("ShaderNodeMath")
            cutoff.operation, cutoff.location = "GREATER_THAN", (-280, y - 165)
            cutoff.inputs[1].default_value = part[0][0]
            links.new(height, cutoff.inputs[0])
            mix = nodes.new("ShaderNodeMixRGB")
            mix.location = (0, y)
            links.new(cutoff.outputs[0], mix.inputs[0])
            links.new(color, mix.inputs[1])
            links.new(next_color, mix.inputs[2])
            next_color = mix.outputs[0]
        color = next_color
    links.new(color, shader.inputs["Base Color"])


def overlay_material(material, shader, mesh, xyz, quads, meta, work):
    spec = meta["color"]["water_plains"]
    nodes, links = material.node_tree.nodes, material.node_tree.links
    mask = map_image(material, mesh, xyz, quads, meta, work / "water-plains.png")
    mask.image.colorspace_settings.name = "Non-Color"
    mask.label, mask.location = "Water and plain weights", (-660, -270)
    channels = nodes.new("ShaderNodeSeparateColor")
    channels.location = (-420, -270)
    links.new(mask.outputs["Color"], channels.inputs["Color"])
    base = shader.inputs["Base Color"]
    previous = base.links[0].from_socket if base.is_linked else None
    for index, (name, channel, color) in enumerate((("Plains", "Green", spec["plain_color"]),
                                                   ("Water", "Red", spec["water_color"]))):
        mix = nodes.new("ShaderNodeMixRGB")
        mix.label, mix.location = name, (20 + 200 * index, -120)
        mix.inputs[1].default_value = base.default_value
        mix.inputs[2].default_value = linear_rgba(color)
        if previous:
            links.new(previous, mix.inputs[1])
        links.new(channels.outputs[channel], mix.inputs[0])
        previous = mix.outputs[0]
    shader.location.x = 470
    links.new(previous, base)
    material["water_data_source"] = spec["source"]
    material["water_data_credit"] = spec["credit"]


def build_terrain(scene, data, meta, work):
    xyz, quads, elevation = data["vertices"], data["quads"], data["elevations"]
    mesh = bpy.data.meshes.new("Elevation grid")
    mesh.vertices.add(len(xyz))
    mesh.loops.add(quads.size)
    mesh.polygons.add(len(quads))
    mesh.vertices.foreach_set("co", xyz.ravel())
    mesh.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype="int32"))
    mesh.loops.foreach_set("vertex_index", quads.ravel())
    mesh.update(calc_edges=True)
    if mesh.validate():
        raise ValueError("Blender had to correct the generated terrain topology.")
    mesh.polygons.foreach_set("use_smooth", np.ones(len(quads), dtype=bool))
    heights = mesh.attributes.new("elevation_m", "FLOAT", "POINT")
    heights.data.foreach_set("value", elevation)
    mesh.update()

    obj = bpy.data.objects.new("Terrain", mesh)
    scene.collection.objects.link(obj)
    obj.scale.z = meta["z_factor"]
    for name in ("crs", "crs_wkt", "origin_m", "source", "source_sha256", "credit", "source_url"):
        obj[name] = meta[name]
    obj["title"] = meta["title"]
    obj["grid_shape"] = meta["source_shape"]
    obj["grid_transform"] = meta["grid_transform"]
    obj["z_factor_at_export"] = meta["z_factor"]
    material = bpy.data.materials.new("White clay")
    material.diffuse_color = (0.88, 0.88, 0.88, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = 0.92
    if meta.get("color"):
        color_material(material, shader, mesh, xyz, quads, meta, work)
        if "water_plains" in meta["color"]:
            overlay_material(material, shader, mesh, xyz, quads, meta, work)
    mesh.materials.append(material)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    low, high = xyz.min(axis=0).astype("float64"), xyz.max(axis=0).astype("float64")
    low[2] *= meta["z_factor"]
    high[2] *= meta["z_factor"]
    return Vector((low + high) / 2), Vector(high - low)


def setup_view(scene, center, size, meta):
    span = size.length
    angles = meta.get("view")
    camera = frame_camera(scene, center, size, angles, meta["map_long_edge"] if angles else 1200)
    camera_data = camera.data
    sun_dir = direction(meta["azimuth"], meta["altitude"])
    sun_data = bpy.data.lights.new("Terrain sun", "SUN")
    sun = bpy.data.objects.new("Terrain sun", sun_data)
    scene.collection.objects.link(sun)
    sun.location = center + sun_dir * span
    sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()
    sun_data.energy = 3.4
    sun_data.angle = math.radians(4)
    sun["azimuth_degrees"], sun["altitude_degrees"] = meta["azimuth"], meta["altitude"]
    scene.world = bpy.data.worlds.new("Studio sky")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.64, 0.67, 0.7, 1)
    background.inputs["Strength"].default_value = 0.23
    if hasattr(scene, "cycles"):
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 24
        scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = "PNG"
    if angles:
        scene.render.film_transparent = True
        scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = "//terrain-render.png"
    # Frame large real-metre grids when the file is opened as well as when it renders.
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.clip_start, space.clip_end = camera_data.clip_start, camera_data.clip_end
                space.overlay.show_floor = space.overlay.show_axis_x = space.overlay.show_axis_y = False
                space.overlay.show_extras = False
                view = space.region_3d
                view.view_rotation, view.view_location = camera.rotation_euler.to_quaternion(), center
                view.view_distance, view.view_perspective = 1.3 * span, "ORTHO"

    # A second scene shares the live mesh, material and sun; F12 uses the map frame.
    plan = bpy.data.scenes.new("TopoForge Map")
    plan.world = scene.world
    plan.collection.objects.link(bpy.data.objects["Terrain"])
    plan.collection.objects.link(sun)
    map_data = bpy.data.cameras.new("North-up orthographic")
    map_camera = bpy.data.objects.new("Map camera", map_data)
    plan.collection.objects.link(map_camera)
    plan.camera = map_camera
    map_camera.location = (0, 0, center.z + size.z / 2 + span)
    map_camera.rotation_euler = (0, 0, 0)  # camera -Z down, local +Y grid north
    map_data.type, map_data.sensor_fit = "ORTHO", "HORIZONTAL"
    rows, cols = meta["source_shape"]
    a, _, _, _, e, _ = meta["grid_transform"]
    width, height = cols * a, -rows * e
    map_data.ortho_scale = width
    map_data.clip_start, map_data.clip_end = camera_data.clip_start, camera_data.clip_end
    ratio = meta["map_long_edge"] / max(width, height)
    px, py = max(4, round(width * ratio)), max(4, round(height * ratio))
    plan.render.resolution_x, plan.render.resolution_y = px, py
    plan.render.resolution_percentage = 100
    pixel_ratio = height * px / (width * py)
    plan.render.pixel_aspect_x = max(1, 1 / pixel_ratio)
    plan.render.pixel_aspect_y = max(1, pixel_ratio)
    plan.render.engine = scene.render.engine
    if plan.render.engine == "CYCLES":
        plan.cycles.samples = scene.cycles.samples
        plan.cycles.use_denoising = True
    plan.render.film_transparent = True
    plan.render.image_settings.file_format = "PNG"
    plan.render.image_settings.color_mode = "RGBA"
    plan.render.filepath = "//terrain-map.png"


def main():
    work, *destinations = map(Path, sys.argv[sys.argv.index("--") + 1:])
    meta = json.loads((work / "model.json").read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "METERS"
    with np.load(work / "mesh.npz", allow_pickle=False) as data:
        center, size = build_terrain(scene, data, meta, work)
    setup_view(scene, center, size, meta)
    if destinations:
        bpy.context.preferences.filepaths.save_version = 0
        result = bpy.ops.wm.save_as_mainfile(filepath=str(destinations[0]), compress=True, check_existing=False)
        if "FINISHED" not in result:
            raise RuntimeError("Blender did not save the terrain project.")
    if meta.get("view"):
        render_frame(scene, bpy.data.objects["Terrain"], center, meta["view"], work)


if __name__ == "__main__":
    main()
