import re

from app.codes import generate_code


def test_code_is_seven_letters_or_digits():
    assert re.fullmatch(r"[a-zA-Z0-9]{7}", generate_code())


def test_codes_are_different_each_time():
    # With 3.5 trillion possible codes, a repeat among 100 means a bug.
    codes = {generate_code() for _ in range(100)}

    assert len(codes) == 100
