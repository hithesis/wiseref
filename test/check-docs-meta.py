"""Verify command lifecycle metadata, change history, and code-to-manual API sync.

Copyright (C) 2026 Junhao Wu. LPPL 1.3c or later; see LICENSE.
"""
from datetime import date as calendar_date
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def parse_version_key(version):
    match = re.fullmatch(r'v(\d+)\.(\d+)([A-Za-z0-9.-]*)', version)
    if not match:
        raise ValueError(f'Invalid version tag format: {version}')
    return int(match.group(1)), int(match.group(2)), match.group(3)


def check_iso_date(value, context):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(f'Expected YYYY-MM-DD date in {context}: {value}')
    calendar_date.fromisoformat(value)
    return value


def extract_braced_arg(text, pos):
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos >= len(text) or text[pos] != '{':
        raise ValueError(f'Expected "{{" at offset {pos}')
    depth = 0
    start = pos + 1
    for idx in range(pos, len(text)):
        ch = text[idx]
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return text[start:idx], idx + 1
    raise ValueError(f'Unclosed "{{" starting at offset {pos}')


def extract_package_api(pkg):
    """Return (user_commands, aux_commands, active_keys) from %<*package>."""
    all_cmds = set(re.findall(r'\\New(?:Expandable)?DocumentCommand\s*\\([A-Za-z]+)', pkg))
    # Aux commands are guarded with \providecommand in begindocument.
    aux_guard = re.search(r'\\AddToHook\{begindocument\}\[wiseref\]\s*\{(.*?)\n', pkg, re.S)
    aux_block = pkg[aux_guard.start():aux_guard.start() + 400] if aux_guard else ''
    aux_cmds = {cmd for cmd in all_cmds if f'\\providecommand\\{cmd}' in aux_block}
    user_cmds = all_cmds - aux_cmds

    active_keys = set()
    for match in re.finditer(r'\\keys_define:nn\s*\{(wiseref(?:/(?:type|call))?)\}', pkg):
        body, _ = extract_braced_arg(pkg, match.end())
        if body.lstrip().startswith('#1'):
            continue
        for entry in re.finditer(r'(?:^|[,{\s])([a-z][a-z0-9-]*)\s*\.\s*([A-Za-z_:]+)\s*=\s*([^\n]+)', body):
            key, _, rhs = entry.groups()
            if key == 'unknown' or 'bad-key' in rhs:
                continue
            active_keys.add(key)
    for match in re.finditer(r'\\clist_map_inline:nn\s*\{([^}]+)\}\s*\{\s*\\keys_define:nn\s*\{wiseref\}', pkg, re.S):
        for item in match.group(1).split(','):
            key = item.strip()
            if key:
                active_keys.add(key)
    return user_cmds, aux_cmds, active_keys


def split_bilingual_manual(doc_text):
    """Split manual prose into (english_text, chinese_text) and return line depths."""
    en_lines, zh_lines = [], []
    branch = 'shared'
    depth = 0
    line_depths = []
    for raw in doc_text.splitlines():
        stripped = raw.lstrip('%').strip()
        line_depths.append(depth)
        if stripped.startswith(r'\ifWiseDocEnglish'):
            depth += 1
            branch = 'en'
            continue
        if depth > 0 and stripped == r'\else':
            branch = 'zh'
            continue
        if depth > 0 and stripped == r'\fi':
            depth -= 1
            if depth == 0:
                branch = 'shared'
            continue
        if branch in ('shared', 'en'):
            en_lines.append(stripped)
        if branch in ('shared', 'zh'):
            zh_lines.append(stripped)
    return '\n'.join(en_lines), '\n'.join(zh_lines), line_depths


def validate_entry_dates(label, add_v, add_d, upd_v, upd_d, releases, current_ver):
    if add_v not in releases:
        raise ValueError(f'{label}: unknown added version {add_v}')
    check_iso_date(add_d, f'{label} added date')
    if add_d != releases[add_v]:
        raise ValueError(f'{label}: added date {add_d} does not match {add_v} ({releases[add_v]})')
    if parse_version_key(add_v) > parse_version_key(current_ver):
        raise ValueError(f'{label}: added version {add_v} exceeds current {current_ver}')
    if bool(upd_v) != bool(upd_d):
        raise ValueError(f'{label}: updated version and date must both be set or both empty')
    if upd_v:
        if upd_v not in releases:
            raise ValueError(f'{label}: unknown updated version {upd_v}')
        check_iso_date(upd_d, f'{label} updated date')
        if upd_d != releases[upd_v]:
            raise ValueError(f'{label}: updated date {upd_d} does not match {upd_v} ({releases[upd_v]})')
        if parse_version_key(upd_v) <= parse_version_key(add_v):
            raise ValueError(f'{label}: updated version {upd_v} must be newer than added {add_v}')
        if upd_d <= add_d:
            raise ValueError(f'{label}: updated date {upd_d} must be later than added {add_d}')
        if parse_version_key(upd_v) > parse_version_key(current_ver):
            raise ValueError(f'{label}: updated version {upd_v} exceeds current {current_ver}')


def validate(dtx_text, readme_text):
    pkg_match = re.search(r'\\ProvidesExplPackage\{wiseref\}\{([^}]+)\}\{([^}]+)\}', dtx_text)
    if not pkg_match:
        raise ValueError('Missing \\ProvidesExplPackage declaration in wiseref.dtx')
    pkg_date_slash, pkg_version = pkg_match.groups()
    current_ver = f'v{pkg_version}'
    current_date = check_iso_date(pkg_date_slash.replace('/', '-'), 'ProvidesExplPackage')
    parse_version_key(current_ver)

    if f'\\date{{{pkg_date_slash}\\qquad {current_ver}}}' not in dtx_text:
        raise ValueError('Manual \\date does not match \\ProvidesExplPackage')
    if f'Version {current_ver} ({current_date})' not in readme_text:
        raise ValueError('README version header does not match \\ProvidesExplPackage')

    pkg_start = dtx_text.index('%<*package>') + len('%<*package>')
    pkg_end = dtx_text.index('%</package>', pkg_start)
    doc_text = dtx_text[:pkg_start]
    pkg_text = dtx_text[pkg_start:pkg_end]

    # 1. Release timeline from \changes{vVER}{YYYY/MM/DD}{...}
    releases = {}
    for match in re.finditer(r'\\changes\{([^}]+)\}\{([^}]+)\}\{', doc_text):
        ver, raw_date = match.groups()
        parse_version_key(ver)
        iso_date = check_iso_date(raw_date.replace('/', '-'), f'\\changes{{{ver}}}')
        if ver in releases and releases[ver] != iso_date:
            raise ValueError(f'Conflicting dates for {ver} in \\changes: {releases[ver]} vs {iso_date}')
        if parse_version_key(ver) > parse_version_key(current_ver):
            raise ValueError(f'\\changes version {ver} exceeds current {current_ver}')
        releases[ver] = iso_date
    if current_ver not in releases:
        raise ValueError(f'Current version {current_ver} missing from \\changes entries')
    if releases[current_ver] != current_date:
        raise ValueError(f'\\changes date for {current_ver} ({releases[current_ver]}) != {current_date}')
    ordered = sorted(releases.items(), key=lambda kv: parse_version_key(kv[0]))
    for (v1, d1), (v2, d2) in zip(ordered, ordered[1:]):
        if d2 < d1:
            raise ValueError(f'Release dates out of order: {v1} ({d1}) > {v2} ({d2})')

    # 2. Public command & key extraction from implementation
    user_cmds, aux_cmds, active_keys = extract_package_api(pkg_text)
    en_doc, zh_doc, line_depths = split_bilingual_manual(doc_text)
    doc_lines = doc_text.splitlines()

    # 3. \DescribeMacro and \WiseDocCmd coverage + lifecycle badges
    described = set(re.findall(r'\\DescribeMacro\{\\([A-Za-z]+)\}', doc_text))
    since_entries = {}
    for idx, line in enumerate(doc_lines):
        if r'\cs_new_protected:Npn\WiseDocCmd' in line:
            continue
        pos = 0
        while True:
            hit = line.find(r'\WiseDocCmd', pos)
            if hit == -1:
                break
            cur = hit + len(r'\WiseDocCmd')
            args = []
            for _ in range(6):
                arg, cur = extract_braced_arg(line, cur)
                args.append(arg)
            pos = cur
            raw_cmd, _syntax, add_v, add_d, upd_v, upd_d = args
            cmd_match = re.fullmatch(r'\\([A-Za-z]+)', raw_cmd.strip())
            if not cmd_match:
                raise ValueError(f'Invalid command argument in \\WiseDocCmd: {raw_cmd}')
            cmd = cmd_match.group(1)
            if line_depths[idx] != 0:
                raise ValueError(f'\\WiseDocCmd{{\\{cmd}}} must sit outside \\ifWiseDocEnglish for EN/ZH parity')
            if cmd in since_entries:
                raise ValueError(f'Duplicate lifecycle entry for \\{cmd}')
            validate_entry_dates(f'WiseDocCmd({cmd})', add_v, add_d, upd_v, upd_d, releases, current_ver)
            described.add(cmd)
            since_entries[cmd] = (add_v, add_d, upd_v, upd_d)

    missing_describe = user_cmds - described
    extra_describe = described - (user_cmds | aux_cmds)
    if missing_describe:
        raise ValueError(f'Undocumented public user commands (missing \\DescribeMacro/\\WiseDocCmd): {sorted(missing_describe)}')
    if extra_describe:
        raise ValueError(f'\\DescribeMacro/\\WiseDocCmd references unknown commands: {sorted(extra_describe)}')

    # 4. \WiseDocSince badges (must be outside \ifWiseDocEnglish for EN/ZH parity)
    for idx, line in enumerate(doc_lines):
        if r'\cs_new_protected:Npn\WiseDocSince' in line:
            continue
        for match in re.finditer(
            r'\\WiseDocSince\{([^}]+)\}\{([^}]+)\}\{([^}]+)\}\{([^}]*)\}\{([^}]*)\}', line
        ):
            item_id, add_v, add_d, upd_v, upd_d = match.groups()
            if line_depths[idx] != 0:
                raise ValueError(f'\\WiseDocSince{{{item_id}}} must sit outside \\ifWiseDocEnglish for EN/ZH parity')
            if item_id in since_entries:
                raise ValueError(f'Duplicate \\WiseDocSince entry: {item_id}')
            validate_entry_dates(f'WiseDocSince({item_id})', add_v, add_d, upd_v, upd_d, releases, current_ver)
            since_entries[item_id] = (add_v, add_d, upd_v, upd_d)

    missing_since = user_cmds - set(since_entries)
    if missing_since:
        raise ValueError(f'Public user commands missing lifecycle metadata: {sorted(missing_since)}')

    # 5. User-facing Change history (\WiseDocRelease) parity with \changes
    release_entries = {}
    for idx, line in enumerate(doc_lines):
        if r'\cs_new_protected:Npn\WiseDocRelease' in line:
            continue
        for match in re.finditer(r'\\WiseDocRelease\{([^}]+)\}\{([^}]+)\}', line):
            ver, raw_date = match.groups()
            if line_depths[idx] != 0:
                raise ValueError(f'\\WiseDocRelease{{{ver}}} must sit outside \\ifWiseDocEnglish for EN/ZH parity')
            check_iso_date(raw_date, f'WiseDocRelease({ver})')
            if ver in release_entries:
                raise ValueError(f'Duplicate \\WiseDocRelease entry: {ver}')
            release_entries[ver] = raw_date
    if release_entries != releases:
        raise ValueError(f'Change history mismatch between \\changes ({releases}) and \\WiseDocRelease ({release_entries})')

    # 6. Auxiliary commands mentioned in both editions
    for cmd in sorted(aux_cmds):
        for lang, text in (('en', en_doc), ('zh', zh_doc)):
            if f'\\cs{{{cmd}}}' not in text and f'\\{cmd}' not in text:
                raise ValueError(f'Auxiliary command \\{cmd} missing from {lang} manual prose')

    # 7. Active option keys documented in both English and Chinese editions
    for key in sorted(active_keys):
        pattern = re.compile(rf'(?<![A-Za-z0-9-]){re.escape(key)}(?![A-Za-z0-9-])')
        for lang, text in (('en', en_doc), ('zh', zh_doc)):
            if not pattern.search(text):
                raise ValueError(f'Option key "{key}" is undocumented in {lang} manual')

    return {
        'version': current_ver,
        'releases': releases,
        'user_commands': sorted(user_cmds),
        'aux_commands': sorted(aux_cmds),
        'active_keys': sorted(active_keys),
        'badges': len(since_entries),
    }


def main():
    dtx_text = (ROOT / 'wiseref.dtx').read_text(encoding='utf-8')
    readme_text = (ROOT / 'README.md').read_text(encoding='utf-8')
    summary = validate(dtx_text, readme_text)
    print(
        f"Command & option lifecycle check: PASS "
        f"({len(summary['user_commands'])} user cmds, {len(summary['aux_commands'])} aux cmds, "
        f"{len(summary['active_keys'])} keys, {summary['badges']} badges, "
        f"{len(summary['releases'])} releases up to {summary['version']})"
    )


if __name__ == '__main__':
    try:
        main()
    except ValueError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
