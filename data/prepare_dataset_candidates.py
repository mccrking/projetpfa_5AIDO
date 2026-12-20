"""Normalize licensed research candidates; preserve label schemas; do not train a model."""
from pathlib import Path
import json,hashlib,re,unicodedata,zipfile,io
from collections import Counter
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
OUT=DATA/'processed'
OUT.mkdir(exist_ok=True)
def normalize(text):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(text))).strip().casefold()
def hash_text(text):return hashlib.sha256(normalize(text).encode()).hexdigest()
frames=[]
def add(df,text,source,language,schema,labels,quality,license_info,split='unsplit',source_ids=None,notes='',priority=5):
 d=pd.DataFrame({'text':df[text].fillna('').astype(str).tolist()})
 d['source']=source;d['language']=language;d['label_schema']=schema
 d['source_labels_json']=[json.dumps(x,ensure_ascii=False,sort_keys=True) for x in labels]
 d['annotation_type']=quality;d['license']=license_info;d['original_split']=split
 d['source_row_id']=[str(x) for x in (source_ids if source_ids is not None else list(df.index))]
 d['notes']=notes;d['source_priority']=priority;frames.append(d)

go_names=['admiration','amusement','anger','annoyance','approval','caring','confusion','curiosity','desire','disappointment','disapproval','disgust','embarrassment','excitement','fear','gratitude','grief','joy','love','nervousness','optimism','pride','realization','relief','remorse','sadness','surprise','neutral']
for split in ['train','validation','test']:
 df=pd.read_parquet(DATA/f'raw/go_emotions/{split}.parquet')
 add(df,'text','GoEmotions','en','goemotions_27_plus_neutral',[[go_names[int(x)] for x in xs] for xs in df['labels']],'human_reader','Apache-2.0 (HF card)',split,df['id'].tolist(),priority=10)

for code in ['ary','arq','eng']:
 for split in ['train','dev','test']:
  df=pd.read_parquet(DATA/f'raw/brighter_{code}/{split}.parquet')
  cols=['anger','disgust','fear','joy','sadness','surprise']
  labels=[{c:None if pd.isna(r[c]) else int(r[c]) for c in cols} for _,r in df.iterrows()]
  add(df,'text','BRIGHTER',{'ary':'ary','arq':'arq','eng':'en'}[code],'brighter_partial_six',labels,'human_reader','CC-BY-4.0 (HF card)',{'dev':'validation'}.get(split,split),df['id'].tolist(),'Multiple shared tracks; absent labels remain null. ARQ includes literary source.',8)

df=pd.read_parquet(DATA/'raw/french_narratives/train.parquet').copy()
df['combined_text']=['\n'.join(f'{c}: {r[c]}' for c in ['Behavior','Feeling','Thinking','Reason'] if pd.notna(r[c])) for _,r in df.iterrows()]
add(df,'combined_text','French Emotional Narratives','fr','french_narratives_four_dominant',df['Emotion'].str.strip().tolist(),'human_self_report','CC-BY-NC-4.0','unsplit',notes='Four-class dominant emotion, not exhaustive six-class multilabel. Author ID unavailable.',priority=9)

df=pd.read_parquet(DATA/'raw/universal_joy/fr.parquet')
add(df,'text','Universal Joy','fr','universal_joy_five',df['emotion'].tolist(),'human_self_report','CC-BY-4.0','unsplit',notes='Facebook feeling tags mapped by authors to five emotions; not external six-class annotation.',priority=8)

with zipfile.ZipFile(DATA/'raw/gremo_ling/GREMO-LING_LREC_dataset.zip') as z:
 df=pd.read_csv(io.BytesIO(z.read('GREMO-LING_LREC_dataset/GREMO-LING_LREC_dataset.csv')),sep=';')
labels=[{'emotionality':r['emotionnalite'],'polarity':None if pd.isna(r['polarite']) else r['polarite'],'categories':[str(x) for x in [r['categ_emo1'],r['categ_emo2']] if pd.notna(x)]} for _,r in df.iterrows()]
add(df,'text','GREMO-LING','fr','gremo_patient_eight',labels,'human_reader','CC-BY-NC-4.0 (inside data archive)','unsplit',notes='Clinical transcripts from 8 participants; no patient ID in released CSV. Degout/lassitude not silently mapped to strict disgust. No patient-independent split claimed.',priority=9)

for code in ['ar','en']:
 df=pd.read_csv(DATA/f'raw/senwave_{code}/data.csv')
 text='text' if code=='ar' else 'Tweet'
 cols=[x for x in df.columns if x not in ['text','Tweet','ID','sentiment_id']]
 labels=[{c:None if pd.isna(r[c]) else int(r[c]) for c in cols} for _,r in df.iterrows()]
 add(df,text,'SenWave',code,'senwave_ten',labels,'human_reader','Research noncommercial; Apache-2.0 also stated','unsplit',notes='Keep original labels; no automatic Anxious=>fear or Annoyed=>anger.',priority=8)

df=pd.read_parquet(DATA/'raw/carer_emotion/unsplit.parquet')
names=['sadness','joy','love','anger','fear','surprise']
add(df,'text','CARER','en','carer_six_including_love',[names[int(x)] for x in df['label']],'weak_hashtag','Education/research only','unsplit',notes='Weak labels; training augmentation candidates only, never human gold.',priority=1)

all_data=pd.concat(frames,ignore_index=True)
initial=len(all_data)
all_data['normalized_text']=all_data['text'].map(normalize)
all_data['text_hash']=all_data['normalized_text'].map(lambda x:hashlib.sha256(x.encode()).hexdigest())
all_data['record_id']=[hashlib.sha256((str(s)+'|'+str(l)+'|'+str(sp)+'|'+str(r)).encode()).hexdigest() for s,l,sp,r in zip(all_data['source'],all_data['language'],all_data['original_split'],all_data['source_row_id'])]
assert all_data['record_id'].is_unique
empty=all_data['normalized_text'].eq('')
quarantined=[all_data[empty].assign(quarantine_reason='empty_text')]
d=all_data[~empty].copy()
# Label conflicts are compared only under the same source schema and language.
gcols=['source','language','label_schema','text_hash']
conflict_counts=d.groupby(gcols)['source_labels_json'].nunique()
bad_index=conflict_counts[conflict_counts.gt(1)].index
bad=pd.MultiIndex.from_frame(d[gcols]).isin(bad_index)
quarantined.append(d[bad].assign(quarantine_reason='conflicting_source_labels_for_same_normalized_text'))
d=d[~bad].copy()

reserved=set(json.loads((DATA/'readiness/reserved_annotation_hashes.json').read_text(encoding='utf-8'))['hashes'])
roles={'test':'source_test_candidates','validation':'source_validation_candidates','train':'train_candidates','unsplit':'unsplit_candidates'}
d['usage']=d['original_split'].map(roles)
d.loc[d['text_hash'].isin(reserved),'usage']='reserved_for_human_annotation'
# Weak data cannot be a human-annotated source test; no final benchmark is asserted here.
rank={'reserved_for_human_annotation':5,'source_test_candidates':4,'source_validation_candidates':3,'train_candidates':2,'unsplit_candidates':1}
d['usage_rank']=d['usage'].map(rank)
d=d.sort_values(['usage_rank','source_priority','record_id'],ascending=[False,False,True])
duplicate=d.duplicated('text_hash',keep='first')
dedup=d[duplicate].copy()
kept=d[~duplicate].copy()
# Exclude raw text-normalization helper but preserve the original text.
export_cols=[c for c in kept if c not in ['normalized_text','usage_rank','source_priority']]
kept[export_cols].to_parquet(OUT/'candidates_deduplicated.parquet',index=False)
dedup[['record_id','source','language','text_hash','source_row_id','original_split','usage']].to_parquet(OUT/'duplicates_removed.parquet',index=False)
q=pd.concat(quarantined,ignore_index=True)
q[[c for c in q if c not in ['normalized_text','source_priority']]].to_parquet(OUT/'quarantine.parquet',index=False)

assert kept['text_hash'].is_unique
assert len(kept)+len(dedup)+len(q)==initial
assert not kept[kept['usage'].eq('train_candidates')]['text_hash'].isin(reserved).any()
assert len(reserved)==1800
assert set(kept['annotation_type'])<=set(['human_reader','human_self_report','weak_hashtag'])
assert kept['license'].notna().all()
stats={'status':'RESEARCH_CANDIDATES_NOT_MODEL_READY','input_rows':initial,'empty_rows_quarantined':int(empty.sum()),'conflicting_rows_quarantined':len(q)-int(empty.sum()),'duplicate_rows_removed':len(dedup),'unique_candidate_texts':len(kept),'by_source_language':kept.groupby(['source','language']).size().reset_index(name='texts').to_dict(orient='records'),'by_usage':kept['usage'].value_counts().to_dict(),'weak_label_rows':int(kept['annotation_type'].eq('weak_hashtag').sum()),'target_language_fr_rows':int(kept['language'].eq('fr').sum()),'checks':{'empty_texts_in_candidates':int(kept['normalized_text'].eq('').sum()),'duplicate_hashes_in_candidates':int(kept['text_hash'].duplicated().sum()),'annotation_reserved_hashes_in_train_candidates':int(kept[kept['usage'].eq('train_candidates')]['text_hash'].isin(reserved).sum())},'limits':['Label schemas intentionally not collapsed. Not a common six-emotion supervised training table.','Candidate roles are not a validated final benchmark. No model has been trained.','No author-independent evaluation claimed when source author IDs are absent.','Near-duplicate detection and author grouping remain open.','Unlicensed EmoDIFT and HappyDB are excluded from this processed candidate pack, raw copies preserved.','The French annotation pool uses Universal Joy; GoEmotions official test and SenWave AR supply the other candidate tasks.','Some reserved texts may be in quarantine due to original conflicting labels; annotation tasks remain reserved and source labels are not trusted for them.']}
(OUT/'preparation_report.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(stats,ensure_ascii=True,indent=2))
