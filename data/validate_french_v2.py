"""Independent checks of serialized v2 files, original source and unchanged v1."""
import hashlib,json
import numpy as np
import pandas as pd
from ai.common import ROOT,LABELS,save_json
from data.build_french_v2 import encode_native_categories,token_key

def main():
    folder=ROOT/'data/release/v2';manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    for name,info in manifest['files'].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==info['sha256'],name
    parts={s:pd.read_parquet(folder/(s+'.parquet')) for s in ['train','validation','test']}
    token_sets={s:{token_key(t) for t in d.text} for s,d in parts.items()}
    for s,d in parts.items():
        assert not d.text.isna().any() and d.record_id.is_unique
        assert np.isin(d[['label_'+e for e in LABELS]].to_numpy(),[-1,0,1]).all()
        for other in parts:
            if s!=other:
                assert not set(d.text_hash)&set(parts[other].text_hash)
                assert not token_sets[s]&token_sets[other]
        old=pd.read_parquet(ROOT/'data/release/v1'/(s+'.parquet'))
        unchanged=d[d.source.ne('EmoTextToKids')].reset_index(drop=True)
        pd.testing.assert_frame_equal(old,unchanged,check_dtype=False)
        native=d[d.source.eq('EmoTextToKids')]
        assert native.original_split.eq(s).all() and native.annotation_type.eq('human_reader').all()
        raw=pd.read_parquet(ROOT/'data/raw/emotexttokids'/(s+'.parquet'))
        for row in native.itertuples():
            source_index=int(row.source_row_id.split(':')[1]);original=raw.iloc[source_index]
            assert row.text==original.target_sentence.strip()
            expected=encode_native_categories(original.categories,bool(original.is_emotional))
            assert [getattr(row,'label_'+e) for e in LABELS]==expected
    fresh=pd.read_parquet(folder/'fresh_french_test.parquet')
    # All-null dominant_label is object in the standalone source and nullable
    # string after concatenation; equality here concerns values, not that coercion.
    expected_fresh=parts['test'][parts['test'].source.eq('EmoTextToKids')].reset_index(drop=True)
    assert fresh.dominant_label.isna().all() and expected_fresh.dominant_label.isna().all()
    pd.testing.assert_frame_equal(fresh.drop(columns=['dominant_label']).reset_index(drop=True),expected_fresh.drop(columns=['dominant_label']),check_dtype=False)
    weak=pd.read_parquet(folder/'augmentation_train_only.parquet')
    assert weak.annotation_type.str.startswith('weak').all() and weak.language.eq('fr').all()
    weak_tokens={token_key(t) for t in weak.text}
    assert not weak_tokens&(token_sets['validation']|token_sets['test'])
    parent=json.loads((ROOT/'data/release/v1/manifest.json').read_text(encoding='utf-8'))
    for s in parts:
        name=s+'.parquet'
        assert hashlib.sha256((ROOT/'data/release/v1'/name).read_bytes()).hexdigest()==parent['files'][name]['sha256']
    report={'status':'PASSED','parent_v1_unchanged':True,'serialized_labels_match_raw_native_annotations':True,
      'exact_and_token_equivalent_cross_split_intersections':0,'weak_train_vs_heldout_intersections':0,
      'official_native_splits_retained':True,'fresh_test_rows':len(fresh),
      'core_rows':{s:len(d) for s,d in parts.items()},
      'limits':'Near-duplicate retrieval in the builder is approximate. Author document IDs are not independently available.'}
    save_json(folder/'validation_report.json',report);print(json.dumps(report),flush=True)

if __name__=='__main__':main()
