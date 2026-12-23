"""Polite black-box probe for the mess.be Wu-Tang Name Generator.

The only module that talks to the network. Hard limits (cannot be loosened):
  * at most 2 worker threads;
  * at least 0.5 s between the start of any two requests (global, all threads);
  * an input already answered with HTTP 200 is never sent again (cache = results.jsonl),
    except through Probe.repeat(), usable once per results file;
  * 2 consecutive or 3 total error answers (403/429/5xx, or no answer) -> ProbeAbort,
    and nothing more is sent by that Probe.
"""
from __future__ import annotations

import html as htmllib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

URL = "http://www.mess.be/inickgenwuname.php"
USER_AGENT = "wu-probe/0.1 (research; low-rate)"
MAX_WORKERS = 2
MIN_INTERVAL = 0.5
MAX_CONSECUTIVE_ERRORS = 2
MAX_TOTAL_ERRORS = 3


class ProbeAbort(Exception):
    """Raised once the error policy trips; the Probe refuses to send anything after that."""


def decode_body(data: bytes) -> str:
    """Lossless: bytes that are not valid UTF-8 survive as surrogate escapes."""
    return data.decode("utf-8", errors="surrogateescape")


def to_text(s: str | None) -> str | None:
    """Surrogate-escaped bytes -> text: UTF-8 if valid, else Windows-1252 (the site's word files)."""
    if s is None:
        return None
    data = s.encode("utf-8", "surrogateescape")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def is_error_status(status: int) -> bool:
    return status in (0, 403, 429) or status >= 500


def http_transport(realname: str) -> tuple[int, str]:
    """POST the form exactly like a browser on the (UTF-8) form page would."""
    body = urllib.parse.urlencode({"realname": realname, "Submit": "Enter the Wu-Tang"}).encode("ascii")
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "User-Agent": USER_AGENT,
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, decode_body(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, decode_body(e.read())
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, f"transport error: {e!r}"


_NAME_RE = re.compile(
    r"you will also be known as\s*</center>\s*<center>\s*<b>\s*<font size=2>(.*?)</b>",
    re.DOTALL | re.IGNORECASE)
_ECHO_RE = re.compile(
    r"<font class=normalText>(.*?)</b>\s*from this day forward", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]*>")


def extract_name_raw(page: str) -> str | None:
    """Inner text of the generated-name block, entities decoded, whitespace kept as served."""
    m = _NAME_RE.search(page)
    return htmllib.unescape(_TAG_RE.sub("", m.group(1))) if m else None


def extract_name(page: str) -> str | None:
    raw = extract_name_raw(page)
    return " ".join(raw.split()) if raw is not None else None


def extract_echo(page: str) -> str | None:
    """How the server echoes the submitted realname back (reveals trim/escaping)."""
    m = _ECHO_RE.search(page)
    return htmllib.unescape(m.group(1)) if m else None


def split_parts(raw: str | None) -> tuple[str | None, str | None]:
    """Words are served as 'first\n last\n': split on newlines, else on the first space."""
    if not raw:
        return None, None
    lines = [l.strip() for l in raw.split("\n") if l.strip()]
    if len(lines) == 2:
        return lines[0], lines[1]
    first, _, last = " ".join(raw.split()).partition(" ")
    return first or None, last or None


def _read_jsonl(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    records = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def load_cache(path: str) -> dict[str, dict]:
    """input -> first successful (HTTP 200, non-repeat) record."""
    cache: dict[str, dict] = {}
    for rec in _read_jsonl(path):
        if rec.get("status") == 200 and not rec.get("repeat") and rec.get("input") not in cache:
            cache[rec["input"]] = rec
    return cache


class Probe:
    def __init__(self, path: str, transport: Callable[[str], tuple[int, str]],
                 min_interval: float = MIN_INTERVAL, workers: int = MAX_WORKERS,
                 raw_dir: str | None = None, raw_keep: int = 40,
                 extractor: Callable[[str], str | None] | None = None,
                 echo_extractor: Callable[[str], str | None] | None = None):
        if workers < 1 or workers > MAX_WORKERS:
            raise ValueError(f"workers must be between 1 and {MAX_WORKERS}")
        if min_interval < MIN_INTERVAL:
            raise ValueError(f"min_interval must be >= {MIN_INTERVAL}s")
        self.path = path
        self.base_dir = os.path.dirname(os.path.abspath(path))
        self.transport = transport
        self.min_interval = min_interval
        self.workers = workers
        self.raw_dir = raw_dir
        self.raw_keep = raw_keep
        self.extractor = extractor or extract_name_raw
        self.echo_extractor = echo_extractor or extract_echo
        self.cache = load_cache(path)
        self._repeat_done = any(r.get("repeat") for r in _read_jsonl(path))
        self._raw_count = (len([f for f in os.listdir(raw_dir) if f.endswith(".html")])
                           if raw_dir and os.path.isdir(raw_dir) else 0)
        self._rate_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._last_start = 0.0
        self._consecutive_errors = 0
        self._total_errors = 0
        self.aborted = False

    # -- internals ---------------------------------------------------------
    def _wait_turn(self) -> None:
        with self._rate_lock:
            delay = self._last_start + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            if self.aborted:
                raise ProbeAbort("probe already aborted; nothing sent")
            self._last_start = time.monotonic()

    def _save_raw(self, page: str) -> str | None:
        if not self.raw_dir:
            return None
        with self._state_lock:
            if self._raw_count >= self.raw_keep:
                return None
            self._raw_count += 1
            n = self._raw_count
        os.makedirs(self.raw_dir, exist_ok=True)
        fname = os.path.join(self.raw_dir, f"{n:04d}.html")
        with open(fname, "wb") as fh:
            fh.write(page.encode("utf-8", "surrogateescape"))
        return os.path.relpath(fname, self.base_dir)

    def _send(self, realname: str, phase: str, repeat: bool) -> dict:
        self._wait_turn()
        status, page = self.transport(realname)
        served = self.extractor(page) if status == 200 else None
        raw = to_text(served)
        first, last = split_parts(raw)
        rec = {
            "input": realname, "phase": phase, "status": status,
            "output": " ".join(raw.split()) if raw is not None else None,
            "output_raw": raw, "first": first, "last": last,
            "output_hex": served.encode("utf-8", "surrogateescape").hex() if served is not None else None,
            "echo": to_text(self.echo_extractor(page)) if status == 200 else None,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "repeat": repeat,
            "raw_file": self._save_raw(page),
        }
        with self._state_lock:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if is_error_status(status):
                self._consecutive_errors += 1
                self._total_errors += 1
                if (self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS
                        or self._total_errors >= MAX_TOTAL_ERRORS):
                    self.aborted = True
                    raise ProbeAbort(f"error policy tripped on {realname!r} (HTTP {status})")
            else:
                self._consecutive_errors = 0
                if status == 200 and not repeat:
                    self.cache.setdefault(realname, rec)
        return rec

    # -- public API ----------------------------------------------------------
    def query_many(self, inputs: list[str], phase: str) -> list[dict]:
        if self.aborted:
            raise ProbeAbort("probe already aborted; nothing sent")
        unique = list(dict.fromkeys(inputs))
        todo = [x for x in unique if x not in self.cache]
        results: dict[str, dict] = {}
        if todo:
            ex = ThreadPoolExecutor(max_workers=self.workers)
            try:
                futures = {ex.submit(self._send, x, phase, False): x for x in todo}
                for fut in as_completed(futures):
                    results[futures[fut]] = fut.result()
            except ProbeAbort:
                ex.shutdown(wait=True, cancel_futures=True)
                raise
            ex.shutdown(wait=True)
        return [self.cache.get(x) or results[x] for x in unique]

    def repeat(self, realname: str, phase: str) -> dict:
        if self._repeat_done:
            raise ValueError("the single deliberate repeat has already been used")
        if realname not in self.cache:
            raise ValueError("repeat needs an input already answered (nothing to compare against)")
        self._repeat_done = True
        return self._send(realname, phase, repeat=True)
