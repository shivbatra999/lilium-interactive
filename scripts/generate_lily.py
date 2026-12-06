#!/usr/bin/env python3
"""Generate a photo-informed, gently swaying Stargazer lily plant as binary glTF."""

from __future__ import annotations

import json
import math
import random
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "public" / "models" / "lilium.glb"
TEPALS_PER_FLOWER = 6
TAU = math.tau


def add(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def subtract(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def multiply(vector: Sequence[float], amount: float) -> tuple[float, float, float]:
    return (vector[0] * amount, vector[1] * amount, vector[2] * amount)


def cross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def normalize(vector: Sequence[float]) -> tuple[float, float, float]:
    length = math.sqrt(sum(component * component for component in vector))
    if length < 1e-10:
        return (0.0, 0.0, 1.0)
    return (vector[0] / length, vector[1] / length, vector[2] / length)


def quaternion_z(angle: float) -> tuple[float, float, float, float]:
    return (0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2))


def quaternion_euler_xyz(x: float, y: float, z: float) -> tuple[float, float, float, float]:
    cx, sx = math.cos(x / 2), math.sin(x / 2)
    cy, sy = math.cos(y / 2), math.sin(y / 2)
    cz, sz = math.cos(z / 2), math.sin(z / 2)
    return (
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
        cx * cy * cz + sx * sy * sz,
    )


def srgb_to_linear(value: float) -> float:
    return value / 12.92 if value < 0.04045 else ((value + 0.055) / 1.055) ** 2.4


@dataclass
class BloomSpec:
    position: tuple[float, float, float]
    attachment: tuple[float, float, float]
    scale: float
    rotation: float
    phase: float
    tilt: float
    node_index: int | None = None


class GlbBuilder:
    """Small standard-library-only glTF 2.0 writer for this generated model."""

    def __init__(self) -> None:
        self.binary = bytearray()
        self.buffer_views: list[dict[str, int]] = []
        self.accessors: list[dict[str, object]] = []
        self.materials: list[dict[str, object]] = []
        self.meshes: list[dict[str, object]] = []
        self.nodes: list[dict[str, object]] = []
        self.animation_samplers: list[dict[str, object]] = []
        self.animation_channels: list[dict[str, object]] = []

    def material(self, name: str, color: Sequence[float], roughness: float) -> int:
        self.materials.append({
            "name": name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [*color, 1.0],
                "metallicFactor": 0.0,
                "roughnessFactor": roughness,
            },
            "doubleSided": True,
        })
        return len(self.materials) - 1

    def _accessor(
        self,
        values: Sequence[float] | Sequence[int],
        component_type: int,
        component_format: str,
        kind: str,
        count: int,
        target: int | None = None,
        bounds: bool = False,
    ) -> int:
        while len(self.binary) % 4:
            self.binary.append(0)
        byte_offset = len(self.binary)
        self.binary.extend(struct.pack(f"<{len(values)}{component_format}", *values))
        view: dict[str, int] = {
            "buffer": 0,
            "byteOffset": byte_offset,
            "byteLength": len(self.binary) - byte_offset,
        }
        if target is not None:
            view["target"] = target
        self.buffer_views.append(view)
        accessor: dict[str, object] = {
            "bufferView": len(self.buffer_views) - 1,
            "componentType": component_type,
            "count": count,
            "type": kind,
        }
        components = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[kind]
        if bounds:
            columns = [
                values[index::components]
                for index in range(components)
            ]
            accessor["min"] = [min(column) for column in columns]
            accessor["max"] = [max(column) for column in columns]
        self.accessors.append(accessor)
        return len(self.accessors) - 1

    @staticmethod
    def _normals(
        vertices: Sequence[Sequence[float]],
        faces: Sequence[Sequence[int]],
    ) -> list[tuple[float, float, float]]:
        normals = [[0.0, 0.0, 0.0] for _ in vertices]
        for face in faces:
            a, b, c = (vertices[index] for index in face)
            normal = cross(subtract(b, a), subtract(c, a))
            for index in face:
                normals[index][0] += normal[0]
                normals[index][1] += normal[1]
                normals[index][2] += normal[2]
        return [normalize(normal) for normal in normals]

    def add_group(
        self,
        name: str,
        parent: int | None,
        translation: Sequence[float] | None = None,
        rotation: Sequence[float] | None = None,
        scale: Sequence[float] | None = None,
    ) -> int:
        node: dict[str, object] = {"name": name}
        if translation is not None:
            node["translation"] = list(translation)
        if rotation is not None:
            node["rotation"] = list(rotation)
        if scale is not None:
            node["scale"] = list(scale)
        self.nodes.append(node)
        index = len(self.nodes) - 1
        if parent is not None:
            children = self.nodes[parent].get("children")
            if children is None:
                children = []
                self.nodes[parent]["children"] = children
            if not isinstance(children, list):
                raise TypeError(f"Node {parent} has invalid children data.")
            children.append(index)
        return index

    def add_mesh(
        self,
        name: str,
        parent: int,
        vertices: Sequence[Sequence[float]],
        faces: Sequence[Sequence[int]],
        material: int,
        colors: Sequence[Sequence[float]] | None = None,
        uvs: Sequence[Sequence[float]] | None = None,
        rotation: Sequence[float] | None = None,
    ) -> int:
        flat_positions = [value for vertex in vertices for value in vertex]
        flat_normals = [value for normal in self._normals(vertices, faces) for value in normal]
        attributes = {
            "POSITION": self._accessor(flat_positions, 5126, "f", "VEC3", len(vertices), 34962, True),
            "NORMAL": self._accessor(flat_normals, 5126, "f", "VEC3", len(vertices), 34962),
        }
        if colors is not None:
            flat_colors = [value for color in colors for value in color]
            attributes["COLOR_0"] = self._accessor(flat_colors, 5126, "f", "VEC3", len(colors), 34962)
        if uvs is not None:
            flat_uvs = [value for uv in uvs for value in uv]
            attributes["TEXCOORD_0"] = self._accessor(flat_uvs, 5126, "f", "VEC2", len(uvs), 34962)
        flat_indices = [index for face in faces for index in face]
        index_accessor = self._accessor(flat_indices, 5125, "I", "SCALAR", len(flat_indices), 34963)
        self.meshes.append({
            "name": name,
            "primitives": [{
                "attributes": attributes,
                "indices": index_accessor,
                "material": material,
            }],
        })
        self.nodes.append({
            "name": name,
            "mesh": len(self.meshes) - 1,
            **({"rotation": list(rotation)} if rotation is not None else {}),
        })
        index = len(self.nodes) - 1
        children = self.nodes[parent].get("children")
        if children is None:
            children = []
            self.nodes[parent]["children"] = children
        if not isinstance(children, list):
            raise TypeError(f"Node {parent} has invalid children data.")
        children.append(index)
        return index

    def add_animation_channel(
        self,
        time_accessor: int,
        node: int,
        path: str,
        values: Sequence[Sequence[float]],
    ) -> None:
        width = len(values[0])
        flat = [value for frame in values for value in frame]
        output = self._accessor(flat, 5126, "f", f"VEC{width}", len(values))
        self.animation_samplers.append({
            "input": time_accessor,
            "output": output,
            "interpolation": "LINEAR",
        })
        self.animation_channels.append({
            "sampler": len(self.animation_samplers) - 1,
            "target": {"node": node, "path": path},
        })

    def write(self, path: Path, scene_root: int) -> None:
        while len(self.binary) % 4:
            self.binary.append(0)
        document: dict[str, object] = {
            "asset": {"version": "2.0", "generator": "Floré Python Parametric Lily"},
            "scene": 0,
            "scenes": [{"name": "Stargazer Lily Plant", "nodes": [scene_root]}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": self.materials,
            "accessors": self.accessors,
            "bufferViews": self.buffer_views,
            "buffers": [{"byteLength": len(self.binary)}],
            "animations": [{
                "name": "Gentle Sway",
                "samplers": self.animation_samplers,
                "channels": self.animation_channels,
            }],
        }
        json_chunk = json.dumps(document, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        json_chunk += b" " * ((4 - len(json_chunk) % 4) % 4)
        total_length = 12 + 8 + len(json_chunk) + 8 + len(self.binary)
        header = struct.pack("<4sII", b"glTF", 2, total_length)
        json_header = struct.pack("<I4s", len(json_chunk), b"JSON")
        bin_header = struct.pack("<I4s", len(self.binary), b"BIN\x00")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(header + json_header + json_chunk + bin_header + self.binary)


def petal_point(u: float, across: float, length: float, width: float, curl: float, phase: float) -> tuple[float, float, float]:
    wave = 1.0 + math.sin(u * 12.0 + phase) * 0.035 + math.sin(u * 24.0 + phase * 0.7) * 0.024
    profile = max(0.0, math.sin(math.pi * u)) ** 0.76 * width * wave
    centerline = math.sin(math.pi * u) * width * 0.13 + u * u * curl
    cross_section = math.sin(math.pi * u) * (0.56 * (1.0 - across * across) + 0.09)
    tip_recurve = max(0.0, (u - 0.72) / 0.28) ** 2 * 0.14
    folded_edge = math.sin(across * 5.0 * math.pi + phase) * (abs(across) ** 3) * math.sin(math.pi * u) * 0.065
    z = 0.04 + cross_section - tip_recurve + across * u * 0.035 + folded_edge
    return (u * length, centerline + across * profile, z)


def petal_mesh(length: float, width: float, curl: float, phase: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[tuple[float, float]], list[tuple[float, float, float]]]:
    rows, columns = 40, 24
    front: list[tuple[float, float, float]] = []
    back: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    colors: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for row in range(rows + 1):
        u = row / rows
        for column in range(columns + 1):
            across = (column / columns) * 2.0 - 1.0
            point = petal_point(u, across, length, width, curl, phase)
            thickness = 0.065 + math.sin(math.pi * u) * 0.035
            front.append((point[0], point[1], point[2] + thickness * 0.5))
            back.append((point[0], point[1], point[2] - thickness * 0.5))
            uvs.append((u, column / columns))
            edge = abs(across) ** 2.2
            throat = max(0.0, 1.0 - u * 5.0) * max(0.0, 1.0 - abs(across) * 0.7)
            red = min(1.0, 0.72 + edge * 0.25 - throat * 0.08)
            green = min(1.0, 0.035 + edge * 0.48 + throat * 0.25)
            blue = min(1.0, 0.16 + edge * 0.50 + throat * 0.12)
            colors.append(tuple(srgb_to_linear(channel) for channel in (red, green, blue)))
    surface_size = len(front)
    vertices = front + back
    uvs = uvs + uvs
    colors = colors + colors
    for row in range(rows):
        for column in range(columns):
            a = row * (columns + 1) + column
            b = a + columns + 1
            faces.extend(((a, b, a + 1), (b, b + 1, a + 1)))
            faces.extend((
                (a + surface_size, a + 1 + surface_size, b + surface_size),
                (b + surface_size, a + 1 + surface_size, b + 1 + surface_size),
            ))

    perimeter = list(range(columns + 1))
    perimeter.extend(row * (columns + 1) + columns for row in range(1, rows + 1))
    perimeter.extend(rows * (columns + 1) + column for column in range(columns - 1, -1, -1))
    perimeter.extend(row * (columns + 1) for row in range(rows - 1, 0, -1))
    for first, second in zip(perimeter, perimeter[1:] + perimeter[:1]):
        first_back = first + surface_size
        second_back = second + surface_size
        faces.extend(((first, second, first_back), (second, second_back, first_back)))
    return vertices, faces, uvs, colors


def sphere_mesh(center: Sequence[float], radii: Sequence[float], segments: int = 16, rings: int = 10) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for ring in range(rings + 1):
        phi = math.pi * ring / rings
        for segment in range(segments + 1):
            theta = TAU * segment / segments
            vertices.append((
                center[0] + math.sin(phi) * math.cos(theta) * radii[0],
                center[1] + math.cos(phi) * radii[1],
                center[2] + math.sin(phi) * math.sin(theta) * radii[2],
            ))
    for ring in range(rings):
        for segment in range(segments):
            a = ring * (segments + 1) + segment
            b = a + segments + 1
            faces.extend(((a, a + 1, b), (a + 1, b + 1, b)))
    return vertices, faces


def tube_mesh(points: Sequence[Sequence[float]], radius: float, sides: int = 9) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for index, point in enumerate(points):
        previous = points[max(0, index - 1)]
        following = points[min(len(points) - 1, index + 1)]
        tangent = normalize(subtract(following, previous))
        reference = (0.0, 0.0, 1.0) if abs(tangent[2]) < 0.9 else (0.0, 1.0, 0.0)
        normal = normalize(cross(tangent, reference))
        binormal = normalize(cross(tangent, normal))
        for side in range(sides):
            angle = TAU * side / sides
            offset = add(multiply(normal, math.cos(angle) * radius), multiply(binormal, math.sin(angle) * radius))
            vertices.append(add(point, offset))
    for ring in range(len(points) - 1):
        for side in range(sides):
            a = ring * sides + side
            b = ring * sides + (side + 1) % sides
            c = (ring + 1) * sides + side
            d = (ring + 1) * sides + (side + 1) % sides
            faces.extend(((a, c, b), (b, c, d)))
    return vertices, faces


def leaf_mesh(length: float, width: float, angle: float, origin: Sequence[float]) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[tuple[float, float, float]]]:
    rows, columns = 26, 10
    direction = (math.cos(angle) * 0.985, 0.17, math.sin(angle) * 0.985)
    sideways = (-math.sin(angle), 0.0, math.cos(angle))
    vertices: list[tuple[float, float, float]] = []
    colors: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for row in range(rows + 1):
        u = row / rows
        profile = math.sin(math.pi * u) ** 0.82 * width
        for column in range(columns + 1):
            across = column / columns * 2.0 - 1.0
            point = add(origin, multiply(direction, length * u))
            point = add(point, multiply(sideways, across * profile))
            point = add(point, (0.0, math.sin(math.pi * u) * (1.0 - across * across) * 0.035, 0.0))
            vertices.append(point)
            center_vein = 1.0 - min(1.0, abs(across) * 1.5)
            colors.append((
                srgb_to_linear(0.28 + center_vein * 0.15),
                srgb_to_linear(0.42 + center_vein * 0.2),
                srgb_to_linear(0.18 + center_vein * 0.08),
            ))
    for row in range(rows):
        for column in range(columns):
            a = row * (columns + 1) + column
            b = a + columns + 1
            faces.extend(((a, b, a + 1), (b, b + 1, a + 1)))
    return vertices, faces, colors


def lily_bud_mesh(length: float, radius: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    rows, segments = 24, 18
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for row in range(rows + 1):
        u = row / rows
        profile = radius * max(0.0, math.sin(math.pi * u)) ** 0.72 * (0.82 + 0.18 * (1.0 - u))
        for segment in range(segments + 1):
            angle = TAU * segment / segments
            radial = profile * (1.0 + 0.055 * math.cos(angle * 6.0))
            vertices.append((radial * math.cos(angle), radial * math.sin(angle), length * u))
    for row in range(rows):
        for segment in range(segments):
            a = row * (segments + 1) + segment
            b = a + segments + 1
            faces.extend(((a, a + 1, b), (a + 1, b + 1, b)))
    return vertices, faces


def sample_curve(points: Sequence[Sequence[float]], t: float) -> tuple[float, float, float]:
    scaled = t * (len(points) - 1)
    index = min(int(scaled), len(points) - 2)
    local = scaled - index
    a, b = points[index], points[index + 1]
    return tuple(a[axis] * (1.0 - local) + b[axis] * local for axis in range(3))


def make_freckles(rng: random.Random, length: float, width: float, curl: float, phase: float) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for _ in range(19):
        u = rng.uniform(0.2, 0.74)
        across = rng.uniform(-0.74, 0.74)
        center = petal_point(u, across, length, width, curl, phase)
        dot_vertices, dot_faces = sphere_mesh(
            (center[0], center[1], center[2] + 0.06),
            (rng.uniform(0.012, 0.024), rng.uniform(0.017, 0.033), 0.007),
            segments=6,
            rings=4,
        )
        offset = len(vertices)
        vertices.extend(dot_vertices)
        faces.extend(tuple(offset + item for item in face) for face in dot_faces)
    return vertices, faces


def build_model() -> GlbBuilder:
    builder = GlbBuilder()
    petal_material = builder.material("Petal satin", (1.0, 1.0, 1.0), 0.42)
    fleck_material = builder.material("Petal freckles", (0.19, 0.035, 0.065), 0.74)
    stem_material = builder.material("Stem", (0.2, 0.37, 0.12), 0.78)
    leaf_material = builder.material("Leaf", (1.0, 1.0, 1.0), 0.73)
    filament_material = builder.material("Filament", (0.88, 0.62, 0.19), 0.43)
    anther_material = builder.material("Anther", (0.56, 0.19, 0.055), 0.56)
    center_material = builder.material("Pistil", (0.7, 0.76, 0.27), 0.48)
    bud_material = builder.material("Bud", (0.25, 0.42, 0.12), 0.68)

    root = builder.add_group("Stargazer_Lily_Plant", None)
    stem_base = (0.0, -3.65, 0.0)
    stem_world = [
        stem_base,
        (0.035, -2.72, 0.015),
        (-0.025, -1.55, -0.02),
        (0.02, -0.25, 0.015),
        (0.0, 1.92, 0.0),
    ]
    stem_node = builder.add_group("Stem_01", root, translation=stem_base)
    stem_local = [subtract(point, stem_base) for point in stem_world]
    stem_vertices, stem_faces = tube_mesh(stem_local, 0.066, 12)
    builder.add_mesh("StemSurface_01", stem_node, stem_vertices, stem_faces, stem_material)

    golden_angle = math.pi * (3.0 - math.sqrt(5.0))
    for leaf_index in range(8):
        t = 0.16 + leaf_index * 0.074
        leaf_length = 0.78 + 0.16 * math.sin(leaf_index * 0.57)
        leaf_width = 0.09 + 0.018 * math.sin(leaf_index * 0.83 + 0.4)
        leaf_angle = leaf_index * golden_angle
        world_origin = sample_curve(stem_world, t)
        local_origin = subtract(world_origin, stem_base)
        vertices, faces, colors = leaf_mesh(leaf_length, leaf_width, leaf_angle, local_origin)
        builder.add_mesh(
            f"Leaf_01_{leaf_index + 1:02d}",
            stem_node,
            vertices,
            faces,
            leaf_material,
            colors=colors,
        )

    blooms = [
        BloomSpec((0.02, 2.05, 0.08), (0.0, 1.58, 0.0), 0.78, 0.0, 0.3, -0.48),
        BloomSpec((-0.66, 1.56, 0.02), (0.0, 1.18, 0.0), 0.72, 0.16, 1.6, -0.44),
        BloomSpec((0.68, 1.48, -0.12), (0.0, 0.88, 0.02), 0.72, -0.16, 2.8, -0.42),
    ]

    def add_pedicel(
        name: str,
        attachment: Sequence[float],
        endpoint: Sequence[float],
        radius: float,
    ) -> tuple[int, tuple[float, float, float]]:
        offset = subtract(attachment, stem_base)
        delta = subtract(endpoint, attachment)
        node = builder.add_group(name, stem_node, translation=offset)
        points = [
            (0.0, 0.0, 0.0),
            (delta[0] * 0.52, delta[1] * 0.52 + 0.035, delta[2] * 0.52),
            delta,
        ]
        vertices, faces = tube_mesh(points, radius, 8)
        builder.add_mesh(f"{name}_Surface", node, vertices, faces, stem_material)
        return node, delta

    for bloom_index, bloom in enumerate(blooms, 1):
        pedicel_node, bloom_offset = add_pedicel(
            f"Pedicel_{bloom_index:02d}",
            bloom.attachment,
            bloom.position,
            0.032,
        )
        bloom_node = builder.add_group(
            f"Bloom_{bloom_index:02d}",
            pedicel_node,
            translation=bloom_offset,
            rotation=quaternion_euler_xyz(bloom.tilt, 0.0, bloom.rotation),
            scale=(bloom.scale, bloom.scale, bloom.scale),
        )
        bloom.node_index = bloom_node
        for petal_index in range(TEPALS_PER_FLOWER):
            phase = bloom.phase + petal_index * 0.83
            outer_tepal = petal_index % 2 == 0
            length = (1.34 if outer_tepal else 1.42) + 0.08 * math.sin(petal_index * 2.17 + bloom.phase) ** 2
            width = (0.39 if outer_tepal else 0.36) + 0.025 * math.sin(petal_index * 1.91 + 0.6)
            curl = 0.085 * math.sin(petal_index * 2.1 + bloom.phase)
            angle = TAU * petal_index / TEPALS_PER_FLOWER
            petal_node = builder.add_group(
                f"Petal_{bloom_index:02d}_{petal_index + 1:02d}",
                bloom_node,
                rotation=quaternion_z(angle),
            )
            vertices, faces, uvs, colors = petal_mesh(length, width, curl, phase)
            builder.add_mesh(
                f"PetalSurface_{bloom_index:02d}_{petal_index + 1:02d}",
                petal_node,
                vertices,
                faces,
                petal_material,
                colors=colors,
                uvs=uvs,
            )
            rng = random.Random(901 + bloom_index * 71 + petal_index)
            fleck_vertices, fleck_faces = make_freckles(rng, length, width, curl, phase)
            builder.add_mesh(
                f"Flecks_{bloom_index:02d}_{petal_index + 1:02d}",
                petal_node,
                fleck_vertices,
                fleck_faces,
                fleck_material,
            )

        ovary_vertices, ovary_faces = sphere_mesh((0.0, 0.0, 0.12), (0.11, 0.11, 0.14), 20, 12)
        builder.add_mesh(f"Ovary_{bloom_index:02d}", bloom_node, ovary_vertices, ovary_faces, center_material)

        style_points = [
            (0.0, 0.0, 0.15),
            (0.0, 0.0, 0.38),
            (0.0, 0.0, 0.64),
            (0.0, 0.0, 0.9),
        ]
        style_vertices, style_faces = tube_mesh(style_points, 0.025, 9)
        builder.add_mesh(f"Style_{bloom_index:02d}", bloom_node, style_vertices, style_faces, center_material)

        stigma_vertices: list[tuple[float, float, float]] = []
        stigma_faces: list[tuple[int, int, int]] = []
        for lobe_index in range(3):
            angle = TAU * lobe_index / 3.0
            center = (math.cos(angle) * 0.034, math.sin(angle) * 0.034, 0.94)
            vertices, faces = sphere_mesh(center, (0.046, 0.046, 0.06), 12, 8)
            offset = len(stigma_vertices)
            stigma_vertices.extend(vertices)
            stigma_faces.extend(tuple(offset + item for item in face) for face in faces)
        builder.add_mesh(f"Stigma_01_{bloom_index:02d}", bloom_node, stigma_vertices, stigma_faces, center_material)

        for stamen_index in range(6):
            angle = TAU * stamen_index / 6.0 + math.pi / 6.0
            length = 0.34 + (stamen_index % 3) * 0.025
            end_z = 0.76 + (stamen_index % 2) * 0.04
            points = [
                (0.08, 0.0, 0.17),
                (0.17, 0.0, 0.34),
                (length * 0.78, 0.0, end_z * 0.76),
                (length, 0.0, end_z),
            ]
            filament_vertices, filament_faces = tube_mesh(points, 0.014, 7)
            builder.add_mesh(
                f"Filament_{bloom_index:02d}_{stamen_index + 1:02d}",
                bloom_node,
                filament_vertices,
                filament_faces,
                filament_material,
                rotation=quaternion_z(angle),
            )
            anther_center = (length + 0.025, 0.0, end_z)
            anther_vertices, anther_faces = sphere_mesh(anther_center, (0.145, 0.043, 0.045), 14, 9)
            builder.add_mesh(
                f"Anther_{bloom_index:02d}_{stamen_index + 1:02d}",
                bloom_node,
                anther_vertices,
                anther_faces,
                anther_material,
                rotation=quaternion_z(angle),
            )

    bud_attachment = (0.0, 0.58, 0.02)
    bud_base = (0.62, 0.84, 0.16)
    bud_pedicel, bud_offset = add_pedicel("Pedicel_Bud", bud_attachment, bud_base, 0.028)
    bud_node = builder.add_group(
        "Bud_01",
        bud_pedicel,
        translation=bud_offset,
        rotation=quaternion_euler_xyz(-0.48, 0.0, 0.28),
    )
    bud_vertices, bud_faces = lily_bud_mesh(0.82, 0.16)
    builder.add_mesh("BudSurface_01", bud_node, bud_vertices, bud_faces, bud_material)

    times = (0.0, 1.25, 2.5, 3.75, 5.0)
    time_accessor = builder._accessor(times, 5126, "f", "SCALAR", len(times), bounds=True)
    for bloom in blooms:
        if bloom.node_index is None:
            raise RuntimeError("Bloom animation target was not created.")
        phase = bloom.phase
        rotation = bloom.rotation
        rotation_values = []
        for time in times:
            rotation_values.append(quaternion_euler_xyz(
                bloom.tilt + math.sin(TAU * time / 5.0 + phase) * 0.007,
                0.0,
                rotation + math.sin(TAU * time / 5.0 + phase + 1.2) * 0.006,
            ))
        builder.add_animation_channel(time_accessor, bloom.node_index, "rotation", rotation_values)

    for bloom_index, bloom in enumerate(blooms, 1):
        for petal_index in range(TEPALS_PER_FLOWER):
            node_name = f"Petal_{bloom_index:02d}_{petal_index + 1:02d}"
            node_index = next(index for index, node in enumerate(builder.nodes) if node["name"] == node_name)
            angle = TAU * petal_index / TEPALS_PER_FLOWER
            phase = bloom.phase + petal_index * 0.83
            rotations = [
                quaternion_euler_xyz(
                    math.sin(TAU * time / 5.0 + phase) * 0.003,
                    math.cos(TAU * time / 5.0 + phase) * 0.003,
                    angle,
                )
                for time in times
            ]
            builder.add_animation_channel(time_accessor, node_index, "rotation", rotations)

    builder.write(OUTPUT, root)
    return builder


def main() -> None:
    builder = build_model()
    print(
        f"Generated {OUTPUT.relative_to(ROOT)} "
        f"({OUTPUT.stat().st_size:,} bytes, {len(builder.meshes)} meshes, "
        f"{len(builder.nodes)} nodes, {TEPALS_PER_FLOWER} tepals per flower)."
    )


if __name__ == "__main__":
    main()
