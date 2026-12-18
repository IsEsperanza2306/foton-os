# Herramientas del configurador

## Pruebas visuales (`tools/test/`)

```
python3 -m http.server 8765 --bind 127.0.0.1   # desde la raíz del repo
node tools/test/shots.mjs http://127.0.0.1:8765/configurador/ /tmp/shots
```

Toma capturas en compu (1280x1000) y celular (390x844): inicio, página completa y con un logo de prueba
en la caja. Falla si hay scroll horizontal, errores de consola o si el enlace de WhatsApp no es correcto.
Requiere `playwright` y Google Chrome (`CHROME=/ruta/al/chrome` para otro binario).

## Render (`tools/render/`)

Los scripts de Blender (`studio.py`, `prod.py`, `pack2.py`, `plates2.py`) que generaron `configurador/m/`
quedaron en una sesión anterior y aún no están versionados. Cuando aparezcan, van en esta carpeta.
