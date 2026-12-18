"""Check the actual compressed delivery file before uploading it."""
import gzip
import json
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from refresh import C, M, SLOTS, parse
from local_ext import RED
from event_slots import valid_slot_title

status = json.loads(Path('status.json').read_text())
now = status['updated']
assert 0 <= time.time() - now < 300
ids, end, seconds = set(), {}, Counter()
count = 0
with gzip.open('guide.xml.gz') as data:
    for _, row in ET.iterparse(data):
        if row.tag == 'channel':
            key = row.get('id')
            assert key in C and key not in ids
            ids.add(key)
        elif row.tag == 'programme':
            key = row.get('channel')
            a, b = parse(row.get('start')), parse(row.get('stop'))
            assert key in ids and end.get(key, 0) <= a < b
            title = row.findtext('title', '').strip()
            assert title
            if key in SLOTS and not valid_slot_title(key, title):
                raise ValueError('Unsupported event confidence label')
            end[key] = b
            count += 1
            seconds[key] += max(0, min(now + 43200, b) - max(now, a))
            row.clear()
good = {k for k, sec in seconds.items() if k in M and sec >= 38880}
assert set(SLOTS) <= ids and all(seconds[k] == 43200 for k in SLOTS)
assert RED in ids and seconds[RED] == 43200
assert len(good) == status['counts']['12'] >= 1020
assert {'nhl.us', 'msg.us', 'espn.us', 'nflnetwork.us', 'nbatv.us', 'mlbnetwork.us'} <= good
print(f'{count} programmes, {len(good)} IDs with at least 90% airtime in 12 hours')
from refresh import unsafe
from local_ext import RED
with gzip.open('guide.xml.gz') as data:
    for _, row in ET.iterparse(data):
        assert row.tag in {'tv','channel','display-name','programme','title','sub-title','desc'}
        if row.tag in ('sub-title','desc'):
            assert row.text and len(row.text) <= (180 if row.tag=='sub-title' else 1383)
        assert not unsafe.search(row.text or '')
        assert set(row.attrib) <= {'id','channel','start','stop'}
        assert all(not unsafe.search(v) for v in row.attrib.values())
        row.clear()


