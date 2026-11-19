"""python -m ai.cli --input private_request.json --output private_response.json"""
import argparse,json
from pathlib import Path
from ai.common import save_json
from ai.inference import make_analyzer
from ai.journal_tools import JournalTools,plot_trends

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--model',choices=['recommended','baseline','transformer','baseline_v2','transformer_v2'],default='recommended')
    parser.add_argument('--plot',type=Path)
    args=parser.parse_args()
    request=json.loads(args.input.read_text(encoding='utf-8-sig'))
    result=JournalTools(make_analyzer(args.model)).run(request)
    save_json(args.output,result)
    if args.plot:
        if 'trends' not in result:raise ValueError('--plot requires review_period')
        plot_trends(result['trends'],args.plot,notice=request.get('fixture_notice'))
    # Text is written only to the explicitly requested private output; never stdout.
    print(json.dumps({'status':'complete','entries':len(result['entries']),'model':args.model}))

if __name__=='__main__':main()
