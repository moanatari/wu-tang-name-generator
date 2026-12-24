"""The static page (GitHub Pages) must agree with the real site and with wu_name.py.

The real index.html is opened in headless Chromium; a script appended to it submits every name
through the form and dumps what the page displays.
"""
import base64
import json
import random
import re
import shutil
import struct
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


# --- Partage ---

_SHARE_DRIVER = """
<script>
(async () => {
  const $ = id => document.getElementById(id);
  let copied = null;
  Object.defineProperty(navigator, "clipboard", { value: {
    writeText: async text => { if (%(refuse)s) throw new Error("refusé"); copied = text; } } });
  const names = %(names)s;
  if (names === null) {
    if (!$("share").hidden) $("copy").click();
    await null; await null; await null;
  }
  const out = names === null ? null : [];
  for (const name of names ?? []) {
    $("realname").value = name;
    $("form").requestSubmit();
    $("copy").click();
    await null; await null; await null;
    out.push(copied);
  }
  const state = { out, copied, hash: location.hash, shown: !$("result").hidden, share: !$("share").hidden,
                  echo: $("echo").textContent, wuname: $("wuname").textContent, status: $("copystatus").textContent,
                  fallback: $("copytext").hidden ? null : $("copytext").value };
  const pre = document.createElement("pre");
  pre.textContent = "@@" + btoa(unescape(encodeURIComponent(JSON.stringify(state)))) + "@@";
  document.body.append(pre);
})();
</script>
"""


def open_page(tmp_path, fragment="", names=None, refuse=False):
    """Open the page at #fragment, submit and copy each name, and return what the page shows and copies."""
    page = tmp_path / "page.html"
    driver = _SHARE_DRIVER % {"names": json.dumps(names).replace("<", "\\u003c"), "refuse": json.dumps(refuse)}
    page.write_text((ROOT / "index.html").read_text(encoding="utf-8") + driver, encoding="utf-8")
    dom = subprocess.run(
        [CHROMIUM, "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={tmp_path / 'profile'}",
         "--dump-dom", page.as_uri() + fragment],
        capture_output=True, text=True, timeout=60, check=True).stdout
    return json.loads(base64.b64decode(dom.split("@@")[-2]))


def test_nothing_to_share_before_a_name_is_submitted(tmp_path):
    state = open_page(tmp_path)
    assert (state["shown"], state["share"]) == (False, False)


def test_copy_gives_the_result_and_its_link_without_touching_the_address(tmp_path):
    state = open_page(tmp_path, names=["Marie Curie"])
    assert state["out"] == ["Marie Curie from this day forward you will also be known as Insane Observer\n"
                            + (tmp_path / "page.html").as_uri() + "#nom=Marie+Curie"]
    assert state["status"] == "Copié !"
    assert state["fallback"] is None
    assert state["hash"] == ""


TRICKY = ["Marie Curie", "Sammy Davis Jr.", " john  ", "a+b&nom=c#d%41", "<b>O'Neil</b>", "José 李 😀", "_x_*-", ""]


def test_copied_links_end_on_a_character_chat_apps_keep(tmp_path):
    links = [text.split("\n")[-1] for text in open_page(tmp_path, names=TRICKY)["out"]]
    for link in links:
        assert re.fullmatch(r"[A-Za-z0-9%+]*", link.split("#nom=")[1])


@pytest.mark.parametrize("name", TRICKY)
def test_copied_link_reopens_the_same_result(name, tmp_path):
    link = open_page(tmp_path, names=[name])["out"][0].split("\n")[-1]
    state = open_page(tmp_path, fragment="#" + link.split("#")[1])
    assert (state["shown"], state["share"]) == (True, True)
    assert (state["echo"], state["wuname"]) == (name, wu_name(name))
    assert state["copied"].endswith(link)


@pytest.mark.parametrize("fragment", ["#", "#autre=x", "#no"])
def test_other_fragments_show_nothing(fragment, tmp_path):
    assert open_page(tmp_path, fragment=fragment)["shown"] is False


def test_malformed_link_does_not_break_the_page(tmp_path):
    state = open_page(tmp_path, fragment="#nom=%E0%A4%A", names=["Marie Curie"])
    assert state["wuname"] == "Insane Observer"


def test_new_name_after_a_shared_link_clears_the_old_name_from_the_address(tmp_path):
    state = open_page(tmp_path, fragment="#nom=Marie+Curie", names=["john"])
    assert (state["echo"], state["hash"]) == ("john", "")
    assert state["out"][0].endswith("#nom=john")


def test_refused_clipboard_shows_the_text_to_copy(tmp_path):
    state = open_page(tmp_path, fragment="#nom=Marie+Curie", refuse=True)
    assert state["fallback"].endswith("#nom=Marie+Curie")
    assert "Insane Observer" in state["fallback"]
    assert state["status"].startswith("Copie automatique impossible")


def test_social_preview_points_to_the_published_image():
    page = (ROOT / "index.html").read_text(encoding="utf-8")
    meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[^"]+)" content="([^"]*)">', page))
    site = "https://moanatari.github.io/wu-tang-name-generator/"
    assert meta["og:url"] == site
    assert meta["twitter:card"] == "summary_large_image"
    assert {"og:title", "og:description", "og:type", "og:image:alt"} <= meta.keys()
    assert meta["og:image"].startswith(site)
    png = (ROOT / meta["og:image"].removeprefix(site)).read_bytes()
    assert png.startswith(b"\x89PNG")
    size = struct.unpack(">II", png[16:24])
    assert size == (int(meta["og:image:width"]), int(meta["og:image:height"])) == (1200, 630)
