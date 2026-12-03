"""Prepare a train-only crowd-enVENT extension of the frozen V2 release."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from shutil import copyfile
from urllib.request import urlopen
from zipfile import ZipFile

import numpy as np
import pandas as pd

from data.build_training_dataset import LABELS, ROOT, hash_text, jaccard, shingles, words

SOURCE = 'crowd-enVENT'
ARCHIVE_URL = 'https://www.romanklinger.de/data-sets/crowd-enVent2023.zip'
ARCHIVE_SHA256 = '61c22527795669a0556df8d7441d3a7bf13ef8b2266b0433881645e92bf885e6'
PAPER_URL = 'https://aclanthology.org/2023.cl-1.1/'
LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/'
ARCHIVE = ROOT / 'data/raw/crowd_envent/crowd-enVent2023.zip'
PARENT = ROOT / 'data/release/v2'
RELEASE = ROOT / 'data/release/v3'
TRAIN = 'train.parquet'
THRESHOLD = .90
PROMPT_TERMS = {
    'joy': 'happy|joy|joyful|joyous|glad|overjoyed|delighted|happiness',
    'sadness': 'sad|sadness|heartbroken',
    'anger': 'anger|angry|mad|furious',
    'fear': 'fear|fearful|afraid|scared|terrified|frightened',
    'surprise': 'surprise|surprised|astonished',
    'disgust': 'disgust|disgusted|revolted',
}
PREFIXES = {
    label: re.compile(
        rf'^\s*i\s+(?:felt|feel|was)\s+(?:(?:very|really|so)\s+)?(?:{terms})\s*'
        r'(?:when|because|that|if)\b\s*',
        re.IGNORECASE,
    )
    for label, terms in PROMPT_TERMS.items()
}


def metadata(path):
    return {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def read_source():
    if not ARCHIVE.exists():
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(ARCHIVE_URL, timeout=60) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != ARCHIVE_SHA256:
            raise ValueError('Unexpected crowd-enVENT archive version')
        ARCHIVE.write_bytes(content)
    if metadata(ARCHIVE)['sha256'] != ARCHIVE_SHA256:
        raise ValueError('Unexpected crowd-enVENT archive version')

    with ZipFile(ARCHIVE) as archive:
        license_text = archive.read('LICENSE.txt').decode('utf-8')
        if LICENSE_URL not in license_text or 'the files in corpus/' not in license_text:
            raise ValueError('Expected CC BY 4.0 corpus license is missing')
        with archive.open('corpus/crowd-enVent_generation.tsv') as source:
            original = pd.read_csv(source, sep='\t', dtype=str, usecols=[
                'text_id', 'prolific_id', 'generated_text', 'emotion',
            ], keep_default_na=False)
        with archive.open('corpus/crowd-enVent_validation.tsv') as source:
            rated = pd.read_csv(source, sep='\t', dtype=str, usecols=['text_id'], keep_default_na=False)
    if (len(original) != 6600 or not original['text_id'].is_unique or
            original[['text_id', 'prolific_id']].eq('').any().any()):
        raise ValueError('Unexpected source identifiers')
    rated_ids = set(rated['text_id'])
    if len(rated_ids) != 1200 or not rated_ids <= set(original['text_id']):
        raise ValueError('Unexpected reader-rated sample')
    rated_authors = set(original.loc[original['text_id'].isin(rated_ids), 'prolific_id'])
    return original, rated_ids, rated_authors


def clean_text(text, emotion):
    prefix = PREFIXES.get(emotion)
    return prefix.sub('', text, count=1).strip() if prefix else text.strip()


def candidate_rows(original, rated_ids, rated_authors):
    excluded = Counter()
    candidates = []
    for row in original.itertuples(index=False):
        if row.text_id in rated_ids:
            excluded['reader_rated_text'] += 1
        elif row.prolific_id in rated_authors:
            excluded['reader_rated_author'] += 1
        elif row.emotion not in LABELS:
            excluded['outside_six_labels'] += 1
        else:
            text = clean_text(row.generated_text, row.emotion)
            if len(words(text)) < 4:
                excluded['fewer_than_four_words'] += 1
                continue
            candidates.append((row.text_id, row.emotion, text, text != row.generated_text.strip()))
    return candidates, excluded


def filter_overlaps(candidates, protected_texts):
    """Exact/token-normalized equality and exhaustive possible 3-gram matches."""
    tokens = [tuple(words(text)) for _, _, text, _ in candidates]
    grams = [shingles(text) for _, _, text, _ in candidates]
    indexes = defaultdict(set)
    for index, keys in enumerate(grams):
        for key in keys:
            indexes[key].add(index)
    exact_hashes = set()
    token_keys = set()
    near_found = set()
    for text in protected_texts:
        exact_hashes.add(hash_text(text))
        token_keys.add(tuple(words(text)))
        protected = shingles(text)
        possible = set().union(*(indexes[key] for key in protected if key in indexes))
        for index in possible - near_found:
            other = grams[index]
            if min(len(protected), len(other)) >= THRESHOLD * max(len(protected), len(other)):
                if jaccard(protected, other) >= THRESHOLD:
                    near_found.add(index)

    kept = []
    kept_indexes = set()
    excluded = Counter()
    for index, candidate in enumerate(candidates):
        _, _, text, _ = candidate
        digest = hash_text(text)
        if digest in exact_hashes or tokens[index] in token_keys:
            excluded['exact_or_token_duplicate'] += 1
            continue
        if index in near_found:
            excluded['near_duplicate_protected'] += 1
            continue
        keys = grams[index]
        possible = set().union(*(indexes[key] for key in keys)) & kept_indexes
        if any(jaccard(keys, grams[other]) >= THRESHOLD for other in possible):
            excluded['near_duplicate_candidate'] += 1
            continue
        exact_hashes.add(digest)
        token_keys.add(tokens[index])
        kept_indexes.add(index)
        kept.append(candidate)
    return kept, excluded


def make_rows(candidates, dtypes):
    output = []
    for source_id, emotion, text, _ in candidates:
        digest = hash_text(text)
        output.append({
            'record_id': hashlib.sha256(f'{SOURCE}|{ARCHIVE_SHA256}|{source_id}'.encode()).hexdigest(),
            'text': text,
            'text_hash': digest,
            'near_group': digest,
            'source': SOURCE,
            'language': 'en',
            'original_split': 'generation_unreserved',
            'split': 'train',
            'source_row_id': source_id,
            'annotation_type': 'human_self_report',
            'license': 'CC-BY-4.0',
            'label_schema': 'crowd_envent_selected_emotion',
            'task': 'partial_multilabel',
            'dominant_label': None,
            'source_labels_json': json.dumps({'emotion': emotion, 'other_targets': 'unknown'}),
            'known_label_count': 1,
            **{f'label_{label}': 1 if label == emotion else -1 for label in LABELS},
        })
    return pd.DataFrame(output, columns=dtypes.index).astype(dtypes.to_dict())


def verify_v3():
    manifest = read_json(RELEASE / 'manifest.json')
    parent_manifest = read_json(PARENT / 'manifest.json')
    if metadata(PARENT / 'manifest.json')['sha256'] != manifest['parent_manifest_sha256']:
        raise ValueError('V2 manifest changed')
    for name, expected in manifest['files'].items():
        if metadata(RELEASE / name) != expected:
            raise ValueError(f'Integrity check failed for V3 {name}')
        if name != TRAIN and expected != parent_manifest['files'][name]:
            raise ValueError(f'Parent holdout or augmentation changed in {name}')
    parent = pd.read_parquet(PARENT / TRAIN)
    train = pd.read_parquet(RELEASE / TRAIN)
    pd.testing.assert_frame_equal(parent, train.iloc[:len(parent)].reset_index(drop=True))
    added = train.iloc[len(parent):]
    labels = added[[f'label_{label}' for label in LABELS]].to_numpy()
    if (not train['record_id'].is_unique or not train['text_hash'].is_unique or
            not np.isin(labels, [-1, 1]).all() or
            not ((labels == 1).sum(axis=1) == 1).all() or
            not added['split'].eq('train').all() or
            not added['source'].eq(SOURCE).all() or not added['language'].eq('en').all() or
            len(added) != manifest['new_training_rows']):
        raise ValueError('Invalid V3 training records')
    original, _, rated_authors = read_source()
    source_rows = original.set_index('text_id').loc[added['source_row_id']]
    source_labels = source_rows['emotion'].tolist()
    if set(source_rows['prolific_id']) & rated_authors:
        raise ValueError('Reserved writers appear in V3 training')
    if [LABELS[index] for index in labels.argmax(axis=1)] != source_labels:
        raise ValueError('Training labels differ from the source')
    source_texts = [
        clean_text(text, emotion)
        for text, emotion in zip(source_rows['generated_text'], source_labels)
    ]
    if added['text'].tolist() != source_texts:
        raise ValueError('V3 training text differs from its source transformation')
    print(f"V3 verified: {len(train)} training rows, including {len(added)} crowd-enVENT entries.", flush=True)


def build():
    manifest_path = RELEASE / 'manifest.json'
    if manifest_path.exists():
        raise FileExistsError('V3 is already prepared. Use --verify to check its artifacts.')
    parent = read_json(PARENT / 'manifest.json')
    for name, expected in parent['files'].items():
        if metadata(PARENT / name) != expected:
            raise ValueError(f'Frozen V2 file changed: {name}')

    original, rated_ids, rated_authors = read_source()
    candidates, excluded = candidate_rows(original, rated_ids, rated_authors)
    print(f'{len(candidates)} compatible candidates; checking overlap with V2 and reserved source rows.', flush=True)
    train = pd.read_parquet(PARENT / TRAIN)
    protected = train['text'].tolist()
    for name in parent['files']:
        if name not in {TRAIN, 'fresh_french_test.parquet'}:
            protected.extend(pd.read_parquet(PARENT / name, columns=['text'])['text'])
    # V2 test already contains the standalone fresh French test.
    reserved = original[original['prolific_id'].isin(rated_authors)]
    for row in reserved.itertuples(index=False):
        protected.extend((row.generated_text, clean_text(row.generated_text, row.emotion)))
    accepted, overlaps = filter_overlaps(candidates, protected)
    excluded.update(overlaps)
    if not accepted or len(accepted) + sum(excluded.values()) != len(original):
        raise ValueError('Inconsistent source accounting')
    added = make_rows(accepted, train.dtypes)
    combined = pd.concat([train, added], ignore_index=True)
    if not combined['record_id'].is_unique:
        raise ValueError('Duplicate record IDs')

    RELEASE.mkdir(parents=True, exist_ok=True)
    combined.to_parquet(RELEASE / TRAIN, index=False)
    for name in parent['files']:
        if name != TRAIN:
            copyfile(PARENT / name, RELEASE / name)
    provenance = {
        'source': SOURCE,
        'archive': ARCHIVE_URL,
        'archive_sha256': ARCHIVE_SHA256,
        'paper': PAPER_URL,
        'citation': 'Enrica Troiano, Laura Oberländer and Roman Klinger (2023). Dimensional Modeling of Emotions in Text with Appraisal Theories. Computational Linguistics 49(1), 1–72.',
        'license': 'CC BY 4.0 for the corpus, according to LICENSE.txt in the author archive',
        'license_url': LICENSE_URL,
        'origin': 'English accounts of events participants experienced, written in response to emotion prompts.',
        'training_input': 'Writer event description; exact leading prompted first-person emotion phrases are removed where detected.',
        'supervision': 'The selected emotion is positive. The other five labels are unknown. Prior-emotion ratings and other metadata are excluded.',
        'limitations': 'Prompted event accounts do not establish diary-domain performance. Labels are self-reports and sample selection is guided by emotion prompts.',
    }
    save_json(RELEASE / 'SOURCES_NEW.json', provenance)
    manifest = {
        'version': 'v3',
        'date': '2026-11-30',
        'status': 'TRAINING_DATA_PREPARED',
        'parent': 'v2',
        'parent_manifest_sha256': metadata(PARENT / 'manifest.json')['sha256'],
        'files': {name: metadata(RELEASE / name) for name in parent['files']},
        'core_by_split': {**parent['core_by_split'], 'train': len(combined)},
        'weak_french_train_only_rows': parent['weak_french_train_only_rows'],
        'source_rows': len(original),
        'source_reader_rated_rows': len(rated_ids),
        'source_reader_rated_writers': len(rated_authors),
        'new_training_rows': len(accepted),
        'new_training_label_counts': dict(sorted(Counter(item[1] for item in accepted).items())),
        'cleaned_prompt_prefixes_in_training': sum(item[3] for item in accepted),
        'excluded': dict(sorted(excluded.items())),
        'deduplication': 'NFKC/case/space equality; token equality; exhaustive 3-gram Jaccard ≥ 0.90 when both texts have at least eight words.',
        'validation_protocol': 'V2 validation, test and augmentation Parquet files are byte-identical. No reader-rated source writer was used for training.',
        'trained': False,
    }
    save_json(manifest_path, manifest)
    verify_v3()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    (verify_v3 if args.verify else build)()
