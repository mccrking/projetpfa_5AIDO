# Contrat du module IA pour le backend

Version de contrat : **1.0**. Cette interface Python est destinée à Ayman pour l'intégration FastAPI. Elle ne constitue pas un serveur ni une authentification déjà développés.

## Identité et consentement

Le backend doit récupérer l'identité dans une session authentifiée et vérifier la propriété des données avant d'appeler l'analyse d'un journal. L'`actor_id` de consultation ne doit jamais provenir librement du corps HTTP. Les journaux de l'utilisateur connecté sont sélectionnés depuis le stockage autorisé.

Le consentement à l'analyse doit être vérifié dans le stockage serveur ; un simple `consent: true` reçu du téléphone ne prouve pas cet accord. Le module refuse l'absence de consentement, mais ne remplace pas le parcours de consentement, l'authentification ou la gestion des droits du backend.

## Analyse d'entrée et bilan

```python
from ai.inference import make_analyzer
from ai.journal_tools import JournalTools

analyzer = make_analyzer('recommended')  # garder cette instance pour réutiliser les poids
tools = JournalTools(analyzer)
result = tools.run({
    'action': 'analyze_entry',  # ou review_period
    'consent': consent_verified_by_server,
    'entries': authorized_entries,
})
```

Chaque entrée contient `id` (chaîne unique), `language` (`fr`, `en`, `ar`), `date` ISO et `text` (1 à 20 000 caractères, hors blanc seul). `self_rating` est facultatif, entre **1 et 5** ou null. Un appel accepte au maximum 100 entrées ; `analyze_entry` exige exactement une entrée. Les champs stress/énergie déclarés seront gérés par l'application et ne sont pas des diagnostics calculés par ce module.

La réponse contient l'action, les analyses par entrée et la trace technique sans texte privé. Le bilan ajoute `review` et `trends`. Les citations de `review` contiennent du texte privé : elles doivent rester protégées comme les entrées originales, et ne doivent pas être copiées dans les logs.

Statuts d'analyse : `estimated`, `experimental_estimate`, `partial_context`, `abstained`. Les champs d'estimation tels que `scores` peuvent être absents en cas d'abstention précoce. Les scores sont des sorties non calibrées ; les seuils ne sont pas une confiance clinique. Les classes dans `unsupported_for_validated_display` ne doivent pas être présentées comme suffisamment évaluées.

Le transformer analyse les 128 premiers tokens. `context_truncated` signale une troncature. Le frontend doit rendre cette information visible pour éviter de présenter l'analyse comme couvrant toute une longue entrée. L'auto-évaluation déclarée reste distincte et prioritaire.

## Consultation de l'historique

```python
from ai.assistant import ConsultationAssistant, HybridRouter

assistant = ConsultationAssistant(HybridRouter())  # initialiser hors du temps de requête
result = assistant.run(
    request,
    actor_id=authenticated_user_id,
    entries=authorized_history,
    today=user_local_calendar_date,
)
```

La requête contient `query`, `language`, `consent`, et éventuellement `period`, `comparison_period` (objets `start` / `end` en dates ISO) et `search_term` (mot ou expression à chercher littéralement). L'historique utilise les mêmes entrées, avec `owner_id` obligatoire. Chaque outil vérifie à nouveau la propriété. Une autre identité demandée est refusée.

Pour la reproductibilité et les limites de dates locales, fournir `today` calculé par le backend dans le fuseau de l'utilisateur, plutôt que supposer que la date du serveur est la sienne. Les périodes sont inclusives et bornées à 366 jours. Sans période précise, l'assistant demande une clarification ; la comparaison exige une seconde période explicite. La recherche est une recherche textuelle normalisée, pas une recherche sémantique des journaux.

Les outils sont en lecture seule. Les requêtes de modification, suppression ou diagnostic ne déclenchent pas ces actions. Les demandes incertaines s'abstiennent ; les demandes contradictoires ou incomplètes demandent une précision. Au maximum cinq appels d'outils et une échéance coopérative de 30 secondes sont contrôlés ; il ne s'agit pas d'une interruption système forcée d'un traitement bloqué. Le chargement du modèle source est mesuré séparément.

Les commandes citées dans le texte recherché ne sont pas exécutées. Le filtre arabe vérifie les mots entiers afin de ne pas confondre le nom « moyenne » avec une commande de modification. Une demande explicite de génération hors journal s'abstient avant toute consultation des entrées. Les autres demandes hors sujet restent soumises aux limites du sélecteur ; les scénarios techniques ne garantissent pas une abstention parfaite sur toutes les formulations possibles.

L'absence de données renvoie des compteurs nuls et une moyenne indisponible ; aucune moyenne n'est inventée. La différence entre deux périodes est null si l'une n'a pas de notes d'humeur. Les résultats citent les identifiants des entrées autorisées. Les réponses FR/EN/AR sont des gabarits construits à partir des calculs et des citations, sans LLM génératif.

## Thèmes, positions et erreurs

Les thèmes décrivent des sujets mentionnés, sans inférer des symptômes ou une émotion positive/négative. Une négation ne retire pas nécessairement le sujet évoqué. Les positions `start` inclusif / `end` exclusif utilisent des **points de code Unicode Python**, pas des octets UTF-8 ni les unités UTF-16 de Dart. Les extraits exacts sont fournis pour faciliter l'affichage ; convertir les positions avant un surlignage dans Flutter, notamment avec les emoji.

Le backend doit intercepter `ValueError` (entrée invalide), `PermissionError` (accès ou consentement refusé), `TimeoutError` (échéance dépassée), et le dépassement du budget d'outils. Il renvoie des erreurs structurées sans traceback ni contenu privé. Les erreurs de configuration ou de modèle absent doivent être traitées au démarrage ou comme une indisponibilité du service.

Les poids des modèles et les corpus restent locaux, hors Git. Seuls les modèles restent en mémoire dans le registre ; aucun historique utilisateur n'est mémorisé par ce module. Le backend assure les connexions chiffrées, le stockage, l'export, la suppression et la rétention.
