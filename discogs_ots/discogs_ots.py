import discogs_client
from discogs_client.exceptions import HTTPError
import csv
from pathlib import Path
import time
import argparse
import sys
import os
import io
import re
import contextlib
import html
import datetime
from dataclasses import dataclass, field
import pprint
import configparser
import json
import traceback
from collections import Counter

DEBUG_LOG=False

API_ROLE = "role"
API_WRITTEN_BY = "Written-By"
API_WRITTEN_BY_NO_DASH = "Written By"
API_COMPOSED_BY = "Composed-By"
API_COMPOSED_BY_NO_DASH = "Composed By"
API_POSITION = "position"
API_EXTRAARTISTS = "extraartists"
API_TYPE_ = "type_"
API_TITLE = "title"
API_NAME = "name"
API_TRACKS = "tracks"
API_TRACKLIST = "tracklist"
API_TRACK_TYPE_TRACK = "track"
API_TRACK_TYPE_INDEX = "index"
API_TRACK_SUB_TRACKS = "sub_tracks"
API_ARTISTS = "artists"
API_JOIN = "join"
API_CATNO = "catno"
API_QTY = "qty"
API_DESCRIPTIONS = "descriptions"

CSV_RELEASE_ID="release_id=024 7#"
CSV_ARTIST="artist=100"
CSV_NON_FILING_CHAR="non-filing characters=245##"
CSV_TITLE="title=245"
CSV_FORMATS="formats=300$a"
CSV_LABELS="labels=264$b"
CSV_COUNTRY="country=264$a"
CSV_YEAR="year=264$c"
CSV_GENRES="genres"
CSV_STYLES="styles"
CSV_TRACKLIST="tracklist=505 00"
CSV_CREDITS="credits=511"
CSV_NON_PERFORMING_CREDITS="non-performing credits=508"
CSV_URL="url=856 42 $u"

CSV_COL_SEPARATOR=","
CSV_ITEM_SEPARATOR1="|"
CSV_ITEM_SEPARATOR2="++"
CSV_TRACKLIST_SEPARATOR1=" -- "

CSV_FORMAT_UNDETERMINED="UNDETERMINED"
CSV_FORMAT_LP10="Sound Disc (LP Long Play 10 inch)"
CSV_FORMAT_VINYL="Sound Disc (LP Long Play 12 inch)"
CSV_FORMAT_CD="Sound Disc (Compact Disc CD)"
CSV_FORMAT_DVD="DV"

VARIOUS='various'

headers = {
   CSV_RELEASE_ID : '',
   CSV_ARTIST : '',
   CSV_NON_FILING_CHAR : '',
   CSV_TITLE : '',
   CSV_FORMATS : '',
   CSV_LABELS : '',
   CSV_COUNTRY : '',
   CSV_YEAR : '',
   #CSV_GENRES : '', # deleted 11/20/26
   #CSV_STYLES : '', # deleted 11/20/26
   CSV_TRACKLIST : {},
   CSV_CREDITS : '',
   CSV_NON_PERFORMING_CREDITS : '',
   CSV_URL : ''
   }

CFG_SETTINGS="settings"
CFG_API="api"

CFG_RELEASE_ID="release_id"
CFG_INPUT_FILE="input_file"
CFG_OUTPUT_FILE="output_file"
CFG_LOG_FILE="log_file"
CFG_QUERY_FOR_IDS="query_for_ids"
CFG_IGNORE_ROLES="ignore_roles"
CFG_NON_PERFORMING_ROLES="non_performing_roles"
CFG_USER_AGENT="user_agent"
CFG_USER_TOKEN="user_token"
CFG_ADDED_AFTER_DATE="added_after_date"
CFG_LOG_ALL_ROLES="log_all_roles"
CFG_NEW_RECORDS_ONLY="new_records_only"
CFG_CHECK_MASTER="check_master"
CFG_CHECK_MAIN_RELEASE="check_main_release"
CFG_DUMP_JSON="dump_json"
CFG_WRITE_MRK="write_mrk"

""" 
Read the discogs record information and format it into a .csv (or .mrk) record.
"""

@dataclass
class TrackInfo:
    performed_by: str = ''
    written_by:  list = field(default_factory=list) 

@dataclass
class RecordInfo:
    id: int = 0

    artists: str = ''

    non_filing_char: str = ''

    title: str = ''

    formats:  list = field(default_factory=list) 

    labels:  list = field(default_factory=list) 

    country: str = ''
    year: str = ''

    genres:  list = field(default_factory=list) 

    styles:  list = field(default_factory=list) 

    tracklist:  dict = field(default_factory=dict) # (title, position) : TrackInfo

    # This collects the list of roles for each "extra artist" found
    # in the record. It does not include written-by/composed-by since
    # those are handled per track.
    credits: dict = field(default_factory=dict) # extraartist : role

    # if a "written-by" is encountered for the entire album, it is
    # used as the default if a written-by is not encountered for a track
    # or for particular tracks. The precedence is:
    #  1. Written-By found in the extraartists for a track in the tracklist
    #  2. Written-By found in the album-level extra-artists with a list of tracks
    #  3. Written-By found in the album-level extra-artists with a list of tracks
    album_written_by:  list = field(default_factory=list) 

    # if an album level extra artist contains a written by with
    # a tracks element (so only particular tracks are written by
    # that artist), store the artist : tracks here so it
    # can be checked with the track list is processed
    album_written_by_tracks:  dict = field(default_factory=dict) 

@dataclass
class RecordStats:
    ea_found_in_record = False
    ea_found_in_master = False
    ea_found_in_main_release = False

    tl_found_in_record = False
    tl_found_in_master = False

    tl_ea_found_in_record = False
    tl_ea_found_in_master = False

@dataclass
class AllStats:
    has_ea_only_in_record = 0
    has_ea_only_in_master = 0
    has_ea_only_in_main_release = 0
    has_ea_in_record_and_master = 0
    no_ea = 0

    has_tl_only_in_record = 0
    has_tl_only_in_master = 0
    has_tl_in_record_and_master = 0
    no_tl = 0

    has_tl_ea_only_in_record = 0
    has_tl_ea_only_in_master = 0
    has_tl_ea_in_record_and_master = 0
    no_tl_ea = 0

    records = 0


class OtsDiscogsToCsv:
    # test cases will pass a test client
    def __init__(self, discogs_test_client=None):
        self.requests=0
        self.release_id = 0
        self.d = None

        # Use for testing
        self.test_case = False
        self.my_releases = None

        # dict record id : csv row
        self.csv_rows = {}

        if discogs_test_client:
            self.d = discogs_test_client
            self.test_case = True
            self.mrk_records = {}

        self.current_record = None

        self.start = datetime.datetime.now()

        self.ignore_roles = []

        self.non_performing_roles = []

        self.added_after_date = None

        self.all_roles = {}

        args = self.parse_arguments()
        config = None
        if args.config:
            if not os.path.exists(args.config):
                print(f'Error: {args.config} does not exist', file=sys.stderr)
                sys.exit(1)

            config = configparser.ConfigParser()
            config.read(args.config)

        output_file = None
        if args.output_file:
            output_file = args.output_file
        elif config and config.has_option(CFG_SETTINGS,CFG_OUTPUT_FILE):
            output_file = config[CFG_SETTINGS][CFG_OUTPUT_FILE]

        self.input_file = None
        if args.input_file:
            self.input_file = args.input_file
        elif config and config.has_option(CFG_SETTINGS,CFG_INPUT_FILE):
            self.input_file = config[CFG_SETTINGS][CFG_INPUT_FILE]

        if args.release_id:
            self.release_id = args.release_id
        elif config and config.has_option(CFG_SETTINGS,CFG_RELEASE_ID):
            self.release_id = config[CFG_SETTINGS][CFG_RELEASE_ID]

        log_file = None
        if args.log_file:
            log_file = args.log_file
        elif config and config.has_option(CFG_SETTINGS,CFG_LOG_FILE):
            log_file = config[CFG_SETTINGS][CFG_LOG_FILE]

        self.user_agent = None
        if args.user_agent:
            self.user_agent = args.user_agent
        elif config and config.has_option(CFG_API,CFG_USER_AGENT):
            self.user_agent = config[CFG_API][CFG_USER_AGENT]

        self.user_token = None
        if args.user_token:
            self.user_token = args.user_token
        elif config and config.has_option(CFG_API,CFG_USER_TOKEN):
            self.user_token = config[CFG_API][CFG_USER_TOKEN]

        self.query_for_ids = False
        if args.query_for_ids:
            self.query_for_ids = True
        elif config and config.has_option(CFG_SETTINGS,CFG_QUERY_FOR_IDS):
            self.query_for_ids = config[CFG_SETTINGS][CFG_QUERY_FOR_IDS]

        ignore_roles = None
        if args.ignore_roles:
            ignore_roles = args.ignore_roles.strip()
        elif config and config.has_option(CFG_SETTINGS,CFG_IGNORE_ROLES):
            ignore_roles = config[CFG_SETTINGS][CFG_IGNORE_ROLES].strip()

        non_performing_roles = None
        if args.non_performing_roles:
            non_performing_roles = args.non_performing_roles.strip()
        elif config and config.has_option(CFG_SETTINGS,CFG_NON_PERFORMING_ROLES):
            non_performing_roles = config[CFG_SETTINGS][CFG_NON_PERFORMING_ROLES].strip()

        self.log_all_roles = False
        if args.log_all_roles:
            self.log_all_roles = True
        elif config and config.has_option(CFG_SETTINGS,CFG_LOG_ALL_ROLES):
            self.log_all_roles = config[CFG_SETTINGS][CFG_LOG_ALL_ROLES]

        self.new_records_only = False
        if args.new_records_only:
            self.new_records_only = True
        elif config and config.has_option(CFG_SETTINGS,CFG_NEW_RECORDS_ONLY):
            self.new_records_only = config[CFG_SETTINGS][CFG_NEW_RECORDS_ONLY]

        added_after_str = None
        if args.added_after_date:
            added_after_str = args.added_after_date.strip()
        elif config and config.has_option(CFG_SETTINGS,CFG_ADDED_AFTER_DATE):
            added_after_str = config[CFG_SETTINGS][CFG_ADDED_AFTER_DATE].strip()
        if added_after_str:
            try:
                self.added_after_date = datetime.datetime.fromisoformat(added_after_str.strip())
            except ValueError as e:
                print(f"Invalid date ({added_after_str}: {e}", file=sys.stderr)
                sys.exit(1)

        self.check_master = False
        if args.check_master:
            self.check_master = True
        elif config and config.has_option(CFG_SETTINGS,CFG_CHECK_MASTER):
            self.check_master = config[CFG_SETTINGS][CFG_CHECK_MASTER]

        self.check_main_release = False
        if args.check_main_release:
            self.check_main_release = True
        elif config and config.has_option(CFG_SETTINGS,CFG_CHECK_MAIN_RELEASE):
            self.check_main_release = config[CFG_SETTINGS][CFG_CHECK_MAIN_RELEASE]

        self.write_mrk = False
        if args.write_mrk:
            self.write_mrk = True
        elif config and config.has_option(CFG_SETTINGS,CFG_WRITE_MRK):
            self.write_mrk = config[CFG_SETTINGS][CFG_WRITE_MRK]

        self.dump_json = False
        if args.dump_json:
            self.dump_json = True
        elif config and config.has_option(CFG_SETTINGS,CFG_DUMP_JSON):
            self.dump_json = config[CFG_SETTINGS][CFG_DUMP_JSON]

        self.json_out = None
        if self.dump_json:
            if output_file:
                json_file = Path(output_file).with_suffix('.json')
                try:
                    self.json_out = open(json_file, mode='x', encoding='utf-8')
                except FileExistsError:
                    print (f'{json_file} already exists', file=sys.stderr)
                    sys.exit(1)
            else:
                sys.stdout.reconfigure(encoding='utf-8') # Keep PowerShell happy!
                self.json_out = sys.stdout

        if ignore_roles:
            for r in ignore_roles.split(','):
                rs = r.strip()
                if rs:
                    self.ignore_roles.append(rs)

        if non_performing_roles:
            for r in non_performing_roles.split(','):
                rs = r.strip()
                if rs:
                    self.non_performing_roles.append(rs)

        self.out = None
        self.mrk_out = None
        if output_file:
            try:
                self.out = open(output_file, mode='x', encoding='utf-8')
            except FileExistsError:
                print (f'{output_file} already exists', file=sys.stderr)
                sys.exit(1)
            if self.write_mrk:
                mrk_file = Path(output_file).with_suffix('.mrk')
                try:
                    self.mrk_out = open(mrk_file, mode='x', encoding='utf-8')
                except FileExistsError:
                    print (f'{mrk_file} already exists', file=sys.stderr)
                    sys.exit(1)
        else:
            sys.stdout.reconfigure(encoding='utf-8') # Keep PowerShell happy!
            self.out = sys.stdout
            if self.write_mrk:
                self.mrk_out = self.out

        self.log_out = None
        if log_file:
            try:
                self.log_out = open(log_file, mode='x', encoding='utf-8')
            except FileExistsError:
                print (f'{log_file} already exists', file=sys.stderr)
                sys.exit(1)
        elif output_file:
            log_file = Path(output_file).with_suffix('.log')
            try:
                self.log_out = open(log_file, mode='x', encoding='utf-8')
            except FileExistsError:
                print (f'{log_file} already exists', file=sys.stderr)
                sys.exit(1)
        else:
            sys.stdout.reconfigure(encoding='utf-8') # Keep PowerShell happy!
            self.log_out = self.out

        if not self.user_agent:
            print ('user_agent must be specified', file=sys.stderr)
            sys.exit(1)

        if not self.user_token and self.query_for_ids:
            print ("A user token is required for the query option", file=sys.stderr)
            sys.exit(1)

        if self.added_after_date:
            if not self.query_for_ids:
                print ("added-after-date also requires query-for-ids", file=sys.stderr)
                sys.exit(1)

        if self.new_records_only:
            if not self.query_for_ids or not self.input_file:
                print ("new-records-only also requires input-file and query-for-ids", file=sys.stderr)
                sys.exit(1)
        else:
            entered = 0
            if self.query_for_ids:
                entered += 1 
            if self.input_file:
                entered += 1 
            if self.release_id:
                entered += 1 
            if entered > 1:
                print ("Only one of input-file, query-for-ids, or release-id can be entered", file=sys.stderr)
                sys.exit(1)

            if not self.release_id and not self.query_for_ids and not self.input_file:
                print ("Enter input-file, query-for-ids or release-id", file=sys.stderr)
                sys.exit(1)

    def run(self):
        if not self.d:
            self.d = discogs_client.Client(self.user_agent,user_token=self.user_token)

        self.init_csv()

        self.st = AllStats()

        if self.release_id:
            print (f"Getting release ID {self.release_id}", flush=True)
            self.get_record_data(self.release_id)
            self.st.records = 1
            self.log_final_stats()
            return


        my_releases = []
        if self.query_for_ids:
            print (f"Querying Discogs for records", flush=True)
            if self.test_case:
                my_releases = self.my_releases
            else:
                me = self.d.identity()
                my_releases = me.collection_folders[0].releases

            records_to_skip = [] 
            if self.new_records_only:
                try: 
                    with open(self.input_file, mode='r', newline='', encoding='utf-8') as file:
                        for row in file:
                            release_id_i = self.extract_release_id(row)
                            if release_id_i and release_id_i > 0:
                                records_to_skip.append(release_id_i)
                except OSError:
                    print (f'{self.input_file} could not be opened.', file=sys.stderr)
                    sys.exit(1)

            seen = {}
            duplicates = []

            if self.added_after_date and not self.test_case: # test case already sorted
                my_releases.sort('added', 'desc')

            for r in my_releases:
                if r.id in seen:
                    self.writelog(f'Skipping duplicate record ID {r.id}')
                    duplicates.append(r.id)
                    continue
                else:
                    seen[r.id] = None

                if not self.check_date_added(r):
                    break

                if r.id not in records_to_skip:
                    if self.get_record_data(r.id):
                        self.st.records += 1
                        if self.st.records % 100 == 0:
                            print ("")
                            print (f"Retrieved {self.st.records} records")
                        else: 
                            print (".", end="", flush=True)
                    if not self.test_case:
                        time.sleep(1)
        else:
            try:
                with open(self.input_file, mode='r', newline='', encoding='utf-8') as file:
                    # Iterate through each row
                    print (f"Querying Discogs for records in file {self.input_file}")
                    for row in file:
                        release_id_i = self.extract_release_id(row)
                        if release_id_i and release_id_i > 0:
                            if self.get_record_data(f'{release_id_i}'):
                                self.st.records += 1
                                if self.st.records % 100 == 0:
                                    print ("")
                                    print (f"Retrieved {self.st.records} records")
                                else: 
                                    print (".", end="", flush=True)
                            if not self.test_case:
                                time.sleep(1)
            except OSError:
                print (f'{self.input_file} could not be opened.', file=sys.stderr)
                sys.exit(1)

        self.log_final_stats()

    def check_date_added(self, r):
        if not self.added_after_date:
            return True
        # Discogs API returns date_added as an ISO string or datetime
        date_added = r.date_added
        if isinstance(date_added, str):
            date_added = datetime.datetime.fromisoformat(date_added)

        # Strip timezone info if needed for clean comparison
        if (date_added.tzinfo is not None
            and self.added_after_date.tzinfo is None):
            date_added = date_added.replace(tzinfo=None)

        if date_added < self.added_after_date:
            self.writelog(
                f"Stopping on release {r.id}: added on {date_added} (before {self.added_after_date})", debug=False
            )
            return False
        return True

    # read ID from first position in file, ignore anything that comes after.
    def extract_release_id(self, row):
        release_id = None
        match = re.match(r"^\s*(\d+)", row)
        if match:
            release_id = int(match.group(1))
        return release_id

    def get_record_data(self, release_id):
        release_id_i = self.to_int(release_id)

        if release_id_i == 0:
            self.writelog(f'Skipping invalid record ID {release_id}', debug=False)
            return False

        self.rs = RecordStats()

        if not self.setup_release(release_id):
            return False

        if self.dump_json:
            formatted_json = json.dumps(self.release.data, indent=4, sort_keys=True)
            header = f' Record {release_id_i} '.center(72, '#')
            self.json_out.write(f"{header}\n{formatted_json}\n\n")

        self.requests += 1

        self.current_record = RecordInfo()
        self.current_record.id = release_id_i

        self.master = False
        self.main_release = False

        self.store_record_data()

        # read the tracklist from the master if not found in release
        master_record = None
        if self.check_master and self.release.master and not self.rs.tl_found_in_record:
            self.master = True
            master_record = self.d.master(self.release.master.id)
            master_record.refresh()
            if self.dump_json:
                formatted_json = json.dumps(master_record.data, indent=4, sort_keys=True)
                header = f' Master record {self.release.master.id} of record {release_id} '.center(72, '#')
                self.json_out.write(f"{header}\n{formatted_json}\n\n")
            self.store_master_data(master_record)

        # if the record-level extraartists wasn't found in the record, check the main release (if different)
        if self.check_main_release and not self.rs.ea_found_in_record: 
            if not master_record and self.release.master:
                # read the master (if not read above), only to get the main release ID.
                master_record = self.d.master(self.release.master.id)
                master_record.refresh()
                if master_record.main_release.id != release_id:
                    self.writelog(f"Extra artists not found in record and main release is different than record id ({master_record.main_release.id} != {release_id})")
                    m_release = self.d.release(master_record.main_release.id)
                    m_release.refresh()
                    if self.dump_json:
                        formatted_json = json.dumps(m_release.data, indent=4, sort_keys=True)
                        header = f' Main release {master_record.main_release.id} of record {release_id} '.center(72, '#')
                        self.json_out.write(f"{header}\n{formatted_json}\n\n")
                    ea = m_release.data.get(API_EXTRAARTISTS)
                    if ea:
                        self.writelog(f"Extra artists found in main release ({master_record.main_release.id}).")
                        self.main_release = True
                        self.store_credits(m_release)
        # After the tracks are processed, we need to make sure the written-by is set
        # for the case where there was a "tracks" element in the album-level extraartists
        #for track_info in self.current_record.tracklist.values:
        self.check_written_by()

        self.write_csv()
        if self.write_mrk:
            self.write_mrk_record()

        if self.rs.ea_found_in_record and self.rs.ea_found_in_master:
            self.st.has_ea_in_record_and_master += 1
        elif self.rs.ea_found_in_record:
            self.st.has_ea_only_in_record += 1
        elif self.rs.ea_found_in_master:
            self.st.has_ea_only_in_master += 1
        elif not self.rs.ea_found_in_master and not self.rs.ea_found_in_record and self.rs.ea_found_in_main_release:
            self.st.has_ea_only_in_main_release += 1
        else:
            self.st.no_ea += 1

        if self.rs.tl_found_in_record and self.rs.tl_found_in_master:
            self.st.has_tl_in_record_and_master += 1
        elif self.rs.tl_found_in_record:
            self.st.has_tl_only_in_record += 1
        elif self.rs.tl_found_in_master:
            self.st.has_tl_only_in_master += 1
        else:
            self.st.no_tl += 1

        if self.rs.tl_ea_found_in_record and self.rs.tl_ea_found_in_master:
            self.st.has_tl_ea_in_record_and_master += 1
        elif self.rs.tl_ea_found_in_record:
            self.st.has_tl_ea_only_in_record += 1
        elif self.rs.tl_ea_found_in_master:
            self.st.has_tl_ea_only_in_master += 1
        else:
            self.st.no_tl_ea += 1

        return True

    # Separate error/retry handling to simplify the code
    def setup_release(self, release_id):

        max_retries = 5
        retry_delay = 2

        for attempt in range (1, max_retries + 1):
            try:
                self.release = self.d.release(release_id)
                self.release.refresh()
                return True

            except (HTTPError, json.JSONDecodeError) as e:

                if isinstance(e, HTTPError) and getattr(e, "status_code", None) == 404:
                    self.writelog(
                        f"Record ID {release_id} returned 404 (Not Found). Skipping.", debug=False
                    )
                    if self.release_id:
                        print (f"Record ID {release_id} returned 404 (Not Found).", file=sys.stderr)
                    return False

                    self.writelog(
                        f"Attempt {attempt}/{max_retries} failed for ID {release_id} ({e}). Retrying in {retry_delay} seconds.", debug=False
                    )
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff: 2s -> 4s -> 8s -> 16s -> 32s, up to 1 minute
            self.writelog(
                f"Persistent error for record ID {release_id} after {max_retries} attempts: {e}. Skipping record.", debug=False
            )
            return False

    def store_album_artists(self):
        artists = self.release.data.get(API_ARTISTS)
        if not artists:
            return
        self.current_record.artists = self.get_artists(artists) 

    def get_track_artists(self, track):
        artists = track.get(API_ARTISTS)
        if not artists:
            if self.current_record.artists.casefold() != VARIOUS:
                return self.current_record.artists
            return ''
        return self.get_artists(artists) 

    def get_artists(self, artists) -> str:
        artist_names = ''
        join = ''
        for artist in artists:
            #self.is_group(artist)
            artist_name = self.remove_disambiguation(artist.get(API_NAME))
            if not artist_name:
                self.writelog(f"Artist name was not specified in {artist}", debug=False)
                return artist_names

            if artist_names:
                if join.startswith(','):
                    join = f'{join} '
                elif join:
                    join = f' {join} '
                artist_names = artist_names + join + artist_name
            else:
                artist_names = artist_name

            join = artist.get(API_JOIN, '').strip()
            if not join:
                join = ','

        return artist_names

    #def is_group(self, artist): 
    #    artist_id = artist.get("id")
    #    artist_obj = self.d.artist(artist_id)


    def store_formats(self):

        for format in self.release.formats:
            name = format.get(API_NAME, "").strip()
            qty = format.get(API_QTY, "").strip()
            if qty == "1":
                qty = ""
            elif qty:
                qty = f"{qty} "
            desc = ", ".join(format.get(API_DESCRIPTIONS) or [])
            if desc:
                desc = f' [{desc}]'
            self.current_record.formats.append(f"{qty}{name}{desc}")

        #self.current_record.formats = f"{CSV_ITEM_SEPARATOR1}".join(format_entries)

    def store_labels(self):

        for label in self.release.labels:
            name = label.name.strip()
            name = self.remove_disambiguation(name)
            #catno = label.catno.strip()
    
            # Format as "Label Name [Catalog Number]"
            # TODO: removed catalog number, restore if needed
            self.current_record.labels.append(name)

    # Duplicate names in discogs have a number after them (e.g. "John Doe (2)").
    # This removes the parententical number
    def remove_disambiguation(self, artist_name):
        if artist_name == None:
            return ''
        pattern = r"\s*\(\d+\)\s*$"
        return re.sub(pattern, '', artist_name)

    def is_written_by_in_role(self, role):
        if API_WRITTEN_BY.casefold() in role.casefold() or API_WRITTEN_BY_NO_DASH.casefold() in role.casefold():
            return True
        if API_COMPOSED_BY.casefold() in role.casefold() or API_COMPOSED_BY_NO_DASH.casefold() in role.casefold():
            return True
        return False

    def parse_arguments(self):
        """
        Handles command-line arguments for the Discogs script.
        """
        parser = argparse.ArgumentParser(
            description="Fetch record data from Discogs API."
        )

        parser.add_argument(
            '-i', '--input-file', 
            type=str, 
            help="Path to the input file containing a list of Discogs release IDs, one per line. Anything after the ID is ignored."
        )
        
        parser.add_argument(
            '-id', '--release-id', 
            type=int, 
            help="Process a single Discogs Release ID."
        )
        
        parser.add_argument(
            '-qi', '--query-for-ids', 
            action='store_true',
            help="Query the Discogs collection for the release IDs. user-token must also be specified"
        )

        # Argument for the output file destination
        parser.add_argument(
            '-o', '--output-file', 
            type=str, 
            help="The output CSV file."
        )

        parser.add_argument(
            '-l', '--log-file', 
            type=str, 
            help="Path to the file where log messages will be saved. If not specified, the log file is 'output-file'.log"
        )
        
        parser.add_argument(
            '-c', '--config', 
            type=str, 
            help="Path to an .ini configuration file"
        )
        
        parser.add_argument(
            '-ua', '--user-agent', 
            type=str, 
            help="User-Agent to use for Discogs API requests"
        )
        
        parser.add_argument(
            '-ut', '--user-token', 
            type=str, 
            help="User token (generated at Discogs site) to use for authenticated API requests"
        )

        parser.add_argument(
            '-ir', '--ignore-roles', 
            type=str, 
            help="Comma-separated list of artist roles to skip (e.g., Engineer)."
        )

        parser.add_argument(
            '-npr', '--non-performing-roles', 
            type=str, 
            help="Comma-separated list of roles that are non-performers (e.g., Engineer)."
        )

        parser.add_argument(
            "-aa", "--added-after-date",
            type=str,
            help="Only process albums added to a collection on or after this date (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS).",
        )

        parser.add_argument(
            '-lar', '--log-all-roles', 
            action='store_true', 
            help="Log all artist roles encountered (not including configured ignored roles)."
        )

        parser.add_argument(
            '-nro', '--new-records-only', 
            action='store_true', 
            help="Query the user's Discogs collection for release IDs that aren't in the input list. Requires --query-for-ids and --input-file."
        )

        parser.add_argument(
            '-cm', '--check-master', 
            action='store_true', 
            help="Check the master record (if one exists) for a track list if not found in the record."
        )

        parser.add_argument(
            '-cmr', '--check-main-release', 
            action='store_true', 
            help="Check the main release record (if it exists and is different from the release ID for extra artists"
        )

        parser.add_argument(
            '-dj', '--dump-json', 
            action='store_true', 
            help="Dump the raw Discogs json response into output-file'.json"
        )

        parser.add_argument(
            '-mrk', '--write-mrk', 
            action='store_true', 
            help="Write a MARC .mrk file in addition to the csv file."
        )

        # Parse the arguments from the command line
        return parser.parse_args()

    def log_final_stats(self):
        if self.log_all_roles:
            self.log_all_roles_found()

        self.log_out.write(f'Total Records={self.st.records}\n\n')
        print('')
        print(f'Total Records Checked={self.st.records}')
        self.log_out.write(f'Extra Artists:\n    Found in record and master={self.st.has_ea_in_record_and_master}\n    Found in Record only={self.st.has_ea_only_in_record}  Master only={self.st.has_ea_only_in_master}\n    Not found={self.st.no_ea}\n    Main release only={self.st.has_ea_only_in_main_release}\n')
        self.log_out.write(f'Track lists:\n    Found in record and master={self.st.has_tl_in_record_and_master}\n    Found in Record only={self.st.has_tl_only_in_record} Master only={self.st.has_tl_only_in_master}\n    Not found={self.st.no_tl}\n') #\n    Main release only={self.st.has_tl_only_in_main_release}')
        self.log_out.write(f'Extra Artists in Track lists:\n    Found in record and master={self.st.has_tl_ea_in_record_and_master}\n    Found in Record only={self.st.has_tl_ea_only_in_record} Master only={self.st.has_tl_ea_only_in_master}\n    Not found={self.st.no_tl_ea}\n') #\n    Main release only={self.st.has_tl_ea_only_in_main_release}')
        time_difference = datetime.datetime.now() - self.start
        self.writelog(f'Total time: {time_difference}', debug=False)

    def writeln(self, text=""):
        self.out.write(f"{text}\n")

    def writemrk(self, text=""):
        self.mrk_out.write(text)

    def writelog(self, text="", debug=True):
        if not DEBUG_LOG and debug == True:
            return 
        id = self.current_record.id if self.current_record else ''
        padded_id = f"{id:>8}"
        self.log_out.write(f"{padded_id}: {text}\n")

    def log_all_roles_found(self):
        if not self.log_all_roles:
            return
        if self.all_roles:
            self.log_out.write("\nAll roles found:\n")
            roles = list(self.all_roles.keys())
            roles.sort(key=str.lower)
            for r in roles:
                extra = self.all_roles.get(r)
                if extra:
                    r = f'{r} {extra}'
                self.log_out.write(f"  {r}\n")
        else:
            self.log_out.write("\nNo roles found:\n")

        self.log_out.write('\n')

    def ignore_role(self, role):
        if not self.ignore_roles:
            return False
        for r in self.ignore_roles:
            if role.casefold().startswith(r.casefold()):
                return True
        return False

    def non_performing_role(self, role):
        if not self.non_performing_roles:
            return False
        for r in self.non_performing_roles:
            if role.casefold().startswith(r.casefold()):
                return True
        return False

    def to_int(self, value):
        try:
            return int(value)
        except (ValueError, TypeError):
            return 0

    def store_record_data(self) -> bool:
        try:
            self.store_album_artists()

            self.current_record.title = self.remove_disambiguation(self.release.title)

            self.store_formats()

            self.store_labels()

            self.current_record.country = self.release.country or ''

            year = self.release.year or ''

            self.current_record.year = self.fix_year(year)

            self.current_record.genres = self.release.genres or []

            self.current_record.styles = self.release.styles or []

            self.store_credits(self.release)

            self.store_tracklist(self.release)

            return True

        except Exception as e:
            self.writelog(f'Exception {e} occurred for {self.current_record}\n{traceback.format_exc()}', debug=False)

        return False

    def fix_year(self, year) -> int:
        try:
            return int(float(year))
        except ValueError:
            return 0

    def store_master_data(self, master) -> bool:
        try:
            self.store_credits(master)

            self.store_tracklist(master)

            return True

        except Exception as e:
            self.writelog(f'Exception {e} occurred for {self.current_record}\n{traceback.format_exc()}', debug=False)

        return False

    def store_credits(self, record) -> bool:
        extraartists = record.data.get(API_EXTRAARTISTS)
        if not extraartists:
            self.writelog(f"No album extra artists found in {record.id}")
            return False

        if self.master:
            self.rs.ea_found_in_master = True
        elif self.main_release:
            self.rs.ea_found_in_main_release = True
        else:
            self.rs.ea_found_in_record = True

        # Check the album level extra artists. Store the roles for
        # each artist (if not in ignore_roles list). Written-By roles
        # are handled per track, all others are per record.
        for ea in extraartists:
            ea_name = self.remove_disambiguation(ea.get(API_NAME))
            ea_role = ea.get(API_ROLE, '')
            if ea_role: 
                rolelist = self.split_roles(ea_role)
                for role in rolelist:
                    role = self.clean_role_name(role)

                    self.log_role(role)
                    
                    if self.is_written_by_in_role(role):
                        tracks = ea.get(API_TRACKS, None)
                        if tracks:
                            self.writelog(f'Top-Level written-by/composed-by with track positions specified: {ea_name}, {role} : {tracks}')
                            # store the tracks for the artist for now so it can be processed later
                            # e.g.: "Tony Tiger" : "A1, A3 to A4"
                            self.current_record.album_written_by_tracks[ea_name] = tracks
                        else:
                            self.writelog(f'Top-Level written-by/composed-by {ea_name}: {role}')
                            if ea_name not in self.current_record.album_written_by:
                                self.current_record.album_written_by.append(ea_name)

                    elif not self.ignore_role(role):
                        roles = self.current_record.credits.setdefault(ea_name, [])
                        roles.append(role)
        return True

    def log_role(self, role):
        extra = ""
        if self.ignore_role(role):
            extra = "(Ignored)"
        elif self.non_performing_role(role):
            extra = "(Non-Performing)"
        if role not in self.all_roles:
            self.all_roles[role] = extra

    def store_tracklist(self, record) -> bool:
        tracklist = record.data.get(API_TRACKLIST, None)
        if not tracklist:
            self.writelog(f"No tracklist found in {record.id}", debug=False)
            return False

        if self.master:
            self.rs.tl_found_in_master = True
        else:
            self.rs.tl_found_in_record = True

        for track in tracklist:
            self.store_track(track)

    def store_track(self, track):

        track_pos = track.get(API_POSITION)
        track_type = track.get(API_TYPE_)
        track_title = track.get(API_TITLE)
        track_title = self.remove_disambiguation(track_title)

        track_artists = self.get_track_artists(track)

        extraartists = track.get(API_EXTRAARTISTS)

        if not track_type:
            self.writelog(f"track_type not found for {self.current_record.id}-{track_title}, pos={track_pos}", debug=False)

        if track_type == API_TRACK_TYPE_INDEX:
            self.writelog(f"Index track found {track_title}, using {track_artists}")
            sts = track.get(API_TRACK_SUB_TRACKS, [])
            st_extraartists = extraartists
            for st in sts:
                st_track_pos = st.get(API_POSITION, track_pos)
                st_subtitle = st.get(API_TITLE)
                st_subtitle = self.remove_disambiguation(st_subtitle)
                st_title = f'{track_title}-{st_subtitle}'
                self.store_track_info(st_extraartists, st_track_pos, st_title, track_artists)
                st_extraartists = None # only store extraartists once per track

        elif track_type != API_TRACK_TYPE_TRACK:
            self.writelog(f"Skipping track type \"{track_type}\" found for {self.current_record.id}-{track_title}, pos={track_pos}")
        else:
            self.store_track_info(extraartists, track_pos, track_title, track_artists)

    def store_track_info(self, extraartists, track_pos, track_title, track_artists):

        if not track_pos:
            self.writelog(f"Track position not found", debug=False)
            return False

        if not track_title:
            self.writelog(f"Track title not found", debug=False)
            return False

        ti = TrackInfo(performed_by=track_artists)
        self.current_record.tracklist[(track_title, track_pos)] =  ti

        if extraartists: 
            for ea in extraartists:
                ea_role = ea.get(API_ROLE)
                ea_name = self.remove_disambiguation(ea.get(API_NAME))
                if ea_role: 
                    if self.master:
                        self.rs.tl_ea_found_in_master = True
                    else:
                        self.rs.tl_ea_found_in_record = True

                    rolelist = self.split_roles(ea_role)
                    for role in rolelist:
                        role = self.clean_role_name(role)
                        self.log_role(role)
                        if not self.ignore_role(role):
                            if self.is_written_by_in_role(role):
                                if ea_name not in ti.written_by:
                                    ti.written_by.append(ea_name)
                            else:
                                roles = self.current_record.credits.setdefault(ea_name, [])
                                if role not in roles:
                                    roles.append(role)

    def check_written_by(self):

        # Positions of existing tracks
        track_positions = [t[1] for t in self.current_record.tracklist.keys()]


        track_pos_to_artists= {}
        if self.current_record.album_written_by_tracks:
            # convert artists -> track_positions to track_positions -> artists
            for artist, tracks in self.current_record.album_written_by_tracks.items():
                (expanded_positions, range_found) = self.expand_tracks(tracks, track_positions)
                if not expanded_positions:
                    self.writelog(f"Could not expand tracks ({tracks}) for {artist}. Track positions={track_positions}", debug=False)
                else:
                    if range_found:
                        self.writelog(f"Expanded ({tracks}) for {artist} to {expanded_positions}")
                    for p in expanded_positions:
                        written_by = track_pos_to_artists.setdefault(p, [])
                        written_by.append(artist)

        for (track_title, track_pos), track_info in self.current_record.tracklist.items():
            if track_info.written_by:
                continue
            written_by = track_pos_to_artists.get(track_pos)
            if written_by:
                self.writelog(f"For track {track_title} {track_pos} using album-level tracks written-by: {written_by}")
                track_info.written_by = written_by
                continue;
            if self.current_record.album_written_by:
                self.writelog(f"Using album written by for track {track_title}: {self.current_record.album_written_by}")
                track_info.written_by.extend(self.current_record.album_written_by)

    def csv_headers(self):
        return dict(headers)

    def split_roles(self, roles) -> []:
        pattern = r",(?![^\[]*\])"
        result = re.split(pattern, roles)
        return [s.strip() for s in result]


    def init_csv(self):
        fieldnames=self.csv_headers().keys()
        self.csv_writer = csv.DictWriter(self.out, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL, delimiter=f'{CSV_COL_SEPARATOR}')
        self.csv_writer.writeheader()

    def write_csv(self):
        r = self.current_record
        row = self.csv_headers()
        row[CSV_RELEASE_ID] = f'{r.id}'
        row[CSV_ARTIST] = r.artists
        r.non_filing_char = self.calculate_non_filing_count(r.title)
        if r.non_filing_char != '0':
            self.writelog(f"Non-zero non-filing value ({r.non_filing_char}) found for {r.title} in {self.current_record.id}")
        row[CSV_NON_FILING_CHAR] = r.non_filing_char
        row[CSV_TITLE] = r.title
        #formats = ''
        #if r.formats:
        #    formats = f"{CSV_ITEM_SEPARATOR1}".join(r.formats)
        formats = self.convert_format_for_csv(self.release.formats)
        row[CSV_FORMATS] = formats
        labels = ''
        if r.labels:
            #labels = f"{CSV_ITEM_SEPARATOR1}".join(r.labels)
            labels = r.labels[0] # Per Colby on 9/11, first label only
        row[CSV_LABELS] = labels
        row[CSV_COUNTRY] = r.country
        row[CSV_YEAR] = r.year
        row[CSV_URL] = f"https://www.discogs.com/release/{r.id}"
        genres = ''
        if r.genres:
            genres = f"{CSV_ITEM_SEPARATOR1}".join(r.genres)
        #row[CSV_GENRES] = genres

        styles = ''
        if r.styles:
            styles = f"{CSV_ITEM_SEPARATOR1}".join(r.styles or [])
        #row[CSV_STYLES] = styles

        row[CSV_TRACKLIST] = self.csv_tracklist(r.tracklist)
        row[CSV_CREDITS] = self.csv_credits(r.credits)
        row[CSV_NON_PERFORMING_CREDITS] = self.csv_non_performing_credits(r.credits)

        self.csv_writer.writerow(row)
        if self.test_case:
            self.store_csv_for_test_case(r.id, row)

    # Use the record data, not what was pulled out.
    def convert_format_for_csv(self, formats):
        if not formats:
            self.writelog(f"{CSV_FORMAT_UNDETERMINED} format because no formats exist.", debug=False)
            return CSV_FORMAT_UNDETERMINED
        desc = []
        name = ""
        for f in formats:
            name = f.get(API_NAME, "").strip().casefold()
            qty = f.get(API_QTY, "").strip() 
            if qty:
                qty = f"{qty} "

            descs = f.get(API_DESCRIPTIONS) or []
            if '10"' in descs: 
                # Anything that 10"
                return f"{qty}{CSV_FORMAT_LP10}"
            if name == "cd":
                return f"{qty}{CSV_FORMAT_CD}"
            if name == "vinyl":
                return f"{qty}{CSV_FORMAT_VINYL}"
            if name == "dvd":
                return f"{qty}DV"
        self.writelog(f"{CSV_FORMAT_UNDETERMINED} format: {self.current_record.formats}", debug=False)
        return CSV_FORMAT_UNDETERMINED
        
    def store_csv_for_test_case(self, id, row):
        # Temporary buffer for a single row
        rowB = io.StringIO()
        fieldnames=self.csv_headers().keys()
        writer = csv.DictWriter(rowB, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL, delimiter=f'{CSV_COL_SEPARATOR}')
    
        # Write the single row
        writer.writerow(row)
        self.csv_rows[id] = rowB.getvalue()
        rowB.close()
        
    def store_mrk_for_test_case(self, id, mrk_record):
        # Temporary buffer for a single row
        mrkB = io.StringIO()
        mrkB.write(mrk_record)
        self.mrk_records[id] = mrkB.getvalue()
        mrkB.close()

    def write_mrk_record(self):
        r = self.current_record
        mrk_lines = []
    
        # Leader
        mrk_lines.append("=LDR  00000njm a2200000Ia 4500")

        # 035 Control Number
        mrk_lines.append(f"=035  \\\\$a(Discogs){r.id}")
        
        # 100 Main Entry (Artist)
        artists = self.fix_mrk_text(r.artists)
        has_100 = False
        if artists and artists.casefold() != VARIOUS:
            has_100 = True
            mrk_lines.append(f"=100  1\\$a{artists}")
            
        # 245 Title
        title = self.fix_mrk_text(r.title)

        ind = self.calculate_245_indicators(title, has_main_entry=has_100)
        mrk_lines.append(f"=245  {ind}$a{title}")

        # 264 Label + year
        fixed_labels = [self.fix_mrk_text(l) for l in r.labels]
        labels = f";".join(fixed_labels)
        year = ''
        if r.year > 0:
            year = f'$c{r.year}'
        mrk_lines.append(f"=264  \\1$b{labels}{year}")

        # 300 Physical Description ($a format, $f packaging/gatefold)
        # TODO: multiple 300s for each format?
        for f in r.formats:
            mrk_lines.append(f"=300  \\\\$a{f}")
        
        # 505 Contents Note (One separate tag per track)
        self.mrk_tracklist(mrk_lines, r.tracklist)

        mrk_credits = self.mrk_credits(r.credits)
        if mrk_credits:
            mrk_lines.append(f"=511  0\\$a{mrk_credits}")

        mrk_non_performing_credits = self.mrk_non_performing_credits(r.credits)
        if mrk_non_performing_credits:
            mrk_lines.append(f"=508  \\\\$a{mrk_non_performing_credits}")

        self.mrk_genres_and_styles(mrk_lines, r.genres, r.styles)

        # Add discogs URL
        discogs_url = f"https://www.discogs.com/release/{r.id}"
        mrk_lines.append(f"=856 40$u{discogs_url}$zDiscogs Release Page")
            
        # Records are separated by a double newline at the end of each record
        mrk_record = "\n".join(mrk_lines) + "\n\n"
        self.writemrk(mrk_record)
        if self.test_case:
            self.store_mrk_for_test_case(r.id, mrk_record)

    # Per gemini (I saw dollar-sign problem)
    def fix_mrk_text(self, text):
        if not text:
            return ""

        # 1. Convert to string and unescape HTML entities (&amp; -> &, &#39; -> ')
        cleaned = html.unescape(str(text))

        # 2. Replace embedded newlines with spaces (keeps MARC fields on 1 line)
        cleaned = (
            cleaned.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        )

        # 3. Replace literal curly braces so MarcEdit doesn't treat them as mnemonics
        cleaned = cleaned.replace("{", "(").replace("}", ")")

        # 4. Escape literal dollar signs for MarcEdit
        cleaned = cleaned.replace("$", "{dollar}")

        # 5. Remove non-printable control characters (ASCII 0-31 and 127-159)
        cleaned = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", cleaned)

        # 6. Collapse multiple whitespace spaces into a single space
        cleaned = re.sub(r"\s+", " ", cleaned).strip()

        return cleaned

    def calculate_245_indicators(self, title, has_main_entry=False):
        """Calculates the 1st and 2nd indicators for a MARC 245 title field.

        Parameters:
        - title (str): The full title of the album.
        - has_main_entry (bool): True if there is a 1XX field (e.g., 100 Artist).
                                 False if entered directly under title.

        Returns:
        - list: A list of two strings containing [indicator_1, indicator_2].
        """
        # 1. Determine First Indicator (Title Added Entry)
        # Rule: '0' if entered under author/artist main entry; '1' if entered under title
        ind1 = "0" if has_main_entry else "1"

        # 2. Determine Second Indicator (Non-filing characters)
        ind2 = self.calculate_non_filing_count(title)
        return f'{ind1}{ind2}'

    def calculate_non_filing_count(self, title):
        ind2 = "0"  # Default fallback if no articles match

        # this pattern also looks for parenthetical articles e.g. (The). It also 
        # allows patterns like "(The]", but this is close enough. 
        pattern = re.compile(
              r'^(\s*[\(\[\{\"\']?'
              r'(?:the|an|a|le|la|les|un|une|des|gli|uno|una|del)'
              r'[\)\]\}\"\']?\s+|'
              r'\s*[\(\[\{\"\']?(?:l\'|dell\'|un\')[^\w]*)',
            re.IGNORECASE,
        )
 
        title = title.lstrip()
        match = pattern.match(title)
        if match:
            prefix = match.group(0)
            ind2 =   f'{min(len(prefix), 9)}'
        return ind2

    def mrk_genres_and_styles(self, mrk_lines, genres, styles):
        combined = []
        for g_s in genres + styles:
            if g_s.casefold() not in (c.casefold() for c in combined):
                combined.append(g_s)
        # 655 Genre / Form
        if combined:
            for c in combined:
                mrk_lines.append(f"=655  \\4$a{c}")


    def csv_tracklist(self, tracklist) -> str:
        tracklist_str = ''
        for (title, track_pos), track_info in tracklist.items():
            #written_by_str = ",".join(f'{w}' for w in track_info.written_by)
            written_by_str = ",".join(f'{w}' for w in track_info.written_by if w.casefold() != VARIOUS)
            if written_by_str:
                written_by_str = f'Written by {written_by_str}'
            if track_info.performed_by and track_info.performed_by.casefold() != VARIOUS:
                performed_by_str = f'Performed by {track_info.performed_by}'
            else:
                performed_by_str = ''
            if tracklist_str:
                tracklist_str += f'{CSV_TRACKLIST_SEPARATOR1}'
            title = self.fix_mrk_text(title)
            #tracklist_str += f'{title}{CSV_ITEM_SEPARATOR2}{performed_by_str}{CSV_ITEM_SEPARATOR2}{written_by_str}'
            csv_str = f'$t {title} '
            if performed_by_str:
                csv_str += f'/ $r {performed_by_str}'
            if written_by_str:
                csv_str += f' $g {written_by_str}'

            tracklist_str += csv_str

        return tracklist_str
    

    def mrk_tracklist(self, mrk_lines, tracklist):
        performed_by = None
        performed_by_differs = False
        for (title, track_pos), track_info in tracklist.items():
            if track_info.performed_by:
                ticf = track_info.performed_by.casefold()
                if not performed_by:
                    performed_by = ticf
                else:
                    if performed_by != ticf:
                        performed_by_differs = True
                        break;
        if not performed_by_differs:
            self.writelog(f"Performed by {performed_by} is the same for all tracks in {self.current_record.id}")

        for (title, track_pos), track_info in tracklist.items():
            #written_by_str = ",".join(f'{w}' for w in track_info.written_by)
            written_by_str = ",".join(f'{w}' for w in track_info.written_by if w.casefold() != VARIOUS)
            
            if written_by_str:
                written_by_str = f'Written by {written_by_str}'
            if track_info.performed_by and track_info.performed_by != VARIOUS: # and performed_by_differs:
                performed_by_str = f'Performed by {track_info.performed_by}'
            else:
                performed_by_str = ''
            title = self.fix_mrk_text(title)
            mrk505_str = f'=505  0\\$t{title}'
            if performed_by_str:
                mrk505_str += f'$r{performed_by_str}'
            if written_by_str:
                mrk505_str += f'$g{written_by_str}'
            mrk_lines.append(mrk505_str)

    def csv_credits(self, credits) -> str:
        credit_str = ''
        for artist, roles in credits.items():
            roles = [r for r in roles if not self.non_performing_role(r)]
            if not roles:
                continue
            roles_str = ",".join(f'{r}' for r in roles)
            # What if artist is listed w/o any roles?
            if roles_str:
                roles_str = f'({roles_str})'
            if credit_str:
                credit_str += f'{CSV_ITEM_SEPARATOR1}'
            credit_str += f'{artist}{roles_str}'

        return credit_str

    def csv_non_performing_credits(self, credits) -> str:
        np_credit_str = ''
        for artist, roles in credits.items():
            roles = [r for r in roles if self.non_performing_role(r)]
            if not roles:
                continue
            roles_str = ",".join(f'{r}' for r in roles)
            # What if artist is listed w/o any roles?
            if roles_str:
                roles_str = f'({roles_str})'
            if np_credit_str:
                np_credit_str += f'{CSV_ITEM_SEPARATOR1}'
            np_credit_str += f'{artist}{roles_str}'

        return np_credit_str

    def mrk_credits(self, credits) -> str:
        credit_str = ''
        for artist, roles in credits.items():
            roles = [r for r in roles if not self.non_performing_role(r)]
            if not roles:
                continue
            roles_str = ",".join(f'{r}' for r in roles)
            # What if artist is listed w/o any roles?
            if roles_str:
                roles_str = f'({roles_str})'
            if credit_str:
                credit_str += ','
            artist = self.fix_mrk_text(artist)
            credit_str += f'{artist}{roles_str}'
        return credit_str

    def mrk_non_performing_credits(self, credits) -> str:
        np_credit_str = ''
        for artist, roles in credits.items():
            roles = [r for r in roles if self.non_performing_role(r)]
            if not roles:
                continue
            roles_str = ",".join(f'{r}' for r in roles)
            # What if artist is listed w/o any roles?
            if roles_str:
                roles_str = f'({roles_str})'
            if np_credit_str:
                np_credit_str += ','
            artist = self.fix_mrk_text(artist)
            np_credit_str += f'{artist}{roles_str}'
        return np_credit_str

    # written_by: expand text like: "A1, A3-A5" (or A3 to A5) to individual tracks
    # Individual tracks are validated against the track list positions for the album.
    def expand_tracks(self, tracks, track_positions):

        # Some albums label tracks with a dash. If so, don't assume it's a range
        dash_in_track_position = any("-" in tp for tp in track_positions)
        range_chars = "-|to"
        if dash_in_track_position: 
            range_chars = "to"

        expanded_positions = []
        range_found = False
        for pos in re.split(",|;", tracks):
            pos = pos.strip()
            pos_range = re.split(range_chars, pos)
            if len(pos_range) == 1:
                if pos in track_positions and pos not in expanded_positions:
                    expanded_positions.append(pos)
            elif len(pos_range) == 2:
                range_found = True
                r1 = pos_range[0].strip()
                r2 = pos_range[1].strip()
                if r1 not in track_positions:
                    return ([], range_found)
                if r2 not in track_positions:
                    if len(r1) == 2 and len(r2) == 1: # handle "B1-2" case as "B1-B2"
                        r2 = f'{r1[0]}{r2}'
                        if r2 not in track_positions: # still invalid, give up
                            return ([], range_found)
                    else:
                        return ([], range_found)
                index_low = track_positions.index(r1)
                index_high = track_positions.index(r2)
                if index_low > index_high:
                    return ([], range_found)

                expanded_positions.extend(track_positions[index_low : index_high+1])

        return expanded_positions, range_found

    def clean_role_name(self, role):
        if not role:
            return ""

        cleaned = re.sub(r"\s*\[.*?\]", "", str(role))

        return cleaned.strip()

if __name__ == "__main__":
    tpb = OtsDiscogsToCsv()
    tpb.run()


