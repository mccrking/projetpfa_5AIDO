"""Run an offline adult depression research benchmark on two OpenNeuro sites."""
import argparse
import hashlib
import json
from math import ceil
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
REVISION = '2e273d8466162208bbccd8591337e55b7a8b5721'
BASE_URL = 'https://s3.amazonaws.com/openneuro.org/ds005237/phenotype'
FILES = {
    'demos.tsv': 'b146ccf9a8326db7a4173533a12d796b77fb631b79672a2396d0174ab858ff52',
    'qids01.tsv': 'b8673dd402edef6cd5c0ea9c698ef69a17249a7514f3105f4b189cad0fe76309',
    'dass01.tsv': '8dc2a37ea41ee67780e2887af5d3a8a3baa14d5d683d9855808ba853d3e477f0',
}
KEY = 'subjectkey'
SCORE_RANGES = {'qvtot': 27, 'dass_depr_sc': 42, 'dass_anx_sc': 42, 'dass_stress_sc': 42}
FEATURES = list(SCORE_RANGES)
MDD = r'\b(?:mdd|major depress\w*)\b'
EXPLORATORY_TRAIN_SENSITIVITY = 0.90


def download(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        destination = folder / name
        if destination.is_file():
            payload = destination.read_bytes()
        else:
            with urlopen(f'{BASE_URL}/{name}', timeout=30) as response:
                payload = response.read()
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f'{name} does not match OpenNeuro v1.1.3')
        if not destination.exists():
            destination.write_bytes(payload)


def cohort(folder):
    dx = pd.read_csv(
        folder / 'demos.tsv', encoding='cp1252', skiprows=1, dtype=str,
        usecols=[KEY, 'Site', 'Age', 'Primary_Dx', 'Non-Primary_Dx', 'Group'],
    )
    primary = dx['Primary_Dx'].str.strip().str.lower().fillna('')
    secondary = dx['Non-Primary_Dx'].str.strip().str.lower().fillna('')
    patient = dx['Group'].eq('Patient')
    active_primary = patient & primary.str.match(r'^mdd(?:\s*\(|$)')
    healthy = dx['Group'].eq('GenPop') & primary.eq('999') & secondary.eq('999')
    other_primary = (
        patient & ~primary.isin(['', '999']) & secondary.ne('')
        & ~primary.str.contains(MDD, regex=True) & ~secondary.str.contains(MDD, regex=True)
        & ~primary.eq('depression nos')
    )
    adult = pd.to_numeric(dx['Age'], errors='coerce').between(18, 64)
    clinical = dx.loc[adult & (active_primary | healthy | other_primary), [KEY, 'Site']].copy()
    clinical['target'] = active_primary.loc[clinical.index].astype(int)
    clinical['comparator'] = healthy.loc[clinical.index].map({True: 'healthy', False: 'other'})
    if clinical[KEY].isna().any() or not clinical[KEY].is_unique:
        raise ValueError('Clinical participant identifiers must be present and unique')

    qids = pd.read_csv(folder / 'qids01.tsv', sep='\t', usecols=[KEY, 'qvtot'])
    dass = pd.read_csv(folder / 'dass01.tsv', sep='\t', usecols=[KEY, *FEATURES[1:]])
    for frame in (qids, dass):
        if frame[KEY].isna().any() or not frame[KEY].is_unique:
            raise ValueError('Questionnaire participant identifiers must be present and unique')
    joined = clinical.merge(qids, on=KEY, how='left', validate='one_to_one')
    joined = joined.merge(dass, on=KEY, how='left', validate='one_to_one')
    for feature, maximum in SCORE_RANGES.items():
        values = pd.to_numeric(joined[feature], errors='coerce')
        joined[feature] = values.where(values.between(0, maximum) & values.mod(1).eq(0))
    eligible = joined.dropna(subset=FEATURES)
    qids_eligible = joined.dropna(subset=['qvtot'])
    return eligible, qids_eligible, {
        'source_participants': len(dx),
        'eligible_adults_with_clear_reference': len(clinical),
        'missing_or_invalid_scores': len(joined) - len(eligible),
        'analysis_participants': len(eligible),
        'eligible_reference_positive_cases': int(joined['target'].sum()),
        'positive_cases': int(eligible['target'].sum()),
        'qids_only_available_participants': len(qids_eligible),
        'qids_only_available_positive_cases': int(qids_eligible['target'].sum()),
        'negative_controls': int((eligible['target'].eq(0) & eligible['comparator'].eq('healthy')).sum()),
        'negative_other_primary_diagnosis': int(
            (eligible['target'].eq(0) & eligible['comparator'].eq('other')).sum()
        ),
    }


def rate(correct, total):
    interval = binomtest(correct, total).proportion_ci()
    return {'value': correct / total, 'exact_95_ci': [interval.low, interval.high]}


def screening_point(targets, scores, cutoff):
    tn, fp, fn, tp = map(int, confusion_matrix(targets, scores >= cutoff, labels=[0, 1]).ravel())
    return {
        'cutoff': float(cutoff),
        'sensitivity': rate(tp, tp + fn),
        'specificity': rate(tn, tn + fp),
        'flagged': tp + fp,
        'confusion_counts': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
    }


def train_sensitivity_cutoff(targets, scores):
    positive_scores = np.sort(scores[np.asarray(targets) == 1])
    required = ceil(EXPLORATORY_TRAIN_SENSITIVITY * len(positive_scores))
    return positive_scores[-required]


def qids_cross_site(training, testing):
    y_train = training['target']
    y_test = testing['target']
    cutoff = train_sensitivity_cutoff(y_train, training['qvtot'].to_numpy())
    return screening_point(y_test, testing['qvtot'].to_numpy(), cutoff)


def cross_site(data, train_site, test_site):
    training = data[data['Site'].eq(train_site)]
    testing = data[data['Site'].eq(test_site)]
    y_train, y_test = training['target'], testing['target']
    if y_train.nunique() != 2 or y_test.nunique() != 2:
        raise ValueError(f'Both classes are required at sites {train_site} and {test_site}')
    metrics = {}
    for name, features in [('qids_only', FEATURES[:1]), ('qids_plus_dass', FEATURES)]:
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
        model.fit(training[features], y_train)
        predictions = model.predict_proba(testing[features])[:, 1]
        fixed = screening_point(y_test, predictions, 0.5)
        training_scores = model.predict_proba(training[features])[:, 1]
        cutoff = train_sensitivity_cutoff(y_train, training_scores)
        metrics[name] = {
            'auroc': roc_auc_score(y_test, predictions),
            'average_precision': average_precision_score(y_test, predictions),
            'brier': brier_score_loss(y_test, predictions),
            'sensitivity_at_exploratory_cutoff': fixed['sensitivity'],
            'specificity_at_exploratory_cutoff': fixed['specificity'],
            'confusion_counts_at_cutoff': fixed['confusion_counts'],
            'train_selected_screening_point': screening_point(y_test, predictions, cutoff),
        }
    return {
        'train_site': train_site,
        'test_site': test_site,
        'train_people': len(training),
        'train_positive_cases': int(y_train.sum()),
        'test_people': len(testing),
        'test_positive_cases': int(y_test.sum()),
        'raw_qids_at_train_selected_cutoff': qids_cross_site(training, testing),
        'models': metrics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT / 'data/raw/clinical_tcp')
    parser.add_argument('--report', type=Path, default=ROOT / 'output/clinical/tcp_depression.json')
    args = parser.parse_args()
    download(args.data)
    data, qids_data, counts = cohort(args.data)
    if set(data['Site']) != {'1', '2'}:
        raise ValueError('Expected the two published study sites')
    positive_cases = counts['positive_cases']
    report = {
        'status': 'EXPLORATORY_RESEARCH_ONLY',
        'source': 'https://openneuro.org/datasets/ds005237/versions/1.1.3',
        'source_revision': REVISION,
        'data_license': 'CC0',
        'file_sha256': FILES,
        'cohort': 'US English-speaking study participants, restricted here to ages 18–64.',
        'target': 'Documented active primary MDD label versus healthy controls and documented '
                  'other primary disorders. Prior/secondary MDD and depression NOS are excluded.',
        'predictors': 'Self-reported QIDS total and DASS depression, anxiety and stress totals.',
        'decision_cutoff': 'Fixed exploratory 0.5. It is not a clinical threshold.',
        'screening_analysis': {
            'status': 'RETROSPECTIVE_EXPLORATION_ON_PREVIOUSLY_EXAMINED_COHORT',
            'method': 'Select the highest cutoff covering the required share of positive training cases. '
                      'Apply it to the other site. This training target is illustrative, not a clinical gate.',
            'illustrative_training_sensitivity': EXPLORATORY_TRAIN_SENSITIVITY,
            'illustrative_exact_95_ci_if_every_positive_were_detected': rate(positive_cases, positive_cases),
            'precision_note': 'This hypothetical interval assumes independent cases with common sensitivity '
                              'and does not account for site effects. No clinical performance claim.',
        },
        'cohort_counts': counts,
        'results': [cross_site(data, '2', '1'), cross_site(data, '1', '2')],
        'qids_screening_points_including_people_without_dass': [
            {
                'train_site': train_site,
                'test_site': test_site,
                'point': qids_cross_site(
                    qids_data[qids_data['Site'].eq(train_site)],
                    qids_data[qids_data['Site'].eq(test_site)],
                ),
            }
            for train_site, test_site in [('2', '1'), ('1', '2')]
        ],
        'limitations': [
            'Small positive class, selected research participants, and prevalence differences between sites.',
            'The comparison covers two sites in one study. It does not validate use in the app.',
            'No free-text inputs, pediatric users, seniors, or validated French, Arabic or Darija transfer.',
            'Report is aggregate only. No model or participant predictions are exported.',
        ],
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(f'Exploratory study completed for {len(data)} adults. Report: {args.report}')


if __name__ == '__main__':
    main()
