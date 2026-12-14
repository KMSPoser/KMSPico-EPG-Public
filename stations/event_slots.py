"""Event-only XMLTV rows. Idle slots are excluded from station airtime."""
import datetime as dt
import gzip
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo
from functools import lru_cache

ROOT = Path(__file__).resolve().parent
SLOTS = json.loads((ROOT/'slots.json').read_text())
ET_ZONE = ZoneInfo('America/New_York')

def utc(s):
    return int(dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())

def schedule(now):
    games = defaultdict(set)
    for league in ('NFL','NBA','MLB','WNBA','MLS'):
        for f in ROOT.glob(league+'20??????.json'):
            if abs(f.stat().st_mtime-now)>86400:
                continue
            for g in json.loads(f.read_bytes()).get('events',[]):
                state=g['status']['type']['name']
                if state not in ('STATUS_SCHEDULED','STATUS_IN_PROGRESS','STATUS_HALFTIME','STATUS_END_PERIOD','STATUS_FINAL','STATUS_FINAL_OVERTIME'):
                    continue
                games[league].add((utc(g['date']),g['name'],'FINAL' in state))
    for d in json.loads((ROOT/'nhl.json').read_bytes())['gameWeek']:
        for g in d['games']:
            if g.get('gameScheduleState')=='OK' and g.get('gameState') in ('FUT','PRE','LIVE','CRIT','FINAL','OFF'):
                teams=' at '.join(g[k+'Team']['commonName']['default'] for k in ['away','home'])
                games['NHL'].add((utc(g['startTimeUTC']),teams,g['gameState'] in ('FINAL','OFF')))
    return games

def assignments(path,parse):
    found=defaultdict(set)
    wanted={k.replace('dummy-','event-'):k for k in SLOTS}
    with gzip.open(path) as fp:
        it=ET.iterparse(fp,events=('start','end'))
        root=next(it)[1]
        for ev,x in it:
            if ev!='end' or x.tag!='programme':continue
            i=x.get('channel')
            key=wanted.get(i,i)
            if key in SLOTS:
                t=(x.findtext('title') or '').strip()
                a,b=parse(x.get('start')),parse(x.get('stop'))
                found[key].add((a,b,t))
            root.clear()
    return found

def match(title,start,games):
    hits=set()
    for a,name,final in games:
        sides=name.split(' at ')
        if len(sides)!=2 or abs(start-a)>26*3600:continue
        if all(re.search(r'\b'+re.escape(s.split()[-1])+r'\b',title,re.I) for s in sides):
            if abs(a-start)>3600:
                weekday=dt.datetime.fromtimestamp(a,ET_ZONE).weekday()
                if not any(w in title and weekday==d for w,d in [('MNF',0),('TNF',3),('SNF',6)]):
                    continue
            hits.add((a,name,final))
    return next(iter(hits)) if len(hits)==1 else None

def event_inputs(path, parse, now):
    """Fail closed on event inputs, without blocking regular station refresh."""
    try:
        if not path.is_file() or abs(path.stat().st_mtime - now) > 21600:
            return {}, {}, "event_source_missing_or_stale"
        found = assignments(path, parse)
        if len(found) < 100:
            return {}, {}, "event_source_incomplete"
        return found, schedule(now), "source_listed_only"
    except (OSError, ET.ParseError, ValueError, KeyError, TypeError, OverflowError):
        return {}, {}, "event_source_unavailable"


def valid_slot_title(key, title):
    """The public feed has no playback or video-identity evidence."""
    label = SLOTS[key]
    if title == label + " - No confirmed event":
        return True
    league = label.split()[0]
    if league not in {"NFL", "NHL", "NBA", "MLB", "WNBA", "MLS"}:
        return False
    return bool(re.fullmatch(
        r"Unverified feed \| (?:Next [A-Za-z]{3} \d{2}:\d{2} [AP]M ET \| )?"
        + re.escape(league) + r" - \S.*", title))


def build_slots(now,found,games):
    result={}
    for k,label in SLOTS.items():
        league=label.split()[0]
        # Exact numeric source assignment only; never infer a mirror from history.
        slots=set()
        for a,b,t in found.get(k,()):
            if not t.endswith('(Live)') or not 3600<=b-a<=21600:continue
            hit=match(t,a,games.get(league,()))
            if not hit:continue
            start,name,final=hit
            stop=start+b-a
            if final:stop=min(stop,now)
            if stop<=now-86400 or start>=now+172800 or stop<=start:continue
            title=league+' - '+name
            slots.add((start,stop,title))
        rows=[]
        def add(a,b,title):
            if a<b:rows.append((a,b,title,'',''))
        cursor=now-10800
        for a,b,title in sorted(slots):
            if any(l<b and r>a and (l,r,n)!=(a,b,title) for l,r,n in slots):continue
            if b<=cursor:continue
            stamp=dt.datetime.fromtimestamp(a,ET_ZONE).strftime('%a %I:%M %p ET')
            add(cursor,a,'Unverified feed | Next '+stamp+' | '+title)
            add(a,b,'Unverified feed | '+title)
            cursor=b
        add(cursor,now+24*3600,label+' - No confirmed event')
        result[k]=rows
    return result
