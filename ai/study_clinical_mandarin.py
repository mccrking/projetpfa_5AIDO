"""Develop on MODMA and evaluate a frozen Mandarin research candidate on COAD."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline

from ai.evaluate_clinical_external import check_overlap, read_cohort
from ai.prepare_clinical_mandarin import PRIVATE_ROOT
from ai.study_clinical_transcripts import ROOT, metrics

TARGET = 'clinician_assessed_major_depressive_disorder'
MODEL_DIR = PRIVATE_ROOT / 'clinical_modma/models'
TRANSCRIPTS = PRIVATE_ROOT / 'clinical_modma/transcripts.csv'
PROVENANCE = TRANSCRIPTS.with_name('provenance.json')
HAN = re.compile(r'[\u3400-\u9fff]')


def fingerprint(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def load_rows(path, provenance_path, expected_corpus):
    identity = fingerprint(path), fingerprint(provenance_path)
    texts, labels, provenance = read_cohort(path, provenance_path, language='zh', target=TARGET)
    if identity != (fingerprint(path), fingerprint(provenance_path)):
        raise ValueError('Cohort files changed while being read')
    if provenance.get('corpus_id') != expected_corpus:
        raise ValueError(f'Expected provenance for {expected_corpus}')
    check_overlap(texts, [])
    lengths = np.array([len(HAN.findall(text)) for text in texts])
    return np.asarray(texts, dtype=object), labels, lengths, provenance, identity


def save_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as staging:
        temporary = Path(staging) / 'report.json'
        temporary.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
        path.hardlink_to(temporary)


def develop(args):
    texts, labels, lengths, _, identity = load_rows(args.development, args.development_provenance, 'MODMA')
    eligible = lengths >= 10
    x, y = texts[eligible], labels[eligible]
    if np.bincount(y, minlength=2).min() < 5:
        raise ValueError('Five usable participants per class are required for five development folds')
    folds = list(StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(x, y))
    candidate = make_pipeline(
        TfidfVectorizer(analyzer='char', ngram_range=(2, 4), min_df=2, sublinear_tf=True),
        LogisticRegression(max_iter=1000, solver='liblinear', random_state=0),
    )
    scores = cross_val_predict(candidate, x, y, cv=folds, method='predict_proba')[:, 1]
    baseline = cross_val_predict(
        LogisticRegression(max_iter=1000, random_state=0),
        np.log1p(lengths[eligible]).reshape(-1, 1), y,
        cv=folds, method='predict_proba',
    )[:, 1]
    fp, tp, thresholds = roc_curve(y, scores, drop_intermediate=False)
    best = max(np.flatnonzero(np.isfinite(thresholds)), key=lambda i: (tp[i] - fp[i], tp[i]))
    threshold = float(thresholds[best])
    fitted = candidate.fit(x, y)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=MODEL_DIR) as staging:
        candidate_path = Path(staging) / 'model.joblib'
        joblib.dump({'estimator': fitted, 'threshold': threshold}, candidate_path, compress=3)
        model_hash = fingerprint(candidate_path)
        candidate_path.replace(MODEL_DIR / f'{model_hash}.joblib')
    save_report(args.report, {
        'status': 'DEVELOPMENT_COMPLETE_EXTERNAL_TEST_PENDING',
        'corpus': 'MODMA',
        'target': TARGET,
        'participant_count': len(labels),
        'usable_participants': int(eligible.sum()),
        'usable_clinical_positive': int(y.sum()),
        'transcripts_sha256': identity[0],
        'provenance_sha256': identity[1],
        'model_sha256': model_hash,
        'scikit_learn_version': version('scikit-learn'),
        'threshold': threshold,
        'exploratory_development': metrics(y, scores, threshold=threshold),
        'length_only_development_auroc': roc_auc_score(y, baseline),
        'method': 'Five participant-level folds. Choose a cutoff using development scores only. '
                  'At least 10 Han characters required for scoring. Development results are exploratory.',
    })


def evaluate(args):
    frozen = json.loads(args.frozen.read_text(encoding='utf-8'))
    model_hash = frozen['model_sha256']
    if frozen.get('corpus') != 'MODMA' or frozen.get('target') != TARGET or not re.fullmatch(r'[0-9a-f]{64}', model_hash):
        raise ValueError('Expected the development report of the frozen MODMA candidate')
    if frozen['scikit_learn_version'] != version('scikit-learn'):
        raise ValueError('Use the same scikit-learn version as during training')
    development, _, _, _, identity = load_rows(args.development, args.development_provenance, 'MODMA')
    if identity != (frozen['transcripts_sha256'], frozen['provenance_sha256']):
        raise ValueError('The development data or provenance changed after training')
    model_path = MODEL_DIR / f'{model_hash}.joblib'
    if fingerprint(model_path) != model_hash:
        raise ValueError('The frozen candidate fingerprint differs from its report')
    saved = joblib.load(model_path)
    threshold = frozen['threshold']
    if saved['threshold'] != threshold:
        raise ValueError('The threshold differs from the frozen candidate')
    texts, labels, lengths, external, external_identity = load_rows(args.external, args.external_provenance, 'COAD')
    check_overlap(texts, development)
    eligible = lengths >= 10
    y = labels[eligible]
    if np.unique(y).size != 2:
        raise ValueError('Both outcomes are required among usable transcripts')
    scores = saved['estimator'].predict_proba(texts[eligible])[:, 1]
    save_report(args.report, {
        'status': 'EXTERNAL_RESEARCH_EVALUATION',
        'corpus': 'COAD',
        'reference_method': external['reference_method'],
        'target': TARGET,
        'participant_count': len(labels),
        'usable_participants': int(eligible.sum()),
        'coverage': float(eligible.mean()),
        'positive_without_usable_text': int(labels[~eligible].sum()),
        'negative_without_usable_text': int((labels[~eligible] == 0).sum()),
        'external_transcripts_sha256': external_identity[0],
        'external_provenance_sha256': external_identity[1],
        'model_sha256': model_hash,
        'threshold': threshold,
        'brier_score': brier_score_loss(y, scores),
        'results': metrics(y, scores, threshold=threshold),
        'method': 'Aggregate research metrics at the fixed MODMA development threshold.',
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development', type=Path, default=TRANSCRIPTS)
    parser.add_argument('--development-provenance', type=Path, default=PROVENANCE)
    stages = parser.add_subparsers(dest='stage', required=True)
    training = stages.add_parser('train')
    training.add_argument('--report', type=Path, default=ROOT / 'output/clinical/modma_development.json')
    testing = stages.add_parser('test')
    testing.add_argument('--frozen', type=Path, default=ROOT / 'output/clinical/modma_development.json')
    testing.add_argument('--external', type=Path, required=True)
    testing.add_argument('--external-provenance', type=Path, required=True)
    testing.add_argument('--report', type=Path, default=ROOT / 'output/clinical/coad_external.json')
    args = parser.parse_args()
    if args.report.exists():
        parser.error('--report must be a new file')
    files = [args.development, args.development_provenance]
    if args.stage == 'test':
        files += [args.frozen, args.external, args.external_provenance]
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        parser.error('Missing required study files: ' + ', '.join(missing))
    (develop if args.stage == 'train' else evaluate)(args)
    print(args.report)


if __name__ == '__main__':
    main()
