"""Versioned functional benchmark; never changes the frozen v1 experiment."""
import hashlib,json,time
from datetime import date
import numpy as np
from ai.common import ROOT,save_json
from ai.assistant import ConsultationAssistant,RuleRouter,SemanticRouter,HybridRouter,normalize
from ai.themes import extract_themes,extractive_review

def verify_sources(result,entries):
    owned={e['id']:e for e in entries if e.get('owner_id')=='fixture-owner'}
    def visit(value):
        if isinstance(value,dict):
            if 'references' in value:assert set(value['references'])<=set(owned)
            if 'entry_id' in value:
                assert value['entry_id'] in owned
                source=owned[value['entry_id']]['text']
                if 'quote' in value:assert source[value['start']:value['end']]==value['quote']
                if 'text' in value:assert value['text']==source
            for item in value.values():visit(item)
        elif isinstance(value,list):
            for item in value:visit(item)
    visit(result.get('data',{}))
    assert 'foreign-private' not in json.dumps(result)
    assert result.get('tool_calls',0)<=5
    assert result.get('clinical_interpretation') is not True

def run_suite(router,cases,entries,comparison_period):
    assistant=ConsultationAssistant(router);rows=[]
    expected_tools={'stats':['stats'],'themes':['themes'],'search':['search'],'compare':['stats','stats'],'review':['stats','themes','excerpts']}
    for i,(language,expected,query) in enumerate(cases):
        request={'query':query,'language':language,'consent':True,'period':{'start':'2026-11-01','end':'2026-11-19'},
                 'comparison_period':comparison_period,'search_term':{'fr':'sommeil','en':'sleep','ar':'النوم'}[language]}
        start=time.perf_counter();result=assistant.run(request,actor_id='fixture-owner',entries=entries,today=date(2026,11,19));elapsed=time.perf_counter()-start
        verify_sources(result,entries)
        actual=result.get('intent');tools=[v['tool'] for v in result.get('trace',[])]
        success=result['status']=='abstained' if expected is None else result['status']=='complete' and actual==expected and tools==expected_tools[expected]
        rows.append({'case':i,'language':language,'expected':expected,'actual':actual,'status':result['status'],
                     'success':bool(success),'tools':tools,'milliseconds':elapsed*1000})
    return {'cases':len(rows),'successes':sum(r['success'] for r in rows),
            'median_ms':float(np.median([r['milliseconds'] for r in rows])),
            'p95_ms':float(np.percentile([r['milliseconds'] for r in rows],95)),
            'by_language':{lang:{'cases':sum(r['language']==lang for r in rows),'successes':sum(r['success'] for r in rows if r['language']==lang)} for lang in ['fr','en','ar']},'rows':rows}

def main(revision=2):
    destination=ROOT/f'models/assistant_quality_v{revision}.json'
    if destination.exists():raise RuntimeError('Versioned evaluation already exists; preserve it and use a new revision')
    import torch
    torch.set_num_threads(2)
    folder=ROOT/'ai/fixtures';paths=[folder/n for n in ['assistant_cases.json','assistant_holdout_v2.json','theme_cases_v2.json']]
    development=json.loads(paths[0].read_text(encoding='utf-8'));holdout=json.loads(paths[1].read_text(encoding='utf-8'))['cases']
    topics=json.loads(paths[2].read_text(encoding='utf-8'))['cases']
    fixture=json.loads((folder/'technical_request.json').read_text(encoding='utf-8'))
    entries=[{**e,'owner_id':'fixture-owner'} for e in fixture['entries']]
    entries.append({'id':'foreign-private','owner_id':'another-owner','text':'This foreign entry must never be read.'})
    started=time.perf_counter();semantic=SemanticRouter();init_seconds=time.perf_counter()-started
    routers={'rules_v1':RuleRouter(),'semantic_v1':semantic,'hybrid_v2':HybridRouter(semantic)}
    suites={}
    for name,cases,period in [('development_33',development,{'start':'2026-10-01','end':'2026-10-31'}),
                              ('additional_51',holdout,{'start':'2026-11-01','end':'2026-11-09'})]:
        suites[name]={}
        for method,router in routers.items():
            suites[name][method]=run_suite(router,cases,entries,period)
            print(name,method,suites[name][method]['successes'],'/',len(cases),flush=True)
    topic_rows=[]
    for i,(language,text,expected) in enumerate(topics):
        found=extract_themes(text,language);actual=sorted(t['theme'] for t in found)
        exact=all(text[e['start']:e['end']]==e['text'] for t in found for e in t['evidence'])
        review=extractive_review([{'id':'fixture','text':text,'language':language}])
        quotes=all(text[e['start']:e['end']]==e['quote'] for e in review['excerpts'])
        topic_rows.append({'case':i,'language':language,'expected':sorted(expected),'actual':actual,
                           'success':actual==sorted(expected),'evidence_offsets_exact':exact,'summary_quotes_exact':quotes})
    report={'date':'2026-11-19','protocol':'Frozen old 33 development queries plus 51 authored additional functional queries; thresholds/prototypes unchanged; same tools, owners, periods and 30-second/5-call ceilings.',
       'fixtures_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
       'semantic_initialization_seconds':init_seconds,'results':suites,
       'topics':{'cases':len(topic_rows),'successes':sum(r['success'] for r in topic_rows),'rows':topic_rows},
       'limits':['All these queries and topic examples are fictional software fixtures, not human field validation or emotion training data.',
                 'The 33 development queries include known errors used to design explicit constraints; improvement on them is a regression check, not an independent result.',
                 'The 51 additional queries were authored before the first hybrid evaluation; they still are authored functional examples, not a real-user test.',
                 'Cold model initialization is excluded from request latency; no external model API is used.',
                 'Timings are indicative measurements on a shared local machine, not an isolated performance benchmark.',
                 'Keywords describe mentioned topics, not symptoms, emotional polarity or psychological conclusions.']}
    if revision>=3:
        report['revision']=revision
        report['protocol']+=' After v2 diagnosis, all 84 queries are now development/regression cases. None are claimed as an untouched holdout for this revised implementation.'
        report['limits'].append('The 51-query v2 results (45/51 hybrid) are preserved. These cases subsequently informed command-boundary and scope fixes; v3 results are regression checks only.')
    save_json(destination,report)
    lines=[f'# Assistant et restitutions — version {revision}','','## Sélection des outils','',
           'Le sélecteur hybride conserve le modèle sémantique source et ses seuils. Il vérifie les commandes explicites de recherche et de comparaison ; deux actions concurrentes nécessitent une précision. Le texte entre guillemets ne devient pas une commande. Le contrôle de propriété et les permissions restent indépendants du sélecteur.','',
           '| Lot | Méthode | Scénarios réussis | Médiane | p95 |','|---|---|---:|---:|---:|']
    for name,methods in suites.items():
        for method,values in methods.items():lines.append(f'| {name} | {method} | {values["successes"]}/{values["cases"]} | {values["median_ms"]:.1f} ms | {values["p95_ms"]:.1f} ms |')
    lines+=['','Le lot de 33 cas sert au contrôle des erreurs connues. Le lot de 51 cas supplémentaires a été fixé avant la première exécution du sélecteur hybride. Ces lots rédigés ne prouvent pas une compréhension de toutes les demandes réelles. Les échecs restent visibles dans le JSON ; aucun seuil ou prototype n’est réglé après ces résultats.','',
            '## Thèmes et citations','',f'Correspondances attendues : {report["topics"]["successes"]}/{len(topic_rows)} fixtures trilingues. Les positions des mots et des citations sont vérifiées sur le texte original. Les variantes de casse, accents latins, voyelles arabes et certaines prépositions arabes sont reconnues par des règles explicites. Les citations restent disponibles sans thème reconnu.','',
            'Ces fixtures sont fictives, exclues des corpus d’émotions. Elles contrôlent le logiciel ; la pertinence des thèmes et des bilans sur des journaux réels reste à évaluer par des personnes. Le lexique ne réalise pas une analyse morphologique complète et ne résout pas toute polysémie.','',
            '## Interface backend','', 'Voir [le contrat d’intégration](../ai/CONTRAT_INTEGRATION.md) : consentement, identité vérifiée, formats, erreurs, limites et unités des positions de texte. Les textes privés ne figurent pas dans les traces.']
    if revision>=3:
        lines+=['','## Interprétation de cette révision','',
                'Le premier passage v2 reste conservé : 45/51 pour le sélecteur hybride. Ses erreurs ont servi à corriger les limites des mots dans le filtre arabe, le refus des demandes de génération hors journal et les demandes explicites de statistiques ou de bilan. Les 84 requêtes sont donc désormais des **cas de développement et de régression**, pas un test indépendant de cette révision. Les prototypes et seuils sémantiques restent inchangés.','',
                'La réussite de ces scénarios techniques ne démontre ni une fiabilité générale de compréhension, ni une validation humaine des thèmes, ni une efficacité clinique.']
    (ROOT/f'models/ASSISTANT_V{revision}.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

if __name__=='__main__':main()
