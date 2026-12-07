"""Extend the frozen V3 training data with the published ArPanEmo comments."""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

import pandas as pd

from data.build_crowd_envent_v3 import TRAIN, filter_overlaps, metadata, read_json, save_json
from data.build_training_dataset import LABELS, ROOT, hash_text

PARENT = ROOT / 'data/release/v3'
RELEASE = ROOT / 'data/release/v4'
SOURCE = 'ArPanEmo'
SOURCE_URL = 'https://data.mendeley.com/datasets/d9yy8w52ns/2'
ARCHIVE_URL = (
    'https://data.mendeley.com/public-files/datasets/d9yy8w52ns/files/'
    '174f8091-15db-42c5-a027-120531969e8e/file_downloaded'
)
ARCHIVE = ROOT / 'data/raw/arpanemo/ArPanEmo-v2.zip'
ARCHIVE_SHA256 = 'c254db930e9522a7e2f20927a075ae17f0933d4173091cf2235c5c36ebed1c88'
ARABIC_LETTER = re.compile(r'[\u0621-\u063a\u0641-\u064a]')
CONTACT = re.compile(r'https?://|www\.|@|\d{8,}', re.IGNORECASE)
LABEL_MAP = {label: label for label in LABELS if label != 'joy'} | {'happiness': 'joy'}


def source_splits():
    if not ARCHIVE.exists():
        with urlopen(ARCHIVE_URL, timeout=60) as response:
            payload = response.read()
        if hashlib.sha256(payload).hexdigest() != ARCHIVE_SHA256:
            raise ValueError('Downloaded ArPanEmo archive does not match Mendeley SHA-256')
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVE.write_bytes(payload)
    if metadata(ARCHIVE)['sha256'] != ARCHIVE_SHA256:
        raise ValueError('Local ArPanEmo archive does not match Mendeley SHA-256')

    splits = {}
    with ZipFile(ARCHIVE) as archive:
        for split, size in [('train', 8901), ('test', 2227)]:
            with archive.open(f'ArPanEmo/ArPanEmo_{split}.csv') as handle:
                reader = csv.reader(io.TextIOWrapper(handle, encoding='utf-8-sig'))
                if next(reader) != ['number', 'post', 'label']:
                    raise ValueError(f'Unexpected ArPanEmo header in {split}')
                rows = [tuple(field.strip() for field in row) for row in reader]
            if len(rows) != size or any(len(row) != 3 for row in rows):
                raise ValueError(f'Unexpected ArPanEmo row count or schema in {split}')
            splits[split] = rows
    return splits


def prepare_rows(parent_train, parent_files):
    splits = source_splits()
    candidates = []
    excluded = Counter()
    for row_number, (number, text, label) in enumerate(splits['train'], start=2):
        if number != '0':
            excluded['tweet_text_not_published'] += 1
        elif label not in LABEL_MAP:
            excluded['label_outside_project_schema'] += 1
        elif not ARABIC_LETTER.search(text) or CONTACT.search(text):
            excluded['no_arabic_letters_or_contact_pattern'] += 1
        else:
            candidates.append((str(row_number), label, text, False))

    protected = parent_train['text'].tolist()
    for name in parent_files:
        if name != TRAIN:
            protected.extend(pd.read_parquet(PARENT / name, columns=['text'])['text'])
    protected.extend(text for number, text, _ in splits['test'] if number == '0' and text)
    accepted, overlap_counts = filter_overlaps(candidates, protected)
    excluded.update(overlap_counts)
    if not accepted or len(accepted) + sum(excluded.values()) != len(splits['train']):
        raise ValueError('Inconsistent ArPanEmo source accounting')

    rows = []
    for row_id, original_label, text, _ in accepted:
        label = LABEL_MAP[original_label]
        digest = hash_text(text)
        rows.append({
            'record_id': hashlib.sha256(f'{SOURCE}|{ARCHIVE_SHA256}|{row_id}'.encode()).hexdigest(),
            'text': text,
            'text_hash': digest,
            'near_group': digest,
            'source': SOURCE,
            'language': 'ar',
            'original_split': 'train',
            'split': 'train',
            'source_row_id': row_id,
            'annotation_type': 'human_annotated',
            'license': 'CC-BY-4.0',
            'label_schema': 'arpanemo_selected_emotion',
            'task': 'partial_multilabel',
            'dominant_label': None,
            'source_labels_json': json.dumps({'emotion': original_label, 'other_targets': 'unknown'}),
            'known_label_count': 1,
            **{f'label_{target}': 1 if target == label else -1 for target in LABELS},
        })
    added = pd.DataFrame(rows, columns=parent_train.columns).astype(parent_train.dtypes.to_dict())
    counts = {
        'source_train_rows': len(splits['train']),
        'source_test_rows_reserved': len(splits['test']),
        'source_test_comments_checked_for_overlap': sum(
            number == '0' and bool(text) for number, text, _ in splits['test']
        ),
        'new_training_rows': len(added),
        'new_training_label_counts': {label: int(added[f'label_{label}'].eq(1).sum()) for label in LABELS},
        'excluded_from_source_train': dict(sorted(excluded.items())),
    }
    return added, counts


def check_release(path, parent, expected_train, counts):
    manifest = read_json(path / 'manifest.json')
    if manifest['parent_manifest_sha256'] != metadata(PARENT / 'manifest.json')['sha256']:
        raise ValueError('V3 manifest changed')
    if manifest['source_counts'] != counts or manifest['core_by_split']['train'] != len(expected_train):
        raise ValueError('V4 row counts do not match the source')
    for name, expected in parent['files'].items():
        actual = metadata(path / name)
        if actual != manifest['files'][name] or (name != TRAIN and actual != expected):
            raise ValueError(f'Incorrect V4 file: {name}')
    pd.testing.assert_frame_equal(pd.read_parquet(path / TRAIN), expected_train)


def run(verify):
    if not verify and RELEASE.exists():
        raise FileExistsError('V4 already exists. Use --verify to check its artifacts.')
    parent_manifest = PARENT / 'manifest.json'
    parent = read_json(parent_manifest)
    for name, expected in parent['files'].items():
        if metadata(PARENT / name) != expected:
            raise ValueError(f'Frozen V3 file changed: {name}')

    train = pd.read_parquet(PARENT / TRAIN)
    added, counts = prepare_rows(train, parent['files'])
    combined = pd.concat([train, added], ignore_index=True)
    if not combined['record_id'].is_unique or not combined['text_hash'].is_unique:
        raise ValueError('Duplicate records in combined training data')

    if verify:
        check_release(RELEASE, parent, combined, counts)
    else:
        with TemporaryDirectory(prefix='build-v4-', dir=RELEASE.parent) as staging:
            path = Path(staging) / 'v4'
            path.mkdir()
            combined.to_parquet(path / TRAIN, index=False)
            for name in parent['files']:
                if name != TRAIN:
                    copyfile(PARENT / name, path / name)
            save_json(path / 'SOURCES_NEW.json', {
                'source': SOURCE,
                'release': SOURCE_URL,
                'doi': '10.17632/d9yy8w52ns.2',
                'author': 'Maha Jarallah Althobaiti',
                'archive': ARCHIVE_URL,
                'archive_sha256': ARCHIVE_SHA256,
                'paper': 'https://pmc.ncbi.nlm.nih.gov/articles/PMC10654532/',
                'license': 'CC BY 4.0',
                'license_url': 'https://creativecommons.org/licenses/by/4.0/',
                'origin': 'Manually annotated online comments on COVID-19. The corpus focuses on Saudi Arabic.',
                'training_input': 'Published YouTube and newspaper comments from the corrected official training file. '
                                  'Trimmed outer whitespace and excluded rows containing URL or contact patterns.',
                'supervision': 'Map happiness to joy and keep the five other matching source categories. '
                               'Only the annotated emotion is positive. All other targets are unknown.',
                'source_row_id': 'One-based CSV record number, with the header at record 1.',
                'limitations': 'The source topics and dialect are narrow. '
                               'The data do not establish performance on diaries or Moroccan Darija.',
            })
            save_json(path / 'manifest.json', {
                'version': 'v4',
                'date': '2026-11-30',
                'status': 'TRAINING_DATA_PREPARED',
                'parent': 'v3',
                'parent_manifest_sha256': metadata(parent_manifest)['sha256'],
                'files': {name: metadata(path / name) for name in parent['files']},
                'core_by_split': {**parent['core_by_split'], 'train': len(combined)},
                'weak_french_train_only_rows': parent['weak_french_train_only_rows'],
                'new_training_rows': len(added),
                'source_counts': counts,
                'deduplication': parent['deduplication'],
                'validation_protocol': 'V3 validation, test and augmentation files are byte-identical. '
                                       'Published ArPanEmo test comments are excluded and checked for overlap.',
                'trained': False,
            })
            check_release(path, parent, combined, counts)
            path.rename(RELEASE)
    print(f'V4 verified: {len(combined)} training rows, including {len(added)} ArPanEmo comments.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    run(parser.parse_args().verify)
