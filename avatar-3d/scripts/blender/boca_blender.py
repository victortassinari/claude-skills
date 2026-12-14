# Blender em segundo plano. Reconstrói avatar-v3.glb a partir da malha original em repouso.
# Eixos no Blender: +X é a frente do rosto, +Y a lateral, +Z para cima.
from pathlib import Path
import bpy, bmesh, math
import numpy as np
from mathutils import Vector

RAIZ = Path(__file__).resolve().parents[1] / "public"
ENTRADA = str(RAIZ / "avatar-v2.glb")
SAIDA = str(RAIZ / "avatar-v3.glb")

# linha entre os lábios, medida na textura: (y, z)
# medida com o boneco em pose de repouso (em pose de animação a cabeça sai do lugar)
LINHA = [(-.02367, .84213), (-.01733, .84033), (-.0100, .83947), (-.00333, .8392),
         (.00467, .83987), (.01133, .84053), (.01933, .8420)]
YE, YD = -.0232, .0188
YC, MEIA = (YE + YD) / 2, (YD - YE) / 2
COEF = np.polyfit(*zip(*LINHA), 3)
Z0 = .840


def linha(y):
    return float(np.polyval(COEF, min(max(y, YE - .006), YD + .006)))


def suave(a, b, v):
    t = min(max((v - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


cena = bpy.data.scenes.new("Boca")
bpy.context.window.scene = cena
bpy.ops.import_scene.gltf(filepath=ENTRADA, merge_vertices=True)
obj = next(o for o in cena.objects if o.name.startswith("tripo_node"))
arm = next(o for o in cena.objects if o.type == 'ARMATURE')
arm.data.pose_position = 'REST'
malha = obj.data

# Guarde as normais originais em coordenadas da malha. O BMesh
# interpola esse atributo nos cortes, inclusive nas costuras de UV.
normais = malha.attributes.new("normal_original", 'FLOAT_VECTOR', 'CORNER')
valores = np.empty(len(malha.loops) * 3, dtype=np.float32)
malha.corner_normals.foreach_get("vector", valores)
normais.data.foreach_set("vector", valores)
bm = bmesh.new()
bm.from_mesh(malha)


def na_boca(f, folga=0.0):
    c = f.calc_center_median()
    return c.x > .05 and YE - .010 - folga < c.y < YD + .010 + folga and .821 - folga < c.z < .853 + folga


# 1. mais triângulos em volta da boca e no queixo
arestas = list({e for f in bm.faces if na_boca(f, .004) for e in f.edges})
bmesh.ops.subdivide_edges(bm, edges=arestas, cuts=5, use_grid_fill=True)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])

# 2. endireita a linha dos lábios, corta num plano e devolve a curva
camada = bm.verts.layers.float.new("desvio")
tortos = [v for v in bm.verts if v.co.x > .04 and YE - .03 < v.co.y < YD + .03 and .77 < v.co.z < .91]
for v in tortos:
    v[camada] = linha(v.co.y) - Z0
    v.co.z -= v[camada]


def cortar(co, no, filtro):
    faces = [f for f in bm.faces if filtro(f)]
    geom = list({x for f in faces for x in (*f.verts, *f.edges)}) + faces
    return bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, dist=1e-7)


def perto(f):
    c = f.calc_center_median()
    return c.x > .05 and abs(c.z - Z0) < .008 and YE - .008 < c.y < YD + .008


for y in (YE, YD):
    cortar((0, y, 0), (0, 1, 0), perto)
cortado = cortar((0, 0, Z0), (0, 0, 1), perto)
corte = [e for e in cortado["geom_cut"] if isinstance(e, bmesh.types.BMEdge)
         and YE < (e.verts[0].co.y + e.verts[1].co.y) / 2 < YD]
bmesh.ops.split_edges(bm, edges=corte)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])

# Classifica pela face incidente em cada aresta aberta. Nos cantos o mesmo
# vértice pertence aos dois lados. Nem todo ponto perto do plano é borda.
bordas = {1: set(), -1: set()}
for e in bm.edges:
    if e.is_boundary and all(v.co.x > .05 and abs(v.co.z - Z0) < 2e-7
                             and YE - 1e-7 <= v.co.y <= YD + 1e-7 for v in e.verts):
        lado = 1 if e.link_faces[0].calc_center_median().z > Z0 else -1
        bordas[lado].update(e.verts)
assert len(bordas[1] & bordas[-1]) == 2
borda = {s: sorted(vs, key=lambda v: v.co.y) for s, vs in bordas.items()}
assert [v.co.y for v in borda[1]] == [v.co.y for v in borda[-1]]
print('Pares de vértices nos lábios:', len(borda[1]))
inferiores = {v for v in bm.verts if v.co.z < Z0} | bordas[-1]
inferiores -= bordas[1]
for v in bm.verts:
    v.co.z += v[camada]


# Uma pequena textura com rampas de cor dá profundidade até sob luz ambiente.
# Os UVs expressam a oclusão local (comissuras, fundo e laterais da arcada).
paleta = [
    [(31, 9, 15), (85, 27, 29), (146, 65, 56)],      # mucosa
    [(68, 40, 34), (179, 155, 135), (246, 235, 214)],  # esmalte
    [(61, 13, 24), (142, 46, 56), (215, 101, 100)],    # língua
]
mapa = bpy.data.images.new('Boca', width=128, height=96, alpha=False)
pixels = []
for cores in paleta:
    faixa_cor = []
    for t in np.linspace(0, 1, 128):
        rgb = [np.interp(t, [0, .5, 1], canal) / 255 for canal in zip(*cores)]
        faixa_cor.extend([*rgb, 1])
    pixels.extend(faixa_cor * 32)
mapa.pixels[:] = pixels
mapa.pack()


def material(nome, rugosidade):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nodes = m.node_tree.nodes
    p = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    p.inputs['Roughness'].default_value = rugosidade
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = mapa
    nodes.active = tex
    m.node_tree.links.new(tex.outputs[0], p.inputs['Base Color'])
    if nome == "boca_interior":
        p.inputs['Specular IOR Level'].default_value = 0
    m.use_backface_culling = False
    malha.materials.append(m)
    return len(malha.materials) - 1


BOCA = material("boca_interior", .91)
DENTES = material("boca_dentes", .55)
LINGUA = material("boca_lingua", .72)
uv = bm.loops.layers.uv.active
pesos = bm.verts.layers.deform.active
cores = {}
movel = {}
parede = {}


def novo(co, luz, movimento=0, ref=None):
    # A pele não acompanha apenas o osso da cabeça. Copiar seus pesos
    # evita que a cavidade deslize quando o pescoço gira.
    v = bm.verts.new(co)
    if ref is None:
        ref = min(borda[1], key=lambda a: abs(a.co.y - v.co.y))
    for grupo, peso in ref[pesos].items():
        v[pesos][grupo] = peso
    cores[v] = luz
    movel[v] = movimento
    return v


def face(vs, mat):
    f = bm.faces.new(vs)
    f.material_index = mat
    f.smooth = True
    for loop in f.loops:
        loop[uv].uv = (.02 + .96 * cores[loop.vert], (mat - .5) / 3)


def faixa(a, b, mat, fechar=False):
    for i in range(0 if fechar else 1, len(a)):
        face((a[i-1], a[i], b[i]), mat)
        face((a[i-1], b[i], b[i-1]), mat)


# Anéis completos, da linha do corte até o fundo. A primeira volta coincide
# com a pele. A seção arredondada vira para dentro antes de abrir a cavidade.
contorno = [(v, 1) for v in reversed(borda[1])] + [(v, -1) for v in borda[-1][1:-1]]
anterior = None
for recuo, altura, luz, seguir in [
        (0, 0, .80, 1), (.35, .08, .92, 1), (.85, .27, .96, 1),
        (1.45, .74, .85, .99), (2.3, 1.65, .31, .95),
        (4, 5, .08, .77), (10, 8, .01, .32), (18, 7, .02, 0)]:
    anel = []
    for ref, lado in contorno:
        x, y, z = ref.co
        u = (y - YC) / MEIA
        p = math.sqrt(max(0, 1 - u*u)) if ref not in bordas[1] & bordas[-1] else 0
        co = (x - recuo / 1000, y + .00016 * recuo * u,
              z + altura * p * lado * (.001 if lado > 0 else .00145))
        v = novo(co, luz * (.24 + .76 * p), ref=ref)
        rolo = .00135 * p * suave(0, 1.5, recuo) * (1 - suave(1.5, 4, recuo))
        parede[v] = (ref, seguir, rolo * (1.45 if lado < 0 else -.64))
        anel.append(v)
    if anterior:
        faixa(anterior, anel, BOCA, True)
    anterior = anel
fundo = novo((.056, YC, .837), .025, .4)
for i in range(len(anel)):
    face((anel[i-1], anel[i], fundo), BOCA)


# Arcadas contínuas, com incisivos maiores. O esmalte curva para trás
# nas divisões e na borda de corte, sem os vãos de uma fileira de placas.
def arcada(superior):
    limites = [0, 4.45, 8.15, 11.55, 15, 18] if superior else [0, 3.5, 6.9, 10.3, 13.7, 17]
    secao = [(-.5, 5, .44), (0, 2.2, .86), (0, .65, 1),
             (-.11, .18, .98), (-.37, 0, .86), (-.82, .09, .61), (-1.45, 1.65, .24)]
    anterior = None
    for sinal in (-1, 1):
        for a, b in zip(limites, limites[1:]):
            for t in (0, .045, .14, .35, .65, .86, .955, 1):
                if anterior and t == 0:
                    continue
                l = (a + (b - a) * t) * .001
                u = l / MEIA
                canto = (2*t - 1) ** 8
                x = .0784 - .0128*u*u - .00019*canto
                z = .83765 + .0029*u*u + .00018*canto
                luz = (.98 - .16*canto) * (1 - .84*suave(.21, .88, u))
                if not superior:
                    x -= .00145
                    z = .8371 + .002*u*u - .00015*canto
                    luz *= .59
                atual = [novo((x + dx*.001, YC + sinal*l, z + dz*(.001 if superior else -.001)),
                              luz*k, 0 if superior else .92) for dx, dz, k in secao]
                if anterior:
                    if superior != (sinal > 0):
                        faixa(atual, anterior, DENTES)
                    else:
                        faixa(anterior, atual, DENTES)
                anterior = atual
        anterior = None


arcada(True)
arcada(False)

# Dorso da língua, com sulco central e a ponta atrás dos incisivos inferiores.
anterior = None
dorso = []
for x, z, luz, q in [(75, 830, .32, .75), (75, 834, .65, .65), (73.5, 836.1, .87, .44),
                     (71, 836.8, .83, .37), (68, 836.4, .58, .38), (63, 834, .21, .36), (59, 829, .04, .3)]:
    atual = []
    for u in np.linspace(-1, 1, 41):
        sulco = math.exp(-(u / .14)**2)
        atual.append(novo(((x - 6*u*u)*.001, YC + .0135*u, (z - 3.7*u*u - .35*sulco)*.001),
                          luz*(1 - .83*u*u - .12*sulco), q))
    dorso.extend(atual)
    if anterior:
        faixa(anterior, atual, LINGUA)
    anterior = atual

bm.verts.index_update()
lingua = {v.index for v in dorso}
baixo = {v.index for v in inferiores}
interno = {v.index: q for v, q in movel.items()}
anel_labio = {v.index: (ref.index, k, rolo) for v, (ref, k, rolo) in parede.items()}
bm.verts.layers.float.remove(camada)
bm.to_mesh(malha)
bm.free()
bpy.context.view_layer.objects.active = obj
if malha.has_custom_normals:
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
for p in malha.polygons:
    p.use_smooth = True
normais = malha.attributes["normal_original"]
restauro = [n.vector.normalized() for n in normais.data]
malha.attributes.remove(normais)
# Um vetor zero usa a normal natural da geometria nova no interior.
malha.normals_split_custom_set(restauro)


# Poses completas, misturadas como combinação convexa pelo controlador.
# Distâncias em milímetros do modelo. A mandíbula é comum à barba, aos
# dentes inferiores e à base da língua. Só o tecido perto da boca articula.
obj.shape_key_add(name="Basis", from_mix=False)
pele = [v for v in malha.vertices if v.index not in interno and
        v.co.x > .015 and .772 < v.co.z < .866 and abs(v.co.y - YC) < .062]


def formato(nome, cima, desce, mandibula, largura, avanco, canto, raio=1):
    chave = obj.shape_key_add(name=nome, from_mix=False)
    dados = chave.data
    abertura = {}
    arredondada = nome in ('redonda', 'bico')
    for v in pele:
        x, y, z = v.co
        u = (y - YC) / MEIA
        a = abs(u)
        d = (linha(y) - z) * 1000
        inferior = v.index in baixo
        # Em O/U a abertura termina antes da comissura. Arredonde também
        # o gradiente ao redor dela para não formar um vinco na bochecha.
        r = a / raio
        p = max(0, 1 - r*r)**.84
        if arredondada:
            p = .72 * max(0, 1 - r*r)**.72 + .28 * (1 - suave(0, 1.08, r))
        abertura[v.index] = (cima + desce) * p
        frente = suave(.030, .066, x)
        # Transição até o pescoço, com recuo maior na ponta do queixo.
        q = frente * suave(.778, .805, z) * (1 - suave(.013, .058, abs(y - YC)))
        q *= suave(-5, 20, d)
        dy = largura * u * (1 - suave(.67, 1.97, a))
        dz = canto * min(1, a)**1.65 * (1 - suave(1, 1.95, a))
        dz += (-desce if inferior else cima) * p
        if arredondada:
            dz -= 3.65 * suave(.11, 1.23, r) * (1 - suave(raio, 1.65, a))
        dx = avanco * max(0, 1 - (a / 1.45)**2)**1.5 - .48 * dy * u
        if inferior and nome != "selada":
            dx += p * (.09 * desce - .16 * mandibula + .14 * desce * math.sin(math.pi * suave(0, 7, d)))
            if nome == 'labiodental':
                dx -= 3.9 * p * (1 - suave(.5, 6, d))
        k = frente * (1 - suave(1, 23 if inferior else 11, abs(d)))
        k *= 1 - suave(1.7, 2.1, a)
        recuo = (.16 + .21 * suave(8, 40, d)) * mandibula
        dados[v.index].co += Vector((dx*k - recuo*q*(1-k), dy*k,
                                     dz*k - mandibula*q*(1-k))) * .001

    for i, q in interno.items():
        if i in anel_labio:
            ref, k, rolo = anel_labio[i]
            desloc = dados[ref].co - malha.vertices[ref].co
            dados[i].co += desloc * k
            dados[i].co.z += rolo * suave(0, 6, abertura[ref])
            q = (1-k) * .42
        if nome == 'lingual' and i in lingua:
            x, y, z = malha.vertices[i].co
            ponta = suave(.066, .074, x) * (1 - suave(.002, .011, abs(y - YC)))
            dados[i].co.z += .0036 * ponta * suave(.830, .835, z)
        dados[i].co += Vector((-.19, 0, -1)) * (.001 * mandibula * q)


#                        cima  baixo  mandíbula  largura  avanço  cantos  raio
formato('aberta',        1.85, 11.3,    9.0,     -1.3,     .55,  -1.55)
formato('media',         2.10,  5.8,    4.6,      1.55,   -.18,    .30)
formato('larga',         1.75,  2.6,    2.4,      2.85,   -.55,   1.15)
formato('redonda',        .25, 10.5,    7.5,     -5.6,    3.6,    -.85, .72)
formato('bico',          -1.1,  6.70,   4.6,     -6.8,    4.5,    -.70, .56)
formato('selada',         .50,  -.5,     .5,      -.95,    .85,   -.25)
formato('labiodental',   1.10,  1.40,   2.3,     -1.10,     .20,   -.40, .80)
formato('lingual',        .90,  4.60,   3.2,       .30,     .05,   -.20)

bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
arm.select_set(True)
bpy.ops.export_scene.gltf(filepath=SAIDA, use_selection=True, use_active_scene=True, export_format='GLB', export_morph=True,
                          export_morph_normal=True, export_image_format='AUTO')
print("exportado", SAIDA, len(malha.vertices), "vértices")
