# Corpus de travail v2 — 19 novembre 2026

Cette version conserve intégralement les partitions v1 et ajoute une source française native à annotations humaines multi-étiquettes. Les fichiers v1 ne sont pas modifiés.

| Partition | Principal | Nouveaux textes FR inclus |
|---|---:|---:|
| Entraînement | 84 022 | 19 176 |
| Validation | 12 057 | 2 751 |
| Test combiné | 24 315 | 5 504 |

L'augmentation contient uniquement les 9 881 avis français réels à labels automatiques, conservés pour l'entraînement avec poids 0,25. Les runs v2 utilisent donc 93 903 textes de train. Les labels faibles ne sont jamais utilisés pour la validation humaine ou le test.

`fresh_french_test.parquet` contient les 5 504 nouveaux exemples français. Les 18 811 autres lignes du test combiné sont l'ancien test v1, déjà consulté pour analyser les erreurs : elles servent à la régression descriptive et ne doivent pas être présentées comme un test nouvellement aveugle. Le modèle, les seuils et les choix par langue sont figés avant la première évaluation de performance du nouveau test.

## Source ajoutée

[EmoTextToKids-sentences](https://huggingface.co/datasets/TextToKids/EmoTextToKids-sentences), révision `bd2e2b57cb6a6cf4ae85a274582c9f6c59c2db1c`. Les auteurs indiquent une annotation manuelle par six experts et une licence `cc-by-sa-4.0` dans les métadonnées de leur carte. La section rédigée sur la licence est non remplie ; conserver les métadonnées, l'attribution et cette distinction. Les conditions des autres sources restent celles du corpus v1.

Référence : Aline Étienne, Delphine Battistelli, Gwénolé Lecorvé (2024), *Emotion Identification for French in Written Texts: Considering Modes of Emotion Expression as a Step Towards Text Complexity Analysis*, WASSA 2024, [publication](https://aclanthology.org/2024.wassa-1.14/).

Les fichiers publiés contiennent 19 560 / 2 781 / 5 570 lignes avant nettoyage. La table rédigée de la carte donne d'autres nombres par partition, mais le même total de 27 911 : les effectifs réellement téléchargés sont utilisés. Les auteurs annoncent une séparation par document ; les identifiants des documents ne sont pas diffusés dans les Parquet. Le pipeline conserve ces partitions. Seule `target_sentence` est une entrée du modèle ; les phrases précédente et suivante sont exclues.

## Sémantique des annotations

Les colonnes `label_joy`, `label_sadness`, `label_anger`, `label_fear`, `label_surprise`, `label_disgust` conservent les valeurs 1 / 0 / -1. Dans les sources anciennes, -1 demeure inconnu, jamais négatif.

La nouvelle source définit explicitement les catégories comme des indicateurs binaires multi-étiquettes. On sélectionne ses six émotions de base exactes ; les autres catégories restent dans `source_labels_json`. Une catégorie de base non sélectionnée vaut 0 dans ce schéma exhaustif. Une émotion complexe telle que fierté ou admiration n'est pas renommée joie. Six zéros signifient absence des six cibles annotées, pas nécessairement absence de toute émotion.

Les annotations dominantes des autres sources gardent leurs inconnus. L'objectif d'apprentissage distingue leur classement parmi quatre émotions de la présence binaire de plusieurs émotions. Les taxonomies des corpus restent différentes ; les résultats par source doivent être conservés.

## Contrôles

480 lignes nouvelles ont été écartées. Le nettoyage compare la nouvelle source à toutes les partitions v1 et aux avis français utilisés, puis privilégie les partitions officielles test, validation, train. Il vérifie les équivalences de texte, les suites de mots et les candidats quasi-doublons (MinHash64, Jaccard exact ≥ 0,90 sur trigrammes de mots). La recherche de candidats est approximative et ne garantit pas l'absence de toute paraphrase.

Le validateur indépendant contrôle les empreintes, les valeurs contre les fichiers sources, la séparation des partitions, l'absence de labels faibles dans les nouveaux tests et la conservation des données v1. Résultats dans `validation_report.json`.

```powershell
.\.venv-ai\Scripts\python.exe -m data.download_french_v2
.\.venv-ai\Scripts\python.exe -m data.validate_french_v2
```

Pour reconstruire dans une copie propre où `release/v2/manifest.json` n'existe pas : `python -m data.build_french_v2`. Le constructeur refuse d'écraser une version existante déjà utilisée par les modèles.

## Limites

Les textes ajoutés sont principalement journalistiques, encyclopédiques ou littéraires pour enfants ; ils ne remplacent pas des journaux personnels consentis. Le dégoût français n'a que six positifs de validation : son seuil local ne sera pas présenté comme fiable. La surprise française en possède désormais 100. Le corpus ne valide aucun diagnostic, aucun questionnaire clinique ni une efficacité à 100 % sur le terrain.
