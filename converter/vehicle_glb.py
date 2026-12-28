"""A vehicle of the original as a GLB file, which Vehicle Forge takes: a node for each of its bones, with the bone's name, and what moves with it.

usage: vehicle_glb.py MODEL.ivmd MODEL.wft OUT.glb COLOUR TEXTURES...      MODEL.ivmd: from iv_dump_model; COLOUR: of its paint, such as ffffff, or ffffff:NAME with the picture of its livery; TEXTURES: folders of .dds from iv_pictures,
       its own first
"""
import io
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

import iv_skeleton

NAME, SHADER_BYTES = 64, 4 * 64 + 4
VERTEX = np.dtype([("place", "<3f4"), ("normal", "<3f4"), ("uv", "<2f4"), ("colour", "4u1"), ("bone", "<u4"), ("livery", "<2f4")])
FLOAT, INDEX, VERTICES, INDICES = 5126, 5125, 34962, 34963                # of glTF
LIVERY_SHADER = "gta_vehicle_paint3"
PAINT = "paint"                                   # in the name of a shader whose colour is the car's own
GLASS_ALPHA = 0.45
WHEELS = {"wheel_lf": 1, "wheel_rf": -1, "wheel_lr": 1, "wheel_rr": -1}      # the original has the left front one, and shows it at all four
WHOLE_WHEEL = "wheel_lf"


def text(data, at):
    return data[at:at + NAME].split(b"\0")[0].decode("ascii")


def read_dump(path):
    """([(shader's file, diffuse, bump, specular)], [(shader, vertices, triangles)]), a vertex with its own bone"""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != b"IVMD":
        raise ValueError(path + " is not from iv_dump_model")
    shader_count, mesh_count = struct.unpack_from("<2I", data, 4)
    shaders = [tuple(text(data, 12 + SHADER_BYTES * i + NAME * k) for k in range(4)) for i in range(shader_count)]
    at, meshes = 12 + SHADER_BYTES * shader_count, []
    for _ in range(mesh_count):
        shader, bone, vertices, indices = struct.unpack_from("<4I", data, at)
        found = np.frombuffer(data, VERTEX, vertices, at + 16).copy()
        at += 16 + vertices * VERTEX.itemsize
        triangles = np.frombuffer(data, "<u4", indices, at).reshape(-1, 3)
        at += 4 * indices
        if (found["bone"] == 0).all():             # it has no weights: all of it moves with one bone
            found["bone"] = bone
        meshes.append((shader, found, triangles))
    return shaders, meshes


def upright(places):
    """GTA IV has z up and y ahead, glTF y up and z behind"""
    return np.stack([places[:, 0], places[:, 2], -places[:, 1]], axis=1).astype("<f4")


class Glb:
    def __init__(self):
        self.data, self.views, self.accessors = bytearray(), [], []
        self.with_livery = set()                  # shaders that show it: by its own coordinates
        self.images, self.textures, self.materials, self.meshes, self.nodes = [], [], [], [], []

    def view(self, content, target=None):
        self.data += b"\0" * (-len(self.data) % 4)
        self.views.append({"buffer": 0, "byteOffset": len(self.data), "byteLength": len(content), **({"target": target} if target else {})})
        self.data += content
        return len(self.views) - 1

    def accessor(self, values, kind, component, target):
        about = {"bufferView": self.view(values.tobytes(), target), "componentType": component, "count": len(values), "type": kind}
        if kind == "VEC3":
            about.update(min=values.min(axis=0).tolist(), max=values.max(axis=0).tolist())
        self.accessors.append(about)
        return len(self.accessors) - 1

    def texture(self, image):
        png = io.BytesIO()
        image.save(png, "PNG")
        self.images.append({"bufferView": self.view(png.getvalue()), "mimeType": "image/png"})
        self.textures.append({"source": len(self.images) - 1})
        return len(self.textures) - 1

    def write(self, path):
        gltf = {"asset": {"version": "2.0", "generator": "vehicle_glb.py"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": self.nodes, "meshes": self.meshes, "materials": self.materials,
                "textures": self.textures, "images": self.images, "accessors": self.accessors, "bufferViews": self.views, "buffers": [{"byteLength": len(self.data)}]}
        head = json.dumps({k: v for k, v in gltf.items() if v}, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        body = bytes(self.data) + b"\0" * (-len(self.data) % 4)
        with open(path, "wb") as f:
            f.write(struct.pack("<4s2I", b"glTF", 2, 28 + len(head) + len(body)))
            f.write(struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(body), b"BIN\0") + body)


def picture(folders, name):
    path = next((p for p in (os.path.join(folder, name + ".dds") for folder in folders) if os.path.exists(p)), None)
    return Image.open(path).convert("RGBA") if name and path else None


def linear(value):
    """A part of an sRGB colour, 0 to 1, as glTF counts it"""
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def add_material(glb, shader, colour, folders, livery):
    file, diffuse, bump, _ = shader
    if livery and file == LIVERY_SHADER:
        diffuse = livery
        glb.with_livery.add(len(glb.materials))
    image, normal = picture(folders, diffuse), picture(folders, bump)
    is_glass = "glass" in file
    about = {"name": "%s_%s" % (file, diffuse or len(glb.materials)), "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.35 if PAINT in file else 0.6}, "doubleSided": is_glass}
    base = about["pbrMetallicRoughness"]
    if PAINT in file:
        base["baseColorFactor"] = [*colour, 1.0]
    if is_glass:
        base["baseColorFactor"], about["alphaMode"] = [0.05, 0.06, 0.07, GLASS_ALPHA], "BLEND"
    elif image:
        base["baseColorTexture"] = {"index": glb.texture(image.convert("RGB"))}
    if normal:
        about["normalTexture"] = {"index": glb.texture(normal.convert("RGB"))}
    glb.materials.append(about)


def of_bone(meshes, bone):
    """[(shader, its vertices, triangles)] of what moves with a bone: a triangle belongs to that of its first corner"""
    for shader, vertices, triangles in meshes:
        chosen = triangles[vertices["bone"][triangles[:, 0]] == bone]
        if len(chosen):
            used, again = np.unique(chosen, return_inverse=True)
            yield shader, vertices[used], again.reshape(-1, 3).astype("<u4")


def add_part(glb, pieces, pivot, side=1):
    """side -1: the other way round, for a wheel on the other side"""
    primitives = []
    for shader, vertices, triangles in pieces:
        turn = np.array([side, side, 1.0])
        places, normals = (vertices["place"] - pivot) * turn, vertices["normal"] * turn
        length = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.where(length > 0, normals / np.where(length > 0, length, 1), [0.0, 0.0, 1.0])
        primitives.append({"attributes": {"POSITION": glb.accessor(upright(places), "VEC3", FLOAT, VERTICES), "NORMAL": glb.accessor(upright(normals), "VEC3", FLOAT, VERTICES),
                                          "TEXCOORD_0": glb.accessor(vertices["livery" if shader in glb.with_livery else "uv"].astype("<f4"), "VEC2", FLOAT, VERTICES)},
                           "indices": glb.accessor(triangles.reshape(-1).copy(), "SCALAR", INDEX, INDICES), "material": shader})
    glb.meshes.append({"primitives": primitives})
    return len(glb.meshes) - 1


def split_wheel(meshes, names, pivots):
    """(the wheel's meshes, the rest). The wheel's count bones of their own, so they are told by where they are: small, and round the left front one"""
    if WHOLE_WHEEL not in names:
        return [], meshes
    hub = pivots[names.index(WHOLE_WHEEL)]
    is_wheel = lambda mesh: np.linalg.norm(mesh[1]["place"].mean(axis=0) - hub) < 0.2 and np.ptp(mesh[1]["place"][:, 0]) < 0.6
    return [m for m in meshes if is_wheel(m)], [m for m in meshes if not is_wheel(m)]


def main(dump, fragment, out, colour, *folders):
    shaders, meshes = read_dump(dump)
    skeleton = iv_skeleton.read_fragment(fragment)
    pivots, _ = iv_skeleton.place(skeleton.parents, skeleton.positions[None], skeleton.rotations[None])
    colour, _, livery = colour.partition(":")
    glb = Glb()
    glb.nodes.append({"name": "vehicle", "children": []})
    paint = [linear(int(colour[i:i + 2], 16) / 255) for i in (0, 2, 4)]
    for shader in shaders:
        add_material(glb, shader, paint, folders, livery)
    wheel, body = split_wheel(meshes, skeleton.names, pivots[0])
    for bone, name in enumerate(skeleton.names):
        pieces, side, pivot = list(of_bone(body, bone)), 1, pivots[0, bone]
        node = {"name": name, "translation": upright(pivot[None])[0].tolist()}
        if name in WHEELS and wheel:
            pieces, side, pivot = wheel, WHEELS[name], pivots[0, skeleton.names.index(WHOLE_WHEEL)]
        if pieces:
            node["mesh"] = add_part(glb, pieces, pivot, side)
        glb.nodes.append(node)
        glb.nodes[0]["children"].append(len(glb.nodes) - 1)
    glb.write(out)
    print("%s: %d parts, %d materials, %d pictures, %d triangles" % (os.path.basename(out), len(glb.meshes), len(glb.materials), len(glb.images),
                                                                       sum(glb.accessors[p["indices"]]["count"] for m in glb.meshes for p in m["primitives"]) // 3))


if __name__ == "__main__":
    if len(sys.argv) < 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
