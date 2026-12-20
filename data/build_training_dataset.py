"""Build research training splits with explicit missing-label masks and provenance.

No model is trained. Existing raw files and human annotation packets are untouched.
"""
from pathlib import Path
from collections import Counter
import hashlib, json, re, unicodedata, importlib.metadata, time
import numpy as np
import pandas as pd
from datasketch import MinHash, MinHashLSH

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
OUT=DATA/'release/v1'
OUT.mkdir(parents=True,exist_ok=True)
LABELS=['joy','sadness','anger','fear','surprise','disgust']
FR_LABELS={'joie':'joy','tristesse':'sadness','colère':'anger','peur':'fear','surprise':'surprise','dégoût':'disgust'}
GO_LABELS=['admiration','amusement','anger','annoyance','approval','caring','confusion','curiosity','desire','disappointment','disapproval','disgust','embarrassment','excitement','fear','gratitude','grief','joy','love','nervousness','optimism','pride','realization','relief','remorse','sadness','surprise','neutral']
GO_EKMAN=json.loads((DATA/'research/finalisation/goemotions_ekman_mapping.json').read_text(encoding='utf-8'))
SEED='PFA-DATASET-V1-2026-11-17'
N_PERM=64
THRESHOLD=.90

def norm(text):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(text))).strip().casefold()
def hash_text(text):return hashlib.sha256(norm(text).encode()).hexdigest()
def stable_fraction(key):return int(hashlib.sha256((SEED+'|'+str(key)).encode()).hexdigest()[:16],16)/2**64
def random_split(key):
    n=stable_fraction(key)
    return 'train' if n<.70 else 'validation' if n<.85 else 'test'

def encode_labels(schema,raw):
    """-1=not annotated, 0=explicit negative, 1=positive. Never infer proxies."""
    y={e:-1 for e in LABELS}
    dominant=None;task='partial_multilabel'
    if schema=='goemotions_27_plus_neutral':
        y={e:int(bool(set(raw)&set(GO_EKMAN[e]))) for e in LABELS};task='multilabel_six_published_ekman'
    elif schema=='semeval_eleven':
        y={e:int(raw[e]) for e in LABELS};task='multilabel_six_direct'
    elif schema=='brighter_partial_six':
        y={e:-1 if raw.get(e) is None else int(raw[e]) for e in LABELS}
        task='multilabel_six_direct' if all(v!=-1 for v in y.values()) else 'partial_multilabel'
    elif schema in ['french_narratives_four_dominant','universal_joy_five','carer_six_including_love']:
        dominant=FR_LABELS.get(str(raw).strip().casefold(),str(raw).strip().casefold())
        if dominant in LABELS:y[dominant]=1
        task='dominant_emotion'
    elif schema=='gremo_patient_eight':
        if raw.get('emotionality')=='Non':y={e:0 for e in LABELS}
        else:
            for c in raw.get('categories',[]):
                # Degout / lassitude deliberately has no exact six-label mapping.
                e=FR_LABELS.get(c.strip().casefold())
                if e:y[e]=1
    elif schema=='senwave_ten':
        # Sad is directly annotated. Anxious/Annoyed/Optimistic are not renamed.
        val=raw.get('Sad')
        y['sadness']=-1 if val is None else int(val)
    elif schema=='french_reviews_llm':
        primary=str(raw.get('emotion','')).strip().casefold()
        dominant=FR_LABELS.get(primary)
        secondary=str(raw.get('secondary_emotion') or '').strip().casefold()
        if primary=='neutre' and not secondary:y={e:0 for e in LABELS}
        else:
            for label in [primary,secondary]:
                e=FR_LABELS.get(label)
                if e:y[e]=1
        task='automatic_partial_multilabel'
    else:raise ValueError('Unrecognized schema: '+schema)
    return [y[e] for e in LABELS],task,dominant

def load_rows():
    d=pd.read_parquet(DATA/'processed/candidates_deduplicated.parquet')
    extras=[]
    for split in ['train','validation']:
        f=pd.read_csv(DATA/f'raw/semeval2018_ar_mirror/{split}.tsv',sep='\t')
        assert len(f)==(2278 if split=='train' else 585)
        cats=[c for c in f if c not in ['ID','Tweet']]
        assert set(LABELS)<=set(cats)
        assert f[cats].isin([0,1]).all().all()
        for i,r in f.iterrows():
            extras.append(dict(text=r['Tweet'],source='SemEval2018 Arabic',language='ar',label_schema='semeval_eleven',source_labels_json=json.dumps({c:int(r[c]) for c in cats},sort_keys=True),annotation_type='human_reader',license='NRC research use; citation; NO REDISTRIBUTION',original_split=split,source_row_id=str(r['ID']),notes='Research mirror pinned to revision; official archive returned HTTP 406. Official dev is project test, not original challenge test.',record_id=hashlib.sha256(f'SemEval2018 Arabic|{split}|{r["ID"]}'.encode()).hexdigest()))
    for split in ['train','validation','test']:
        f=pd.read_json(DATA/f'raw/french_reviews_llm/{split}.jsonl',lines=True)
        for i,r in f.iterrows():
            secondary=r.get('secondary_emotion')
            if pd.isna(secondary):secondary=None
            extras.append(dict(text=r['text'],source='French movie reviews automatic',language='fr',label_schema='french_reviews_llm',source_labels_json=json.dumps({'emotion':r['emotion'],'secondary_emotion':secondary},ensure_ascii=False,sort_keys=True),annotation_type='weak_llm',license='CC-BY-4.0 claimed; underlying Allocine terms retained',original_split=split,source_row_id=str(i),notes='Real native reviews; automatic labels. Generated reasoning excluded. Augmentation only; no human evaluation claim.',record_id=hashlib.sha256(f'French reviews automatic|{split}|{i}'.encode()).hexdigest()))
    d=pd.concat([d,pd.DataFrame(extras)],ignore_index=True)
    d['text_hash']=d['text'].map(hash_text)
    d['normalized_text']=d['text'].map(norm)
    assert d['record_id'].is_unique
    encoded=[encode_labels(s,json.loads(r)) for s,r in zip(d['label_schema'],d['source_labels_json'])]
    arr=np.array([r[0] for r in encoded],dtype=np.int8)
    for j,e in enumerate(LABELS):d['label_'+e]=arr[:,j]
    d['task']=[r[1] for r in encoded];d['dominant_label']=[r[2] for r in encoded]
    d['known_label_count']=(arr!=-1).sum(axis=1)
    d['quality_rank']=d['annotation_type'].map({'human_reader':3,'human_self_report':2,'weak_hashtag':0,'weak_llm':0})
    d['weak']=d['annotation_type'].str.startswith('weak')
    return d

def words(text):return re.findall(r'\w+',norm(text))
def shingles(text):
    w=words(text)
    return {(' '.join(w[i:i+3])).encode() for i in range(len(w)-2)} if len(w)>=8 else set()
BASE=MinHash(num_perm=N_PERM,seed=42)
def signature(s):
    m=MinHash(num_perm=N_PERM,seed=42,permutations=BASE.permutations,scheme=BASE.scheme)
    m.update_batch(sorted(s))
    return m
def jaccard(a,b):return len(a&b)/len(a|b) if a or b else 0.

def cluster_core(d):
    """Approximate retrieval, exact Jaccard confirmation; misses remain possible."""
    texts=d['text'].tolist();hashes=d['text_hash'].tolist()
    checksum=hashlib.sha256(('\n'.join(hashes)+f'|3grams|{N_PERM}|{THRESHOLD}|v1').encode()).hexdigest()
    cache=OUT/'near_groups.parquet';cachemeta=OUT/'near_groups_manifest.json'
    if cache.exists() and cachemeta.exists():
        old=json.loads(cachemeta.read_text(encoding='utf-8'))
        if old.get('input_checksum')==checksum:
            print('Reusing matching near-duplicate cache',flush=True)
            groups=pd.read_parquet(cache)
            return groups['near_group'].tolist(),old
    n=len(d);parent=list(range(n))
    def find(a):
        while parent[a]!=a:parent[a]=parent[parent[a]];a=parent[a]
        return a
    def union(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    exact={};token_exact={};lsh=MinHashLSH(threshold=.75,num_perm=N_PERM)
    edges=0;tested=0;indexed=0
    for i,t in enumerate(texts):
        h=hashes[i]
        if h in exact:union(i,exact[h])
        else:exact[h]=i
        w=words(t);tk=hashlib.sha256(' '.join(w).encode()).hexdigest()
        if tk in token_exact:
            union(i,token_exact[tk])
        else:
            token_exact[tk]=i
            ss=shingles(t)
            if ss:
                sig=signature(ss)
                for candidate in sorted(lsh.query(sig)):
                    j=int(candidate);other=shingles(texts[j]);tested+=1
                    if jaccard(ss,other)>=THRESHOLD:union(i,j);edges+=1
                lsh.insert(str(i),sig);indexed+=1
        if i and i%5000==0:print(f'Near-duplicate grouping {i}/{n}',flush=True)
    roots=[find(i) for i in range(n)]
    names={}
    for i,r in enumerate(roots):names[r]=min(names.get(r,hashes[i]),hashes[i])
    groups=[names[r] for r in roots]
    meta={'input_checksum':checksum,'rows':n,'groups':len(set(groups)),'exact_jaccard_threshold':THRESHOLD,'lsh_retrieval_threshold':.75,'num_perm':N_PERM,'confirmed_fuzzy_edges':edges,'candidate_pairs_checked':tested,'indexed_texts':indexed,'method':'NFKC/case/whitespace exact; same word sequence; 3-word shingles MinHash LSH candidates confirmed with exact Jaccard. At least 8 words for LSH.','limitations':'Probabilistic candidate retrieval can miss near-duplicates. No semantic paraphrase guarantee.'}
    pd.DataFrame({'record_id':d['record_id'],'text_hash':hashes,'near_group':groups}).to_parquet(cache,index=False)
    cachemeta.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    return groups,meta

def proposed_split(r):
    if r['source']=='French Emotional Narratives':return 'test'
    if r['source']=='GREMO-LING':return 'test'
    if r['source']=='SemEval2018 Arabic':
        if r['original_split']=='validation':return 'test'
        return 'validation' if stable_fraction(r['text_hash'])>=.90 else 'train'
    if r['original_split'] in ['train','validation','test'] and r['source'] in ['GoEmotions','BRIGHTER']:
        return r['original_split']
    return random_split(r['near_group'])

def finish_core(d):
    d=d.copy().reset_index(drop=True)
    d['near_group'],near_meta=cluster_core(d)
    d['proposed_split']=[proposed_split(r) for _,r in d.iterrows()]
    rank={'train':0,'validation':1,'test':2}
    d['_split_rank']=d['proposed_split'].map(rank)
    owner=d.groupby('near_group')['_split_rank'].transform('max')
    cross=d[d['_split_rank'].ne(owner)].copy()
    cross['excluded_reason']='near_group_owned_by_higher_priority_holdout'
    kept=d[d['_split_rank'].eq(owner)].copy()
    # Retain one representative per group to avoid counting repetitive test cases.
    kept=kept.sort_values(['quality_rank','known_label_count','record_id'],ascending=[False,False,True])
    redundant=kept[kept.duplicated('near_group',keep='first')].copy()
    redundant['excluded_reason']='duplicate_or_near_duplicate_representative_removed'
    kept=kept.drop_duplicates('near_group').copy()
    kept['split']=kept['proposed_split']
    assert kept['text_hash'].is_unique and kept['near_group'].is_unique
    assert kept.loc[kept['source'].eq('GREMO-LING'),'split'].eq('test').all()
    return kept,pd.concat([cross,redundant],ignore_index=True),near_meta

def check_augmentation(weak,core):
    """Weak labels remain train-only, checked against actual validation and test."""
    held=core[core['split'].isin(['validation','test'])]
    held_tokens={hashlib.sha256(' '.join(words(t)).encode()).hexdigest() for t in held['text']}
    held_hashes=set(held['text_hash'])
    lsh=MinHashLSH(threshold=.75,num_perm=N_PERM)
    held_texts=held['text'].tolist()
    for i,t in enumerate(held_texts):
        ss=shingles(t)
        if ss:lsh.insert(str(i),signature(ss))
    reasons=[];pair_count=0
    # Never use weak-labelled items as a human test, regardless of their original split.
    for i,(_,r) in enumerate(weak.iterrows()):
        t=r['text'];tk=hashlib.sha256(' '.join(words(t)).encode()).hexdigest()
        reason=''
        if r['text_hash'] in held_hashes or tk in held_tokens:reason='exact_or_token_equivalent_to_holdout'
        else:
            ss=shingles(t)
            if ss:
                for cand in sorted(lsh.query(signature(ss))):
                    pair_count+=1
                    if jaccard(ss,shingles(held_texts[int(cand)]))>=THRESHOLD:
                        reason='near_duplicate_of_holdout';break
        reasons.append(reason)
        if i and i%10000==0:print(f'Augmentation holdout checks {i}/{len(weak)}',flush=True)
    w=weak.copy();w['excluded_reason']=reasons
    out=w[w['excluded_reason'].eq('')].copy();removed=w[w['excluded_reason'].ne('')].copy()
    out['split']='train';out['near_group']=out['text_hash']
    return out,removed,{'holdout_rows':len(held),'candidate_pairs_checked':pair_count,'removed':len(removed),'scope':'Exact/token hashes and approximate MinHash candidates confirmed with Jaccard >=0.90 against validation/test. No author or semantic-paraphrase guarantee.'}

def stats(d):
    counts=[]
    for (lang,split),g in d.groupby(['language','split']):
        counts.append({'language':lang,'split':split,'rows':len(g),'positives':{e:int(g['label_'+e].eq(1).sum()) for e in LABELS},'known_negatives':{e:int(g['label_'+e].eq(0).sum()) for e in LABELS},'unannotated':{e:int(g['label_'+e].eq(-1).sum()) for e in LABELS}})
    return counts

def run():
    start=time.time();d=load_rows();total=len(d)
    print(f'Loaded {total} rows, label schemas preserved',flush=True)
    reserved=set(json.loads((DATA/'readiness/reserved_annotation_hashes.json').read_text(encoding='utf-8'))['hashes'])
    reservations=d[d['text_hash'].isin(reserved)].copy();reservations['excluded_reason']='optional_annotation_reservation_not_required_for_release'
    d=d[~d['text_hash'].isin(reserved)].copy()
    no_targets=d[d['known_label_count'].eq(0)].copy();no_targets['excluded_reason']='no_compatible_target_annotation'
    d=d[d['known_label_count'].gt(0)].copy()
    literature=d[d['language'].eq('arq')].copy();literature['excluded_reason']='mixed_literary_source_outside_personal_journal_scope'
    d=d[~d['language'].eq('arq')].copy()
    weak=d[d['weak']].copy();strong=d[~d['weak']].copy()
    print(f'Core candidate rows {len(strong)}; weak augmentation candidates {len(weak)}',flush=True)
    core,excluded_core,near=finish_core(strong)
    print(f'Core partitioned into {len(core)} unique groups',flush=True)
    # Stable order and exact dedup before the more expensive holdout check.
    weak=weak.sort_values(['quality_rank','known_label_count','record_id'],ascending=[False,False,True])
    dupweak=weak[weak.duplicated('text_hash')].copy();dupweak['excluded_reason']='duplicate_augmentation_text'
    weak=weak.drop_duplicates('text_hash')
    weak,excluded_weak,weak_check=check_augmentation(weak,core)
    cols=['record_id','text','text_hash','near_group','language','source','source_row_id','original_split','split','annotation_type','license','label_schema','task','dominant_label','source_labels_json','known_label_count']+['label_'+e for e in LABELS]
    for split in ['train','validation','test']:
        part=core[core['split'].eq(split)].sort_values('record_id')
        part[cols].to_parquet(OUT/(split+'.parquet'),index=False)
    weak[cols].sort_values('record_id').to_parquet(OUT/'augmentation_train_only.parquet',index=False)
    exclusions=pd.concat([reservations,no_targets,literature,excluded_core,dupweak,excluded_weak],ignore_index=True)
    exclcols=['record_id','source','language','source_row_id','text_hash','excluded_reason']
    exclusions[exclcols].to_parquet(OUT/'exclusions.parquet',index=False)
    assert len(core)+len(weak)+len(exclusions)==total
    sets={s:set(core.loc[core['split'].eq(s),'text_hash']) for s in ['train','validation','test']}
    assert not sets['train']&sets['validation'] and not sets['train']&sets['test'] and not sets['validation']&sets['test']
    assert not (sets['validation']|sets['test'])&set(weak['text_hash'])
    assert not core['weak'].any()
    for e in LABELS:assert core['label_'+e].isin([-1,0,1]).all()
    assert not (sets['train']|set(weak['text_hash']))&reserved
    counts=stats(core);weakcounts=stats(weak)
    gaps=[]
    for lang in ['fr','ar','en']:
        test=core[core['language'].eq(lang)&core['split'].eq('test')]
        for e in LABELS:
            pos=int(test['label_'+e].eq(1).sum());neg=int(test['label_'+e].eq(0).sum())
            if pos==0 or neg==0:gaps.append({'language':lang,'emotion':e,'positive_test':pos,'negative_test':neg,'issue':'A complete binary test for this emotion is unavailable; do not claim it validated.'})
            elif pos<30:gaps.append({'language':lang,'emotion':e,'positive_test':pos,'negative_test':neg,'issue':'Small positive support; report uncertainty. 30 is a reporting flag, not proof of statistical sufficiency.'})
    manifest={'version':'v1','date':'2026-11-17','status':'TRAINING_FORMAT_READY_WITH_DECLARED_EVALUATION_GAPS','full_trilingual_six_emotion_validation':False,'target_labels':LABELS,'encoding':{'1':'annotated positive','0':'annotated negative','-1':'not annotated / incompatible category; mask out of loss and metrics'},'input_rows':total,'core_rows':len(core),'core_by_split':core['split'].value_counts().to_dict(),'augmentation_rows':len(weak),'augmentation_default_enabled':False,'exclusions':len(exclusions),'exclusion_reasons':exclusions['excluded_reason'].value_counts().to_dict(),'core_counts':counts,'augmentation_counts':weakcounts,'near_duplicate_control':near,'augmentation_holdout_control':weak_check,'evaluation_gaps':gaps,'split_policies':{'GoEmotions':'Official splits retained where safe; conflicting near-group training examples removed. Published author Ekman mapping groups 27 labels into six emotions; original labels preserved.','BRIGHTER':'Official splits retained; English disgust remains unknown. Darija ary reported separately from ar.','SemEval2018 Arabic':'Official train: ~90% project train, ~10% validation by deterministic hash. Official dev: project test. This is NOT original challenge test.','French Emotional Narratives':'Whole distinct source reserved as test of four dominant emotions; no claim of full six-label annotations.','GREMO-LING':'Entire source held out for test because patient IDs are not released. No GREMO-LING text in training/validation. Disgust/lassitude remains unmapped. Clinical-source results reported separately.','Universal Joy / SenWave':'Unsplit source rows assigned deterministically by grouped-text hash, 70/15/15. Labels keep their original scope.','weak_sources':'All original weak splits merged into optional TRAIN ONLY augmentation, never human validation/test.'},'limitations':['French surprise and strict disgust still lack an independent human-annotated six-emotion test in the selected licensed sources.','Single/dominant annotations provide positive supervision, not fabricated negatives for other emotions.','Patient, author and original-document independence cannot be certified when IDs are not released.','LSH retrieval is approximate and can miss near-duplicates; no semantic-paraphrase guarantee.','No dataset quantity guarantees field effectiveness. No model training or field evaluation performed.','The 1800 manual annotation tasks are optional and no longer a prerequisite for this research release.','NRC SemEval text is research-only and must not be redistributed; this output is a local working copy, not a public dataset publication.'],'dependencies':{x:importlib.metadata.version(x) for x in ['pandas','numpy','pyarrow','datasketch','scipy']},'elapsed_seconds':round(time.time()-start,2)}
    manifest['files']={p.name:{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(OUT.glob('*.parquet'))}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'label_mapping.json').write_text(json.dumps({'labels':LABELS,'goemotions_published_ekman_mapping':GO_EKMAN,'goemotions_mapping_provenance':json.loads((DATA/'research/finalisation/goemotions_mapping_source.json').read_text(encoding='utf-8')),'french_exact_mapping':FR_LABELS,'rules':['Use the published author Ekman mapping for GoEmotions and exact compatible target names for other schemas; preserve original annotations.','Do not map Anxious to fear, Annoyed to anger, Optimistic to joy, or Degout/lassitude to disgust.','A missing label is -1, never 0.','Dominant labels annotate a positive; other emotions remain unknown.','Only explicit non-emotional/neutral rows can supply all-target negatives in relevant source schemas.','Review neutral/secondary combinations under the same conservative unknown-label rule.']},ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['DATASET PFA - VERSION DE TRAVAIL v1','', 'Statut : format entraînement prêt, avec limites d’évaluation explicites.','Couverture trilingue complète des six émotions : NON VALIDÉE.','',f'Train principal : {manifest["core_by_split"].get("train",0)} textes.',f'Validation : {manifest["core_by_split"].get("validation",0)} textes.',f'Test : {manifest["core_by_split"].get("test",0)} textes.',f'Augmentation facultative : {len(weak)} textes à labels faibles, entraînement uniquement.','', 'UTILISATION', 'Lire les fichiers Parquet avec pandas ou pyarrow. Les colonnes label_joy, label_sadness, label_anger, label_fear, label_surprise, label_disgust valent 1, 0 ou -1.', 'Ignorer les -1 dans la perte et les métriques. Ne pas remplacer les -1 par zéro.', 'Pour un classifieur sklearn par émotion, ne conserver que les lignes où cette émotion vaut 0 ou 1.', 'Pour évaluer des labels dominants, rapporter une métrique distincte sur les catégories réellement annotées. Ne pas mélanger une exactitude dominante à un F1 multi-étiquette.', 'Commencer avec train.parquet ; augmentation_train_only.parquet est désactivé par défaut et doit conserver sa nature de labels faibles.', '', 'ÉVALUATION', 'Présenter les résultats par langue, émotion, type d’annotation et source. La darija (ary) ne remplace pas l’arabe (ar).', 'Les tests FR ne valident pas six émotions exhaustives : consulter les manques dans manifest.json.', 'Le test arabe est dérivé du dev officiel de SemEval ; ce n’est pas le test original du défi.', '', 'CONTRÔLES EFFECTUÉS', 'Aucun hash exact partagé entre train/validation/test ; groupes de textes proches détectés séparés ; augmentation vérifiée contre les holdouts selon méthode documentée.', 'La recherche de quasi-doublons est probabiliste. Les auteurs/patients ne peuvent pas être séparés lorsque leurs IDs ne sont pas diffusés.', '', 'LICENCES ET DONNÉES', 'Conserver la provenance et les restrictions par ligne. Usage local de recherche ; ne pas publier les textes SemEval/NRC.', 'Les critiques françaises ajoutées sont des textes humains réels avec labels automatiques ; les raisonnements générés sont exclus des fichiers de travail.', 'EmoDIFT et HappyDB restent hors de cette version faute de licence explicite repérée.', '', 'Le lot manuel de 1800 textes est facultatif et préservé. Aucun modèle n’a été entraîné.','', 'LIMITES RESTANTES']+['- '+x for x in manifest['limitations']]
    (OUT/'LISEZ_MOI.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:manifest[k] for k in ['status','core_rows','core_by_split','augmentation_rows','exclusions','evaluation_gaps','elapsed_seconds']},ensure_ascii=True,indent=2),flush=True)

if __name__=='__main__':run()
