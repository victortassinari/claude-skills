import bpy, math, json
import numpy as np
from pathlib import Path
D = Path(__file__).parent
s = bpy.data.scenes.new("Conferir")
bpy.context.window.scene=s
bpy.ops.import_scene.gltf(filepath=str(Path.cwd()/"public"/"avatar-v3.glb"))
for x in s.objects:
    if x.type == 'ARMATURE': x.data.pose_position = 'REST'
o = next(x for x in s.objects if x.name.startswith("tripo_node"))
cam = bpy.data.cameras.new("f"); cam.type = 'ORTHO'; cam.ortho_scale = .09
c = bpy.data.objects.new("f", cam); s.collection.objects.link(c); s.camera = c
s.render.engine = 'BLENDER_WORKBENCH'; sh = s.display.shading; sh.light = 'STUDIO'; sh.show_specular_highlight=False; sh.color_type = 'TEXTURE'
N=250
s.render.resolution_x = s.render.resolution_y = N; s.view_settings.view_transform = 'Standard'
s.display.render_aa = '8'
tex=next(n.image for n in next(m for m in o.data.materials if m.name.startswith('boca_dentes')).node_tree.nodes if n.type=='TEX_IMAGE')
source=np.array(tex.pixels[:],np.float32).reshape(96,128,4)
seq=json.loads((D/'seq.json').read_text())
for nome, quadros in [('fala',[0,3,7,10,13,16,19,23,32,38,42,46,48,51,55,59,63,67,70,74,84,90,95,99,104,110,115,119,122,130,139,148]), ('rosto',[0,4,11,18,34,40,48,60,64,70,96,103,110,120,138,150])]:
    if nome=='rosto': cam.ortho_scale=.245
    cols=8
    rows=len(quadros)//cols
    folha = np.zeros((rows*N, cols*N, 4), np.float32)
    for i,f in enumerate(quadros):
        lin,col=divmod(i,cols)
        ang=-.47 if lin%2 else 0
        c.location = ((.03 if nome=='rosto' else .078)+2 * math.cos(ang), -.002 + 2 * math.sin(ang), .895 if nome=='rosto' else .832); c.rotation_euler = (math.pi/2, 0, math.pi/2 + ang)
        for k,v in zip(o.data.shape_keys.key_blocks[1:],seq[f]): k.value=v
        cor=source.copy()
        cor[32:64,:,:3]*=seq[f][8]**(1/2.2)
        tex.pixels[:]=cor.ravel()
        tex.update()
        s.render.filepath = str(D/"q.png"); bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(s.render.filepath, check_existing=False)
        folha[(rows-1 - lin)*N:(rows - lin)*N, col*N:(col+1)*N] = np.array(im.pixels[:], np.float32).reshape(N,N,4)
        bpy.data.images.remove(im)
    out = bpy.data.images.new("folha", cols*N, rows*N, alpha=True); out.pixels = folha.ravel()
    out.filepath_raw = str(D/(nome+'.png')); out.file_format = 'PNG'; out.save(); bpy.data.images.remove(out)


