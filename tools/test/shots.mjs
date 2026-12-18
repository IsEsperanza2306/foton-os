// Pruebas visuales del configurador: node tools/test/shots.mjs <url> <carpeta-salida>
// Requiere playwright (npm i -g playwright) y Chrome. Revisa: carga, sin scroll horizontal,
// sin errores de consola, logo aplicado y enlace de WhatsApp.
import { chromium } from 'playwright';
import fs from 'node:fs';
const url = process.argv[2] || 'http://localhost:8765/configurador/';
const out = process.argv[3] || 'shots';
fs.mkdirSync(out, { recursive: true });
const exe = process.env.CHROME || '/usr/bin/google-chrome';
const browser = await chromium.launch({ executablePath: fs.existsSync(exe) ? exe : undefined,
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const logo = fs.readFileSync(new URL('./logo-prueba.png', import.meta.url));
const sizes = { desk: { width: 1280, height: 1000 }, mob: { width: 390, height: 844, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } };
let fails = 0;
const check = (ok, msg) => { console.log((ok ? 'OK   ' : 'FALLA ') + msg); if (!ok) fails++; };
for (const [name, vp] of Object.entries(sizes)) {
  const { isMobile, hasTouch, deviceScaleFactor, ...viewport } = vp;
  const ctx = await browser.newContext({ viewport, isMobile, hasTouch, deviceScaleFactor, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  await page.goto(url, { waitUntil: 'load' });
  await page.waitForFunction(() => getComputedStyle(document.getElementById('load')).display === 'none', null, { timeout: 30000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${out}/${name}-1-inicio.png` });
  await page.screenshot({ path: `${out}/${name}-2-completa.png`, fullPage: true });
  const ow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  check(ow <= 0, `${name}: sin scroll horizontal (${ow}px)`);
  // logo en costados
  const input = page.locator('#fSide');
  await input.setInputFiles({ name: 'logo.png', mimeType: 'image/png', buffer: logo });
  await page.waitForFunction(() => window.__cfg.state.deco.side, null, { timeout: 10000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${out}/${name}-3-logo.png` });
  const wa = await page.getAttribute('#quote', 'href');
  check(/wa\.me\/523318657247/.test(wa || ''), `${name}: enlace WhatsApp`);
  check(errs.length === 0, `${name}: sin errores de consola ${errs.join(' | ')}`);
  await ctx.close();
}
await browser.close();
process.exit(fails ? 1 : 0);
