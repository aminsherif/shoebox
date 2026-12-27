import datetime

import pytest
from conftest import fake_print

from shoebox import metadata as md
from shoebox.imaging import to_jpeg


@pytest.mark.parametrize("a,b,want", [("1984", None, "1984:07:01 12:00:00"), ("1984-08", None, "1984:08:15 12:00:00"), ("1984-08-14", None, "1984:08:14 12:00:00"), ("1930", "1939", "1934:07:01 12:00:00"), ("1984", "1984", "1984:07:01 12:00:00")])
def test_taken_at(a, b, want): assert md.taken_at(a, b) == want


@pytest.mark.parametrize("a,b", [("84", None), ("1984-13", None), ("1983-02-29", None), ("1700", None), (str(datetime.date.today().year + 2), None), ("1984", "1980"), ("", None), (None, None)])
def test_bad_dates(a, b):
    with pytest.raises(md.DateError): md.taken_at(a, b)


def test_written_and_read_back(tmp_path):
    p = tmp_path / "a photo.jpg"; p.write_bytes(to_jpeg(fake_print()))
    cap = 'Almaz አልማዝ & José\n-execute\n-Artist=x "quoted" $(id)'
    md.write(p, "1984-08-14", None, cap, ["Almaz", "አበበ", "Zoë"])
    got = md.read(p); want = 'Almaz አልማዝ & José -execute -Artist=x "quoted" $(id)'
    assert got["DateTimeOriginal"] == got["CreateDate"] == "1984:08:14 12:00:00"
    assert got["ImageDescription"] == got["Description"] == got["Caption-Abstract"] == got["XPTitle"] == want
    assert got["PersonInImage"] == ["Almaz", "አበበ", "Zoë"] and "Artist" not in got
    md.write(p, "1951", "1955", "", [])                       # writing again replaces, and before 1970 works
    assert md.read(p)["DateTimeOriginal"] == "1953:07:01 12:00:00" and "between 1951 and 1955" in md.read(p)["UserComment"]


def test_failure_is_loud(tmp_path):
    p = tmp_path / "x.jpg"; p.write_text("not a jpeg")
    with pytest.raises(RuntimeError): md.write(p, "1984", None, "x")
