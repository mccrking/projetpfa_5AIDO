"""Different supervision types remain distinct; no invented binary negatives."""
import numpy as np
import torch
from ai.common import LABELS

DOMINANT=['joy','sadness','anger','fear']
DOMINANT_COLUMNS=[LABELS.index(x) for x in DOMINANT]

def dominant_targets(df):
    return np.array([DOMINANT.index(label) if task=='dominant_emotion' and label in DOMINANT else -100
                    for task,label in zip(df['task'],df['dominant_label'])],dtype=np.int64)

def task_aware_loss(logits,targets,dominant,row_weights,pos_weight,dominant_weights):
    is_dominant=dominant.ge(0);known=targets.ge(0)&~is_dominant[:,None]
    bce=torch.nn.functional.binary_cross_entropy_with_logits(logits,targets.clamp_min(0),pos_weight=pos_weight,reduction='none')
    binary_row=(bce*known).sum(1)/known.sum(1).clamp_min(1)
    # CE asks which of four emotions is dominant. It does not label the others
    # absent in the original six-target matrix, nor affect surprise/disgust.
    ce=torch.nn.functional.cross_entropy(logits[:,DOMINANT_COLUMNS],dominant,ignore_index=-100,reduction='none')
    ce_weight=dominant_weights[dominant.clamp_min(0)]
    effective=row_weights*torch.where(is_dominant,ce_weight,torch.ones_like(ce_weight))
    valid=(is_dominant|known.any(1)).to(effective.dtype)
    rows=torch.where(is_dominant,ce,binary_row)
    return (rows*effective*valid).sum()/(effective*valid).sum().clamp_min(1)
