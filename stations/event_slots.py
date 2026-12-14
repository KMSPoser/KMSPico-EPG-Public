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

def build_slots(now,found,games):
    result={}
    for k,label in SLOTS.items():
        league=label.split()[0]
        source=k
        # Two legacy NBA banks shared all eight scheduled matchups in the Nov 9 snapshot.
        tentative=False
        if k not in found and 4718<=int(k[6:])<=4731:
            source='dummy-'+str(int(k[6:])+14)
            tentative=True
        slots=set()
        for a,b,t in found.get(source,()):
            if not t.endswith('(Live)') or not 3600<=b-a<=21600:continue
            hit=match(t,a,games.get(league,()))
            if not hit:continue
            start,name,final=hit
            stop=start+b-a
            if final:stop=min(stop,now)
            if stop<=now-86400 or start>=now+172800 or stop<=start:continue
            title=('Possible alternate - ' if tentative else '')+league+' - '+name
            slots.add((start,stop,title))
        rows=[]
        def add(a,b,title):
            if a<b:rows.append((a,b,title,'',''))
        cursor=now-10800
        for a,b,title in sorted(slots):
            if any(l<b and r>a and (l,r,n)!=(a,b,title) for l,r,n in slots):continue
            if b<=cursor:continue
            stamp=dt.datetime.fromtimestamp(a,ET_ZONE).strftime('%a %I:%M %p ET')
            add(cursor,a,'Next '+stamp+' | '+title)
            add(a,b,title)
            cursor=b
        add(cursor,now+24*3600,label+' - No confirmed event')
        result[k]=rows
    return result
