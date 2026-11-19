import unittest
import tempfile,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
import torch
from ai.common import LABELS,evaluate
from ai.transformer_model import masked_loss
from ai.task_objective import task_aware_loss
from ai.threshold_policy import fit_policy,thresholds_for_rows
from data.build_french_v2 import encode_native_categories
from ai.inference import make_analyzer

class V2SupervisionTests(unittest.TestCase):
    def test_native_exhaustive_binary_schema_keeps_nonselected_categories_zero(self):
        self.assertEqual(encode_native_categories(['fear','disgust'],True),[0,0,0,1,0,1])
    def test_complex_emotion_not_relabelled_as_joy(self):
        self.assertEqual(encode_native_categories(['pride','admiration'],True),[0]*6)
    def test_inconsistent_or_unknown_native_labels_rejected(self):
        for cats,emotional in [(['fear'],False),([],True),(['anxiety'],True)]:
            with self.assertRaises(ValueError):encode_native_categories(cats,emotional)
    def test_dominant_supervision_ranks_four_labels_without_supervising_surprise_disgust(self):
        x=torch.zeros((1,6),requires_grad=True)
        y=torch.tensor([[1.,-1.,-1.,-1.,-1.,-1.]])
        loss=task_aware_loss(x,y,torch.tensor([0]),torch.ones(1),torch.ones(6),torch.ones(4));loss.backward()
        self.assertLess(x.grad[0,0].item(),0)
        self.assertTrue((x.grad[0,1:4]>0).all())
        self.assertEqual(x.grad[0,4:].abs().sum().item(),0)
    def test_partial_binary_unknowns_stay_masked_in_v2(self):
        x=torch.zeros((1,6),requires_grad=True);y=torch.tensor([[1.,0.,-1.,-1.,-1.,-1.]])
        task_aware_loss(x,y,torch.tensor([-100]),torch.ones(1),torch.ones(6),torch.ones(4)).backward()
        self.assertEqual(x.grad[0,2:].abs().sum().item(),0)
    def test_binary_only_task_loss_equals_original_masked_bce(self):
        x=torch.tensor([[1.,2.,-3.,0.,1.,2.]])
        y=torch.tensor([[1.,0.,-1.,0.,1.,-1.]])
        old=masked_loss(x,y,torch.ones(1),torch.ones(6))
        new=task_aware_loss(x,y,torch.tensor([-100]),torch.ones(1),torch.ones(6),torch.ones(4))
        self.assertAlmostEqual(old.item(),new.item(),places=7)

class ThresholdPolicyTests(unittest.TestCase):
    def fixture(self):
        df=pd.DataFrame({'language':['fr']*64+['en']*64,'task':['multilabel']*128,
                        'annotation_type':['human_reader']*128,'dominant_label':[None]*128,'source':['fixture']*128})
        for label in LABELS:df['label_'+label]=-1
        df['label_joy']=([1]*32+[0]*32)*2
        probs=np.full((128,6),.1,dtype=np.float32)
        probs[:,0]=[.9]*32+[.8]*32+[.2]*32+[.1]*32
        return df,probs
    def test_thresholds_use_sufficient_local_support(self):
        df,p=self.fixture();policy=fit_policy(df,p)
        self.assertGreater(policy['by_language']['fr']['thresholds'][0],policy['by_language']['en']['thresholds'][0])
        self.assertEqual(policy['by_language']['fr']['labels']['joy']['status'],'language_validated')
        self.assertEqual(policy['by_language']['fr']['labels']['disgust']['status'],'global_fallback_insufficient_local_support')
    def test_per_record_threshold_alignment_in_language_and_source_metrics(self):
        df,p=self.fixture();policy=fit_policy(df,p);th=thresholds_for_rows(df,policy)
        report=evaluate(df,p,th)
        self.assertEqual(report['binary_observed_excluding_dominant']['macro_f1_supported'],1.)
        self.assertEqual(report['by_language']['fr']['binary_observed']['macro_f1_supported'],1.)
        self.assertEqual(report['by_language']['en']['binary_observed']['macro_f1_supported'],1.)
        self.assertEqual(report['by_source']['fixture']['binary_observed']['macro_f1_supported'],1.)
    def test_automatic_labels_cannot_calibrate_human_thresholds(self):
        df,p=self.fixture();df.loc[0,'annotation_type']='weak_llm'
        with self.assertRaises(ValueError):fit_policy(df,p)

class ValidationRoutingTests(unittest.TestCase):
    def test_operational_fallback_is_separate_from_frozen_experiment(self):
        class FakeModel:
            def __init__(self,kind,device=None):self.kind=kind
            def analyze(self,text,language):return {'model':self.kind}
        with tempfile.TemporaryDirectory(prefix='pfa-runtime-test-') as tmp:
            root=Path(tmp);(root/'models').mkdir()
            study=root/'models/v2_selection.json';study.write_text(json.dumps({'selected_by_language':{'ar':'transformer_v2'}}),encoding='utf-8')
            original=study.read_bytes()
            (root/'models/runtime_selection.json').write_text(json.dumps({'selected_by_language':{'ar':'transformer'},'basis_by_language':{'ar':'known legacy regression fallback'}}),encoding='utf-8')
            with patch('ai.inference.ROOT',root),patch('ai.inference.EmotionAnalyzer',FakeModel):
                result=make_analyzer().analyze('نص تقني','ar')
                self.assertEqual(result['model'],'transformer')
                self.assertEqual(result['model_selection_basis'],'known legacy regression fallback')
            self.assertEqual(study.read_bytes(),original)
    def test_routing_uses_frozen_language_choice_and_reuses_models(self):
        initialized=[]
        class FakeModel:
            def __init__(self,kind,device=None):self.kind=kind;initialized.append(kind)
            def analyze(self,text,language):return {'model':self.kind,'language':language}
        with tempfile.TemporaryDirectory(prefix='pfa-routing-test-') as tmp:
            root=Path(tmp);(root/'models').mkdir()
            (root/'models/v2_selection.json').write_text(json.dumps({'selected_by_language':{'fr':'baseline_v2','en':'transformer_v2'}}),encoding='utf-8')
            with patch('ai.inference.ROOT',root),patch('ai.inference.EmotionAnalyzer',FakeModel):
                analyzer=make_analyzer()
                self.assertEqual(analyzer.analyze('texte','fr')['model'],'baseline_v2')
                self.assertEqual(analyzer.analyze('text','en')['model'],'transformer_v2')
                analyzer.analyze('autre texte','fr')
                with self.assertRaises(ValueError):analyzer.analyze('unknown','de')
                self.assertEqual(initialized,['baseline_v2','transformer_v2'])

if __name__=='__main__':unittest.main()
