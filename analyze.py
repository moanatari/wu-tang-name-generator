"""Offline hypothesis testing for the mess.be Wu-Tang Name Generator.

A hypothesis maps a submitted name to (first_index, last_index) for list sizes (N1, N2).
The lists' order is unknown, so a hypothesis is judged by *consistency* on the observed data:
  conflicts = an index claimed by two different words (impossible if the hypothesis is right);
  splits    = one word reached from two indices (only possible if a list holds duplicates).
"""
from __future__ import annotations

import hashlib
import json
import zlib
from collections import defaultdict

RAND_MAX = 2147483647


# ---------------------------------------------------------------------------- scoring
def consistency(pairs) -> tuple[int, int]:
    by_index, by_word = defaultdict(set), defaultdict(set)
    for idx, word in pairs:
        by_index[idx].add(word)
        by_word[word].add(idx)
    conflicts = sum(len(w) - 1 for w in by_index.values())
    splits = sum(len(i) - 1 for i in by_word.values())
    return conflicts, splits


# ---------------------------------------------------------------------------- PRNGs
class GlibcRandom:
    """glibc srandom()/random(), TYPE_3 (the default state used by PHP 5 rand() on Linux)."""

    def __init__(self, seed: int):
        seed &= 0xFFFFFFFF
        if seed == 0:
            seed = 1
        word = seed - (1 << 32) if seed >= (1 << 31) else seed  # int32_t
        state = [word & 0xFFFFFFFF]
        for _ in range(1, 31):
            hi = int(word / 127773)          # C division truncates toward zero
            lo = word - hi * 127773
            word = 16807 * lo - 2836 * hi
            if word < 0:
                word += 2147483647
            state.append(word & 0xFFFFFFFF)
        self.s, self.f, self.r = state, 3, 0
        for _ in range(310):
            self.next()

    def next(self) -> int:
        s = self.s
        s[self.f] = (s[self.f] + s[self.r]) & 0xFFFFFFFF
        out = s[self.f] >> 1
        self.f = (self.f + 1) % 31
        self.r = (self.r + 1) % 31
        return out


class PhpMtRand:
    """PHP 5 mt_srand()/mt_rand() (value already >> 1). php5_bug: loBit(u) in twist (PHP 5.2.1–7.0)."""

    N, M = 624, 397

    def __init__(self, seed: int, php5_bug: bool = True):
        self.bug = php5_bug
        st = [seed & 0xFFFFFFFF]
        for i in range(1, self.N):
            prev = st[-1]
            st.append((1812433253 * (prev ^ (prev >> 30)) + i) & 0xFFFFFFFF)
        self.st = st
        self._reload()

    def _twist(self, m, u, v):
        mix = (u & 0x80000000) | (v & 0x7FFFFFFF)
        lo = (u if self.bug else v) & 1
        return m ^ (mix >> 1) ^ (0x9908B0DF if lo else 0)

    def _reload(self):
        st, N, M = self.st, self.N, self.M
        for k in range(N - M):
            st[k] = self._twist(st[k + M], st[k], st[k + 1])
        for k in range(N - M, N - 1):
            st[k] = self._twist(st[k + M - N], st[k], st[k + 1])
        st[N - 1] = self._twist(st[M - 1], st[N - 1], st[0])
        self.left, self.pos = N, 0

    def next(self) -> int:
        if self.left == 0:
            self._reload()
        self.left -= 1
        s1 = self.st[self.pos]
        self.pos += 1
        s1 ^= s1 >> 11
        s1 ^= (s1 << 7) & 0x9D2C5680
        s1 ^= (s1 << 15) & 0xEFC60000
        return ((s1 ^ (s1 >> 18)) & 0xFFFFFFFF) >> 1


def rand_range(n: int, lo: int, hi: int, tmax: int = RAND_MAX) -> int:
    """PHP 5 RAND_RANGE macro: lo + (long)((hi - lo + 1.0) * (n / (tmax + 1.0)))."""
    return lo + int((hi - lo + 1.0) * (n / (tmax + 1.0)))


# ---------------------------------------------------------------------------- seeds
def weighted_sum(data: bytes, start: int = 1) -> int:
    return sum((i + start) * b for i, b in enumerate(data))


def _signed32(x: int) -> int:
    return x - (1 << 32) if x >= (1 << 31) else x


def _md5_int(b: bytes, hi: bool) -> int:
    h = hashlib.md5(b).hexdigest()
    return int(h[:8] if hi else h[-8:], 16)


# Every seed is computed on the lower-cased UTF-8 bytes (case-insensitivity is established by p1/p3).
SEEDS = {
    "sum": lambda b: sum(b),
    "wsum_i0": lambda b: weighted_sum(b, 0),
    "wsum_i1": lambda b: weighted_sum(b, 1),
    "wsum_i2": lambda b: weighted_sum(b, 2),
    "wsum_rev": lambda b: sum((len(b) - i) * c for i, c in enumerate(b)),
    "crc32": lambda b: zlib.crc32(b),
    "crc32_signed": lambda b: _signed32(zlib.crc32(b)),
    "md5_hi32": lambda b: _md5_int(b, True),
    "md5_lo32": lambda b: _md5_int(b, False),
    "length": lambda b: len(b),
    "first_char": lambda b: b[0] if b else 0,
    "last_char": lambda b: b[-1] if b else 0,
    "half1_sum": lambda b: sum(b[: len(b) // 2]),
    "half2_sum": lambda b: sum(b[len(b) // 2:]),
}

PRNGS = {
    "glibc_rand": lambda s: GlibcRandom(s),
    "mt_rand_php5bug": lambda s: PhpMtRand(s, php5_bug=True),
    "mt_rand_fixed": lambda s: PhpMtRand(s, php5_bug=False),
}


# ---------------------------------------------------------------------------- winning model (Task 4)
N_FIRST, N_LAST = 45, 40


def model_indices(name: str, n_first: int = N_FIRST, n_last: int = N_LAST) -> tuple[int, int]:
    """srand(sum((i+1)*ord(c)) over strtolower'd bytes); rand(0,N1-1) then rand(0,N2-1)."""
    g = GlibcRandom(weighted_sum(name.encode("utf-8").lower(), 1))
    return rand_range(g.next(), 0, n_first - 1), rand_range(g.next(), 0, n_last - 1)


def build_dictionary(data) -> tuple[dict[int, str], dict[int, str]]:
    firsts: dict[int, str] = {}
    lasts: dict[int, str] = {}
    for b, f, l in data:
        i, j = model_indices(b.decode("utf-8"))
        for table, idx, word in ((firsts, i, f), (lasts, j, l)):
            if table.setdefault(idx, word) != word:
                raise ValueError(f"conflict at index {idx}: {table[idx]!r} vs {word!r} (input {b!r})")
    return firsts, lasts


# ---------------------------------------------------------------------------- data
# Inputs answered by a hard-coded special case, not by the algorithm (see ANALYSE.md).
SPECIAL_INPUTS = {"Donald Glover"}


def load_data(path: str, exclude=frozenset()) -> list[tuple[bytes, str, str]]:
    """(input bytes, first word, last word) for every valid, non-repeat observation."""
    out = []
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("status") != 200 or r.get("repeat") or not r.get("first") or not r.get("last"):
            continue
        if r["input"] in exclude:
            continue
        fix = lambda w: w.replace("�", "’")
        out.append((r["input"].encode("utf-8"), fix(r["first"]), fix(r["last"])))
    return out


# ---------------------------------------------------------------------------- scan
def best_n(values, words, select, ns=range(2, 301)):
    """Best list size N for one list: minimise conflicts + splits. Returns (score, N, conflicts, splits)."""
    best = None
    for n in ns:
        c, s = consistency((select(v, n), w) for v, w in zip(values, words))
        cand = (c + s, n, c, s)
        if best is None or cand < best:
            best = cand
    return best


SELECTIONS = {
    "rand(0,N-1)": lambda r, n: rand_range(r, 0, n - 1),
    "rand()%N": lambda r, n: r % n,
}


def scan(data, ns=range(2, 301)):
    """Score every hypothesis on each list. Returns rows sorted by total score."""
    lowered = [b.lower() for b, _, _ in data]
    firsts = [f for _, f, _ in data]
    lasts = [l for _, _, l in data]
    rows = []
    for sname, sf in SEEDS.items():
        seeds = [sf(b) for b in lowered]
        # family 1: direct modulo of the seed value
        bf = best_n(seeds, firsts, lambda v, n: v % n, ns)
        bl = best_n(seeds, lasts, lambda v, n: v % n, ns)
        rows.append({"hyp": f"{sname} mod N", "first": bf, "last": bl, "score": bf[0] + bl[0]})
        # family 2: seed a PHP PRNG, draw 3 values, any draw may feed either list
        for pname, pf in PRNGS.items():
            draws = []
            for s in seeds:
                g = pf(s)
                draws.append([g.next() for _ in range(3)])
            for selname, sel in SELECTIONS.items():
                for cf in range(3):
                    for cl in range(3):
                        if cf == cl:
                            continue
                        bf = best_n([d[cf] for d in draws], firsts, sel, ns)
                        bl = best_n([d[cl] for d in draws], lasts, sel, ns)
                        rows.append({"hyp": f"{pname}({sname}) {selname} first=draw{cf+1} last=draw{cl+1}",
                                     "first": bf, "last": bl, "score": bf[0] + bl[0]})
    rows.sort(key=lambda r: r["score"])
    return rows


if __name__ == "__main__":
    import sys
    data = load_data(sys.argv[1] if len(sys.argv) > 1 else "results.jsonl")
    print(f"{len(data)} observations, {len(set(f for _, f, _ in data))} distinct first words, "
          f"{len(set(l for _, _, l in data))} distinct last words")
    rows = scan(data)
    print("score | first (score,N,conflicts,splits) | last (score,N,conflicts,splits) | hypothesis")
    for r in rows[:15]:
        print(f"{r['score']:5d} | {r['first']} | {r['last']} | {r['hyp']}")
    print("...")
    seen = set()
    for r in rows:
        fam = r["hyp"].split(" ")[0].split("(")[0] if "mod N" not in r["hyp"] else r["hyp"]
        if fam not in seen:
            seen.add(fam)
            print(f"best of family {fam!r}: score {r['score']}  {r['hyp']}")
