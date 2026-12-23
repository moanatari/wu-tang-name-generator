"""Local web form for the offline clone: real HTTP round-trips against wu_server."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from wu_name import wu_name
from wu_probe import extract_echo, extract_name
from wu_server import WuHandler

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def base_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), WuHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def get(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, r.headers, r.read().decode("utf-8")


def post(base_url, realname):
    data = urllib.parse.urlencode({"realname": realname, "Submit": "Enter the Wu-Tang"}).encode()
    with urllib.request.urlopen(base_url + "/inickgenwuname.php", data=data, timeout=5) as r:
        return r.status, r.headers, r.read().decode("utf-8")


def test_home_serves_the_form(base_url):
    status, headers, page = get(base_url + "/")
    assert status == 200
    assert "charset=utf-8" in headers["Content-Type"].lower()
    assert 'action="/inickgenwuname.php"' in page
    assert 'method="post"' in page.lower()
    assert 'name="realname"' in page
    assert extract_name(page) is None          # no result before a submission


def test_post_returns_the_clone_name_in_the_original_markup(base_url):
    status, _, page = post(base_url, "Marie Curie")
    assert status == 200
    assert extract_name(page) == "Insane Observer" == wu_name("Marie Curie")


def test_echo_keeps_spaces_like_the_original(base_url):
    _, _, page = post(base_url, "  Jane   Doe  ")
    assert extract_echo(page) == "  Jane   Doe  "
    assert extract_name(page) == "Sarkastik Madman"


def test_input_is_html_escaped(base_url):
    _, _, page = post(base_url, "<script>alert(1)</script> & co")
    assert "<script>alert(1)</script>" not in page
    assert extract_echo(page) == "<script>alert(1)</script> & co"


def test_special_case_is_readable_utf8(base_url):
    _, _, page = post(base_url, "Russell Jones")
    assert extract_name(page) == "Ol’ Dirty Bastard"


def test_empty_name_gives_seed_one_answer(base_url):
    _, _, page = post(base_url, "")
    assert extract_name(page) == "Arrogant Ambassador"


def test_submitted_name_stays_in_the_field(base_url):
    _, _, page = post(base_url, "Tom & Jerry")
    assert 'value="Tom &amp; Jerry"' in page


def test_unknown_path_is_404(base_url):
    with pytest.raises(urllib.error.HTTPError) as e:
        get(base_url + "/nope")
    assert e.value.code == 404


def test_every_recorded_server_answer_through_the_form(base_url):
    """All clean HTTP 200 records from the real site, replayed through the local form."""
    checked = 0
    for line in (ROOT / "results.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        if rec["status"] != 200 or rec.get("lossy_decode") or rec["output"] is None:
            continue
        _, _, page = post(base_url, rec["input"])
        assert extract_name(page) == rec["output"], rec["input"]
        checked += 1
    assert checked >= 140
