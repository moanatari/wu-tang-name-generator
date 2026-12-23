"""Offline clone of the mess.be Wu-Tang Name Generator (2002), reconstructed by black-box probing.

Server algorithm as inferred (see ANALYSE.md):
    $name = strtolower($realname);                      // bytes, C locale: ASCII letters only
    if (<special-case table has $name>) -> fixed answer // e.g. "donald glover" -> Childish Gambino
    $seed = sum(($i + 1) * ord($name[$i]));             // position-weighted byte sum
    srand($seed);                                       // PHP 5 on Linux: glibc srandom()
    $first = $firsts[rand(0, 44)];                      // 45 words, read with file() ("word\n")
    $last  = $lasts[rand(0, 39)];                       // 40 words
    echo $first . " " . $last;
"""
from __future__ import annotations

from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _load(name: str) -> list[str]:
    lines = (_HERE / name).read_text(encoding="utf-8").splitlines()
    return [l for l in lines if l and not l.startswith("#")]


FIRST_WORDS = _load("words_first.txt")
LAST_WORDS = _load("words_last.txt")

# Hard-coded answers, matched on the lower-cased name exactly (no trim).
SPECIAL_CASES = {
    "donald glover": ("Childish", "Gambino"),
    "robert diggs": ("The", "RZA"),
    "gary grice": ("GZA", ""),
    "russell jones": ("Ol’ Dirty", "Bastard"),
    "clifford smith": ("Method", "Man"),
    "corey woods": ("Raekwon", ""),
    "dennis coles": ("Ghostface", "Killah"),
    "jason hunter": ("Inspectah", "Deck"),
    "lamont hawkins": ("U-God", ""),
    "elgin turner": ("Masta", "Killa"),
}


def _glibc_random(seed: int):
    """glibc srandom(seed) then random() (TYPE_3), as PHP 5's srand()/rand() use on Linux."""
    seed &= 0xFFFFFFFF
    word = seed or 1
    if word >= 1 << 31:
        word -= 1 << 32
    r = [word & 0xFFFFFFFF]
    for _ in range(30):
        hi = int(word / 127773)
        word = 16807 * (word - hi * 127773) - 2836 * hi
        if word < 0:
            word += 2147483647
        r.append(word & 0xFFFFFFFF)
    f, b = 3, 0
    while True:
        r[f] = (r[f] + r[b]) & 0xFFFFFFFF
        yield r[f] >> 1
        f, b = (f + 1) % 31, (b + 1) % 31


def _rand(gen, lo: int, hi: int) -> int:
    """PHP 5 rand(lo, hi): RAND_RANGE scaling of a random() draw."""
    return lo + int((hi - lo + 1.0) * (next(gen) / 2147483648.0))


def _parts(real_name: str) -> tuple[str, str, bool]:
    name = real_name.encode("utf-8").lower()          # strtolower(): ASCII-only, like PHP's C locale
    special = SPECIAL_CASES.get(name.decode("utf-8"))
    if special:
        return special[0], special[1], True
    gen = _glibc_random(sum((i + 1) * c for i, c in enumerate(name)))
    for _ in range(310):                               # srandom() discards 310 outputs
        next(gen)
    return FIRST_WORDS[_rand(gen, 0, 44)], LAST_WORDS[_rand(gen, 0, 39)], False


def wu_name(real_name: str) -> str:
    """The Wu-Tang name as displayed, e.g. wu_name("Marie Curie") == "Insane Observer"."""
    first, last, _ = _parts(real_name)
    return " ".join(f"{first} {last}".split())


def wu_name_bytes(real_name: str) -> bytes:
    """The exact bytes the server puts in the name block (Windows-1252 words, newlines kept)."""
    first, last, special = _parts(real_name)
    f, l = first.encode("cp1252"), last.encode("cp1252")
    return b" " + f + b"\n  " + l + b"\n" if special else f + b"\n " + l + b"\n"


if __name__ == "__main__":
    import sys
    print(wu_name(" ".join(sys.argv[1:])))
