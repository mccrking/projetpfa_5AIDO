"""Train on train; select checkpoint/thresholds on validation; finally evaluate test."""
import argparse, time, random, math, importlib.metadata
import numpy as np
import torch
from torch.utils.data import Dataset,DataLoader
from transformers import AutoTokenizer,get_linear_schedule_with_warmup
from ai.common import *
from ai.transformer_model import *

class TextDataset(Dataset):
    def __init__(self,df):
        self.texts=df['text'].tolist();self.y=targets(df).astype(np.float32)
        self.weights=sample_weights(df)
    def __len__(self):return len(self.texts)
    def __getitem__(self,i):return self.texts[i],self.y[i],self.weights[i]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--epochs',type=int,default=2)
    parser.add_argument('--batch-size',type=int,default=16)
    parser.add_argument('--gradient-accumulation',type=int,default=2)
    parser.add_argument('--freeze-word-embeddings',action='store_true')
    parser.add_argument('--include-french-weak',action='store_true')
    args=parser.parse_args()
    if not torch.cuda.is_available():raise RuntimeError('CUDA required for this planned full fine-tuning run')
    random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED);torch.cuda.manual_seed_all(SEED)
    torch.set_num_threads(4)
    device=torch.device('cuda');start=time.perf_counter()
    out=ROOT/'models/transformer_v1';out.mkdir(parents=True,exist_ok=True)
    if (out/'test_metrics.json').exists():raise RuntimeError('Completed v1 model exists; preserve it and use a new version for another run')
    train=read_split('train',args.include_french_weak);val=read_split('validation')
    tokenizer=AutoTokenizer.from_pretrained(MODEL_ID,revision=REVISION,local_files_only=True)
    tokenizer.save_pretrained(out/'tokenizer')
    model=EmotionTransformer.pretrained().to(device)
    if args.freeze_word_embeddings:
        model.encoder.get_input_embeddings().requires_grad_(False)
    ds=TextDataset(train)
    def collate(batch):
        text,y,w=zip(*batch)
        return (tokenizer(list(text),padding=True,truncation=True,max_length=128,return_tensors='pt'),
                torch.tensor(np.stack(y)),torch.tensor(w,dtype=torch.float32))
    generator=torch.Generator().manual_seed(SEED)
    loader=DataLoader(ds,batch_size=args.batch_size,shuffle=True,num_workers=0,collate_fn=collate,generator=generator)
    yy=targets(train);pos=(yy==1).sum(0);neg=(yy==0).sum(0)
    pos_weight=torch.tensor(np.clip(np.sqrt(neg/np.maximum(pos,1)),.5,8),dtype=torch.float32,device=device)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=2e-5,weight_decay=.01,foreach=False)
    accum=args.gradient_accumulation;steps=args.epochs*math.ceil(len(loader)/accum)
    scheduler=get_linear_schedule_with_warmup(opt,int(.05*steps),steps)
    scaler=torch.amp.GradScaler('cuda')
    config={'model_id':MODEL_ID,'revision':REVISION,'seed':SEED,'max_length':128,
      'epochs_planned':args.epochs,'batch_size':args.batch_size,'gradient_accumulation':accum,
      'word_embedding_matrix_frozen':args.freeze_word_embeddings,
      'trainable_parameters':sum(p.numel() for p in model.parameters() if p.requires_grad),
      'learning_rate':2e-5,'train_rows':len(train),'french_weak_enabled':args.include_french_weak,
      'weak_weight':.25,'english_weak_enabled':False,'loss':'masked BCE, per-record observed-label mean, sqrt negative/positive class weights clipped .5..8, language/weak row weights',
      'selection':'minimum validation masked BCE; thresholds on validation only; test after checkpoint frozen',
      'dominant_training':'Only annotated positives, other labels masked; no implicit negatives or invented clinical labels',
      'device':torch.cuda.get_device_name(0),'dataset_identity':dataset_identity(),
      'dependencies':{p:importlib.metadata.version(p) for p in ['torch','transformers','safetensors','numpy','pandas']}}
    save_json(out/'config.json',config)
    print(f'CUDA={config["device"]}; train={len(train)}; validation={len(val)}; steps/epoch={len(loader)}',flush=True)
    best=float('inf');history=[]
    vy=targets(val).astype(np.float32)
    # Validation objective uses identical positive weights, uniform records for model selection.
    for epoch in range(1,args.epochs+1):
        model.train();opt.zero_grad(set_to_none=True);running=0.;epoch_start=time.perf_counter()
        for step,(inputs,y,w) in enumerate(loader,1):
            inputs={k:v.to(device) for k,v in inputs.items()};y=y.to(device);w=w.to(device)
            with torch.autocast('cuda',dtype=torch.float16):
                logits=model(**inputs);raw=masked_loss(logits,y,w,pos_weight)
                # Final incomplete accumulation group is normalized by its actual size.
                group=min(accum,len(loader)-((step-1)//accum)*accum)
                loss=raw/group
            if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss')
            scaler.scale(loss).backward();running+=raw.item()
            if step%accum==0 or step==len(loader):
                scaler.unscale_(opt);torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
                scaler.step(opt);scaler.update();scheduler.step();opt.zero_grad(set_to_none=True)
            if step%200==0:
                print(f'epoch={epoch} batch={step}/{len(loader)} loss={running/step:.4f} seconds={time.perf_counter()-epoch_start:.0f}',flush=True)
        pv=predict_batches(model,tokenizer,val['text'].tolist(),device)
        # Stable logits recovered from clipped probabilities for the same masked BCE objective.
        vp=torch.tensor(np.clip(pv,1e-6,1-1e-6),device=device)
        vl=masked_loss(torch.logit(vp),torch.tensor(vy,device=device),torch.ones(len(val),device=device),pos_weight).item()
        row={'epoch':epoch,'train_loss':running/len(loader),'validation_loss':vl,'epoch_seconds':time.perf_counter()-epoch_start}
        history.append(row);print(row,flush=True)
        if vl<best:
            best=vl;model.save(out/'best');save_json(out/'best_epoch.json',row)
            np.save(out/'best_validation_probabilities.npy',pv)
        save_json(out/'history.json',history)
    # All selection ended before reading any test text or label.
    del model,opt,scheduler,scaler,loader,ds,train,loss,raw,logits,inputs,y,w
    import gc;gc.collect();torch.cuda.empty_cache()
    pv=np.load(out/'best_validation_probabilities.npy')
    thresholds,tuning=calibrate_thresholds(val,pv)
    save_json(out/'thresholds.json',{'labels':LABELS,'thresholds':thresholds.tolist(),'validation_tuning':tuning})
    save_json(out/'validation_metrics.json',evaluate(val,pv,thresholds))
    print('Checkpoint and thresholds frozen. Evaluating held-out test.',flush=True)
    model=EmotionTransformer.load(out/'best').to(device)
    test=read_split('test');t0=time.perf_counter()
    pt=predict_batches(model,tokenizer,test['text'].tolist(),device)
    torch.cuda.synchronize();elapsed=time.perf_counter()-t0
    report=evaluate(test,pt,thresholds)
    report['batch_mean_ms_per_text_including_tokenization']=elapsed*1000/len(test)
    report['total_training_evaluation_seconds']=time.perf_counter()-start
    report['gpu_peak_allocated_gib']=torch.cuda.max_memory_allocated()/1024**3
    save_json(out/'test_metrics.json',report)
    np.savez_compressed(out/'test_predictions.npz',record_ids=test['record_id'].to_numpy(dtype=str),probabilities=pt)
    print(json.dumps(headline(report),indent=2),flush=True)
    print('TRANSFORMER COMPLETE',flush=True)

if __name__=='__main__':main()
