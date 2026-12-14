import json, datetime as dt, collections, concurrent.futures, time

def enrich(chosen, now, download):
    day = dt.datetime.fromtimestamp(now - 36000, dt.timezone.utc).date()
    events = []
    games = []

    def read(name, url):
        p = download(name, url)
        if not p.exists() or time.time() - p.stat().st_mtime > 129600:
            return {}
        return json.loads(p.read_bytes())

    def fixture(s):
        return int(dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())
    try:
        for d in read('nhl.json', 'https://api-web.nhle.com/v1/schedule/' + str(day)).get('gameWeek', []):
            for g in d['games']:
                if g.get('gameScheduleState') != 'OK':
                    continue
                for x in g['tvBroadcasts']:
                    if x['countryCode'] == 'US':
                        games.append(('NHL', fixture(g['startTimeUTC']), x['network'], ' at '.join((g[k + 'Team']['commonName']['default'] for k in ['away', 'home']))))
    except Exception as e:
        print('NHL', type(e).__name__)

    def get(task):
        league, path, date = task
        url = 'https://site.api.espn.com/apis/site/v2/sports/' + path + '/scoreboard?dates=' + date
        try:
            for g in read(league + date + '.json', url).get('events', []):
                if g['status']['type']['name'] in ('STATUS_POSTPONED', 'STATUS_CANCELED', 'STATUS_SUSPENDED'):
                    continue
                for b in g['competitions'][0]['broadcasts']:
                    for n in b['names']:
                        games.append((league, fixture(g['date']), n, g['name']))
        except Exception as e:
            print(league, type(e).__name__)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(get, [(l, p, (day + dt.timedelta(days=i)).strftime('%Y%m%d')) for l, p in [('NFL', 'football/nfl'), ('NBA', 'basketball/nba'), ('MLB', 'baseball/mlb')] for i in range(5)]))
    nets = {'NHLN': ['nhl.us'], 'MSG': ['msg.us'], 'ESPN': ['espn.us'], 'ESPN2': ['espn2.us'], 'TNT': ['tnt.us'], 'NBA TV': ['nbatv.us'], 'MLB Network': ['mlbnetwork.us'], 'NFL Network': ['nflnetwork.us'], 'FS1': ['fs1.us'], 'NBC': ['nbcwnbcnycny.us', 'nbcwcauphiladelphiapa.us'], 'ABC': ['abcwabcnycny.us', 'abcwpviphiladelphiapa.us'], 'CBS': ['cbswcbsnycny.us', 'cbskywphiladelphiapa.us'], 'Fox': ['foxwnywnycny.us', 'foxphiladelphia.us']}
    for league, t, n, name in sorted(set(games)):
        for k in nets.get(n, []):
            rows = chosen.get(k, [])
            for j, (a, b, title, sub, desc) in enumerate(rows):
                if abs(a - t) > 1800 or b <= t or league not in title or ('live' not in title.lower()) or (b - a < 5400):
                    continue
                if len({gn for gl, gt, gnet, gn in games if gl == league and gnet == n and (abs(gt - a) <= 1800)}) != 1:
                    continue
                if n in ('Fox', 'CBS', 'NBC', 'ABC') and (not all((side.split()[-1].lower() in (desc + sub).lower() for side in name.split(' at ')))):
                    continue
                rows[j] = (a, b, 'Live: ' + league + ' - ' + name, sub, desc)
                events.append([k, a, b, name])
    return events
