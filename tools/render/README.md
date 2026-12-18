# Línea de render del configurador 360° (`tools/render/`)

Reconstruye los cuadros de `configurador/m/{b6,b12}/` (beauty, mapa de la caja, parches de placa e
`info.json`) desde Blender por Python (`import bpy`, Blender 5.3). Todo corre con `python3`, sin abrir
la interfaz de Blender.

| Base | Modelos que la usan | Fuente | Caja seca (ficha, exterior) |
|------|--------------------|--------|-----------------------------|
| `b6` | S3, S5, S6 | `AumarkS3_Euro5.blend` (cabina/chasis S3) + caja del S12 escalada | A 4,270 · B 2,210 · C 2,060 mm |
| `b12` | S8, S12 | `Foton_Aumark_S12.blend` (chasis alargado a 5,150 mm entre ejes) | A 7,620 · B 2,600 · C 2,450 mm |

## Archivos

| Archivo | Qué hace |
|---------|----------|
| `prep.py` | Prepara `b6.blend` / `b12.blend` desde los modelos fuente (aligera, pinta blanco, monta la caja a medida, crea `MAP_PROXY` y `PLATE_TEXT`). Vuelve a correrlo si cambia el modelo (p. ej. facelift). |
| `rig.py` | Cámara orbital de 72 vistas (`315° + 5°·j`) con el encuadre medido de los renders actuales. `python3 rig.py fit --base b12 --map-dir configurador/m/b12/map` repite la medición. |
| `stage.py` | Entorno: estudio gris (default) o showroom importado de otro `.blend` (colección `Showroom`). |
| `mapgen.py` | Pase de mapa (UV + cara de la caja por píxel, codificado exacto para `dec()` del shader). |
| `plates.py` | Texturas de placa con la insignia oficial del modelo (`configurador/ui/badges`) y parches recortados por vista. |
| `pack.py` | Convierte los cuadros crudos a `lo/ hi/ map/ maplo/ p/ info.json` (webp). |
| `prod.py` | Orquestador (beauty + parches + mapa + pack opcional). |
| `validate.mjs` | Capturas con Playwright de la página aplicando un logo de prueba en costados y puertas. |
| `common.py` | Utilidades (Cycles, color, bbox, metadatos). |

## 1. Preparar los .blend (una vez por cambio de modelo)

```bash
python3 tools/render/prep.py --kind b12 --src /home/user/work/src/Foton_Aumark_S12.blend --out /home/user/work/src/b12.blend
python3 tools/render/prep.py --kind b6  --src /home/user/work/src/AumarkS3_Euro5.blend \
        --box-src /home/user/work/src/Foton_Aumark_S12.blend --out /home/user/work/src/b6.blend
```

* `b6`: el S3 pasa de 613 MB a ~88 MB (se quitan Remesh/Decimate del deflector — 1.47 M vértices —,
  texturas empaquetadas de 12k, diagramas, piso/domo/sol). La caja se monta 6 cm detrás de la cabina,
  sobre un bastidor negro (largueros + travesaños) que la sube a z = 0.95 m para librar las llantas.
  Se ocultan los focos de los faros (manchaban el piso). `--remesh voxel --voxel 0.006` aplica el Remesh
  con vóxel grande en lugar de quitarlo.
* `b12`: se borra la placa `LicPlateHUM3D`; el chasis se alarga +0.57 m entre ejes (4.58 → 5.15 m) y
  +0.69 m de voladizo para que la caja de 7.62 m quede soportada (vértices detrás de y=0.70 y y=3.27).
* Para el facelift: aplicar los cambios de cabina en el modelo fuente (o en un `.blend` derivado con los
  mismos nombres de objeto) y volver a correr `prep.py` con `--src` apuntando a ese archivo.

Convenciones del `.blend` preparado: vehículo mirando a **-Y**, piso en z=0; colección `CAJA`;
`BOX_PANEL` (panel liso), `MAP_PROXY` (3 caras con UV `mapuv` y atributo `mapface`), `PLATE_TEXT`
(plano de la placa, material `PLATE_MAT` con nodo `PLATE_IMG`); propiedad de escena `foton_meta` (JSON
con medidas de caja y vehículo).

## 2. Renderizar

```bash
# producción final (no lanzar hasta que el cliente apruebe facelift + showroom)
python3 tools/render/prod.py --blend /home/user/work/src/b12.blend --base b12 --out /home/user/work/out/b12 \
        --views 0-71 --samples 256 --threads 4 --env studio --pack configurador/m/b12
python3 tools/render/prod.py --blend /home/user/work/src/b6.blend  --base b6  --out /home/user/work/out/b6 \
        --views 0-71 --samples 256 --threads 4 --env studio --pack configurador/m/b6

# prueba rápida (baja resolución, 3 vistas) a una carpeta de prueba
python3 tools/render/prod.py --blend /home/user/work/src/b6.blend --base b6 --out /tmp/t_b6 \
        --views 0,45,63 --samples 24 --threads 1 --res 640x360 --pack /tmp/m_test/b6 --fill-missing
```

Opciones útiles:
* `--views 0-71` o lista `0,9,27,45,63`. Se puede repartir en varias corridas con el mismo `--out`
  (meta.json acumula los parches) y empacar al final con `pack.py`.
* `--env studio` (estudio gris) o `--env /ruta/showroom.blend[/Variante]`. Ver el contrato del showroom
  en `stage.py` (colección `Showroom`, vehículo en el origen mirando a -Y, mundo opcional `Showroom`,
  `no_map=1` para objetos que no deben tapar el mapa).
* Encuadre: `--fit auto` (default: el radio se escala con el largo del vehículo para que ocupe lo mismo
  que hoy) o `--fit preset`; `--radius`, `--height`, `--target-z`, `--lens`, `--scale` para el showroom.
* `--no-beauty`, `--no-map`, `--no-patches` para repetir sólo una parte; `--map-res 1920x1080`.
* `--save-scene /tmp/x.blend` guarda la escena montada (escenario + cámara) para revisarla en Blender.
* Mientras otros procesos usen Blender, pruebas con `--threads 1` y un proceso a la vez.

Salida cruda en `OUT/raw/`: `beauty/NN.png`, `map/NN.png`, `p/{s3,s5,s8}_NN.png`, `meta.json`,
`timing_*.json`.

## 3. Empacar al formato de la página

```bash
python3 tools/render/pack.py --raw /home/user/work/out/b12/raw --dst configurador/m/b12
```

* `lo/NN.webp` 960×540 y `hi/NN.webp` 1920×1080 (webp q80/q82).
* `map/NN.webp` 1920×1080 y `maplo/NN.webp` 960×540 **sin pérdida**; `maplo` se reduce por vecino más
  cercano (promediar rompe la codificación).
* `p/{modelo}_NN.webp` + rectángulos en `info.json.patches` (píxeles de 1920×1080).
* `info.json`: `{"n":72,"box":{"Lx","Ly","Lz"},"ref":…,"patches":{…}}`; `box` = panel de la caja en m;
  `ref` = mediana de luminancia de la caja en el beauty.
* `--fill-missing` (sólo pruebas) copia la vista renderizada más cercana a las vistas faltantes.

## Formato del mapa (debe coincidir con `dec()` del shader)

Por píxel: `U12 = round(u·4095)`, `V = cara·1365 + round(v·1364) + 1` (0 = nada);
`R = U12>>4`, `G = ((U12&15)<<4) | (V>>8)`, `B = V&255`.
Caras: 0 = costado x- (se ve en j=0 y j=63; u=0 en la parte trasera), 1 = costado x+ (j=27; u=0 al
frente), 2 = puertas traseras (j=45; u=0 en x+). `u` crece de izquierda a derecha vista desde fuera, `v`
de abajo hacia arriba. El pase se hace con Cycles a 1 muestra, filtro caja de 0.01 px, 0 rebotes, salida
EXR float y cuantización en Python ⇒ bytes exactos, sin anti-aliasing ni dithering. La cabina, herrajes
y escenario se renderizan negros y tapan la caja donde corresponde.

## Validar en la página

```bash
# copia de la página apuntando a m_test/ y servidor en otro puerto
mkdir -p /tmp/site && ...   # ver validate.mjs; basta un index.html con  m/${b}  ->  m_test/${b}
python3 -m http.server 8766 --bind 127.0.0.1 --directory /tmp/site &
node tools/render/validate.mjs http://127.0.0.1:8766/configurador/ /tmp/val /tmp/logo.png s3,s12 0,45,63
```

## Tiempos (medidos, CPU de 4 núcleos compartida)

Ver la sección de tiempos en el reporte de la corrida; el script escribe `timing_*.json` por corrida.
