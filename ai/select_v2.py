"""Freeze validation-based candidate decisions before any fresh-test predictions."""
import json,hashlib
from ai.common import ROOT,save_json

KINDS={'baseline':'baseline_v1','transformer':'transformer_v1','baseline_v2':'baseline_v2','transformer_v2':'transformer_v2'}

def artifact_fingerprints():
    result={}
    for kind,folder in KINDS.items():
        base=ROOT/'models'/folder
        names=['config.json','validation_metrics.json']
        names+=['threshold_policy.json'] if kind.endswith('_v2') else ['thresholds.json']
        names+=['best/encoder/model.safetensors','best/head.safetensors'] if kind.startswith('transformer') else ['model.joblib']
        result[kind]={name:hashlib.sha256((base/name).read_bytes()).hexdigest() for name in names}
    return result

def main():
    out=ROOT/'models/v2_selection.json'
    if out.exists():raise RuntimeError('Frozen selection already exists; do not refit it against test results')
    for name in ['baseline_v2','transformer_v2']:
        if not (ROOT/'models'/name/'training_complete.json').exists():raise RuntimeError('Both training runs must be complete')
    metrics={k:json.loads((ROOT/'models'/v/'validation_metrics.json').read_text(encoding='utf-8')) for k,v in KINDS.items()}
    available={language:{kind:report['by_language'][language]['binary_observed']['macro_f1_supported'] for kind,report in metrics.items()
                        if report['by_language'][language]['binary_observed']['macro_f1_supported'] is not None} for language in ['fr','en','ar','ary']}
    by_language={lang:max(scores,key=scores.get) for lang,scores in available.items()}
    b,t=metrics['baseline_v2'],metrics['transformer_v2']
    fr_gain=t['by_language']['fr']['binary_observed']['macro_f1_supported']-b['by_language']['fr']['binary_observed']['macro_f1_supported']
    deltas={l:t['by_language'][l]['binary_observed']['macro_f1_supported']-metrics['transformer']['by_language'][l]['binary_observed']['macro_f1_supported'] for l in ['en','ar']}
    gate=fr_gain>=.02 and all(d>=-.03 for d in deltas.values())
    result={'basis':'validation only; same EN/AR/ary validation records across generations, FR v2 adds native human multilabel records; FR v1 binary metric unavailable and excluded',
       'frozen_before_fresh_test_evaluation':True,'available_validation_macro_f1':available,
       'selected_by_language':by_language,'transformer_v2_preregistered_gate_passed':gate,
       'transformer_v2_french_gain_over_baseline_v2':fr_gain,'transformer_v2_en_ar_deltas_vs_v1':deltas,
       'artifact_sha256':artifact_fingerprints(),
       'limitations':['Thresholds and model choices share validation data; fresh test is needed for an independent estimate.','Rare classes remain provisional even if a scalar macro-F1 is available.','Darija is experimental.','No prospective personal-diary or clinical validation.']}
    save_json(out,result)
    print(json.dumps({k:result[k] for k in ['selected_by_language','transformer_v2_preregistered_gate_passed','available_validation_macro_f1']}),flush=True)

if __name__=='__main__':main()
