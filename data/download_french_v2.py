"""Recreate the three pinned public source files, checking published local hashes."""
import hashlib,json
from pathlib import Path
import requests
from ai.common import ROOT

def main():
    metadata=json.loads((ROOT/'data/research/french_v2/emotexttokids_download.json').read_text(encoding='utf-8'))
    folder=ROOT/'data/raw/emotexttokids';folder.mkdir(parents=True,exist_ok=True)
    for split,info in metadata.items():
        target=folder/(split+'.parquet')
        if target.exists():
            if hashlib.sha256(target.read_bytes()).hexdigest()!=info['sha256']:raise RuntimeError(f'Existing {split} differs; refusing overwrite')
            print(split,'already verified',flush=True);continue
        response=requests.get(info['url'],timeout=(15,90));response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest()!=info['sha256']:raise RuntimeError(f'Unexpected {split} download checksum')
        target.write_bytes(response.content);print(split,'downloaded and verified',flush=True)

if __name__=='__main__':main()
