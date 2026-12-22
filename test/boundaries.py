"""Check empty lists and preserve target identity across resets, aliases and tags."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

import run as base

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    'e0': '', 'es': '', 'ec': '',
    'cross': 'Lemmas 1.2, 2.1 and 2.3',
    'within': 'Lemmas 2.1–2.3',
    'macros': 'Lemmas 2.1–2.3',
    'signed': 'Values -3–0',
    'big': 'Codes 20261201002 and 20261201001',
    'max': 'Limits 2147483645–2147483647',
    'maxreverse': 'Limits 2147483647 and 2147483646',
    'unnum': '5; 5',
    'newtarget': 'Shared 3',
    'gap': 'Codes 1, 2 and 3',
    'comma': 'Sections 6 and 7',
    'commamacro': 'Section 6',
    'depth': '7',
    'taggedstar': 'Equation (A)',
    'barestar': 'Equation B',
    'alignstar': 'Equation (C)',
    'alignat': 'Equation (D)', 'flalign': 'Equation E', 'late': 'Codes 1–3',
    'hidden': 'Hidden 1, 2 and 3',
    'local': 'Hidden 2–4',
    'set': 'Hidden 4, 5 and 6',
    'alias': 'Assumptions 1, 2 and 3',
    'counters': 'Shared 1, 2 and 3',
    'prefixes': 'Lemmas 2.1, 2.2, 1.1 and 1.2',
    'tag': 'Equations (1), (2) and (2)',
    'firsttag': 'Equations (2), (1) and (2)',
    'duplicates': 'Lemmas 2.1, 2.1 and 2.2',
    'after': 'Lemma 1.1',
    'star': 'Lemmas 2.1–2.3',
    'nosort': 'Lemmas 2.3, 2.1 and 2.2',
    'hiddens': 'Hidden 1, 2 and 3',
}
TARGETS = {
    'e0': (), 'es': (), 'ec': (),
    'cross': ('a2', 'b1', 'b3'), 'within': ('b1', 'b3'),
    'macros': ('b1', 'b3'), 'signed': ('neg3', 'zero'), 'big': ('large2', 'large1'),
    'max': ('limit1', 'limit3'), 'maxreverse': ('limit3', 'limit2'),
    'unnum': ('unnum-before', 'unnum-after'), 'newtarget': ('new-target',),
    'gap': ('code1', 'code2', 'code3'), 'comma': ('sec,one', 'sec,two'), 'depth': ('depth',),
    'commamacro': ('sec,one',),
    'taggedstar': ('after-star-tag',), 'barestar': ('after-star-bare',), 'alignstar': ('after-star-align',),
    'alignat': ('star-alignat',), 'flalign': ('star-flalign',), 'late': ('late1', 'late3'),
    'hidden': ('h1', 'h2', 'h3'), 'local': ('h2', 'h4'),
    'set': ('h4', 'h5', 'h6'), 'alias': ('x1', 'x2', 'x3'),
    'counters': ('left', 'right2', 'right3'),
    'prefixes': ('b1', 'b2', 'a1', 'a2'),
    'tag': ('eq1', 'eq2', 'tag2'), 'firsttag': ('tag2', 'eq1', 'eq2'),
    'duplicates': ('b1', 'b2'), 'after': ('a1',), 'star': (),
    'nosort': ('b3', 'b1', 'b2'), 'hiddens': ('h1', 'h2', 'h3'),
}


def check_targets(path, annotations, labels, targets_by_case=TARGETS):
    destinations = {key: base.arguments(value[0], 0, 4)[3] for key, value in labels.items()}
    seen = set()
    with base.PDFIUM_LOCK, base.pdfium.PdfDocument(path) as pdf:
        for page_index, page in enumerate(pdf):
            tp = page.get_textpage()
            for key, targets in targets_by_case.items():
                search = tp.search(f'CASE-{key}-BEGIN')
                start = search.get_next()
                search.close()
                if start is None:
                    continue
                search = tp.search(f'CASE-{key}-END')
                end = search.get_next()
                search.close()
                assert end and end[0] > start[0], ('split case', key)
                boxes = [tp.get_charbox(index) for index in range(start[0] + start[1], end[0])
                         if tp.get_text_range(index, 1).strip()]
                actual = {target for p, rect, target, _ in annotations if p == page_index and any(
                    rect[0] < (box[0] + box[2]) / 2 < rect[2]
                    and rect[1] < (box[1] + box[3]) / 2 < rect[3] for box in boxes)}
                wanted = {destinations[target] for target in targets}
                assert actual == wanted, ('case link targets', key, wanted, actual)
                seen.add(key)
            tp.close()
            page.close()
    assert seen == set(targets_by_case), ('missing target checks', set(targets_by_case) - seen)


def check_outputs(path, expected):
    text = '\n'.join(page[0] for page in base.pdf_signature(path))
    for key, wanted in expected.items():
        match = re.search(r'CASE-' + key + r'-BEGIN\s*(.*?)\s*CASE-' + key + '-END', text, re.S)
        assert match, ('missing case', key)
        actual = re.sub(r'\s+', ' ', match[1]).strip()
        # PDFium may infer whitespace between an XeTeX link and punctuation.
        actual = re.sub(r'\s+(?=[,;–])', '', actual)
        actual = re.sub(r'–\s+', '–', actual)
        assert actual == wanted, (key, wanted, actual)


def check_migration(folder, engine, env):
    aux = folder / 'main.aux'
    # Retain standard labels and legacy wiserefRecord entries, as in old aux files.
    original = aux.read_text()
    aux.write_text('\n'.join(line for line in original.splitlines()
                             if not line.startswith((r'\wiserefContext{', r'\new@label@record{'))) + '\n')
    with (folder / 'migration-compile.log').open('w') as output:
        for run in range(2):
            subprocess.run([engine, '-no-shell-escape', '-interaction=nonstopmode',
                            '-halt-on-error', 'main.tex'], cwd=folder, env=env,
                           stdout=output, stderr=subprocess.STDOUT, check=True, timeout=120)
            if run == 0:
                check_outputs(folder / 'main.pdf', {
                    'within': 'Lemmas 2.3, 2.1 and 2.2',
                    'local': 'Hidden 4, 2 and 3',
                })
                assert 'Rerun to get wiseref' in (folder / 'main.log').read_text()
            else:
                check_outputs(folder / 'main.pdf', EXPECTED)
                assert 'Rerun to get wiseref' not in (folder / 'main.log').read_text()
        # Previous two-field contexts still support sorting but cannot prove a range.
        aux.write_text(re.sub(r'(?m)^(\\wiserefContext\{[^}]+\}\{\{[^}]+\}\{\d+\})\{-?\d+\}\}$',
                              r'\1}', original))
        subprocess.run([engine, '-no-shell-escape', '-interaction=nonstopmode',
                        '-halt-on-error', 'main.tex'], cwd=folder, env=env,
                       stdout=output, stderr=subprocess.STDOUT, check=True, timeout=120)
        check_outputs(folder / 'main.pdf', {'within': 'Lemmas 2.1, 2.2 and 2.3'})


def check(work, engine, links, theorems):
    name = f'{engine}-{theorems}-' + ('links' if links else 'plain')
    folder = work / name
    source = '\n'.join([
        r'\documentclass{article}',
        r'\usepackage[paperwidth=40cm,margin=1cm]{geometry}',
        r'\usepackage{amsmath}',
        r'\usepackage{amsthm}' if theorems == 'amsthm' else '',
        r'\usepackage{hyperref}' if links else '',
        r'\usepackage{wiseref}', r'\input{cases.tex}', '',
    ])
    result = dict(case=name)
    try:
        env = os.environ.copy()
        env.update(TEXINPUTS='.:', TEXMFHOME=str(work / 'empty-texmf'))
        base.compile_document(folder, engine, source, env, 'boundaries.tex', ROOT / 'wiseref.sty')
        # Verify pass-1 diagnostics report original label keys rather than sort tuples.
        compile_log = (folder / 'compile.log').read_text(errors='replace')
        assert "Reference 'b3' is undefined" in compile_log
        assert r"Reference '\__wise_sort_key:" not in compile_log
        check_outputs(folder / 'main.pdf', EXPECTED)
        types = base.records(folder / 'main.aux', 'wiserefRecord', 3)
        assert types['unnum-before'][0] == types['unnum-after'][0] == ''
        assert types['new-target'][0] == 'shared'
        assert types['depth'] == ['', 'normal']
        for key, mode in (('after-star-tag', 'tag'), ('after-star-bare', 'bare'), ('after-star-align', 'tag')):
            assert types[key] == ['equation', mode], (key, types[key])
        annotations, _ = base.link_signature(folder / 'main.pdf')
        if links:
            labels = base.records(folder / 'main.aux', 'newlabel', 2)
            check_targets(folder / 'main.pdf', annotations, labels)
            destinations = {key: base.arguments(labels[key][0], 0, 4)[3]
                            for key in ('h1', 'h2', 'h3', 'x1', 'x2', 'x3', 'b1', 'b3')}
            assert len({destinations[key] for key in ('h1', 'h2', 'h3')}) == 3
            assert len({destinations[key] for key in ('x1', 'x2', 'x3')}) == 3
            for key in ('h1', 'h2', 'h3', 'x1', 'x2', 'x3', 'b1', 'b3'):
                assert any(link[2] == destinations[key] for link in annotations), ('missing target', key)
        else:
            assert not annotations
            if theorems == 'kernel':
                check_migration(folder, engine, env)
                result['legacy_aux_migration'] = True
        result.update(status='PASS', output_assertions=len(EXPECTED), links=len(annotations))
    except Exception as error:
        result.update(status='FAIL', error=str(error), log=str(folder / 'compile.log'))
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
        futures = [pool.submit(check, args.work, engine, links, theorems)
                   for engine in base.ENGINES for links in (False, True)
                   for theorems in ('kernel', 'amsthm')]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            print(result['case'], result['status'], result.get('error', ''), flush=True)
    (args.work / 'results.json').write_text(json.dumps(dict(
        candidate_sha256=hashlib.sha256((ROOT / 'wiseref.sty').read_bytes()).hexdigest(),
        expected_cases=len(futures), results=results), indent=2) + '\n')
    raise SystemExit(any(row['status'] != 'PASS' for row in results))


if __name__ == '__main__':
    main()
