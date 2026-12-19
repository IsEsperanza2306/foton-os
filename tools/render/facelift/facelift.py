# Facelift Foton Aumark S12 / S8 (2027) sobre Foton_Aumark_S12.blend
# Uso:  python3 facelift.py [src.blend] [out.blend]
# No modifica el original; guarda en /home/user/work/facelift/S12_facelift.blend
import bpy, bmesh, sys, math, mathutils
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
SRC = args[0] if len(args) > 0 else '/home/user/work/src/Foton_Aumark_S12.blend'
OUT = args[1] if len(args) > 1 else '/home/user/work/facelift/S12_facelift.blend'

bpy.ops.wm.open_mainfile(filepath=SRC)
sc = bpy.context.scene
O = bpy.data.objects
sc.render.use_compositing = False          # el archivo trae bloom/ruido en compositor

# ---------------------------------------------------------------- colección
col = bpy.data.collections.new('FACELIFT_2027')
bpy.data.collections['Aumark S12'].children.link(col)

def link(ob):
    col.objects.link(ob)
    return ob

# ---------------------------------------------------------------- superficie frontal de la cabina
# Ajuste analítico de la cara frontal (medido por raycast): y = y0(z) + a x^2 + b x^4
ZK = [0.70, 0.85, 1.00, 1.10, 1.20, 1.30, 1.40, 1.50, 1.55, 1.60]
YK = [-4.150, -4.151, -4.152, -4.151, -4.146, -4.142, -4.138, -4.121, -4.109, -4.097]
A2, B4 = 0.0095, 0.198

def y0(z):
    if z <= ZK[0]: return YK[0]
    for i in range(len(ZK) - 1):
        if z <= ZK[i + 1]:
            t = (z - ZK[i]) / (ZK[i + 1] - ZK[i])
            return YK[i] * (1 - t) + YK[i + 1] * t
    return YK[-1]

def ysurf(x, z):
    return y0(z) + A2 * x * x + B4 * x ** 4

# ---------------------------------------------------------------- materiales
def mat_principled(name, base, metallic, rough, coat=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*base, 1)
    p.inputs['Metallic'].default_value = metallic
    p.inputs['Roughness'].default_value = rough
    if coat:
        p.inputs['Coat Weight'].default_value = coat
        p.inputs['Coat Roughness'].default_value = 0.05
    return m

M_GLOSS = mat_principled('FL_GlossBlack', (0.0015, 0.0015, 0.002), 0.0, 0.5, coat=0.08)
M_GLOSS.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.12
M_CHROME = mat_principled('FL_Chrome', (0.86, 0.86, 0.87), 1.0, 0.07)
M_DARKGRAY = mat_principled('FL_DeflectorText', (0.012, 0.013, 0.015), 0.0, 0.75)
M_DARKGRAY.node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value = 0.2

def mat_perforated(name, pitch, hole_r, metal_col, rough, hole_col=(0.004, 0.004, 0.004), hex_mode=False):
    """Placa perforada procedural en coordenadas UV métricas (x,z)."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    p = N['Principled BSDF']
    uv = N.new('ShaderNodeUVMap'); uv.uv_map = 'FL_UV'
    sep = N.new('ShaderNodeSeparateXYZ'); L.new(uv.outputs[0], sep.inputs[0])
    sx = N.new('ShaderNodeMath'); sx.operation = 'DIVIDE'; sx.inputs[1].default_value = pitch
    sz = N.new('ShaderNodeMath'); sz.operation = 'DIVIDE'; sz.inputs[1].default_value = pitch * 0.866
    L.new(sep.outputs[0], sx.inputs[0]); L.new(sep.outputs[1], sz.inputs[0])
    fl = N.new('ShaderNodeMath'); fl.operation = 'FLOOR'; L.new(sz.outputs[0], fl.inputs[0])
    md = N.new('ShaderNodeMath'); md.operation = 'FLOORED_MODULO'; md.inputs[1].default_value = 2.0
    L.new(fl.outputs[0], md.inputs[0])
    hf = N.new('ShaderNodeMath'); hf.operation = 'MULTIPLY'; hf.inputs[1].default_value = 0.5
    L.new(md.outputs[0], hf.inputs[0])
    ax = N.new('ShaderNodeMath'); ax.operation = 'ADD'; L.new(sx.outputs[0], ax.inputs[0]); L.new(hf.outputs[0], ax.inputs[1])
    # coordenadas locales de celda
    fx = N.new('ShaderNodeMath'); fx.operation = 'FRACT'; L.new(ax.outputs[0], fx.inputs[0])
    fz = N.new('ShaderNodeMath'); fz.operation = 'FRACT'; L.new(sz.outputs[0], fz.inputs[0])
    cx = N.new('ShaderNodeMath'); cx.operation = 'SUBTRACT'; cx.inputs[1].default_value = 0.5; L.new(fx.outputs[0], cx.inputs[0])
    cz = N.new('ShaderNodeMath'); cz.operation = 'SUBTRACT'; cz.inputs[1].default_value = 0.5; L.new(fz.outputs[0], cz.inputs[0])
    cz2 = N.new('ShaderNodeMath'); cz2.operation = 'MULTIPLY'; cz2.inputs[1].default_value = 0.866; L.new(cz.outputs[0], cz2.inputs[0])
    comb = N.new('ShaderNodeCombineXYZ'); L.new(cx.outputs[0], comb.inputs[0]); L.new(cz2.outputs[0], comb.inputs[1])
    ln = N.new('ShaderNodeVectorMath'); ln.operation = 'LENGTH'; L.new(comb.outputs[0], ln.inputs[0])
    if hex_mode:
        # panal: celda hexagonal aproximada -> bordes delgados claros, centros oscuros
        mask = N.new('ShaderNodeMapRange'); mask.inputs[1].default_value = hole_r; mask.inputs[2].default_value = hole_r + 0.06
    else:
        mask = N.new('ShaderNodeMapRange'); mask.inputs[1].default_value = hole_r - 0.03; mask.inputs[2].default_value = hole_r + 0.03
    L.new(ln.outputs[1], mask.inputs[0])            # 0 = hueco, 1 = metal
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    mix.inputs['A'].default_value = (*hole_col, 1); mix.inputs['B'].default_value = (*metal_col, 1)
    L.new(mask.outputs[0], mix.inputs['Factor']); L.new(mix.outputs['Result'], p.inputs['Base Color'])
    met = N.new('ShaderNodeMath'); met.operation = 'MULTIPLY'; met.inputs[1].default_value = 0.0 if hex_mode else 1.0
    L.new(mask.outputs[0], met.inputs[0]); L.new(met.outputs[0], p.inputs['Metallic'])
    rg = N.new('ShaderNodeMapRange'); rg.inputs[3].default_value = 0.9; rg.inputs[4].default_value = rough
    L.new(mask.outputs[0], rg.inputs[0]); L.new(rg.outputs[0], p.inputs['Roughness'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.6; bump.inputs['Distance'].default_value = 0.004
    L.new(mask.outputs[0], bump.inputs['Height']); L.new(bump.outputs[0], p.inputs['Normal'])
    return m

M_PERF = mat_perforated('FL_PerforatedSilver', pitch=0.017, hole_r=0.34, metal_col=(0.62, 0.63, 0.64), rough=0.30)
M_HONEY = mat_perforated('FL_HoneycombBlack', pitch=0.030, hole_r=0.36, metal_col=(0.018, 0.018, 0.02), rough=0.5,
                         hole_col=(0.002, 0.002, 0.002), hex_mode=True)

body = bpy.data.materials['HEAVY FLAKES METALLIC CARPAINT - silver']

# ---------------------------------------------------------------- 0) ocultar piezas viejas
for n in ['airdeflector_base', 'airdeflector_grid', 'text1', 'LicPlateHUM3D']:
    if n in O:
        O[n].hide_render = True; O[n].hide_viewport = True
# molduras de titanio en V (parrilla vieja + defensa) -> color carrocería
for n in ['front_car', 'front_car1']:
    me = O[n].data
    for i, m in enumerate(me.materials):
        if m and m.name.startswith('TITANIUM'):
            me.materials[i] = body

# ---------------------------------------------------------------- utilidades de malla
def make_obj(name, bm, mats, mods=()):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    link(ob)
    for p in me.polygons: p.use_smooth = True
    return ob

def grid_patch(bm, uvl, zs, xfun, yfun, matfun=None):
    """Malla rejilla: filas zs, columnas xfun(z) -> lista de x. Devuelve matriz de verts."""
    rows = []
    for z in zs:
        xs = xfun(z)
        rows.append([bm.verts.new((x, yfun(x, z), z)) for x in xs])
    for j in range(len(zs) - 1):
        for i in range(len(rows[j]) - 1):
            f = bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
            if matfun: f.material_index = matfun(i, j, len(rows[j]) - 1, len(zs) - 1)
    return rows

def add_uv(bm):
    uvl = bm.loops.layers.uv.new('FL_UV')
    for f in bm.faces:
        for l in f.loops:
            l[uvl].uv = (l.vert.co.x, l.vert.co.z)

def linspace(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]

# ---------------------------------------------------------------- 1) marco negro brillante de la parrilla
FZ0, FZ1 = 0.900, 1.500           # alto del marco
HW0, HW1 = 0.680, 0.760           # medio ancho abajo / arriba
def hw_frame(z): return HW0 + (HW1 - HW0) * (z - FZ0) / (FZ1 - FZ0)

bm = bmesh.new()
zs = linspace(FZ0, FZ1, 31)
grid_patch(bm, None, zs, lambda z: [hw_frame(z) * u for u in linspace(-1, 1, 41)],
           lambda x, z: ysurf(x, z) - 0.010)
add_uv(bm)
frame = make_obj('FL_GrilleFrame', bm, [M_GLOSS])
sol = frame.modifiers.new('Solid', 'SOLIDIFY'); sol.thickness = 0.06; sol.offset = -1.0; sol.use_even_offset = True
bev = frame.modifiers.new('Bevel', 'BEVEL'); bev.width = 0.006; bev.segments = 3; bev.limit_method = 'ANGLE'; bev.angle_limit = math.radians(40)

# ---------------------------------------------------------------- 2) tres barras perforadas con contorno cromado
BARS = [(1.373, 1.492), (1.203, 1.333), (1.020, 1.158)]
RIM = 0.016
def bar_inset(z): return 0.040 + 0.050 * (FZ1 - z) / (FZ1 - FZ0)
def hw_bar(z): return hw_frame(z) - bar_inset(z)

for bi, (z0, z1) in enumerate(BARS):
    bm = bmesh.new()
    zs = [z0, z0 + RIM] + linspace(z0 + RIM, z1 - RIM, 6)[1:-1] + [z1 - RIM, z1]
    def xs(z):
        h = hw_bar(z)
        inner = linspace(-(h - RIM), h - RIM, 30)
        return [-h] + inner + [h]
    nz = len(zs)
    def yb(x, z):
        h = hw_bar(z)
        rim = (abs(x) > h - RIM - 1e-6) or z < z0 + RIM - 1e-6 or z > z1 - RIM + 1e-6
        return ysurf(x, z) - (0.026 if rim else 0.022)
    rows = grid_patch(bm, None, zs, xs, yb,
                      matfun=lambda i, j, ni, nj: 0 if (i == 0 or i == ni - 1 or j == 0 or j == nj - 1) else 1)
    add_uv(bm)
    bar = make_obj(f'FL_GrilleBar{bi + 1}', bm, [M_CHROME, M_PERF])
    s = bar.modifiers.new('Solid', 'SOLIDIFY'); s.thickness = 0.018; s.offset = -1.0; s.material_offset_rim = 0
    bv = bar.modifiers.new('Bevel', 'BEVEL'); bv.width = 0.003; bv.segments = 2; bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(50)
    for p in bar.data.polygons: p.use_smooth = False
    # barras 2 y 3 en "V" suave hacia el centro, como la parrilla real (la superior queda recta)
    VDROP = (0.0, 0.026, 0.046)[bi]
    if VDROP:
        for v in bar.data.vertices:
            hh = hw_bar(v.co.z)
            v.co.z -= VDROP * max(0.0, 1.0 - abs(v.co.x) / hh)

# ---------------------------------------------------------------- 3) franja inferior tipo panal
bm = bmesh.new()
HZ0, HZ1 = 0.915, 0.998
grid_patch(bm, None, linspace(HZ0, HZ1, 4),
           lambda z: [(hw_frame(z) - 0.035) * u for u in linspace(-1, 1, 31)],
           lambda x, z: ysurf(x, z) - 0.013)
add_uv(bm)
honey = make_obj('FL_GrilleHoneycomb', bm, [M_HONEY])
s = honey.modifiers.new('Solid', 'SOLIDIFY'); s.thickness = 0.006; s.offset = -1.0

# ---------------------------------------------------------------- 4) emblema circular (reutiliza el emblema original, más grande y arriba)
EM_OLD_C = Vector((0.0, -4.150, 1.178))
EM_NEW_Z = 1.432                     # centro en la barra superior
EM_SCALE = 1.16
y_front_bar = ysurf(0, EM_NEW_Z) - 0.026
for n in ['logo_base', 'logo_base1', 'logo_base2']:
    ob = O[n]
    T = (Matrix.Translation(Vector((0, y_front_bar - 0.012, EM_NEW_Z))) @
         Matrix.Scale(EM_SCALE, 4) @ Matrix.Translation(-EM_OLD_C))
    ob.data.transform(T)
    ob.data.update()
O['logo_base'].data.materials[0] = M_GLOSS
O['logo_base2'].data.materials[0] = M_GLOSS
# disco negro brillante detrás del logo (el facelift tiene fondo negro y aro cromado)
bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.128 * EM_SCALE * 1.02, depth=0.03,
                                    location=(0, y_front_bar + 0.012, EM_NEW_Z), rotation=(math.pi / 2, 0, 0))
disc = bpy.context.object; disc.name = 'FL_EmblemBackDisc'; disc.data.materials.append(M_GLOSS)
for c in disc.users_collection: c.objects.unlink(disc)
link(disc)

# ---------------------------------------------------------------- utilidades de proyección sobre superficies
def surf_hit(obj, x, z, y_from=-9.0):
    """Raycast +Y en coords de mundo contra un objeto; devuelve y del impacto o None."""
    mw = obj.matrix_world; mi = mw.inverted()
    o = mi @ Vector((x, y_from, z)); d = (mi.to_3x3() @ Vector((0, 1, 0))).normalized()
    ok, loc, nor, idx = obj.ray_cast(o, d)
    return (mw @ loc).y if ok else None

def reproject(src_obj, dst_mesh_obj, ref_obj, M2d, depth_scale=1.0, lift=0.0):
    """Mueve cada vértice: (x,z) -> M2d @ (x,z); su separación respecto a la superficie ref_obj
    se conserva y se reaplica sobre dst_mesh_obj."""
    me = src_obj.data
    cache = {}
    for v in me.vertices:
        w = src_obj.matrix_world @ v.co
        k = (round(w.x, 4), round(w.z, 4))
        yr = surf_hit(ref_obj, w.x, w.z)
        if yr is None: yr = w.y
        off = (w.y - yr) * depth_scale
        p = M2d @ Vector((w.x, w.z, 1))
        yd = surf_hit(dst_mesh_obj, p.x, p.y)
        if yd is None: yd = yr
        v.co = src_obj.matrix_world.inverted() @ Vector((p.x, yd + off - lift, p.y))
    me.update()

# ---------------------------------------------------------------- 5) letras FOTON cromadas arriba-izquierda de la parrilla
txt = O['text']               # FOTON cromado original (cofre)
# objetivo: x -0.700..-0.330, z centro 1.536 (franja blanca entre cofre negro y parrilla)
bb = [txt.matrix_world @ v.co for v in txt.data.vertices]
cx0 = (min(v.x for v in bb) + max(v.x for v in bb)) / 2; cz0 = (min(v.z for v in bb) + max(v.z for v in bb)) / 2
w0 = max(v.x for v in bb) - min(v.x for v in bb); h0 = max(v.z for v in bb) - min(v.z for v in bb)
sx = 0.36 / w0; sz = 0.042 / h0
tx, tz = -0.515, 1.536
M2 = Matrix(((sx, 0, tx - sx * cx0), (0, sz, tz - sz * cz0), (0, 0, 1)))
fc1 = O['front_car1']
reproject(txt, fc1, fc1, M2, depth_scale=1.0, lift=0.004)
M_CHROME_DK = mat_principled('FL_ChromeLetters', (0.55, 0.56, 0.58), 1.0, 0.12)
txt.data.materials[0] = M_CHROME_DK

# ---------------------------------------------------------------- 6) "FOTON" gris oscuro en el deflector de techo
defl = O['roof_detal1']
dtxt = O['text'].copy(); dtxt.data = O['text'].data.copy(); dtxt.name = 'FL_DeflectorFOTON'
link(dtxt)
# se parte de la malla ya colocada en la franja; se reescala hacia el deflector
bb = [dtxt.matrix_world @ v.co for v in dtxt.data.vertices]
cx0 = (min(v.x for v in bb) + max(v.x for v in bb)) / 2; cz0 = (min(v.z for v in bb) + max(v.z for v in bb)) / 2
w0 = max(v.x for v in bb) - min(v.x for v in bb); h0 = max(v.z for v in bb) - min(v.z for v in bb)
sx = 0.90 / w0; sz = 0.105 / h0
M3 = Matrix(((sx, 0, 0.0 - sx * cx0), (0, sz, 2.93 - sz * cz0), (0, 0, 1)))
reproject(dtxt, defl, fc1, M3, depth_scale=1.0, lift=0.004)
dtxt.data.materials[0] = M_DARKGRAY

# ---------------------------------------------------------------- 7) defensa: cierra la "V" vieja con panel blanco recto
bm = bmesh.new()
BZ0, BZ1 = 0.712, 0.902
def hw_bump(z): return 0.552 + (0.665 - 0.552) * (z - BZ0) / (BZ1 - BZ0)
grid_patch(bm, None, linspace(BZ0, BZ1, 8), lambda z: [hw_bump(z) * u for u in linspace(-1, 1, 25)],
           lambda x, z: -4.150 + 0.045 * x * x + 0.04 * max(0.0, z - 0.86))
add_uv(bm)
bump = make_obj('FL_BumperUpper', bm, [body])
s = bump.modifiers.new('Solid', 'SOLIDIFY'); s.thickness = 0.05; s.offset = -1.0
bv = bump.modifiers.new('Bevel', 'BEVEL'); bv.width = 0.008; bv.segments = 3; bv.limit_method = 'ANGLE'; bv.angle_limit = math.radians(40)

# tapa negra sobre la cuña en V vieja (borde superior recto de la toma de aire)
bm = bmesh.new()
grid_patch(bm, None, linspace(0.655, BZ0 + 0.004, 3), lambda z: [(0.50 + 0.05 * (z - 0.655) / (BZ0 + 0.004 - 0.655)) * u for u in linspace(-1, 1, 13)],
           lambda x, z: -4.1485 + 0.045 * x * x)
add_uv(bm)
M_MATTE = mat_principled('FL_MatteBlack', (0.004, 0.004, 0.0045), 0.0, 0.6)
vcap = make_obj('FL_IntakeTopCap', bm, [M_MATTE])
for p in vcap.data.polygons: p.use_smooth = False

# ---------------------------------------------------------------- insignia "AMT" en puertas (baja prioridad)
dg = bpy.context.evaluated_depsgraph_get()
def door_x(side, y, z):
    hit, loc, n, i, ob, m = sc.ray_cast(dg, (side * 3.0, y, z), (-side, 0, 0))
    return loc.x if hit else side * 0.99
for side in (-1, 1):
    yc, zc = -3.45, 1.47
    xd = door_x(side, yc, zc)
    cu = bpy.data.curves.new(f'FL_AMT_{"L" if side < 0 else "R"}', 'FONT')
    cu.body = 'AMT'; cu.size = 0.17; cu.shear = 0.25; cu.extrude = 0.0006
    cu.align_x = 'LEFT'; cu.align_y = 'CENTER'
    try:
        cu.font = bpy.data.fonts.load('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', check_existing=True)
    except Exception:
        pass
    t = bpy.data.objects.new(cu.name, cu); link(t)
    t.data.materials.append(M_DARKGRAY)
    # cara hacia fuera de la puerta; texto se lee de adelante hacia atrás en el lado izquierdo
    t.rotation_euler = (math.pi / 2, 0, -math.pi / 2 if side < 0 else math.pi / 2)
    # barras inclinadas "///" antes del texto
    bm = bmesh.new()
    for k in range(3):
        x0 = -0.11 + k * 0.03
        vs = [bm.verts.new(v) for v in ((x0, -0.05, 0), (x0 + 0.018, -0.05, 0), (x0 + 0.018 + 0.025, 0.05, 0), (x0 + 0.025, 0.05, 0))]
        bm.faces.new(vs)
    me = bpy.data.meshes.new('FL_AMT_bars'); bm.to_mesh(me); bm.free(); me.materials.append(M_DARKGRAY)
    bars = bpy.data.objects.new(f'FL_AMT_bars_{"L" if side < 0 else "R"}', me); link(bars)
    bars.parent = t
    if side < 0:
        t.location = (xd - 0.003, yc + 0.17, zc)
    else:
        t.location = (xd + 0.003, yc - 0.17, zc)

# ---------------------------------------------------------------- 8) placa "S12" (ya existe 1AUMARK S12). Se garantiza que HUM3D quede oculta.
for n in list(O.keys()):
    if 'HUM3D' in n.upper():
        O[n].hide_render = True; O[n].hide_viewport = True

# normales consistentes en piezas nuevas
for ob in col.objects:
    if ob.type == 'MESH' and ob.name not in ('FL_DeflectorFOTON', 'FL_EmblemBackDisc'):
        bm = bmesh.new(); bm.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        # que apunten al frente
        if bm.faces and sum(f.normal.y for f in bm.faces) > 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(ob.data); bm.free()

try:
    bpy.data.use_autopack = False
except Exception: pass
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=False)
print('SAVED', OUT)
