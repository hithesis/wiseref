"""Exercise compact per-call flags, literal overrides, text case and diagnostics."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import boundaries
import run as base

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = json.loads((ROOT / 'test/flags.json').read_text())


def diagnostics(log):
    return re.sub(r'\s+', ' ', re.sub(r'(?m)^\(wiseref\)\s*', '', log))


def check(work, engine, links):
    name = engine + '-' + ('links' if links else 'plain')
    folder = work / name
    result = dict(case=name)
    try:
        source = '\n'.join([
            r'\documentclass{article}', r'\usepackage[T1]{fontenc}', r'\usepackage{lmodern}',
            r'\usepackage[paperwidth=40cm,margin=1cm]{geometry}', r'\usepackage{amsmath,xcolor}',
            r'\usepackage{hyperref}' if links else '',
            r'\usepackage{wiseref}', r'\input{cases.tex}', '',
        ])
        env = os.environ.copy()
        env.update(TEXINPUTS='.:', TEXMFHOME=str(work / 'empty-texmf'))
        log = base.compile_document(folder, engine, source, env, 'flags.tex', ROOT / 'wiseref.sty')
        boundaries.check_outputs(folder / 'main.pdf', EXPECTED)
        annotations, _ = base.link_signature(folder / 'main.pdf')
        if links:
            targets = {key: ('a',) for key in EXPECTED}
            targets.update({key: ('a', 'b') for key in ('plural', 'three', 'numbers')})
            targets.update({key: ('a', 't') for key in ('mixed', 'mixedu', 'mixedp', 'mixedsp')})
            targets['three'] = ('a', 't', 'b')
            targets['range'] = ('a', 'c')
            targets.update({key: ('e',) for key in ('equation', 'accent', 'accentu')})
            targets.update(tag=('tag',), bare=('bare',), star=(), none=(), emptylist=(),
                           activeprose=(), mixedangle=(), optsclear=())
            labels = base.records(folder / 'main.aux', 'newlabel', 2)
            boundaries.check_targets(folder / 'main.pdf', annotations, labels, targets)
            check_number_links(folder / 'main.pdf', annotations, labels)
            reader = base.PdfReader(folder / 'main.pdf')
            actions = [entry.get_object().get('/A', {})
                       for page in reader.pages for entry in page.get('/Annots', [])]
            uris = [action['/URI'] for action in actions if action.get('/S') == '/URI']
            assert uris == ['https://example.invalid/MixedPath'] * 2, uris
        else:
            assert not annotations
        assert 'Missing character:' not in log
        assert 'Unknown wref flag' in diagnostics(log) and 'cannot be combined' in diagnostics(log)
        result.update(status='PASS', output_assertions=len(EXPECTED), links=len(annotations))
    except Exception as error:
        result.update(status='FAIL', error=str(error), log=str(folder / 'compile.log'))
    return result


def check_number_links(path, annotations, labels):
    with base.PDFIUM_LOCK, base.pdfium.PdfDocument(path) as pdf:
        found = False
        for page_index, page in enumerate(pdf):
            tp = page.get_textpage()
            search = tp.search('CASE-numbers-BEGIN')
            start = search.get_next()
            search.close()
            if start is not None:
                first = start[0] + start[1]
                search = tp.search('CASE-numbers-END')
                end = search.get_next()
                search.close()
                text = tp.get_text_range(first, end[0] - first)
                for word, key in (('FIGURES', None), ('1', 'a'), ('and', None), ('2', 'b')):
                    offset = text.index(word)
                    boxes = [tp.get_charbox(first + offset + index) for index in range(len(word))]
                    actual = {target for p, rect, target, _ in annotations if p == page_index and all(
                        rect[0] < (box[0] + box[2]) / 2 < rect[2]
                        and rect[1] < (box[1] + box[3]) / 2 < rect[3] for box in boxes)}
                    wanted = {base.arguments(labels[key][0], 0, 4)[3]} if key else set()
                    assert actual == wanted, ('number-only scope', word, wanted, actual)
                found = True
            tp.close()
            page.close()
        assert found, 'missing numbers-only output'


def check_invalid(work, engine):
    root = work / (engine + '-invalid')
    result = dict(case=root.name)
    invalid = ('su', 'us', 'ul', 'lu', 'sl', 'ls', 'x', 'S', 's,p', r'\FlagSet', 's{missing}')
    try:
        env = os.environ.copy()
        env.update(TEXINPUTS='.:', TEXMFHOME=str(work / 'empty-texmf'))
        for index, flags in enumerate(invalid):
            folder = root / str(index)
            folder.mkdir(parents=True)
            shutil.copy2(ROOT / 'wiseref.sty', folder / 'wiseref.sty')
            (folder / 'main.tex').write_text(
                r'\documentclass{article}\usepackage{wiseref}\def\FlagSet{s}'
                r'\begin{document}\wref<' + flags
                + ('' if flags.endswith('}') else r'>{missing}') + r'\end{document}')
            with (folder / 'compile.log').open('w') as output:
                process = subprocess.run([engine, '-no-shell-escape', '-interaction=nonstopmode',
                                          '-halt-on-error', 'main.tex'], cwd=folder, env=env,
                                         stdout=output, stderr=subprocess.STDOUT, timeout=60)
            log = diagnostics((folder / 'main.log').read_text())
            assert process.returncode != 0, ('invalid flags accepted', flags)
            diagnostic = ('cannot be combined' if index < 6 else 'Missing closing' if flags.endswith('}')
                          else 'Unknown wref flag')
            assert diagnostic in log, ('wrong diagnostic', flags, diagnostic)
        result.update(status='PASS', invalid_assertions=len(invalid))
    except Exception as error:
        result.update(status='FAIL', error=str(error), log=str(root))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=3)
    args = parser.parse_args()
    args.work = args.work.resolve()
    args.work.mkdir(parents=True, exist_ok=False)
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(check, args.work, engine, links)
                   for engine in base.ENGINES for links in (False, True)]
        futures.extend(pool.submit(check_invalid, args.work, engine) for engine in base.ENGINES)
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(result['case'], result['status'], result.get('error', ''), flush=True)
    (args.work / 'results.json').write_text(json.dumps(dict(
        candidate_sha256=hashlib.sha256((ROOT / 'wiseref.sty').read_bytes()).hexdigest(),
        expected_cases=len(futures), results=results), ensure_ascii=False, indent=2) + '\n')
    raise SystemExit(any(row['status'] != 'PASS' for row in results))


if __name__ == '__main__':
    main()
