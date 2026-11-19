# Assistant et restitutions — version 3

## Sélection des outils

Le sélecteur hybride conserve le modèle sémantique source et ses seuils. Il vérifie les commandes explicites de recherche et de comparaison ; deux actions concurrentes nécessitent une précision. Le texte entre guillemets ne devient pas une commande. Le contrôle de propriété et les permissions restent indépendants du sélecteur.

| Lot | Méthode | Scénarios réussis | Médiane | p95 |
|---|---|---:|---:|---:|
| development_33 | rules_v1 | 29/33 | 0.3 ms | 11.5 ms |
| development_33 | semantic_v1 | 31/33 | 108.5 ms | 364.7 ms |
| development_33 | hybrid_v2 | 33/33 | 105.7 ms | 254.6 ms |
| additional_51 | rules_v1 | 32/51 | 0.1 ms | 4.7 ms |
| additional_51 | semantic_v1 | 38/51 | 95.6 ms | 213.5 ms |
| additional_51 | hybrid_v2 | 51/51 | 89.3 ms | 128.0 ms |

Le lot de 33 cas sert au contrôle des erreurs connues. Le lot de 51 cas supplémentaires a été fixé avant la première exécution du sélecteur hybride. Ces lots rédigés ne prouvent pas une compréhension de toutes les demandes réelles. Les échecs restent visibles dans le JSON ; aucun seuil ou prototype n’est réglé après ces résultats.

## Thèmes et citations

Correspondances attendues : 30/30 fixtures trilingues. Les positions des mots et des citations sont vérifiées sur le texte original. Les variantes de casse, accents latins, voyelles arabes et certaines prépositions arabes sont reconnues par des règles explicites. Les citations restent disponibles sans thème reconnu.

Ces fixtures sont fictives, exclues des corpus d’émotions. Elles contrôlent le logiciel ; la pertinence des thèmes et des bilans sur des journaux réels reste à évaluer par des personnes. Le lexique ne réalise pas une analyse morphologique complète et ne résout pas toute polysémie.

## Interface backend

Voir [le contrat d’intégration](../ai/CONTRAT_INTEGRATION.md) : consentement, identité vérifiée, formats, erreurs, limites et unités des positions de texte. Les textes privés ne figurent pas dans les traces.

## Interprétation de cette révision

Le premier passage v2 reste conservé : 45/51 pour le sélecteur hybride. Ses erreurs ont servi à corriger les limites des mots dans le filtre arabe, le refus des demandes de génération hors journal et les demandes explicites de statistiques ou de bilan. Les 84 requêtes sont donc désormais des **cas de développement et de régression**, pas un test indépendant de cette révision. Les prototypes et seuils sémantiques restent inchangés.

La réussite de ces scénarios techniques ne démontre ni une fiabilité générale de compréhension, ni une validation humaine des thèmes, ni une efficacité clinique.
