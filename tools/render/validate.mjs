// Validación de renders nuevos en la página: aplica un logo de prueba en costados y puertas y toma
// capturas del escenario en varias vistas para revisar que el mapa cae bien sobre la caja.
//   node tools/render/validate.mjs <url-configurador> <carpeta-salida> <logo.png> [modelos] [vistas]
//   p. ej.: node tools/render/validate.mjs http://127.0.0.1:8766/configurador/ /tmp/val /tmp/logo.png s3,s12 0,45,63
// Requiere playwright (global en /opt/node22) y Google Chrome.
import fs from 'node:fs';
const pw = await import(process.env.PLAYWRIGHT || '/opt/node22/lib/node_modules/playwright/index.mjs');
const chromium = pw.chromium || pw.default.chromium;
const [url, out, logoPath, models = 's3,s12', views = '0,45,63'] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const logo = fs.readFileSync(logoPath);
const browser = await chromium.launch({ executablePath: process.env.CHROME || '/usr/bin/google-chrome',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const errs = [];
for (const m of models.split(',')) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  page.on('pageerror', e => errs.push(`${m}: ${e}`));
  page.on('console', x => { if (x.type() === 'error') errs.push(`${m}: ${x.text()}`); });
  page.on('response', r => { if (r.status() >= 400) errs.push(`${m}: HTTP ${r.status()} ${r.url()}`); });
  await page.goto(`${url}?m=${m}&c=caja`, { waitUntil: 'load' });
  await page.waitForFunction(() => getComputedStyle(document.getElementById('load')).display === 'none', null, { timeout: 60000 });
  for (const id of ['#fSide', '#fRear']) {
    await page.locator(id).setInputFiles({ name: 'logo.png', mimeType: 'image/png', buffer: logo });
  }
  await page.waitForFunction(() => window.__cfg.state.deco.side && window.__cfg.state.deco.rear, null, { timeout: 10000 });
  await page.waitForTimeout(3000);   // la página anima hacia la vista trasera al subir el logo de puertas
  for (const v of views.split(',').map(Number)) {
    await page.evaluate(j => { window.__cfg.setJ(j); }, v);
    await page.waitForTimeout(1500);
    await page.evaluate(j => { if (window.__cfg.state.j !== j) window.__cfg.setJ(j); }, v);
    await page.waitForTimeout(2500);
    const st = await page.evaluate(() => window.__cfg.state.j);
    await page.locator('#stage').screenshot({ path: `${out}/${m}-${String(v).padStart(2, '0')}.png` });
    console.log('captura', m, 'vista', st);
  }
  await ctx.close();
}
await browser.close();
if (errs.length) { console.log('ERRORES:\n' + errs.join('\n')); process.exit(1); }
console.log('OK sin errores de consola');
