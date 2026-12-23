"""Local evaluation for the two-report MineSight chat assistant."""
import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "data" / "processed" / "evaluations"
SMOKE = {1, 2, 21, 26, 28, 30, 31, 47}


def normal(text):
    text = re.sub(r'(?<=\d),(?=\d{3}\b)', '', text.lower().replace('*', ''))
    text = re.sub(r'\b(?:kilotonnes?|thousand tonnes?)\b', 'kt', text)
    text = re.sub(r'\bmillion tonnes?\b', 'mt', text)
    return re.sub(r'\s+', ' ', text)


def matches(value, text):
    """Strict value and unit proximity. Treat as a screen, not semantic grading."""
    number, unit = re.fullmatch(r'([\d.]+)\s*(kt|mt|%|pages)', value.lower()).groups()
    def num(s):
        return re.escape(s) + (r'0*' if '.' in s else r'(?:\.0+)?')
    pattern = r'(?<![\d.−-])' + num(number.split('..')[0])
    if '..' in number:
        pattern += rf'\s*(?:{unit})?\s*(?:to|–|—|-)\s*' + num(number.split('..')[1])
    return bool(re.search(pattern + rf'\s*{unit}(?!\w)', normal(text)))


def score(case, result):
    text = result['answer']
    for row in result.get('data', []):
        text += f"\n{row['operation']} {row['fy25_production']} {row['unit']}"
    sources = result.get('sources', [])
    expected = case['pages']
    checks = {}
    if case['values']:
        checks['values_present'] = all(matches(v, text) for v in case['values'])
    if case.get('id') == 30:
        checks['clarification'] = '?' in text and not result.get('data') and not re.search(r'\d+\s*(?:kt|mt)\b',text,re.I)
    if case.get('id') == 28:
        actual = {r.get('operation'):r.get('fy25_production') for r in result.get('data', [])}
        checks['chart_rows'] = len(result.get('data', [])) == 3 and actual == {
            'Escondida':1304.9, 'Antamina':118.9, 'Pampa Norte':267.6}
    if case['category'] == 'unsupported':
        checks['refusal_language'] = bool(re.search(
            r'no indexed|insufficient|do not contain|cannot|can.t|unable|not (?:enough|available|provided|indexed|possible|disclosed)|lack of',
            text, re.I))
    if sources and expected:
        hits = {s.get('company') for s in sources[:5]
                if s['page_number'] in expected.get(s.get('company'), [])}
        checks['page_hit_at_5'] = bool(hits)
        checks['all_companies_page_hit_at_5'] = hits == set(expected)
        checks['company_scope'] = {s.get('company') for s in sources} == set(expected)
        refs = [int(n) for n in re.findall(r'\[(\d+)\]', result['answer'])]
        checks['citation_ids_in_range'] = bool(refs) and all(1 <= n <= len(sources) for n in refs)
    return checks


def summary(records):
    done = [r for r in records if 'error' not in r]
    print(f"\nCompleted {len(done)}/{len(records)}. Errors: {len(records)-len(done)}")
    print("Route counts:", dict(Counter(r['route'] for r in done)))
    for split in ('known', 'variant'):
        group = [r for r in done if r['split'] == split]
        if not group:
            continue
        print(f"\n{split.upper()} ({len(group)} completed)")
        for name in sorted({k for r in group for k in r['checks']}):
            values = [r['checks'][name] for r in group if name in r['checks']]
            print(f"  {name}: {sum(values)}/{len(values)} ({sum(values)/len(values):.1%})")
    for route in sorted({r['route'] for r in done}):
        times = sorted(r['seconds'] for r in done if r['route'] == route)
        print(f"{route} latency n={len(times)} median {statistics.median(times):.3f}s "
              f"p95 {times[math.ceil(.95*len(times))-1]:.3f}s")
    print("Flags for review:", [r['id'] for r in records if 'error' in r or False in r['checks'].values()])
    print("These are screening checks. Review the saved answers and evidence before claiming accuracy.")


def review(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    for key in ['correct', 'citations_supported', 'unsupported_claim']:
        grades = [r[key].strip().lower() for r in rows]
        if any(g not in ('yes','no','na','') for g in grades):
            raise ValueError(f"{key}: use yes, no, na or blank.")
        n = grades.count('yes') + grades.count('no')
        if n:
            print(f"{key}: {grades.count('yes')}/{n} yes ({grades.count('yes')/n:.1%})")
        else:
            print(key, 'ungraded')
        print('  Pending:', grades.count(''), 'N/A:', grades.count('na'))


def run(cases, ask, resolve, model, vectors, metadata, docs, folder):
    folder.mkdir(parents=True, exist_ok=False)
    results = []
    with (folder/'evidence.jsonl').open('w',encoding='utf-8') as log, \
         (folder/'review.csv').open('w',encoding='utf-8-sig',newline='') as output:
        fields = ['id','category','split','setup','question','resolved','expected','values','pages',
                  'route','seconds','checks','answer','data','error','correct','citations_supported',
                  'unsupported_claim','notes']
        writer = csv.DictWriter(output,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        for i, case in enumerate(cases, 1):
            row = dict(case, checks={})
            print(f"[{i}/{len(cases)}] ID {case['id']} {case['question']}",flush=True)
            try:
                history = []
                if case['setup']:
                    q = case['setup']
                    setup_result = ask(q,model,vectors,metadata,docs)
                    row['setup_answer'] = setup_result['answer']
                    history = [dict(role='user',content=q), dict(role='assistant',
                               resolved_query=q,content=setup_result['answer'],result=setup_result)]
                start = perf_counter()
                q = resolve(case['question'],history)
                row['resolved'] = q
                result = ask(q,model,vectors,metadata,docs)
                row['seconds'] = round(perf_counter()-start,6)
                row['route'] = ('analytics' if result.get('response_type') == 'analytics' else
                                'direct' if result.get('finish_reason') == 'metadata_lookup' else 'rag')
                row.update(answer=result['answer'],data=result.get('data',[]),result=result)
                row['checks'] = score(case,result)
            except Exception as exc:
                row['error'] = f"{type(exc).__name__}: {exc}"
                print(row['error'])
            results.append(row)
            log.write(json.dumps(row,ensure_ascii=False,default=str)+'\n')
            log.flush()
            writer.writerow({k: ("'" + v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v)
                             for k,v in row.items()})
            output.flush()
    summary(results)
    print("Saved in",folder)
    return results


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--smoke',action='store_true')
    mode.add_argument('--review',type=Path)
    mode.add_argument('--full',action='store_true')
    args = parser.parse_args()
    if args.review:
        return review(args.review)
    cases = json.loads((HERE/'minesight_cases.json').read_text(encoding='utf-8'))
    if len(cases)!=50 or {c['id'] for c in cases}!=set(range(1,51)):
        raise ValueError("Expected 50 case IDs.")
    for c in cases:
        for v in c['values']:
            matches(v,'')
    if args.check or not (args.smoke or args.full):
        print('50 cases verified.',dict(Counter(c['split'] for c in cases)))
        print(dict(Counter(c['category'] for c in cases)))
        return
    from src.company_search import ask, catalogue
    from src.conversation_memory import resolve_query
    from src.embeddings import load_model
    from src.index_manager import load_combined_index
    vectors,metadata = load_combined_index()
    docs = catalogue(metadata)
    print('Index:',vectors.shape)
    if {d['company'] for d in docs.values()} != {'BHP','Rio Tinto'} or len(docs)!=2:
        raise ValueError("This benchmark expects the BHP and Rio Tinto 2025 reports only.")
    if args.smoke:
        cases = [c for c in cases if c['id'] in SMOKE]
        # Prevent unexpected fallbacks from silently generating answers during smoke tests.
        from unittest.mock import Mock
        model = Mock()
        model.encode.side_effect = RuntimeError('Unexpected semantic fallback in smoke test')
    else:
        from src.ollama_manager import ensure_ollama_running
        from src.llm import MODEL_NAME
        ensure_ollama_running(MODEL_NAME)
        model = load_model()
    folder = OUT / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    rows = run(cases,ask,resolve_query,model,vectors,metadata,docs,folder)
    if any('error' in r for r in rows):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
