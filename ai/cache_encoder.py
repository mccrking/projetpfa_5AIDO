"""Download only the pinned public source model; no user text is transmitted."""
from huggingface_hub import snapshot_download

if __name__=='__main__':
    print(snapshot_download(
        repo_id='sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
        revision='e8f8c211226b894fcb81acc59f3b34ba3efd5f42',
        allow_patterns=['config.json','model.safetensors','tokenizer.json','tokenizer_config.json',
                        'special_tokens_map.json','sentencepiece.bpe.model','README.md']))
