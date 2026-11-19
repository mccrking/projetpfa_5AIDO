"""One frozen evaluation: fresh French source plus separate legacy regression."""
from pathlib import Path
import json,hashlib,time,gc
import numpy as np
import torch
from ai.common import ROOT,read_split,evaluate,save_json,LABELS
from ai.inference import EmotionAnalyzer
from ai.threshold_policy import thresholds_for_rows
from ai.select_v2 import artifact_fingerprints,KINDS

def main():
    completed=ROOT/'models/v2_evaluation_complete.json'
    if completed.exists():raise RuntimeError('Frozen evaluation already exists; use its reports instead of tuning against this test')
    selection_path=ROOT/'models/v2_selection.json'
    selection=json.loads(selection_path.read_text(encoding='utf-8'))
    if selection['artifact_sha256']!=artifact_fingerprints():raise RuntimeError('Selected model artifacts changed before evaluation')
    release=ROOT/'data/release/v2';manifest=json.loads((release/'manifest.json').read_text(encoding='utf-8'))
    testpath=release/'test.parquet'
    if hashlib.sha256(testpath.read_bytes()).hexdigest()!=manifest['files']['test.parquet']['sha256']:raise RuntimeError('Test data fingerprint changed')
    test=read_split('test',release=release);fresh_mask=test.source.eq('EmoTextToKids').to_numpy()
    fresh=test[fresh_mask].reset_index(drop=True);legacy=test[~fresh_mask].reset_index(drop=True)
    val=read_split('validation',release=release);reports={};checks={}
    output=ROOT/'models/french_v2_evaluation';output.mkdir(parents=True,exist_ok=True)
    for kind,folder_name in KINDS.items():
        folder=ROOT/'models'/folder_name;out=output/kind;out.mkdir(exist_ok=True)
        analyzer=EmotionAnalyzer(kind);start=time.perf_counter()
        if kind.endswith('_v2'):
            saved=np.load(folder/'validation_probabilities.npy')
            actual=analyzer.probabilities(val.text.iloc[:32].tolist())
            error=float(np.abs(actual-saved[:32]).max())
            if error>2e-3:raise AssertionError(f'{kind} reload differs from frozen validation predictions: {error}')
            checks[kind]={'validation_reload_rows':32,'max_abs_error':error}
            pt=analyzer.probabilities(test.text.tolist())
            pf=pt[fresh_mask];pl=pt[~fresh_mask]
            policy=analyzer.policy
            fresh_report=evaluate(fresh,pf,thresholds_for_rows(fresh,policy))
            legacy_report=evaluate(legacy,pl,thresholds_for_rows(legacy,policy))
            save_json(out/'legacy_regression_metrics.json',legacy_report)
            np.savez_compressed(out/'legacy_regression_predictions.npz',record_ids=legacy.record_id.to_numpy(dtype=str),probabilities=pl.astype(np.float32))
            fr=analyzer.analyze('Une courte entrée technique pour vérifier la sortie.','fr')
            assert 'disgust' not in fr['emotions']
            assert 'surprise' not in fr['unsupported_for_validated_display']
            checks[kind]['rare_french_disgust_hidden']=True
            checks[kind]['french_surprise_local_validation_available']=True
            if kind.startswith('transformer'):assert analyzer.analyze('journal '*200,'fr')['context_truncated']
        else:
            pf=analyzer.probabilities(fresh.text.tolist())
            fresh_report=evaluate(fresh,pf,analyzer.thresholds)
            legacy_report=json.loads((folder/'test_metrics.json').read_text(encoding='utf-8'))
        fresh_report['evaluation_track']='Fresh source, unseen by all four trained candidates; performance accessed after artifact and validation selection freeze.'
        fresh_report['provisional_label_note']='Raw six classifier outputs evaluated, including rare labels excluded from the user-facing validated display. Inspect support counts.'
        fresh_report['inference_and_checks_seconds']=time.perf_counter()-start
        save_json(out/'fresh_french_test_metrics.json',fresh_report)
        np.savez_compressed(out/'fresh_french_test_predictions.npz',record_ids=fresh.record_id.to_numpy(dtype=str),probabilities=pf.astype(np.float32))
        reports[kind]={'fresh':fresh_report,'legacy':legacy_report}
        print(kind,'fresh FR macro-F1',fresh_report['binary_observed_excluding_dominant']['macro_f1_supported'],flush=True)
        del analyzer;gc.collect();torch.cuda.empty_cache()
    save_json(output/'artifact_verification.json',checks)
    write_report(reports,selection,manifest,output)
    summary={'status':'V2_TRAINED_FROZEN_EVALUATED','date':'2026-11-19','fresh_test_rows':len(fresh),
       'legacy_test_rows':len(legacy),'selection_file_sha256':hashlib.sha256(selection_path.read_bytes()).hexdigest(),
       'selected_by_validation':selection['selected_by_language'],
       'fresh_french_macro_f1':{k:r['fresh']['binary_observed_excluding_dominant']['macro_f1_supported'] for k,r in reports.items()},
       'limits':['Rare French disgust remains provisional.','Children-oriented written texts differ from personal diaries.','Legacy test is regression, not newly blind.','No clinical or field-effectiveness guarantee.']}
    save_json(completed,summary)
    save_json(ROOT/'models/status.json',{'date':'2026-11-19','status':'AI_V2_TRAINED_NEW_NATIVE_FRENCH_HUMAN_TEST_EVALUATED','application_started':False,
       'training_rows':93903,'validation_rows':len(val),'fresh_french_test_rows':len(fresh),'legacy_regression_rows':len(legacy),
       'selected_by_validation':selection['selected_by_language'],'artifact_checks':checks,
       'remaining_limits':summary['limits']})
    print(json.dumps(summary),flush=True)

def write_report(reports,selection,manifest,output):
    def f(value):return 'non évaluable' if value is None else f'{value:.3f}'
    lines=['# Amélioration du français — version 2','',
      '## Ce qui a changé','',
      'Ajout de textes français natifs EmoTextToKids, annotés par six experts. La carte des auteurs annonce CC BY-SA 4.0. Les données téléchargées contiennent 27 911 phrases ; après contrôles, 19 176 sont ajoutées au train, 2 751 à la validation et 5 504 à un test nouveau. Les anciens fichiers v1 restent inchangés.','',
      'Source : [carte du corpus](https://huggingface.co/datasets/TextToKids/EmoTextToKids-sentences), [publication WASSA 2024](https://aclanthology.org/2024.wassa-1.14/). Révision : `bd2e2b57cb6a6cf4ae85a274582c9f6c59c2db1c`. Les partitions officielles sont conservées ; les auteurs annoncent une séparation par document. Leurs identifiants documentaires ne sont pas diffusés.','',
      'L’objectif du transformer distingue la présence multi-étiquette (BCE masquée) de l’émotion dominante (classement par CE entre quatre émotions). Les autres émotions d’une annotation dominante ne deviennent jamais des négatifs binaires. Les six sorties sont partagées. Les seuils sont réglés par langue uniquement avec au moins 30 positifs et 30 négatifs humains de validation ; sinon, le seuil global est provisoire et le label est exclu de l’affichage validé.','',
      '## Nouveau test français : même jeu pour les quatre modèles','',
      '5 504 phrases jamais utilisées pour entraîner les modèles v1 ou v2. Les modèles v2, les seuils et les choix par langue ont été figés avant de calculer ces résultats. Les métriques portent sur les annotations binaires complètes des six catégories de base dans ce corpus, y compris les classes rares.','',
      '| Modèle | Macro-F1, six cibles observées |','|---|---:|']
    for kind,r in reports.items():lines.append(f'| {kind} | {f(r["fresh"]["binary_observed_excluding_dominant"]["macro_f1_supported"])} |')
    lines+=['','Les changements v1 → v2 combinent corpus, objectif et seuils : ce tableau ne permet pas d’isoler la contribution de chacun. La comparaison baseline_v2 / transformer_v2 utilise les mêmes textes et partitions.','',
      '| Émotion | Positifs du nouveau test | Négatifs | Baseline v2 F1 | Transformer v2 F1 |','|---|---:|---:|---:|---:|']
    b=reports['baseline_v2']['fresh']['binary_observed_excluding_dominant']['labels'];t=reports['transformer_v2']['fresh']['binary_observed_excluding_dominant']['labels']
    for label in LABELS:lines.append(f'| {label} | {b[label]["positive_support"]} | {b[label]["negative_support"]} | {f(b[label]["f1"])} | {f(t[label]["f1"])} |')
    lines+=['','## Choix effectués sur la validation','',
       '| Langue | Modèle retenu |','|---|---|']
    for lang,kind in selection['selected_by_language'].items():lines.append(f'| {lang} | {kind} |')
    lines+=['',f'Critère préenregistré transformer v2 (gain FR ≥ 0,02 face à baseline v2 et pertes EN/AR ≤ 0,03 face au transformer v1) : **{selection["transformer_v2_preregistered_gate_passed"]}**. Ce critère utilise uniquement la validation. Le choix par langue conserve le meilleur F1 observé disponible ; le F1 binaire français de v1 est absent et n’est pas inventé.','',
      '## Ancien test : régression descriptive','',
      'Ces données ont déjà servi à repérer les erreurs v1. Les résultats suivants ne sont donc pas présentés comme un nouveau test indépendant.','',
      '| Modèle | FR F1 observé (GREMO-LING) | EN F1 observé | AR F1 observé | FR exactitude dominante (séparée) |','|---|---:|---:|---:|---:|']
    for kind,r in reports.items():
        v=r['legacy']['by_language']
        lines.append(f'| {kind} | {f(v["fr"]["binary_observed"]["macro_f1_supported"])} | {f(v["en"]["binary_observed"]["macro_f1_supported"])} | {f(v["ar"]["binary_observed"]["macro_f1_supported"])} | {f(v["fr"]["dominant_four"]["accuracy"])} |')
    lines+=['','## Limites conservées','',
      '- Le dégoût français ne compte que **6 positifs de validation** : son score est provisoire et il reste exclu des émotions affichées comme soutenues par la validation locale. La surprise française dispose maintenant de 100 positifs de validation.','- La surprise arabe reste rare ; la darija reste expérimentale.','- Les nouveaux textes sont surtout journalistiques, encyclopédiques ou littéraires destinés aux enfants. Ce test ne démontre pas une efficacité dans des journaux personnels réels.','- Le modèle traite les 128 premiers tokens et signale les entrées tronquées.','- Aucun diagnostic ni questionnaire clinique n’est validé. Aucune garantie de fiabilité à 100 %.','- La détection des quasi-doublons est approximative ; les limites sont enregistrées dans le manifeste.','',
      'Les rapports JSON et les prédictions gelées sont dans `models/french_v2_evaluation/`. Le protocole fixé avant entraînement est `models/v2_protocol.json` ; les choix et empreintes figés sont dans `models/v2_selection.json`.']
    (ROOT/'models/FRANCAIS_V2.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')

if __name__=='__main__':main()
