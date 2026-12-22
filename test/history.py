"""Regression fixtures adapted from public issue reports for reference packages."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil

import packages


def check(work, engine, fixture, variant=''):
    name = '-'.join(filter(None, (fixture, variant.lower(), engine)))
    folder = work / name
    folder.mkdir()
    shutil.copy2(packages.ROOT / 'test' / f'history-{fixture}.tex', folder / 'main.tex')
    shutil.copy2(packages.ROOT / 'wiseref.sty', folder / 'wiseref.sty')
    env = os.environ.copy()
    env.update(TEXINPUTS='.:', TEXMFHOME=str(work / 'empty-texmf'))
    result = {'case': name}
    try:
        if fixture == 'include':
            for suffix in ('a', 'b'):
                file = f'history-include-{suffix}.tex'
                shutil.copy2(packages.ROOT / 'test' / file, folder / file)
        if variant:
            main = folder / 'main.tex'
            main.write_text(f'\\def\\{variant}{{1}}\n' + main.read_text())
        log = packages.compile_document(folder, engine, env)
        pdf = folder / 'main.pdf'
        text = ' '.join(' '.join(page[0].split()) for page in packages.base.pdf_signature(pdf))
        typed = packages.base.records(folder / 'main.aux', 'wiserefRecord', 3)
        links, _ = packages.base.link_signature(pdf)
        if fixture == 'math':
            expected = {'one:a': ('ineq', 'Inequality (1.1)'), 'one:b': ('ineq', 'Inequality (1.2)'),
                        'two:a': ('ineq', 'Inequality (2.1)'), 'two:b': ('ineq', 'Inequality (2.2)'),
                        'copy': ('equation', 'Equation (2.3)')}
            marks = packages.base.records(folder / 'main.aux', 'MT@newlabel', 1)
            labels = packages.base.records(folder / 'main.aux', 'newlabel', 2)
            for key, (kind, output) in expected.items():
                assert typed[key] == [kind, 'normal'] and key in marks, (key, typed, marks)
                assert output in text, (output, text)
                assert text.count(output.split(' ')[-1]) == 2, (key, 'formula number not printed', text)
                anchor = packages.base.arguments(labels[key][0], 0, 4)[3]
                assert any(link[2] == anchor for link in links), (key, anchor, links)
        elif fixture == 'verbatim':
            assert 'First: Line 2' in text and 'second: Line 2' in text, text
            assert typed['line:first'] == typed['line:second'] == ['FancyVerbLine', 'normal'], typed
            assert typed['next'] == ['section', 'normal'], typed
            assert [link[3] for link in links if link[0] == 0] == [1, 2], links
            assert len({link[2] for link in links if link[0] == 0}) == 2, links
        elif fixture == 'algorithm':
            assert 'Algorithm 1; Line 1; Line X.' in text, text
            labels = packages.base.records(folder / 'main.aux', 'newlabel', 2)
            keys = ('algorithm', 'line:first', 'line:manual')
            assert [typed[key][0] for key in keys] == ['algocf', 'AlgoLine', 'AlgoLine'], typed
            anchors = [packages.base.arguments(labels[key][0], 0, 4)[3] for key in keys]
            assert len(set(anchors)) == 3 and [link[2] for link in links] == anchors, (anchors, links)
        elif fixture == 'endnotes':
            assert 'Endnotes 1 and 7.' in text, text
            assert typed['after'] == ['section', 'normal'], typed
            keys = ('note:first', 'note:second')
            labels = packages.base.records(folder / 'main.aux', 'newlabel', 2)
            anchors = [packages.base.arguments(labels[key][0], 0, 4)[3] for key in keys]
            assert all(typed[key] == ['endnote', 'normal'] for key in keys), typed
            assert len(set(anchors)) == 2 and [(link[2], link[3]) for link in links] == [
                (anchor, 1) for anchor in anchors], (anchors, links)
        elif fixture == 'appendix':
            assert 'Appendix A; Equations (1) and (2).' in text and 'Section 2.' in text, text
            keys = ('supp', 'a', 'b', 'after')
            assert [typed[key][0] for key in keys] == ['appendix', 'equation', 'equation', 'section'], typed
            marks = packages.base.records(folder / 'main.aux', 'MT@newlabel', 1)
            assert {'a', 'b'} <= marks.keys() and 'c' not in marks, marks
            labels = packages.base.records(folder / 'main.aux', 'newlabel', 2)
            anchors = [packages.base.arguments(labels[key][0], 0, 4)[3] for key in keys]
            assert [link[2] for link in links] == anchors, (anchors, links)
        elif fixture == 'headings':
            assert 'Check:' in text and 'Section 2.' not in text[text.index('Check:'):], text
            assert [typed[key][0] for key in ('starpart', 'depthpart', 'starsection')] == ['', '', ''], typed
            assert [typed[key][0] for key in ('before', 'part', 'after')] == ['section', 'part', 'section'], typed
            assert typed['caption-after'] == ['figure', 'normal'] and 'Caption check: Figure 1.' in text, (typed, text)
        elif fixture == 'items':
            assert [typed[key][0] for key in ('bullet', 'one', 'manual', 'two')] == ['', 'enumi', '', 'enumi'], typed
            assert 'Item 1' in text and 'Item 2.' in text, text
            assert all(f"Reference '{key}' has no numbered target" in log for key in ('bullet', 'manual')), log
        elif fixture == 'casing':
            assert 'AUDIT-CASING-de-x-eszett\n' in log and 'AUDIT-CASING-de\n' in log, log
        elif fixture == 'locale':
            assert 'Sections 1 et 2. Sections 1 and 2.' in text, text
            assert 'No profile for document language' not in log, log
            assert 'Before: Default 1. Local: LocalDefault 1; Local 1.' in text, text
            assert 'Restored: Default 1; Section 1.' in text, text
            assert 'Empty override: 1. Restored again: Default 1.' in text, text
        elif fixture == 'active-label':
            assert '1; Section 1 and Equation (1).' in text and 'Active.' in text, text
            assert typed['sec:a'] == ['section', 'normal'] and typed['eq:a'] == ['equation', 'normal'], typed
            labels = packages.base.records(folder / 'main.aux', 'newlabel', 2)
            anchors = [packages.base.arguments(labels[key][0], 0, 4)[3] for key in ('sec:a', 'sec:a', 'eq:a')]
            assert [link[2] for link in links] == anchors, (anchors, links)
        elif fixture == 'url':
            address = 'https://example.invalid/MixedPath'
            assert text.count(address) == 3 and f'SECTION {address} 1.' in text, text
            reader = packages.PdfReader(pdf)
            actions = [entry.get_object().get('/A', {})
                       for page in reader.pages for entry in page.get('/Annots', [])]
            assert [a['/URI'] for a in actions if a.get('/S') == '/URI'] == [address] * 3, actions
        elif fixture == 'bookmarks':
            reader = packages.PdfReader(pdf)
            titles = [entry.title for entry in reader.outline]
            assert titles == ['Method', 'Another method', 'Literal comma', 'Following 1',
                              'Compare 2, 3 today', 'Custom bookmark',
                              'Reversed 2, 1 today', 'Grouped 1 here', 'Literal 1 [kept]',
                              'At end 1', 'No suffix 1', 'Formatted 1 here',
                              'Macro prose 1[from macro]', 'Wrapped 1[from macro]',
                              'Argument See 2 here', 'Nested See 1 here',
                              'Custom Override chosen', 'Draft 1[from macro]',
                              'Nested condition 1', 'After condition 1[after fi]',
                              'Final 2 [literal]', 'Empty branch'], titles
            assert 'Token not allowed in a PDF string' not in log, log
            assert 'Following Section 1' in text and 'Compare Methods 2 and 3 today' in text, text
            assert 'Reversed Methods 1 and 2 Tail with [brackets] today' in text, text
            assert 'Wrapped Section 1 wrapped[from macro]' in text, text
            assert 'Draft Section 1 draft[from macro]' in text, text
            assert 'Final Section 2 final [literal]' in text, text
            assert 'Nested condition 1 inner' in text, text
        elif fixture == 'include':
            before = (folder / 'history-include-a.aux').read_bytes()
            wanted = 'Across: Cases 1, 2 and 3. Within: Cases 2–4.'
            assert wanted in text, text
            main = folder / 'main.tex'
            main.write_text(r'\def\AuditPartial{1}' + '\n' + main.read_text())
            packages.compile_document(folder, engine, env)
            partial = ' '.join(' '.join(page[0].split()) for page in packages.base.pdf_signature(pdf))
            assert wanted in partial, partial
            assert (folder / 'history-include-a.aux').read_bytes() == before
            # The empty selection is still a partial build. Rebuild full
            # records first so both skipped inputs come from the full run.
            source = main.read_text().removeprefix(r'\def\AuditPartial{1}' + '\n')
            main.write_text(source)
            packages.compile_document(folder, engine, env)
            main.write_text(r'\def\AuditNone{1}' + '\n' + source)
            packages.compile_document(folder, engine, env)
            none = ' '.join(' '.join(page[0].split()) for page in packages.base.pdf_signature(pdf))
            assert 'Root: Cases 1, 2 and 3.' in none, none
        else:
            raise ValueError(f'Unknown issue fixture: {fixture}')
        result['status'] = 'PASS'
    except Exception as error:
        result.update(status='FAIL', error=str(error), log=str(folder / 'main-compile.log'))
    print(name, result['status'], result.get('error', ''), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    jobs = [(work, engine, fixture) for fixture in ('math', 'verbatim', 'algorithm', 'endnotes', 'appendix')
            for engine in packages.ENGINES]
    jobs.extend((work, engine, 'headings', variant) for variant in ('', 'TitlesFirst', 'TitlesLast', 'KomaHeadings')
                for engine in packages.ENGINES)
    jobs.extend((work, engine, 'include') for engine in packages.ENGINES)
    jobs.extend((work, engine, 'casing') for engine in packages.ENGINES)
    jobs.extend((work, engine, 'locale') for engine in packages.ENGINES)
    jobs.extend((work, engine, 'active-label') for engine in packages.ENGINES)
    jobs.extend((work, engine, 'url') for engine in packages.ENGINES)
    jobs.extend((work, engine, 'bookmarks', variant) for variant in ('', 'RefFirst')
                for engine in packages.ENGINES)
    jobs.extend((work, engine, 'items', variant) for variant in ('', 'ItemLinks', 'EnumitemLinks')
                for engine in packages.ENGINES)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda job: check(*job), jobs))
    (work / 'results.json').write_text(json.dumps(dict(expected_cases=len(jobs), results=results), indent=2) + '\n')
    raise SystemExit(any(row['status'] != 'PASS' for row in results))


if __name__ == '__main__':
    main()
