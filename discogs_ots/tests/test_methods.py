import pytest
import re
import sys
from discogs_ots import OtsDiscogsToCsv
from discogs_ots import TrackInfo
import discogs_ots as dots

# remove for now, not needed?
def dont_test_sort(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])

    s = OtsDiscogsToCsv()
    assert s.sort_track_pos(("A3", '')) == ("A", "00003")
    assert s.sort_track_pos(("3", '')) == ("", "00003")
    assert s.sort_track_pos(("30", '')) == ("", "00030")
    assert s.sort_track_pos(("1-1", '')) == ("00001", "00001")
    assert s.sort_track_pos(("10-1", '')) == ("00010", "00001")
    mixed = {
            '1-2' : ('a', []), 
            '1-1' : ('a', []), 
            '3-2' : ('a', []), 
            '1-3' : ('a', []), 
            '3-26' : ('a', []), 
            'd3' : ('a', []),
            'A5' : ('a', []),
            '1' : ('a', []),
            'C' : ('a', []),
            '3-7' : ('a', []) 
    }
    mixed_expected = [
            ('1' , ('a', [])),
            ('1-1' , ('a', [])),
            ('1-2' , ('a', [])),
            ('1-3' , ('a', [])),
            ('3-2' , ('a', [])),
            ('3-7' , ('a', [])),
            ('3-26' , ('a', [])),
            ('A5' , ('a', [])),
            ('C' , ('a', [])),
            ('d3' , ('a', []))
            ]
    mixed_actual = sorted(mixed.items(), key=s.sort_track_pos)
    assert mixed_actual == mixed_expected

def test_fix_artist(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    assert s.remove_disambiguation("Joe Guitar") == "Joe Guitar"
    assert s.remove_disambiguation("Joe Guitar(1)") == "Joe Guitar"
    assert s.remove_disambiguation("Joe Guitar (2)") == "Joe Guitar"
    assert s.remove_disambiguation("Joe Guitar  (3)") == "Joe Guitar"
    assert s.remove_disambiguation("Joe Guitar  (4) ") == "Joe Guitar"

def test_ignore_role(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus", "--ignore-roles", 'rolea, role b, role C'])
    s = OtsDiscogsToCsv()
    assert s.ignore_role("rolec") is False
    assert s.ignore_role("rolea") is True
    assert s.ignore_role("role") is False
    assert s.ignore_role("role b") is True
    assert s.ignore_role("role B") is True
    assert s.ignore_role("role c") is True
    assert s.ignore_role("role b plus") is True # ignore role is contained in role

def test_non_performing_role(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus", "--non-performing-roles", 'rolea, role b, role C'])
    s = OtsDiscogsToCsv()
    assert s.non_performing_role("rolec") is False
    assert s.non_performing_role("rolea") is True
    assert s.non_performing_role("role") is False
    assert s.non_performing_role("role b") is True
    assert s.non_performing_role("role B") is True
    assert s.non_performing_role("role c") is True
    assert s.non_performing_role("role b plus") is True # ignore role is contained in role


def test_written_by_in_role(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    assert s.is_written_by_in_role('not in here') is False
    assert s.is_written_by_in_role('Written By') is True
    assert s.is_written_by_in_role('written-By') is True
    assert s.is_written_by_in_role('composed by') is True
    assert s.is_written_by_in_role('composed-by') is True
    assert s.is_written_by_in_role('is composed-by') is True
    assert s.is_written_by_in_role('is written-by i think') is True
    assert s.is_written_by_in_role(' written by') is True

def test_split_roles(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    assert s.split_roles("a, b[c, d]") == ["a", "b[c, d]"]
    assert s.split_roles("a, b") == ["a", "b"]
    assert s.split_roles("a, b, cdefg") == ["a", "b", "cdefg"]
    assert s.split_roles("a, b[this is a longer list, with a comma], cdefg") == ["a", "b[this is a longer list, with a comma]", "cdefg"]

    assert s.split_roles("Photography By [Pages 11, 12]") == ["Photography By [Pages 11, 12]"]

def test_clean_role(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()

    assert s.clean_role_name("Drums") == "Drums"
    assert s.clean_role_name("Guitar [Acoustic]") == "Guitar"
    assert s.clean_role_name("Bass[Acoustic]") == "Bass"
    assert s.clean_role_name("Guitar[Acoustic] ") == "Guitar"
    assert s.clean_role_name("Guitar[Electric], Vocals ") == "Guitar, Vocals"
    assert s.clean_role_name("Guitar[Electric], Vocals[Falsettos] ") == "Guitar, Vocals"

def test_expand_track_positions(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    track_list = {
            ('track 1', 'a1') : TrackInfo(),
            ('track 2', 'a2') : TrackInfo(),
            ('track 3', 'b1') : TrackInfo(),
            ('track 4', 'b2') : TrackInfo(),
            ('track 5', 'b3') : TrackInfo(),
            ('track 6', '6') : TrackInfo()
            }
    track_positions = [t[1] for t in track_list.keys()]
    assert s.expand_tracks("a1, a2", track_positions) == (["a1", "a2"], False)
    assert s.expand_tracks("a1; a2", track_positions) == (["a1", "a2"], False)
    assert s.expand_tracks("a1 to a2", track_positions) == (["a1", "a2"], True)
    assert s.expand_tracks("a1 to b1", track_positions) == (["a1", "a2", "b1"], True)
    assert s.expand_tracks("a1 - b2", track_positions) == (["a1", "a2", "b1", "b2"], True)
    assert s.expand_tracks("a1-a2", track_positions) == (["a1", "a2"], True)
    assert s.expand_tracks("b2 to 6", track_positions) == (["b2", "b3", "6"], True)
    assert s.expand_tracks("b2 to b2", track_positions) == (["b2"], True)

    assert s.expand_tracks("A5 to A6", ["A1", "A2", "A3", "A4", "A5", "A6"]) == (["A5", "A6"], True)
    # Some invalid cases
    assert s.expand_tracks("A5 to A7", ["A1", "A2", "A3", "A4", "A5", "A6"]) == ([], True)
    assert s.expand_tracks("b2 to 7", track_positions) == ([], True)
    assert s.expand_tracks("a2 to a1", track_positions) == ([], True)
    assert s.expand_tracks("b1 to a2", track_positions) == ([], True)
    assert s.expand_tracks("1 to 6", track_positions) == ([], True)
    assert s.expand_tracks("C1", track_positions) == ([], False)

    # track positions contain dash
    track_positions = ["1-1", "1-2", "1-3", "2-1"]
    assert s.expand_tracks("1-1, 1-2", track_positions) == (["1-1", "1-2"], False)
    assert s.expand_tracks("1-1 to 1-3", track_positions) == (["1-1", "1-2", "1-3"], True)

    # Second track in range is implied:
    track_positions = ["A1", "A2", "A3", "A4"]
    assert s.expand_tracks("A1-2", track_positions) == (["A1", "A2"], True)
    assert s.expand_tracks("A1-3", track_positions) == (["A1", "A2", "A3"], True)
    assert s.expand_tracks("A1-5", track_positions) == ([], True)

def test_fix_year(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus", "--ignore-roles", 'rolea, role b'])
    s = OtsDiscogsToCsv()
    assert s.fix_year("2016") == 2016
    assert s.fix_year("2016.0") == 2016
    assert s.fix_year("") == 0
    assert s.fix_year("0") == 0
    assert s.fix_year("0.0") == 0
    assert s.fix_year("not") == 0

def test_calculate_245_indicators(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    assert s.calculate_245_indicators("The Beatles") == "14"
    assert s.calculate_245_indicators("the Beatles", True) == "04"
    assert s.calculate_245_indicators("Thebus", True) == "00"
    assert s.calculate_245_indicators("An American in Paris") == "13"
    assert s.calculate_245_indicators("A Hard Day's Night") == "12"
    # Parenthetical & Bracketed Articles
    assert s.calculate_245_indicators("(The) Thing") == "16"
    assert s.calculate_245_indicators("[An] Example Title") == "15"
    assert s.calculate_245_indicators(' "The" Wall') == "16"
    # Apostrophe-Delimited Articles (No trailing space)
    assert s.calculate_245_indicators("L'enfant") == "12"
    assert s.calculate_245_indicators("Dell'arte") == "15"
    assert s.calculate_245_indicators("Un'avventura") == "13"
    assert s.calculate_245_indicators("Les Misérables") == "14"
    assert s.calculate_245_indicators("Kind of Blue") == "10"
    assert s.calculate_245_indicators("Abbey Road") == "10"
    assert s.calculate_245_indicators("The Dark Side of the Moon") == "14"

def test_convert_format_for_csv(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "11111", "-ua", "testus"])
    s = OtsDiscogsToCsv()
    f1 = [
        {
            "name": "CD",
            "qty": "5",
            "descriptions": [
                "Album",
                "Reissue"
            ]
        },
        {
            "name": "Box Set",
            "qty": "1",
            "descriptions": [
                "Compilation"
            ]
        }
    ]
    assert s.convert_format_for_csv(f1) == f"5 {dots.CSV_FORMAT_CD}"

    f2 = [
        {
            "name": "Box Set",
            "qty": "1",
            "descriptions": [
                "Compilation"
            ]
        },
        {
            "name": "CD",
            "qty": "1",
        }
    ]
    assert s.convert_format_for_csv(f2) == f"1 {dots.CSV_FORMAT_CD}"

    f3 = [
        {
            "name": "Vinyl",
            "qty": "1",
        }
    ]
    assert s.convert_format_for_csv(f3) == f"1 {dots.CSV_FORMAT_VINYL}"

    f4 = [
        {
            "name": "Vinyl",
            "qty": "1",
            "descriptions": [
                '10"',
                "Reissue"
            ]
        },
    ]
    assert s.convert_format_for_csv(f4) == f"1 {dots.CSV_FORMAT_LP10}"

    f5 = [
        {
            "name": "Not Vinyl",
            "qty": "1",
            "descriptions": [
                "Reissue"
            ]
        },
    ]
    assert s.convert_format_for_csv(f5) == f"{dots.CSV_FORMAT_UNDETERMINED}"

    f6 = [
        {
            "name": "DVD",
            "qty": "4",
            "descriptions": [
                "Reissue"
            ]
        },
    ]
    assert s.convert_format_for_csv(f6) == f"4 {dots.CSV_FORMAT_DVD}"

    f7 = [
        {
            "name": "Vinyl",
            "qty": "1",
            "descriptions": [
                '10"',
                "78 RPM"
            ]
        },
    ]
    assert s.convert_format_for_csv(f7) == f"1 {dots.CSV_FORMAT_LP10}"

    assert s.convert_format_for_csv([]) == f"{dots.CSV_FORMAT_UNDETERMINED}"
    assert s.convert_format_for_csv(None) == f"{dots.CSV_FORMAT_UNDETERMINED}"
