"""The date must be in the writing that Gemini copied, and the closer look goes to the detail it asked for."""
import numpy as np
import pytest

from shoebox import dating
from shoebox.written import says

# What the print says, the date Gemini gave, and the part of it that the writing backs
CASES = [
    ("'84 8 14", "1984-08-14", "1984-08-14"), ("MAY 1973", "1973-05", "1973-05"), ("GREETINGS.. 1940", "1940", "1940"), ("AUG 84", "1984-08", "1984-08"),
    ("Summer 1984", "1984", "1984"), ("5/28/05", "1905-05-28", "1905-05-28"), ("5/8/84", "1984-05-08", "1984"), ("84 5 8", "1984-05-08", "1984-05-08"),
    ("1984-05-08", "1984-05-08", "1984-05-08"), ("14.8.84", "1984-08-14", "1984-08-14"), ("the fourth of July, nineteen forty-five", "1945-07-04", "1945-07-04"), ("nineteen forty-five", "1940", None),
    ("nineteen forty", "1940", "1940"), ("Nineteen hundred and five", "1905", "1905"), ("nineteen oh five", "1905", "1905"), ("two thousand and three", "2003", "2003"),
    ("two thousand and three", "2000", None), ("nineteen hundred", "1900", "1900"), ("nineteen hundred and five", "1900", None), ("Happy birthday", "1962", None),
    ("", "1962", None), ("Grandma aged 62", "1962", None), ("Xmas 62", "1962", "1962"), ("Christmas 1962", "1962-12-25", "1962-12"),
    ("1980s", "1980", None), ("the 60s", "1960", None), ("May 5 1984", "1905", None), ("July 14", "1914", None),
    ("Aug 05", "2005-08", "2005-08"), ("1 9 8 4", "1984", "1984"), ("19 84", "1984", "1984"), ("19__ 62", "1962", "1962"),
    ("14AUG84", "1984-08-14", "1984-08-14"), ("19840814", "1984-08-14", "1984-08-14"), ("840814", "1984-08-14", "1984-08-14"), ("July 4th 1950", "1950-07-04", "1950-07-04"),
    ("July 1950", "1950-07-04", "1950-07"), ("August 1950", "1950-07", "1950"), ("Sept. 21st, 1931", "1931-09-21", "1931-09-21"), ("twenty first of May 1931", "1931-05-01", "1931-05"),
    ("June 1940. Ada is 12", "1940-06-12", "1940-06-12"), ("19 05 84", "1905", None), ("19 05 84", "1984-05-19", "1984-05-19"), ("Photo no. 1962", "1962", "1962"),
    ("1984", "1985", None), ("8 14 84", "1914", None), ("12/25/62", "1962-12-25", "1962-12-25"), ("'62", "1962", "1962"),
    ("May 14 '62", "1962-05-14", "1962-05-14"), ("20 5 1962", "1962-05-20", "1962-05-20"), ("6 6 66", "1966-06-06", "1966-06-06"), ("5/84", "1984-05", "1984-05"),
    ("Easter, 1931", "1931-04-05", "1931"), ("1/9/40", "1940-01-09", "1940"), ("10-2-73", "1973", "1973"), ("በ1984 እ.ኤ.አ", "1984", "1984"),
    ("١٩٨٤", "1984", "1984"), ("Dec. 1899", "1899-12", "1899-12"), ("Eighteen ninety-eight", "1898", "1898"),
]


@pytest.mark.parametrize("text, date, backed", CASES)
def test_only_what_the_writing_says_is_exact(text, date, backed): assert says(text, date) == (backed, None)


def test_the_ethiopian_calendar_gives_two_years():
    for t, d in (("1976 ዓ.ም", "1984"), ("ጥር 1976 ዓ.ም.", "1976"), ("1976 E.C.", "1983-10")): assert says(t, d) == (None, (1983, 1984))


def test_a_date_without_its_writing_becomes_a_range():
    t = lambda back=False, **a: dating.tidy_answer({"year_from": 1962, "year_to": 1962, **a}, back); got = lambda a: (a["from"], a["to"], a["exact"])
    assert got(t(stamp_date="1962", stamp_text="JUL 62")) == (1962, 1962, "1962") and got(t(stamp_date="1962-07-04", stamp_text="JUL 62")) == (1962, 1962, "1962-07")
    assert got(t(stamp_date="1962")) == got(t(stamp_date="1962", stamp_text="Happy birthday")) == (1960, 1964, None)
    assert got(t(year_from=1950, year_to=1970, stamp_date="1962", stamp_text="KODAK")) == (1950, 1970, None)      # its own range is wide enough already
    assert got(t(True, back_text="Summer 1962", back_date="1962")) == (1962, 1962, "1962") and got(t(True, back_text="1976 ዓ.ም", back_date="1984")) == (1983, 1984, None)
    a = t(True, stamp_text="AUG 84", stamp_date="1984-08", back_text="Ada, June 1941", back_date="1941-06"); assert (got(a), a["how"]) == ((1941, 1941, "1941-06"), "back")      # the lab date is from a later copy


def test_a_closer_look_at_the_detail_itself():
    img = np.zeros((1000, 800, 3), np.uint8); d = dating.detail([100, 100, 200, 200]); assert d == (.05, .05, .2, .2) and dating.where(d) == "top left"
    assert dating.detail([400, 400, 800, 700])[2:] == (.39, .52) and dating.where(dating.detail([900, 450, 1000, 550])) == "bottom" and dating.where(dating.detail([450, 0, 550, 100])) == "left side"
    for bad in (None, [], "x", [1, 2, 3], [5, 5, 5, 5], [900, 0, 100, 50], [0, 0, 1000, 1000], [float("nan")] * 4, [None] * 4): assert dating.detail(bad) is None
    assert dating.enlarge(img, d)[:2] == b"\xff\xd8" and dating.enlarge(img, "top left")[:2] == b"\xff\xd8"


def test_the_prompt_is_general():
    said = dating.build_prompt({}, True) + dating.AGENT; assert all(w in said for w in ("hand-tinted", "reprint", "corners", "borders", "background"))
    assert not any(w in said.lower() for w in ("coca", "whinery", "proctor", "calendar on the wall", "pie town", "1940"))
