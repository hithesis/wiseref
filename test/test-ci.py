"""Check suite selection, failure policy, summaries, and workflow configuration.

Copyright (C) 2026 Junhao Wu. LPPL 1.3c or later; see LICENSE.
"""
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import subprocess
import sys
import unittest
from unittest import mock
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'test' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


packages = load('packages')
ctan = load('ctan')
environment = load('ci-environment')
report = load('ci-report')
release = load('release')
docs_meta = load('check-docs-meta')
PACKAGE_CASES = json.loads((ROOT / 'test/packages-cases.json').read_text())
CLASS_CASES = json.loads((ROOT / 'test/ctan-cases.json').read_text())


class TestCIPolicy(unittest.TestCase):
    def test_clean_checkout_reads_manuals_from_the_build_directory(self):
        sources = release.payload(include_pdfs=False)
        output = ROOT / 'test/output'
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as folder:
            clean = Path(folder)
            for name, content in sources.items():
                target = clean / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            documents = clean / 'build/doc'
            documents.mkdir(parents=True)
            for language in ('en', 'zh'):
                (documents / f'wiseref-{language}.pdf').write_bytes(b'%PDF-1.7\nfixture')
                self.assertFalse((clean / f'wiseref-{language}.pdf').exists())
            with mock.patch.object(release, 'ROOT', clean):
                data = release.payload(documents=documents)
            self.assertEqual(data['wiseref-en.pdf'], b'%PDF-1.7\nfixture')
            self.assertEqual(data['wiseref-zh.pdf'], b'%PDF-1.7\nfixture')

    def test_ctan_archive_omits_tds_and_rejects_unexpected_files(self):
        data = {'wiseref.dtx': b'source', 'README.md': b'documentation'}
        entries = {'wiseref/wiseref.dtx': b'source', 'wiseref/README.md': b'documentation'}

        def archive(files):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as writer:
                for name, content in files.items():
                    writer.writestr(name, content)
            return buffer.getvalue()

        release.validate_ctan_zip(archive(entries), data)
        for extra in ('wiseref.tds.zip', 'wiseref/wiseref.sty', 'wiseref/Makefile', 'wiseref/.DS_Store'):
            with self.assertRaises(ValueError):
                release.validate_ctan_zip(archive(entries | {extra: b'extra'}), data)
        with self.assertRaises(ValueError):
            release.validate_ctan_zip(archive(entries | {'wiseref/README.md': b'stale'}), data)

    def test_source_staging_omits_build_results(self):
        data = release.payload(include_pdfs=False)
        self.assertFalse(any('/output/' in name or '__pycache__' in name for name in data))
        self.assertFalse(any(name.startswith('test/') for name in data))
        self.assertNotIn('Makefile', data)
        self.assertNotIn('wiseref.sty', data)
        self.assertIn('wiseref-example-en.tex', data)
        self.assertIn('wiseref-example-zh.tex', data)
        self.assertIn('build.lua', data)

    def test_release_tag_is_checked_without_building(self):
        source = (ROOT / 'wiseref.dtx').read_text()
        version = re.search(r'\\ProvidesExplPackage\{wiseref\}\{[^}]+\}\{([^}]+)\}', source).group(1)
        for tag, expected in ((f'v{version}', 0), ('v0.0-invalid', 1)):
            result = subprocess.run([sys.executable, str(ROOT / 'test/release.py'), '--check-tag', tag],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_package_suites_partition_the_full_matrix(self):
        all_jobs = {(case['name'], engine) for case, engine in packages.select_jobs(PACKAGE_CASES)}
        selected = set()
        for suite in ('portable', 'external', 'extras', 'tagging'):
            jobs = {(case['name'], engine) for case, engine in packages.select_jobs(PACKAGE_CASES, suite)}
            self.assertFalse(selected & jobs)
            selected |= jobs
        self.assertEqual(selected, all_jobs)
        self.assertEqual(len(all_jobs), 103)
        portable = packages.select_jobs(PACKAGE_CASES, 'portable')
        self.assertEqual(len(portable), 78)
        self.assertFalse(any(case.get('minted') or case.get('external') or case.get('tagged') for case, _ in portable))

    def test_empty_or_unknown_selections_fail(self):
        for kwargs in ({'names': ['misspelled']}, {'suite': 'external', 'names': ['ntheorem']}):
            with self.assertRaises(ValueError):
                packages.select_jobs(PACKAGE_CASES, **kwargs)
        for kwargs in ({'classes': ['unknown']}, {'languages': ['unknown']},
                       {'classes': ['IEEEtran'], 'languages': ['japanese']}):
            with self.assertRaises(ValueError):
                ctan.select_jobs(CLASS_CASES, **kwargs)

    def test_engine_selection(self):
        jobs = packages.select_jobs(PACKAGE_CASES, 'external', engines=['xelatex'])
        self.assertEqual(len(jobs), 4)
        self.assertEqual({engine for _, engine in jobs}, {'xelatex'})

    def test_known_error_is_only_allowed_in_its_baseline(self):
        case = next(case for case in PACKAGE_CASES if case['name'] == 'tagged-pdf')
        text = 'The number of automatic begin (13) and end (12) text-unit para hooks differ'
        self.assertEqual(packages.failure_status(case, 'baseline', text, True), 'KNOWN_BASELINE_FAILURE')
        self.assertEqual(packages.failure_status(case, 'baseline', text), 'BLOCKED_BASELINE')
        self.assertEqual(packages.failure_status(case, 'references', text, True), 'FAIL')
        self.assertEqual(packages.failure_status(case, 'observed', text, True), 'FAIL')
        self.assertEqual(packages.failure_status(case, 'baseline', text.replace('(13)', '(14)'), True), 'BLOCKED_BASELINE')
        self.assertEqual(packages.failure_status({'name': 'different-case'}, 'baseline', text, True), 'BLOCKED_BASELINE')
        self.assertEqual([case['name'] for case in PACKAGE_CASES if case.get('known_baseline_error')], ['tagged-pdf'])

    def test_known_tagpdf_error_handles_wrapped_current_diagnostic(self):
        case = next(case for case in PACKAGE_CASES if case['name'] == 'tagged-pdf')
        text = ('! Package tagpdf Error: The number of automatic begin (13) and end (12) text\n'
                '(tagpdf)                para hooks differ!\n')
        self.assertEqual(packages.failure_status(case, 'baseline', text, True), 'KNOWN_BASELINE_FAILURE')
        self.assertEqual(packages.failure_status(case, 'baseline', text), 'BLOCKED_BASELINE')
        self.assertEqual(packages.failure_status(case, 'observed', text, True), 'FAIL')
        self.assertEqual(packages.failure_status(case, 'references', text, True), 'FAIL')
        self.assertEqual(packages.failure_status(case, 'baseline', text.replace('(12)', '(11)'), True),
                         'BLOCKED_BASELINE')
        self.assertEqual(packages.failure_status(case, 'baseline', text.replace('text\n', 'structure\n'), True),
                         'BLOCKED_BASELINE')

    def test_ctan_baselines_and_empty_results_are_failures(self):
        self.assertTrue(ctan.results_failed([]))
        for status in ('BLOCKED_BASELINE', 'FAIL_OBSERVATION', 'FAIL_REFERENCES'):
            self.assertTrue(ctan.results_failed([{'status': 'PASS'}, {'status': status}]))
        self.assertFalse(ctan.results_failed([{'status': 'PASS'}]))

    def test_engine_year_verification(self):
        self.assertEqual(environment.verify_year(['LuaHBTeX (TeX Live 2023)', 'XeTeX (TeX Live 2023)'], '2023'), '2023')
        self.assertEqual(environment.verify_year(['pdfTeX (TeX Live 2027)'], 'latest'), '2027')
        for versions, expected in ((['LuaHBTeX (TeX Live 2024)'], '2023'),
                                   (['TeX Live 2024', 'TeX Live 2025'], 'latest'),
                                   (['unknown engine'], '2026')):
            with self.assertRaises(ValueError):
                environment.verify_year(versions, expected)

    def test_summary_does_not_count_known_failures_as_passes(self):
        counts = report.counts_for([{'status': 'PASS'}, {'status': 'KNOWN_BASELINE_FAILURE'},
                                    {'status': 'BLOCKED_BASELINE'}, {'status': 'FAIL_REFERENCES'},
                                    {'status': 'PASS', 'skipped_local_languages': ['portuguese']}])
        self.assertEqual(counts['PASS'], 2)
        self.assertEqual(counts['FAIL'], 1)
        self.assertEqual(counts['KNOWN_BASELINE_FAILURE'], 1)
        self.assertEqual(counts['BLOCKED_BASELINE'], 1)
        self.assertEqual(counts['SKIPPED_CHECKS'], 1)
        with self.assertRaises(ValueError):
            report.counts_for([{'status': 'UNKNOWN_STATUS'}])

    def test_summary_identifies_partial_runs(self):
        output = ROOT / 'test/output'
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as folder:
            root = Path(folder)
            (root / 'results.json').write_text(json.dumps({'expected_cases': 2, 'results': [{'status': 'PASS'}]}))
            self.assertIn('Incomplete result sets', report.render(root, 'Fixture'))

    @unittest.skipUnless((ROOT / '.github/workflows/ci.yml').is_file(),
                         'GitHub workflow files are omitted from the CTAN archive')
    def test_workflows_are_english_and_do_not_ignore_failures(self):
        for path in (ROOT / '.github').rglob('*.yml'):
            text = path.read_text(encoding='utf-8')
            yaml.load(text, Loader=yaml.BaseLoader)
            if 'ISSUE_TEMPLATE' not in path.parts:
                self.assertTrue(text.isascii(), path)
            self.assertNotIn('continue-on-error', text)
        ci = yaml.load((ROOT / '.github/workflows/ci.yml').read_text(), Loader=yaml.BaseLoader)
        rows = ci['jobs']['compatibility']['strategy']['matrix']['include']
        self.assertEqual({row['texlive'] for row in rows}, {'2023', '2024', '2025', '2026'})
        self.assertTrue(all('@sha256:' in row['image'] for row in rows))
        self.assertEqual(ci['jobs']['compatibility']['strategy']['fail-fast'], 'false')
        self.assertIn('pull_request', ci['on'])
        documentation = ci['jobs']['documentation']['steps']
        self.assertTrue(any(step.get('run') == 'make check-examples' for step in documentation))
        self.assertTrue(any('--check-tag' in step.get('run', '') for step in documentation))
        extended = yaml.load((ROOT / '.github/workflows/extended.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertNotIn('schedule', extended['on'])
        self.assertIn('push', extended['on'])
        self.assertIn('workflow_dispatch', extended['on'])
        release_wf = yaml.load((ROOT / '.github/workflows/release.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertIn('push', release_wf['on'])
        ctan_wf = yaml.load((ROOT / '.github/workflows/ctan-upload.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(list(ctan_wf['on'].keys()), ['workflow_dispatch'])
        self.assertEqual(ctan_wf['jobs']['upload']['environment'], 'ctan-release')
        pages_wf = yaml.load((ROOT / '.github/workflows/pages.yml').read_text(), Loader=yaml.BaseLoader)
        self.assertIn('push', pages_wf['on'])
        self.assertIn('workflow_dispatch', pages_wf['on'])
        self.assertEqual(pages_wf['jobs']['deploy']['environment']['name'], 'github-pages')

    def test_docs_meta_rejects_missing_commands_and_bad_lifecycle_dates(self):
        dtx = (ROOT / 'wiseref.dtx').read_text(encoding='utf-8')
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        summary = docs_meta.validate(dtx, readme)
        self.assertIn('wrefopts', summary['user_commands'])
        self.assertIn('wiserefContext', summary['aux_commands'])
        self.assertGreaterEqual(len(summary['active_keys']), 19)

        # Undocumented public command added to package code must fail.
        with self.assertRaises(ValueError):
            docs_meta.validate(
                dtx.replace(r'\NewDocumentCommand \wrefopts {s m m}',
                            r'\NewDocumentCommand \wrefghost {m}{}\NewDocumentCommand \wrefopts {s m m}'),
                readme,
            )
        # Inverted updated <= added version must fail.
        with self.assertRaises(ValueError):
            docs_meta.validate(
                dtx.replace(
                    r'\WiseDocCmd{\wisereftype}{\cs{wisereftype}\marg{\WiseDocText{type}{类型}}}{v1.2026a}{2026-10-10}{v1.2026b}{2026-12-09}',
                    r'\WiseDocCmd{\wisereftype}{\cs{wisereftype}\marg{\WiseDocText{type}{类型}}}{v1.2026b}{2026-12-09}{v1.2026a}{2026-10-10}',
                ),
                readme,
            )
        # Future version beyond \ProvidesExplPackage must fail.
        with self.assertRaises(ValueError):
            docs_meta.validate(
                dtx.replace(
                    r'\WiseDocSince{flags}{v1.2026b}{2026-12-09}{}{}',
                    r'\WiseDocSince{flags}{v1.2026c}{2026-12-25}{}{}',
                ),
                readme,
            )
        # Mismatch between \changes and user-facing \WiseDocRelease must fail.
        with self.assertRaises(ValueError):
            docs_meta.validate(
                dtx.replace(
                    r'\WiseDocRelease{v1.2026b}{2026-12-09}',
                    r'\WiseDocRelease{v1.2026b}{2026-12-01}',
                ),
                readme,
            )


if __name__ == '__main__':
    unittest.main(verbosity=2)
