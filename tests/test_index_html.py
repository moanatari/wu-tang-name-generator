"""The static page (GitHub Pages) must agree with the real site and with wu_name.py.

The real index.html is opened in headless Chromium; a script appended to it submits every name
through the form and dumps what the page displays.
"""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from wu_name import wu_name

ROOT = Path(__file__).resolve().parent.parent
CHROMIUM = next(filter(None, map(shutil.which, ("chromium", "chromium-browser", "google-chrome"))), None)
pytestmark = pytest.mark.skipif(CHROMIUM is None, reason="Chromium absent")

_DRIVER = """
<script>
{
  const out = [];
  for (const name of %s) {
    document.getElementById("realname").value = name;
    document.getElementById("form").requestSubmit();
    out.push([document.getElementById("echo").textContent, document.getElementById("wuname").textContent]);
  }
  const pre = document.createElement("pre");
  pre.textContent = "@@" + btoa(unescape(encodeURIComponent(JSON.stringify(out)))) + "@@";
  document.body.append(pre);
}
</script>
"""


def submit_all(names, tmp_path):
    import base64
    page = tmp_path / "page.html"
    payload = json.dumps(names).replace("<", "\\u003c")
    page.write_text((ROOT / "index.html").read_text(encoding="utf-8") + _DRIVER % payload, encoding="utf-8")
    dom = subprocess.run(
        [CHROMIUM, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={tmp_path / 'profile'}",
         "--dump-dom", page.as_uri()],
        capture_output=True, text=True, timeout=60, check=True).stdout
    return json.loads(base64.b64decode(dom.split("@@")[-2]))


def test_every_recorded_server_answer_through_the_page(tmp_path):
    lines = (ROOT / "results.jsonl").read_text(encoding="utf-8").splitlines()
    records = [r for r in map(json.loads, lines)
               if r["status"] == 200 and r["output"] is not None and not r.get("lossy_decode")]
    assert len(records) >= 140
    shown = submit_all([r["input"] for r in records], tmp_path)
    assert shown == [[r["input"], r["output"]] for r in records]


def test_random_names_match_the_python_clone(tmp_path):
    rng = random.Random(2002)
    alphabet = "abcdefghijklmnopqrstuvwxyzABCXYZ 0123456789'-.&<>\"éÉßİ’李Ж😀"
    names = ["".join(rng.choices(alphabet, k=rng.randrange(60))) for _ in range(2000)]
    shown = submit_all(names, tmp_path)
    assert shown == [[n, wu_name(n)] for n in names]
