"""Immutable v1 + native human multilabel French; authors' document splits retained."""
from pathlib import Path
import hashlib,json,time
import numpy as np
import pandas as pd
from datasketch import MinHashLSH
from ai.common import ROOT,LABELS,save_json
from data.build_training_dataset import hash_text,words,shingles,signature,jaccard

SOURCE='EmoTextToKids'
REVISION='bd2e2b57cb6a6cf4ae85a274582c9f6c59c2db1c'
V1=ROOT/'data/release/v1';OUT=ROOT/'data/release/v2'

def encode_native_categories(categories,is_emotional):
    # Authors' task D is a vector of explicit binary category annotations,
    # not a single dominant category. A nonselected basic category is zero.
    allowed={'anger','other','fear','joy','surprise','sadness','admiration',
             'embarassment','pride','disgust','guilt','jalousie'}
    cats=set(categories)
    if cats-allowed:raise ValueError(f'Unrecognized native categories: {cats-allowed}')
    if cats and not is_emotional:raise ValueError('Non-emotional record with category labels')
    if is_emotional and not cats:raise ValueError('Missing category annotations on emotional record')
    return [int(e in cats) for e in LABELS]

def token_key(text):return hashlib.sha256(' '.join(words(text)).encode()).hexdigest()

def main():
    if (OUT/'manifest.json').exists():raise RuntimeError('Version v2 already exists; validate it or rebuild in a clean copy, never overwrite a trained release')
    started=time.perf_counter();OUT.mkdir(parents=True,exist_ok=True)
    old={s:pd.read_parquet(V1/(s+'.parquet')) for s in ['train','validation','test']}
    weak=pd.read_parquet(V1/'augmentation_train_only.parquet',filters=[('language','==','fr')])
    protected=pd.concat([*old.values(),weak],ignore_index=True)
    protected_texts=protected['text'].tolist();exact=set(protected.text_hash)
    tokens={token_key(t) for t in protected_texts}
    lsh=MinHashLSH(threshold=.75,num_perm=64)
    for i,text in enumerate(protected_texts):
        ss=shingles(text)
        if ss:lsh.insert(str(i),signature(ss))
        if i and i%20000==0:print(f'Protected v1 index {i}/{len(protected)}',flush=True)
    kept=[];excluded=[];candidate_pairs=0
    # Higher-priority holdouts keep their official membership; duplicates in
    # lower-priority subsets are dropped, never moved into training.
    for split in ['test','validation','train']:
        raw=pd.read_parquet(ROOT/'data/raw/emotexttokids'/(split+'.parquet'))
        for i,row in raw.iterrows():
            text=row.target_sentence.strip();h=hash_text(text);tk=token_key(text)
            record_id=hashlib.sha256(f'{SOURCE}|{REVISION}|{split}|{i}'.encode()).hexdigest()
            reason=''
            if not text:reason='empty_target'
            elif h in exact or tk in tokens:reason='exact_or_token_equivalent_to_v1_or_higher_priority_new_record'
            else:
                ss=shingles(text)
                if ss:
                    sig=signature(ss)
                    for other in lsh.query(sig):
                        candidate_pairs+=1
                        if jaccard(ss,shingles(protected_texts[int(other)]))>=.90:
                            reason='near_duplicate_of_v1_or_higher_priority_new_record';break
            if reason:
                excluded.append({'record_id':record_id,'original_split':split,'reason':reason});continue
            labels=encode_native_categories(row.categories,bool(row.is_emotional))
            item=dict(record_id=record_id,text=text,text_hash=h,near_group=h,language='fr',source=SOURCE,
                 source_row_id=f'{split}:{i}',original_split=split,split=split,annotation_type='human_reader',
                 license='CC-BY-SA-4.0 (author dataset-card metadata)',label_schema='emotexttokids_twelve_binary_categories',
                 task='multilabel_six_native',dominant_label=None,
                 source_labels_json=json.dumps({'categories':row.categories.tolist(),'is_emotional':bool(row.is_emotional)},ensure_ascii=False),known_label_count=6)
            item.update({'label_'+e:v for e,v in zip(LABELS,labels)})
            kept.append(item);exact.add(h);tokens.add(tk)
            # Add accepted records so new train/dev/test are mutually deduplicated.
            idx=len(protected_texts);protected_texts.append(text)
            ss=shingles(text)
            if ss:lsh.insert(str(idx),signature(ss))
        print(f'Prepared native {split}; accepted cumulative={len(kept)}',flush=True)
    new=pd.DataFrame(kept)
    combined={s:pd.concat([old[s],new[new.split.eq(s)]],ignore_index=True) for s in old}
    for s,d in combined.items():d.to_parquet(OUT/(s+'.parquet'),index=False)
    new[new.split.eq('test')].to_parquet(OUT/'fresh_french_test.parquet',index=False)
    weak.to_parquet(OUT/'augmentation_train_only.parquet',index=False)
    pd.DataFrame(excluded).to_csv(OUT/'exclusions.csv',index=False)
    for s in combined:
        for other in combined:
            if s!=other:assert not set(combined[s].text_hash)&set(combined[other].text_hash)
    held_hash=set(combined['validation'].text_hash)|set(combined['test'].text_hash)
    assert not set(weak.text_hash)&held_hash
    provenance={'source':SOURCE,'repository':'https://huggingface.co/datasets/TextToKids/EmoTextToKids-sentences',
        'revision':REVISION,'paper':'https://aclanthology.org/2024.wassa-1.14/',
        'authors':'Aline Étienne, Delphine Battistelli, Gwénolé Lecorvé',
        'license':'cc-by-sa-4.0 in author card YAML; prose licensing section is unfilled',
        'annotation':'Six human experts; paper task D explicitly supplies twelve binary categories; project selects the exact six basic categories.',
        'input':'target_sentence only; previous/next sentences excluded from model features',
        'split_protocol':'Official train/validation/test retained; paper says whole documents belong to one split. Document IDs are not provided in Parquet.',
        'domains':'Children-oriented journalistic, encyclopedic and literary texts, not participant diaries.',
        'mismatched_counts':'Downloaded split counts are 19560/2781/5570, differing from prose table 19553/2770/5588; both totals 27911. Actual file counts used.',
        'citation':'Étienne et al. (2024), Emotion Identification for French in Written Texts: Considering Modes of Emotion Expression as a Step Towards Text Complexity Analysis, WASSA 2024.'}
    save_json(OUT/'SOURCES_NEW.json',provenance)
    files={}
    for name in ['train.parquet','validation.parquet','test.parquet','augmentation_train_only.parquet','fresh_french_test.parquet']:
        p=OUT/name;files[name]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
    manifest={'version':'v2','date':'2026-11-19','status':'TRAINING_READY_NEW_NATIVE_FRENCH_HUMAN_SOURCE',
      'parent_manifest_sha256':hashlib.sha256((V1/'manifest.json').read_bytes()).hexdigest(),
      'files':files,'core_by_split':{s:len(d) for s,d in combined.items()},
      'new_native_rows_by_split':new.split.value_counts().to_dict(),'weak_french_train_only_rows':len(weak),
      'new_validation_positive_counts':{e:int(new.loc[new.split.eq('validation'),'label_'+e].eq(1).sum()) for e in LABELS},
      'deduplication':{'protected_v1_rows':len(protected),'new_rows_rejected':len(excluded),'candidate_pairs_checked':candidate_pairs,
          'method':'NFKC/case/whitespace and word-sequence exact; MinHash64 .75 candidate retrieval, exact 3-word Jaccard >=.90 for >=8-word texts; new rows removed against every v1 split and used weak-FR row, then new holdouts prioritized.',
          'limitation':'LSH is approximate and may miss near-duplicates. Source document grouping is reported by authors, not independently verified from unavailable IDs.'},
      'evaluation_protocol':{'fresh_test_source':SOURCE,'legacy_test_status':'Already inspected during v1 error analysis; regression only, not a new blind test.','test_performance_not_used_for_selection':True},
      'limitations':['Native source domain differs from personal journals.','Disgust remains very rare; no robust six-class real-world guarantee.','Author license is recorded, not transferred to other parent sources.','Rare source categories are not semantically merged.','No clinical or prospective validation.']}
    save_json(OUT/'manifest.json',manifest)
    print(json.dumps({'core_by_split':manifest['core_by_split'],'new_native_rows':manifest['new_native_rows_by_split'],'validation_positives':manifest['new_validation_positive_counts'],'excluded':len(excluded),'elapsed_seconds':time.perf_counter()-started}),flush=True)

if __name__=='__main__':main()
