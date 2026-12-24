import unittest
from sports import correct_nhln, local_match, choose_matchup, REGIONAL_NETWORKS

from event_slots import match, build_slots, SLOTS, valid_slot_title, event_inputs, schedule, HORIZON, LOOKBACK
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import time

class Events(unittest.TestCase):
    def test_separate_pass_numbering(self):
        from event_slots import catalog_assignments
        data={'dummy-4861':[(1,2,'Wrong (Live)')],'dummy-4734':[1],'other':[2]}
        snapshot={'as_of':100000,'available':['NFL Event 03'],'nfl':{'NFL Event 03':['Bills','Bears']}}
        games={'NFL':[(101000,'Buffalo Bills at Chicago Bears',False)]}
        got=catalog_assignments(data,games,100000,snapshot)
        self.assertEqual(set(got),{'dummy-4835','other'})
        self.assertIn('Bills',build_slots(100000,got,games)['dummy-4835'][1][2])
        self.assertEqual(catalog_assignments(data,games,400000,snapshot),{'other':[2]})
        games['NFL'].append((102000,'Buffalo Bills at Chicago Bears',False))
        self.assertEqual(catalog_assignments(data,games,100000,snapshot),{'other':[2]})
        games['NFL']=[(101000,'Buffalo Bills at Chicago Bears',True)]
        self.assertEqual(catalog_assignments(data,games,100000,snapshot),{'other':[2]})

    def test_catalog_warning(self):
        from event_slots import catalog_warning
        now=1000000
        game=(now+3600,'Houston Texans at Philadelphia Eagles',False)
        fresh={'as_of':now-3600,'nfl':{'NFL Event 01':['Eagles','Texans']}}
        self.assertIsNone(catalog_warning({'NFL':[game]},now,fresh))
        self.assertIn('lacks 1 of 1',catalog_warning({'NFL':[game]},now,{**fresh,'nfl':{'NFL Event 01':['Chiefs','Patriots']}}))
        self.assertIn('expired',catalog_warning({'NFL':[game]},now,{**fresh,'as_of':now-73*3600}))
        self.assertIn('unreadable',catalog_warning({'NFL':[game]},now,{}))
        # No game to list, so an old mapping needs no attention.
        for games in ({},{'NFL':[(game[0],game[1],True)]},{'NFL':[(now+HORIZON,game[1],False)]}):
            self.assertIsNone(catalog_warning(games,now,{**fresh,'as_of':0}))

    def test_description_matchups(self):
        from sports import description_matchups
        source=(10000,19000,'Live: NHL Hockey','','The Mammoth host the Hurricanes.')
        rows={'cw8kpax.us':[source]}
        fixture=(10000,'Hurricanes at Mammoth')
        self.assertEqual(len(description_matchups(rows,{'NHL':[fixture]})),1)
        self.assertEqual(rows['cw8kpax.us'][0][2],'Live: NHL - Hurricanes at Mammoth')
        self.assertEqual(rows['cw8kpax.us'][0][-1],source[-1])
        self.assertFalse(description_matchups(rows,{'NHL':[fixture]}))
        for games in ([],[(14000,fixture[1])],[(10000,'Kings at Mammoth')],[fixture,(10000,'Mammoth at Hurricanes')]):
            self.assertFalse(description_matchups({'cw':[source]}, {'NHL':games}))

    def test_monday(self):
        kickoff=1797297300
        game=(kickoff,'Pittsburgh Steelers at Jacksonville Jaguars',False)
        self.assertEqual(match('MNF Steelers at Jaguars',kickoff-86400,[game]),game)
        self.assertIsNone(match('Steelers at Jaguars',kickoff-86400,[game]))
    def test_conflicting_dates(self):
        self.assertIsNone(match('Bills at Packers',50000,[(50000,'Bills at Packers',False),(50001,'Bills at Packers',False)]))
    def test_old_game(self):
        self.assertIsNone(match('MNF Steelers at Jaguars',1700000000,[(1797297300,'Pittsburgh Steelers at Jacksonville Jaguars',False)]))
    def test_alternate(self):
        rows=build_slots(50000,{'dummy-4737':[(50000,60000,'Kings vs Pelicans (Live)')]},{'NBA':[(50000,'Pelicans at Kings',False)]})
        self.assertEqual(len(rows),161)
        self.assertTrue(all('No confirmed event' in r[2] for r in rows['dummy-4723']))
        self.assertIn('Unverified feed | NBA - Pelicans at Kings',[r[2] for r in rows['dummy-4737']])
        self.assertIn('No confirmed event',rows['dummy-5218'][0][2])

    def test_reported_nfl_case_is_not_claimed_verified(self):
        now = 1797212400
        game = (now, 'Buffalo Bills at Green Bay Packers', False)
        source = [(now, now+13500, 'Bills at Packers (Live)')]
        rows = build_slots(now, {'dummy-37542':source,'dummy-4859':source}, {'NFL':[game]})
        for key in ('dummy-37542','dummy-4859'):
            self.assertIn('Unverified feed | NFL - Buffalo Bills at Green Bay Packers',
                          [r[2] for r in rows[key]])
            self.assertTrue(all(valid_slot_title(key,r[2]) for r in rows[key]))
            self.assertFalse(valid_slot_title(key,'NFL - Buffalo Bills at Green Bay Packers'))
            self.assertFalse(valid_slot_title(key,'Live: NFL - Buffalo Bills at Green Bay Packers'))

    def test_idle_rows_have_full_coverage_without_invented_games(self):
        now = 50000
        rows = build_slots(now, {}, {})
        self.assertEqual(len(rows), 161)
        for key, entries in rows.items():
            self.assertEqual(entries, [(now-10800,now+HORIZON,SLOTS[key]+' - No confirmed event','','')])
            self.assertTrue(valid_slot_title(key, entries[0][2]))

    def test_shared_nickname_not_two_teams(self):
        self.assertIsNone(match('United (Live)',50000,
                         [(50000,'Atlanta United at D.C. United',False)],'MLS'))

    def test_nfl_day_correction_not_applied_to_other_sports(self):
        kickoff=1797297300
        self.assertIsNone(match('MNF Steelers at Jaguars',kickoff-86400,
                         [(kickoff,'Steelers at Jaguars',False)],'NBA'))

    def test_final_event_is_not_upcoming_or_live(self):
        now=50000
        source={'dummy-37542':[(now-3600,now+7200,'Bills at Packers (Live)')]}
        rows=build_slots(now,source,{'NFL':[(now-3600,'Bills at Packers',True)]})
        self.assertEqual(rows['dummy-37542'],
                         [(now-LOOKBACK,now+HORIZON,SLOTS['dummy-37542']+' - No confirmed event','','')])

    def test_event_rows_cover_exact_window(self):
        now=50000
        start=now+HORIZON-1800
        source={'dummy-37542':[(start,start+10800,'Bills at Packers (Live)')]}
        rows=build_slots(now,source,{'NFL':[(start,'Bills at Packers',False)]})['dummy-37542']
        self.assertEqual(rows[0][0],now-LOOKBACK)
        self.assertEqual(rows[-1][1],now+HORIZON)
        self.assertTrue(all(a[1]==b[0] for a,b in zip(rows,rows[1:])))
        self.assertEqual(rows[-1][2],'Unverified feed | NFL - Bills at Packers')

    def test_stale_hockey_snapshot_does_not_label_events(self):
        import os
        import json
        with TemporaryDirectory() as td:
            path=Path(td)/'nhl.json'
            path.write_text(json.dumps({'gameWeek':[{'games':[{'gameScheduleState':'OK',
                'gameState':'FUT','startTimeUTC':'2026-12-14T20:00:00Z',
                'awayTeam':{'commonName':{'default':'Devils'}},
                'homeTeam':{'commonName':{'default':'Bruins'}}}]}]}))
            now=int(time.time())
            os.utime(path,(now-90000,now-90000))
            with patch('event_slots.ROOT',Path(td)):
                self.assertNotIn('NHL',schedule(now))
                os.utime(path,(now,now))
                self.assertEqual(len(schedule(now)['NHL']),1)

    def test_missing_event_file_does_not_block_station_refresh(self):
        with TemporaryDirectory() as td:
            path = Path(td)/'not-found.gz'
            self.assertEqual(event_inputs(path, int, int(time.time())),
                             ({}, {}, 'event_source_missing_or_stale'))

    def test_incomplete_event_source_fails_closed(self):
        with TemporaryDirectory() as td:
            path = Path(td)/'live.gz'
            path.touch()
            with patch('event_slots.assignments',return_value={'dummy-37542':[]}):
                self.assertEqual(event_inputs(path, int, int(time.time())),
                                 ({}, {}, 'event_source_incomplete'))

class RegionalMatchups(unittest.TestCase):
    kickoff = 50000
    game = 'Devils at Bruins'
    def select(self, title, sub='', desc='', regional=True, names=None, start=None):
        a = self.kickoff if start is None else start
        row = (a, a+10800, title, sub, desc)
        return choose_matchup('NHL', self.kickoff, row,
                              {self.game} if names is None else names, regional)
    def test_regional_generic_with_both_teams(self):
        self.assertEqual(self.select('Live: NHL Hockey', 'Bruins host Devils'), self.game)
    def test_regional_generic_without_teams(self):
        self.assertIsNone(self.select('Live: NHL Hockey'))
        self.assertIsNone(self.select('Live: NHL Hockey', 'Bruins'))
    def test_ambiguous_regional_match(self):
        self.assertIsNone(self.select('Live: NHL Hockey', 'Bruins Devils Rangers Flyers',
                                     names={self.game, 'Rangers at Flyers'}))
    def test_wrong_specific_title_preserved(self):
        self.assertIsNone(self.select('Live: NHL - Rangers at Flyers', 'Bruins Devils'))
    def test_national_generic(self):
        self.assertEqual(self.select('live: nhl hockey', regional=False), self.game)
    def test_national_conflicting_games(self):
        self.assertIsNone(self.select('Live: NHL Hockey', regional=False,
                                     names={self.game, 'Rangers at Flyers'}))
    def test_non_game_programs(self):
        for title in ('Live: NHL Pregame', 'Live: NHL Post-game', 'Live: NHL Replay',
                      'Live: NHL Highlights', 'Live: NHL Tonight'):
            with self.subTest(title=title):
                self.assertIsNone(self.select(title, 'Bruins Devils', regional=False))
    def test_kickoff_must_be_inside_slot(self):
        self.assertIsNone(self.select('Live: NHL Hockey', 'Bruins Devils',
                                     start=self.kickoff+60))
    def test_exact_existing_regional_ids(self):
        self.assertEqual(REGIONAL_NETWORKS['cw'], ('cw8kpax.us',))
        self.assertEqual(REGIONAL_NETWORKS['nbc sports philadelphia'],
                         ('NBCSportsPhiladelphiaHD(NBCSPAH).us',))

class Hockey(unittest.TestCase):
    start=50000
    name='Devils at Bruins'
    def apply(self,rows,extra=()):
        items=[(self.start+a,self.start+b,t,'','') for a,b,t in rows]
        games=[('NHL',self.start,'NHLN',self.name),*extra]
        output,edits=correct_nhln(items,games,self.start-60,self.start+86400)
        self.assertTrue(all(a[1]<=b[0] for a,b in zip(output,output[1:])))
        return [(a-self.start,b-self.start,t) for a,b,t,*_ in output]
    def test_local(self):
        game = 'Buffalo Bills at Green Bay Packers'
        games = {game, 'Philadelphia Eagles at Dallas Cowboys'}
        self.assertEqual(local_match(games,'The Packers host the Bills'), game)
        self.assertIsNone(local_match(games,'NFL Football'))
        self.assertIsNone(local_match(games,'Bills Packers Eagles Cowboys'))
    def test_recap(self):
        self.assertEqual(self.apply([(-600,12000,'4 Nations Face-Off Recap')]),[(-600,0,'4 Nations Face-Off Recap'),(0,9000,'Live: NHL - Devils at Bruins'),(9000,12000,'4 Nations Face-Off Recap')])
    def test_published_duration(self):
        self.assertEqual(self.apply([(-300,10800,'Live: NHL Hockey')])[0][:2],(-300,10800))
    def test_gap(self):
        self.assertEqual(self.apply([])[0][2],'Live: NHL - Devils at Bruins')
    def test_conflict(self):
        self.assertEqual(self.apply([],[('NHL',50000,'NHLN','Other game')]),[])
    def test_next_game(self):
        self.assertEqual(self.apply([],[('NHL',57200,'NHLN','Other game')])[0][1],7200)
    def test_regional(self):
        self.assertEqual(correct_nhln([], [('NHL',50000,'MSG',self.name)],49900,60000),([],[]))
    def test_postgame(self):
        self.assertEqual(self.apply([(8000,10000,'Live: Postgame')])[0][1],8000)
    def test_past(self):
        self.assertEqual(correct_nhln([], [('NHL',50000,'NHLN',self.name)],70000,80000),([],[]))
class RedZoneTests(unittest.TestCase):
    def test_schedule(self):
        from local_ext import redzone
        event=(1000,26200,'Live NFL RedZone','','')
        rows=redzone({'skysportsmix.uk':[event,event]},0)
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[1][:2],event[:2])
        self.assertEqual(sum(r[1]-r[0] for r in rows),7*86400+10800)
    def test_ambiguous_and_replay(self):
        from local_ext import redzone
        for feed in ([],[(0,25200,'NFL RedZone Replay')],[(0,25200,'Live NFL RedZone'),(300,25500,'Live NFL Redzone')]):
            self.assertEqual(len(redzone({'skysportsmix.uk':feed},0)),1)
class ProgrammeMetadata(unittest.TestCase):
    def test_round_trip(self):
        from refresh import programme_fields, prior_row, E, stamp
        node=E.Element('programme',start=stamp(0),stop=stamp(3600))
        fields=dict(programme_fields('30 for 30','A & B','A basketball story.'))
        self.assertEqual(fields['desc'],'A & B — A basketball story.')
        for k,v in fields.items():
            E.SubElement(node,k).text=v
        row=prior_row(E.fromstring(E.tostring(node)))
        self.assertEqual(dict(programme_fields(*row[2:])),fields)
    def test_unsafe_details_omitted(self):
        from refresh import programme_fields
        for x in ('https://example.org/a','token = secret','<a>abc</a>','test@example.org','No description available'):
            self.assertEqual(dict(programme_fields('News',x,x)),{'title':'News'})
    def test_subtitle_fallback(self):
        from refresh import programme_fields
        self.assertEqual(dict(programme_fields('Series','Episode',''))['desc'],'Episode')
        self.assertNotIn('desc',dict(programme_fields('News','','')))

if __name__=='__main__':unittest.main()
