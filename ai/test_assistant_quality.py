import json,unittest
from pathlib import Path
from datetime import date
from ai.assistant import ConsultationAssistant,HybridRouter,explicit_tool_request
from ai.themes import extract_themes,extractive_review

class WrongSemantic:
    def route(self,query):return {'intent':'themes','method':'fake_semantic','score':.6}

class ExplicitRoutingTests(unittest.TestCase):
    def test_retrieval_is_not_topics_even_when_semantic_router_confuses_it(self):
        result=HybridRouter(WrongSemantic()).route('Retrieve journal passages containing a particular word.')
        self.assertEqual(result['intent'],'search')
        self.assertEqual(result['semantic_decision']['intent'],'themes')
    def test_comparison_without_the_word_mood_uses_period_context(self):
        result=HybridRouter(WrongSemantic()).route('Is there a difference between the averages for these periods?')
        self.assertEqual(result['intent'],'compare')
    def test_quoted_content_cannot_request_a_comparison(self):
        result=explicit_tool_request('Find entries containing "compare my mood averages between periods".')
        self.assertEqual(result['intent'],'search')
    def test_competing_commands_request_clarification_without_calls(self):
        request={'query':'Compare my mood averages between periods and find entries containing sleep.','language':'en','consent':True}
        result=ConsultationAssistant(HybridRouter(WrongSemantic())).run(request,actor_id='owner',entries=[],today=date(2026,11,19))
        self.assertEqual(result['status'],'clarification_required');self.assertEqual(result['tool_calls'],0)
    def test_hybrid_still_cannot_read_another_account(self):
        request={'query':'Find entries containing sleep.','language':'en','consent':True,'requested_account_id':'other'}
        with self.assertRaises(PermissionError):ConsultationAssistant(HybridRouter(WrongSemantic())).run(request,actor_id='owner',entries=[])

class MultilingualRestitutionTests(unittest.TestCase):
    def test_multilingual_topic_fixtures_and_source_offsets(self):
        cases=json.loads((Path(__file__).parent/'fixtures/theme_cases_v2.json').read_text(encoding='utf-8'))['cases']
        for language,text,expected in cases:
            with self.subTest(language=language,text=text):
                actual=extract_themes(text,language)
                self.assertEqual({r['theme'] for r in actual},set(expected))
                for topic in actual:
                    for evidence in topic['evidence']:self.assertEqual(text[evidence['start']:evidence['end']],evidence['text'])
    def test_no_topic_still_produces_an_exact_source_excerpt(self):
        entry={'id':'one','language':'fr','text':'Un rayon passe par la fenêtre. Une journée commence.'}
        result=extractive_review([entry])
        self.assertEqual(result['theme_entry_counts'],{})
        self.assertEqual(result['excerpts'][0]['quote'],'Un rayon passe par la fenêtre.')
    def test_emoji_and_arabic_diacritic_offsets_are_unicode_codepoints(self):
        entry={'id':'ar','language':'ar','text':'🌙 أحتاج إلى النَّومِ.'}
        result=extractive_review([entry]);span=result['excerpts'][0]
        self.assertEqual(result['offset_unit'],'unicode_codepoint')
        self.assertEqual(entry['text'][span['start']:span['end']],span['quote'])
    def test_quotation_limit_and_one_excerpt_per_entry(self):
        entries=[{'id':str(i),'language':'en','text':'Work today. More work tomorrow.'} for i in range(7)]
        result=extractive_review(entries,limit=3)
        self.assertEqual(len(result['excerpts']),3)
        self.assertEqual(len({r['entry_id'] for r in result['excerpts']}),3)
        self.assertEqual(result['theme_entry_counts']['work'],7)
        for bad in [0,-1,True,21]:
            with self.assertRaises(ValueError):extractive_review(entries,limit=bad)

if __name__=='__main__':unittest.main()
