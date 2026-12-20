from pathlib import Path
import json,hashlib,time,platform
import numpy as np
from sklearn.metrics import average_precision_score,roc_auc_score

ROOT=Path(__file__).resolve().parents[1]
RELEASE=ROOT/'data/release/v1'
LABELS=['joy','sadness','anger','fear','surprise','disgust']
SEED=20261119

def read_split(split,include_french_weak=False,release=None):
    import pandas as pd
    base=Path(release) if release is not None else RELEASE
    df=pd.read_parquet(base/(split+'.parquet'))
    df['training_weight']=1.
    if include_french_weak:
        if split!='train':raise ValueError('Weak labels are train-only')
        cols=None
        # Filter before concatenation, never use weak English by default.
        weak=pd.read_parquet(base/'augmentation_train_only.parquet',filters=[('language','==','fr')])
        weak['training_weight']=.25
        df=pd.concat([df,weak],ignore_index=True)
    return df

def targets(df):return df[['label_'+e for e in LABELS]].to_numpy(dtype=np.int8)

def sample_weights(df):
    sizes=df.loc[~df['annotation_type'].str.startswith('weak'),'language'].value_counts()
    base=float(sizes.max())
    w=np.array([min(4.,np.sqrt(base/max(1,int(sizes.get(l,1))))) for l in df['language']],dtype=np.float32)
    return w*df['training_weight'].to_numpy(dtype=np.float32)

def calibrate_thresholds(df,probs):
    y=targets(df);thresholds=[];detail={}
    # Dominant single labels do not supply exhaustive binary negatives.
    use=~df['task'].eq('dominant_emotion').to_numpy()
    for j,e in enumerate(LABELS):
        valid=(y[:,j]!=-1)&use;yy=y[valid,j];pp=probs[valid,j]
        if len(np.unique(yy))<2:
            thresholds.append(.5);detail[e]={'status':'insufficient_validation_classes','threshold':.5};continue
        best=(-1.,0.,.5)
        for t in np.arange(.05,.951,.025):
            pred=pp>=t;tp=int(((yy==1)&pred).sum());fp=int(((yy==0)&pred).sum());fn=int(((yy==1)&~pred).sum())
            f1=2*tp/max(1,2*tp+fp+fn)
            key=(f1,-abs(float(t)-.5),float(t))
            if key>best:best=key
        chosen=best[2];thresholds.append(chosen)
        detail[e]={'threshold':chosen,'validation_f1':best[0],'positives':int((yy==1).sum()),'negatives':int((yy==0).sum())}
    return np.array(thresholds,dtype=np.float32),detail

def binary_metrics(y,p,thresholds):
    thresholds=np.asarray(thresholds)
    if thresholds.ndim==2 and thresholds.shape!=y.shape:raise ValueError('Threshold policy must match record/label dimensions')
    out={};f1s=[];total=np.zeros(3,dtype=np.int64)
    for j,e in enumerate(LABELS):
        known=y[:,j]!=-1;yy=y[known,j];pp=p[known,j]
        threshold=thresholds[j] if thresholds.ndim==1 else thresholds[known,j]
        pred=pp>=threshold
        pos=int((yy==1).sum());neg=int((yy==0).sum())
        tp=int(((yy==1)&pred).sum());fp=int(((yy==0)&pred).sum());fn=int(((yy==1)&~pred).sum())
        row={'positive_support':pos,'negative_support':neg,'unknown':int((~known).sum()),'predicted_positive':int(pred.sum()),'tp':tp,'fp':fp,'fn':fn,'threshold':float(thresholds[j]) if thresholds.ndim==1 else None,'threshold_mode':'fixed' if thresholds.ndim==1 else 'per_record_language_policy'}
        if pos==0 or neg==0:
            row.update(status='not_evaluable_without_both_classes',precision=None,recall=None,f1=None,average_precision=None,roc_auc=None)
        else:
            f1=2*tp/max(1,2*tp+fp+fn);f1s.append(f1);total+=np.array([tp,fp,fn])
            row.update(status='evaluable_on_observed_annotations',precision=tp/max(1,tp+fp),recall=tp/pos,f1=f1,average_precision=float(average_precision_score(yy,pp)),roc_auc=float(roc_auc_score(yy,pp)))
        out[e]=row
    tp,fp,fn=total.tolist()
    return {'macro_f1_supported':float(np.mean(f1s)) if f1s else None,'supported_label_count':len(f1s),'full_six_macro_f1':float(np.mean(f1s)) if len(f1s)==6 else None,'micro_f1_supported':2*tp/max(1,2*tp+fp+fn) if f1s else None,'labels':out}

def dominant_metrics(df,probs):
    selected=df['task'].eq('dominant_emotion')&df['dominant_label'].isin(['joy','sadness','anger','fear'])
    ix=np.flatnonzero(selected.to_numpy())
    allowed=['joy','sadness','anger','fear'];jj=[LABELS.index(e) for e in allowed]
    if not len(ix):return {'rows':0,'accuracy':None,'task':'four-class dominant emotion, separate from multilabel metrics'}
    pred=np.argmax(probs[ix][:,jj],axis=1);truth=np.array([allowed.index(x) for x in df.loc[selected,'dominant_label']])
    by_label={e:{'support':int((truth==i).sum()),'recall':float((pred[truth==i]==i).mean()) if (truth==i).any() else None} for i,e in enumerate(allowed)}
    return {'rows':len(ix),'accuracy':float((pred==truth).mean()),'labels':by_label,'task':'four-class dominant emotion, separate from multilabel metrics'}

def evaluate(df,probs,thresholds):
    assert probs.shape==(len(df),6)
    assert np.isfinite(probs).all() and ((probs>=0)&(probs<=1)).all()
    y=targets(df);not_dominant=~df['task'].eq('dominant_emotion').to_numpy()
    complete=(y!=-1).all(axis=1)&not_dominant
    thresholds=np.asarray(thresholds)
    def subset(t,idx):return t if t.ndim==1 else t[idx]
    def group(g,p,t):
        use=~g['task'].eq('dominant_emotion').to_numpy()
        return {'rows':len(g),'binary_observed':binary_metrics(targets(g)[use],p[use],subset(t,use)),'dominant_four':dominant_metrics(g,p)}
    report={'rows':len(df),'binary_observed_excluding_dominant':binary_metrics(y[not_dominant],probs[not_dominant],subset(thresholds,not_dominant)),'complete_six_label_rows':int(complete.sum()),'binary_complete_six':binary_metrics(y[complete],probs[complete],subset(thresholds,complete)),'by_language':{},'by_source':{},'notes':['Unknown labels are excluded, not treated as negatives.','Dominant-four accuracy is a separate task, not a six-emotion multilabel F1.','Emotion/language support must be inspected; rare labels do not establish robust validation.','Partial-label metrics describe the observed annotations, not complete emotion recall.','No field effectiveness or clinical validity established.']}
    for col,dest in [('language','by_language'),('source','by_source')]:
        for name,idx in df.groupby(col,sort=True).indices.items():
            ii=np.asarray(idx);report[dest][str(name)]=group(df.iloc[ii].reset_index(drop=True),probs[ii],subset(thresholds,ii))
    return report

def save_json(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def dataset_identity(release=None):
    base=Path(release) if release is not None else RELEASE
    manifest=json.loads((base/'manifest.json').read_text(encoding='utf-8'))
    return {s:manifest['files'][s+'.parquet']['sha256'] for s in ['train','validation','test']}|{'french_augmentation':manifest['files']['augmentation_train_only.parquet']['sha256']}

def headline(report):
    return {'overall_masked_macro_f1':report['binary_observed_excluding_dominant']['macro_f1_supported'],'by_language':{l:{'masked_macro_f1_supported':r['binary_observed']['macro_f1_supported'],'supported_labels':r['binary_observed']['supported_label_count'],'dominant_four_accuracy':r['dominant_four']['accuracy']} for l,r in report['by_language'].items()}}
