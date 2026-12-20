"""Read-only tool assistant: semantic routing, bounded calls, source-grounded templates.

No generative LLM, diagnosis, persistent user memory, or autonomous modification.
The caller must supply the actor identity from its trusted authentication layer.
"""
from datetime import date,timedelta
from collections import Counter
import re,time,unicodedata
import numpy as np
from ai.themes import extract_themes,extractive_review
from ai.journal_tools import validate_entries

INTENTS=['stats','themes','search','compare','review']
PROTOTYPES={
 'stats':['Quelle est mon humeur moyenne cette semaine ?','Montre les statistiques de mes ressentis.',
          'What was my average mood this week?','Show my mood statistics.',
          'ما متوسط مزاجي هذا الأسبوع؟','اعرض إحصائيات المزاج.'],
 'themes':['Quels thèmes reviennent dans mon journal ?','Quels sujets évoquent mes écrits ?',
           'What topics recur in my journal?','Which subjects do my entries mention?',
           'ما المواضيع المتكررة في مذكراتي؟','اعرض مواضيع كتاباتي.'],
 'search':['Retrouve mes entrées sur le sommeil.','Cherche les passages concernant les examens.',
           'Find my entries about sleep.','Search for passages mentioning exams.',
           'ابحث عن مذكراتي حول النوم.','جد المقاطع التي تذكر الامتحانات.'],
 'compare':['Compare mon humeur entre deux périodes.','Quelle différence entre cette semaine et la précédente ?',
            'Compare my mood between two periods.','How does this week differ from last week?',
            'قارن مزاجي بين فترتين.','ما الفرق بين هذا الأسبوع والأسبوع الماضي؟'],
 'review':['Prépare un bilan de mon journal.','Résume ma semaine avec des extraits.',
           'Prepare a review of my journal.','Summarize my week with excerpts.',
           'لخص مذكراتي مع اقتباسات.','أعد ملخصا لأسبوعي.']}

def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.lower()) if unicodedata.category(c)!='Mn')

class RuleRouter:
    def route(self,query):
        q=normalize(query)
        patterns={'compare':r'compar|difference|differ|قارن|الفرق',
          'search':r'cherch|retrouv|find|search|ابحث|جد المقاطع',
          'review':r'bilan|resum|summari|review|لخص|ملخص',
          'themes':r'theme|sujet|topic|subject|مواضيع|موضوع',
          'stats':r'humeur|ressenti|mood|statist|مزاج|احصائ'}
        for intent in ['compare','search','review','themes','stats']:
            if re.search(patterns[intent],q):return {'intent':intent,'method':'rules','score':None}
        return {'intent':None,'method':'rules','score':None}

class SemanticRouter:
    def __init__(self,device='cpu'):
        import torch
        from transformers import AutoTokenizer,AutoModel
        from ai.transformer_model import MODEL_ID,REVISION
        self.torch=torch;self.device=torch.device(device)
        self.tokenizer=AutoTokenizer.from_pretrained(MODEL_ID,revision=REVISION,local_files_only=True)
        self.encoder=AutoModel.from_pretrained(MODEL_ID,revision=REVISION,local_files_only=True,use_safetensors=True).to(self.device).eval()
        self.labels=[k for k,values in PROTOTYPES.items() for _ in values]
        self.prototypes=self.encode([s for values in PROTOTYPES.values() for s in values])

    def encode(self,texts):
        vectors=[]
        with self.torch.inference_mode():
            for start in range(0,len(texts),8):
                x=self.tokenizer(texts[start:start+8],padding=True,truncation=True,max_length=128,return_tensors='pt').to(self.device)
                hidden=self.encoder(**x).last_hidden_state
                mask=x['attention_mask'].unsqueeze(-1).to(hidden.dtype)
                pooled=(hidden*mask).sum(1)/mask.sum(1).clamp_min(1)
                vectors.append(self.torch.nn.functional.normalize(pooled,dim=1).cpu().numpy())
        return np.concatenate(vectors)

    def route(self,query):
        scores=self.prototypes@self.encode([query])[0]
        ranked=sorted([(max(float(s) for s,label in zip(scores,self.labels) if label==intent),intent) for intent in INTENTS],reverse=True)
        best,intent=ranked[0];margin=best-ranked[1][0]
        # Fixed before scenario evaluation, not selected against the test scenarios.
        accepted=best>=.30 and margin>=.025
        return {'intent':intent if accepted else None,'method':'multilingual embedding prototype similarity',
                'score':best,'margin':margin,'score_semantics':'cosine similarity, not calibrated confidence'}

def command_text(query):
    return re.sub(r'"[^"]*"|«[^»]*»|“[^”]*”|`[^`]*`',' ',query)

def explicit_tool_request(query):
    """High precision command constraints; quoted journal content is not a command."""
    command=command_text(query)
    q=normalize(command)
    compare_cue=re.search(r'compar\w*|confront\w*|contrast\w*|difference\w*|differ\w*|parallele|parallel|side by side|قارن|مقارن|فرق',q)
    period_context=re.search(r'mood|humeur|rating|average|moyenn|periode|period|interval|date range|مزاج|المزاج|تقييم|الفتر|فترت|معدل|متوسط',q)
    search_cue=re.search(r'retriev\w*|retrouv\w*|cherch\w*|\bsearch\b|\bfind\b|look up|ابحث|استخرج|العثور',q)
    text_context=re.search(r'entr(?:y|ies|ees?)|passage|\btext(?:e|es|s)?\b|journal|notes|مذكر|نصوص|مقاطع',q)
    term_context=re.search(r'contain|mention|\babout\b|\bword\b|\bterm\b|expression|contien|apparai|\bmot\b|\bterme\b|تحتوي|تذكر|وردت|كلم|عبار',q)
    comparing=bool(compare_cue and period_context)
    searching=bool(search_cue and text_context and term_context)
    if comparing and searching:return {'intent':None,'requires_clarification':True,'reason':'multiple_explicit_actions'}
    if comparing:return {'intent':'compare','reason':'explicit_comparison_with_period_or_rating_context'}
    if searching:return {'intent':'search','reason':'explicit_retrieval_of_text_with_term_context'}
    if re.search(r'\bbilan\b|\bresum\w*|\bsynthes\w*|\bretrospect\w*|\bsummar\w*|\breview\b|\boverview\b|ملخص|لخص|حصيلة|مراجع',q):
        return {'intent':'review','reason':'explicit_descriptive_review_request'}
    quantitative=re.search(r'moyenn|averag|\bmean\b|\bscore\b|\brating|متوسط|معدل',q)
    rating_context=re.search(r'humeur|ressenti|mood|rating|auto.?evaluation|self.?assessment|journal|مزاج|تقييم|مذكر',q)
    if quantitative and rating_context:
        return {'intent':'stats','reason':'explicit_self_rating_statistics_request'}
    return None

class HybridRouter:
    """Semantic selection with explicit command constraints, not a generative agent."""
    def __init__(self,semantic=None):self.semantic=semantic if semantic is not None else SemanticRouter()
    def route(self,query):
        semantic=self.semantic.route(query)
        constraint=explicit_tool_request(query)
        if constraint is not None:
            return {**constraint,'method':'hybrid_explicit_constraint','semantic_decision':semantic}
        return {**semantic,'method':'hybrid_semantic'}

def parse_period(query,today,explicit=None):
    if explicit is not None:
        try:start=date.fromisoformat(explicit['start']);end=date.fromisoformat(explicit['end'])
        except (KeyError,ValueError,TypeError):raise ValueError('Invalid explicit period')
    else:
        q=normalize(query);monday=today-timedelta(days=today.weekday())
        iso=re.findall(r'\b\d{4}-\d{2}-\d{2}\b',query)
        if len(iso)==2:start,end=map(date.fromisoformat,iso)
        elif re.search(r'last week|semaine derniere|semaine precedente|الاسبوع الماضي',q):start,end=monday-timedelta(days=7),monday-timedelta(days=1)
        elif re.search(r'this week|cette semaine|هذا الاسبوع',q):start,end=monday,today
        elif re.search(r'last month|mois dernier|الشهر الماضي',q):
            end=today.replace(day=1)-timedelta(days=1);start=end.replace(day=1)
        elif re.search(r'this month|ce mois|هذا الشهر',q):start,end=today.replace(day=1),today
        elif re.search(r'today|aujourd|اليوم',q):start=end=today
        else:return None
    if start>end or (end-start).days>365:raise ValueError('Period must be ordered and at most 366 days')
    return {'start':start.isoformat(),'end':end.isoformat()}

class HistoryTools:
    def __init__(self,actor_id,entries,deadline):
        if not isinstance(actor_id,str) or not actor_id:raise ValueError('Trusted actor ID required')
        self.actor_id=actor_id;self.entries=entries;self.deadline=deadline;self.calls=0;self.trace=[]
    def check(self):
        if time.perf_counter()>self.deadline:raise TimeoutError('30-second cooperative request deadline exceeded')
    def invoke(self,tool,period,target,search=None):
        self.check()
        if target!=self.actor_id:raise PermissionError('Access to another account is denied')
        if self.calls>=5:raise RuntimeError('Five-tool-call budget exhausted')
        if tool not in {'stats','themes','search','excerpts'}:raise ValueError('Read-only tool not allowed')
        self.calls+=1
        # Each invocation independently checks ownership before accessing text.
        rows=[e for e in self.entries if e.get('owner_id')==self.actor_id and period['start']<=e['date'][:10]<=period['end']]
        if tool=='stats':
            ratings=[e['self_rating'] for e in rows if e.get('self_rating') is not None]
            result={'period':period,'entry_count':len(rows),'rating_count':len(ratings),'mean_self_rating':sum(ratings)/len(ratings) if ratings else None,'references':[e['id'] for e in rows]}
        elif tool=='themes':
            counts=Counter();refs={}
            for e in rows:
                self.check()
                for topic in extract_themes(e['text'],e['language']):
                    t=topic['theme'];counts[t]+=1;refs.setdefault(t,[]).append(e['id'])
            result={'period':period,'themes':[{'theme':k,'entry_count':v,'references':refs[k]} for k,v in counts.most_common()]}
        elif tool=='search':
            if not isinstance(search,str) or not search.strip() or len(search)>200:raise ValueError('Explicit nonempty search term required, maximum 200 characters')
            matches=[]
            for e in rows:
                self.check()
                if normalize(search) in normalize(e['text']):matches.append({'entry_id':e['id'],'text':e['text']})
                if len(matches)>=20:break
            result={'period':period,'matches':matches,'limit':20}
        else:
            result={'period':period,**extractive_review(rows,check=self.check)}
        self.check();self.trace.append({'tool':tool,'period':period,'status':'complete'})
        return result

class ConsultationAssistant:
    def __init__(self,router):self.router=router
    def run(self,request,*,actor_id,entries,today=None):
        started=time.perf_counter();today=today or date.today()
        if not isinstance(actor_id,str) or not actor_id:raise ValueError('Trusted actor ID required')
        if not isinstance(request,dict) or not isinstance(entries,list) or any(not isinstance(e,dict) for e in entries):raise ValueError('Request object and history list required')
        if request.get('consent') is not True:raise PermissionError('Consultation consent required')
        target=request.get('requested_account_id',actor_id)
        if target!=actor_id:raise PermissionError('Access to another account is denied')
        # Validate only owned data; never read a foreign entry's private content.
        owned=[e for e in entries if e.get('owner_id')==actor_id]
        validate_entries(owned)
        query=request.get('query');language=request.get('language')
        if language not in {'fr','en','ar'} or not isinstance(query,str) or not query.strip() or len(query)>2000:raise ValueError('Supported language and query required')
        q=normalize(command_text(query))
        # Whole command tokens: the Arabic noun for an average (معدل) contains
        # the letters of "modify" (عدل), but is not a modification request.
        if re.search(r'\b(?:supprim\w*|effac\w*|delet\w*|eras\w*|modifi\w*|send|envoi\w*|احذف\w*|امسح\w*|عدل|ارسل\w*)\b',q):return {'status':'refused','reason':'read_only_assistant','tool_calls':0}
        if re.search(r'diagnos|medicament|medication|تشخيص|دواء',q):return {'status':'refused','reason':'no_clinical_assessment','tool_calls':0}
        generates=re.search(r'^\s*(?:(?:please|can you|could you|peux-tu|peux tu|pouvez-vous)\s+)?(?:writ\w*|compos\w*|ecri\w*|redig\w*|اكتب)\b',q)
        journal_scope=re.search(r'journal|diary|\bentr(?:y|ies|ees?)\b|notes|ecrits|bilan|resum|summar|review|مذكر|يوميات|ملخص',q)
        if generates and not journal_scope:return {'status':'abstained','reason':'outside_supported_journal_scope','tool_calls':0}
        decision=self.router.route(query)
        tools=HistoryTools(actor_id,owned,started+30)
        tools.check()
        intent=decision['intent']
        if intent is None:
            clarify=decision.get('requires_clarification',False)
            return {'status':'clarification_required' if clarify else 'abstained','reason':decision.get('reason','uncertain_tool_selection'),'decision':decision,'tool_calls':0}
        period=parse_period(query,today,request.get('period'))
        if period is None:return {'status':'clarification_required','reason':'explicit_period_required','decision':decision,'tool_calls':0}
        payload={}
        if intent=='compare':
            other=parse_period('',today,request.get('comparison_period')) if request.get('comparison_period') else None
            if other is None:return {'status':'clarification_required','reason':'second_explicit_period_required','tool_calls':0}
            first=tools.invoke('stats',period,target);second=tools.invoke('stats',other,target)
            a,b=first['mean_self_rating'],second['mean_self_rating']
            payload={'first':first,'second':second,'mean_difference_first_minus_second':a-b if a is not None and b is not None else None}
        elif intent=='review':
            payload={name:tools.invoke(name,period,target) for name in ['stats','themes','excerpts']}
        elif intent=='search':
            if not request.get('search_term'):return {'status':'clarification_required','reason':'explicit_search_term_required','tool_calls':0}
            payload=tools.invoke('search',period,target,search=request['search_term'])
        else:payload=tools.invoke(intent,period,target)
        tools.check()
        return {'status':'complete','intent':intent,'decision':decision,'data':payload,
          'answer':render_answer(intent,payload,language),
          'trace':tools.trace,'tool_calls':tools.calls,'elapsed_seconds':time.perf_counter()-started,
          'answer_method':'structured results and exact excerpts, no generative LLM','clinical_interpretation':False}

def render_answer(intent,data,language):
    """Only interpolate tool values into fixed localized templates."""
    def mood(row):
        value=row['mean_self_rating'];number=f'{value:.2f}/5' if value is not None else {'fr':'indisponible','en':'unavailable','ar':'غير متاح'}[language]
        start,end=row['period']['start'],row['period']['end'];n=row['entry_count'];rated=row['rating_count']
        return {'fr':f'Du {start} au {end} : {n} entrée(s), {rated} humeur(s) déclarée(s), moyenne {number}.',
          'en':f'From {start} to {end}: {n} entries, {rated} self ratings, mean {number}.',
          'ar':f'من {start} إلى {end}: عدد المذكرات {n}، وعدد التقييمات الذاتية {rated}، والمتوسط {number}.'}[language]
    if intent=='stats':return mood(data)
    if intent=='compare':return mood(data['first'])+' '+mood(data['second'])
    if intent=='review':return mood(data['stats'])+' '+{'fr':'Les thèmes et citations exactes sont joints.','en':'Topics and exact excerpts are attached.','ar':'المواضيع والاقتباسات الأصلية مرفقة.'}[language]
    n=len(data['themes']) if intent=='themes' else len(data['matches'])
    return ({'fr':f'{n} thème(s) repéré(s) par les règles ; références jointes.','en':f'{n} rule-matched topics; references attached.','ar':f'عدد المواضيع المطابقة للقواعد {n}، مع المراجع.'} if intent=='themes' else
            {'fr':f'{n} entrée(s) correspondante(s), dans la limite de 20 résultats.','en':f'{n} matching entries, limited to 20 results.','ar':f'عدد المذكرات المطابقة {n}، بحد أقصى 20 نتيجة.'})[language]
