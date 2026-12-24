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
LOOKBACK = 3 * 3600
HORIZON = 48 * 3600
MAX_SCHEDULE_AGE = 24 * 3600

def utc(s):
    return int(dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp())

def schedule(now):
    games = defaultdict(set)
    for league in ('NFL','NBA','MLB','WNBA','MLS'):
        for f in ROOT.glob(league+'20??????.json'):
            if abs(f.stat().st_mtime-now)>MAX_SCHEDULE_AGE:
                continue
            for g in json.loads(f.read_bytes()).get('events',[]):
                state=g['status']['type']['name']
                if state not in ('STATUS_SCHEDULED','STATUS_IN_PROGRESS','STATUS_HALFTIME','STATUS_END_PERIOD','STATUS_FINAL','STATUS_FINAL_OVERTIME'):
                    continue
                games[league].add((utc(g['date']),g['name'],'FINAL' in state))
    nhl = ROOT/'nhl.json'
    if nhl.is_file() and abs(nhl.stat().st_mtime-now) <= MAX_SCHEDULE_AGE:
        for d in json.loads(nhl.read_bytes())['gameWeek']:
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

def match(title,start,games,league=None):
    hits=set()
    for a,name,final in games:
        sides=name.split(' at ')
        if len(sides)!=2 or abs(start-a)>26*3600:continue
        # A shared last word (e.g. two clubs named United) is not two-team evidence.
        tokens = [s.split()[-1].casefold() for s in sides if s.strip()]
        if len(tokens) != 2 or tokens[0] == tokens[1]:continue
        if all(re.search(r'\b'+re.escape(token)+r'\b',title,re.I) for token in tokens):
            if abs(a-start)>3600:
                weekday=dt.datetime.fromtimestamp(a,ET_ZONE).weekday()
                if league not in (None, 'NFL') or not any(re.search(r'\b'+w+r'\b',title,re.I) and weekday==d for w,d in [('MNF',0),('TNF',3),('SNF',6)]):
                    continue
            hits.add((a,name,final))
    return next(iter(hits)) if len(hits)==1 else None

def catalog_assignments(found, games, now, snapshot):
    """Whitelist by playlist label. Game Pass uses its own numbering."""
    available=set(snapshot['available'])
    as_of=int(snapshot['as_of'])
    result={}
    for key,rows in found.items():
        label=SLOTS.get(key,'')
        if label.startswith('NFL Event '):
            continue
        if label.split(' ')[0] in ('NBA','WNBA','MLB','NHL','MLS') and label not in available:
            continue
        result[key]=rows
    if not 0 <= now-as_of <= 72*3600:
        return result
    for key,label in SLOTS.items():
        if not label.startswith('NFL Event ') or label not in available or label=='NFL Event 14':
            continue
        pair=snapshot['nfl'].get(label)
        if not isinstance(pair,list) or len(pair)!=2 or len(set(pair))!=2:
            continue
        matches=set()
        for start,name,final in games.get('NFL',()):
            sides=name.split(' at ')
            if len(sides)!=2 or final or not as_of-4*3600<=start<=as_of+72*3600:
                continue
            if sorted(side.split()[-1] for side in sides)==sorted(pair):
                matches.add((start,name))
        if len(matches)==1:
            start,name=next(iter(matches))
            # Estimated four-hour slot. Official final status removes it earlier.
            result[key]={(start,start+4*3600,name+' (Live)')}
    return result

def checked_assignments(found, games, now):
    try:
        data=json.loads((ROOT/'catalog_slots.json').read_bytes())
        return catalog_assignments(found,games,now,data)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return {}

def catalog_warning(games, now, snapshot=None):
    """Explain why numbered NFL slots are idle. Never changes the listings."""
    renew = 'Renew stations/catalog_slots.json (see stations/README.md).'
    try:
        if snapshot is None:
            snapshot = json.loads((ROOT/'catalog_slots.json').read_bytes())
        age = now - int(snapshot['as_of'])
        upcoming = {tuple(sorted(side.split()[-1] for side in name.split(' at ')))
                    for start, name, final in games.get('NFL', ())
                    if not final and now-4*3600 <= start < now+HORIZON
                    and len(name.split(' at ')) == 2}
        if not upcoming:
            return None
        if not 0 <= age <= 72*3600:
            return 'NFL slot mapping has expired. ' + renew
        mapped = {tuple(sorted(pair)) for pair in snapshot['nfl'].values()}
        missing = len(upcoming - mapped)
        if missing:
            return f'NFL slot mapping lacks {missing} of {len(upcoming)} upcoming games. ' + renew
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return 'NFL slot mapping is unreadable. ' + renew
    return None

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
            hit=match(t,a,games.get(league,()),league)
            if not hit:continue
            start,name,final=hit
            stop=start+b-a
            # Final games are no longer candidates for a live event listing.
            if final:continue
            if stop<=now-LOOKBACK or start>=now+HORIZON or stop<=start:continue
            start,stop=max(start,now-LOOKBACK),min(stop,now+HORIZON)
            title=league+' - '+name
            slots.add((start,stop,title))
        rows=[]
        def add(a,b,title):
            if a<b:rows.append((a,b,title,'',''))
        cursor=now-LOOKBACK
        for a,b,title in sorted(slots):
            if any(l<b and r>a and (l,r,n)!=(a,b,title) for l,r,n in slots):continue
            if b<=cursor:continue
            stamp=dt.datetime.fromtimestamp(a,ET_ZONE).strftime('%a %I:%M %p ET')
            add(cursor,a,'Unverified feed | Next '+stamp+' | '+title)
            add(a,b,'Unverified feed | '+title)
            cursor=b
        add(cursor,now+HORIZON,label+' - No confirmed event')
        result[k]=rows
    return result

