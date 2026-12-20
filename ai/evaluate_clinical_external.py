"""Evaluate the frozen Androids research candidate on a separate local cohort."""
import argparse
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import brier_score_loss

from ai.study_clinical_transcripts import RAW, ROOT, metrics
from ai.train_clinical_transcripts import DEFAULT_RUN, development_data

FIELDS = {'participant_id', 'text', 'clinical_label'}
PROVENANCE = ('source', 'reference_method', 'independence_evidence', 'use_authorization')


def read_cohort(csv_path, provenance_path, *, language='it', target='clinician_assessed_depressive_condition'):
    provenance = json.loads(provenance_path.read_text(encoding='utf-8'))
    if not isinstance(provenance, dict) or any(
        not isinstance(provenance.get(key), str) or not provenance[key].strip()
        for key in PROVENANCE
    ):
        raise ValueError('Document the source, clinical reference, participant independence and authorized use')
    if (provenance.get('language') != language or provenance.get('population') != 'adults'
            or provenance.get('input_format') != 'patient_interview_transcript'
            or provenance.get('target') != target):
        raise ValueError(f'This protocol expects adult {language} interview transcripts for {target}')
    with csv_path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or len(reader.fieldnames) != len(FIELDS) or set(reader.fieldnames) != FIELDS:
            raise ValueError('Expected columns: participant_id,text,clinical_label')
        rows = list(reader)

    ids = set()
    texts, labels = [], []
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError('Malformed participant row')
        identifier = row['participant_id'].strip()
        if not identifier or identifier in ids:
            raise ValueError('Use one row per unique pseudonymized participant')
        ids.add(identifier)
        label = row['clinical_label'].strip()
        if label not in {'0', '1'}:
            raise ValueError('A clinical reference label is required for every participant')
        texts.append(' '.join(row['text'].split()))
        labels.append(int(label))
    return texts, np.asarray(labels, dtype=int), provenance


def check_overlap(texts, development_texts):
    development = {' '.join(text.casefold().split()) for text in development_texts}
    nonempty = [text.casefold() for text in texts if text]
    if len(nonempty) != len(set(nonempty)):
        raise ValueError('There are duplicate external participant transcripts')
    if development.intersection(nonempty):
        raise ValueError('A transcript matches the development cohort')


def load_frozen_candidate():
    development = json.loads((DEFAULT_RUN / 'development.json').read_text(encoding='utf-8'))
    if development['scikit_learn_version'] != version('scikit-learn'):
        raise ValueError('Use the same scikit-learn version as the frozen candidate')
    model_path = (ROOT / development['local_model_path']).resolve()
    if not model_path.is_relative_to((RAW / 'models').resolve()):
        raise ValueError('Load the trusted model from the local training directory')
    if hashlib.sha256(model_path.read_bytes()).hexdigest() != development['model_sha256']:
        raise ValueError('Model fingerprint differs from the development report')
    saved = joblib.load(model_path)
    threshold = development['selected_candidate_development_at_selected_cutoff']['threshold']
    if saved['threshold'] != threshold:
        raise ValueError('Model threshold differs from the development report')
    return development, saved['estimator'], threshold


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true', help='Verify the frozen model without patient data')
    parser.add_argument('--cohort', type=Path)
    parser.add_argument('--provenance', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    inputs = (args.cohort, args.provenance, args.report)
    if args.preflight:
        if any(value is not None for value in inputs):
            parser.error('--preflight runs without cohort or report arguments')
        development, _, threshold = load_frozen_candidate()
        print(json.dumps({
            'status': 'TECHNICAL_PREFLIGHT_PASSED',
            'study_status': development['status'],
            'model_sha256': development['model_sha256'],
            'input': development['input'],
            'threshold': threshold,
        }, indent=2))
        return
    if any(value is None for value in inputs):
        parser.error('External evaluation requires --cohort, --provenance and --report')
    if args.report.exists():
        raise FileExistsError('Choose a new path to retain the existing report')
    texts, labels, provenance = read_cohort(args.cohort, args.provenance)
    development, estimator, threshold = load_frozen_candidate()
    development_texts, _, _, archive_hash, transcript_hash = development_data(RAW / 'Androids-Corpus.zip')
    if (archive_hash, transcript_hash) != (development['archive_sha256'], development['transcript_set_sha256']):
        raise ValueError('The development corpus differs from the frozen run')
    check_overlap(texts, development_texts)

    eligible = np.array([len(text.split()) >= 5 for text in texts], dtype=bool)
    eligible_labels = labels[eligible]
    if np.unique(eligible_labels).size != 2:
        raise ValueError('The evaluable cohort must include both clinical outcomes')
    scores = estimator.predict_proba(np.asarray(texts, dtype=object)[eligible])[:, 1]
    report = {
        'status': 'EXTERNAL_RESEARCH_EVALUATION',
        'cohort': {key: provenance[key] for key in (*PROVENANCE, 'language', 'population', 'input_format', 'target')},
        'cohort_sha256': hashlib.sha256(args.cohort.read_bytes()).hexdigest(),
        'model_sha256': development['model_sha256'],
        'participants': len(labels),
        'clinical_positive': int(labels.sum()),
        'evaluable': int(eligible.sum()),
        'coverage': float(eligible.mean()),
        'clinical_positive_without_usable_text': int(labels[~eligible].sum()),
        'clinical_negative_without_usable_text': int((labels[~eligible] == 0).sum()),
        'brier_score': brier_score_loss(eligible_labels, scores),
        'primary': {'threshold': threshold, **metrics(eligible_labels, scores, threshold=threshold)},
        'comparison': {'threshold': 0.5, **metrics(eligible_labels, scores, threshold=0.5)},
        'method': 'Frozen estimator and fixed thresholds. Exact transcript matching supplements the documented '
                  'independence check. Results are aggregate and for research only.',
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x', encoding='utf-8') as handle:
        json.dump(report, handle, indent=2, allow_nan=False)
        handle.write('\n')
    print(f'External research evaluation completed on {report["evaluable"]} participants. Report: {args.report}')


if __name__ == '__main__':
    main()
