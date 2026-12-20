"""Separate operational fallback on known legacy regressions, never rewrite study selection."""
import json,hashlib
from ai.common import ROOT,save_json

def main():
    selection_path=ROOT/'models/v2_selection.json'
    selection=json.loads(selection_path.read_text(encoding='utf-8'))
    finished=json.loads((ROOT/'models/v2_evaluation_complete.json').read_text(encoding='utf-8'))
    if hashlib.sha256(selection_path.read_bytes()).hexdigest()!=finished['selection_file_sha256']:raise RuntimeError('Frozen study selection changed')
    chosen=dict(selection['selected_by_language']);reasons={};changes={}
    incumbent=json.loads((ROOT/'models/transformer_v1/test_metrics.json').read_text(encoding='utf-8'))
    for language,kind in list(chosen.items()):
        reasons[language]='Frozen validation choice retained; no fresh-test model selection'
        if not kind.endswith('_v2'):continue
        candidate=json.loads((ROOT/'models/french_v2_evaluation'/kind/'legacy_regression_metrics.json').read_text(encoding='utf-8'))
        before=incumbent['by_language'][language]['binary_observed']
        after=candidate['by_language'][language]['binary_observed']
        for label in before['labels']:
            assert (before['labels'][label]['positive_support'],before['labels'][label]['negative_support'])==(after['labels'][label]['positive_support'],after['labels'][label]['negative_support'])
        if after['macro_f1_supported']<before['macro_f1_supported']:
            chosen[language]='transformer'
            reasons[language]='Incumbent v1 retained after known legacy-test regression; post-evaluation operational fallback, not a fresh independent result'
            changes[language]={'validation_choice':kind,'runtime_choice':'transformer','incumbent_legacy_macro_f1':before['macro_f1_supported'],'candidate_legacy_macro_f1':after['macro_f1_supported']}
    result={'selected_by_language':chosen,'basis_by_language':reasons,
       'frozen_study_selection':'models/v2_selection.json','study_selection_unchanged':True,
       'post_evaluation_operational_changes':changes,
       'method':'Conservative operational guard: keep incumbent where the chosen challenger scores lower on the already-known legacy regression cases. This guard is post hoc and is not described as preregistered.',
       'fresh_french_model_choice_unchanged':chosen['fr']==selection['selected_by_language']['fr'],
       'limits':['Legacy-based operational decisions cannot be claimed as independent validation on those legacy cases.','The frozen fresh French evaluation remains the measurement of the originally selected French model.']}
    save_json(ROOT/'models/runtime_selection.json',result)
    status_path=ROOT/'models/status.json';status=json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {}
    status['runtime_selected_by_language']=chosen;status['known_regression_fallbacks']=changes;save_json(status_path,status)
    report_path=ROOT/'models/FRANCAIS_V2.md';report=report_path.read_text(encoding='utf-8') if report_path.exists() else ''
    heading='## Exécution après contrôle des régressions'
    if heading not in report:
        lines=['',heading,'','La sélection expérimentale ci-dessus reste figée. Une décision opérationnelle distincte conserve le modèle précédent lorsqu’un candidat régresse sur les anciens cas déjà connus. Ce contrôle est effectué après évaluation et ne constitue pas une validation indépendante de ces langues. Le modèle français choisi avant le nouveau test reste inchangé.','',
               '| Langue | Modèle utilisé par `recommended` |','|---|---|']
        lines += [f'| {lang} | {kind} |' for lang,kind in chosen.items()]
        for lang,change in changes.items():lines+=['',f'Régression {lang} : candidat {change["candidate_legacy_macro_f1"]:.3f}, précédent {change["incumbent_legacy_macro_f1"]:.3f} sur les mêmes anciens cas ; version précédente conservée.']
        lines+=['','Détails et motifs : `models/runtime_selection.json`.']
        report_path.write_text(report+'\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'runtime_choices':chosen,'regression_fallbacks':changes}),flush=True)

if __name__=='__main__':main()
