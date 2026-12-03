"""Extend V4 with the human-annotated emotional Darija transcripts in MDER-MA."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd

from data.build_crowd_envent_v3 import TRAIN, metadata, read_json, save_json
from data.build_training_dataset import LABELS, ROOT, hash_text

PARENT = ROOT / 'data/release/v4'
RELEASE = ROOT / 'data/release/v5'
EXPORT = ROOT / 'output/data/mder-ma-darija.zip'
EXPORT_SHA256 = '479552f48827ddcb2fe55b24cbf4bff7f28e9ae861bdf916549eaf7554356515'
SOURCE = 'MDER-MA'
EMOTIONS = {'joy', 'sadness', 'anger'}


def load_export(parent_fingerprint):
    payload = EXPORT.read_bytes()
    if hashlib.sha256(payload).hexdigest() != EXPORT_SHA256:
        raise ValueError('MDER-MA export changed')
    with ZipFile(BytesIO(payload)) as archive:
        source = json.loads(archive.read('manifest.json'))
        if source['v4_reference_manifest_sha256'] != parent_fingerprint:
            raise ValueError('The MDER-MA export was checked against a different parent')
        payloads = {split: archive.read(f'{split}.csv') for split in ('train', 'validation', 'test')}
    for split, data in payloads.items():
        if hashlib.sha256(data).hexdigest() != source['splits'][split]['sha256']:
            raise ValueError(f'MDER-MA {split} export hash mismatch')
    train = pd.read_csv(BytesIO(payloads['train']), dtype={'source_record': str}, keep_default_na=False)
    if (len(train) != source['splits']['train']['exported_rows']
            or not train['source_record'].is_unique
            or not train['split'].eq('train').all()
            or not train['language'].eq('ary').all()
            or not set(train['emotion']) <= EMOTIONS | {'neutral'}):
        raise ValueError('Invalid MDER-MA training rows')
    return train, source


def extend_training(parent_train, source_train):
    selected = source_train[source_train['emotion'].isin(EMOTIONS)]
    rows = []
    for row in selected.itertuples(index=False):
        digest = hash_text(row.text)
        rows.append({
            'record_id': hashlib.sha256(f'{SOURCE}|{EXPORT_SHA256}|{row.source_record}'.encode()).hexdigest(),
            'text': row.text,
            'text_hash': digest,
            'near_group': digest,
            'source': SOURCE,
            'language': 'ary',
            'original_split': 'train',
            'split': 'train',
            'source_row_id': row.source_record,
            'annotation_type': 'human_annotated',
            'license': 'CC-BY-4.0',
            'label_schema': 'mder_ma_clip_emotion',
            'task': 'partial_multilabel',
            'dominant_label': None,
            'source_labels_json': json.dumps({'emotion': row.emotion, 'other_targets': 'unknown'}),
            'known_label_count': 1,
            **{f'label_{label}': 1 if label == row.emotion else -1 for label in LABELS},
        })
    added = pd.DataFrame(rows, columns=parent_train.columns).astype(parent_train.dtypes.to_dict())
    combined = pd.concat([parent_train, added], ignore_index=True)
    if not combined['record_id'].is_unique or not combined['text_hash'].is_unique:
        raise ValueError('Duplicate training records in V5')
    return combined, {str(k): int(v) for k, v in selected['emotion'].value_counts().items()}


def check_release(folder, parent, combined):
    manifest = read_json(folder / 'manifest.json')
    if manifest['parent_manifest_sha256'] != metadata(PARENT / 'manifest.json')['sha256']:
        raise ValueError('V4 manifest mismatch')
    for name, expected in parent['files'].items():
        actual = metadata(folder / name)
        if actual != manifest['files'][name] or (name != TRAIN and actual != expected):
            raise ValueError(f'V5 fingerprint mismatch: {name}')
    pd.testing.assert_frame_equal(pd.read_parquet(folder / TRAIN), combined)


def run(verify):
    if not verify and RELEASE.exists():
        raise FileExistsError('V5 already exists. Use --verify to check the release.')
    fingerprint = metadata(PARENT / 'manifest.json')['sha256']
    parent = read_json(PARENT / 'manifest.json')
    for name, expected in parent['files'].items():
        if metadata(PARENT / name) != expected:
            raise ValueError(f'Frozen V4 file changed: {name}')
    source_train, provenance = load_export(fingerprint)
    train = pd.read_parquet(PARENT / TRAIN)
    combined, label_counts = extend_training(train, source_train)
    added_rows = len(combined) - len(train)

    if verify:
        check_release(RELEASE, parent, combined)
    else:
        with TemporaryDirectory(prefix='build-v5-', dir=RELEASE.parent) as temporary:
            stage = Path(temporary) / 'v5'
            stage.mkdir()
            combined.to_parquet(stage / TRAIN, index=False)
            for name in parent['files']:
                if name != TRAIN:
                    copyfile(PARENT / name, stage / name)
            provenance['export_sha256'] = EXPORT_SHA256
            provenance['training_supervision'] = (
                'Use the annotated speech emotion as a single positive target. '
                'Other labels are unknown. Exclude neutral, validation and test rows.'
            )
            save_json(stage / 'SOURCES_NEW.json', provenance)
            save_json(stage / 'manifest.json', {
                'version': 'v5',
                'date': '2026-11-30',
                'status': 'TRAINING_DATA_PREPARED',
                'parent': 'v4',
                'parent_manifest_sha256': fingerprint,
                'files': {name: metadata(stage / name) for name in parent['files']},
                'core_by_split': {**parent['core_by_split'], 'train': len(combined)},
                'weak_french_train_only_rows': parent['weak_french_train_only_rows'],
                'new_training_rows': added_rows,
                'new_training_label_counts': label_counts,
                'export_train_neutral_rows_excluded': int(source_train['emotion'].eq('neutral').sum()),
                'validation_protocol': 'V4 validation, test and augmentation are byte-identical. '
                                       'MDER-MA validation and test are outside V5 training.',
            })
            check_release(stage, parent, combined)
            stage.rename(RELEASE)
    print(f'V5 verified: {len(combined)} core training rows, including {added_rows} MDER-MA transcripts.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    run(parser.parse_args().verify)
