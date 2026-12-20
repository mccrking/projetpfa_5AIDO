"""Train v2 candidates on train/validation only. Separate command evaluates tests."""
import argparse,time,math,random,importlib.metadata,gc
import numpy as np
import torch
from torch.utils.data import Dataset,DataLoader
from transformers import AutoTokenizer,get_linear_schedule_with_warmup
from ai.common import *
from ai.transformer_model import *
from ai.task_objective import dominant_targets,task_aware_loss
from ai.threshold_policy import fit_policy,thresholds_for_rows

class TaskDataset(Dataset):
    def __init__(self,df):
        self.text=df.text.tolist();self.y=targets(df).astype(np.float32)
        self.d=dominant_targets(df);self.w=sample_weights(df)
    def __len__(self):return len(self.text)
    def __getitem__(self,i):return self.text[i],self.y[i],self.d[i],self.w[i]

def finish_validation(folder,val,pv,config):
    policy=fit_policy(val,pv)
    save_json(folder/'threshold_policy.json',policy)
    save_json(folder/'validation_metrics.json',evaluate(val,pv,thresholds_for_rows(val,policy)))
    np.save(folder/'validation_probabilities.npy',pv)
    save_json(folder/'config.json',config)
    save_json(folder/'training_complete.json',{'status':'TRAINING_AND_VALIDATION_COMPLETE_TEST_NOT_EVALUATED','seconds':config['training_validation_seconds']})

def baseline(train,val,out,release):
    import joblib
    from scipy.sparse import hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    start=time.perf_counter()
    word=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_df=.995,max_features=60000,sublinear_tf=True,dtype=np.float32)
    char=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),min_df=3,max_features=80000,sublinear_tf=True,dtype=np.float32)
    print('V2 baseline: fitting train-only features',flush=True)
    x=hstack([word.fit_transform(train.text),char.fit_transform(train.text)],format='csr',dtype=np.float32)
    xv=hstack([word.transform(val.text),char.transform(val.text)],format='csr',dtype=np.float32)
    y=targets(train);w=sample_weights(train);models=[]
    for j,label in enumerate(LABELS):
        known=y[:,j]>=0
        model=LogisticRegression(C=2,solver='liblinear',class_weight='balanced',max_iter=400,tol=1e-4,random_state=SEED)
        model.fit(x[known],y[known,j],sample_weight=w[known]);models.append(model)
        print('Fitted',label,flush=True)
    pv=np.column_stack([m.predict_proba(xv)[:,1] for m in models]).astype(np.float32)
    config={'algorithm':'word/character TF-IDF + six masked logistic classifiers','train_rows':len(train),'french_weak_weight':.25,
       'dataset_identity':dataset_identity(release),'feature_dimensions':x.shape[1],
       'training_validation_seconds':time.perf_counter()-start,'seed':SEED,
       'test_read_during_training':False,'dependencies':{p:importlib.metadata.version(p) for p in ['scikit-learn','numpy','pandas','joblib']}}
    policy=fit_policy(val,pv)
    joblib.dump({'word':word,'char':char,'models':models,'thresholds':np.array(policy['global']),'labels':LABELS,'config':config},out/'model.joblib',compress=3)
    finish_validation(out,val,pv,config)

def transformer(train,val,out,args,release):
    if not torch.cuda.is_available():raise RuntimeError('CUDA required')
    start=time.perf_counter();device=torch.device('cuda');torch.set_num_threads(4)
    random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    tokenizer=AutoTokenizer.from_pretrained(MODEL_ID,revision=REVISION,local_files_only=True)
    tokenizer.save_pretrained(out/'tokenizer')
    model=EmotionTransformer.pretrained().to(device)
    model.encoder.get_input_embeddings().requires_grad_(False)
    ds=TaskDataset(train)
    def collate(batch):
        texts,y,d,w=zip(*batch)
        return (tokenizer(list(texts),padding=True,truncation=True,max_length=128,return_tensors='pt'),
                torch.tensor(np.stack(y)),torch.tensor(d,dtype=torch.long),torch.tensor(w,dtype=torch.float32))
    loader=DataLoader(ds,batch_size=args.batch_size,shuffle=True,num_workers=0,collate_fn=collate,generator=torch.Generator().manual_seed(SEED))
    binary=ds.d<0;pos=((ds.y==1)&binary[:,None]).sum(0);neg=((ds.y==0)&binary[:,None]).sum(0)
    pw=torch.tensor(np.clip(np.sqrt(neg/np.maximum(pos,1)),.5,8),device=device,dtype=torch.float32)
    counts=np.bincount(ds.d[ds.d>=0],minlength=4)
    dw=torch.tensor(np.clip(np.sqrt(counts.max()/np.maximum(counts,1)),1,4),device=device,dtype=torch.float32)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=2e-5,weight_decay=.01,foreach=False)
    steps=args.epochs*len(loader);schedule=get_linear_schedule_with_warmup(opt,int(.05*steps),steps);scaler=torch.amp.GradScaler('cuda')
    config={'model_id':MODEL_ID,'revision':REVISION,'seed':SEED,'epochs_planned':args.epochs,'batch_size':args.batch_size,
      'gradient_accumulation':1,'max_length':128,'learning_rate':2e-5,'word_embedding_matrix_frozen':True,
      'trainable_parameters':sum(p.numel() for p in model.parameters() if p.requires_grad),'train_rows':len(train),
      'french_weak_weight':.25,'language_weight':'sqrt(max_core_language_count/core_language_count), capped 4',
      'loss':'Observed multilabel BCE on non-dominant rows; CE among joy/sadness/anger/fear on dominant rows. Shared six logits; dominance is ranking supervision, never binary absence.',
      'binary_pos_weights':pw.tolist(),'dominant_class_weights':dw.tolist(),
      'checkpoint_selection':'Minimum mean validation task loss across en/fr/ar; no test access',
      'dataset_identity':dataset_identity(release),'device':torch.cuda.get_device_name(0),'test_read_during_training':False,
      'dependencies':{p:importlib.metadata.version(p) for p in ['torch','transformers','numpy','pandas']}}
    save_json(out/'config.json',config)
    best=float('inf');history=[];vy=targets(val).astype(np.float32);vd=dominant_targets(val)
    print(f'V2 CUDA={config["device"]}; train={len(train)}; validation={len(val)}; batches/epoch={len(loader)}',flush=True)
    for epoch in range(1,args.epochs+1):
        model.train();running=0.;epoch_start=time.perf_counter()
        for step,(inputs,y,d,w) in enumerate(loader,1):
            inputs={k:v.to(device) for k,v in inputs.items()};y=y.to(device);d=d.to(device);w=w.to(device)
            opt.zero_grad(set_to_none=True)
            with torch.autocast('cuda',dtype=torch.float16):
                logits=model(**inputs);loss=task_aware_loss(logits,y,d,w,pw,dw)
            if not torch.isfinite(loss):raise RuntimeError('Non-finite task loss')
            scaler.scale(loss).backward();scaler.unscale_(opt);torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            scaler.step(opt);scaler.update();schedule.step();running+=loss.item()
            if step%200==0:
                progress={'epoch':epoch,'batch':step,'batches':len(loader),'train_loss':running/step,'seconds':time.perf_counter()-epoch_start}
                print(progress,flush=True);save_json(out/'progress.json',progress)
        pv=predict_batches(model,tokenizer,val.text.tolist(),device)
        by_language={}
        for language in ['fr','en','ar']:
            idx=np.flatnonzero(val.language.eq(language).to_numpy());vp=torch.tensor(np.clip(pv[idx],1e-6,1-1e-6),device=device)
            by_language[language]=task_aware_loss(torch.logit(vp),torch.tensor(vy[idx],device=device),torch.tensor(vd[idx],device=device),torch.ones(len(idx),device=device),pw,dw).item()
        vl=float(np.mean(list(by_language.values())))
        row={'epoch':epoch,'train_loss':running/len(loader),'validation_mean_language_task_loss':vl,'validation_loss_by_language':by_language,'seconds':time.perf_counter()-epoch_start}
        history.append(row);print(row,flush=True)
        if vl<best:
            best=vl;model.save(out/'best');save_json(out/'best_epoch.json',row);np.save(out/'best_validation_probabilities.npy',pv)
        save_json(out/'history.json',history)
    del model,opt,schedule,scaler,loader,ds,loss,logits,inputs,y,d,w;gc.collect();torch.cuda.empty_cache()
    pv=np.load(out/'best_validation_probabilities.npy');config['training_validation_seconds']=time.perf_counter()-start
    finish_validation(out,val,pv,config)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--kind',choices=['baseline','transformer'],required=True)
    parser.add_argument('--release', choices=['v2', 'v3', 'v4', 'v5'], default='v2')
    parser.add_argument('--epochs',type=int,default=2);parser.add_argument('--batch-size',type=int,default=64);args=parser.parse_args()
    if args.epochs<1 or args.batch_size<1:raise ValueError('Positive epochs and batch size required')
    release = ROOT / 'data/release' / args.release
    if not (release / 'manifest.json').is_file():
        parser.error(f'Prepare dataset {args.release} before training')
    out = ROOT / 'models' / f'{args.kind}_{args.release}'
    if (out / 'training_complete.json').exists():
        raise RuntimeError(f'Completed {args.release} artifacts already exist')
    train = read_split('train', True, release)
    val = read_split('validation', release=release)
    out.mkdir(parents=True, exist_ok=True)
    if args.kind == 'baseline':
        baseline(train, val, out, release)
    else:
        transformer(train, val, out, args, release)
    print(args.kind, args.release, 'TRAINING COMPLETE; tests not evaluated', flush=True)

if __name__=='__main__':main()
