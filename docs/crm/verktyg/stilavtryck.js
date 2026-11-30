// Körs av Playwright: ett avtryck av varje elements beräknade stil på en rad sidor.
// Används för att jämföra befintliga sidor före och efter en ändring i app/globals.css.
async (page) => {
  const fs = require('fs');
  const lage = process.env.STILLAGE || 'efter';
  const sidor = ['/', '/login', '/leads', '/support', '/forhandsvisning/meny', '/forhandsvisning/samtal', '/forhandsvisning/konversationer', '/forhandsvisning/leads-skickat', '/forhandsvisning/webbpool'];
  const ut = {};
  await page.setViewportSize({ width: 1280, height: 900 });
  for (const tema of ['ljust', 'morkt']) {
    await page.context().addCookies([{ name: 'snajp.tema', value: tema, url: 'http://localhost:3005' }]);
    for (const sida of sidor) {
      try {
        await page.goto('http://localhost:3005' + sida, { waitUntil: 'load', timeout: 90000 });
      } catch (e) { ut[tema + ' ' + sida] = { fel: String(e).slice(0, 120) }; continue; }
      await page.waitForTimeout(2500);
      ut[tema + ' ' + sida] = await page.evaluate(() => {
        const hoppa = /^(opacity|transform|visibility|filter|clip-path|will-change|transition|animation|translate|scale|rotate|perspective|block-size|inline-size|height|width|min-block|d$|cx|cy|r$|x$|y$|offset|inset|top|bottom|left|right|background-position|stroke-dash|caret-color|scroll|-webkit-text-fill|-webkit-locale|font-palette)/;
        const rader = [];
        const alla = document.querySelectorAll('body *');
        for (let i = 0; i < alla.length; i++) {
          const el = alla[i];
          if (el.closest('nextjs-portal, script, style, svg')) continue;
          const cs = getComputedStyle(el);
          const delar = [];
          for (const p of cs) { if (!hoppa.test(p)) delar.push(p + ':' + cs.getPropertyValue(p)); }
          rader.push(el.tagName + '.' + (typeof el.className === 'string' ? el.className.slice(0, 60) : '') + '|' + delar.join(';'));
        }
        return { antal: rader.length, rader };
      });
    }
  }
  fs.writeFileSync('D:/snajp-crm-forlaga/bilder/stil-' + lage + '.json', JSON.stringify(ut));
  return Object.fromEntries(Object.entries(ut).map(([k, v]) => [k, v.antal ?? v.fel]));
}
