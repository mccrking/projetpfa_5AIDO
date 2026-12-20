"""Offline research benchmark on the Italian Androids spontaneous interviews."""
import argparse
from collections import Counter
import csv
import hashlib
from io import BytesIO, StringIO
import json
from math import gcd, isfinite
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from scipy.stats import binomtest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, balanced_accuracy_score, confusion_matrix, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/raw/clinical_androids'
SOURCE_BYTES = 3_686_564_498
PREFIX = 'Androids-Corpus/'
SAMPLING_RATE = 16_000
CHUNK_SECONDS = 25
WHISPER = 'openai/whisper-base'
REVISION = 'e37978b90ca9030d5170a5c07aadb050351a65bb'
SESSION = re.compile(r'^\d{2}_([CP])[MF]\d{2}_[1-4X]$', re.IGNORECASE)


def csv_rows(archive, name):
    return list(csv.reader(StringIO(archive.read(PREFIX + name).decode('utf-8-sig'))))


def load_interviews(archive):
    rows = csv_rows(archive, 'fold-lists.csv')
    if rows[0][7] != 'Interview' or rows[1][7:12] != [f'fold{i}' for i in range(1, 6)]:
        raise ValueError('Unexpected Androids interview fold format')
    folds = {}
    for row in rows[2:]:
        for fold, value in enumerate(row[7:12], start=1):
            key = value.strip().strip("'")
            if not key:
                continue
            if key in folds or not SESSION.fullmatch(key):
                raise ValueError('Invalid or repeated participant in fold lists')
            folds[key] = fold
    intervals = {}
    for key, *fields in csv_rows(archive, 'interview_timedata.csv'):
        values = [float(value) for value in fields if value.strip()]
        turns = list(zip(values[::2], values[1::2]))
        if (key in intervals or not turns or len(values) % 2 or
                any(not isfinite(a) or not isfinite(b) or not 0 <= a < b for a, b in turns) or
                any(a2 < b for (_, b), (a2, _) in zip(turns, turns[1:]))):
            raise ValueError('Invalid participant turn boundaries')
        intervals[key] = turns
    paths = {}
    for name in archive.namelist():
        if name.startswith(PREFIX + 'Interview-Task/audio/') and name.lower().endswith('.wav'):
            key = Path(name).stem
            if key in paths or not SESSION.fullmatch(key):
                raise ValueError('Invalid or repeated interview audio entry')
            expected = 'PT' if SESSION.fullmatch(key)[1].upper() == 'P' else 'HC'
            if name.split('/')[-2] != expected:
                raise ValueError('Audio directory disagrees with the source label')
            paths[key] = name
    if len(folds) != 116 or folds.keys() != intervals.keys() or folds.keys() != paths.keys():
        raise ValueError('Interview audio, folds and turn timestamps must agree on 116 participants')
    return [(key, folds[key], paths[key], intervals[key]) for key in sorted(folds)]


def patient_audio(archive, path, turns):
    sample_rate, waveform = wavfile.read(BytesIO(archive.read(path)))
    if turns[-1][1] > len(waveform) / sample_rate + 0.025:
        raise ValueError('A participant turn extends beyond the recording')
    samples = np.concatenate([waveform[round(a * sample_rate):round(b * sample_rate)] for a, b in turns])
    return normalize_audio(samples, sample_rate)


def normalize_audio(samples, sample_rate):
    audio = samples.astype(np.float32)
    if samples.dtype.kind == 'i':
        audio /= float(-np.iinfo(samples.dtype).min)
    elif samples.dtype.kind == 'u':
        midpoint = (np.iinfo(samples.dtype).max + 1) / 2
        audio = (audio - midpoint) / midpoint
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    if audio.ndim != 1 or not np.isfinite(audio).all() or not np.any(audio):
        raise ValueError('Invalid or silent participant audio')
    factor = gcd(sample_rate, SAMPLING_RATE)
    return resample_poly(audio, SAMPLING_RATE // factor, sample_rate // factor)


def transcriber(language='it'):
    print('Loading the local Whisper checkpoint', flush=True)
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    torch.set_num_threads(4)
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    dtype = torch.float16 if device.type == 'cuda' else torch.float32
    processor = WhisperProcessor.from_pretrained(WHISPER, revision=REVISION, local_files_only=True)
    model = WhisperForConditionalGeneration.from_pretrained(
        WHISPER, revision=REVISION, local_files_only=True, use_safetensors=True, dtype=dtype,
    ).to(device).eval()
    print(f'Offline ASR device: {device}', flush=True)

    def transcribe(audio):
        width = SAMPLING_RATE * CHUNK_SECONDS
        chunks = [audio[i:i + width] for i in range(0, len(audio), width)]
        text = []
        with torch.inference_mode():
            for start in range(0, len(chunks), 8):
                batch = processor(
                    chunks[start:start + 8], sampling_rate=SAMPLING_RATE,
                    return_attention_mask=True, return_tensors='pt',
                )
                tokens = model.generate(
                    batch.input_features.to(device=device, dtype=dtype),
                    attention_mask=batch.attention_mask.to(device),
                    language=language, task='transcribe', max_new_tokens=256,
                )
                text.extend(processor.batch_decode(tokens, skip_special_tokens=True))
        return ' '.join(' '.join(text).split())

    return transcribe


def collect(archive, interviews, cache):
    transcribe = None
    records = []
    cache.mkdir(parents=True, exist_ok=True)
    for index, (key, fold, path, turns) in enumerate(interviews, start=1):
        local = cache / f'{index:03}.json'
        if local.is_file():
            text = json.loads(local.read_text(encoding='utf-8'))
        else:
            if transcribe is None:
                transcribe = transcriber()
            text = transcribe(patient_audio(archive, path, turns))
            temporary = local.with_suffix('.partial')
            temporary.write_text(json.dumps(text, ensure_ascii=False), encoding='utf-8')
            temporary.replace(local)
        target = int(SESSION.fullmatch(key)[1].upper() == 'P')
        records.append((fold, target, text))
        if index % 10 == 0 or index == len(interviews):
            print(f'Transcription: {index}/{len(interviews)} interviews', flush=True)
    return records


def metrics(labels, scores, *, threshold=0.5):
    decisions = scores >= threshold
    tn, fp, fn, tp = map(int, confusion_matrix(labels, decisions, labels=[0, 1]).ravel())
    sensitivity = binomtest(tp, tp + fn).proportion_ci()
    specificity = binomtest(tn, tn + fp).proportion_ci()
    return {
        'auroc': roc_auc_score(labels, scores),
        'average_precision': average_precision_score(labels, scores),
        'balanced_accuracy': balanced_accuracy_score(labels, decisions),
        'confusion_counts': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
        'sensitivity_exact_95_ci': [sensitivity.low, sensitivity.high],
        'specificity_exact_95_ci': [specificity.low, specificity.high],
    }


def benchmark(records):
    kept = [(fold, target, text) for fold, target, text in records if len(text.split()) >= 5]
    hashes = [hashlib.sha256(text.casefold().encode()).hexdigest() for _, _, text in kept]
    if len(set(hashes)) != len(kept):
        raise ValueError('Duplicate participant transcripts require review before evaluation')
    folds = np.array([r[0] for r in kept])
    labels = np.array([r[1] for r in kept])
    text = np.array([r[2] for r in kept], dtype=object)
    lengths = np.array([len(value.split()) for value in text]).reshape(-1, 1)
    models = {
        'text': (text, make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
            LogisticRegression(max_iter=1000),
        )),
        'length_only': (lengths, make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))),
    }
    results = []
    for fold in sorted({r[0] for r in records}):
        test = folds == fold
        if np.unique(labels[test]).size != 2 or np.unique(labels[~test]).size != 2:
            raise ValueError('Both groups must be present in each official test fold and its training set')
        scores = {}
        for name, (features, estimator) in models.items():
            estimator.fit(features[~test], labels[~test])
            scores[name] = metrics(labels[test], estimator.predict_proba(features[test])[:, 1])
        results.append({'fold': int(fold), 'test_count': int(test.sum()), 'models': scores})
    return {
        'interviews': len(records),
        'evaluated': len(kept),
        'excluded_short_by_label': dict(Counter(target for _, target, text in records if len(text.split()) < 5)),
        'folds': results,
        'mean_fold_metrics': {
            name: {
                metric: float(np.mean([row['models'][name][metric] for row in results]))
                for metric in ('auroc', 'average_precision', 'balanced_accuracy')
            }
            for name in models
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=RAW / 'Androids-Corpus.zip')
    parser.add_argument('--report', type=Path, default=ROOT / 'output/clinical/androids_text.json')
    parser.add_argument('--check', action='store_true', help='Validate the archive, labels and official folds only')
    args = parser.parse_args()
    if args.archive.stat().st_size != SOURCE_BYTES:
        raise ValueError('The original Androids archive is missing or incomplete')
    with ZipFile(args.archive) as archive:
        interviews = load_interviews(archive)
        counts = Counter(
            (fold, SESSION.fullmatch(key)[1].upper()) for key, fold, _, _ in interviews
        )
        print(f'Verified interview participant counts by official fold: {dict(sorted(counts.items()))}', flush=True)
        if args.check:
            return
        with args.archive.open('rb') as handle:
            fingerprint = hashlib.file_digest(handle, 'sha256').hexdigest()
        cache_key = hashlib.sha256(f'{fingerprint}:{REVISION}:turns25-v1'.encode()).hexdigest()
        cache = RAW / 'offline_text' / cache_key
        records = collect(archive, interviews, cache)
    report = {
        'status': 'EXPLORATORY_RESEARCH_ONLY',
        'source': 'https://github.com/androidscorpus/data',
        'paper': 'https://www.isca-archive.org/interspeech_2023/tao23_interspeech.html',
        'archive_sha256': fingerprint,
        'asr': {'model': WHISPER, 'revision': REVISION, 'language': 'it', 'performed_locally': True},
        'target': 'Source patient group with a depressive condition diagnosed by psychiatrists versus controls.',
        'evaluation': 'Original five participant folds, participant speech only, fixed research threshold 0.5.',
        'limitations': [
            'Positive classes include multiple depressive conditions. The task is not specific to major depression.',
            'One selected Italian clinical corpus, no independent cohort or application validation.',
            'ASR output can contain errors. The report contains only aggregate metrics.',
        ],
        **benchmark(records),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    print(f'Exploratory benchmark complete. Aggregate report: {args.report}', flush=True)


if __name__ == '__main__':
    main()
