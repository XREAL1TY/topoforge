"""Frame a terrain in world coordinates and render its material with an orthographic camera."""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Quaternion, Vector


def direction(azimuth, elevation):
    az, el = map(math.radians, (azimuth, elevation))
    return Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))


def frame_camera(scene, center, size, angles=None, long_edge=1200):
    if angles is None:
        eye = Vector((0.7, -1.65, 1.35)).normalized()
        rotation = (-eye).to_track_quat("-Z", "Y")
    elif angles[1] == 90:
        eye = Vector((0, 0, 1))
        rotation = Quaternion()  # Identity puts grid north at the top.
    else:
        bearing, elevation = angles
        eye = direction(bearing, elevation)
        # Explicit yaw keeps grid orientation stable even a fraction of a degree from the pole.
        rotation = Euler((math.radians(90 - elevation), 0, math.radians(180 - bearing))).to_quaternion()
    data = bpy.data.cameras.new("Terrain camera")
    camera = bpy.data.objects.new("Terrain camera", data)
    scene.collection.objects.link(camera)
    span = max(size.length, 0.001)
    camera.location = center + eye * (2 * span)
    camera.rotation_euler = rotation.to_euler()
    data.type, data.sensor_fit = "ORTHO", "HORIZONTAL"
    data.clip_start, data.clip_end = max(0.000001, span * 0.0001), max(1.0, span * 6)
    render = scene.render
    if long_edge > render.bl_rna.properties["resolution_x"].hard_max:
        raise ValueError("The requested view exceeds Blender's maximum image dimensions.")
    render.resolution_x, render.resolution_y = max(4, long_edge), max(4, round(long_edge * .75))
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    aspect = render.resolution_x / render.resolution_y
    right, up = rotation @ Vector((1, 0, 0)), rotation @ Vector((0, 1, 0))
    width = sum(abs(right[i]) * size[i] for i in range(3))
    height = sum(abs(up[i]) * size[i] for i in range(3))
    data.ortho_scale = max(width, aspect * height) * 1.10
    scene.camera = camera
    return camera


def render_frame(scene, obj, center, angles, work):
    camera = scene.camera
    settings = scene.render
    settings.film_transparent = True
    if hasattr(settings.image_settings, "media_type"):
        settings.image_settings.media_type = "IMAGE"
    settings.image_settings.file_format, settings.image_settings.color_mode = "PNG", "RGBA"
    settings.image_settings.color_depth = "8"
    settings.use_compositing = settings.use_sequencer = settings.use_multiview = False
    settings.use_border = settings.use_crop_to_border = settings.use_stamp = False
    # A saved project's camera markers or file-output nodes must not redirect this still.
    for marker in scene.timeline_markers:
        if marker.camera:
            marker.camera = None
    settings.filepath = str(work / "camera.png")
    result = bpy.ops.render.render(write_still=True, scene=scene.name)
    if "FINISHED" not in result:
        raise ValueError("Blender did not finish rendering the terrain view.")
    origin = obj["origin_m"]
    credits = [slot.material.get(key) for slot in obj.material_slots if slot.material
               for key in ("imagery_credit", "water_data_credit") if slot.material.get(key)]
    view = dict(azimuth=angles[0], elevation=angles[1], projection="orthographic",
                target_local_xyz=list(center), camera_local_xyz=list(camera.location),
                target_xy_m=[origin[0] + center.x, origin[1] + center.y],
                ortho_width_m=camera.data.ortho_scale, material_credits=list(dict.fromkeys(credits)))
    (work / "view.json").write_text(json.dumps(view, allow_nan=False), encoding="utf-8")


def render_saved(work):
    request = json.loads((work / "request.json").read_text(encoding="utf-8"))
    scene = bpy.context.scene
    obj = scene.objects[request["object"]]
    if obj.scale.z != request["z_factor"]:
        obj.scale.z = request["z_factor"]
    suns = [s for s in scene.objects if s.type == "LIGHT" and s.data.type == "SUN" and not s.hide_render]
    sun = next((s for s in suns if s.name == "Terrain sun"), suns[0] if suns else None)
    sun_dir = direction(request["azimuth"], request["altitude"])
    if sun is None or ((sun.matrix_world.to_quaternion() @ Vector((0, 0, 1))) - sun_dir).length > 1e-6:
        # A temporary unparented light also handles saved tracking constraints and keyframes.
        if sun:
            lamp = sun.data
            sun.hide_render = True
        else:
            lamp = bpy.data.lights.new("Terrain sun", "SUN")
            lamp.energy = 3.4
        sun = bpy.data.objects.new("View sun", lamp)
        scene.collection.objects.link(sun)
        sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    corners = [evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box]
    low = Vector(tuple(min(p[i] for p in corners) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in corners) for i in range(3)))
    center = (low + high) / 2
    frame_camera(scene, center, high - low, request["view"], request["long_edge"])
    render_frame(scene, obj, center, request["view"], work)


if __name__ == "__main__":
    render_saved(Path(sys.argv[sys.argv.index("--") + 1]))
