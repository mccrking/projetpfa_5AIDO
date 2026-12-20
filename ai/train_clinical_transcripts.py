"""Stage 1 only: develop a local research classifier on Androids transcripts."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, confusion_matrix, roc_auc_score, roc_curve
from sklearn.pipeline import FeatureUnion, make_pipeline

from ai.study_clinical_transcripts import RAW, REVISION, ROOT, SESSION, SOURCE_BYTES, WHISPER, load_interviews

DEFAULT_RUN = ROOT / 'output/clinical/androids_development'
DEFAULT_MODEL = RAW / 'models'


def development_data(archive_path):
    if archive_path.stat().st_size != SOURCE_BYTES:
        raise ValueError('The complete Androids archive is required')
    with archive_path.open('rb') as handle:
        archive_hash = hashlib.file_digest(handle, 'sha256').hexdigest()
    with ZipFile(archive_path) as archive:
        interviews = load_interviews(archive)

    cache_key = hashlib.sha256(f'{archive_hash}:{REVISION}:turns25-v1'.encode()).hexdigest()
    cache = RAW / 'offline_text' / cache_key
    records = []
    seen = set()
    transcript_hash = hashlib.sha256()
    for index, (key, fold, _, _) in enumerate(interviews, start=1):
        path = cache / f'{index:03}.json'
        if not path.is_file():
            raise ValueError('Complete the existing local transcription benchmark first')
        text = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(text, str) or len(text.split()) < 5:
            raise ValueError('An empty or short transcript needs review before training')
        digest = hashlib.sha256(' '.join(text.casefold().split()).encode()).digest()
        if digest in seen:
            raise ValueError('Duplicate participant transcripts require review')
        seen.add(digest)
        transcript_hash.update(digest)
        records.append((text, int(SESSION.fullmatch(key)[1].upper() == 'P'), fold))

    texts, labels, folds = (np.asarray(column) for column in zip(*records))
    return texts, labels, folds, archive_hash, transcript_hash.hexdigest()


def candidate(name):
    word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    char = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 5), min_df=3, sublinear_tf=True)
    features = {'word': word, 'char': char, 'word_and_char': FeatureUnion([('word', word), ('char', char)])}
    return make_pipeline(features[name], LogisticRegression(max_iter=1000, solver='liblinear', random_state=0))


def summary(labels, scores, threshold):
    tn, fp, fn, tp = map(int, confusion_matrix(labels, scores >= threshold, labels=[0, 1]).ravel())
    return {
        'threshold': float(threshold),
        'sensitivity': tp / (tp + fn),
        'specificity': tn / (tn + fp),
        'counts': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
    }


def develop(texts, labels, folds):
    configurations = ('word', 'char', 'word_and_char')
    outcomes = {}
    scores_by_model = {}
    for name in configurations:
        scores = np.empty(len(labels))
        fold_metrics = []
        for fold in np.unique(folds):
            held_out = folds == fold
            if np.unique(labels[held_out]).size != 2 or np.unique(labels[~held_out]).size != 2:
                raise ValueError('Both classes are required in each development fold and training partition')
            estimator = candidate(name).fit(texts[~held_out], labels[~held_out])
            prediction = estimator.predict_proba(texts[held_out])[:, 1]
            scores[held_out] = prediction
            fold_metrics.append({
                'fold': int(fold),
                'auroc': roc_auc_score(labels[held_out], prediction),
                'average_precision': average_precision_score(labels[held_out], prediction),
            })
        scores_by_model[name] = scores
        outcomes[name] = {
            'folds': fold_metrics,
            'mean_auroc': float(np.mean([row['auroc'] for row in fold_metrics])),
        }

    best = max(configurations, key=lambda name: outcomes[name]['mean_auroc'])
    scores = scores_by_model[best]
    fp, tp, thresholds = roc_curve(labels, scores, drop_intermediate=False)
    feasible = np.flatnonzero(np.isfinite(thresholds))
    selected = max(feasible, key=lambda i: (tp[i] - fp[i], tp[i]))
    threshold = float(thresholds[selected])
    return best, threshold, outcomes, summary(labels, scores, 0.5), summary(labels, scores, threshold)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=RAW / 'Androids-Corpus.zip')
    parser.add_argument('--run-dir', type=Path, default=DEFAULT_RUN)
    args = parser.parse_args()
    if args.run_dir.exists():
        raise FileExistsError('Use a new run directory to preserve the previous development report')
    texts, labels, folds, archive_hash, transcript_hash = development_data(args.archive)
    name, threshold, outcomes, fixed, selected = develop(texts, labels, folds)
    fitted = candidate(name).fit(texts, labels)
    report = {
        'status': 'DEVELOPMENT_COMPLETE_EXTERNAL_TEST_PENDING',
        'target': 'Androids group with one of several psychiatrist-diagnosed depressive conditions versus source controls',
        'input': 'Italian interview transcripts, patient turns only',
        'participants': len(labels),
        'source_cases': int(labels.sum()),
        'archive_sha256': archive_hash,
        'transcript_set_sha256': transcript_hash,
        'asr': {'model': WHISPER, 'revision': REVISION},
        'scikit_learn_version': version('scikit-learn'),
        'method': 'Official participant folds reused for development. Pick the highest mean fold AUROC. '
                  'Select an illustrative cutoff by maximizing sensitivity plus specificity on development '
                  'out-of-fold scores, favoring higher sensitivity in a tie.',
        'candidates': outcomes,
        'selected_candidate': name,
        'selected_candidate_development_at_0_5': fixed,
        'selected_candidate_development_at_selected_cutoff': selected,
        'limitations': [
            'Model and threshold selection use the same development cohort. These scores are exploratory.',
            'The candidate was refitted on all development participants. The threshold remains provisional.',
            'The intended input and reference must be matched in a separate external study.',
        ],
    }
    DEFAULT_MODEL.mkdir(parents=True, exist_ok=True)
    args.run_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='development-', dir=DEFAULT_MODEL) as staging:
        model_path = Path(staging) / 'model.joblib'
        joblib.dump({'estimator': fitted, 'threshold': threshold}, model_path, compress=3)
        reloaded = joblib.load(model_path)
        np.testing.assert_array_equal(fitted.predict_proba(texts[:4]), reloaded['estimator'].predict_proba(texts[:4]))
        model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
        destination = DEFAULT_MODEL / f'androids-{model_hash}.joblib'
        model_path.replace(destination)
    report['model_sha256'] = model_hash
    report['local_model_path'] = str(destination.relative_to(ROOT))
    with TemporaryDirectory(prefix='development-', dir=args.run_dir.parent) as staging:
        output = Path(staging) / 'run'
        output.mkdir()
        (output / 'development.json').write_text(
            json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8',
        )
        output.rename(args.run_dir)
    print(f'Development complete. Candidate: {name}. Report: {args.run_dir / "development.json"}')


if __name__ == '__main__':
    main()
