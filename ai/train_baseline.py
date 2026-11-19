from pathlib import Path
import argparse,time,json,joblib,importlib.metadata
import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from ai.common import *

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--include-french-weak',action='store_true');args=parser.parse_args()
    out=ROOT/'models/baseline_v1';out.mkdir(parents=True,exist_ok=True)
    if (out/'test_metrics.json').exists():raise RuntimeError('Completed v1 model exists; preserve it and use a new version for another run')
    start=time.perf_counter();train=read_split('train',args.include_french_weak);val=read_split('validation')
    print(f'Training rows={len(train)}, validation={len(val)}',flush=True)
    word=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_df=.995,max_features=60000,sublinear_tf=True,dtype=np.float32)
    char=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),min_df=3,max_features=80000,sublinear_tf=True,dtype=np.float32)
    print('Fitting word/character TF-IDF on train only',flush=True)
    x=hstack([word.fit_transform(train['text']),char.fit_transform(train['text'])],format='csr',dtype=np.float32)
    xv=hstack([word.transform(val['text']),char.transform(val['text'])],format='csr',dtype=np.float32)
    y=targets(train);weights=sample_weights(train);models=[];fits={}
    for j,e in enumerate(LABELS):
        valid=y[:,j]!=-1;yy=y[valid,j]
        if len(np.unique(yy))<2:raise RuntimeError(f'Cannot train {e}: one class only')
        print(f'Fit {e}: positives={int((yy==1).sum())}, negatives={int((yy==0).sum())}',flush=True)
        clf=LogisticRegression(C=2.,solver='liblinear',class_weight='balanced',max_iter=400,tol=1e-4,random_state=SEED)
        clf.fit(x[valid],yy,sample_weight=weights[valid]);models.append(clf)
        fits[e]={'positives':int((yy==1).sum()),'negatives':int((yy==0).sum()),'iterations':int(clf.n_iter_.max())}
    pv=np.column_stack([m.predict_proba(xv)[:,1] for m in models])
    thresholds,tuning=calibrate_thresholds(val,pv)
    config={'algorithm':'word/character TF-IDF + six masked binary logistic regressions','seed':SEED,'run_date_client':'2026-11-19','train_rows':len(train),'french_weak_enabled':args.include_french_weak,'weak_weight':.25,'english_weak_enabled':False,'language_weight':'sqrt(max_core_language_count/core_language_count), capped at 4','feature_dimensions':x.shape[1],'fit_details':fits,'dataset_identity':dataset_identity(),'selection':'Fixed C=2; thresholds tuned on validation only. Test untouched until saved model and thresholds.','dependencies':{p:importlib.metadata.version(p) for p in ['scikit-learn','scipy','numpy','pandas','joblib']}}
    joblib.dump({'word':word,'char':char,'models':models,'thresholds':thresholds,'labels':LABELS,'config':config},out/'model.joblib',compress=3)
    save_json(out/'config.json',config);save_json(out/'thresholds.json',{'labels':LABELS,'thresholds':thresholds.tolist(),'validation_tuning':tuning})
    save_json(out/'validation_metrics.json',evaluate(val,pv,thresholds))
    print('Saved fitted baseline and validation-only thresholds; evaluating held-out test',flush=True)
    del x,xv,train
    test=read_split('test');t0=time.perf_counter()
    xt=hstack([word.transform(test['text']),char.transform(test['text'])],format='csr',dtype=np.float32)
    pt=np.column_stack([m.predict_proba(xt)[:,1] for m in models])
    latency=(time.perf_counter()-t0)*1000/len(test)
    report=evaluate(test,pt,thresholds);report['batch_mean_ms_per_text_including_vectorization']=latency
    report['total_training_evaluation_seconds']=time.perf_counter()-start
    save_json(out/'test_metrics.json',report)
    np.savez_compressed(out/'test_predictions.npz',record_ids=test['record_id'].to_numpy(dtype=str),probabilities=pt.astype(np.float32))
    print(json.dumps(headline(report),ensure_ascii=True,indent=2),flush=True)
    print(f'BASELINE COMPLETE in {report["total_training_evaluation_seconds"]:.1f}s',flush=True)

if __name__=='__main__':main()
