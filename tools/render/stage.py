"""Entorno de render: estudio gris (default) o showroom importado de otro .blend.

  --env studio                          estudio gris claro con piso reflejante (look de los renders actuales)
  --env /ruta/showroom.blend            agrega la colección "Showroom" de ese archivo
  --env /ruta/showroom.blend/Variante   ...y deja visible sólo la sub-colección "Variante" de Showroom
  --env /ruta/showroom.blend:Variante   (equivalente)

Contrato para el .blend del showroom (lo arma otro agente):
  * Colección raíz "Showroom" con todo el escenario (piso, muros, luces). Unidades en metros, piso en z=0.
  * El vehículo se coloca centrado en el origen mirando a -Y (como en los .blend preparados); el escenario
    debe dejar libre un radio de ~6 m (b6) / ~9 m (b12) alrededor del origen hasta 4 m de alto y no tapar
    la cámara orbital (radio 14-22 m, altura ~3 m; ver rig.py, o pasar --radius/--height/--lens).
  * Variantes opcionales como sub-colecciones de "Showroom" (p. ej. "Dia", "Noche").
  * Mundo opcional: si el archivo trae un World llamado "Showroom", se usa como mundo de la escena.
  * Objetos con la propiedad personalizada "no_map"=1 se ocultan en el pase de mapa (p. ej. vidrios
    delante de la cámara); por defecto todo el escenario ocluye la caja igual que en el beauty.
"""
import os
import bpy

import common as C


def _world_studio():
    w = bpy.data.worlds.get('STUDIO_WORLD') or bpy.data.worlds.new('STUDIO_WORLD')
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    lp = nt.nodes.new('ShaderNodeLightPath')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.50, 0.50, 0.51, 1)
    ramp.color_ramp.elements[1].position = 0.03
    ramp.color_ramp.elements[1].color = (0.74, 0.74, 0.75, 1)
    bg_cam = nt.nodes.new('ShaderNodeBackground')
    bg_light = nt.nodes.new('ShaderNodeBackground')
    bg_light.inputs['Color'].default_value = (0.55, 0.55, 0.56, 1)
    bg_light.inputs['Strength'].default_value = 0.8
    mix = nt.nodes.new('ShaderNodeMixShader')
    L = nt.links
    L.new(tc.outputs['Generated'], sep.inputs[0])
    L.new(sep.outputs['Z'], ramp.inputs['Fac'])
    L.new(ramp.outputs['Color'], bg_cam.inputs['Color'])
    L.new(lp.outputs['Is Camera Ray'], mix.inputs['Fac'])
    L.new(bg_light.outputs[0], mix.inputs[1])
    L.new(bg_cam.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs['Surface'])
    return w


def _floor_material():
    m = bpy.data.materials.get('STUDIO_FLOOR') or bpy.data.materials.new('STUDIO_FLOOR')
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (0.86, 0.86, 0.87, 1)
    b.inputs['Roughness'].default_value = 0.08
    b.inputs['Specular IOR Level'].default_value = 0.6
    return m


def _area(coll, name, loc, rot, size, power, size_y=None):
    ld = bpy.data.lights.get(name) or bpy.data.lights.new(name, 'AREA')
    ld.shape = 'RECTANGLE'
    ld.size = size
    ld.size_y = size_y or size
    ld.energy = power
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    ob.visible_camera = False
    if not name.endswith('KEY'):
        ob.visible_glossy = False   # sin manchas de luz en el piso reflejante
    return ob


def build_studio(scene, cy=0.0, L=8.0, wall_r=26.0):
    """Estudio gris: piso reflejante infinito + mundo degradado + 3 luces de área grandes."""
    import math
    coll = bpy.data.collections.get(C.COLL_STAGE)
    if coll is None:
        coll = bpy.data.collections.new(C.COLL_STAGE)
        scene.collection.children.link(coll)
    for o in list(coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    me = bpy.data.meshes.new('STUDIO_FLOOR')
    s = 400.0
    me.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new('STUDIO_FLOOR', me)
    coll.objects.link(fl)
    me.materials.append(_floor_material())
    # ciclorama: muro cilíndrico gris alrededor (da la línea de horizonte suave de los renders actuales)
    import bmesh
    wm = bpy.data.meshes.new('STUDIO_WALL')
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, radius=wall_r, segments=128)
    ed = list(bm.edges)
    ext = bmesh.ops.extrude_edge_only(bm, edges=ed)
    for v in ext['geom']:
        if isinstance(v, bmesh.types.BMVert):
            v.co.z = 60.0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(wm)
    bm.free()
    wall = bpy.data.objects.new('STUDIO_WALL', wm)
    wall.location = (0, cy, 0)
    coll.objects.link(wall)
    wmat = bpy.data.materials.get('STUDIO_WALL') or bpy.data.materials.new('STUDIO_WALL')
    wmat.use_nodes = True
    wb = wmat.node_tree.nodes.get('Principled BSDF')
    wb.inputs['Base Color'].default_value = (0.86, 0.86, 0.87, 1)
    wb.inputs['Roughness'].default_value = 0.9
    wm.materials.append(wmat)
    k = max(1.0, L / 8.0)
    _area(coll, 'STUDIO_KEY', (0, cy, 9.0), (0, 0, 0), 10 * k, 2600 * k * k, 6 * k)
    _area(coll, 'STUDIO_FILL_L', (-9.0, cy - 4, 4.5), (math.radians(60), 0, math.radians(-115)), 7 * k, 1300 * k * k, 4)
    _area(coll, 'STUDIO_FILL_R', (9.0, cy + 4, 4.5), (math.radians(60), 0, math.radians(65)), 7 * k, 1300 * k * k, 4)
    _area(coll, 'STUDIO_RIM', (0, cy + 10 * k, 5.0), (math.radians(-60), 0, 0), 8 * k, 900 * k * k, 4)
    scene.world = _world_studio()
    return coll


def link_receivers(scene, coll):
    """Luces del showroom con light linking (p. ej. el anillo de softboxes): su colección receptora
    viene vacía en el .blend del escenario; se le enlazan los objetos del camión para que esas luces
    iluminen sólo al vehículo y no el piso ni los muros."""
    rcs = {o.light_linking.receiver_collection for o in coll.all_objects
           if o.type == 'LIGHT' and o.light_linking.receiver_collection}
    if not rcs:
        return
    veh = [o for o in scene.objects if o.name not in coll.all_objects and o.type in ('MESH', 'CURVE', 'FONT')]
    for rc in rcs:
        for o in veh:
            if o.name not in rc.objects:
                rc.objects.link(o)
    C.log(f'light linking: {len(veh)} objetos del camión en {[r.name for r in rcs]}')


def load_showroom(scene, spec):
    """spec = 'ruta.blend' | 'ruta.blend/Variante' | 'ruta.blend:Variante'."""
    variant = None
    if ':' in spec and not os.path.exists(spec):
        spec, variant = spec.rsplit(':', 1)
    elif '.blend/' in spec:
        spec, variant = spec.split('.blend/', 1)
        spec += '.blend'
    path = os.path.abspath(spec)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        if C.COLL_SHOWROOM not in src.collections:
            raise SystemExit(f'{path} no tiene la colección "{C.COLL_SHOWROOM}"')
        dst.collections = [C.COLL_SHOWROOM]
        if 'Showroom' in src.worlds:
            dst.worlds = ['Showroom']
    coll = dst.collections[0]
    scene.collection.children.link(coll)
    if variant:
        found = False
        for ch in coll.children:
            on = ch.name == variant or ch.name.split('.')[0] == variant
            found |= on
            ch.hide_render = not on
        if not found:
            raise SystemExit(f'Variante "{variant}" no existe en Showroom: {[c.name for c in coll.children]}')
    link_receivers(scene, coll)
    w = bpy.data.worlds.get('Showroom')
    if w:
        scene.world = w
    elif scene.world is None:
        scene.world = _world_studio()
    return coll


def setup_env(scene, env='studio', cy=0.0, L=8.0):
    st = bpy.data.collections.get(C.COLL_STAGE)
    if env in (None, '', 'studio'):
        return build_studio(scene, cy, L)
    if st:
        for o in list(st.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    return load_showroom(scene, env)
