import unittest
import numpy as np
import pandas as pd
import torch
from ai.common import LABELS,binary_metrics,calibrate_thresholds
from ai.transformer_model import masked_loss,EmotionTransformer

class TrainingContractTests(unittest.TestCase):
    def test_unknown_annotations_have_zero_gradient(self):
        logits=torch.zeros((2,6),requires_grad=True)
        y=torch.tensor([[1.,0.,-1.,-1.,-1.,-1.],[-1.,-1.,-1.,-1.,-1.,-1.]])
        loss=masked_loss(logits,y,torch.ones(2),torch.ones(6));loss.backward()
        self.assertTrue(torch.equal(logits.grad[y<0],torch.zeros_like(logits.grad[y<0])))
        self.assertLess(logits.grad[0,0].item(),0)
        self.assertGreater(logits.grad[0,1].item(),0)

    def test_unknown_rows_do_not_change_loss(self):
        x=torch.tensor([[2.,-1.,4.,0.,0.,0.]])
        y=torch.tensor([[1.,0.,-1.,-1.,-1.,-1.]])
        first=masked_loss(x,y,torch.ones(1),torch.ones(6))
        second=masked_loss(torch.cat([x,x]),torch.cat([y,torch.full_like(y,-1)]),torch.ones(2),torch.ones(6))
        self.assertAlmostEqual(first.item(),second.item(),places=7)

    def test_absent_positive_classes_not_reported_as_validated(self):
        y=np.array([[1,0,0,0,0,0],[0,1,0,0,0,0]])
        report=binary_metrics(y,np.full((2,6),.5),np.full(6,.5))
        self.assertIsNone(report['full_six_macro_f1'])
        self.assertIsNone(report['labels']['disgust']['f1'])
        self.assertEqual(report['supported_label_count'],2)

    def test_dominant_records_do_not_supply_threshold_negatives(self):
        df=pd.DataFrame({'task':['dominant_emotion','multilabel','multilabel']})
        for label in LABELS:df['label_'+label]=[1,0,1]
        _,detail=calibrate_thresholds(df,np.array([[.99]*6,[.2]*6,[.8]*6]))
        self.assertEqual(detail['joy']['positives'],1)
        self.assertEqual(detail['joy']['negatives'],1)

    def test_pooling_ignores_padding(self):
        class FakeEncoder(torch.nn.Module):
            config=type('Config',(),{'hidden_size':2})()
            def forward(self,**inputs):
                return type('Output',(),{'last_hidden_state':torch.tensor([[[2.,4.],[100.,100.]]])})()
        model=EmotionTransformer(FakeEncoder()).eval()
        model.head.weight.data.fill_(1.);model.head.bias.data.zero_()
        actual=model(attention_mask=torch.tensor([[1,0]]))
        self.assertTrue(torch.allclose(actual,torch.full((1,6),6.)))

if __name__=='__main__':unittest.main()
