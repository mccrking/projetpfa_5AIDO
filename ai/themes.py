"""Transparent, manually specified topics, never diagnoses or trained topic inference."""
from collections import Counter
from functools import lru_cache
import spacy
from spacy.matcher import PhraseMatcher

VOCAB={
 'sleep':{'fr':['sommeil','dormir','dormi','insomnie','fatigue'], 'en':['sleep','slept','insomnia','tired'], 'ar':['النوم','نوم','أنام','الأرق','تعب','نمت']},
 'studies':{'fr':['études','étudier','examen','examens','université','cours','mémoire'], 'en':['study','studies','exam','exams','university','homework'], 'ar':['الدراسة','دراسة','الامتحان','امتحان','الجامعة','الامتحانات']},
 'work':{'fr':['travail','travailler','bureau','emploi','collègue'], 'en':['work','office','job','colleague'], 'ar':['العمل','عمل','وظيفة','المكتب']},
 'family':{'fr':['famille','maman','papa','parents','frère','sœur'], 'en':['family','mother','father','parents','brother','sister'], 'ar':['العائلة','عائلتي','أمي','أبي','أختي','أخي']},
 'relationships':{'fr':['ami','amis','amie','amies','couple','relation'], 'en':['friend','friends','partner','relationship'], 'ar':['صديق','صديقي','أصدقائي','علاقة','أصدقاء']},
 'health':{'fr':['santé','malade','médecin','douleur','hôpital'], 'en':['health','sick','doctor','pain','hospital'], 'ar':['الصحة','مريض','الطبيب','المستشفى','ألم']},
 'finances':{'fr':['argent','budget','loyer','dette','salaire'], 'en':['money','budget','rent','debt','salary'], 'ar':['المال','مال','الإيجار','ديون','راتب']},
 'leisure':{'fr':['sport','musique','lecture','voyage','football'], 'en':['sport','music','reading','travel','football'], 'ar':['الرياضة','رياضة','الموسيقى','القراءة','السفر','كرة القدم']}
}

@lru_cache(maxsize=3)
def pipeline(language):
    if language not in {'fr','en','ar'}:raise ValueError('Topic rules support fr/en/ar only')
    # Arabic: explicit token rules, no claim of Arabic lemmatization or NER.
    nlp=spacy.blank(language)
    nlp.add_pipe('sentencizer',config={'punct_chars':['.','!','?','؟','\n']})
    matcher=PhraseMatcher(nlp.vocab,attr='LOWER')
    for theme,langs in VOCAB.items():matcher.add(theme,[nlp.make_doc(w) for w in langs[language]])
    return nlp,matcher

def extract_themes(text,language):
    nlp,matcher=pipeline(language);doc=nlp(text)
    evidence={}
    for match,start,end in matcher(doc):
        theme=nlp.vocab.strings[match];span=doc[start:end]
        evidence.setdefault(theme,[]).append({'text':span.text,'start':span.start_char,'end':span.end_char})
    return [{'theme':t,'mentions':len(spans),'evidence':spans} for t,spans in sorted(evidence.items(),key=lambda x:(-len(x[1]),x[0]))]

def extractive_review(entries,limit=5,check=None):
    """Return exact original sentence spans, with entry IDs; no invented narrative."""
    counts=Counter();candidates=[]
    for entry in entries:
        if check:check()
        lang=entry['language'];text=entry['text'];nlp,_=pipeline(lang)
        topics=extract_themes(text,lang)
        counts.update({r['theme'] for r in topics}) # number of entries, not repetitions
        for sentence in nlp(text).sents:
            if check:check()
            matches=extract_themes(sentence.text,lang)
            if matches:candidates.append((len(matches),entry['id'],sentence.start_char,sentence.end_char,text[sentence.start_char:sentence.end_char]))
    quotes=[];used=set()
    for score,eid,start,end,text in sorted(candidates,key=lambda x:-x[0]):
        if eid in used:continue
        used.add(eid);quotes.append({'entry_id':eid,'start':start,'end':end,'quote':text})
        if len(quotes)>=limit:break
    return {'method':'rule-based topics and exact sentence extraction','theme_entry_counts':dict(counts.most_common()),'excerpts':quotes,
            'limitation':'Keywords can miss synonyms, dialect, negation and context. No psychological conclusion.'}
