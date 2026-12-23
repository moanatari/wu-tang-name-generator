import json
import threading
import time

import pytest

from wu_probe import Probe, ProbeAbort, load_cache


class FakeTransport:
    """Records every call; answers from a status sequence (default all 200)."""

    def __init__(self, statuses=None):
        self.calls = []
        self.times = []
        self._statuses = list(statuses or [])
        self._lock = threading.Lock()

    def __call__(self, realname):
        with self._lock:
            self.calls.append(realname)
            self.times.append(time.monotonic())
            status = self._statuses.pop(0) if self._statuses else 200
        return status, f"<b>WU {realname.upper()}</b>"


def echo(html):
    return html.replace("<b>", "").replace("</b>", "")


def make(tmp_path, transport, **kw):
    return Probe(str(tmp_path / "results.jsonl"), transport, extractor=echo, **kw)


def test_cache_skips_known_inputs(tmp_path):
    t = FakeTransport()
    p = make(tmp_path, t)
    p.query_many(["a", "b", "a"], phase="t")
    p.query_many(["a", "b", "c"], phase="t")
    assert t.calls == ["a", "b", "c"] or sorted(t.calls) == ["a", "b", "c"]
    assert len(t.calls) == 3


def test_query_many_returns_records_in_input_order(tmp_path):
    p = make(tmp_path, FakeTransport())
    recs = p.query_many(["b", "a"], phase="t")
    assert [r["input"] for r in recs] == ["b", "a"]
    assert recs[0]["output"] == "WU B"
    assert recs[0]["status"] == 200 and recs[0]["phase"] == "t" and recs[0]["repeat"] is False


def test_resume_from_existing_jsonl(tmp_path):
    path = tmp_path / "results.jsonl"
    path.write_text(json.dumps({"input": "x", "status": 200, "output": "WU X", "repeat": False}) + "\n")
    t = FakeTransport()
    p = Probe(str(path), t, extractor=echo)
    recs = p.query_many(["x"], phase="t")
    assert t.calls == []
    assert recs[0]["output"] == "WU X"
    assert "x" in load_cache(str(path))


def test_min_interval_global_across_two_workers(tmp_path):
    t = FakeTransport()
    p = make(tmp_path, t, workers=2)
    p.query_many(["a", "b", "c", "d"], phase="t")
    gaps = [b - a for a, b in zip(t.times, t.times[1:])]
    assert len(gaps) == 3
    assert min(gaps) >= 0.5 - 0.01


def test_constraints_cannot_be_loosened(tmp_path):
    with pytest.raises(ValueError):
        make(tmp_path, FakeTransport(), workers=3)
    with pytest.raises(ValueError):
        make(tmp_path, FakeTransport(), min_interval=0.1)


def test_abort_on_two_consecutive_errors(tmp_path):
    t = FakeTransport(statuses=[503] * 10)
    p = make(tmp_path, t, workers=2)
    with pytest.raises(ProbeAbort):
        p.query_many(["a", "b", "c", "d"], phase="t")
    assert len(t.calls) == 2


def test_abort_on_three_total_errors(tmp_path):
    t = FakeTransport(statuses=[429, 200, 403, 200, 500, 200, 200])
    p = make(tmp_path, t, workers=1)
    with pytest.raises(ProbeAbort):
        p.query_many(list("abcdefg"), phase="t")
    assert len(t.calls) == 5


def test_aborted_probe_sends_nothing_more(tmp_path):
    t = FakeTransport(statuses=[503, 503])
    p = make(tmp_path, t, workers=1)
    with pytest.raises(ProbeAbort):
        p.query_many(["a", "b"], phase="t")
    with pytest.raises(ProbeAbort):
        p.query_many(["z"], phase="t")
    assert t.calls == ["a", "b"]


def test_error_records_logged_but_not_cached(tmp_path):
    t = FakeTransport(statuses=[503, 503])
    p = make(tmp_path, t, workers=1)
    with pytest.raises(ProbeAbort):
        p.query_many(["a", "b"], phase="t")
    lines = (tmp_path / "results.jsonl").read_text().splitlines()
    assert [json.loads(l)["status"] for l in lines] == [503, 503]
    assert load_cache(str(tmp_path / "results.jsonl")) == {}


def test_repeat_only_once_even_across_restarts(tmp_path):
    t = FakeTransport()
    p = make(tmp_path, t)
    with pytest.raises(ValueError):
        p.repeat("john", phase="t")  # never queried: nothing to compare against
    p.query_many(["john"], phase="t")
    rec = p.repeat("john", phase="t")
    assert rec["repeat"] is True and rec["output"] == "WU JOHN"
    assert t.calls == ["john", "john"]
    with pytest.raises(ValueError):
        p.repeat("john", phase="t")
    p2 = make(tmp_path, t)
    with pytest.raises(ValueError):
        p2.repeat("john", phase="t")
    # the repeat record must not replace the original in the cache
    assert load_cache(str(tmp_path / "results.jsonl"))["john"]["repeat"] is False


def test_raw_html_kept_for_first_responses(tmp_path):
    p = make(tmp_path, FakeTransport(), raw_dir=str(tmp_path / "raw"), raw_keep=2)
    recs = p.query_many(["a", "b", "c"], phase="t")
    kept = [r["raw_file"] for r in recs if r["raw_file"]]
    assert len(kept) == 2
    assert (tmp_path / kept[0]).read_text().startswith("<b>WU")


# ---- Task 2: extractor, written against a real response -------------------
from pathlib import Path

from wu_probe import extract_echo, extract_name

FIX = Path(__file__).parent / "fixtures"


def test_extract_from_real_response():
    assert extract_name((FIX / "resp_a.html").read_text()) == "Violent Magician"


def test_extract_echo_from_real_response():
    assert extract_echo((FIX / "resp_a.html").read_text()) == "a"


def test_extract_decodes_entities():
    page = (FIX / "resp_a.html").read_text().replace("Violent\n", "Ol&#39; D&amp;rty\n", 1)
    assert extract_name(page) == "Ol' D&rty Magician"


def test_extract_returns_none_on_form_page():
    page = (FIX / "form.html").read_text()
    assert extract_name(page) is None
    assert extract_echo(page) is None


def test_probe_records_echo(tmp_path):
    page = (FIX / "resp_a.html").read_text()
    p = Probe(str(tmp_path / "r.jsonl"), lambda name: (200, page))
    rec = p.query_many(["a"], phase="t")[0]
    assert rec["output"] == "Violent Magician" and rec["echo"] == "a"
    assert rec["first"] == "Violent" and rec["last"] == "Magician"
    assert rec["output_raw"] == "Violent\n Magician\n"


def test_first_last_split_on_newline_not_space(tmp_path):
    page = (FIX / "resp_a.html").read_text().replace("Violent\n", "Ol' Dirty\n", 1)
    p = Probe(str(tmp_path / "r.jsonl"), lambda name: (200, page))
    rec = p.query_many(["a"], phase="t")[0]
    assert rec["first"] == "Ol' Dirty" and rec["last"] == "Magician"


# ---- bug: non-UTF-8 byte served by the site was destroyed (Smilin�) ----
from wu_probe import decode_body


def test_decode_body_is_lossless():
    data = b"Smilin\x92 W Jos\xc3\xa9"
    assert decode_body(data).encode("utf-8", "surrogateescape") == data


def _page_with(word_bytes: bytes) -> str:
    page = (FIX / "resp_a.html").read_bytes().replace(b"Violent\n", word_bytes + b"\n", 1)
    return decode_body(page)


def test_probe_recovers_cp1252_byte_and_keeps_hex(tmp_path):
    p = Probe(str(tmp_path / "r.jsonl"), lambda name: (200, _page_with(b"Smilin\x92")))
    rec = p.query_many(["n"], phase="t")[0]
    assert rec["output"] == "Smilin’ Magician"
    assert rec["first"] == "Smilin’"
    assert rec["output_hex"] == b"Smilin\x92\n Magician\n".hex()
    assert load_cache(str(tmp_path / "r.jsonl"))["n"]["output"] == "Smilin’ Magician"


def test_raw_file_keeps_original_bytes(tmp_path):
    p = Probe(str(tmp_path / "r.jsonl"), lambda name: (200, _page_with(b"Smilin\x92")),
              raw_dir=str(tmp_path / "raw"))
    rec = p.query_many(["n"], phase="t")[0]
    assert b"Smilin\x92\n" in (tmp_path / rec["raw_file"]).read_bytes()


def test_valid_utf8_echo_untouched(tmp_path):
    page = _page_with(b"Violent").replace(">a</b>", ">José</b>")
    p = Probe(str(tmp_path / "r.jsonl"), lambda name: (200, page))
    assert p.query_many(["José"], phase="t")[0]["echo"] == "José"
