
# Ressenti

Application de journal personnel en français, anglais et arabe : saisie hors connexion, auto-évaluation de l'humeur, analyse descriptive des émotions, thèmes récurrents et bilans extractifs. L'interface arabe utilise une disposition de droite à gauche.

Les ressentis déclarés restent distincts des estimations du modèle. L'application ne fournit pas de diagnostic médical.

## Architecture

| Dossier | Rôle |
|---|---|
| `mobile/` | Client Flutter Android/iOS, SQLite et stockage sécurisé des clés |
| `backend/` | API FastAPI, authentification, consentements, journal et synchronisation |
| `ai/` | Classifieurs scikit-learn/transformers, thèmes spaCy, tendances matplotlib et assistant de consultation |
| `data/` | Acquisition, préparation et validation des corpus ; provenance et schémas |
| `models/` | Paramètres, seuils et sélection des modèles |
| `compose.yaml` | Services PostgreSQL et API pour le développement local |

Les composants disponibles dépendent de la branche consultée. Les commandes ci-dessous s'appliquent aux dossiers présents dans celle-ci.

## Fonctionnalités

- Comptes, sessions, profil et consentements indépendants à l'analyse et à la sauvegarde serveur.
- Journal avec titre, texte, date, tags, émotions déclarées, humeur de 1 à 5, stress et énergie facultatifs de 0 à 10.
- Création, modification, suppression et recherche locale ; file de synchronisation persistante avec détection des conflits.
- Analyse d'émotions avec abstention et avertissements sur les limites linguistiques ; bilans fondés sur des extraits du journal.
- Tendances hebdomadaires, consultation en lecture seule, export personnel et suppression du compte.

## Prérequis

- Python 3.12 et un environnement virtuel.
- Docker Desktop pour PostgreSQL et l'API conteneurisée.
- Flutter 3.50.0 / Dart 3.14.0 pour le client ; Java 21 et Android SDK pour Android.
- macOS et Xcode pour compiler iOS.
- Les artefacts entraînés et le cache de l'encodeur pour activer l'IA.

Les corpus, poids volumineux, journaux privés, secrets, exports et rapports de travail restent locaux. Ils ne sont pas installés par le clonage du dépôt. Les fichiers de provenance et de configuration nécessaires aux pipelines sont conservés dans le code source.

## API et PostgreSQL

Depuis la racine d'une branche contenant `backend/` et `compose.yaml` :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
python backend/create_env.py
docker compose up -d --build
```

Le générateur crée un `.env` privé avec un mot de passe PostgreSQL et une clé de chiffrement persistante. Il refuse d'écraser un fichier existant. Conserver cette clé : sa perte rend les textes sauvegardés illisibles.

- API : `http://127.0.0.1:8000`
- Documentation interactive : `http://127.0.0.1:8000/docs`
- Disponibilité : `GET /health`
- PostgreSQL : `127.0.0.1:54329`, base et utilisateur `ressenti` ; mot de passe dans le `.env` local.

L'image légère démarre avec l'IA désactivée. Les routes d'analyse renvoient `503` lorsque les modèles sont indisponibles ; les comptes et le journal restent utilisables.

## Activer les modèles locaux

Utiliser un environnement Python contenant les dépendances de `ai/requirements-ai.lock.txt` et `backend/requirements.txt`. Le verrou IA correspond à un environnement Windows/CUDA ; une installation CPU ou un autre système demande une distribution PyTorch adaptée.

Les transformers nécessitent `best/encoder/`, `best/head.safetensors` et `tokenizer/` dans leurs dossiers de modèle. Les baselines utilisent `model.joblib`. Les seuils et le choix par langue sont définis dans les fichiers de configuration versionnés. Le cache de l'encodeur est préparé par `python -m ai.cache_encoder`.

Avec PostgreSQL démarré et le `.env` local créé :

```powershell
python -m backend.run_local --ai-source CHEMIN_DU_DEPOT_AVEC_LES_POIDS --device cuda --port 8001
```

Utiliser `--device cpu` sans GPU compatible. Attendre `"ai": "ready"` dans `/health` ; le premier chargement peut prendre plusieurs minutes. Le répertoire des poids est une configuration administrateur de confiance. Les textes du journal ne sont pas envoyés à une API IA tierce.

Pour une analyse Python indépendante de l'API :

```powershell
python -m ai.cli --input ai/fixtures/technical_request.json --output private/response.json --plot private/trends.png
```

Cet exemple utilise des textes de test logiciel. Ils ne font pas partie des corpus d'entraînement.

## Client Flutter

Depuis `mobile/` :

```powershell
flutter pub get
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
flutter build apk --debug
```

`10.0.2.2` désigne le PC hôte depuis l'émulateur Android. Pour l'API IA lancée sur le port 8001, remplacer le port dans l'URL. Sur téléphone USB, utiliser `adb reverse tcp:8001 tcp:8001` et compiler avec `API_BASE_URL=http://127.0.0.1:8001`.

HTTP est limité aux adresses locales en mode debug. Les versions release exigent HTTPS. La signature debug sert aux essais ; configurer une signature de distribution avant publication. Les dépendances Dart résolues sont conservées dans `mobile/pubspec.lock`.

Une première connexion au compte demande le réseau. Les entrées restent ensuite accessibles hors connexion. Une analyse unitaire ne nécessite pas de sauvegarde serveur ; les bilans et consultations de l'historique nécessitent la synchronisation et le consentement à l'analyse.

## Tests

```powershell
python -m pytest backend/tests -q
python backend/test_postgres.py
python -m unittest ai.test_training ai.test_journal_tools ai.test_assistant ai.test_assistant_quality ai.test_v2
```

Le lanceur PostgreSQL utilise une base de test isolée, puis la supprime. Les tests IA nécessitent les dépendances Python correspondantes. Depuis `mobile/` :

```powershell
flutter analyze
flutter test
flutter test --dart-define=RUN_LIVE_API=true --dart-define=API_BASE_URL=http://127.0.0.1:8000 test/live_sync_test.dart
```

Le dernier test requiert l'API locale et crée un compte temporaire qu'il supprime ensuite. Il est désactivé dans la suite ordinaire pour éviter un accès réseau implicite. La compilation Android debug a été vérifiée ; les essais sur téléphone réel et la compilation iOS restent à effectuer.

## Données et limites

Les scripts de `data/` préparent les partitions locales. Conserver les fichiers `SOURCES*.json`, les manifestes et les correspondances de labels avec les corpus. Une annotation inconnue vaut `-1` et doit être masquée dans la perte et les métriques ; elle ne représente pas un exemple négatif. Les restrictions de chaque source s'appliquent aux téléchargements et à la redistribution.

Les scores d'émotion ne sont pas des probabilités cliniques calibrées. Certaines classes sont masquées lorsque leur validation linguistique est insuffisante. Le contexte transformer est limité aux 128 premiers tokens ; la troncature est signalée. La darija reste expérimentale. Les thèmes reposent sur des règles lexicales et peuvent manquer des nuances. La fréquence des entrées décrit l'usage, pas un état de santé.

## Confidentialité et exploitation

Le contenu des entrées est chiffré dans SQLite et sur le serveur. Les identifiants, comptes et métadonnées de synchronisation restent visibles. Le serveur autorisé déchiffre les textes pour l'analyse : le dispositif n'est pas un chiffrement de bout en bout.

Les mots de passe sont hachés avec Argon2 et seuls les condensats des jetons de session sont stockés. Les journaux techniques n'incluent pas le contenu des entrées. Les sauvegardes automatiques Android sont désactivées. La suppression hors connexion est synchronisée ultérieurement ; la file chiffrée peut conserver des versions nécessaires jusqu'à l'accusé de réception.

Avant un déploiement public, prévoir HTTPS, migrations versionnées, limitation des tentatives de connexion, gestion des clés et sauvegardes/restaurations vérifiées. Les exports externes, sauvegardes et autres appareils ont une politique d'effacement distincte.
