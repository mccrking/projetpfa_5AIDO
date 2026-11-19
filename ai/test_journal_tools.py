import unittest
from ai.themes import extract_themes,extractive_review
from ai.journal_tools import JournalTools,validate_entries,weekly_trends

class FakeAnalyzer:
    calls=0
    def analyze(self,text,language):
        self.calls+=1
        return {'status':'estimated','scores':{'sadness':.6},'unsupported_for_validated_display':[]}

class JournalTests(unittest.TestCase):
    def entry(self,**kw):
        return {'id':'one','language':'fr','date':'2026-11-19','text':"Je prépare mon examen. J'ai besoin de sommeil.",'self_rating':4,**kw}

    def test_consent_precedes_any_analysis(self):
        analyzer=FakeAnalyzer()
        with self.assertRaises(PermissionError):JournalTools(analyzer).run({'action':'analyze_entry','consent':False,'entries':[self.entry()]})
        self.assertEqual(analyzer.calls,0)

    def test_topic_evidence_exact_original_offsets_in_three_languages(self):
        for language,text,theme in [('fr','Mon examen approche.','studies'),('en','I need sleep.','sleep'),('ar','أحتاج إلى النوم.','sleep')]:
            themes=extract_themes(text,language)
            self.assertIn(theme,[x['theme'] for x in themes])
            for item in themes:
                for span in item['evidence']:self.assertEqual(text[span['start']:span['end']],span['text'])

    def test_summary_is_source_span_not_generated(self):
        entry=self.entry();review=extractive_review([entry])
        self.assertTrue(review['excerpts'])
        for excerpt in review['excerpts']:
            self.assertEqual(excerpt['quote'],entry['text'][excerpt['start']:excerpt['end']])
            self.assertEqual(excerpt['entry_id'],entry['id'])

    def test_rating_validation_and_duplicate_ids(self):
        for value in [float('nan'),float('inf'),True,6,0,-1,'4']:
            e=self.entry();e['self_rating']=value
            with self.assertRaises(ValueError):validate_entries([e])
        with self.assertRaises(ValueError):validate_entries([self.entry(),self.entry()])

    def test_self_report_separate_from_ai_and_missing_rating_not_zero(self):
        e=self.entry();e['self_rating']=None
        trends=weekly_trends([e],[{'scores':{'sadness':.6}}])
        week=trends['weeks'][0]
        self.assertIsNone(week['self_rating_mean'])
        self.assertEqual(week['emotion_score_means']['sadness'],.6)
        self.assertEqual(week['entry_count'],1)

    def test_traces_exclude_journal_content(self):
        e=self.entry();result=JournalTools(FakeAnalyzer()).run({'action':'review_period','consent':True,'entries':[e]})
        self.assertNotIn(e['text'],str(result['trace']))

if __name__=='__main__':unittest.main()
