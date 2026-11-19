a# Module IA du PFA

Groupe : Ismail Haddaoui, Ayman Zerhoun, Mehdi Chmiti — 5IADO G3.

Ce module est indépendant de l'application. Il permet de terminer et vérifier l'IA avant le développement Flutter/FastAPI, selon le choix du groupe.

## Version 2 : amélioration du français

La release `data/release/v2` ajoute le corpus natif français EmoTextToKids à annotations humaines. Elle contient 84 022 textes principaux de train, 12 057 de validation et 24 315 de test combiné. Les 9 881 avis à labels automatiques restent uniquement en train, poids 0,25 : total entraîné 93 903. Les partitions v1 et les modèles v1 sont conservés.

Le nouveau test français contient 5 504 phrases qui n'ont pas servi aux entraînements supervisés du projet. Les 18 811 anciens exemples servent seulement à une comparaison de régression, car ils ont déjà été consultés pendant l'analyse des erreurs. Les résultats indépendants et ceux de régression sont séparés dans `models/FRANCAIS_V2.md` après évaluation.

L'objectif v2 utilise une BCE masquée pour les annotations binaires et une CE entre quatre émotions pour les annotations dominantes, sans inventer de négatifs binaires sur ces dernières. Le meilleur checkpoint est choisi sur la moyenne des pertes de validation FR/EN/AR. Les seuils par langue exigent 30 positifs et 30 négatifs humains de validation par label ; les autres sorties restent provisoires. Le dégoût français n'en a que six et reste exclu de l'affichage validé. La surprise française dispose désormais de 100 positifs de validation.

Dans une copie propre, après préparation de la release v2 :

```powershell
.\.venv-ai\Scripts\python.exe -m data.validate_french_v2
.\.venv-ai\Scripts\python.exe -m ai.train_v2 --kind baseline
.\.venv-ai\Scripts\python.exe -m ai.train_v2 --kind transformer --epochs 2 --batch-size 64
.\.venv-ai\Scripts\python.exe -m ai.select_v2
.\.venv-ai\Scripts\python.exe -m ai.evaluate_v2
.\.venv-ai\Scripts\python.exe -m ai.runtime_guard
```

Les commandes refusent d'écraser une release, un modèle entraîné, une sélection ou une évaluation déjà figés. Pour inspecter l'état actuel, lire `models/status.json`, les fichiers `training_complete.json` et les rapports ; ne pas relancer un entraînement dans un dossier complété.

`python -m ai.cli` choisit par défaut `recommended` : les choix de validation enregistrés avant le nouveau test sont conservés dans `v2_selection.json`. Un fichier opérationnel distinct, `runtime_selection.json`, conserve ensuite l'ancien modèle lorsqu'un candidat régresse sur l'ancien test déjà connu. Ce contrôle postérieur est signalé comme tel ; la sélection expérimentale et le modèle français du nouveau test ne sont pas réécrits. Sans sélection v2, le CLI utilise le transformer v1. Les modèles sont chargés au besoin et seul leur état est conservé ; aucun journal n'est mémorisé. On peut sélectionner explicitement `baseline`, `transformer`, `baseline_v2` ou `transformer_v2`.

```powershell
.\.venv-ai\Scripts\python.exe -m ai.cli --model recommended --input ai/fixtures/technical_request.json --output output/ai-demo/recommended.json --plot output/ai-demo/trends-v2.png
```

Cette source supplémentaire est surtout journalistique, encyclopédique et littéraire, destinée aux enfants. Elle améliore la couverture des annotations sans constituer une validation prospective sur des journaux personnels. Voir les conditions et limites dans `data/release/v2/LISEZ_MOI.md`.

## Version 1 conservée : données et entraînement

Environnement vérifié : Python 3.12, PyTorch CUDA 12.8 et dépendances épinglées dans `ai/requirements-ai.lock.txt`. Pour le recréer sur Windows avec un GPU NVIDIA compatible :

```powershell
python -m venv .venv-ai
.\.venv-ai\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-ai\Scripts\python.exe -m pip install -r ai/requirements-ai.lock.txt
.\.venv-ai\Scripts\python.exe -m ai.cache_encoder
```

La release `data/release/v1` contient des textes réels, de provenance documentée. Le run v1 utilise 64 846 exemples principaux et 9 881 avis français réels à **annotations automatiques** : ces derniers ont un poids réduit à 0,25. Les 347 147 exemples anglais à labels faibles restent désactivés. Aucune traduction ou génération de texte ne complète artificiellement les langues.

Validation : 9 306 exemples. Test : 18 811 exemples. Labels inconnus = -1, exclus de la perte et des métriques. Les textes à émotion dominante n'imposent pas de négatifs sur les autres émotions.

La baseline apprend des TF-IDF de mots/caractères et six régressions logistiques avec scikit-learn. Le transformer ajuste les couches de MiniLM et une tête à six sorties, en conservant sa grande matrice de vocabulaire multilingue fixe pour réduire le coût sur le GPU de 6 Go. Les poids de langue atténuent le déséquilibre ; les deux modèles ont les mêmes textes mais des coûts de calcul différents. Le meilleur checkpoint utilise la perte de validation ; les seuils utilisent également la validation. Aucun réglage ne doit s'appuyer sur les résultats du test.

En PowerShell, depuis la racine :

```powershell
.\.venv-ai\Scripts\python.exe -m ai.train_baseline --include-french-weak
.\.venv-ai\Scripts\python.exe -m ai.train_transformer --include-french-weak --epochs 2 --batch-size 64 --gradient-accumulation 1 --freeze-word-embeddings
.\.venv-ai\Scripts\python.exe -m ai.compare_models
.\.venv-ai\Scripts\python.exe -m ai.verify_artifacts
.\.venv-ai\Scripts\python.exe -m pytest ai data/test_training_dataset.py -q
```

La commande d'entraînement transformer exige CUDA et le modèle source en cache, révision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`. Les modèles sauvegardés permettent ensuite l'inférence sans réseau. Les fichiers `joblib` doivent provenir exclusivement de cet entraînement local de confiance.

## Outils disponibles

- Classification locale FR/EN/AR, darija expérimentale pour la classification seule ; scores et abstention explicites.
- Thèmes par règles spaCy : sommeil, études, travail, famille, relations, santé, finances, loisirs. Il s'agit de correspondances de mots, sans lemmatisation arabe ni validation scientifique de cette extraction.
- Revue d'une période par citations exactes, avec identifiant et positions dans l'entrée originale ; aucun texte génératif.
- Agrégation hebdomadaire de l'humeur déclarée, des scores IA et de la fréquence, calculés séparément.
- Graphiques matplotlib : auto-évaluation en premier, scores IA distincts, fréquence interprétée uniquement comme usage.
- Orchestrateur déterministe, borné à 100 entrées : `analyze_entry` ou `review_period`. Il ne constitue pas un agent autonome ni un LLM. Sa trace contient les outils, identifiants et états, jamais le journal brut.

Un composant distinct, `ai/assistant.py`, consulte l'historique : statistiques d'humeur, thèmes, recherche textuelle, comparaison de deux périodes et bilan avec citations. Il propose une chaîne de règles, un sélecteur sémantique et un sélecteur hybride qui contrôle les demandes explicites de recherche et de comparaison. Les réponses utilisent des gabarits FR/EN/AR alimentés exclusivement par les résultats des outils, sans LLM génératif. Le CLI utilise `--router hybrid` par défaut ; `rules` et `semantic` restent disponibles pour comparaison.

L'expérience historique est conservée dans `models/assistant_evaluation.json`. Le premier benchmark hybride est conservé dans `models/assistant_quality_v2.json` : 33 demandes connues et 51 demandes supplémentaires, avec 30 fixtures de thèmes. Les erreurs de ce passage ont ensuite servi à corriger les limites des mots arabes, les demandes hors périmètre et les commandes explicites ; les 84 requêtes sont désormais des cas de développement/régression. Le rapport courant est [la révision 3](../models/ASSISTANT_V3.md). Ces exemples fictifs contrôlent le logiciel et ne constituent pas une évaluation sur de vrais utilisateurs. Voir aussi [le contrat pour Ayman](CONTRAT_INTEGRATION.md).

Les rapports existants ne sont pas écrasés. Le programme `python -m ai.evaluate_assistant_v3` refuse de remplacer un résultat déjà enregistré. Pour rejouer dans une nouvelle révision, avec le modèle source en cache :

```powershell
.\.venv-ai\Scripts\python.exe -c "from ai.evaluate_assistant_v2 import main; main(revision=4)"
```

Chaque requête autorise au plus cinq appels en lecture seule, avec une échéance coopérative de 30 secondes vérifiée avant/après les opérations et dans les boucles. Le chargement initial est mesuré séparément. Une période ambiguë, une recherche sans mot-clé explicite ou une sélection incertaine demande une précision ou provoque une abstention. Les suppressions, modifications et demandes de diagnostic sont refusées. L'identité doit provenir de la future couche d'authentification : le module teste le filtrage par propriétaire, mais ne fournit pas encore cette authentification.

Interface de consultation indépendante :

```powershell
.\.venv-ai\Scripts\python.exe -m ai.assistant_cli --router hybrid --request private/question.json --history private/history.json --actor-id IDENTITE_FOURNIE_PAR_LE_SERVEUR --output private/answer.json
```

L'historique est une liste d'entrées du même format, avec `owner_id` obligatoire pour chaque entrée accessible. La question contient `query`, `language`, `consent: true`, et peut préciser `period` / `comparison_period` (`start`, `end`, ISO) ainsi que `search_term`. Le propriétaire demandé ne peut pas remplacer l'identité de l'appelant. Les phrases et identifiants retournés sont privés et ne doivent pas être publiés.

## Interface locale

Créer un JSON privé, hors du dépôt (`private/` est ignoré), avec `action`, `consent: true` et `entries`. Chaque entrée exige `id` unique, `language` (`fr`, `en`, `ar`), `date` ISO, `text` ; `self_rating` est facultatif, entre 1 et 5 comme dans la fiche de cadrage. Le champ de consentement est une condition de l'interface technique : l'application devra encore présenter un vrai parcours de consentement et gérer les droits de l'utilisateur.

```powershell
.\.venv-ai\Scripts\python.exe -m ai.cli --model transformer --input private/request.json --output private/result.json --plot private/trends.png
```

`--plot` exige l'action `review_period`. Les résultats peuvent contenir des citations privées : l'appelant choisit explicitement leur fichier de sortie et doit les protéger. Aucun journal n'est envoyé à un service externe, aucun historique utilisateur n'est conservé par ce module.

Un scénario technique reproductible est fourni dans `ai/fixtures/technical_request.json`. Ses trois entrées fictives servent uniquement à tester le logiciel, sont exclues des corpus et ne prouvent aucune qualité du modèle :

```powershell
.\.venv-ai\Scripts\python.exe -m ai.cli --model baseline --input ai/fixtures/technical_request.json --output output/ai-demo/baseline.json --plot output/ai-demo/trends.png
```

## Limites à conserver dans l'application et le rapport

Les six cibles sont joie, tristesse, colère, peur, surprise et dégoût. Elles ne sont pas des diagnostics de dépression, stress ou anxiété. Les scores ne sont pas des probabilités de maladie ni des confiances calibrées. L'absence de label au-dessus du seuil produit une abstention ; elle ne prouve pas la neutralité.

Dans la version 1, le test humain français ne contient pas de positifs surprise/dégoût strict : ces sorties ne sont pas proposées comme émotions validées à l'utilisateur français. Sa validation française ne contient que des annotations dominantes positives : elle permet l'exactitude à quatre classes, mais **aucun F1 binaire ni réglage de seuils propre au français**. Le multi-label français v1 porte donc le statut `experimental_estimate` ; ses seuils globaux proviennent des autres données de validation. Le transformer v1 obtient un F1 français observé inférieur à la baseline ; il n'est pas déclaré prêt pour un usage terrain multi-label français. La version 2 apporte une validation humaine binaire française, avec le dégoût encore provisoire. La surprise arabe n'a que 13 positifs dans l'ancien test. La darija est expérimentale et séparée. L'exactitude des tâches à émotion dominante est rapportée séparément du F1 multi-label. Des labels partiels ne permettent pas de mesurer le rappel complet de toutes les émotions d'un texte.

Le transformer ne lit que les **128 premiers tokens** : le début d'une longue entrée peut ne pas représenter la fin. Le champ `context_truncated` et le statut `partial_context` signalent cette limite lorsqu'une émotion est retournée sur un texte trop long. Aucun détecteur de crise, questionnaire clinique, traitement ou efficacité terrain n'est validé par ces corpus. Le modèle n'utilise ni géolocalisation, ni voix, ni frappes clavier. La fréquence des entrées ne permet aucune conclusion clinique.

L'inférence locale désigne ici la machine qui exécute Python ; ce travail ne démontre pas encore l'exécution du transformer directement dans un téléphone Flutter. L'application, son stockage chiffré, les droits d'accès, la synchronisation et le déploiement restent une phase ultérieure. Ces fonctions ne sont pas démontrées par le module IA seul. La publication des corpus et des modèles doit respecter les licences et conditions documentées dans `data/release/v1/SOURCES.json` ; l'entraînement local de recherche n'autorise pas une redistribution globale des textes.
