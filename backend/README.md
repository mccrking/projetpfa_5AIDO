# Backend Ressenti — première tranche fonctionnelle

Responsabilité de revue et d'intégration : Ayman Zerhoun. Code préparé avec assistance IA sur le PC partagé ; les commits indiquent leur auteur réel. Une branche de responsabilité ne constitue pas une preuve de travail personnel sans revue et validation par l'étudiant concerné.

## Démarrage

Depuis la racine du dépôt, avec Python 3.12 et Docker Desktop :

```powershell
python -m pip install -r backend/requirements-dev.txt
python backend/create_env.py
docker compose up -d --build
```

Le générateur refuse d'écraser un `.env` existant. La clé `PFA_DATA_KEY` doit être conservée dans un emplacement privé : sa perte rend les textes illisibles. Ne pas committer ce fichier. API et documentation : `http://127.0.0.1:8000/docs`. PostgreSQL : port local 54329, base et utilisateur `ressenti`, mot de passe généré dans `.env`. Les ports sont limités à la machine locale. Un téléphone utilise un tunnel de développement ou un déploiement HTTPS adapté.

## Fonctionnalités

- Inscription, connexion, sessions opaques de 12 h, déconnexion, profil FR/EN/AR. Mots de passe Argon2 ; seuls les condensats des jetons sont conservés.
- Consentements indépendants à la synchronisation et à l'analyse, désactivés à l'inscription.
- Journal : création, lecture, modification et suppression avec contrôle du propriétaire et numéro de version obligatoire.
- Synchronisation incrémentale, pagination, identifiants de mutation idempotents et conflits explicites. Les modifications rejetées ne bloquent pas les autres entrées du lot.
- Export personnel et effacement du compte avec confirmation du mot de passe et suppression en cascade.
- Adaptateur vers les modèles locaux existants : émotions, thèmes, bilan extractif, tendances et assistant en lecture seule. Les services IA renvoient 503 tant que les modèles sont désactivés ou indisponibles.

L'API `/analysis` traite une entrée sans la conserver. `/review` et `/assistant` consultent uniquement les entrées synchronisées du compte authentifié ; ils exigent les deux consentements. Le journal reste utilisable quand l'IA est indisponible. Les bilans portent sur 100 entrées maximum, sur une période maximale de 366 jours.

## Modèles réels sur le PC de développement

L'image Docker légère ne contient pas les poids. Pour utiliser les modèles déjà entraînés dans le projet, lancer l'API avec l'environnement Python IA contenant aussi `backend/requirements.txt`, et définir :

```powershell
$env:PFA_DATABASE_URL='sqlite:///tmp/local-api.db'
# Lire PFA_DATA_KEY depuis votre .env privé, sans la publier.
$env:PFA_ENABLE_AI='true'
$env:PFA_AI_MODULE_ROOT='C:/chemin/vers/le/projet-avec-les-poids'
$env:PFA_AI_DEVICE='cuda' # cpu possible, chargement initial plus lent
python -m uvicorn backend.app.main:create_app --factory --port 8001 --no-access-log
```

Le répertoire IA est une configuration administrateur de confiance ; il ne vient jamais d'une requête utilisateur. Les modèles et le routage utilisent les artefacts locaux. Aucune API IA tierce ne reçoit les journaux. L'état de chargement est visible dans `/health`.

## Vérifications réalisées le 19 novembre 2026

```powershell
python -m pytest backend/tests -q
docker compose up -d postgres
python backend/test_postgres.py
# Depuis l'environnement IA contenant les modèles et les dépendances backend :
python -m backend.check_real_ai C:/chemin/vers/le/projet-avec-les-poids
```

12 tests API passent sur SQLite et les mêmes 12 sur une base PostgreSQL Docker isolée, créée puis supprimée par le lanceur. Vérifications : isolation des comptes, stockage chiffré, consentements, expiration/révocation des sessions, conflits, rejeu de mutations, pagination, suppression et erreurs de validation expurgées. Une modification rejetée bloque les changements suivants sur la même entrée pour préserver les versions d'un autre appareil. L'image Docker est construite et son API testée avec création de compte → entrée → export → suppression. L'intégration avec les vrais modèles FR/EN/AR, le bilan et l'assistant passe sur le PC. Les phrases utilisées dans les tests logiciels sont des fixtures, jamais ajoutées au dataset ni présentées comme données réelles.

Pour lancer simplement l'API IA avec PostgreSQL, depuis la racine du dépôt et l'environnement Python IA :

```powershell
python -m backend.run_local --ai-source C:/chemin/vers/le/projet-avec-les-poids --device cuda --port 8001
```

Ce lanceur lit le `.env` privé sans afficher ses secrets. Le chargement initial des modèles peut prendre plusieurs minutes ; consulter `/health` et attendre `ai: ready`.

## Limites de cette tranche

Le chiffrement Fernet porte sur le contenu complet des entrées (texte, titre, date du journal, tags, ressentis). Identifiants, propriétaire, dates techniques, versions et tombstones restent visibles ; les comptes e-mail restent lisibles par l'administrateur de la base. Ce n'est pas du chiffrement de bout en bout : le serveur déchiffre les textes autorisés pour l'analyse. Les logs d'accès Uvicorn sont désactivés et les erreurs de validation n'incluent pas les valeurs reçues. Ne pas ajouter de journalisation des requêtes privées au proxy.

La suppression retire les données actives ; les sauvegardes administrateur et exports externes demandent une politique de rétention distincte. Aucun chiffrage intégral du volume PostgreSQL ni conformité juridique complète n'est revendiqué. Avant une ouverture publique restent à faire : migrations versionnées, limitation distribuée des tentatives de connexion, HTTPS/reverse proxy, sauvegardes et restauration vérifiées, gestion/rotation des clés, validation humaine et tests sur appareils. Le schéma initial utilise `create_all` ; ne pas le modifier sur une base existante sans migration.
