"""Standalone consultation demo. Actor identity must come from a trusted caller."""
import argparse,json
from pathlib import Path
from datetime import date
from ai.common import save_json
from ai.assistant import ConsultationAssistant,RuleRouter,SemanticRouter,HybridRouter

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--request',type=Path,required=True)
    parser.add_argument('--history',type=Path,required=True)
    parser.add_argument('--actor-id',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--router',choices=['rules','semantic','hybrid'],default='hybrid')
    parser.add_argument('--today',type=date.fromisoformat)
    args=parser.parse_args()
    request=json.loads(args.request.read_text(encoding='utf-8-sig'))
    history=json.loads(args.history.read_text(encoding='utf-8-sig'))
    router={'rules':RuleRouter,'semantic':SemanticRouter,'hybrid':HybridRouter}[args.router]()
    result=ConsultationAssistant(router).run(request,actor_id=args.actor_id,entries=history,today=args.today)
    save_json(args.output,result)
    print(json.dumps({'status':result['status'],'tool_calls':result.get('tool_calls',0),'router':args.router}))

if __name__=='__main__':main()
