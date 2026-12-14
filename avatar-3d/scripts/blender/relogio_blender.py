"""Blender 5.2 -b --factory-startup --python-exit-code 1 -P ferramentas/relogio_blender.py

Parte do v3 em repouso. Dimensões em milímetros do modelo, eixos glTF.
Mantém o GLB original como base para não recodificar atlas, rig e animação.
"""
from pathlib import Path
from math import sin, cos, atan2, pi
from collections import Counter
import json
import struct
import zlib
import bpy
import numpy as np

PUBLIC = Path(__file__).resolve().parents[1] / 'public'
SOURCE = PUBLIC / 'avatar-v3.glb'
TARGET = PUBLIC / 'avatar-v4.glb'
ARM, HAND = 11, 12
# X local do relógio segue o braço esquerdo, Z sai do dorso.
BASIS = np.array([[.105, 0, -1], [-1, 0, -.105], [0, 1, 0]])
BASIS /= np.linalg.norm(BASIS, axis=1)[:, None]
CENTER = np.array([-36.7, 734.5, -335.])


def pad(data, fill=b'\0'):
    return data + fill * (-len(data) % 4)


class Glb:
    def __init__(self):
        raw = SOURCE.read_bytes()
        size = struct.unpack_from('<I', raw, 12)[0]
        self.g = json.loads(raw[20:20+size])
        self.data = []
        for view in self.g['bufferViews']:
            start = 28 + size + view.get('byteOffset', 0)
            self.data.append(raw[start:start+view['byteLength']])
        self.body = self.g['meshes'][0]['primitives'][0]
        self.parts = []

    def view(self, data, **fields):
        self.data.append(data)
        self.g['bufferViews'].append(dict(buffer=0, **fields))
        return len(self.data)-1

    def read(self, i):
        a = self.g['accessors'][i]
        return np.frombuffer(self.data[a['bufferView']], {5121:'B', 5123:'H', 5126:'f'}[
            a['componentType']]).reshape(a['count'], -1)

    def add(self, array, name):
        dtype = {'indices':'H', 'JOINTS_0':'B'}.get(name, 'f')
        ar = np.asarray(array, dtype=dtype)
        indices = name == 'indices'
        if indices:
            ar = ar.ravel()
        view = self.view(ar.tobytes(), target=34963 if indices else 34962)
        a = dict(bufferView=view, componentType={'H':5123, 'B':5121, 'f':5126}[dtype],
                 count=len(ar), type='SCALAR' if indices else 'VEC'+str(ar.shape[1]))
        if name == 'POSITION':
            a.update(min=ar.min(0).tolist(), max=ar.max(0).tolist())
        self.g['accessors'].append(a)
        return len(self.g['accessors'])-1

    def trim(self, faces):
        # Compactar inclusive os índices esparsos das normais de cada visema.
        kept, idx = np.unique(faces, return_inverse=True)
        old_count = len(self.read(0))
        remap = np.full(old_count, -1)
        remap[kept] = np.arange(len(kept))
        for i in self.body['attributes'].values():
            a = self.g['accessors'][i]
            data = self.read(i)[kept]
            self.data[a['bufferView']] = data.tobytes()
            a['count'] = len(kept)
            if 'min' in a:
                a.update(min=data.min(0).tolist(), max=data.max(0).tolist())
        ix = self.g['accessors'][self.body['indices']]
        ix['count'] = faces.size
        self.data[ix['bufferView']] = idx.astype('H').tobytes()
        for target in self.body['targets']:
            for kind, i in target.items():
                a = self.g['accessors'][i]
                a['count'] = len(kept)
                s = a['sparse']
                assert s['indices']['componentType'] == 5123
                vi, vv = (s[k]['bufferView'] for k in ('indices','values'))
                ids = remap[np.frombuffer(self.data[vi], 'H')]
                ok = ids >= 0
                assert kind != 'POSITION' or ok.all()
                self.data[vi] = ids[ok].astype('H').tobytes()
                self.data[vv] = np.frombuffer(self.data[vv], 'f').reshape(-1,3)[ok].tobytes()
                s['count'] = int(ok.sum())
        print('Vértices retirados:', old_count-len(kept))

    def part(self, name, pos, faces, rough, metal=0, weights=None, joints=None,
             colors=None, tex=None, normals=None):
        pos = np.asarray(pos, 'f')
        if normals is None:
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(pos*1000, [], faces)
            mesh.update()
            normals = np.array([v.normal[:] for v in mesh.vertices])
            bpy.data.meshes.remove(mesh)
        if joints is None:
            joints = np.tile([ARM,0,0,0], (len(pos),1))
            weights = np.tile([1,0,0,0], (len(pos),1))
        attrs = dict(POSITION=pos, NORMAL=normals, JOINTS_0=joints, WEIGHTS_0=weights)
        pbr = dict(metallicFactor=metal, roughnessFactor=rough)
        mat = dict(name=name, pbrMetallicRoughness=pbr)
        if colors is not None:
            attrs['COLOR_0'] = colors
        if tex is not None:
            attrs['TEXCOORD_0'] = tex
            self.g['images'].append(dict(bufferView=self.view(dial()), mimeType='image/png', name='Movimento'))
            self.g['textures'].append(dict(source=len(self.g['images'])-1))
            ref = dict(index=len(self.g['textures'])-1)
            pbr.update(baseColorTexture=ref, baseColorFactor=[.075,.075,.075,1])
            mat['extensions'] = {'KHR_materials_specular': {'specularFactor': .38}}
            mat.update(emissiveTexture=ref, emissiveFactor=[.95,.95,.95])
        self.g['materials'].append(mat)
        self.parts.append(dict(attributes={k:self.add(v,k) for k,v in attrs.items()},
                               indices=self.add(faces,'indices'), material=len(self.g['materials'])-1))

    def save(self):
        g = self.g
        g['meshes'].append(dict(name='Pulso', primitives=self.parts))
        g['nodes'].append(dict(mesh=len(g['meshes'])-1, skin=0, name='Pulso'))
        arm = next(n for n in g['nodes'] if n['name']=='Armature')
        arm['children'].append(len(g['nodes'])-1)
        buf = bytearray()
        for item, view in zip(self.data, g['bufferViews'], strict=True):
            view.update(byteOffset=len(buf), byteLength=len(item))
            buf.extend(pad(item))
        g['buffers'][0]['byteLength'] = len(buf)
        doc = pad(json.dumps(g, separators=(',',':')).encode(), b' ')
        TARGET.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28+len(doc)+len(buf), len(doc),
                                       b'JSON') + doc + struct.pack('<I4s',len(buf),b'BIN\0') + buf)


def linear(rgb):
    x = np.asarray(rgb)/255
    return np.where(x < .04045, x/12.92, ((x+.055)/1.055)**2.4)


def repair(glb, atlas):
    # O relógio do v3 é parte da pele, sem uma superfície por baixo.
    # Recortar entre duas voltas limpas, soldando as costuras de UV só para
    # determinar a adjacência. Nenhum ponto da borda é movido.
    p, n, uv, j, w, f = map(glb.read, range(6))
    f = f.reshape(-1,3)
    s = (-p[:,2] + .105*(p[:,0]+.035))*1000
    drop = ((s>345) & (s<388))[f].any(1)
    _, reps, weld = np.unique(p, axis=0, return_index=True, return_inverse=True)
    cut = reps[weld.ravel()[f[drop]]]
    edges = [(int(a),int(b)) for face in cut for a,b in zip(face, np.roll(face,-1))]
    counts = Counter(tuple(sorted(e)) for e in edges)
    follow = {a:b for a,b in edges if counts[tuple(sorted((a,b)))]==1}
    follow_edges = set(follow.items())
    rings = []
    while follow:
        ring = []
        i = next(iter(follow))
        while i in follow:
            ring.append(i)
            i = follow.pop(i)
        assert i == ring[0]
        rings.append(ring)
    rings.sort(key=lambda r: s[r[0]])
    assert list(map(len,rings)) == [22,24]
    glb.trim(f[~drop])

    # Cor do atlas nas duas bordas, interpolada por ângulo para não
    # atravessar o desenho do relógio antigo no mapa de textura.
    pos, norm, js, ws, rgb, faces = [], [], [], [], [], []
    def vert(x, normal, joints, weights, color):
        pos.append(x)
        norm.append(normal)
        js.append(joints)
        ws.append(weights)
        rgb.append(color)
        return len(pos)-1

    def border(r, cx, cy):
        out = []
        for i in r:
            x,y,_ = p[i]*1000
            angle = atan2((y-cy)*1.2, x-cx)
            u,v = np.rint(uv[i]*4096).astype(int)
            offset = 4*((4095-v)*4096+u)
            color = linear(np.array(atlas.pixels[offset:offset+3])*255)
            out.append((angle, vert(p[i],n[i],j[i],w[i],color)))
        return out

    lo = border(rings[0], -36.7,734.5)[::-1]
    hi = border(rings[1], -30,730)
    def tint(r, t):
        a, ids = zip(*r)
        return np.array([np.interp(t,a,c,period=2*pi) for c in np.array(rgb)[list(ids)].T])

    def stitch(a,b):
        # Caminhar as duas polilinhas na mesma ordem, sem quebrar arestas antigas.
        def unroll(r):
            k = min(range(len(r)),key=lambda i:abs(r[i][0]-1.5))
            seq = r[k:]+r[:k+1]
            angles = np.unwrap([t for t,i in seq])
            return list(zip(angles,[i for t,i in seq]))
        a,b = unroll(a),unroll(b)
        i=k=0
        while i<len(a)-1 or k<len(b)-1:
            u,v = a[i][1],b[k][1]
            if k==len(b)-1 or (i<len(a)-1 and a[i+1][0]+a[i][0] < b[k+1][0]+b[k][0]):
                i+=1
                faces.append((u,v,a[i][1]))
            else:
                k+=1
                faces.append((u,v,b[k][1]))

    prev = lo
    # Seções medidas a partir do pulso livre e da raiz da mão esquerda.
    for z,cx,cy,rx,ry,h in [(350,-35.4,734.6,22.9,19.4,.07),
                             (357,-34.5,734.6,22.6,18.5,.20),
                             (364,-33.6,734.3,22.6,17.7,.40),
                             (371,-32.5,733.8,23,17.1,.61),
                             (378,-31.3,732.7,24.4,16.8,.80)]:
        row = []
        for t in np.arange(32)*pi/16:
            u,v = cos(t),sin(t)
            base = max(0,(z-364)/14)
            thumb = base**2 * max(0,u)**3
            x = cx + rx*u + 2.4*thumb
            y = cy + ry*v - .85*u - 2.6*thumb + 1.7*base*u
            pt = np.array([x,y,-z+.105*(x+35)])/1000
            normal = np.array([u/ rx, v/ry,0])
            normal /= np.linalg.norm(normal)
            normal[2] = -.11+.16*base+.10*u
            normal /= np.linalg.norm(normal)
            mix = (z-340)/52
            color = tint(lo,t)*(1-mix)+tint(hi,t)*mix
            row.append((t,vert(pt,normal,[ARM,HAND,0,0],[1-h,h,0,0],color)))
        stitch(prev,row)
        prev = row
    stitch(prev,hi)
    # As arestas de contorno devem ter exatamente o sentido das faces
    # removidas. Dentro da faixa, cada lado precisa de um par oposto.
    links = Counter((a,b) for tri in faces for a,b in zip(tri, np.roll(tri,-1)))
    boundary = {e for e in links if e[::-1] not in links}
    original = rings[0]+rings[1]
    assert {(original[a],original[b]) for a,b in boundary} == set(follow_edges)
    assert max(links.values()) == 1
    glb.part('Pulso • pele',pos,faces,.88,weights=ws,joints=js,colors=rgb,normals=norm)

def dial():
    """Desenho vetorial próprio rasterizado em RGB, UV com origem no alto."""
    h,w = 448,384
    y,x = np.mgrid[:h,:w].astype(float)
    x = (x+.5)*32/w-16
    y = (y+.5)*38/h-19
    glow = np.exp(-((x+12)**2+(y+20)**2)/165)
    pic = np.array([5,8,13])+glow[...,None]*[31,37,43]

    def ink(dist, color):
        fade = np.clip(.5-dist*11,0,1)[...,None]
        pic[:] += (color-pic)*fade

    def line(x1,y1,x2,y2,r,color):
        dx,dy = x2-x1,y2-y1
        t = np.clip(((x-x1)*dx+(y-y1)*dy)/(dx*dx+dy*dy),0,1)
        ink(np.hypot(x-x1-t*dx,y-y1-t*dy)-r,color)

    white = [249,253,255]
    line(-11.8,-10.3,-10,-11.65,.8,white)
    line(-10,-11.65,-10,-5.2,.845,white)
    for cx in (-5.24,3.98):
        dx = np.abs(x-cx)-.12
        dy = np.abs(y+8.4)-1.25
        ink(np.abs(np.hypot(dx.clip(0),dy.clip(0))-1.95)-.78,white)
    for cy in (-10.05,-6.9):
        ink(np.hypot(x+.55,y-cy)-.83,white)
    ink(abs(np.hypot(x-10.42,y+9.55)-2.04)-.76,white)
    line(12.46,-9.55,12.46,-7.65,.76,white)
    t = np.arctan2(y+7.65,x-10.01)
    ink(np.where((t>0)&(t<2.20),abs(np.hypot(x-10.01,y+7.65)-2.45),9)-.76,white)
    ink(np.hypot(x-8.57,y+5.67)-.76,white)

    py = y-6.35
    angle = np.arctan2(x,-py)%(2*pi)
    for radius,progress,c1,c2 in [
            (8.22,.84,[239,22,69],[255,62,142]),
            (5.51,.68,[117,236,31],[194,255,20]),
            (2.82,.78,[7,175,250],[39,249,232])]:
        stop = progress*2*pi
        r = np.hypot(x,py)
        tip = np.hypot(x-radius*sin(stop),py+radius*cos(stop))
        start = np.hypot(x,py+radius)
        ink(abs(r-radius)-1.17,np.array(c1)*.245)
        d = np.where(angle<stop, abs(r-radius),np.minimum(start,tip))
        frac = np.where((angle>stop)&(start<tip),0,np.minimum(angle/stop,1))
        ink(d-1.17,c1+frac[...,None]*(np.subtract(c2,c1)))
        cy = 6.35-radius
        arrow = [10,18,24]
        if radius > 7:
            line(-.64,cy,.63,cy,.14,arrow)
        elif radius < 4:
            line(0,cy-.62,0,cy+.62,.14,arrow)
        for sign in (-1,1):
            if radius > 7:
                line(.1,cy+sign*.48,.64,cy,.135,arrow)
            elif radius > 4:
                for offset in (-.67,.08):
                    line(offset,cy+sign*.48,offset+.54,cy,.135,arrow)
            else:
                line(sign*.46,cy-.05,0,cy-.62,.135,arrow)
    # Reflexo muito suave junto à curva do cristal.
    edge = np.hypot(np.maximum(abs(x)-5.9,0),np.maximum(abs(y)-8.9,0))
    pic += (np.exp(-((edge-9.55)/.36)**2)*np.clip(.34-.03*y-.025*x,0,1))[...,None]*[54,62,74]
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    raw = b''.join(b'\0'+row.tobytes() for row in np.clip(pic,0,255).astype('B'))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b''))


def rounded(a,b,r,steps=10):
    # Retângulo arredondado em sentido anti-horário, a e b são semieixos.
    return [(sx*(a-r)+r*cos(t),sy*(b-r)+r*sin(t))
            for k,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
            for t in np.linspace(k*pi/2,(k+1)*pi/2,steps+1)]


class Surface:
    def __init__(self):
        self.points, self.faces, self.colors = [], [], []

    def row(self, points, color):
        start = len(self.points)
        self.points.extend(points)
        self.colors.extend([linear(color)]*(len(self.points)-start))
        return list(range(start,len(self.points)))

    def join(self, a, b):
        assert len(a)==len(b)
        for i in range(len(a)):
            self.faces.extend([(a[i-1],a[i],b[i]),(a[i-1],b[i],b[i-1])])

    def cap(self, row, reverse=False):
        center = np.mean([self.points[i] for i in row],axis=0)
        self.points.append(center)
        self.colors.append(self.colors[row[0]])
        k = len(self.points)-1
        for i in range(len(row)):
            self.faces.append((row[i],row[i-1],k) if reverse else (row[i-1],row[i],k))

    def loft(self, rows):
        prev = None
        for points,color in rows:
            r = self.row(points,color)
            if prev is None:
                self.cap(r, True)
            else:
                self.join(prev,r)
            prev = r
        self.cap(prev)

    def finish(self, glb, label, rough, metal=0, glass=False):
        xyz = np.array(self.points)
        uv = xyz[:,:2]/[32,-38]+.5 if glass else None
        if label != 'Silicone':
            # Inclinação da caixa acompanha a conicidade do braço.
            a = .109
            xyz[:,[0,2]] = (xyz[:,[0,2]]-[0,26])@np.array([[cos(a),-sin(a)],
                                                           [sin(a),cos(a)]])+[0,26]
        glb.part('Relógio • '+label,(xyz@BASIS+CENTER)/1000,self.faces,rough,metal,
                 colors=None if glass else self.colors,tex=uv)


def casing(glb):
    alloy, crystal = Surface(), Surface()
    dark, graphite, highlight = (29,32,40),(73,79,88),(132,141,155)
    def layer(inset,z):
        return [(x,y,z) for x,y in rounded(16.9-inset,19.9-inset,10.2-inset)]
    alloy.loft((layer(r,z),c) for r,z,c in [
        (4.5,22.55,dark),(3.4,22.63,dark),(2.2,23.04,graphite),(1.1,23.67,graphite),
        (.38,24.55,graphite),(.07,25.44,graphite),(0,26.65,graphite),
        (.08,27.63,graphite),(.30,28.4,(91,98,108)),(.67,29,highlight),
        (1.04,29.27,graphite),(1.16,29.29,dark),(1.37,29.29,dark)])
    crystal.loft((layer(r,z),dark) for r,z in [
        (1.28,29.24),(1.31,29.59),(1.45,29.96),(1.73,30.4),
        (2.1,30.76),(2.65,31.02),(3.36,31.17),(4.2,31.23),(5.8,31.29),(8.2,31.34)])
    # Coroa recartilhada com junta, anel de cor e miolo rebaixado.
    def wheel(x,r,tooth=0,cy=7.1,cz=26.2):
        return [(x,cy+(r+tooth*(i%2))*cos(i*pi/32),cz+(r+tooth*(i%2))*sin(i*pi/32))
                for i in range(64)]
    start = len(alloy.points)
    alloy.loft((wheel(x,r,tooth),c) for x,r,tooth,c in [
        (16.35,2.42,0,dark),(17.23,2.42,0,dark),(17.27,3.41,0,graphite),
        (17.51,3.68,.09,highlight),(17.72,3.62,.25,graphite),
        (19.22,3.62,.25,graphite),(19.44,3.6,.09,highlight),(19.6,3.4,0,highlight),
        (19.64,3.17,0,dark),(19.65,3.03,0,(246,79,40)),(19.65,2.81,0,(252,77,37)),
        (19.65,2.67,0,dark),(19.68,2.47,0,graphite),(19.7,2.12,0,graphite)])
    for i in range(start+3*64,start+5*64,2):
        alloy.colors[i] = linear((40,43,48))
    def key(x,r):
        return [(x,y-7,26.33+z) for y,z in rounded(3.98+r,r+.01,r,6)]
    alloy.loft((key(x,r),c) for x,r,c in [
        (16.06,1.62,dark),(16.96,1.62,dark),(17,1.38,dark),
        (17.24,1.31,graphite),(17.42,1.16,highlight),(17.48,1,graphite)])
    alloy.loft((wheel(x,r,cy=.9),c) for x,r,c in [
        (16.78,.54,highlight),(16.93,.55,graphite),(16.95,.47,(7,9,12))])
    alloy.finish(glb,'Grafite',.31,.66)
    crystal.finish(glb,'Cristal',.22,0,True)

def strap(glb):
    band = Surface()
    black, edge, hole = (25,28,34),(39,42,49),(9,11,15)
    # Elipse cônica com leve torção. Os extremos saem tangentes à caixa.
    def wrap(x,t,d):
        # Mais justo do lado do polegar e folga para a flexão do punho.
        d -= 1.18*max(0,-sin(t))**1.35 + .61*max(0,sin(2*t))**2*max(0,-sin(t))
        y = (25.32-.068*x+d)*sin(t)
        z = (22.65-.133*x+d)*cos(t)-.052*y
        return (x,y,z)

    def section(t,x,d):
        side = 1 if t<pi else -1
        a = min(t,2*pi-t)
        if a>=1.28:
            return wrap(x,t,d)
        q = a/1.28
        start = np.array([x,side*(16.1-.022*x*x),24.22+d-.109*x])
        end = np.array(wrap(x,side*1.28,d))
        ctrl1 = start+[0,side*6.85,-.85]
        ctrl2 = end+[0,-side*1.98,6.35]
        return start*(1-q)**3+3*ctrl1*q*(1-q)**2+3*ctrl2*q*q*(1-q)+end*q**3

    def rows():
        for t in np.linspace(0,2*pi,113):
            flare = max(0,1-min(t,2*pi-t)/1.28)**2
            pts = rounded(9.65+3.7*flare,1.37,.89,4)
            yield [section(t,x,d+1.37) for x,d in pts[::-1]],black
    band.loft(rows())

    # A ponta abotoada fica sobre a face interna da pulseira.
    def back(x,y,h):
        return wrap(x,pi+y/26,h)
    def flap(r,h):
        return [back(x,y+2,h) for x,y in rounded(9.25-r,10.4-r,5.2-r)]
    band.loft((flap(r,h),c) for r,h,c in [
        (.5,2.18,hole),(0,2.79,black),(.14,3.33,black),(.45,3.64,edge),(.93,3.74,black),(2.8,3.74,black),(4.6,3.74,black)])
    def stud(y,h,r):
        return [back(r*cos(a),y+r*sin(a),h) for a in np.arange(32)*pi/16]
    band.loft((stud(4,h,r),c) for h,r,c in [
        (2.75,2.8,hole),(3.84,2.74,hole),(3.94,2.51,(93,100,110)),
        (4.22,2.33,(149,156,165)),(4.29,1.97,(102,108,117))])
    for y in (-14,-21,-28,-35):
        band.loft((stud(y,h,r),c) for h,r,c in [
            (2.46,1.62,black),(2.79,1.56,edge),(2.83,1.37,hole),(2.82,1.16,hole)])
    band.finish(glb,'Silicone',.68)


def main():
    scene = bpy.data.scenes.new('Relógio')
    bpy.context.window.scene = scene
    bpy.ops.import_scene.gltf(filepath=str(SOURCE))
    arm = next(o for o in scene.objects if o.type=='ARMATURE')
    arm.data.pose_position = 'REST'
    glb = Glb()
    names = [glb.g['nodes'][i]['name'] for i in glb.g['skins'][0]['joints']]
    assert len(glb.body['targets']) == 8
    assert names[ARM:HAND+1] == ['J_Bip_L_LowerArm','J_Bip_L_Hand']
    atlas = next(im for im in bpy.data.images if 'basecolor' in im.name)
    repair(glb,atlas)
    strap(glb)
    casing(glb)
    glb.save()
    print(TARGET)


if __name__ == '__main__':
    main()

