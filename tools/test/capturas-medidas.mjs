// Captura la vista lateral con cotas (botón Medidas) de cada modelo -> configurador/ui/medidas/<id>.png
// uso: node tools/test/capturas-medidas.mjs <url> <carpeta-salida>
import { chromium } from 'playwright';
const [url, out] = process.argv.slice(2);
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
for (const m of ['s3', 's5', 's6', 's8', 's12']) {
  const ctx = await b.newContext({ viewport: { width: 1100, height: 1000 }, deviceScaleFactor: 3, reducedMotion: 'reduce' });
  const p = await ctx.newPage();
  await p.goto(`${url}?m=${m}&v=3d`);
  await p.waitForFunction(() => getComputedStyle(document.getElementById('load')).display === 'none', null, { timeout: 90000 });
  await p.addStyleTag({ content: '.badge,.zoom,.hint,.looks,.toast{display:none!important}' });
  await p.click('#mBtn');
  await p.waitForTimeout(7000);
  await p.locator('#stage').screenshot({ path: `${out}/${m}.png` });
  console.log('ok', m);
  await ctx.close();
}
await b.close();
