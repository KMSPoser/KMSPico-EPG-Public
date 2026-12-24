import concurrent.futures
import subprocess, gzip, json, os, re, time, datetime as dt, urllib.request, shutil, sys, html, collections, xml.etree.ElementTree as E
from pathlib import Path
from functools import lru_cache
os.chdir(Path(__file__).resolve().parent)
from event_slots import SLOTS, event_inputs, build_slots
M = json.loads(Path('aliases.json').read_text())
from local_ext import LOCAL, RED, redzone
M.update(LOCAL)
C = {k:k for k in M} | SLOTS | {RED: 'NFL RedZone'}
unsafe = re.compile(r'://|www[.]|/live/|/movie/|/series/|[a-z0-9._%+-]+@[a-z0-9.-]+[.][a-z]+|(?:username|token|password|key)=',re.I)
UTC = dt.timezone.utc

def download(name, url):
    p = Path(name)
    if '--offline' in sys.argv:
        return p
    tmp = Path(name + '.part')
    try:
        subprocess.run(['curl', '-fsSL', '--proto', '=https', '--max-time', '50', '--retry', '1', '--retry-max-time', '60', '-o', str(tmp), url], check=True)
        if name.endswith('.gz'):
            with gzip.open(tmp) as f:
                while f.read(1024 * 1024):
                    pass
        else:
            json.load(tmp.open())
        os.replace(tmp, p)
    except Exception as e:
        print(name, type(e).__name__, flush=True)
    finally:
        tmp.unlink(missing_ok=True)
    return p

@lru_cache(None)
def stamp(t):
    return dt.datetime.fromtimestamp(t, UTC).strftime('%Y%m%d%H%M%S +0000')

@lru_cache(None)
def parse(t):
    return int(dt.datetime.strptime(t, '%Y%m%d%H%M%S %z').timestamp())

def fetch_feed(f):
    url = 'https://raw.githubusercontent.com/ferteque/Curated-M3U-Repository/main/epg41.xml.gz' if f == 'live' else 'https://epgshare01.online/epgshare01/epg_ripper_' + f + '.xml.gz'
    return download(f + '.gz', url)

def extract(f, now):
    wanted = {i for a in M.values() for n, i in a if n == f}
    p = Path(f + '.gz')
    data = collections.defaultdict(list)
    if not p.exists() or time.time() - p.stat().st_mtime > 129600:
        return data
    with gzip.open(p) as src:
        it = E.iterparse(src, events=('start', 'end'))
        root = next(it)[1]
        for ev, x in it:
            if ev != 'end' or x.tag != 'programme':
                continue
            i = x.get('channel')
            if i in wanted:
                try:
                    a, b = (parse(x.get('start')), parse(x.get('stop')))
                    title = (x.findtext('title') or '').strip()
                    if 0 < len(title) <= 160 and not unsafe.search(title) and now - 10800 < b and a < now + 7 * 86400 and (0 < b - a <= 86400) and (title.lower() not in ('', 'no information', 'no data', 'tba', 'off air', 'to be announced', 'no program information')):
                        data[i].append((a, b, title, x.findtext('sub-title') or '', x.findtext('desc') or ''))
                except (TypeError, ValueError):
                    pass
            root.clear()
    print(f, len(data), flush=True)
    return data

def clean(rows):
    out = []
    for row in sorted(set(rows)):
        if not out or row[0] >= out[-1][1]:
            out.append(row)
    return out

def score(rows, now, hours):
    return sum((max(0, min(b, now + hours * 3600) - max(a, now)) for a, b, *_ in rows)) / (hours * 3600)

def restore_gaps(chosen, now, path):
    import bisect
    if not path.exists():
        return
    saved = collections.defaultdict(list)
    try:
        with gzip.open(path) as fp:
            for _, x in E.iterparse(fp):
                if x.tag != 'programme':
                    continue
                key = x.get('channel')
                if key in M and key not in SLOTS and key != RED:
                    row = prior_row(x)
                    if (row[1] > now and 0 < row[1]-row[0] <= 86400
                            and row[0] < now + 48*3600 and row[2]
                            and not unsafe.search(row[2])):
                        saved[key].append(row)
                x.clear()
    except (OSError, EOFError, E.ParseError, ValueError, TypeError):
        print('Invalid previous guide; using fresh listings only')
        return
    restored = 0
    for key, candidates in saved.items():
        rows = chosen.setdefault(key, [])
        for row in candidates:
            j = bisect.bisect_left(rows, row)
            if ((not j or rows[j-1][1] <= row[0]) and
                    (j == len(rows) or rows[j][0] >= row[1])):
                rows.insert(j, row)
                restored += 1
    print('Retained programmes:', restored)

def build(now):
    feeds = {}
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch_feed, sorted({f for a in M.values() for f, i in a})))
    for f in sorted({f for a in M.values() for f, i in a}):
        try:
            feeds[f] = extract(f, now)
        except Exception as e:
            print(f, type(e).__name__)
            feeds[f] = {}
    chosen = {}
    src = {}
    for k, opts in M.items():
        candidates = [(clean(feeds[f].get(i, [])), f, i) for f, i in opts]
        if candidates:
            rows, f, i = max(candidates, key=lambda x: (score(x[0], now, 12) >= 0.9, score(x[0], now, 12), score(x[0], now, 48)))
            if rows:
                import bisect
                rows = list(rows)
                used = []
                for other, source, ident in candidates:
                    if (source, ident) == (f, i):
                        continue
                    for record in other:
                        j = bisect.bisect_left(rows, record)
                        if (not j or rows[j - 1][1] <= record[0]) and (j == len(rows) or rows[j][0] >= record[1]):
                            rows.insert(j, record)
                            if source not in used:
                                used.append(source)
                chosen[k] = rows
                src[k] = [f, i, used]
    restore_gaps(chosen, now, Path('prior.gz'))
    write(chosen, now, [])

def detail(value, limit):
    # Only plain text belongs in a public programme listing.
    text = ' '.join((value or '').split())
    if (not text or unsafe.search(text) or
            re.search(r'<[^>]+>|(?:https?|ftp):|(?:password|username|api[_ -]?key|token)\s*[:=]|\b[\w-]+\.(?:com|net|org|tv|io)\b', text, re.I)
            or text.casefold() in {'n/a','tba','no data','no description','no information','no description available'}):
        return ''
    return text if len(text)<=limit else text[:limit-1].rstrip()+'…'

def programme_fields(title, subtitle, summary):
    yield 'title', title
    sub = detail(subtitle, 180)
    desc = detail(summary, 1200)
    if sub and sub.casefold() != title.casefold():
        yield 'sub-title', sub
        # Some clients only show the title and description.
        if sub.casefold() not in title.casefold() and not desc.casefold().startswith(sub.casefold()):
            desc = detail(sub + (' — '+desc if desc else ''), 1200)
    if desc and desc.casefold() != title.casefold():
        yield 'desc', desc

def prior_row(x):
    return (parse(x.get('start')), parse(x.get('stop')), x.findtext('title'),
            x.findtext('sub-title') or '', x.findtext('desc') or '')

def write(chosen, now, events):
    from sports import enrich
    if '--sports' in sys.argv and Path('prior.gz').exists():
        # Rebuild the channel from unmodified slots, so a moved game can be removed.
        fetch_feed('US2')
        fresh = clean(extract('US2', now).get('NHL.Network.HD.us2', []))
        if score(fresh, now, 12) < .9:
            raise ValueError('NHL Network schedule unavailable')
        chosen['nhl.us'] = fresh
    events = enrich(chosen, now, download)
    counts = {h: sum((score(r, now, h) >= 0.9 for r in chosen.values())) for h in (12, 24, 48, 72, 168)}
    missing = [k for k in M if score(chosen.get(k, []), now, 12) < 0.9]
    print(counts, 'missing', len(missing), 'sports', len(events), flush=True)
    short48 = [k for k in M if score(chosen.get(k, []), now, 48) < 1]
    print('Stations below 48 full hours:', len(short48))
    for key in ('abcwabcnycny.us', 'cbswcbsnycny.us', 'foxwnywnycny.us'):
        if key in short48:
            print('::warning::Incomplete 48-hour coverage for', key)
    report = dict(short48=short48, updated=now, counts=counts, missing=missing, events=events)
    Path('attempt.json').write_text(json.dumps(report, indent=1))
    old = Path('status.json')
    if not all((score(chosen.get(k, []), now, 12) >= 0.9 for k in ['nhl.us', 'msg.us', 'espn.us', 'nflnetwork.us', 'nbatv.us', 'mlbnetwork.us'])):
        raise ValueError('Sports coverage dropped')
    if counts[12] < max(1020, json.loads(old.read_text())['counts']['12'] * 0.97 if old.exists() else 0):
        raise ValueError('Coverage dropped')
    if '--sports' in sys.argv:
        fetch_feed('live')
    found, games, event_status = event_inputs(Path('live.gz'), parse, now)
    from event_slots import catalog_warning, checked_assignments, schedule
    if not games:
        try:
            games = schedule(now)
        except (OSError, ValueError, KeyError, TypeError, OverflowError):
            games = {}
    found = checked_assignments(found, games, now)
    warning = catalog_warning(games, now)
    if warning:
        print('::warning::' + warning, flush=True)
    slots = build_slots(now, found, games)
    report['event_status'] = event_status
    report['event_source_ids'] = len(found)
    report['event_listed_slots'] = sum(any(x[2].startswith('Unverified feed | ') for x in rows) for rows in slots.values())
    Path('attempt.json').write_text(json.dumps(report, indent=1))
    print('Event status', event_status, 'source IDs',len(found),'listed slots',report['event_listed_slots'])
    chosen.update(slots)
    chosen[RED] = redzone(chosen, now)
    with gzip.open('new.tmp', 'wb', compresslevel=4) as g:
        g.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv>\n')
        for k in sorted(chosen):
            x = E.Element('channel', id=k)
            E.SubElement(x, 'display-name').text = C[k]
            g.write(E.tostring(x, encoding='utf8', xml_declaration=False) + b'\n')
        for k in sorted(chosen):
            for a, b, t, u, d in chosen[k]:
                x = E.Element('programme', channel=k, start=stamp(a), stop=stamp(b))
                for tag, val in programme_fields(t, u, d):
                    if val:
                        E.SubElement(x, tag).text = val
                g.write(E.tostring(x, encoding='utf8', xml_declaration=False) + b'\n')
        g.write(b'</tv>')
    with gzip.open('new.tmp') as g:
        for _, x in E.iterparse(g):
            x.clear()
    os.replace('new.tmp', 'guide.xml.gz')
    shutil.copyfile('attempt.json', 'status.tmp')
    os.replace('status.tmp', old)
if __name__ == '__main__':
    now = int(time.time())
    if '--sports' in sys.argv and Path('prior.gz').exists():
        chosen = collections.defaultdict(list)
        with gzip.open('prior.gz') as fp:
            for _,x in E.iterparse(fp):
                if x.tag == 'programme' and x.get('channel') in M:
                    chosen[x.get('channel')].append(prior_row(x))
                    x.clear()
        if sum(score(r, now, 12)>=.9 for r in chosen.values())>=1020:
            write(chosen,now,[])
        else:
            build(now)
    else:
        build(now)


