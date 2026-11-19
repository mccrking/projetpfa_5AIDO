"""Bounded, read-only NLP tool orchestration, no autonomous or clinical agent."""
from datetime import datetime,timedelta
from collections import defaultdict
from pathlib import Path
import math
from ai.themes import extract_themes,extractive_review

def validate_entries(entries):
    if not isinstance(entries,list) or len(entries)>100:raise ValueError('At most 100 journal entries per call')
    seen=set()
    for entry in entries:
        if not isinstance(entry,dict):raise ValueError('Entry must be an object')
        if not isinstance(entry.get('id'),str) or not entry['id'] or entry['id'] in seen:raise ValueError('Unique nonempty string IDs required')
        seen.add(entry['id'])
        if entry.get('language') not in {'fr','en','ar'}:raise ValueError('Journal tools support fr/en/ar')
        if not isinstance(entry.get('text'),str) or not entry['text'].strip() or len(entry['text'])>20000:raise ValueError('Invalid journal text length')
        try:datetime.fromisoformat(entry['date']).date()
        except (KeyError,TypeError,ValueError):raise ValueError('ISO date required')
        mood=entry.get('self_rating')
        if mood is not None and (isinstance(mood,bool) or not isinstance(mood,(float,int)) or not math.isfinite(mood) or not 1<=mood<=5):raise ValueError('Self rating must be a finite 1..5 number or null')

def weekly_trends(entries,analyses):
    if len(entries)!=len(analyses):raise ValueError('One analysis per entry required')
    buckets=defaultdict(list)
    for entry,analysis in zip(entries,analyses):
        day=datetime.fromisoformat(entry['date']).date();monday=day-timedelta(days=day.weekday())
        buckets[monday.isoformat()].append((entry,analysis))
    result=[]
    for week,rows in sorted(buckets.items()):
        ratings=[e['self_rating'] for e,_ in rows if e.get('self_rating') is not None]
        scores=defaultdict(list)
        for entry,analysis in rows:
            for label,score in analysis.get('scores',{}).items():
                if label not in analysis.get('unsupported_for_validated_display',[]):scores[label].append(score)
        result.append({'week_start':week,'entry_count':len(rows),'self_rating_count':len(ratings),
            'self_rating_mean':sum(ratings)/len(ratings) if ratings else None,
            'emotion_score_means':{k:sum(v)/len(v) for k,v in scores.items()},
            'emotion_score_counts':{k:len(v) for k,v in scores.items()}})
    return {'weeks':result,'frequency_interpretation':'usage only, never mental-health deterioration',
        'self_rating_priority':True,'score_interpretation':'uncalibrated model scores, not clinical state; missing weeks not imputed'}

class JournalTools:
    def __init__(self,analyzer):self.analyzer=analyzer
    def run(self,request):
        if not isinstance(request,dict):raise ValueError('JSON object required')
        action=request.get('action')
        if action not in {'analyze_entry','review_period'}:raise ValueError('Allowed actions: analyze_entry, review_period')
        if request.get('consent') is not True:raise PermissionError('Explicit consent is required before reading journal text')
        entries=request.get('entries');validate_entries(entries)
        if action=='analyze_entry' and len(entries)!=1:raise ValueError('Exactly one entry required')
        if not entries:raise ValueError('No entries to review')
        analyses=[];trace=[]
        for entry in entries:
            analysis=self.analyzer.analyze(entry['text'],entry['language'])
            analysis['entry_id']=entry['id'];analysis['themes']=extract_themes(entry['text'],entry['language'])
            analyses.append(analysis)
            # No journal text in traces, no persistent logs or hidden memory.
            trace.append({'tool':'emotion_and_theme_analysis','entry_id':entry['id'],'status':analysis['status']})
        response={'action':action,'entries':analyses,'trace':trace,'clinical_diagnosis':False}
        if action=='review_period':
            response['review']=extractive_review(entries)
            response['trends']=weekly_trends(entries,analyses)
            trace.extend([{'tool':'extractive_review','status':'complete'},{'tool':'weekly_trends','status':'complete'}])
        return response

def plot_trends(trends,destination,notice=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.ticker import MaxNLocator
    weeks=trends['weeks']
    if not weeks:raise ValueError('No weekly observations')
    dates=[datetime.fromisoformat(w['week_start']) for w in weeks]
    fig,axes=plt.subplots(3,1,figsize=(10,9),sharex=True,layout='constrained')
    if notice:fig.suptitle(notice,fontsize=8,wrap=True)
    axes[0].plot(dates,[w['self_rating_mean'] if w['self_rating_mean'] is not None else float('nan') for w in weeks],'o-',label='Self-reported mood')
    axes[0].set(ylim=(1,5),ylabel='Self rating (1-5)',title='Self report: primary measure');axes[0].legend()
    for label in sorted({label for w in weeks for label in w['emotion_score_means']}):
        axes[1].plot(dates,[w['emotion_score_means'].get(label,float('nan')) for w in weeks],'.-',label=label)
    axes[1].set(ylim=(0,1),ylabel='Model score',title='AI estimates: uncalibrated, non-clinical');axes[1].legend(ncol=3)
    axes[2].bar(dates,[w['entry_count'] for w in weeks],width=4)
    axes[2].set(ylabel='Entries',xlabel='Week starting Monday',title='Usage frequency only')
    axes[2].xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO,interval=max(1,len(weeks)//8)))
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter('%d/%m/%Y'))
    axes[2].yaxis.set_major_locator(MaxNLocator(integer=True))
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(destination,dpi=160);plt.close(fig)
