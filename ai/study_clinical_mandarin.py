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
from scipy.stats import binomtest, norm
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, confusion_matrix, roc_auc_score, roc_curve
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
XLMR_MODEL = 'FacebookAI/xlm-roberta-base'
XLMR_REVISION = 'e73636d4f797dec63c3081bb6ed5c7b0bb3f2089'
XLMR_WINDOW = 512
XLMR_BATCH = 4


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


def text_estimator():
    return make_pipeline(
        TfidfVectorizer(analyzer='char', ngram_range=(2, 4), min_df=2, sublinear_tf=True),
        LogisticRegression(max_iter=1000, solver='liblinear', random_state=0),
    )


def select_threshold(y, scores):
    fp, tp, thresholds = roc_curve(y, scores, drop_intermediate=False)
    best = max(np.flatnonzero(np.isfinite(thresholds)), key=lambda i: (tp[i] - fp[i], tp[i]))
    return float(thresholds[best])


def develop(args):
    texts, labels, lengths, _, identity = load_rows(args.development, args.development_provenance, 'MODMA')
    eligible = lengths >= 10
    x, y = texts[eligible], labels[eligible]
    if np.bincount(y, minlength=2).min() < 5:
        raise ValueError('Five usable participants per class are required for five development folds')
    folds = list(StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(x, y))
    candidate = text_estimator()
    scores = cross_val_predict(candidate, x, y, cv=folds, method='predict_proba')[:, 1]
    baseline = cross_val_predict(
        LogisticRegression(max_iter=1000, random_state=0),
        np.log1p(lengths[eligible]).reshape(-1, 1), y,
        cv=folds, method='predict_proba',
    )[:, 1]
    threshold = select_threshold(y, scores)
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


def load_frozen(args):
    frozen = json.loads(args.frozen.read_text(encoding='utf-8'))
    model_hash = frozen['model_sha256']
    if frozen.get('corpus') != 'MODMA' or frozen.get('target') != TARGET or not re.fullmatch(r'[0-9a-f]{64}', model_hash):
        raise ValueError('Expected the development report of the frozen MODMA candidate')
    if frozen['scikit_learn_version'] != version('scikit-learn'):
        raise ValueError('Use the same scikit-learn version as during training')
    texts, labels, lengths, _, identity = load_rows(args.development, args.development_provenance, 'MODMA')
    if identity != (frozen['transcripts_sha256'], frozen['provenance_sha256']):
        raise ValueError('The development data or provenance changed after training')
    model_path = MODEL_DIR / f'{model_hash}.joblib'
    if fingerprint(model_path) != model_hash:
        raise ValueError('The frozen candidate fingerprint differs from its report')
    saved = joblib.load(model_path)
    threshold = frozen['threshold']
    if saved['threshold'] != threshold:
        raise ValueError('The threshold differs from the frozen candidate')
    return saved['estimator'], frozen, (texts, labels, lengths)


def nested_evaluation(x, y, estimator, *, specificity_target=None):
    if np.bincount(y, minlength=2).min() < 5:
        raise ValueError('Five usable participants per class are required')

    outer = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    predictions = np.empty(y.shape, dtype=bool)
    fold_reports = []
    for fold, (train, holdout) in enumerate(outer.split(x, y), 1):
        inner = StratifiedKFold(n_splits=4, shuffle=True, random_state=42 + fold)
        inner_scores = cross_val_predict(estimator(), x[train], y[train],
                                        cv=inner, method='predict_proba')[:, 1]
        inner_labels = y[train]
        if specificity_target is None:
            threshold = select_threshold(inner_labels, inner_scores)
        else:
            negatives = np.sort(inner_scores[inner_labels == 0])
            required_true_negatives = int(np.ceil(specificity_target * len(negatives)))
            # Scores equal to the threshold count as positive.
            threshold = float(np.nextafter(negatives[required_true_negatives - 1], np.inf))
        held_out_scores = estimator().fit(x[train], y[train]).predict_proba(x[holdout])[:, 1]
        predictions[holdout] = held_out_scores >= threshold
        fold_reports.append({'fold': fold, 'participants': int(holdout.size),
                             'threshold': threshold, 'auroc': roc_auc_score(y[holdout], held_out_scores)})
        if specificity_target is not None:
            fold_reports[-1]['inner_specificity'] = float(np.mean(negatives < threshold))

    tn, fp, fn, tp = map(int, confusion_matrix(y, predictions, labels=[0, 1]).ravel())
    return {
        'mean_outer_fold_auroc': float(np.mean([fold['auroc'] for fold in fold_reports])),
        'sensitivity': tp / (tp + fn),
        'specificity': tn / (tn + fp),
        'confusion_counts': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
        'folds': fold_reports,
    }, predictions


def audit(args):
    _, frozen, (texts, labels, lengths) = load_frozen(args)
    keep = lengths >= 10
    summary, _ = nested_evaluation(texts[keep], labels[keep], text_estimator)
    save_report(args.report, {
        'status': 'INTERNAL_AUDIT_EXTERNAL_TEST_PENDING',
        'corpus': 'MODMA',
        'target': TARGET,
        'source_model_sha256': frozen['model_sha256'],
        'usable_participants': int(keep.sum()),
        **summary,
        'method': 'Five outer participant folds. TF-IDF and logistic regression are fitted in each outer training fold. '
                  'The threshold is selected from four inner out-of-fold predictions. '
                  'Discrimination averages the outer fold AUROCs. Classification counts pool the outer held-out decisions. '
                  'This is an internal audit of the training procedure. The frozen model and threshold remain the external-test candidate.',
    })


def xlmr_embeddings(texts):
    import torch
    from transformers import AutoModel, AutoTokenizer

    options = {'revision': XLMR_REVISION, 'local_files_only': True}
    tokenizer = AutoTokenizer.from_pretrained(XLMR_MODEL, **options)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    encoder = AutoModel.from_pretrained(XLMR_MODEL, **options, use_safetensors=True,
                                        add_pooling_layer=False).to(device).eval()
    encoder.requires_grad_(False)
    width = XLMR_WINDOW - tokenizer.num_special_tokens_to_add(pair=False)
    total = np.zeros((len(texts), encoder.config.hidden_size), dtype=np.float64)
    counts = np.zeros(len(texts), dtype=np.int64)
    windows = []
    for index, text in enumerate(texts):
        tokens = tokenizer.encode(text, add_special_tokens=False, truncation=False, verbose=False)
        for start in range(0, len(tokens), width):
            chunk = tokens[start:start + width]
            input_ids = [tokenizer.bos_token_id, *chunk, tokenizer.eos_token_id]
            windows.append((index, input_ids, len(chunk)))
    print(f'Encoding {len(texts)} participants in {len(windows)} windows on {device}', flush=True)
    with torch.inference_mode():
        for offset in range(0, len(windows), XLMR_BATCH):
            batch = windows[offset:offset + XLMR_BATCH]
            inputs = tokenizer.pad({'input_ids': [ids for _, ids, _ in batch]},
                                   padding=True, padding_side='right', return_tensors='pt').to(device)
            hidden = encoder(**inputs).last_hidden_state
            for row, (index, _, count) in enumerate(batch):
                total[index] += hidden[row, 1:1 + count].sum(dim=0, dtype=torch.float32).cpu().numpy()
                counts[index] += count
    if (counts == 0).any() or not np.isfinite(total).all():
        raise ValueError('XLM-R yielded an empty or invalid participant representation')
    return total / counts[:, None], len(windows), str(device)


def paired_comparison(xlmr_correct, tfidf_correct):
    neither, tfidf_only, xlmr_only, both = map(
        int, confusion_matrix(xlmr_correct, tfidf_correct, labels=[False, True]).ravel())
    n = len(xlmr_correct)
    xlmr = (both + xlmr_only) / n
    tfidf = (both + tfidf_only) / n
    z = norm.ppf(0.975)

    def wilson(rate):
        scale = 1 + z**2 / n
        center = (rate + z**2 / (2 * n)) / scale
        radius = z * np.sqrt(rate * (1 - rate) / n + z**2 / (4 * n**2)) / scale
        return float(center - radius), float(center + radius)

    xlmr_low, xlmr_high = wilson(xlmr)
    tfidf_low, tfidf_high = wilson(tfidf)
    # Newcombe method 10 applies continuity correction only to positive phi.
    numerator = both * neither - xlmr_only * tfidf_only
    if numerator > 0:
        numerator = max(numerator - n / 2, 0)
    denominator = np.sqrt((both + xlmr_only) * (both + tfidf_only)
                          * (neither + xlmr_only) * (neither + tfidf_only))
    phi = numerator / denominator if denominator else 0
    lower = np.hypot(xlmr - xlmr_low - phi * (tfidf_high - tfidf),
                     np.sqrt(1 - phi**2) * (tfidf_high - tfidf))
    upper = np.hypot(xlmr_high - xlmr - phi * (tfidf - tfidf_low),
                     np.sqrt(1 - phi**2) * (tfidf - tfidf_low))
    delta = xlmr - tfidf
    discordant = xlmr_only + tfidf_only
    return {
        'both_correct': both, 'xlmr_only_correct': xlmr_only,
        'tfidf_only_correct': tfidf_only, 'neither_correct': neither,
        'wilson_95_ci': {'frozen_xlmr': [xlmr_low, xlmr_high], 'character_tfidf': [tfidf_low, tfidf_high]},
        'delta_xlmr_minus_tfidf': delta,
        'newcombe_method_10_95_ci': [float(delta - lower), float(delta + upper)],
        'mcnemar_exact_two_sided_p': binomtest(xlmr_only, discordant).pvalue if discordant else 1.0,
    }


def compare_xlmr(args):
    _, frozen, (texts, labels, lengths) = load_frozen(args)
    keep = lengths >= 10
    x, y = texts[keep], labels[keep]
    target = 0.80 if args.paired else None
    baseline, baseline_calls = nested_evaluation(x, y, text_estimator, specificity_target=target)
    embeddings, windows, device = xlmr_embeddings(x)
    xlmr, xlmr_calls = nested_evaluation(embeddings, y, lambda: LogisticRegression(
        max_iter=1000, solver='liblinear', random_state=0), specificity_target=target)
    report = {
        'status': 'INTERNAL_ARCHITECTURE_COMPARISON',
        'corpus': 'MODMA',
        'target': TARGET,
        'source_model_sha256': frozen['model_sha256'],
        'transcripts_sha256': frozen['transcripts_sha256'],
        'usable_participants': int(keep.sum()),
        'clinical_cases': int(y.sum()),
        'character_tfidf': baseline,
        'frozen_xlmr': xlmr,
        'xlmr': {'model': XLMR_MODEL, 'revision': XLMR_REVISION, 'window_tokens': XLMR_WINDOW,
                 'windows': windows, 'device': device, 'torch': version('torch'),
                 'transformers': version('transformers'), 'scikit_learn': version('scikit-learn')},
        'method': 'Identical nested participant folds and logistic regression settings. Frozen XLM-R embeds '
                  'all transcript tokens in non-overlapping windows, with a token-weighted mean excluding '
                  'padding and added special tokens. Thresholds are selected within the outer training folds. '
                  'The audit is internal to MODMA and does not replace the frozen external candidate.',
    }
    if args.paired:
        cases = y == 1
        report.update({
            'inner_specificity_target': target,
            'threshold_rule': 'Lowest representable threshold reaching the target on pooled inner out-of-fold scores.',
            'paired_sensitivity': paired_comparison(xlmr_calls[cases], baseline_calls[cases]),
            'paired_specificity': paired_comparison(~xlmr_calls[~cases], ~baseline_calls[~cases]),
            'inference_limit': 'Exploratory inference on held-out decisions. Overlapping training folds '
                               'introduce dependence not accounted for by these paired intervals or tests.',
        })
    save_report(args.report, report)


def evaluate(args):
    estimator, frozen, (development, _, _) = load_frozen(args)
    model_hash, threshold = frozen['model_sha256'], frozen['threshold']
    texts, labels, lengths, external, external_identity = load_rows(args.external, args.external_provenance, 'COAD')
    check_overlap(texts, development)
    eligible = lengths >= 10
    y = labels[eligible]
    if np.unique(y).size != 2:
        raise ValueError('Both outcomes are required among usable transcripts')
    scores = estimator.predict_proba(texts[eligible])[:, 1]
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
    auditing = stages.add_parser('audit', help='Run an internal nested evaluation without changing the frozen candidate')
    auditing.add_argument('--frozen', type=Path, default=ROOT / 'output/clinical/modma_development.json')
    auditing.add_argument('--report', type=Path, default=ROOT / 'output/clinical/modma_nested_audit.json')
    comparison = stages.add_parser('compare-xlmr', help='Compare frozen XLM-R with character TF-IDF on MODMA')
    comparison.add_argument('--frozen', type=Path, default=ROOT / 'output/clinical/modma_development.json')
    comparison.add_argument('--paired', action='store_true', help='Target 80% inner specificity and compare paired decisions')
    comparison.add_argument('--report', type=Path)
    testing = stages.add_parser('test')
    testing.add_argument('--frozen', type=Path, default=ROOT / 'output/clinical/modma_development.json')
    testing.add_argument('--external', type=Path, required=True)
    testing.add_argument('--external-provenance', type=Path, required=True)
    testing.add_argument('--report', type=Path, default=ROOT / 'output/clinical/coad_external.json')
    args = parser.parse_args()
    if args.stage == 'compare-xlmr' and args.report is None:
        filename = 'modma_xlmr_paired.json' if args.paired else 'modma_xlmr_comparison.json'
        args.report = ROOT / 'output/clinical' / filename
    if args.report.exists():
        parser.error('--report must be a new file')
    files = [args.development, args.development_provenance]
    if args.stage != 'train':
        files.append(args.frozen)
    if args.stage == 'test':
        files.extend([args.external, args.external_provenance])
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        parser.error('Missing required study files: ' + ', '.join(missing))
    {'train': develop, 'audit': audit, 'compare-xlmr': compare_xlmr, 'test': evaluate}[args.stage](args)
    print(args.report)


if __name__ == '__main__':
    main()
