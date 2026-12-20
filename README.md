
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

HTTP est limité aux adresses locales en mode debug. Les versions release exigent HTTPS. L’APK de soutenance utilise la signature debug. Les dépendances Dart résolues sont conservées dans `mobile/pubspec.lock`.

Une première connexion au compte demande le réseau. Les entrées restent ensuite accessibles hors connexion. Une analyse unitaire ne nécessite pas de sauvegarde serveur ; les bilans et consultations de l'historique nécessitent la synchronisation et le consentement à l'analyse.

## Version en ligne pour la soutenance

L’API FastAPI sur Vercel utilise PostgreSQL hébergé chez Neon. Le modèle d’émotions en ligne est le TF-IDF V2. Le bilan extrait les thèmes et les passages du journal et l’assistant sélectionne ses outils par règles.

Depuis `mobile/`, compiler l’APK Android qui utilise cette API HTTPS :

```powershell
flutter pub get
flutter build apk --debug --build-name=1.0.1 --build-number=2 --dart-define=API_BASE_URL=https://ressenti-api.vercel.app
```

Dans **Réglages**, l’option **Personnaliser les suggestions** permet d’utiliser les futurs retours sur les analyses. Trois notes distinctes du même thème et de la même langue avec des retours cohérents permettent de proposer un ressenti. Les retours restent sur l’appareil et la personnalisation peut être réinitialisée depuis les réglages.

Pour reconstruire le paquet serveur depuis la racine du dépôt, récupérer les poids V2 auprès de l’équipe et indiquer leur chemin. La commande vérifie leur empreinte avant de copier les fichiers nécessaires.

```powershell
python -m backend.prepare_vercel tmp/vercel-build --weights CHEMIN_DU_MODELE_V2
```

Lier ce répertoire au projet Vercel de l’équipe. Configurer `PFA_DATABASE_URL` avec l’URL Neon et le pilote `postgresql+psycopg`, conserver la valeur existante de `PFA_DATA_KEY`, et définir `PFA_ENABLE_AI=true`. Ces valeurs sont stockées dans Vercel. Depuis le répertoire préparé, `vercel deploy --prod` déploie l’API. [Vérifier l’état du serveur](https://ressenti-api.vercel.app/health).

## Historique Git de la remise

Le dépôt a été initialisé le 19 novembre 2026 au commit [`f60364a`](https://github.com/mccrking/projetpfa_5AIDO/commit/f60364a). Un commit enregistre une modification dans Git. Un push publie les commits sur la branche distante. L’équipe travaillait sur un PC partagé, avec une branche par périmètre.

| Branche | Premier envoi repéré le 19 nov. | Envois du 3 au 7 déc. | Envoi final du 20 déc. |
| --- | --- | --- | --- |
| `mehdi/ia` | [`32fcd8b`](https://github.com/mccrking/projetpfa_5AIDO/commit/32fcd8b) · socle IA et évaluations | `537433e` puis `1fa6737` · V3–V5 et MODMA | `805b623` · dépendances IA allégées |
| `ayman/backend` | [`1608707`](https://github.com/mccrking/projetpfa_5AIDO/commit/1608707) · API authentifiée et synchronisation | `4b8561a` puis `bca0013` · partage et test de conflit | `23ec5e7` · déploiement Vercel et Neon |
| `ismail/mobile` | [`673e356`](https://github.com/mccrking/projetpfa_5AIDO/commit/673e356) · journal Flutter hors ligne | `d983e67` puis `d5a0d1f` · bien-être et refonte | `724aaad` · personnalisation Android |

Les envois ci-dessus sont des jalons relevés dans le journal local des mises à jour de `origin`. Exemple pour le backend, `git push origin ayman/backend` publie la branche locale sur GitHub. Plusieurs commits portent la même identité Git sur le poste partagé. L’historique distingue les branches et les modifications, et le nom enregistré dans un commit ne permet pas d’établir qui s’est authentifié lors du push.

Le 7 décembre, le mobile a servi de point de départ à l’assemblage de validation. [`fbc895b`](https://github.com/mccrking/projetpfa_5AIDO/commit/fbc895b) ajoute l’API, [`a521fc8`](https://github.com/mccrking/projetpfa_5AIDO/commit/a521fc8) ajoute l’IA, puis [`5b80544`](https://github.com/mccrking/projetpfa_5AIDO/commit/5b80544) ajoute la version distante de `main`. Le 20 décembre, la version commune sur GitHub a reçu ce socle puis les trois derniers envois.

La branche `main` contient la version commune de Ressenti. Chaque membre a travaillé sur sa branche. La figure suit les étapes de la remise de haut en bas. Une **fusion** ajoute les changements d'une branche à la version commune. Les sept caractères à côté de chaque étape permettent de retrouver la version dans GitHub.

```mermaid
flowchart TD
    before["main avant la remise · 3d657e3"] --> base["0. Réunir le socle testé dans main · fbe8aa1"]
    tested["Assemblée et testée · 5b80544"] --> base
    base --> iaMerge["1. Intégrer le runtime IA · 709c95f"]
    ia["Mehdi · mehdi/ia · 805b623<br/>Déplacer une dépendance utilisée pour l'entraînement"] --> iaMerge
    iaMerge --> apiMerge["2. Intégrer l'API en ligne · 9268e4e"]
    api["Ayman · ayman/backend · 23ec5e7<br/>Préparer le déploiement Vercel et la connexion à Neon"] --> apiMerge
    apiMerge --> mobileMerge["3. Intégrer la personnalisation Android · 2da0aee"]
    mobile["Ismail · ismail/mobile · 724aaad<br/>Adapter les suggestions selon les retours locaux"] --> mobileMerge
    mobileMerge --> delivery["Remise documentée sur main · 85b5091"]
```

| Branche de travail | Version précédente | Dernière modification intégrée | Fusion dans `main` |
| --- | --- | --- | --- |
| [Mehdi – IA](https://github.com/mccrking/projetpfa_5AIDO/tree/mehdi/ia) | `1fa6737` | [`805b623`](https://github.com/mccrking/projetpfa_5AIDO/commit/805b623) | [`709c95f`](https://github.com/mccrking/projetpfa_5AIDO/commit/709c95f) |
| [Ayman – Backend](https://github.com/mccrking/projetpfa_5AIDO/tree/ayman/backend) | `bca0013` | [`23ec5e7`](https://github.com/mccrking/projetpfa_5AIDO/commit/23ec5e7) | [`9268e4e`](https://github.com/mccrking/projetpfa_5AIDO/commit/9268e4e) |
| [Ismail – Android](https://github.com/mccrking/projetpfa_5AIDO/tree/ismail/mobile) | `d5a0d1f` | [`724aaad`](https://github.com/mccrking/projetpfa_5AIDO/commit/724aaad) | [`2da0aee`](https://github.com/mccrking/projetpfa_5AIDO/commit/2da0aee) |

Par exemple, `9268e4e` réunit `709c95f` (la version commune qui contient déjà l'IA) et `23ec5e7` (la mise à jour de l'API). La commande ci-dessous affiche ces deux parents, puis le titre de la fusion.

```text
git show -s --format="%h %p %s" 9268e4e
```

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

La version expérimentale V3 ajoute à l'entraînement des récits d'événements vécus en anglais de crowd-enVENT (CC BY 4.0). Le corpus est constitué de témoignages suscités par des consignes d'émotion. Le filtre réserve les textes évalués par des lecteurs ainsi que les autres textes des mêmes auteurs. La préparation utilise les fichiers locaux V2 et vérifie leurs empreintes.

```powershell
python -m data.build_crowd_envent_v3
python -m data.build_crowd_envent_v3 --verify
python -m ai.train_v2 --kind transformer --release v3
```

Le dernier appel produit un modèle candidat dans `models/transformer_v3/`. La provenance, la licence et les comptes d'exclusion figurent dans `data/release/v3/`.

### Corpus V4

La V4 ajoute des commentaires arabes annotés manuellement d'ArPanEmo (version 2 de la source, CC BY 4.0).
Les textes proviennent du lot d'entraînement officiel et couvrent les six émotions du projet.
Les jeux de validation et de test de la V3 gardent les mêmes fichiers.

```bash
python -m data.build_arpanemo_v4
python -m data.build_arpanemo_v4 --verify
python -m ai.train_v2 --kind transformer --release v4
```

La provenance et les nombres d'exemples par émotion figurent dans `data/release/v4/`.

### Corpus V5

La V5 ajoute 728 transcriptions manuelles en darija de MDER-MA. Les étiquettes de joie,
tristesse et colère proviennent des extraits audio. Le jeu de validation et le test V4
gardent les mêmes fichiers.

```bash
python -m data.build_mder_ma_v5
python -m data.build_mder_ma_v5 --verify
python -m ai.train_v2 --kind transformer --release v5 --epochs 4
```

La préparation utilise l’export vérifié `output/data/mder-ma-darija.zip`.

### Étude clinique exploratoire chez l’adulte

`python -m ai.study_clinical_depression` compare deux régressions logistiques à partir
de questionnaires QIDS et DASS dans le Transdiagnostic Connectome Project.
Le diagnostic principal documenté sert de référence. Chaque site est évalué avec
un modèle ajusté sur l’autre site.

Le script vérifie les fichiers sources par SHA-256 et écrit uniquement des résultats
agrégés dans `output/clinical/tcp_depression.json`. Cette étude est indépendante
de l’IA du journal et ne fournit aucun résultat clinique aux utilisateurs.

L’expérience sur les entretiens en mandarin utilise MODMA pour entraîner un
modèle de recherche et réserve COAD à l’évaluation externe. Le script
`ai.prepare_clinical_mandarin` vérifie le manifeste des segments et transcrit
les entretiens localement. Ensuite, `python -m ai.study_clinical_mandarin train`
fige le seuil et sauvegarde le modèle. La commande
`python -m ai.study_clinical_mandarin test --help` indique les fichiers
requis pour l’évaluation indépendante. Les corpus d’origine nécessitent un
accès autorisé. Les enregistrements, transcriptions et poids restent locaux.

Les scores d'émotion ne sont pas des probabilités cliniques calibrées. Certaines classes sont masquées lorsque leur validation linguistique est insuffisante. Le contexte transformer est limité aux 128 premiers tokens ; la troncature est signalée. La darija reste expérimentale. Les thèmes reposent sur des règles lexicales et peuvent manquer des nuances. La fréquence des entrées décrit l'usage, pas un état de santé.

## Confidentialité et exploitation

Le contenu des entrées est chiffré dans SQLite et sur le serveur. Les identifiants, comptes et métadonnées de synchronisation restent visibles. Le serveur autorisé déchiffre les textes pour l'analyse : le dispositif n'est pas un chiffrement de bout en bout.

Les mots de passe sont hachés avec Argon2 et seuls les condensats des jetons de session sont stockés. Les journaux techniques n'incluent pas le contenu des entrées. Les sauvegardes automatiques Android sont désactivées. La suppression hors connexion est synchronisée ultérieurement ; la file chiffrée peut conserver des versions nécessaires jusqu'à l'accusé de réception.

Avant un déploiement public, prévoir HTTPS, migrations versionnées, limitation des tentatives de connexion, gestion des clés et sauvegardes/restaurations vérifiées. Les exports externes, sauvegardes et autres appareils ont une politique d'effacement distincte.
