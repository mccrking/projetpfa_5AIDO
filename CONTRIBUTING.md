# Contributions sur le PC partagé

Le dépôt appartient à `mccrking`. Chaque membre utilise son compte et signe ses contributions avec sa propre identité Git. La connexion GitHub affichée par VS Code ne définit pas automatiquement l'auteur d'un commit.

| Membre | Compte | Branche |
|---|---|---|
| Mehdi | `mccrking` | `mehdi/ia` |
| Ayman | `aymanzerhounn` | `ayman/backend` |
| Ismail | `haddaouiba9` | `ismail/mobile` |

Avant de modifier des fichiers, vérifier `git status --short --branch`. Les trois branches intègrent maintenant le socle IA. Sur le PC partagé, trois dossiers de travail Git distincts évitent de modifier les fichiers d'un collègue lors d'un changement de branche :

| Rôle | Dossier sur ce PC | Compte de push configuré localement |
|---|---|---|
| Mehdi | `C:/Users/mehdi/Desktop/projetpfa_5AIDO` | `mccrking` |
| Ayman | `C:/Users/mehdi/Desktop/projetpfa_5AIDO/tmp/worktrees/ayman-backend` | `aymanzerhounn` |
| Ismail | `C:/Users/mehdi/Desktop/projetpfa_5AIDO/tmp/worktrees/ismail-mobile` | `haddaouiba9` |

Chaque PowerShell peut rester dans son dossier. `git config --get credential.username` indique le compte demandé au gestionnaire d'identifiants. Les réglages sont propres aux worktrees et ne contiennent aucun secret. Les comptes se sont connectés par le flux officiel Git Credential Manager ; ouvrir un nouveau PowerShell ne crée pas une connexion GitHub à lui seul.

Les revues sont empilées : `mehdi/ia` vers `main`, `ayman/backend` vers `mehdi/ia`, puis `ismail/mobile` vers `ayman/backend`. La branche mobile inclut ainsi l'API qu'elle consomme, tandis que sa revue présente seulement le client. Ne pas fusionner une base avant d'avoir relu les dépendances.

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
