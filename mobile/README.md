# Ressenti — client Flutter

Première tranche préparée avec assistance IA sur le PC partagé. Ismail Haddaoui est responsable de sa revue, de son appropriation et de son intégration. Les commits conservent leur auteur réel ; le compte qui pousse une branche est vérifié séparément.

## Fonctions disponibles

- Interface français, anglais et arabe avec disposition RTL ; langue de l'entrée indépendante de celle de l'interface.
- Inscription/connexion, reprise de session et déconnexion ; une première connexion demande Internet. Le journal reste ensuite disponible hors connexion.
- Entrées avec titre, texte, date, tags, ressenti déclaré 1–5, stress/énergie facultatifs 0–10 et émotions déclarées.
- Création, édition, suppression et recherche locale. Stockage SQLite avec contenu AES-GCM 256 bits et clé propre au profil dans `flutter_secure_storage`.
- File persistante et chiffrée de mutations immuables pour synchroniser les modifications hors connexion, y compris plusieurs éditions du même texte. Les tentatives rejouent les mêmes identifiants ; les conflits demandent une décision explicite et peuvent conserver une copie locale séparée.
- Consentements indépendants à la sauvegarde serveur et à l'analyse, désactivés au départ. Aucun texte n'est envoyé à l'IA tant que l'utilisateur ne demande pas une analyse/bilan/consultation et n'a pas activé le consentement.
- Analyse d'émotions via le backend, affichage des abstentions, contexte tronqué et limites linguistiques. Les scores sont présentés comme des estimations non calibrées.
- Agrégats hebdomadaires locaux du ressenti et du nombre d'entrées ; bilan extractif et consultation du journal sur une période sélectionnée via le backend.
- Export JSON local consultable/copiable, suppression du compte et des données du profil sur cet appareil.

Les bilans/consultations passent par les entrées synchronisées : ils nécessitent donc les deux consentements. L'analyse d'une seule entrée n'exige pas l'activation des sauvegardes et ne persiste pas le texte sur le serveur.

## Lancer sur Android

Outils utilisés : Flutter stable 3.50.0 / Dart 3.14.0, Java 21, Android SDK. Les dépendances résolues figurent dans `pubspec.lock`. Depuis `mobile/` :

```powershell
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

L'URL ci-dessus vise le backend Docker du PC depuis un émulateur Android. Pour l'API avec les vrais modèles lancée sur le port 8001, remplacer 8000 par 8001. Sur téléphone USB, utiliser `adb reverse tcp:8001 tcp:8001` puis `API_BASE_URL=http://127.0.0.1:8001`. Un déploiement public doit fournir une URL HTTPS.

HTTP est accepté uniquement en mode debug pour `localhost`, `127.0.0.1` ou `10.0.2.2`. Le manifeste debug autorise le trafic en clair pour ces essais ; aucune donnée réelle de testeur ne doit transiter sur un serveur de développement sans protection adaptée. Les versions release exigent HTTPS dans le client. La signature release fournie par le squelette est une signature debug : elle doit être remplacée avant distribution.

Le projet contient les cibles Android et iOS. La cible web affiche un message explicite : le journal SQLite de cette tranche vise les applications natives. La compilation iOS demande macOS/Xcode et n'a pas été validée sur ce PC Windows.

## Tests

Six tests hors réseau couvrent le chiffrement des tables journal/file d'attente, l'isolation des profils, les mises à jour hors connexion, les suppressions, les conflits/effacement, les écrans FR/EN/AR/RTL et la sauvegarde d'un formulaire réel dans SQLite. Les données de ces tests sont des fixtures logicielles et ne font pas partie du dataset d'entraînement.

Le test d'intégration suivant crée puis supprime un compte éphémère sur le backend Docker local :

```powershell
flutter test --dart-define=RUN_LIVE_API=true --dart-define=API_BASE_URL=http://127.0.0.1:8000 test/live_sync_test.dart
```

Il vérifie création et édition hors connexion → synchronisation → conflit avec un autre appareil simulé → conservation des deux copies → suppression et contrôle du consentement. Il est désactivé pendant les tests ordinaires pour éviter un accès réseau implicite.

## Confidentialité et limites

Seuls les contenus sont chiffrés, pas l'intégralité du fichier SQLite : identifiants, propriétaire et état de synchronisation restent visibles. Le serveur de confiance déchiffre les textes pour l'analyse ; ce n'est pas du chiffrement de bout en bout. Aucune journalisation Dio des requêtes/réponses n'est ajoutée. Les sauvegardes automatiques Android sont désactivées.

La déconnexion conserve le journal chiffré du profil ; une connexion au même compte permet de le retrouver. Hors connexion, la déconnexion retire le jeton de ce téléphone mais sa révocation serveur attendra son expiration (12 h maximum). Les suppressions hors connexion masquent l'entrée immédiatement ; la file chiffrée peut conserver les versions nécessaires jusqu'à l'accusé de réception serveur. La suppression totale du profil retire aussi sa clé et sa file d'attente. Les exports copiés et les autres appareils demandent un effacement séparé.

Avant validation terrain restent notamment : essais sur téléphone réel et iOS, migration/rotation des clés, récupération de compte, verrouillage local après déconnexion prolongée, graphiques complets et comparaison de périodes dans l'interface de consultation. Le backend et l'assistant Python possèdent déjà certaines capacités qui ne sont pas toutes exposées dans cette première interface.
