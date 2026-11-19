# Comparaison des modèles — 19 novembre 2026

Même jeu de données, mêmes partitions, mêmes annotations observées. Les seuils sont réglés sur la validation. Les durées de calcul diffèrent : cette expérience compare deux classifieurs, pas un agent à une chaîne à budget égal.

| Langue | Émotions évaluables | Baseline F1 macro | Transformer F1 macro |
|---|---:|---:|---:|
| fr | 4 | 0.365 | 0.318 |
| en | 6 | 0.544 | 0.574 |
| ar | 6 | 0.531 | 0.592 |
| ary | 6 | 0.352 | 0.384 |

F1 sur les annotations binaires observées ; labels inconnus et tâches dominantes exclus. Le français contient des données cliniques entièrement réservées au test : ce changement de domaine est conservé.

| Émotion dominante FR (4 classes) | Baseline | Transformer |
|---|---:|---:|
| Exactitude, évaluation séparée | 0.542 | 0.614 |

Modèle dominant sur les trois tâches disponibles en **validation** : **transformer**. Critère : F1 observé EN et AR, exactitude dominante à quatre classes FR ; chaque mesure doit être au moins aussi bonne, une strictement meilleure. Ces métriques différentes ne sont pas moyennées. Le test ne décide pas ce choix.

**Le multi-label français reste expérimental** : sa validation ne fournit pas de vrais négatifs par émotion et ne permet pas de régler des seuils français. Sur le test binaire français observé, le transformer est moins bon que la baseline, malgré une meilleure exactitude dominante. Le choix ci-dessus ne valide pas le multi-label français pour le terrain.

Limites : surprise et dégoût français sans positifs humains de test ; surprise arabe limitée à 13 positifs ; darija expérimentale ; aucun diagnostic ni efficacité terrain démontrée.

Les rapports JSON détaillent supports, métriques par émotion/source/langue, seuils, durées et limites. Les sorties automatiques françaises ne sont utilisées que pour entraîner, avec poids 0,25.

## Détail des émotions — fr

| Émotion | Positifs test | Négatifs test | F1 baseline | F1 transformer |
|---|---:|---:|---:|---:|
| joy | 1196 | 3391 | 0.429 | 0.416 |
| sadness | 840 | 3391 | 0.370 | 0.335 |
| anger | 610 | 3391 | 0.288 | 0.268 |
| fear | 546 | 3391 | 0.371 | 0.252 |
| surprise | 0 | 3391 | non évaluable | non évaluable |
| disgust | 0 | 3391 | non évaluable | non évaluable |

## Détail des émotions — en

| Émotion | Positifs test | Négatifs test | F1 baseline | F1 transformer |
|---|---:|---:|---:|---:|
| joy | 2516 | 5034 | 0.718 | 0.762 |
| sadness | 1531 | 7484 | 0.516 | 0.581 |
| anger | 960 | 6590 | 0.454 | 0.475 |
| fear | 1628 | 5922 | 0.650 | 0.704 |
| surprise | 1397 | 6153 | 0.499 | 0.546 |
| disgust | 104 | 4688 | 0.426 | 0.375 |

## Détail des émotions — ar

| Émotion | Positifs test | Négatifs test | F1 baseline | F1 transformer |
|---|---:|---:|---:|---:|
| joy | 179 | 406 | 0.721 | 0.777 |
| sadness | 374 | 1528 | 0.518 | 0.632 |
| anger | 215 | 370 | 0.665 | 0.686 |
| fear | 94 | 491 | 0.617 | 0.670 |
| surprise | 13 | 572 | 0.250 | 0.273 |
| disgust | 106 | 479 | 0.416 | 0.515 |

## Consultation de l’historique

Comparaison distincte sur 33 scénarios techniques rédigés, sans vrais utilisateurs et sans LLM génératif. Même matériel, mêmes outils et limites : 5 appels, échéance coopérative de 30 secondes. Le chargement initial est séparé.

| Méthode | Cas réussis | Latence médiane | Latence p95 |
|---|---:|---:|---:|
| rules | 29/33 | 0.2 ms | 4.8 ms |
| semantic | 31/33 | 55.8 ms | 69.0 ms |

Deux erreurs du sélecteur sémantique restent dans ces scénarios anglais : une recherche prise pour une demande de thèmes, et une comparaison prise pour des statistiques simples. Les résultats ne garantissent pas la compréhension de toute demande.

Les requêtes sont rédigées pour le test du logiciel ; elles ne font pas partie du dataset réel d’émotions. Aucune requête de ce benchmark n’a servi à régler les seuils du sélecteur. Les mesures CPU ont été effectuées pendant l’entraînement GPU et ne constituent pas un benchmark de serveur isolé.
