import re

import pytest

from app.codes import generate_code, is_possible_code


def test_code_is_seven_letters_or_digits():
    assert re.fullmatch(r"[a-zA-Z0-9]{7}", generate_code())


def test_codes_are_different_each_time():
    # With 3.5 trillion possible codes, a repeat among 100 means a bug.
    codes = {generate_code() for _ in range(100)}

    assert len(codes) == 100


def test_our_own_codes_are_possible():
    assert all(is_possible_code(generate_code()) for _ in range(100))


@pytest.mark.parametrize("code", ["", "abcd1234", "a" * 10_000, "a-b", "a.b", "é", "\x00"])
def test_impossible_codes(code):
    assert not is_possible_code(code)
