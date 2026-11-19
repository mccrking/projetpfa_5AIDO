"""Language-specific thresholds fitted only with sufficient human validation support."""
import numpy as np
from ai.common import LABELS,targets,calibrate_thresholds

def fit_policy(df,probs,min_positives=30,min_negatives=30):
    if df.annotation_type.str.startswith('weak').any():raise ValueError('Human validation required for threshold fitting')
    global_thresholds,details=calibrate_thresholds(df,probs)
    policy={'labels':LABELS,'global':global_thresholds.tolist(),'global_tuning':details,
            'minimum_positives':min_positives,'minimum_negatives':min_negatives,'by_language':{}}
    for language,idx in df.groupby('language').indices.items():
        sub=df.iloc[idx].reset_index(drop=True);p=probs[idx]
        candidate,local_details=calibrate_thresholds(sub,p);y=targets(sub)
        observed=~sub.task.eq('dominant_emotion').to_numpy();chosen=global_thresholds.copy();status={}
        for j,label in enumerate(LABELS):
            positives=int(((y[:,j]==1)&observed).sum());negatives=int(((y[:,j]==0)&observed).sum())
            supported=positives>=min_positives and negatives>=min_negatives
            if supported:chosen[j]=candidate[j]
            status[label]={'status':'language_validated' if supported else 'global_fallback_insufficient_local_support',
                           'positives':positives,'negatives':negatives,'threshold':float(chosen[j])}
        policy['by_language'][language]={'thresholds':chosen.tolist(),'labels':status,'tuning':local_details}
    return policy

def thresholds_for_rows(df,policy):
    return np.array([policy['by_language'].get(l,{'thresholds':policy['global']})['thresholds'] for l in df.language],dtype=np.float32)
