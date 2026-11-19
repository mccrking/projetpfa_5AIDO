# PFA — Suivi émotionnel personnel

Projet de **5IADO G3**, réalisé par **Ismail Haddaoui, Ayman Zerhoun et Mehdi Chmiti**.

L'objectif est un journal mobile privé, disponible en français, anglais et arabe, avec auto-évaluation, analyse descriptive des émotions et graphiques de tendances. Les ressentis déclarés sont distincts des estimations du modèle. Aucun diagnostic médical n'est fourni.

## Répartition des responsabilités

| Responsable | Périmètre | Branche de travail |
|---|---|---|
| Mehdi Chmiti | Données, modèles, thèmes, bilans et assistant de consultation | `mehdi/ia` |
| Ayman Zerhoun | FastAPI, PostgreSQL, sécurité, synchronisation et Docker | `ayman/backend` |
| Ismail Haddaoui | Flutter, interface trilingue et SQLite local | `ismail/mobile` |

Cette répartition décrit les responsabilités. Les commits et les pull requests indiquent les contributions effectivement réalisées. Le code est préparé avec assistance IA et doit être relu, compris et validé par les membres responsables.

## Livraison actuelle : module IA

Le module Python contient les classifieurs scikit-learn et transformers, les évaluations par langue, les thèmes spaCy, les citations extractives, les tendances matplotlib et un assistant de consultation borné en lecture seule. Le backend assure désormais l'authentification et le contrôle de propriété des entrées qu'il transmet à l'IA.

- [Installation, commandes et limites du module](ai/README.md)
- [Comparaison des premiers modèles](models/COMPARAISON.md)
- [Amélioration du français et nouveau test indépendant](models/FRANCAIS_V2.md)
- [Assistant, thèmes et citations : vérifications actuelles](models/ASSISTANT_V3.md)
- [Contrat Python pour l'intégration backend](ai/CONTRAT_INTEGRATION.md)
- [Provenance et préparation du corpus v2](data/release/v2/LISEZ_MOI.md)

Une première tranche du serveur est disponible dans [backend/README.md](backend/README.md) : comptes, journal chiffré, consentements, synchronisation et intégration IA. Les 12 tests API passent sur SQLite et PostgreSQL Docker. Le [client Flutter](mobile/README.md) couvre maintenant le journal hors connexion chiffré, les trois langues, les consentements et les appels au backend ; six tests locaux et un test de synchronisation contre Docker passent. Cela ne constitue pas encore une application validée sur le terrain.

## Installer et vérifier le code

Python 3.12 est utilisé. Sur Windows avec un GPU NVIDIA compatible :

```powershell
python -m venv .venv-ai
.\.venv-ai\Scripts\python.exe -m pip install torch==2.11.0 --index-url https://download.pytorch.org/whl/cu128
.\.venv-ai\Scripts\python.exe -m pip install -r ai/requirements-ai.lock.txt
.\.venv-ai\Scripts\python.exe -m pytest ai data/test_training_dataset.py -q
```

Les tests unitaires s'exécutent sur CPU et n'exigent pas les corpus ou les poids entraînés. Les démonstrations de classification et de sélection sémantique exigent les modèles correspondants. Le téléchargement du modèle source public est documenté dans `ai/README.md`.

## Fichiers conservés localement

Les corpus, les annotations de testeurs, les poids entraînés, les fichiers de prédictions, les sorties privées, les secrets et l'environnement Python sont exclus de Git. Certaines sources interdisent la redistribution de leurs textes. Les fichiers publiés contiennent le code, les protocoles, les empreintes et des métriques agrégées. Les fixtures techniques sont fictives, clairement identifiées et exclues des données d'entraînement.

Les évaluations sur corpus ne constituent pas une garantie de fiabilité sur des journaux personnels. Le dégoût français et la surprise arabe restent insuffisamment représentés ; la darija est expérimentale.
