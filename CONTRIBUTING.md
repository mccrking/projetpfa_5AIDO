# Contributions sur le PC partagé

Le dépôt appartient à `mccrking`. Chaque membre utilise son compte et signe ses contributions avec sa propre identité Git. La connexion GitHub affichée par VS Code ne définit pas automatiquement l'auteur d'un commit.

| Membre | Compte | Branche |
|---|---|---|
| Mehdi | `mccrking` | `mehdi/ia` |
| Ayman | `aymanzerhounn` | `ayman/backend` |
| Ismail | `haddaouiba9` | `ismail/mobile` |

Avant de modifier des fichiers, vérifier `git status --short --branch`. Un changement de branche modifie les fichiers du dossier partagé : terminer ou sauvegarder le travail courant avant de passer la main. Après validation et fusion de la première livraison IA dans `main`, les autres branches devront intégrer ce socle avant l'intégration des modules.

Avant un commit, vérifier `git var GIT_AUTHOR_IDENT`. Chaque membre peut préciser son identité uniquement pour ce commit, sans changer les réglages globaux du PC :

```powershell
git -c user.name="SON_NOM" -c user.email="SON_EMAIL_GITHUB_VERIFIE_OU_NOREPLY" commit -m "Description du travail effectivement realise"
```

Pour choisir le compte d'authentification lors du push, utiliser son propre identifiant, par exemple pour Ayman :

```powershell
git -c credential.username=aymanzerhounn push origin ayman/backend
```

Si une authentification est demandée, le membre concerné se connecte lui-même. Les mots de passe et jetons ne sont jamais partagés ni ajoutés au dépôt. L'identité du commit et le compte autorisant le push sont deux paramètres distincts.

Chaque pull request décrit le changement, son auteur, les vérifications exécutées et les limites connues. Les commits ne sont pas antidatés. Les corpus, journaux, annotations, poids, secrets et sorties privées restent exclus de Git. Les contributions conjointes sont attribuées aux personnes ayant effectivement participé.
