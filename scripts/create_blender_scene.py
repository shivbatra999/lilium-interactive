"""Build and save an editable, lit Blender scene from the Python lily model."""

from __future__ import annotations

import math
import sys
from array import array
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
MODEL = ROOT / "assets" / "models" / "lilium-parametric.glb"
OUTPUT = ROOT / "viewer" / "Lilium_001.blend"
REFERENCE_PHOTOS = (
    ROOT / "assets" / "references" / "stargazer-drew.jpg",
    ROOT / "assets" / "references" / "stargazer-judgefloro.jpg",
    ROOT / "assets" / "references" / "stargazer-stamen.jpg",
)


def build_lily_model() -> None:
    sys.path.insert(0, str(SCRIPTS))
    import generate_lily

    generate_lily.main()


def photo_texture(source: bpy.types.Image, angle: float, name: str) -> bpy.types.Image:
    width, height = 256, 128
    source_pixels = source.pixels[:]
    source_width, source_height = source.size
    center_x, center_y = source_width * 0.52, source_height * 0.54
    source_radius = min(source_width, source_height) * 0.45
    pixels = array("f")

    for y in range(height):
        across = 1.0 - 2.0 * y / (height - 1)
        for x in range(width):
            progress = x / (width - 1)
            edge = math.sin(math.pi * progress) ** 0.72
            radius = progress * source_radius
            side = across * edge * source_radius * 0.31
            source_x = round(center_x + math.cos(angle) * radius - math.sin(angle) * side)
            source_y = round(center_y + math.sin(angle) * radius + math.cos(angle) * side)
            inside = 0 <= source_x < source_width and 0 <= source_y < source_height
            pixel_index = (source_y * source_width + source_x) * 4 if inside else 0
            red, green, blue = source_pixels[pixel_index:pixel_index + 3] if inside else (0.0, 0.0, 0.0)
            red, green, blue = (value * 255.0 for value in (red, green, blue))
            detail = (
                red > green * 1.08 and blue > green * 1.02 and red > 72
            ) or (
                red > 208 and green > 165 and blue > 153 and red - green < 105
            ) or (
                red > 174 and green > 105 and blue > 62 and red - green > 22
            )
            edge_light = abs(across) ** 2.4
            throat = max(0.0, 1.0 - progress * 5.3) * max(0.0, 1.0 - abs(across) * 0.72)
            base = (
                208.0 + edge_light * 43.0 - throat * 67.0,
                35.0 + edge_light * 142.0 + throat * 129.0,
                86.0 + edge_light * 127.0 + throat * 32.0,
            )
            mix = 0.74 if detail and progress > 0.12 else 0.0
            pixels.extend(
                ((base[channel] * (1.0 - mix) + (red, green, blue)[channel] * mix) / 255.0 for channel in range(3))
            )
            pixels.append(1.0)

    texture = bpy.data.images.new(name, width=width, height=height, alpha=False)
    texture.pixels.foreach_set(pixels)
    texture.pack()
    return texture


def petal_material(texture: bpy.types.Image, name: str) -> bpy.types.Material:
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    image = nodes.new("ShaderNodeTexImage")
    image.image = texture
    shader.inputs["Roughness"].default_value = 0.48
    coat = shader.inputs.get("Coat Weight")
    if coat:
        coat.default_value = 0.24
    material.node_tree.links.new(image.outputs["Color"], shader.inputs["Base Color"])
    material.node_tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    return material


def apply_reference_textures() -> None:
    source_images = [bpy.data.images.load(str(path), check_existing=True) for path in REFERENCE_PHOTOS]
    tepals_per_flower = 6
    for bloom_index, source in enumerate(source_images):
        for petal_index in range(tepals_per_flower):
            angle = -math.pi / 2 + math.tau * petal_index / tepals_per_flower + bloom_index * 0.11
            texture = photo_texture(
                source,
                angle,
                f"Photo petal / bloom {bloom_index + 1} / petal {petal_index + 1}",
            )
            material = petal_material(texture, f"Lilium petal {bloom_index + 1}.{petal_index + 1}")
            mesh_object = bpy.data.objects.get(f"PetalSurface_{bloom_index + 1:02d}_{petal_index + 1:02d}")
            if not mesh_object or mesh_object.type != "MESH":
                raise RuntimeError(f"Imported petal mesh is missing: PetalSurface_{bloom_index + 1:02d}_{petal_index + 1:02d}")
            mesh_object.data.materials.clear()
            mesh_object.data.materials.append(material)
    for source in source_images:
        bpy.data.images.remove(source)


def make_area_light(
    name: str,
    location: tuple[float, float, float],
    power: float,
    color: tuple[float, float, float],
    size: float,
) -> None:
    light_data = bpy.data.lights.new(name, "AREA")
    light_data.energy = power
    light_data.color = color
    light_data.shape = "DISK"
    light_data.size = size
    light = bpy.data.objects.new(name, light_data)
    bpy.context.collection.objects.link(light)
    light.location = location
    light.rotation_euler = (Vector((0.0, 0.0, 0.0)) - light.location).to_track_quat("-Z", "Y").to_euler()
    light_data.use_shadow = True


def add_backdrop() -> None:
    mesh = bpy.data.meshes.new("Midnight backdrop mesh")
    mesh.from_pydata(
        [(-100.0, -100.0, -2.0), (100.0, -100.0, -2.0), (100.0, 100.0, -2.0), (-100.0, 100.0, -2.0)],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()
    backdrop = bpy.data.objects.new("Midnight backdrop", mesh)
    bpy.context.collection.objects.link(backdrop)

    material = bpy.data.materials.new("Midnight background")
    material.diffuse_color = (0.008, 0.012, 0.014, 1.0)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = material.diffuse_color
        principled.inputs["Roughness"].default_value = 1.0
    backdrop.data.materials.append(material)


def configure_camera(scene: bpy.types.Scene) -> None:
    camera_data = bpy.data.cameras.new("Lilium portrait camera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 10.4
    camera = bpy.data.objects.new("Lilium portrait camera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = (0.0, 0.0, 13.0)
    camera.rotation_euler = (0.0, 0.0, 0.0)
    scene.camera = camera


def configure_scene() -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.use_file_extension = True
    scene.render.filepath = str(ROOT / "renders" / "lilium.png")
    Path(scene.render.filepath).parent.mkdir(parents=True, exist_ok=True)
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "AgX"
    available_looks = {
        item.name for item in scene.view_settings.bl_rna.properties["look"].enum_items
    }
    if "AgX - Medium High Contrast" in available_looks:
        scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 151
    scene.frame_set(1)
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Lilium midnight world")
    scene.world.color = (0.008, 0.012, 0.014)
    if scene.world.use_nodes and scene.world.node_tree:
        background = scene.world.node_tree.nodes.get("Background")
        if background:
            background.inputs["Color"].default_value = (0.008, 0.012, 0.014, 1.0)
            background.inputs["Strength"].default_value = 0.22

    configure_camera(scene)
    make_area_light("Softbox / warm key", (-3.5, 4.5, 7.0), 1150.0, (1.0, 0.79, 0.73), 4.5)
    make_area_light("Softbox / cool fill", (4.0, 0.8, 5.0), 780.0, (0.73, 0.81, 1.0), 3.8)
    make_area_light("Softbox / petal rim", (0.0, -2.0, -3.0), 1050.0, (1.0, 0.38, 0.47), 3.2)
    add_backdrop()

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
                area.spaces.active.shading.type = "MATERIAL"
                area.spaces.active.overlay.show_overlays = False

    scene["project"] = "Floré / Lilium 001"
    scene["model_source"] = "Generated by scripts/generate_lily.py"


def main() -> None:
    build_lily_model()
    bpy.ops.scene.new(type="NEW")
    bpy.ops.import_scene.gltf(filepath=str(MODEL))
    apply_reference_textures()
    configure_scene()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT))
    print(f"Saved Blender scene: {OUTPUT}")


if __name__ == "__main__":
    main()
