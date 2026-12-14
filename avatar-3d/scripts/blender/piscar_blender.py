"""Blender 5.2 -b --factory-startup --python-exit-code 1 -P ferramentas/piscar_blender.py

Modelagem em REST, em mm nos eixos do Blender (+X para a frente).
Acrescenta só a malha das pálpebras ao GLB, sem reexportar o personagem.
"""
from pathlib import Path
import json
import struct
import zlib

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

PUBLIC = Path(__file__).resolve().parents[1] / 'public'
SOURCE = PUBLIC / 'avatar-v4.glb'
TARGET = PUBLIC / 'avatar-v5.glb'
COLS = 81


class Face:
    def __init__(self, mesh):
        self.mesh = mesh
        self.p = np.array([v.co[:] for v in mesh.vertices]) * 1000
        self.tri = [f for f in mesh.polygons if f.material_index == 0
                    and min(self.p[f.vertices[:], 0]) > 44
                    and min(self.p[f.vertices[:], 2]) < 912
                    and max(self.p[f.vertices[:], 2]) > 879]
        self.tree = BVHTree.FromPolygons(self.p, [f.vertices[:] for f in self.tri],
                                         all_triangles=True)
        image = next(i for i in bpy.data.images if 'basecolor' in i.name)
        pixels = np.empty(len(image.pixels), 'f')
        image.pixels.foreach_get(pixels)
        self.rgb = pixels.reshape(image.size[1], image.size[0], 4)[:, :, :3] * 255

    def hit(self, y, z):
        point, _, index, _ = self.tree.ray_cast((120, y, z), (-1, 0, 0))
        assert point is not None
        return point, self.tri[index]

    def sample(self, y, z):
        _, f = self.hit(y, z)
        bary = np.linalg.solve(self.p[f.vertices[:], 1:].T.tolist() + [[1]*3], [y, z, 1])
        uv = bary @ np.array([self.mesh.uv_layers.active.data[i].uv[:] for i in f.loop_indices])
        normal = bary @ np.array([self.mesh.corner_normals[i].vector[:] for i in f.loop_indices])
        row, col = (uv[::-1] * self.rgb.shape[:2]).astype(int)
        return self.rgb[row, col], normal


def ramp(x, start, end):
    t = np.clip((x - start) / (end - start), 0, 1)
    return t*t*(3 - 2*t)


def mix(a, b, t):
    return a + (b-a)*t


def curve(values, t):
    # Interpolação cúbica entre as amostras na textura.
    x = t*(len(values)-1)
    i = min(int(x), len(values)-2)
    a, b, c, d = ([values[0]] + values + [values[-1]])[i:i+4]
    u = x-i
    return b + .5*u*(c-a + u*(2*a-5*b+4*c-d + u*(3*(b-c)+d-a)))


def profile(side, t):
    # Do canto nasal ao temporal. Alturas do traço e da borda inferior.
    if side < 0:
        y = -2 - (12.2 + 26.9*t)
        top = [892, 895.6, 898, 899.1, 899.4, 899.25, 898.85, 898.1, 896.7, 894.6, 891.6]
        bottom = [892, 889.3, 888.7, 888.1, 887.8, 888, 888.4, 889, 889.9, 890.8, 891.6]
    else:
        y = -2 + (12.1 + 27.8*t)
        top = [892.4, 896.2, 898.1, 899, 899.4, 899.4, 899, 898.2, 897, 895, 892]
        bottom = [892.4, 890, 888.6, 887.9, 887.65, 887.85, 888.45, 889.2, 890.2, 891.1, 892]
    bow = 4*t*(1-t)
    line = mix(top[0], top[-1], t) - 2.15*bow + .24*np.sin(2*np.pi*t)
    return y, curve(top, t), curve(bottom, t), line


# Da dobra até o bordo livre. Mais resolução na linha dos cílios.
UPPER = [0, .05, .1, .16, .23, .32, .42, .52, .62, .7, .76, .8, .84, .87,
         .9, .92, .94, .96, .98, 1]
LOWER = [0, .1, .2, .32, .46, .6, .75, .86, .94, 1]


def column(face, side, upper, t):
    y, top, bottom, line = profile(side, t)
    bow = (4*t*(1-t))**.6
    start = top if upper else bottom
    root = start + (2.6 if upper else -2.08)*bow
    end = line + (-.46 if upper else .22)*bow
    rim, normal = face.sample(y, root)
    above = face.sample(y, top + 2.6*bow + 1.2*(1-bow))[0]
    below = face.sample(y, bottom - 2.08*bow - 1.2*(1-bow))[0]
    rim = mix(above if upper else below, rim, .4)
    tone = mix(above, below, .63) + np.array([5, 1, 0])
    ink = np.array([36, 21, 15])
    # Em repouso, cada faixa fica dobrada logo sob o contorno pintado.
    # No fechamento, a superior desce sobre a inferior com uma pequena
    # sobreposição. A faixa marrom acompanha a borda livre até as pontas.
    zo = start + (.49 if upper else .23)*bow
    xo = face.hit(y, zo)[0].x - .145 - .66*(1-ramp(bow, 0, .58))
    x0 = face.hit(y, root)[0].x
    x1 = face.hit(y, end)[0].x
    for u in UPPER if upper else LOWER:
        zc = mix(root, end, u)
        skin = face.hit(y, zc)[0].x
        if upper:
            xc = mix(x0, x1+2.03, u) - .55*np.sin(np.pi*u)
            color = mix(rim, tone, ramp(u, .1, .73))
            color *= 1 - .08*np.exp(-((u-.22)/.09)**2)
            color = mix(color, ink, ramp(u, .748, .995) * ramp(bow, .13, .67))
        else:
            xc = mix(x0, x1+1.71, u) + .5*np.sin(np.pi*u)
            color = mix(rim*.96, tone*.82, ramp(u, .11, 1))
        # Manter volume sobre a concavidade da órbita também nas
        # interpolações lineares entre as duas poses do glTF.
        xc = max(xc, skin + (1.26 + 1.28*(1-u) if upper else 1.47))
        if upper:
            xc += .74*ramp(t, .49, .76)*np.sin(np.pi*u)
            xc = mix(x0-.16, xc, ramp(u, 0, .27))
            blend = .16 + (.58 if side < 0 else .12)*(1-ramp(t, .11, .41))
        else:
            xc = mix(skin-.12, xc, ramp(u, 0, .42))
            blend = .4
        xc = mix(skin-.3, xc, ramp(bow, 0, .34))
        lid = np.array([1, side*(.66*t-.18), .25-u*.57 if upper else .22])
        n = mix(normal, lid, mix(blend, 1, ramp(u, .07, .5)))
        yield (xo+.025*(xc-x1), y, zo+.025*(zc-end)), (xc, y, zc), n/np.linalg.norm(n), color


def strip(face, side, upper):
    columns = [column(face, side, upper, t) for t in np.linspace(0, 1, COLS)]
    data = np.array(list(zip(*columns, strict=True)))
    # Suavizar o relevo dos triângulos e a cor obtida do JPEG, mantendo
    # as alturas amostradas. Cada ponto tem Basis, piscar, normal e RGB.
    for part in (data[:, :, 3], data[:, :, 2], data[:, :, 0, :1], data[:, :, 1, :1]):
        for _ in range(10):
            part[:, 1:-1] = .25*(part[:, :-2]+2*part[:, 1:-1]+part[:, 2:])

    # Revalidar a folga em repouso após a suavização. Espalhar cada
    # correção pela coluna inteira para não marcar a linha de cílios.
    rest = data[:, :, 0]
    rest[:, :10, 0] -= np.linspace(.65, 0, 10)
    rest[:, -10:, 0] -= np.linspace(0, .65, 10)
    excess = np.array([[x-face.hit(y, z)[0].x+.18 for x, y, z in row] for row in rest]).max(0)
    bounds = np.maximum.reduce([np.roll(excess, j)-.005*j*j for j in range(-8, 9)])
    rest[:, :, 0] -= np.maximum(0, bounds)
    return data


def build(face):
    points, tris, uv, atlas = [], [], [], []
    # Replicar as bordas do atlas para a filtragem não misturar os cílios
    # de uma faixa com a pele da próxima.
    pad = 4
    height = 2*(len(UPPER) + len(LOWER) + 4*pad)
    for side in (-1, 1):
        for upper in (True, False):
            data = strip(face, side, upper)
            atlas.extend([data[0, :, 3]]*pad)
            # Um único vértice em cada canto, compartilhado pelas fileiras.
            first = len(points)
            for i, row in enumerate(data):
                ids = []
                for j, point in enumerate(row):
                    if i and j in (0, COLS-1):
                        ids.append(first+j)
                        continue
                    ids.append(len(points))
                    points.append(point)
                    uv.append(((j+.5)/COLS, (len(atlas)+.5)/height))
                atlas.append(row[:, 3])
                if i:
                    for j in range(COLS-1):
                        a, b, c, d = prev[j], prev[j+1], ids[j+1], ids[j]
                        for tri in ((a, b, c), (a, c, d)):
                            if len(set(tri)) == 3:
                                tris.append(tri[::-1] if (side > 0) == upper else tri)
                prev = ids
            atlas.extend([atlas[-1]]*pad)
    data = np.asarray(points)
    data[:, 2] /= np.linalg.norm(data[:, 2], axis=1, keepdims=True)
    mesh = bpy.data.meshes.new('Palpebras')
    mesh.from_pydata(data[:, 0]/1000, [], tris)
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name='piscar')
    key.data.foreach_set('co', (data[:, 1]/1000).astype('f').ravel())
    return obj, tris, data[:, 2], uv, np.array(atlas)


def png(rgb):
    def chunk(tag, content):
        return (struct.pack('>I', len(content)) + tag + content
                + struct.pack('>I', zlib.crc32(tag+content)))
    h, w = rgb.shape[:2]
    header = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
    raw = b''.join(b'\0'+row.tobytes() for row in np.clip(rgb, 0, 255).astype('B'))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def append_glb(obj, tris, normals, uv, colors):
    raw = SOURCE.read_bytes()
    size = struct.unpack_from('<I', raw, 12)[0]
    g = json.loads(raw[20:20+size])
    buf = bytearray(raw[28+size:])

    def view(content, **fields):
        g['bufferViews'].append(dict(buffer=0, byteOffset=len(buf), byteLength=len(content), **fields))
        buf.extend(content)
        buf.extend(b'\0'*(-len(buf) % 4))
        return len(g['bufferViews'])-1

    def accessor(values, kind='f', position=False):
        ar = np.asarray(values, dtype=kind)
        a = dict(componentType={'f':5126, 'B':5121, 'H':5123}[kind], count=len(ar),
                 type='SCALAR' if ar.ndim == 1 else 'VEC'+str(ar.shape[1]),
                 bufferView=view(ar.tobytes(), target=34963 if ar.ndim == 1 else 34962))
        if position:
            a.update(min=ar.min(0).tolist(), max=ar.max(0).tolist())
        g['accessors'].append(a)
        return len(g['accessors'])-1

    def gltf(v):
        return v[:, [0, 2, 1]] * [1, 1, -1]

    keys = obj.data.shape_keys.key_blocks
    base, closed = [gltf(np.array([v.co[:] for v in k.data])) for k in keys]
    names = [g['nodes'][i]['name'] for i in g['skins'][0]['joints']]
    # A região dos dois olhos no v4 acompanha integralmente a cabeça.
    joint = names.index('J_Bip_C_Head')
    attrs = dict(POSITION=accessor(base, position=True), NORMAL=accessor(gltf(normals)),
                 TEXCOORD_0=accessor(uv), JOINTS_0=accessor([[joint,0,0,0]]*len(base), 'B'),
                 WEIGHTS_0=accessor([[1,0,0,0]]*len(base)))
    g['images'].append(dict(name=obj.name, bufferView=view(png(colors)), mimeType='image/png'))
    g['textures'].append(dict(source=len(g['images'])-1))
    pbr = dict(baseColorTexture=dict(index=len(g['textures'])-1), metallicFactor=0, roughnessFactor=.88)
    g['materials'].append(dict(name='palpebras', pbrMetallicRoughness=pbr))
    prim = dict(attributes=attrs, indices=accessor(np.ravel(tris), 'H'), material=len(g['materials'])-1,
                targets=[dict(POSITION=accessor(closed-base, position=True))])
    g['meshes'].append(dict(name=obj.name, primitives=[prim], weights=[0],
                            extras=dict(targetNames=[keys[1].name])))
    g['nodes'].append(dict(name=obj.name, mesh=len(g['meshes'])-1, skin=0))
    arm = next(n for n in g['nodes'] if n['name'] == 'Armature')
    arm['children'].append(len(g['nodes'])-1)
    g['buffers'][0]['byteLength'] = len(buf)
    doc = json.dumps(g, separators=(',', ':')).encode()
    doc += b' '*(-len(doc) % 4)
    TARGET.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28+len(doc)+len(buf), len(doc), b'JSON')
                       + doc + struct.pack('<I4s', len(buf), b'BIN\0') + buf)


def main():
    scene = bpy.data.scenes.new('Piscar')
    bpy.context.window.scene = scene
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    arm = next(o for o in scene.objects if o.type == 'ARMATURE')
    arm.data.pose_position = 'REST'
    body = next(o for o in scene.objects if o.name.startswith('tripo_node'))
    append_glb(*build(Face(body.data)))
    print(TARGET)


if __name__ == '__main__':
    main()

