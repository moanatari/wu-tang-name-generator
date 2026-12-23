"""CLI: python collect.py inputs/<file>.json <phase>  — sends only uncached inputs, politely."""
import json
import sys

from wu_probe import Probe, ProbeAbort, http_transport


def main(path: str, phase: str) -> int:
    inputs = json.load(open(path, encoding="utf-8"))
    probe = Probe("results.jsonl", http_transport, raw_dir="raw", workers=2)
    todo = [x for x in dict.fromkeys(inputs) if x not in probe.cache]
    print(f"{len(inputs)} inputs, {len(todo)} to send")
    try:
        recs = probe.query_many(inputs, phase=phase)
    except ProbeAbort as e:
        print(f"ABORT: {e} — nothing more sent; see results.jsonl", file=sys.stderr)
        return 2
    for r in recs:
        print(f"{r['input'][:40]!r:>44} -> {r['output']!r}  (HTTP {r['status']}, echo={(r.get('echo') or '')[:40]!r})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
