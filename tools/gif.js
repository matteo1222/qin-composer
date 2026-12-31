// Draws docs/physics.gif with the page in docs/3d. Needs Playwright and ffmpeg: node tools/gif.js
const { chromium } = require('playwright'), { execFileSync } = require('child_process'), fs = require('fs'), os = require('os'), path = require('path');
const FPS = 17, SHOTS = [
  ['Nail', 'open', 60, 150, 3.4, 'The nail drags the string aside and slips off.', '750 times slower than life'],
  ['String', 'open', 128, 268, 4.2, 'The bend runs to and fro, 87 times a second.', '160 times slower, string swing enlarged 12 times'],
  ['Wood', 'stopped', 140, 300, 4.2, 'The string shakes the wood, by less than a hair.', '140 times slower, wood enlarged 1000 times'],
  ['Air', 'open', 128, 300, 4.2, 'The wood pushes the air. That is the sound.', '130 times slower, dark is pressed air, red is thinned'],
];
(async () => {
  const root = path.join(__dirname, '..'), out = fs.mkdtempSync(path.join(os.tmpdir(), 'film-'));
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 840, height: 520 } });
  if (process.argv[2]) await page.route('**/three.min.js', r => r.fulfill({ path: process.argv[2], contentType: 'text/javascript' }));
  if (process.argv[3]) await page.route('**/fonts.googleapis.com/**', r => r.fulfill({ path: process.argv[3], contentType: 'text/css' }));
  await page.goto('file://' + path.join(root, 'docs/3d/index.html'));
  await page.waitForFunction(() => window.QIN);
  await page.addStyleTag({ content: `main,#sun,h1,#scale{display:none!important} #stage{flex:1}
    #say{position:absolute;left:34px;right:34px;top:22px;font-weight:600;font-size:34px;line-height:1.15} #say small{display:block;margin-top:6px;font-size:20px;font-weight:400;color:var(--soft)}` });
  await page.evaluate(() => { QIN.stop(); stage.insertAdjacentHTML('beforeend', '<div id="say"></div>'); });
  let n = 0;
  for (const [step, note, from, to, seconds, words, small] of SHOTS) {
    const count = Math.round(seconds * FPS);
    for (let i = 0; i < count; i++) {
      await page.evaluate(([step, note, frame, words, small, first]) => {
        say.innerHTML = `${words}<small>${small}</small>`;
        QIN.set(step, note, frame); QIN.aim(step, first ? 1 : .2); QIN.render();
      }, [step, note, from + (to - from) * i / (count - 1), words, small, n === 0]);
      await page.screenshot({ path: `${out}/${String(n++).padStart(4, '0')}.png` });
    }
  }
  await browser.close();
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', FPS, '-i', `${out}/%04d.png`, '-filter_complex',
    'split[a][b];[a]palettegen=max_colors=176:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle', path.join(root, 'docs/physics.gif')]);
  console.log(out, n, 'frames', fs.statSync(path.join(root, 'docs/physics.gif')).size);
})();
