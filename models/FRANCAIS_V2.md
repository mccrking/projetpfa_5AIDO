# Amélioration du français — version 2

## Ce qui a changé

Ajout de textes français natifs EmoTextToKids, annotés par six experts. La carte des auteurs annonce CC BY-SA 4.0. Les données téléchargées contiennent 27 911 phrases ; après contrôles, 19 176 sont ajoutées au train, 2 751 à la validation et 5 504 à un test nouveau. Les anciens fichiers v1 restent inchangés.

Source : [carte du corpus](https://huggingface.co/datasets/TextToKids/EmoTextToKids-sentences), [publication WASSA 2024](https://aclanthology.org/2024.wassa-1.14/). Révision : `bd2e2b57cb6a6cf4ae85a274582c9f6c59c2db1c`. Les partitions officielles sont conservées ; les auteurs annoncent une séparation par document. Leurs identifiants documentaires ne sont pas diffusés.

L’objectif du transformer distingue la présence multi-étiquette (BCE masquée) de l’émotion dominante (classement par CE entre quatre émotions). Les autres émotions d’une annotation dominante ne deviennent jamais des négatifs binaires. Les six sorties sont partagées. Les seuils sont réglés par langue uniquement avec au moins 30 positifs et 30 négatifs humains de validation ; sinon, le seuil global est provisoire et le label est exclu de l’affichage validé.

## Nouveau test français : même jeu pour les quatre modèles

5 504 phrases jamais utilisées pour entraîner les modèles v1 ou v2. Les modèles v2, les seuils et les choix par langue ont été figés avant de calculer ces résultats. Les métriques portent sur les annotations binaires complètes des six catégories de base dans ce corpus, y compris les classes rares.

| Modèle | Macro-F1, six cibles observées |
|---|---:|
| baseline | 0.065 |
| transformer | 0.058 |
| baseline_v2 | 0.314 |
| transformer_v2 | 0.368 |

Les changements v1 → v2 combinent corpus, objectif et seuils : ce tableau ne permet pas d’isoler la contribution de chacun. La comparaison baseline_v2 / transformer_v2 utilise les mêmes textes et partitions.

| Émotion | Positifs du nouveau test | Négatifs | Baseline v2 F1 | Transformer v2 F1 |
|---|---:|---:|---:|---:|
| joy | 196 | 5308 | 0.353 | 0.391 |
| sadness | 170 | 5334 | 0.280 | 0.432 |
| anger | 184 | 5320 | 0.464 | 0.487 |
| fear | 187 | 5317 | 0.503 | 0.493 |
| surprise | 156 | 5348 | 0.286 | 0.403 |
| disgust | 4 | 5500 | 0.000 | 0.000 |

## Choix effectués sur la validation

| Langue | Modèle retenu |
|---|---|
| fr | transformer_v2 |
| en | transformer |
| ar | transformer_v2 |
| ary | baseline_v2 |

Critère préenregistré transformer v2 (gain FR ≥ 0,02 face à baseline v2 et pertes EN/AR ≤ 0,03 face au transformer v1) : **True**. Ce critère utilise uniquement la validation. Le choix par langue conserve le meilleur F1 observé disponible ; le F1 binaire français de v1 est absent et n’est pas inventé.

## Ancien test : régression descriptive

Ces données ont déjà servi à repérer les erreurs v1. Les résultats suivants ne sont donc pas présentés comme un nouveau test indépendant.

| Modèle | FR F1 observé (GREMO-LING) | EN F1 observé | AR F1 observé | FR exactitude dominante (séparée) |
|---|---:|---:|---:|---:|
| baseline | 0.365 | 0.544 | 0.531 | 0.542 |
| transformer | 0.318 | 0.574 | 0.592 | 0.614 |
| baseline_v2 | 0.449 | 0.542 | 0.523 | 0.648 |
| transformer_v2 | 0.597 | 0.554 | 0.550 | 0.673 |

## Limites conservées

- Le dégoût français ne compte que **6 positifs de validation** : son score est provisoire et il reste exclu des émotions affichées comme soutenues par la validation locale. La surprise française dispose maintenant de 100 positifs de validation.
- La surprise arabe reste rare ; la darija reste expérimentale.
- Les nouveaux textes sont surtout journalistiques, encyclopédiques ou littéraires destinés aux enfants. Ce test ne démontre pas une efficacité dans des journaux personnels réels.
- Le modèle traite les 128 premiers tokens et signale les entrées tronquées.
- Aucun diagnostic ni questionnaire clinique n’est validé. Aucune garantie de fiabilité à 100 %.
- La détection des quasi-doublons est approximative ; les limites sont enregistrées dans le manifeste.

Les rapports JSON et les prédictions gelées sont dans `models/french_v2_evaluation/`. Le protocole fixé avant entraînement est `models/v2_protocol.json` ; les choix et empreintes figés sont dans `models/v2_selection.json`.

## Exécution après contrôle des régressions

La sélection expérimentale ci-dessus reste figée. Une décision opérationnelle distincte conserve le modèle précédent lorsqu’un candidat régresse sur les anciens cas déjà connus. Ce contrôle est effectué après évaluation et ne constitue pas une validation indépendante de ces langues. Le modèle français choisi avant le nouveau test reste inchangé.

| Langue | Modèle utilisé par `recommended` |
|---|---|
| fr | transformer_v2 |
| en | transformer |
| ar | transformer |
| ary | transformer |

Régression ar : candidat 0.550, précédent 0.592 sur les mêmes anciens cas ; version précédente conservée.

Régression ary : candidat 0.359, précédent 0.384 sur les mêmes anciens cas ; version précédente conservée.

Détails et motifs : `models/runtime_selection.json`.
