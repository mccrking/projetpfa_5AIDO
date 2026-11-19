"""Reusable local AI interface, independent of Flutter and FastAPI."""
import json
from pathlib import Path
import numpy as np
from ai.common import ROOT,LABELS

class RecommendedEmotionAnalyzer:
    """Lazy model registry; stores model weights only, never journal entries."""
    def __init__(self,device=None):
        selected=ROOT/'models/runtime_selection.json'
        if not selected.exists():selected=ROOT/'models/v2_selection.json'
        self.selection=json.loads(selected.read_text(encoding='utf-8'))
        self.device=device;self.models={}
    def analyze(self,text,language):
        if language not in self.selection['selected_by_language']:raise ValueError('Unsupported language')
        chosen=self.selection['selected_by_language'][language]
        if chosen not in self.models:self.models[chosen]=EmotionAnalyzer(chosen,device=self.device)
        result=self.models[chosen].analyze(text,language)
        result['model_selection_basis']=self.selection.get('basis_by_language',{}).get(language,'per-language observed validation macro-F1; no fresh-test tuning')
        return result

def make_analyzer(kind='recommended',device=None):
    if kind=='recommended':
        if (ROOT/'models/v2_selection.json').exists():return RecommendedEmotionAnalyzer(device)
        return EmotionAnalyzer('transformer',device)
    return EmotionAnalyzer(kind,device)

class EmotionAnalyzer:
    def __init__(self,kind='baseline',device=None):
        if kind not in {'baseline','transformer','baseline_v2','transformer_v2'}:raise ValueError('Unknown model kind')
        self.kind=kind
        self.family=kind.split('_v')[0];self.version=2 if kind.endswith('_v2') else 1
        folder=ROOT/'models'/(kind if self.version==2 else kind+'_v1')
        self.policy=None
        if self.version==2:self.policy=json.loads((folder/'threshold_policy.json').read_text(encoding='utf-8'))
        if self.family=='baseline':
            import joblib
            self.bundle=joblib.load(folder/'model.joblib') # trusted, locally created artifact only
            self.thresholds=np.asarray(self.bundle['thresholds'])
        elif self.family=='transformer':
            import torch
            from transformers import AutoTokenizer
            from ai.transformer_model import EmotionTransformer
            self.device=torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu'))
            self.model=EmotionTransformer.load(folder/'best').to(self.device).eval()
            self.tokenizer=AutoTokenizer.from_pretrained(folder/'tokenizer',local_files_only=True)
            self.thresholds=np.array(self.policy['global'] if self.policy else json.loads((folder/'thresholds.json').read_text())['thresholds'])
        else:raise ValueError('Unknown model kind')

    def probabilities(self,texts):
        if self.family=='baseline':
            from scipy.sparse import hstack
            x=hstack([self.bundle['word'].transform(texts),self.bundle['char'].transform(texts)],format='csr')
            return np.column_stack([m.predict_proba(x)[:,1] for m in self.bundle['models']])
        from ai.transformer_model import predict_batches
        return predict_batches(self.model,self.tokenizer,list(texts),self.device)

    def analyze(self,text,language):
        if language not in {'fr','en','ar','ary'}:raise ValueError('Expected explicit fr, en, ar or ary language')
        if not isinstance(text,str) or not text.strip():raise ValueError('Empty journal entry')
        if len(text)>20000:raise ValueError('Entry exceeds 20,000 characters')
        if not any(c.isalpha() for c in text):return {'status':'abstained','reason':'no_alphabetic_text','emotions':[]}
        truncated=False
        if self.family=='transformer':
            truncated=len(self.tokenizer(text,add_special_tokens=True,truncation=False,return_attention_mask=False,verbose=False)['input_ids'])>128
        scores=self.probabilities([text])[0]
        unsupported={'surprise','disgust'} if language=='fr' else set()
        thresholds=self.thresholds;support=None
        if self.policy:
            local=self.policy['by_language'].get(language)
            if local:
                thresholds=np.array(local['thresholds']);support=local['labels']
                unsupported={e for e,info in support.items() if info['status']!='language_validated'}
            else:unsupported=set(LABELS)
        labels=[e for j,e in enumerate(LABELS) if e not in unsupported and scores[j]>=thresholds[j]]
        experimental=(language=='fr' and self.version==1) or language=='ary'
        return {'status':('partial_context' if truncated else ('experimental_estimate' if experimental else 'estimated')) if labels else 'abstained','reason':('only_first_128_tokens_analyzed' if truncated else ('language_task_experimental' if experimental else None)) if labels else 'no_supported_label_above_validation_threshold',
           'language':language,'model':self.kind,'emotions':labels,
           'scores':{e:float(scores[j]) for j,e in enumerate(LABELS)},
           'score_semantics':'uncalibrated classifier outputs; not clinical confidence',
           'unsupported_for_validated_display':sorted(unsupported),
           'validation_support':support,
           'warnings':(['Arabic surprise has only 13 test positives.'] if language=='ar' else [])+
                      (['Darija is experimental and evaluated separately.'] if language=='ary' else [])+
                      (['French validation covers dominant-four classification only; multilabel outputs and global thresholds remain experimental.'] if language=='fr' and self.version==1 else [])+
                      (['Provisional labels with insufficient local validation support are excluded from displayed emotions.'] if self.version==2 and unsupported else [])+
                      (['Only the first 128 tokens were analyzed.'] if truncated else []),
           'maximum_context_tokens':128 if self.family=='transformer' else None,
           'context_truncated':truncated,
           'clinical_interpretation':False}
