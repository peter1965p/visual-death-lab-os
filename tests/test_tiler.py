"""Visual Death Tiler: die Rechnerei (logik.js) mit node geprüft."""
import shutil
import subprocess
from pathlib import Path

import pytest

D = Path(__file__).resolve().parent.parent / "overlay/usr/share/kwin/scripts/vdtiler"

PROBE = r'''
const flaeche = { x: 1920, y: 0, width: 1920, height: 1040 };
const assert = require("assert");
for (const a of ANORDNUNGEN) for (const f of a.felder) {
  const z = ziel(flaeche, f, 8);
  assert(z.x >= flaeche.x + 4 && z.y >= 4 && z.x + z.width <= flaeche.x + flaeche.width - 4 && z.y + z.height <= 1036, a.name);
}
const [l, r] = ANORDNUNGEN[1].felder.map(f => ziel(flaeche, f, 8));
assert.strictEqual(l.x - flaeche.x, 8); assert.strictEqual(r.x - (l.x + l.width), 8);
for (const breite of [800, 1280, 1920]) {
  const lage = leiste(breite);
  assert(lage.x >= 0 && lage.x + lage.b <= breite);
  ANORDNUNGEN.forEach((a, i) => a.felder.forEach((f, j) => {
    const x = lage.x + (RAND + i * (KARTE_B + LUECKE) + (f[0] + f[2] / 2) * KARTE_B) * lage.massstab;
    const y = lage.y + (RAND + (f[1] + f[3] / 2) * KARTE_H) * lage.massstab;
    assert.deepStrictEqual(treffer(x, y, breite), { a: i, f: j });
  }));
}
assert.strictEqual(treffer(10, 600, 1920), null);
console.log("ok");
'''


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_rechnerei():
    code = (D / "contents/code/logik.js").read_text().replace(".pragma library\n", "")
    r = subprocess.run(["node", "-e", code + PROBE], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-1500:]
