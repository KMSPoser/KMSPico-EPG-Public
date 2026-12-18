import json, datetime as dt, collections, concurrent.futures, time, re

def correct_nhln(rows, fixtures, now, horizon):
    """Use U.S. national NHLN assignments only. Return rows and corrections."""
    by_start = collections.defaultdict(set)
    for league, start, network, name in fixtures:
        if league == 'NHL' and network == 'NHLN':
            by_start[start].add(name)
    edits = []
    starts = sorted(by_start)
    for idx, start in enumerate(starts):
        if len(by_start[start]) != 1 or not now-10800 <= start < horizon:
            continue
        name = next(iter(by_start[start]))
        following = starts[idx+1] if idx+1 < len(starts) else float('inf')
        slots = [(a,b) for a,b,title,*_ in rows
                 if abs(a-start) <= 1800 and 5400 <= b-a <= 14400 and a <= start < b
                 and 'live' in title.lower() and 'nhl' in title.lower()
                 and not any(w in title.lower() for w in ('pregame','pre-game','recap','highlights','postgame','tonight'))]
        if len(slots) == 1:
            a,b = slots[0]
            b = min(b, following)
        else:
            a,b = start,min(start+9000,following)
            for l,r,title,*_ in rows:
                if start < l < b and any(w in title.lower() for w in ('live:', 'postgame','post-game','pregame','pre-game')):
                    b=l
        if b-a < 3600:
            continue
        fixed = []
        for l,r,title,sub,desc in rows:
            if r <= a or l >= b:
                fixed.append((l,r,title,sub,desc))
                continue
            if l < a:
                fixed.append((l,a,title,sub,desc))
            if r > b:
                fixed.append((b,r,title,sub,desc))
        fixed.append((a,b,'Live: NHL - '+name,'',''))
        rows = sorted(fixed)
        edits.append(['nhl.us',a,b,name])
    return rows, edits

def local_match(names, text):
    import re
    matches = []
    for name in names:
        sides = name.split(' at ')
        if len(sides) == 2 and all(s.strip() and re.search(r'\b' + re.escape(s.split()[-1]) + r'\b', text, re.I) for s in sides):
            matches.append(name)
    return matches[0] if len(matches) == 1 else None

# Explicit timetable IDs only; network name similarity does not establish a feed.
REGIONAL_NETWORKS = {
    'msg': ('msg.us',),
    'nbc sports boston': ('NBCSportsBostonHD(NBCSBH).us',),
    'nbc sports california': ('NBCSportsCaliforniaHD(NBSCAHD).us',),
    'nbc sports philadelphia': ('NBCSportsPhiladelphiaHD(NBCSPAH).us',),
    'nesn': ('nesn.us',),
    'nesn plus': ('nesnplus.us',),
    'sportsnet pittsburgh': ('sportsnetpittsburgh.us',),
    'cw': ('cw8kpax.us',),
    'the cw': ('cw8kpax.us',),
}
NON_GAME = re.compile(r'\b(?:pre[ -]?game|post[ -]?game|recap|highlights?|tonight|replay|encore|studio|countdown)\b', re.I)

def eligible_game_slot(league, kickoff, row):
    a, b, title, sub, desc = row
    return (abs(a - kickoff) <= 1800 and a <= kickoff < b
            and 5400 <= b - a <= 21600
            and re.search(r'\b' + re.escape(league) + r'\b', title, re.I)
            and re.search(r'\blive\b', title, re.I)
            and not NON_GAME.search(title))

def generic_game_title(league, title):
    cleaned = re.sub(r'[^a-z0-9]+', ' ', title.lower()).strip()
    names = {'NFL': 'football', 'NHL': 'hockey', 'NBA': 'basketball',
             'MLB': 'baseball', 'WNBA': 'basketball', 'MLS': 'soccer'}
    suffix = names.get(league, '')
    allowed = {f'live {league.lower()}', f'{league.lower()} live'}
    if suffix:
        allowed.update({f'live {league.lower()} {suffix}', f'{league.lower()} {suffix} live'})
    return cleaned in allowed

def choose_matchup(league, kickoff, row, names, regional):
    if not eligible_game_slot(league, kickoff, row):
        return None
    title, sub, desc = row[2:]
    generic = generic_game_title(league, title)
    if regional:
        # A national network assignment alone cannot identify a local broadcast.
        match = local_match(names, ' '.join((title, sub, desc)))
        if not match or (not generic and local_match(names, title) != match):
            return None
        return match
    if len(names) != 1:
        return None
    match = next(iter(names))
    # Never replace an already specific conflicting title on weaker evidence.
    return match if generic or local_match(names, title) == match else None

def description_matchups(chosen, fixtures):
    """Both clubs and a unique nearby fixture are required, even for affiliates."""
    edits=[]
    by_title={'live: nfl football':'NFL','live: nba basketball':'NBA','live: nhl hockey':'NHL'}
    for key,rows in chosen.items():
        for j,row in enumerate(rows):
            a,b,title,sub,desc=row
            league=by_title.get(title.strip().casefold())
            if not league or NON_GAME.search(sub):
                continue
            text=' '.join((sub,desc)).strip()
            if not text:
                continue
            candidates=set()
            for start,name in fixtures.get(league,()):
                if not eligible_game_slot(league,start,row):
                    continue
                parts=name.split(' at ')
                if len(parts)!=2 or not all(p.strip() for p in parts):
                    continue
                words=[p.split()[-1] for p in parts]
                if len(set(words))<2:
                    continue
                if all(re.search(r'\b'+re.escape(w)+r'\b',text,re.I) for w in words):
                    candidates.add(name)
            if len(candidates)==1:
                name=candidates.pop()
                rows[j]=(a,b,'Live: '+league+' - '+name,sub,desc)
                edits.append([key,a,b,name])
    return edits

def enrich(chosen, now, download):
    day = dt.datetime.fromtimestamp(now - 36000, dt.timezone.utc).date()
    events = []
    games = []
    fixtures = {l:set() for l in ("NBA","NHL","NFL")}

    def read(name, url):
        p = download(name, url)
        if not p.exists() or time.time() - p.stat().st_mtime > 129600:
            return {}
        return json.loads(p.read_bytes())

    def fixture(s):
        return int(dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())
    try:
        week = read('nhl.json', 'https://api-web.nhle.com/v1/schedule/' + str(day)).get('gameWeek', [])
        if not any(d.get('date') == str(day) for d in week):
            raise ValueError('Missing requested NHL schedule day')
        for d in week:
            for g in d['games']:
                if g.get('gameScheduleState') != 'OK' or g.get('gameState') not in {'FUT','PRE','LIVE','CRIT'}:
                    continue
                fixtures['NHL'].add((fixture(g['startTimeUTC']), ' at '.join(g[k+'Team']['commonName']['default'] for k in ['away','home'])))
                for x in g['tvBroadcasts']:
                    if x['countryCode'] == 'US' and (x['network'] != 'NHLN' or x.get('market') == 'N'):
                        games.append(('NHL', fixture(g['startTimeUTC']), x['network'], ' at '.join((g[k + 'Team']['commonName']['default'] for k in ['away', 'home']))))
    except Exception as e:
        raise RuntimeError('NHL schedule check unavailable; retain previous guide') from e

    def get(task):
        league, path, date = task
        url = 'https://site.api.espn.com/apis/site/v2/sports/' + path + '/scoreboard?dates=' + date
        try:
            for g in read(league + date + '.json', url).get('events', []):
                if g['status']['type']['name'] in ('STATUS_POSTPONED', 'STATUS_CANCELED', 'STATUS_SUSPENDED'):
                    continue
                if league in fixtures and g['status']['type']['name'] in ('STATUS_SCHEDULED','STATUS_IN_PROGRESS','STATUS_HALFTIME','STATUS_END_PERIOD'):
                    fixtures[league].add((fixture(g['date']),g['name']))
                for b in g['competitions'][0]['broadcasts']:
                    for n in b['names']:
                        games.append((league, fixture(g['date']), n, g['name']))
        except Exception as e:
            print(league, type(e).__name__)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(get, [(l, p, (day + dt.timedelta(days=i)).strftime('%Y%m%d')) for l, p in [('NFL', 'football/nfl'), ('NBA', 'basketball/nba'), ('MLB', 'baseball/mlb'), ('WNBA', 'basketball/wnba'), ('MLS', 'soccer/usa.1')] for i in range(3 if l in ('WNBA','MLS') else 5)]))
    nets = {'NHLN': ['nhl.us'], 'MSG': ['msg.us'], 'ESPN': ['espn.us'], 'ESPN2': ['espn2.us'], 'TNT': ['tnt.us'], 'NBA TV': ['nbatv.us'], 'MLB Network': ['mlbnetwork.us'], 'NFL Network': ['nflnetwork.us'], 'FS1': ['fs1.us']}
    local = {'NBC':'nbc','ABC':'abc','CBS':'cbs','Fox':'fox'}
    for network, prefix in local.items():
        nets[network] = [k for k in chosen if k.lower().startswith(prefix) and k.lower().endswith('.us')
                         and not k.lower().startswith(('nbcsports','cbssports','foxsports','nbcsn'))]
    nets = {n.casefold(): ids for n, ids in nets.items()}
    nets.update(REGIONAL_NETWORKS)
    regional = {n.casefold() for n in local} | set(REGIONAL_NETWORKS)
    if 'nhl.us' in chosen:
        chosen['nhl.us'], edits = correct_nhln(chosen['nhl.us'], games, now, now+96*3600)
        events.extend(edits)
    events.extend(description_matchups(chosen,fixtures))
    for league, t, n, name in sorted(set(games)):
        network = n.strip().casefold()
        if network == 'nhln':
            continue
        for k in nets.get(network, ()):
            rows = chosen.get(k, [])
            for j, row in enumerate(rows):
                a, b, title, sub, desc = row
                names = {gn for gl, gt, gnet, gn in games
                         if gl == league and gnet.strip().casefold() == network and abs(gt-a) <= 1800}
                if choose_matchup(league, t, row, names, network in regional) != name:
                    continue
                replacement = 'Live: ' + league + ' - ' + name
                if title != replacement:
                    rows[j] = (a, b, replacement, sub, desc)
                    events.append([k, a, b, name])
    return events

