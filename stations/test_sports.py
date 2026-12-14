import unittest
from sports import correct_nhln, local_match

from event_slots import match, build_slots, SLOTS

class Events(unittest.TestCase):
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
        self.assertIn('Possible alternate',rows['dummy-4723'][1][2])
        self.assertEqual(rows['dummy-4737'][1][2],'NBA - Pelicans at Kings')
        self.assertIn('No confirmed event',rows['dummy-5218'][0][2])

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
if __name__=='__main__':unittest.main()
