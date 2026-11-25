import pytest
import sys
import tempfile
import textwrap
import os
import io
import csv
import discogs_ots as dots
from dataclasses import dataclass
from discogs_ots import OtsDiscogsToCsv
from discogs_ots import headers
from discogs_client import Client
from discogs_client.fetchers import LoggingDelegator, FilesystemFetcher

@pytest.fixture(scope="class")
def discogs_connection():
    # Filesystem client
    d = Client('test_client/0.1 +http://example.org')
    d._base_url = ''
    d._fetcher = LoggingDelegator(
            FilesystemFetcher(os.path.dirname(os.path.abspath(__file__)) + '/res')
        )
    d._verbose = True
    print (os.path.dirname(os.path.abspath(__file__)) + '/res')
    yield d

def test_load_release(monkeypatch, discogs_connection):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "12345", "-ua", "testus"])
    d = discogs_connection
    #r =  d.release(1799382)
    #print(r)
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 12345
    assert cr.artists == "Steve Earle"
    assert cr.non_filing_char == "0"
    assert cr.title == "Transcendental Blues"
    assert cr.formats == ["CD [HDCD, Album]"]
    #assert cr.label == "E-Squared, Artemis Records"
    assert cr.labels ==  ["E-Squared", "Artemis Records"]
    assert cr.country == "US"
    assert cr.year == 2000
    assert cr.genres == ["Rock", "Folk, World, & Country"]
    assert cr.styles == ["Country Rock", "Country"]
    tl = cr.tracklist
    assert len(tl) == 15
    (title, track_pos), track_info = next(iter(tl.items()))
    assert title == "Transcendental Blues"
    assert track_info.performed_by == "Steve Earle"
    assert track_info.written_by == ["Steve Earle"]

    assert cr.album_written_by == ["Steve Earle"]

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-id", "12", "-ua", "testus"])
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 12
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "No Extra Artists"
    assert cr.formats == ["LP [MP3, Album]"]
    assert cr.labels == ["First Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Electronic", "Shoe Gaze"]
    assert cr.styles == ["Modern Classical", "Chipmonk", "Ambient"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy"
    assert track_info.written_by == [] # no written by

    (title, track_pos), track_info = next(iter(tl.items()))
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy"
    assert track_info.written_by == []
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusi"
    assert track_info.performed_by == "Tom I Am & Tom I Am Not"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == [] # no written by

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == [] # no written by

    assert s.st.has_tl_only_in_record == 1

# check master is set, but tracklist was found in record
def test_load_release_with_check_master(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "13", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 13
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release + Master, No Extra Artists"
    assert cr.formats == ["LP [Album]"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Acid Shoe Gaze"]
    assert cr.styles == ["Modern Classical"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy and not Some Other Guy"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusi"
    assert track_info.performed_by == "Tom I Am & Tom I Am Not"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == [] # no written by

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == [] # no written by

    assert s.st.has_tl_only_in_record == 1

def test_load_release_with_master_tracklist(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "14", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 14
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release + Master, No Track List"
    assert cr.formats == ["LP"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Acid Shoe Gaze"]
    assert cr.styles == ["Modern Classical"]

    assert cr.credits.get("Master Blaster", []) == ["Drums", "More Drums", "Even More Drums"]
    assert cr.credits.get("Tortued Artist", []) == []
    assert cr.credits.get("Smooth Player", []) == ["Tasty Licks"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy in the Master"
    assert track_info.written_by == ["John B Buoy"]
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusi"
    assert track_info.performed_by == "Tom I Am & Tom I Am Not"
    assert track_info.written_by == ["Tortured Artist"] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == [] # no written by

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ["Evan Tully"]

    assert s.st.has_tl_only_in_record == 0
    assert s.st.has_tl_only_in_master == 1

# Top-level extra artists
def test_record_extraartists(monkeypatch, discogs_connection):

    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "15", "-ua", "testus", "-npr", "engineer"])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 15
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release with Extra Artists"
    assert cr.formats == ["Vinyl [Album]", "Gramophone [Wax]"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Deep Vibe", "Shoe Gaze"]
    assert cr.styles == ["Trad Classical"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy"
    assert track_info.written_by == ['Free Byrd'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusa"
    assert track_info.performed_by == "Tom I Aint, Tom I Am Not"
    assert track_info.written_by == ['Free Byrd'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['Song Writer Jr.'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == ['Free Byrd'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == ['Free Byrd'] 

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ['Free Byrd'] 

    columns = split_csv(s.csv_rows[15].strip())
    assert columns[dots.CSV_RELEASE_ID] == "15"
    assert columns[dots.CSV_ARTIST] == "Porch Chops & Tom J"
    assert columns[dots.CSV_TITLE] == "Release with Extra Artists"
    assert columns[dots.CSV_FORMATS] == f"1 {dots.CSV_FORMAT_VINYL}"
    assert columns[dots.CSV_LABELS] == "First Label"
    assert columns[dots.CSV_COUNTRY] == "UK"
    assert columns[dots.CSV_YEAR] == "2005"
    #assert columns[dots.CSV_GENRES] == "Deep Vibe|Shoe Gaze"
    #assert columns[dots.CSV_STYLES] == "Trad Classical"
    assert columns[dots.CSV_TRACKLIST] == '$t Title 1 / $r Performed by Some Guy $g Written by Free Byrd -- $t Scusa / $r Performed by Tom I Aint, Tom I Am Not $g Written by Free Byrd -- $t Title with, comma / $r Performed by Porch Chops & Tom J $g Written by Song Writer Jr. -- $t We\'re Number 4 / $r Performed by Winken, Blinken, and Nod $g Written by Free Byrd -- $t Penultimate Tune / $r Performed by Unknown $g Written by Free Byrd -- $t Finally, "right?" / $r Performed by Anonymous $g Written by Free Byrd'
    assert columns[dots.CSV_CREDITS] == "I P Freely(Guitar)"
    assert columns[dots.CSV_NON_PERFORMING_CREDITS] == 'John Dough(Engineer)'
    assert columns[dots.CSV_URL] == "https://www.discogs.com/release/15"

    assert s.st.has_ea_only_in_record == 1
    assert s.st.has_tl_only_in_record == 1
    assert s.st.has_tl_only_in_master == 0

# Top-level written-by with specific tracks
def test_record_extraartists_with_tracks(monkeypatch, discogs_connection):

    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "16", "-ua", "testus", "-ir", "Engineer, Gofer" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 16
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "4"
    assert cr.title == "The Release with Extra Artists"
    assert cr.formats == ["LP [Album]", "Gramophone [Wax]"]
    assert cr.labels == ["First Label"]
    assert cr.country == "UK"
    assert cr.year == 2015
    assert cr.genres == ["Deep Vibe", "Shoe Gaze"]
    assert cr.styles == ["Trad Classical"]
    assert cr.credits.get("I P Freely", []) == ["Guitar"]
    assert cr.credits.get("John Dough", []) == ["Kazoo"]
    assert cr.credits.get("The Third Man", []) == ["Zither", "Viola"]
    assert cr.credits.get("Just an Engineer", []) == []
    assert cr.credits.get("Not Just a Gofer", []) == ["Harp"]
    assert cr.credits.get("Free Byrd", []) == []

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy"
    assert track_info.written_by == ['Writer of A1 and A4'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusa"
    assert track_info.performed_by == "Tom I Aint, Tom I Am Not"
    assert track_info.written_by == ['Free Byrd'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['Song Writer Jr.'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == ['Writer of A1 and A4', 'Co-Writer of A4'] 
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == ['Writer of A5-A6'] 

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ['Writer of A5-A6'] 

    assert s.st.has_ea_only_in_record == 1
    assert s.st.has_tl_only_in_record == 1
    assert s.st.has_tl_only_in_master == 0

# Test record with non-performing roles
def test_record_non_performing_roles(monkeypatch, discogs_connection):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "16", "-ua", "testus", "-ir", "Engineer, Gofer", "-npr", "Zither, Producer, A&R" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 16
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "4"
    assert cr.title == "The Release with Extra Artists"
    assert cr.formats == ["LP [Album]", "Gramophone [Wax]"]
    assert cr.labels == ["First Label"]
    assert cr.country == "UK"
    assert cr.year == 2015
    assert cr.genres == ["Deep Vibe", "Shoe Gaze"]
    assert cr.styles == ["Trad Classical"]
    assert cr.credits.get("I P Freely", []) == ["Guitar"]
    assert cr.credits.get("John Dough", []) == ["Kazoo"]
    assert cr.credits.get("The Third Man", []) == ["Zither", "Viola"]
    assert cr.credits.get("Just an Engineer", []) == []
    assert cr.credits.get("Not Just a Gofer", []) == ["Harp"]
    assert cr.credits.get("Jack Ofalltrades", []) == ["Producer", "Guitar"]
    assert cr.credits.get("Jack Ofsometrades", []) == ["Producer", "A&R"]
    assert cr.credits.get("Free Byrd", []) == []

    columns = split_csv(s.csv_rows[16].strip())

    assert columns[dots.CSV_CREDITS] == "I P Freely(Guitar)|John Dough(Kazoo)|Jack Ofalltrades(Guitar)|The Third Man(Viola)|Not Just a Gofer(Harp)"
    assert columns[dots.CSV_NON_PERFORMING_CREDITS] == "Jack Ofalltrades(Producer)|Jack Ofsometrades(Producer,A&R)|The Third Man(Zither)"



def split_csv(csv_row):
    f = io.StringIO(csv_row)
    reader = csv.reader(f)
    cols = next(reader)
    col = 0
    columns = {}
    for h in headers.keys():
        columns[h] = cols[col]
        col += 1

    return columns
    
def test_main_release_has_extraartists(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cmr", "-id", "17", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 17
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release + Main Release, No Extra Artists in Release"
    assert cr.formats == ["LP"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "Cameroon"
    assert cr.year == 2005
    assert cr.genres == ["Acid Shoe Gaze"]
    assert cr.styles == ["Modern Classical"]
    assert cr.credits.get("Sam I Am", []) == ["Guitar"]
    assert cr.credits.get("John Boy", []) == ["Engineer"]
    assert cr.credits.get("Larry Byrd", []) == []
    assert cr.credits.get("I Wroteaverse", []) == []

    tl = cr.tracklist
    assert len(tl) == 8
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "A Clown with a Kazoo"
    assert track_info.written_by == ['Larry Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusa"
    assert track_info.performed_by == "Tom I Aint & Tom I Am Not"
    assert track_info.written_by == ['Larry Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['I Wroteaverse']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == ['Larry Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == ['Larry Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, right?"
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ['Larry Free Byrd']

    (title, track_pos), track_info = next(iterator)
    assert title == "Bonus Tracks-First Bonus"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['Larry Free Byrd']

    (title, track_pos), track_info = next(iterator)
    assert title == "Bonus Tracks-Second Bonus"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['I Wroteaverse']

    assert s.st.has_ea_only_in_main_release == 1

def test_per_track_extraartists(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cmr", "-id", "19", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 19
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release with Per Track Extra Artists"
    assert cr.formats == ["LP [Album]", "Gramophone [Wax]"]
    assert cr.labels == ["First Label"]
    assert cr.country == "Canada"
    assert cr.year == 2026
    assert cr.genres == ["Deep Vibe", "Shoe Gaze"]
    assert cr.styles == []
    assert cr.credits.get("I P Freely", []) == ["Guitar", "Bass Guitar", "Pedal Steel", "Washboard", "Organ"]
    assert cr.credits.get("John Marching", []) == ["Spoons"]
    assert cr.credits.get("John John", []) == []
    assert cr.credits.get("Larry Byrd", []) == []
    assert cr.credits.get("I Wroteaverse", []) == []

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy"
    assert track_info.written_by == ['John Buoy']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusa"
    assert track_info.performed_by == "Tom I Aint & Tom I Am Not"
    assert track_info.written_by == ['John John']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == ['Song Writer Jr.']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == ['Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == ['Free Byrd']
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ['Free Byrd']

    assert s.st.has_ea_only_in_record == 1
    assert s.st.has_ea_only_in_main_release == 0

# Some compilations albums have duplicate track names which need to be
# treated separately
def test_duplicate_track_names(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "20", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 20
    assert cr.artists == "Porch Chops & Tom J"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release + Master, No Extra Artists"
    assert cr.formats == ["LP [Album]"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Acid Shoe Gaze"]
    assert cr.styles == ["Modern Classical"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Some Guy and not Some Other Guy"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusi"
    assert track_info.performed_by == "Tom I Am & Tom I Am Not"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == "Porch Chops & Tom J"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == [] # no written by
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == [] # no written by

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, \"right?\""
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == [] # no written by

    assert s.st.has_tl_only_in_record == 1

def test_various_artists(monkeypatch, discogs_connection):

    # No extra artists
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-id", "21", "-ua", "testus" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    s.run()
    cr = s.current_record
    assert cr.id == 21
    assert cr.artists == "Various"
    assert cr.non_filing_char == "0"
    assert cr.title == "Release with Various"
    assert cr.formats == ["LP [Album]"]
    assert cr.labels == ["First Label", "Second Label"]
    assert cr.country == "UK"
    assert cr.year == 2005
    assert cr.genres == ["Deep Vibe"]
    assert cr.styles == ["Trad Classical"]

    tl = cr.tracklist
    assert len(tl) == 6
    iterator = iter(tl.items())
    (title, track_pos), track_info = next(iterator)
    assert title == "Title 1"
    assert track_info.performed_by == "Various"
    assert track_info.written_by == ["Various"]
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Scusa"
    assert track_info.performed_by == "Tom I Aint, Tom I Am Not"
    assert track_info.written_by == ["Various"]
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Title with, comma"
    assert track_info.performed_by == ""
    assert track_info.written_by == ["Song Writer Jr."]
    
    (title, track_pos), track_info = next(iterator)
    assert title == "We're Number 4"
    assert track_info.performed_by == "Winken, Blinken, and Nod"
    assert track_info.written_by == ["Various"]
    
    (title, track_pos), track_info = next(iterator)
    assert title == "Penultimate Tune"
    assert track_info.performed_by == "Unknown"
    assert track_info.written_by == ["Various"]

    (title, track_pos), track_info = next(iterator)
    assert title == "Finally, by Various"
    assert track_info.performed_by == "Anonymous"
    assert track_info.written_by == ["Various"]

    columns = split_csv(s.csv_rows[21].strip())
    assert columns[dots.CSV_ARTIST] == "Various"
    assert columns[dots.CSV_TRACKLIST] == "$t Title 1  -- $t Scusa / $r Performed by Tom I Aint, Tom I Am Not -- $t Title with, comma  $g Written by Song Writer Jr. -- $t We're Number 4 / $r Performed by Winken, Blinken, and Nod -- $t Penultimate Tune / $r Performed by Unknown -- $t Finally, by Various / $r Performed by Anonymous"

    assert s.st.has_tl_only_in_record == 1

def test_record_list(monkeypatch, discogs_connection):
    with tempfile.NamedTemporaryFile(mode='w+t', suffix='.txt', delete=False) as temp_file:
        try:
            temp_file.write("14\n15")
            temp_file.close() # Ensure data is written to disk
            monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-i", f"{temp_file.name}", "-ua", "testus" ])
            d = discogs_connection
            s = OtsDiscogsToCsv(d)
            s.run()
            assert 14 in s.csv_rows
            assert 15 in s.csv_rows
            assert 16 not in s.csv_rows
        finally:
            os.remove(temp_file.name)

    # Same test with cfg file
    with tempfile.NamedTemporaryFile(mode='w+t', suffix='.txt', delete=False) as temp_file, tempfile.NamedTemporaryFile(mode='w+t', suffix='.cfg', delete=False) as cfg_file:
        try:
            cfg = textwrap.dedent(f"""
                [api]
                user_token = 
                user_agent = userage

                [settings]
                input_file = {temp_file.name}
            """)

            cfg_file.write(cfg)
            cfg_file.close() # Ensure data is written to disk

            temp_file.write("14\n16")
            temp_file.close() # Ensure data is written to disk

            monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-i", f"{temp_file.name}", "-c", f"{cfg_file.name}"])
            d = discogs_connection
            s = OtsDiscogsToCsv(d)
            s.run()
            assert 14 in s.csv_rows
            assert 15 not in s.csv_rows
            assert 16 in s.csv_rows
        finally:
            os.remove(temp_file.name)
            os.remove(cfg_file.name)

# If the input file is a (previously generated) csv, make sure extra data is ignored (only extract release ids)
def test_record_list_from_csv(monkeypatch, discogs_connection):
    with tempfile.NamedTemporaryFile(mode='w+t', suffix='.txt', delete=False) as temp_file:
        try:
            temp_file.write("release_id,\ntitle\n")
            temp_file.write('14,"This is a title"\n')
            temp_file.write('15 "This is another title with whitespace separator"\n')
            temp_file.close() # Ensure data is written to disk
            monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-i", f"{temp_file.name}", "-ua", "testus" ])
            d = discogs_connection
            s = OtsDiscogsToCsv(d)
            s.run()
            assert 14 in s.csv_rows
            assert 15 in s.csv_rows
            assert 16 not in s.csv_rows
        finally:
            os.remove(temp_file.name)

@dataclass
class MockRelease:
    id: int

def test_record_query(monkeypatch, discogs_connection):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-qi", "-ua", "testus", "-ut", "1234567890" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    my_releases = [
            MockRelease(15),
            MockRelease(16),
            ]

    s.my_releases=my_releases
    s.run()
    assert 14 not in s.csv_rows
    assert 15 in s.csv_rows
    assert 16 in s.csv_rows

def test_new_records_only(monkeypatch, discogs_connection):
    with tempfile.NamedTemporaryFile(mode='w+t', suffix='.txt', delete=False) as input_file:
        try:
            input_file.write("14\n15")
            input_file.close() # Ensure data is written to disk
            monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-nro", "-qi", "-i", f"{input_file.name}", "-ua", "testus", "--user-token", "1334343" ])
            d = discogs_connection
            s = OtsDiscogsToCsv(d)

            my_releases = [
                MockRelease(14),
                MockRelease(15),
                MockRelease(16),
            ]
            s.my_releases=my_releases

            s.run()
            assert 14 not in s.csv_rows
            assert 15 not in s.csv_rows
            assert 16 in s.csv_rows
        finally:
            os.remove(input_file.name)

    with tempfile.NamedTemporaryFile(mode='w+t', suffix='.txt', delete=False) as input_file:
        try:
            input_file.write("14")
            input_file.close() # Ensure data is written to disk
            monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-nro", "-qi", "-i", f"{input_file.name}", "-ua", "testus", "--user-token", "1334343" ])
            d = discogs_connection
            s = OtsDiscogsToCsv(d)

            my_releases = [
                MockRelease(14),
                MockRelease(15),
                MockRelease(16),
            ]
            s.my_releases=my_releases

            s.run()
            assert 14 not in s.csv_rows
            assert 15 in s.csv_rows
            assert 16 in s.csv_rows
        finally:
            os.remove(input_file.name)

@dataclass
class MockReleaseDA:
    id: int
    date_added: str

def test_added_after_date(monkeypatch, discogs_connection):
    monkeypatch.setattr(sys, "argv", ["discogs_ots.py", "-cm", "-qi", "-ua", "testus", "-ut", "1234567890", "-aa", "2026-03-01" ])
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    my_releases = [
            MockReleaseDA(15, "2026-08-09"),
            MockReleaseDA(17, "2026-03-02"),
            MockReleaseDA(16, "2026-03-01"),
            MockReleaseDA(18, "2026-02-28"),
            MockReleaseDA(19, "2025-04-28")
            ]

    s.my_releases=my_releases
    s.run()
    assert 18 not in s.csv_rows
    assert 19 not in s.csv_rows
    assert 15 in s.csv_rows
    assert 17 in s.csv_rows
    assert 16 in s.csv_rows

    # include all
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    my_releases = [
            MockReleaseDA(15, "2026-08-09"),
            MockReleaseDA(18, "2026-04-28"),
            MockReleaseDA(19, "2026-04-28"),
            MockReleaseDA(17, "2026-03-02"),
            MockReleaseDA(16, "2026-03-01")
            ]

    s.my_releases=my_releases
    s.run()
    assert 18 in s.csv_rows
    assert 19 in s.csv_rows
    assert 15 in s.csv_rows
    assert 17 in s.csv_rows
    assert 16 in s.csv_rows

    # include none
    d = discogs_connection
    s = OtsDiscogsToCsv(d)
    my_releases = [
            MockReleaseDA(15, "2025-08-09"),
            MockReleaseDA(18, "2025-04-28"),
            MockReleaseDA(19, "2025-04-28"),
            MockReleaseDA(17, "2025-03-02"),
            MockReleaseDA(16, "2025-03-01")
            ]

    s.my_releases=my_releases
    s.run()
    assert 18 not in s.csv_rows
    assert 19 not in s.csv_rows
    assert 15 not in s.csv_rows
    assert 17 not in s.csv_rows
    assert 16 not in s.csv_rows





