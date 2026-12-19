# Facelift del Aumark S3/S5 (2027) sobre b6.blend: malla en la barra central de la parrilla (como las fotos)
# y FOTON en el deflector.  Uso: python3 s3_facelift.py [src.blend] [out.blend]
import bpy, bmesh, sys, math
from mathutils import Vector
SRC = sys.argv[1] if len(sys.argv) > 1 else '/home/user/work/src/b6.blend'
OUT = sys.argv[2] if len(sys.argv) > 2 else '/home/user/work/src/b6f.blend'
bpy.ops.wm.open_mainfile(filepath=SRC)
sc = bpy.context.scene
src = open('/home/user/work/facelift/facelift.py').read()
a = src.index('def mat_principled'); b = src.index("body = bpy.data.materials")
exec(src[a:b])                        # mat_principled, M_GLOSS, M_CHROME, M_DARKGRAY, M_PERF, mat_perforated
def linspace(a, b, n): return [a + (b - a) * i / (n - 1) for i in range(n)]
def link(ob): sc.collection.objects.link(ob)
dg = bpy.context.evaluated_depsgraph_get()
def hit_y(x, z, y_from=-9.0):
    ok, loc, n, i, ob, m = sc.ray_cast(dg, Vector((x, y_from, z)), Vector((0, 1, 0)))
    return loc.y if ok else None

# ---- 1) malla perforada en la barra central (antes: ranura negra abierta)
Z0, Z1 = 0.950, 1.050
HW = 0.64
bm = bmesh.new(); rows = []
uvl = bm.loops.layers.uv.new('FL_UV')
zs = linspace(Z0, Z1, 5); xs = linspace(-HW, HW, 41)
for z in zs:
    r = []
    for x in xs:
        zz = z + 0.022 * (abs(x) / HW)            # sube hacia los lados (V)
        ys = [hit_y(x, zz + d) for d in (-0.03, -0.015, 0, 0.015, 0.03)]
        ys = [q for q in ys if q is not None]
        y = (min(ys) if ys else -1.05) - 0.006
        r.append(bm.verts.new((x, y, zz)))
    rows.append(r)
for j in range(len(zs) - 1):
    for i in range(len(xs) - 1):
        f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
        for l in f.loops: l[uvl].uv = (l.vert.co.x, l.vert.co.z)
me = bpy.data.meshes.new('FL_S3_GrilleMesh'); bm.to_mesh(me); bm.free()
me.materials.append(M_PERF)
for p in me.polygons: p.use_smooth = True
ob = bpy.data.objects.new('FL_S3_GrilleMesh', me); link(ob)
print('y malla', rows[0][20].co.y if False else [round(me.vertices[i].co.y, 3) for i in (0, 20, 40)])

# ---- 2) FOTON gris oscuro en el deflector (se proyecta sobre la superficie)
cu = bpy.data.curves.new('FL_S3_Defl', 'FONT'); cu.body = 'FOTON'; cu.size = 0.10; cu.extrude = 0.0008
cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
try: cu.font = bpy.data.fonts.load('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', check_existing=True)
except Exception: pass
t = bpy.data.objects.new('FL_S3_DeflText', cu); link(t)
t.rotation_euler = (math.pi / 2, 0, 0)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
tm = bpy.data.meshes.new_from_object(t.evaluated_get(dg))
tmo = bpy.data.objects.new('FL_S3_DeflFOTON', tm); link(tmo)
tmo.data.materials.append(M_DARKGRAY)
bpy.data.objects.remove(t)
ZT = 2.47
tmo.location = (0, 0, 0)
w = max(v.co.x for v in tm.vertices) - min(v.co.x for v in tm.vertices)
sx = 0.60 / w
for v in tm.vertices:
    x = v.co.x * sx; z = ZT + v.co.z * sx
    y = hit_y(x, z)
    v.co = Vector((x, (y if y is not None else -0.62) - 0.003, z))
tm.update()
print('FOTON y', [round(v.co.y, 3) for v in tm.vertices[:4]])
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=False)
print('SAVED', OUT)
