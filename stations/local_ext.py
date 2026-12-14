"""Use named stations only, and keep event coverage separate from station counts."""
import re

CALLS = 'KCAL KCBS WRC WCSH KGW KSTW WUCW WHYY KAET KICU WCWG KUNS KVPT WMPB KOPB WPKD KBSI KXMC WEAU'.split()
LOCAL = {call.lower()+'.local.us': [['US_LOCALS1',call+'-DT.us_locals1']] for call in CALLS}
for station in ('KRQE','WNKY','WPTA','KION','KYMA'):
    LOCAL[station.lower()+'.dt2.local.us'] = [['US_LOCALS1',station+'-DT2.us_locals1']]
RED = 'nflredzone.event.us'
def redzone(chosen, now):
    # Use the explicit programme title as schedule evidence, never copy
    # unrelated programming from channels that carry the simulcast.
    a0, b0 = now-10800, now+7*86400
    spans=set()
    for key in ('skysportsmix.uk','skysportsfootball.uk','skysportsnfl.uk','nflnetwork.us'):
        for a,b,title,*_ in chosen.get(key, []):
            if (re.fullmatch(r'live:?\s+nfl red\s?zone',title.strip(),re.I)
                    and 3*3600 <= b-a <= 9*3600 and a<b0 and b>a0):
                spans.add((max(a,a0),min(b,b0)))
    rows=[]
    cursor=a0
    def idle(end):
        if cursor<end:
            rows.append((cursor,end,'NFL RedZone - No confirmed broadcast','',''))
    for a,b in sorted(spans):
        if any(c<b and d>a and (a,b)!=(c,d) for c,d in spans):
            continue
        idle(a)
        rows.append((a,b,'NFL RedZone - Scheduled (feed unverified)','',''))
        cursor=b
    idle(b0)
    return rows
