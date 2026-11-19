"""Reproducible comparison of saved runs; selection uses validation only."""
import json
import numpy as np
from ai.common import ROOT,LABELS,save_json

def main():
    folders={k:ROOT/'models'/(k+'_v1') for k in ['baseline','transformer']}
    reports={k:{s:json.loads((p/(s+'_metrics.json')).read_text(encoding='utf-8')) for s in ['validation','test']} for k,p in folders.items()}
    configs={k:json.loads((p/'config.json').read_text(encoding='utf-8')) for k,p in folders.items()}
    if configs['baseline']['dataset_identity']!=configs['transformer']['dataset_identity']:raise RuntimeError('Dataset fingerprints differ')
    predictions={k:np.load(p/'test_predictions.npz',allow_pickle=False) for k,p in folders.items()}
    if not np.array_equal(predictions['baseline']['record_ids'],predictions['transformer']['record_ids']):raise RuntimeError('Test record order differs')
    # FR validation contains dominant positives only: binary F1 is not evaluable.
    # Do not average missing F1s, or silently substitute accuracy for F1.
    selection={k:{'en_observed_macro_f1':r['validation']['by_language']['en']['binary_observed']['macro_f1_supported'],
                  'ar_observed_macro_f1':r['validation']['by_language']['ar']['binary_observed']['macro_f1_supported'],
                  'fr_dominant_four_accuracy':r['validation']['by_language']['fr']['dominant_four']['accuracy']} for k,r in reports.items()}
    dominators=[k for k in selection if all(selection[k][metric]>=selection[other][metric] for other in selection if other!=k for metric in selection[k])
                and any(selection[k][metric]>selection[other][metric] for other in selection if other!=k for metric in selection[k])]
    choice=dominators[0] if len(dominators)==1 else 'no_single_dominating_model'
    save_json(ROOT/'models/comparison.json',{'protocol':'same texts/splits/masks; different compute budgets recorded, not an agent vs chain experiment',
      'validation_available_task_metrics':selection,'recommended_by_validation_pareto_dominance_only':choice,
      'test_by_language':{k:r['test']['by_language'] for k,r in reports.items()},
      'limits':['French binary validation F1 is not evaluable: validation has dominant positive-only records. No FR-specific binary threshold calibration.','French test binary metrics cover four emotions, not six.','Arabic surprise has only 13 positive test examples.','Partial-label evaluation is not full emotion recall.','No prospective or clinical validation.'],
      'elapsed_seconds':{k:r['test']['total_training_evaluation_seconds'] for k,r in reports.items()}})
    lines=['# Comparaison des modèles — 19 novembre 2026','',
      'Même jeu de données, mêmes partitions, mêmes annotations observées. Les seuils sont réglés sur la validation. Les durées de calcul diffèrent : cette expérience compare deux classifieurs, pas un agent à une chaîne à budget égal.','',
      '| Langue | Émotions évaluables | Baseline F1 macro | Transformer F1 macro |','|---|---:|---:|---:|']
    for lang in ['fr','en','ar','ary']:
        b=reports['baseline']['test']['by_language'][lang]['binary_observed'];t=reports['transformer']['test']['by_language'][lang]['binary_observed']
        lines.append(f'| {lang} | {b["supported_label_count"]} | {b["macro_f1_supported"]:.3f} | {t["macro_f1_supported"]:.3f} |')
    lines+=['','F1 sur les annotations binaires observées ; labels inconnus et tâches dominantes exclus. Le français contient des données cliniques entièrement réservées au test : ce changement de domaine est conservé.','',
      '| Émotion dominante FR (4 classes) | Baseline | Transformer |','|---|---:|---:|',
      f'| Exactitude, évaluation séparée | {reports["baseline"]["test"]["by_language"]["fr"]["dominant_four"]["accuracy"]:.3f} | {reports["transformer"]["test"]["by_language"]["fr"]["dominant_four"]["accuracy"]:.3f} |','',
      f'Modèle dominant sur les trois tâches disponibles en **validation** : **{choice}**. Critère : F1 observé EN et AR, exactitude dominante à quatre classes FR ; chaque mesure doit être au moins aussi bonne, une strictement meilleure. Ces métriques différentes ne sont pas moyennées. Le test ne décide pas ce choix.','',
      '**Le multi-label français reste expérimental** : sa validation ne fournit pas de vrais négatifs par émotion et ne permet pas de régler des seuils français. Sur le test binaire français observé, le transformer est moins bon que la baseline, malgré une meilleure exactitude dominante. Le choix ci-dessus ne valide pas le multi-label français pour le terrain.','',
      'Limites : surprise et dégoût français sans positifs humains de test ; surprise arabe limitée à 13 positifs ; darija expérimentale ; aucun diagnostic ni efficacité terrain démontrée.','',
      'Les rapports JSON détaillent supports, métriques par émotion/source/langue, seuils, durées et limites. Les sorties automatiques françaises ne sont utilisées que pour entraîner, avec poids 0,25.']
    for lang in ['fr','en','ar']:
        lines+=['',f'## Détail des émotions — {lang}','','| Émotion | Positifs test | Négatifs test | F1 baseline | F1 transformer |','|---|---:|---:|---:|---:|']
        for label in LABELS:
            b=reports['baseline']['test']['by_language'][lang]['binary_observed']['labels'][label]
            t=reports['transformer']['test']['by_language'][lang]['binary_observed']['labels'][label]
            def fmt(value):return 'non évaluable' if value is None else f'{value:.3f}'
            lines.append(f'| {label} | {b["positive_support"]} | {b["negative_support"]} | {fmt(b["f1"])} | {fmt(t["f1"])} |')
    assistant_path=ROOT/'models/assistant_evaluation.json'
    if assistant_path.exists():
        assistant=json.loads(assistant_path.read_text(encoding='utf-8'))
        lines+=['','## Consultation de l’historique','',
          'Comparaison distincte sur 33 scénarios techniques rédigés, sans vrais utilisateurs et sans LLM génératif. Même matériel, mêmes outils et limites : 5 appels, échéance coopérative de 30 secondes. Le chargement initial est séparé.','',
          '| Méthode | Cas réussis | Latence médiane | Latence p95 |','|---|---:|---:|---:|']
        for name,row in assistant['results'].items():
            lines.append(f'| {name} | {row["successes"]}/{row["cases"]} | {row["latency_median_ms"]:.1f} ms | {row["latency_p95_ms"]:.1f} ms |')
        lines+=['','Deux erreurs du sélecteur sémantique restent dans ces scénarios anglais : une recherche prise pour une demande de thèmes, et une comparaison prise pour des statistiques simples. Les résultats ne garantissent pas la compréhension de toute demande.','',
          'Les requêtes sont rédigées pour le test du logiciel ; elles ne font pas partie du dataset réel d’émotions. Aucune requête de ce benchmark n’a servi à régler les seuils du sélecteur. Les mesures CPU ont été effectuées pendant l’entraînement GPU et ne constituent pas un benchmark de serveur isolé.']
    (ROOT/'models/COMPARAISON.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'recommended_by_validation_only':choice,'validation_scores':selection}))

if __name__=='__main__':main()
