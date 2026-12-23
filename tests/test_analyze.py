from analyze import (GlibcRandom, PhpMtRand, consistency, rand_range, weighted_sum)


def test_consistency_counts_index_conflicts():
    # index 1 is claimed by two different words -> 1 conflict
    assert consistency([(1, "A"), (1, "B"), (2, "C")]) == (1, 0)


def test_consistency_counts_word_splits():
    # the same word lands on two indices -> 1 split (only legal if the list has duplicates)
    assert consistency([(1, "A"), (2, "A"), (3, "B")]) == (0, 1)


def test_glibc_random_matches_reference_sequence():
    g = GlibcRandom(1)
    assert [g.next() for _ in range(4)] == [1804289383, 846930886, 1681692777, 1714636915]


def test_glibc_seed_zero_behaves_like_one():
    a, b = GlibcRandom(0), GlibcRandom(1)
    assert [a.next() for _ in range(3)] == [b.next() for _ in range(3)]


def test_mt_rand_standard_mt19937_reference():
    # MT19937 init_genrand(1) first output is 1791095845; mt_rand() returns it >> 1
    assert PhpMtRand(1, php5_bug=False).next() == 1791095845 >> 1


def test_rand_range_scaling_like_php5():
    assert rand_range(0, 0, 9) == 0
    assert rand_range(2147483647, 0, 9) == 9
    assert rand_range(1073741824, 0, 9) == 5


def test_weighted_sum_positions_start_at_one():
    assert weighted_sum(b"abc", start=1) == 97 * 1 + 98 * 2 + 99 * 3


def test_linear_weights_explain_the_observed_anagram_pairs():
    for start in (0, 1, 2):
        assert weighted_sum(b"acb", start) == weighted_sum(b"bac", start)
        assert weighted_sum(b"bca", start) == weighted_sum(b"cab", start)
        assert weighted_sum(b"abc", start) != weighted_sum(b"cba", start)


def test_load_data_keeps_only_valid_observations(tmp_path):
    import json
    from analyze import load_data
    rows = [
        {"input": "n", "status": 200, "output": "Smilin� Warrior", "first": "Smilin�",
         "last": "Warrior", "repeat": False, "lossy_decode": True},
        {"input": "a", "status": 200, "output": "Violent Magician", "first": "Violent", "last": "Magician", "repeat": False},
        {"input": "a", "status": 200, "output": "Violent Magician", "first": "Violent", "last": "Magician", "repeat": True},
        {"input": "b", "status": 503, "output": None, "first": None, "last": None, "repeat": False},
    ]
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows))
    # the lost byte is read as the 0x92 quote seen in every other "-in’" word
    assert load_data(str(p)) == [(b"n", "Smilin’", "Warrior"), (b"a", "Violent", "Magician")]


def test_model_indices_is_case_insensitive_and_anagram_consistent():
    from analyze import model_indices
    assert model_indices("John") == model_indices("john") == model_indices("JOHN")
    assert model_indices("acb") == model_indices("bac")
    assert model_indices("abc") != model_indices("cba")
    i, j = model_indices("Donald Glover")
    assert 0 <= i < 45 and 0 <= j < 40


def test_build_dictionary_maps_indices_and_rejects_conflicts():
    import pytest
    from analyze import build_dictionary, model_indices
    firsts, lasts = build_dictionary([(b"acb", "Zexy", "Beggar"), (b"bac", "Zexy", "Beggar")])
    i, j = model_indices("acb")
    assert firsts == {i: "Zexy"} and lasts == {j: "Beggar"}
    with pytest.raises(ValueError):
        build_dictionary([(b"acb", "Zexy", "Beggar"), (b"bac", "Other", "Beggar")])


def test_load_data_can_exclude_special_cases(tmp_path):
    import json
    from analyze import load_data
    rows = [{"input": "Donald Glover", "status": 200, "first": "Childish", "last": "Gambino", "repeat": False},
            {"input": "a", "status": 200, "first": "Violent", "last": "Magician", "repeat": False}]
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows))
    assert load_data(str(p), exclude={"Donald Glover"}) == [(b"a", "Violent", "Magician")]
