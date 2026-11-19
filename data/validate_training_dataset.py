"""Independent structural validation of the saved release, without model training."""
from pathlib import Path
import json,hashlib
import pandas as pd
from dataset_io import LABELS,multilabel_targets,binary_task

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'release/v1'

def run():
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    frames={s:pd.read_parquet(OUT/(s+'.parquet')) for s in ['train','validation','test']}
    aug=pd.read_parquet(OUT/'augmentation_train_only.parquet')
    checks={}
    for split,df in frames.items():
        assert len(df)==manifest['core_by_split'][split]
        assert not df['annotation_type'].str.startswith('weak').any()
        assert df['text'].str.strip().ne('').all()
        assert df['split'].eq(split).all()
        assert df['record_id'].is_unique and df['text_hash'].is_unique and df['near_group'].is_unique
        assert df[['label_'+e for e in LABELS]].isin([-1,0,1]).all().all()
        target,mask=multilabel_targets(df)
        assert target.shape==mask.shape==(len(df),6)
        assert (mask.sum(axis=1)>0).all()
        assert (target[mask==0]==0).all()
        assert (mask==df[['label_'+e for e in LABELS]].ne(-1).to_numpy()).all()
        for emotion in LABELS:
            text,y,ids=binary_task(df,emotion)
            assert len(y)==int(df['label_'+emotion].isin([0,1]).sum())
            assert set(y)<=set([0,1])
        checks[split]={'rows':len(df),'languages':df['language'].value_counts().to_dict(),'no_empty_texts':True,'unique_texts_and_near_groups':True,'missing_label_mask_verified':True}
    for a,b in [('train','validation'),('train','test'),('validation','test')]:
        for key in ['text_hash','near_group','record_id']:
            assert not set(frames[a][key])&set(frames[b][key]),(a,b,key)
    held=pd.concat([frames['validation'],frames['test']],ignore_index=True)
    assert not set(aug['text_hash'])&set(held['text_hash'])
    assert aug['annotation_type'].str.startswith('weak').all() and aug['split'].eq('train').all()
    assert not frames['train']['source'].eq('GREMO-LING').any()
    assert not frames['validation']['source'].eq('GREMO-LING').any()
    assert frames['test']['source'].eq('GREMO-LING').any()
    assert frames['test'].loc[frames['test']['source'].eq('SemEval2018 Arabic'),'original_split'].eq('validation').all()
    assert not pd.concat(list(frames.values()))['source'].isin(['HappyDB','EmoDIFT']).any()
    for name,info in manifest['files'].items():
        p=OUT/name
        assert p.stat().st_size==info['bytes']
        assert hashlib.sha256(p.read_bytes()).hexdigest()==info['sha256'],name
    assert manifest['full_trilingual_six_emotion_validation'] is False
    fr_test=frames['test'][frames['test']['language'].eq('fr')]
    assert fr_test['label_surprise'].eq(1).sum()==0
    assert fr_test['label_disgust'].eq(1).sum()==0
    report={'status':'PASS_TECHNICAL_CHECKS_WITH_DOCUMENTED_COVERAGE_GAPS','splits':checks,'augmentation_rows':len(aug),'cross_split_exact_and_detected_near_group_intersections':0,'file_hashes_verified':True,'weak_labels_excluded_from_human_evaluation':True,'clinical_source_held_out_as_whole':True,'french_surprise_disgust_human_test_missing':True,'field_effectiveness_measured':False,'model_trained':False}
    (OUT/'validation_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))

if __name__=='__main__':run()
