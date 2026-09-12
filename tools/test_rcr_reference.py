import unittest
from dataclasses import replace
from rcr_reference import History,Forecast,Params,assess,parameters_hash,reference_grade
from audit_kbl import holm

class RCRTests(unittest.TestCase):
    def setUp(self):
        self.p=Params(min_pool_players=2,min_reference_rows=4,min_reference_seasons=2)
        self.f=Forecast('p',2025,'2025-10-01',25,2024,'frozen-model','hash',(2022,2023,2024))
        self.history=[History(pid,y,40,1000,600,1800,f'{y+1}-04-01','GD','0')
                      for pid in ['p','q','r'] for y in [2022,2023,2024]]

    def test_reject_target_season_statistics(self):
        with self.assertRaisesRegex(ValueError,'training window'):
            assess(self.history+[History('p',2025,1,10,5,18,'2025-10-03','GD','0')],self.f,self.p)

    def test_reject_future_forecast_provenance(self):
        with self.assertRaises(ValueError):assess(self.history,replace(self.f,max_input_season=2025),self.p)

    def test_incomplete_training_window_rejected(self):
        with self.assertRaises(ValueError):assess(self.history,replace(self.f,complete_training_seasons=(2023,2024)),self.p)

    def test_reject_unknown_actual_input(self):
        with self.assertRaises(TypeError):Forecast(**{**self.f.__dict__,'actual_mpg':12.0})

    def test_zero_rate_variance_does_not_hide_role_change(self):
        normal=assess(self.history,self.f,self.p)
        down=assess(self.history,replace(self.f,projected_mpg=10),self.p)
        up=assess(self.history,replace(self.f,projected_mpg=40),self.p)
        self.assertLess(down['score'],normal['score']);self.assertLess(up['score'],normal['score'])
        self.assertLess(down['components']['signed_log_mpg_shift'],0)
        self.assertGreater(up['components']['signed_log_mpg_shift'],0)

    def test_small_sample_is_not_declared_fragile(self):
        h=[x for x in self.history if x.player_id!='p' or x.season==2024]
        result=assess(h,self.f,self.p)
        self.assertEqual(result['grade'],'INSUFFICIENT_HISTORY');self.assertIsNone(result['score'])

    def test_zero_projected_minutes_and_zero_scoring_are_finite(self):
        h=[replace(x,points=0) for x in self.history]
        result=assess(h,replace(self.f,projected_mpg=0),self.p)
        self.assertTrue(0<=result['score']<=1)

    def test_input_zero_minutes_and_nan_are_rejected(self):
        for h in [replace(self.history[0],minutes=0),replace(self.history[0],points=float('nan'))]:
            with self.assertRaises(ValueError):assess([h]+self.history[1:],self.f,self.p)

    def test_no_reference_no_grade_no_automatic_adjustment(self):
        result=assess(self.history,self.f,self.p)
        self.assertEqual(result['grade'],'UNCALIBRATED');self.assertIsNone(result['interval'])
        self.assertFalse(result['point_prediction_changed'])

    def test_quantiles_are_not_fixed_score_cutoffs(self):
        ref={'rcr_params_hash':parameters_hash(self.p),'rows':[
            {'target_season':2023+i//2,'max_input_season':2022+i//2,'score':v}
            for i,v in enumerate([.1,.2,.3,.4])]}
        grade,q=reference_grade(.4,ref,self.f,self.p)
        self.assertEqual(grade,'ROBUST_RELATIVE');self.assertAlmostEqual(q['q75'],.325)
        ref['rows'][0]['target_season']=2025
        with self.assertRaises(ValueError):reference_grade(.4,ref,self.f,self.p)

    def test_prior_excludes_subject_and_variance_weight_tracks_seasons(self):
        result=assess(self.history,self.f,self.p)
        self.assertEqual(result['components']['pool_players_excluding_subject'],2)
        doubled=[replace(x,gp=x.gp*2,minutes=x.minutes*2,points=x.points*2,possessions=x.possessions*2) for x in self.history]
        other=assess(doubled,self.f,self.p)
        self.assertAlmostEqual(result['components']['player_variance_weight'],other['components']['player_variance_weight'])

    def test_holm_known_example(self):
        self.assertEqual(holm([.01,.04,.03]),[.03,.06,.06])

if __name__=='__main__':unittest.main()
