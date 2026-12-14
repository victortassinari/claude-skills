import bpy, math
import numpy as np
from pathlib import Path
D = Path(__file__).parent
s = bpy.data.scenes["Boca"]
for x in s.objects:
    if x.type == 'ARMATURE': x.data.pose_position = 'REST'
o = next(x for x in s.objects if x.name.startswith("tripo_node"))
cam = bpy.data.cameras.new("f"); cam.type = 'ORTHO'; cam.ortho_scale = 0.086
c = bpy.data.objects.new("f", cam); s.collection.objects.link(c); s.camera = c
s.render.engine = 'BLENDER_WORKBENCH'; sh = s.display.shading; sh.light = 'STUDIO'; sh.show_specular_highlight=False; sh.color_type = 'TEXTURE'
N=360
s.render.resolution_x = s.render.resolution_y = N; s.view_settings.view_transform = 'Standard'
s.display.render_aa = '8'
for nome,formas in [('aei',['','aberta','media','larga','lingual']), ('ou',['redonda','bico','selada','labiodental'])]:
    folha = np.zeros((2*N, len(formas)*N, 4), np.float32)
    for lin, ang in enumerate((0, 0.72)):
        c.location = (.078+2 * math.cos(ang), -.002 + 2 * math.sin(ang), 0.832); c.rotation_euler = (math.pi/2, 0, math.pi/2 + ang)
        for col, forma in enumerate(formas):
            for k in o.data.shape_keys.key_blocks[1:]: k.value = float(k.name == forma)
            s.render.filepath = str(D/"q.png"); bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(s.render.filepath, check_existing=False)
            folha[(1 - lin)*N:(2 - lin)*N, col*N:(col+1)*N] = np.array(im.pixels[:], np.float32).reshape(N,N,4)
            bpy.data.images.remove(im)
    out = bpy.data.images.new("folha", len(formas)*N, 2*N, alpha=True); out.pixels = folha.ravel()
    out.filepath_raw = str(D/(nome+'.png')); out.file_format = 'PNG'; out.save(); bpy.data.images.remove(out)
