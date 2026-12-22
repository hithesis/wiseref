"""Compare reference CJK spacing to literal text, and verify link targets."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

import pypdfium2 as pdfium
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


def check(work, engine):
    folder = work / engine
    folder.mkdir()
    shutil.copy2(ROOT / 'wiseref.sty', folder)
    shutil.copy2(ROOT / 'test/cjk-spacing.tex', folder / 'main.tex')
    env = os.environ | {'TEXINPUTS': '.:'}
    with (folder / 'compile.log').open('w') as stream:
        for _ in range(3):
            subprocess.run([engine, '-no-shell-escape', '-halt-on-error',
                            '-interaction=nonstopmode', 'main.tex'], cwd=folder,
                           env=env, stdout=stream, stderr=subprocess.STDOUT,
                           check=True, timeout=60)
    log = (folder / 'main.log').read_text()
    assert 'WISE-NULL-RESTORED' in log
    assert 'is undefined' not in log and 'Missing character:' not in log
    pdf = pdfium.PdfDocument(folder / 'main.pdf')
    page = pdf[0]
    text = page.get_textpage()
    chars = [(text.get_text_range(i, 1), text.get_charbox(i))
             for i in range(text.count_chars())
             if text.get_text_range(i, 1) in '第2章']
    assert len(chars) == 24, chars
    rows = [chars[i:i+3] for i in range(0, 24, 3)]
    assert all(''.join(c for c, _ in row) == '第2章' for row in rows)
    gaps = [[row[i+1][1][0] - row[i][1][2] for i in (0, 1)] for row in rows]
    pairs = ((1, 0), (2, 0), (3, 0), (4, 5)) if engine == 'lualatex' else ((1, 6), (2, 6), (3, 7), (4, 5))
    for actual, expected in pairs:
        assert all(abs(a-b) < .02 for a, b in zip(gaps[actual], gaps[expected])), gaps
    reader = PdfReader(folder / 'main.pdf')
    annotations = [a.get_object() for a in reader.pages[0].get('/Annots', [])]
    for row_index, linked_chars in ((1, (0, 1, 2)), (2, ()), (3, (1,)), (4, (0, 1, 2))):
        for char_index, (_, bounds) in enumerate(rows[row_index]):
            x, y = (bounds[0]+bounds[2])/2, (bounds[1]+bounds[3])/2
            hits = [a for a in annotations if a['/Rect'][0] < x < a['/Rect'][2]
                    and a['/Rect'][1] < y < a['/Rect'][3]]
            assert bool(hits) == (char_index in linked_chars), (row_index, char_index)
            for a in hits:
                assert a['/A']['/D'] == 'probe.2', a
    text.close()
    page.close()
    pdf.close()
    print(engine, 'PASS', gaps, flush=True)
    return {'status': 'PASS', 'engine': engine, 'gaps': gaps}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work', type=Path, required=True)
    args = p.parse_args()
    args.work.mkdir(parents=True, exist_ok=False)
    results = [check(args.work, engine) for engine in ('lualatex', 'xelatex')]
    (args.work / 'results.json').write_text(json.dumps(results, indent=2))
