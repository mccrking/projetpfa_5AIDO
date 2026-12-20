"""Local, masked multilingual emotion classifier. No remote journal processing."""
from pathlib import Path
import numpy as np
import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer
from safetensors.torch import save_file, load_file

MODEL_ID='sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
REVISION='e8f8c211226b894fcb81acc59f3b34ba3efd5f42'

class EmotionTransformer(nn.Module):
    def __init__(self, encoder):
        super().__init__()
        self.encoder=encoder
        self.dropout=nn.Dropout(.1)
        self.head=nn.Linear(encoder.config.hidden_size,6)

    def forward(self, **inputs):
        tokens=self.encoder(**inputs).last_hidden_state
        mask=inputs['attention_mask'].unsqueeze(-1).to(tokens.dtype)
        pooled=(tokens*mask).sum(1)/mask.sum(1).clamp_min(1)
        return self.head(self.dropout(pooled))

    @classmethod
    def pretrained(cls):
        return cls(AutoModel.from_pretrained(MODEL_ID,revision=REVISION,
                   local_files_only=True,use_safetensors=True))

    def save(self, folder):
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
        self.encoder.save_pretrained(folder/'encoder',safe_serialization=True)
        save_file({k:v.detach().cpu().contiguous() for k,v in self.head.state_dict().items()},str(folder/'head.safetensors'))

    @classmethod
    def load(cls, folder):
        folder=Path(folder)
        model=cls(AutoModel.from_pretrained(folder/'encoder',local_files_only=True,use_safetensors=True))
        model.head.load_state_dict(load_file(str(folder/'head.safetensors')))
        return model

def masked_loss(logits, targets, row_weights, pos_weight):
    """Unknown (-1) annotations have exactly zero gradient and zero denominator."""
    mask=targets.ge(0)
    losses=nn.functional.binary_cross_entropy_with_logits(
        logits,targets.clamp_min(0),pos_weight=pos_weight,reduction='none')
    # Average within each observed record, then weight records. No invented negatives.
    row=(losses*mask).sum(1)/mask.sum(1).clamp_min(1)
    valid=mask.any(1).to(row_weights.dtype)
    return (row*row_weights*valid).sum()/(row_weights*valid).sum().clamp_min(1)

def predict_batches(model,tokenizer,texts,device,batch_size=32):
    model.eval();result=[]
    with torch.inference_mode():
        for start in range(0,len(texts),batch_size):
            inputs=tokenizer(list(texts[start:start+batch_size]),padding=True,
                truncation=True,max_length=128,return_tensors='pt').to(device)
            with torch.autocast(device_type=device.type,enabled=device.type=='cuda',dtype=torch.float16):
                logits=model(**inputs)
            result.append(torch.sigmoid(logits.float()).cpu().numpy())
    return np.concatenate(result) if result else np.empty((0,6),np.float32)
