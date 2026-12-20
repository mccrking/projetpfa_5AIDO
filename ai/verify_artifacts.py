"""Check frozen artifact reloads against saved predictions, without retraining."""
import gc
import numpy as np
from ai.common import ROOT,read_split,save_json
from ai.inference import EmotionAnalyzer

def main():
    df=read_split('test').iloc[:32];results={}
    for kind in ['baseline','transformer']:
        saved=np.load(ROOT/'models'/(kind+'_v1')/'test_predictions.npz',allow_pickle=False)
        assert np.array_equal(saved['record_ids'][:32],df['record_id'].to_numpy(dtype=str))
        analyzer=EmotionAnalyzer(kind)
        predicted=analyzer.probabilities(df['text'].tolist())
        error=float(np.abs(predicted-saved['probabilities'][:32]).max())
        if error>2e-3:raise AssertionError(f'{kind} reload prediction mismatch: {error}')
        result=analyzer.analyze('Une courte entrée pour vérifier le contrat de sortie.','fr')
        assert not set(result['emotions'])&{'surprise','disgust'}
        assert result['clinical_interpretation'] is False
        if kind=='transformer':
            assert analyzer.analyze('journal '*200,'fr')['context_truncated'] is True
        results[kind]={'reload_rows':32,'max_abs_probability_error':error,'french_unsupported_labels_hidden':True,'status':'passed'}
        del analyzer;gc.collect()
    save_json(ROOT/'models/verification.json',results)
    print(results)

if __name__=='__main__':main()
