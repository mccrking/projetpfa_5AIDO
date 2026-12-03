"""Transcribe authorized, participant-only WAV clips from a reviewed manifest."""
import argparse
from collections import Counter
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from scipy.io import wavfile

from ai.study_clinical_transcripts import ROOT, normalize_audio, transcriber

CLIPS_PER_PARTICIPANT = {'modma': 18, 'coad': 1}
MANIFEST_FIELDS = {'participant_id', 'clinical_label', 'clip_index', 'wav_path'}
TRANSCRIPT_FIELDS = ['participant_id', 'text', 'clinical_label']
PRIVATE_ROOT = ROOT / 'data/raw'


def read_manifest(path, recording_root, expected_clips):
    participants = {}
    used_paths = set()
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if (reader.fieldnames is None or len(reader.fieldnames) != len(MANIFEST_FIELDS)
                or set(reader.fieldnames) != MANIFEST_FIELDS):
            raise ValueError('Expected manifest columns: participant_id,clinical_label,clip_index,wav_path')
        for number, row in enumerate(reader, start=2):
            if None in row or any(not value or not value.strip() for value in row.values()):
                raise ValueError(f'Manifest row {number} is incomplete')
            participant = row['participant_id'].strip()
            label = row['clinical_label'].strip()
            if label not in {'0', '1'}:
                raise ValueError(f'Manifest row {number} requires a documented binary clinical label')
            try:
                index = int(row['clip_index'])
            except ValueError as error:
                raise ValueError(f'Manifest row {number} has an invalid clip index') from error
            relative = Path(row['wav_path'].strip())
            clip = (recording_root / relative).resolve()
            if (relative.is_absolute() or not clip.is_relative_to(recording_root)
                    or clip.suffix.lower() != '.wav' or not clip.is_file()):
                raise ValueError(f'Manifest row {number} must point to a local WAV under --recordings')
            previous_label, clips = participants.setdefault(participant, (label, {}))
            if (previous_label != label or not 1 <= index <= expected_clips
                    or index in clips or clip in used_paths):
                raise ValueError(f'Manifest row {number} has a conflicting label, index or reused WAV')
            clips[index] = clip
            used_paths.add(clip)
    if {label for label, _ in participants.values()} != {'0', '1'}:
        raise ValueError('The cohort must include both clinical classes')
    if any(len(clips) != expected_clips for _, clips in participants.values()):
        raise ValueError(f'Each participant needs {expected_clips} ordered interview clips')
    return participants


def prepared_rows(participants, transcribe=None):
    for participant, (label, clips) in participants.items():
        texts = []
        for index, path in sorted(clips.items()):
            try:
                sample_rate, waveform = wavfile.read(path)
                audio = normalize_audio(waveform, sample_rate)
            except (OSError, ValueError) as error:
                raise ValueError(f'Invalid audio at interview clip index {index}') from error
            if transcribe is not None:
                texts.append(transcribe(audio))
        yield participant, ' '.join(text for text in texts if text), label


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', choices=CLIPS_PER_PARTICIPANT, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--recordings', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Validate the manifest and WAV files without ASR')
    mode.add_argument('--transcripts', type=Path, help='Write private participant transcripts to a new CSV')
    args = parser.parse_args()

    recordings = args.recordings.resolve()
    if not recordings.is_dir():
        parser.error('--recordings must be an existing directory')
    destination = args.transcripts.resolve() if args.transcripts is not None else None
    if destination is not None and not destination.is_relative_to(PRIVATE_ROOT.resolve()):
        parser.error('--transcripts must be stored under data/raw')
    if destination is not None and destination.exists():
        parser.error('--transcripts must be a new path')

    participants = read_manifest(args.manifest, recordings, CLIPS_PER_PARTICIPANT[args.corpus])
    if args.check:
        for _ in prepared_rows(participants):
            pass
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix='transcription-', dir=destination.parent) as staging:
            temporary = Path(staging) / 'transcripts.csv'
            with temporary.open('w', encoding='utf-8', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(TRANSCRIPT_FIELDS)
                writer.writerows(prepared_rows(participants, transcriber('zh')))
            # Publish the completed file without overwriting another run.
            destination.hardlink_to(temporary)
    counts = Counter(label for label, _ in participants.values())
    print(f'{args.corpus}: {len(participants)} participants, {counts["1"]} cases, {counts["0"]} controls')


if __name__ == '__main__':
    main()
