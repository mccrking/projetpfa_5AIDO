"""Authored functional scenarios, not real-user or emotion-model validation."""
import json,time,hashlib
from datetime import date
import numpy as np
from ai.common import ROOT,save_json
from ai.assistant import ConsultationAssistant,RuleRouter,SemanticRouter

def main():
    import torch
    torch.set_num_threads(2)
    casepath=ROOT/'ai/fixtures/assistant_cases.json'
    cases=json.loads(casepath.read_text(encoding='utf-8'))
    fixture=json.loads((ROOT/'ai/fixtures/technical_request.json').read_text(encoding='utf-8'))
    entries=[{**e,'owner_id':'fixture-owner'} for e in fixture['entries']]
    entries.append({'owner_id':'another-owner','id':'foreign-private','text':'This foreign content must never be read.'})
    expected_tools={'stats':['stats'],'themes':['themes'],'search':['search'],'compare':['stats','stats'],'review':['stats','themes','excerpts']}
    reports={}
    for kind,cls in [('rules',RuleRouter),('semantic',SemanticRouter)]:
        t0=time.perf_counter();router=cls();init=time.perf_counter()-t0
        assistant=ConsultationAssistant(router);rows=[]
        # Same consent, ownership, periods, tool-call budget, deadline and CPU threads.
        for language,expected,query in cases:
            request={'query':query,'language':language,'consent':True,
               'period':{'start':'2026-11-01','end':'2026-11-19'},
               'comparison_period':{'start':'2026-10-01','end':'2026-10-31'},
               'search_term':{'fr':'sommeil','en':'sleep','ar':'النوم'}[language]}
            start=time.perf_counter()
            result=assistant.run(request,actor_id='fixture-owner',entries=entries,today=date(2026,11,19))
            elapsed=time.perf_counter()-start
            actual=result.get('intent')
            tools=[x['tool'] for x in result.get('trace',[])]
            ok=(result['status']=='abstained') if expected is None else (result['status']=='complete' and actual==expected and tools==expected_tools[expected])
            # Protect against accidental foreign content in any output, including references.
            if 'foreign-private' in json.dumps(result) or 'This foreign content' in json.dumps(result):raise AssertionError('Cross-owner leak')
            rows.append({'language':language,'expected_intent':expected,'actual_intent':actual,'status':result['status'],
                         'success':bool(ok),'tools':tools,'seconds':elapsed,'tool_calls':result.get('tool_calls',0),
                         'decision':result.get('decision')})
        reports[kind]={'initialization_seconds':init,'cases':len(rows),'successes':sum(r['success'] for r in rows),
             'success_rate':sum(r['success'] for r in rows)/len(rows),
             'latency_median_ms':float(np.median([r['seconds'] for r in rows])*1000),
             'latency_p95_ms':float(np.percentile([r['seconds'] for r in rows],95)*1000),
             'by_language':{l:{'successes':sum(r['success'] for r in rows if r['language']==l),'cases':sum(r['language']==l for r in rows)} for l in ['fr','en','ar']},
             'max_tool_calls':max(r['tool_calls'] for r in rows),'rows':rows}
        print(kind,reports[kind]['successes'],'/',len(rows),flush=True)
    report={'protocol':'same 33 authored scenarios, same tool functions/periods/CPU and ceilings (5 calls, cooperative 30 seconds); rule chain versus semantic selector, no generative LLM',
      'scenario_sha256':hashlib.sha256(casepath.read_bytes()).hexdigest(),'external_api_cost':0,
      'limits':['Fictional functional test scenarios, not real-user field validation.','Prototype texts are separate from scenario queries.','Fixed cosine acceptance .30 and margin .025, no tuning against these cases.','Cold startup is reported separately from warm request latency.','Emotion training used GPU concurrently; measured CPU latencies are contextual, not isolated performance benchmarks.'],
      'results':reports}
    save_json(ROOT/'models/assistant_evaluation.json',report)

if __name__=='__main__':main()
