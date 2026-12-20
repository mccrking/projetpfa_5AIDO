"""Transparent, manually specified topics, never diagnoses or trained topic inference."""
from collections import Counter
from functools import lru_cache
import unicodedata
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

def normalized_token(text):
    value=unicodedata.normalize('NFKC',text).casefold();result=[]
    for char in value:
        if '\u064b'<=char<='\u0652' or char in {'\u0670','\u0640'}:continue
        if unicodedata.name(char,'').startswith('LATIN'):
            result.extend(c for c in unicodedata.normalize('NFD',char) if unicodedata.category(c)!='Mn')
        else:result.append(char)
    return ''.join(result)

def normalized_doc(nlp,text):
    doc=nlp(text)
    for token in doc:token.norm_=normalized_token(token.text)
    return doc

def arabic_variants(word):
    """Explicit clitic variants only; no claim of general morphology analysis."""
    forms={word}
    for prefix in ['و','ف','ب','ك','وب','فب']:forms.add(prefix+word)
    if word.startswith('ال'):
        for prefix in ['لل','ولل','فلل']:forms.add(prefix+word[2:])
    else:
        for prefix in ['ل','ول','فل']:forms.add(prefix+word)
    return forms

@lru_cache(maxsize=3)
def pipeline(language):
    if language not in {'fr','en','ar'}:raise ValueError('Topic rules support fr/en/ar only')
    # Arabic: explicit token rules, no claim of Arabic lemmatization or NER.
    nlp=spacy.blank(language)
    if language=='ar':
        # A final vowel mark is not a letter for the default period suffix rule.
        # Split punctuation after harakat while preserving original span offsets.
        nlp.tokenizer.suffix_search=spacy.util.compile_suffix_regex(
            [*nlp.Defaults.suffixes,r'(?<=[\u064b-\u0652\u0670])[.!?؟،؛:]+']).search
    nlp.add_pipe('sentencizer',config={'punct_chars':['.','!','?','؟','\n']})
    matcher=PhraseMatcher(nlp.vocab,attr='NORM')
    for theme,langs in VOCAB.items():
        terms=set(langs[language])
        if language=='ar':terms={form for word in terms for form in arabic_variants(word)}
        matcher.add(theme,[normalized_doc(nlp,w) for w in sorted(terms)])
    return nlp,matcher

def extract_themes(text,language):
    if not isinstance(text,str) or len(text)>20000:raise ValueError('Topic text must be a string of at most 20000 characters')
    nlp,matcher=pipeline(language);doc=normalized_doc(nlp,text)
    evidence={}
    for match,start,end in matcher(doc):
        theme=nlp.vocab.strings[match];span=doc[start:end]
        evidence.setdefault(theme,[]).append({'text':span.text,'start':span.start_char,'end':span.end_char})
    return [{'theme':t,'mentions':len(spans),'evidence':spans} for t,spans in sorted(evidence.items(),key=lambda x:(-len(x[1]),x[0]))]

def extractive_review(entries,limit=5,check=None):
    """Return exact original sentence spans, with entry IDs; no invented narrative."""
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=20:raise ValueError('Excerpt limit must be an integer in 1..20')
    counts=Counter();candidates=[]
    for entry in entries:
        if check:check()
        lang=entry['language'];text=entry['text'];nlp,_=pipeline(lang)
        topics=extract_themes(text,lang)
        counts.update({r['theme'] for r in topics}) # number of entries, not repetitions
        for sentence in nlp(text).sents:
            if check:check()
            matches=extract_themes(sentence.text,lang)
            if sentence.text.strip():candidates.append((len(matches),entry['id'],sentence.start_char,sentence.end_char,text[sentence.start_char:sentence.end_char]))
    quotes=[];used=set()
    for score,eid,start,end,text in sorted(candidates,key=lambda x:-x[0]):
        if eid in used:continue
        used.add(eid);quotes.append({'entry_id':eid,'start':start,'end':end,'quote':text})
        if len(quotes)>=limit:break
    return {'method':'rule-based topics and exact sentence extraction','offset_unit':'unicode_codepoint','selection_basis':'distinct topic matches, then original source order; one excerpt per entry','theme_entry_counts':dict(counts.most_common()),'excerpts':quotes,
            'limitation':'Keywords can miss synonyms, dialect, negation and context. No psychological conclusion.'}
