"""Read the research release. Unknown labels must be masked, not imputed."""
from pathlib import Path
import json
import numpy as np
import pandas as pd

RELEASE=Path(__file__).resolve().parent/'release/v1'
LABELS=['joy','sadness','anger','fear','surprise','disgust']

def load_split(split,include_weak_augmentation=False):
    if split not in ['train','validation','test']:raise ValueError('Invalid split')
    if include_weak_augmentation and split!='train':raise ValueError('Weak augmentation is training-only')
    df=pd.read_parquet(RELEASE/(split+'.parquet'))
    if include_weak_augmentation:
        df=pd.concat([df,pd.read_parquet(RELEASE/'augmentation_train_only.parquet')],ignore_index=True)
    return df

def multilabel_targets(df):
    observed=df[['label_'+e for e in LABELS]].to_numpy(dtype=np.int8)
    mask=observed!=-1
    targets=np.where(mask,observed,0).astype(np.float32)
    # The zeros substituted here are only placeholders: mask must multiply the loss.
    return targets,mask.astype(np.float32)

def binary_task(df,emotion):
    if emotion not in LABELS:raise ValueError('Unknown target emotion')
    col='label_'+emotion
    selected=df[df[col].isin([0,1])].copy()
    return selected['text'].tolist(),selected[col].to_numpy(dtype=np.int8),selected['record_id'].tolist()

def dominant_task(df,allowed_emotions=('joy','sadness','anger','fear')):
    # Evaluate only the original dominant-label task, separately from multilabel F1.
    selected=df[df['task'].eq('dominant_emotion')&df['dominant_label'].isin(allowed_emotions)].copy()
    return selected

def manifest():return json.loads((RELEASE/'manifest.json').read_text(encoding='utf-8'))
