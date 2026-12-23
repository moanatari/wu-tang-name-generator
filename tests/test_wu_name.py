"""The clone must reproduce every real answer recorded in results.jsonl."""
import json
from pathlib import Path

import pytest

from wu_name import FIRST_WORDS, LAST_WORDS, wu_name, wu_name_bytes

ROOT = Path(__file__).resolve().parent.parent
RECORDS = [r for r in map(json.loads, open(ROOT / "results.jsonl", encoding="utf-8"))
           if r["status"] == 200 and r.get("output")]
WITH_BYTES = [r for r in RECORDS if r.get("output_hex")]


def _id(r):
    return f"{r['phase']}:{r['input'][:24]!r}"


def _expected(r):
    # 3 early records lost the 0x92 byte to a since-fixed decoding bug; it is the cp1252 quote
    return r["output"].replace("�", "’")


@pytest.mark.parametrize("rec", RECORDS, ids=_id)
def test_matches_every_real_observation(rec):
    assert wu_name(rec["input"]) == _expected(rec)


@pytest.mark.parametrize("rec", WITH_BYTES, ids=_id)
def test_bytes_match_what_the_server_sent(rec):
    assert wu_name_bytes(rec["input"]) == bytes.fromhex(rec["output_hex"])


def test_word_lists_are_complete():
    assert len(FIRST_WORDS) == 45 and len(LAST_WORDS) == 40
    assert len(set(FIRST_WORDS)) == 45 and len(set(LAST_WORDS)) == 40


# ---- Review Focus (values copied from real answers) -------------------------------
def test_case_is_ignored():
    assert wu_name("john") == wu_name("John") == wu_name("JOHN") == "Tha Professional"


def test_spaces_are_not_trimmed():
    assert wu_name(" john") == "Tuff Leader"
    assert wu_name("john ") == "Lucky Observer"
    assert wu_name("  Jane   Doe  ") == "Sarkastik Madman"


def test_empty_name():
    assert wu_name("") == "Arrogant Ambassador"


def test_non_ascii_is_hashed_as_utf8_bytes_without_lowercasing():
    assert wu_name("josé") == "X-pert Watcher"
    assert wu_name("ÉLISE DURAND") == "Misunderstood Destroyer"
    assert wu_name("李小龍") == "Respected Swami"


def test_html_characters_are_not_escaped_before_hashing():
    assert wu_name("Tom & Jerry") == "Amateur Artist"
    assert wu_name('Dwayne "The Rock" Johnson') == "Irate Dreamer"


def test_seed_is_truncated_to_32_bits():
    assert wu_name("z" * 9000) == "Zexy Bandit"


def test_special_cases_ignore_case_but_not_spaces():
    assert wu_name("DONALD GLOVER") == "Childish Gambino"
    assert wu_name("Donald Glover ") == "Foolish Worlock"
    assert wu_name("Donald McKinley Glover") == "Smilin’ Leader"


def test_special_case_bytes_have_their_own_layout():
    assert wu_name_bytes("Gary Grice") == b" GZA\n  \n"
    assert wu_name_bytes("Russell Jones") == b" Ol\x92 Dirty\n  Bastard\n"
