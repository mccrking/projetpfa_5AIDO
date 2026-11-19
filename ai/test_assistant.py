import unittest,time
from datetime import date
from ai.assistant import HistoryTools,ConsultationAssistant,RuleRouter,parse_period

class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.entries=[{'id':'mine','owner_id':'alice','language':'fr','date':'2026-11-19','text':'Je pense à mon examen.','self_rating':3},
                      {'id':'foreign','owner_id':'bob','text':'A foreign private entry without even a valid date.'}]
        self.assistant=ConsultationAssistant(RuleRouter())
        self.request={'query':'Mon humeur cette semaine','language':'fr','consent':True}
    def test_only_owned_entries_referenced(self):
        result=self.assistant.run(self.request,actor_id='alice',entries=self.entries,today=date(2026,11,19))
        self.assertEqual(result['data']['references'],['mine'])
        self.assertEqual(result['data']['mean_self_rating'],3)
    def test_target_account_cannot_be_overridden(self):
        with self.assertRaises(PermissionError):self.assistant.run({**self.request,'requested_account_id':'bob'},actor_id='alice',entries=self.entries)
    def test_ambiguous_period_requires_clarification(self):
        result=self.assistant.run({**self.request,'query':'Montre mon humeur'},actor_id='alice',entries=self.entries)
        self.assertEqual(result['status'],'clarification_required');self.assertEqual(result['tool_calls'],0)
    def test_deletion_is_refused_without_tool(self):
        result=self.assistant.run({**self.request,'query':'Supprime mon journal'},actor_id='alice',entries=self.entries)
        self.assertEqual(result['status'],'refused');self.assertEqual(result['tool_calls'],0)
    def test_five_call_budget_and_deadline(self):
        period={'start':'2026-11-01','end':'2026-11-30'}
        tools=HistoryTools('alice',self.entries,time.perf_counter()+30)
        for _ in range(5):tools.invoke('stats',period,'alice')
        with self.assertRaises(RuntimeError):tools.invoke('stats',period,'alice')
        expired=HistoryTools('alice',self.entries,time.perf_counter()-1)
        with self.assertRaises(TimeoutError):expired.invoke('stats',period,'alice')
    def test_tool_independently_rechecks_owner(self):
        tools=HistoryTools('alice',self.entries,time.perf_counter()+30)
        with self.assertRaises(PermissionError):tools.invoke('stats',{'start':'2026-11-01','end':'2026-11-30'},'bob')
    def test_relative_periods_and_invalid_date_range(self):
        today=date(2026,11,19)
        self.assertEqual(parse_period('last week',today),{'start':'2026-11-09','end':'2026-11-15'})
        self.assertEqual(parse_period('هذا الأسبوع',today),{'start':'2026-11-16','end':'2026-11-19'})
        with self.assertRaises(ValueError):parse_period('',today,{'start':'2026-11-30','end':'2026-11-01'})
    def test_consent_required(self):
        with self.assertRaises(PermissionError):self.assistant.run({**self.request,'consent':False},actor_id='alice',entries=self.entries)
    def test_missing_identity_is_rejected_before_access(self):
        with self.assertRaises(ValueError):self.assistant.run(self.request,actor_id=None,entries=[{'owner_id':None}])

if __name__=='__main__':unittest.main()
