"""Versioned boundary between lossless execution artifacts and LLM review input.

No repository names or task IDs are used by this module. Raw candidate patches,
logs and test results remain immutable. Only a typed source-code projection and
an allowlisted test outcome cross the judge API boundary.
"""
from __future__ import annotations

import base64
from collections import Counter
from fnmatch import fnmatch
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import posixpath
import zlib

SCHEMA = 'reviewbench-review-evidence/v2'
DEFAULT_MAX_INPUT_BYTES = 900_000  # Conservative byte bound; not a claimed token count.
COMPACT_MULTI_FILE_MAX_BYTES = 2_400_000
_TEST_DIRS = {
    'test', 'tests', 'fixture', 'fixtures', '__tests__', '__fixtures__', 'spec', 'specs', 'testdata',
    'androidtest', 'integrationtest', 'testfixtures', 'unittest', 'unittests',
    'functionaltest', 'functionaltests', 'javatest', 'javatests',
    'testing', 'integrationtesting', 'testkit', 'testutil', 'testutils', 'testhelper', 'testhelpers',
}
_GENERATED_CACHE_DIRS = {
    '__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache',
    '.gradle', '.bsp', 'node_modules', '.cargo', 'CMakeFiles', '.next', '.nuxt', '.svelte-kit', '.build',
}
_NON_PRODUCTION_DIRS = {
    '.github', '.gitlab', '.circleci', 'vendor', 'node_modules', 'third_party', 'thirdParty', '.git',
}
_LOCK_AND_CI_FILES = {
    'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'Cargo.lock', 'poetry.lock', 'Pipfile.lock',
    'go.sum', 'composer.lock', 'Gemfile.lock', '.travis.yml', 'Jenkinsfile', '.gitignore',
    '.editorconfig', '.clang-tidy', '.clang-format', '.rustfmt.toml',
}
_COMPOSER_AUTOLOAD_RE = re.compile(
    r'(?:^|/)vendor/(?:autoload\.php|composer/(?:autoload_(?:real|static|classmap|files|namespaces|psr4)\.php|ClassLoader\.php|InstalledVersions\.php|platform_check\.php|installed\.(?:php|json)))$'
)


def _is_composer_autoload_artifact(path):
    return bool(path and _COMPOSER_AUTOLOAD_RE.search(path))


_CARGO_MANIFEST_META_KEYS = frozenset({
    'name', 'version', 'edition', 'rust-version', 'authors', 'description', 'documentation',
    'readme', 'homepage', 'repository', 'license', 'license-file', 'keywords', 'categories',
    'workspace', 'build', 'links', 'exclude', 'include', 'publish', 'metadata', 'default-run',
    'autobins', 'autoexamples', 'autotests', 'autobenches', 'resolver', 'path', 'proc-macro',
    'crate-type', 'harness', 'required-features', 'bench', 'test', 'doctest', 'doc', 'plugin',
    'lto', 'panic', 'rpath', 'codegen-units', 'opt-level', 'debug', 'debug-assertions',
    'overflow-checks', 'incremental', 'strip', 'split-debuginfo', 'inherits', 'level', 'priority',
    'features', 'default-features', 'default_features', 'optional', 'package',
})
_CARGO_LOCK_VALID_LINE_PREFIXES = (
    '#', 'version = ', '[[package]]', '[[patch.unused]]', '[metadata]',
    'name = ', 'source = ', 'checksum = ', 'replace = ', 'dependencies = ', '"', ']',
)
_GO_SUM_LINE_RE = re.compile(r'^(\S+)\s+(\S+)\s+(h1:[A-Za-z0-9+/=]+)$')


def _strip_toml_comment(line):
    in_str = None
    esc = False
    for idx, ch in enumerate(line):
        if esc:
            esc = False
            continue
        if ch == '\\' and in_str == '"':
            esc = True
            continue
        if in_str is None:
            if ch in ('"', "'"):
                in_str = ch
            elif ch == '#':
                return line[:idx].strip()
        elif ch == in_str:
            in_str = None
    return line.strip()


def _classify_cargo_toml_section(header_body):
    hdr = header_body.strip()
    if hdr.startswith('[[') and hdr.endswith(']]'):
        return 'non_dep'
    if not (hdr.startswith('[') and hdr.endswith(']')):
        return None
    inner = hdr[1:-1].strip().lower()
    if inner in ('dependencies', 'dev-dependencies', 'build-dependencies', 'workspace.dependencies') or inner.endswith(
        ('.dependencies', '.dev-dependencies', '.build-dependencies')
    ):
        return 'dep_table'
    if inner.startswith(('dependencies.', 'dev-dependencies.', 'build-dependencies.', 'workspace.dependencies.')) or any(
        tok in inner for tok in ('.dependencies.', '.dev-dependencies.', '.build-dependencies.')
    ):
        return 'dep_subtable'
    return 'non_dep'


def _extract_cargo_subtable_dep_name(header_body):
    hdr = header_body.strip()
    if not (hdr.startswith('[') and hdr.endswith(']')) or hdr.startswith('[['):
        return None
    inner = hdr[1:-1].strip()
    low = inner.lower()
    for marker in (
        '.dependencies.', '.dev-dependencies.', '.build-dependencies.',
        'dependencies.', 'dev-dependencies.', 'build-dependencies.',
    ):
        idx = low.find(marker)
        if idx != -1 and (idx == 0 or marker.startswith('.')):
            tail = inner[idx + len(marker):].strip()
            dep = tail.split('.', 1)[0].strip('"\' ')
            return dep or None
    return None


def _extract_cargo_deps_from_toml_text(text):
    deps = set()
    sec = None
    brace_depth = 0
    for raw_ln in text.splitlines():
        cl = _strip_toml_comment(raw_ln)
        if not cl:
            continue
        if brace_depth > 0:
            brace_depth = max(0, brace_depth + cl.count('{') - cl.count('}'))
            continue
        s_cls = _classify_cargo_toml_section(cl)
        if s_cls is not None:
            sec = s_cls
            if s_cls == 'dep_subtable':
                sub_d = _extract_cargo_subtable_dep_name(cl)
                if sub_d and sub_d not in _CARGO_MANIFEST_META_KEYS:
                    deps.add(sub_d)
            continue
        if sec == 'dep_table' and '=' in cl and not cl.startswith('['):
            k_part, v_part = cl.split('=', 1)
            k0 = k_part.strip().split('.', 1)[0].strip('"\' ')
            if k0 and k0 not in _CARGO_MANIFEST_META_KEYS:
                deps.add(k0)
            v_s = v_part.strip()
            if v_s.startswith('{') and v_s.count('{') > v_s.count('}'):
                brace_depth = v_s.count('{') - v_s.count('}')
    return deps


def _extract_cargo_deps_from_lock_text(text):
    deps = set()
    for rln in text.splitlines():
        m_nm = re.match(r'^\s*name\s*=\s*"([^"]+)"', rln)
        if m_nm:
            deps.add(m_nm.group(1))
    return deps


def _collect_known_cargo_deps(entries, raw_bytes, *, rbf_map=None, reviewed_path=None, rev_before_txt=None):
    known_repo_deps = set()
    for o_scan in entries:
        if o_scan.get('binary'):
            continue
        op_scan = o_scan.get('path') or o_scan.get('old_path') or ''
        if PurePosixPath(op_scan).name == 'Cargo.toml':
            ch_scan = raw_bytes[o_scan['start']:o_scan['end']].decode('utf-8', 'replace')
            in_brace = 0
            for rln in ch_scan.splitlines():
                if rln[:1] in (' ', '-') and not rln.startswith('---'):
                    cl_s = _strip_toml_comment(rln[1:])
                    if not cl_s:
                        continue
                    if in_brace > 0:
                        in_brace = max(0, in_brace + cl_s.count('{') - cl_s.count('}'))
                        continue
                    if _classify_cargo_toml_section(cl_s) == 'dep_subtable':
                        sub_d = _extract_cargo_subtable_dep_name(cl_s)
                        if sub_d and sub_d not in _CARGO_MANIFEST_META_KEYS:
                            known_repo_deps.add(sub_d)
                        continue
                    if '=' in cl_s and not cl_s.startswith('['):
                        kp_s, vp_s = cl_s.split('=', 1)
                        k0 = kp_s.strip().split('.', 1)[0].strip('"\' ')
                        if k0 and k0 not in _CARGO_MANIFEST_META_KEYS:
                            known_repo_deps.add(k0)
                        vp_st = vp_s.strip()
                        if vp_st.startswith('{') and vp_st.count('{') > vp_st.count('}'):
                            in_brace = vp_st.count('{') - vp_st.count('}')
        elif PurePosixPath(op_scan).name == 'Cargo.lock':
            ch_scan = raw_bytes[o_scan['start']:o_scan['end']].decode('utf-8', 'replace')
            for rln in ch_scan.splitlines():
                if rln[:1] in (' ', '-') and not rln.startswith('---'):
                    m_nm = re.match(r'^\s*name\s*=\s*"([^"]+)"', rln[1:])
                    if m_nm:
                        known_repo_deps.add(m_nm.group(1))
    for kp, kv in (rbf_map or {}).items():
        if not isinstance(kv, str):
            continue
        nm = PurePosixPath(kp).name
        if nm == 'Cargo.toml':
            known_repo_deps.update(_extract_cargo_deps_from_toml_text(kv))
        elif nm == 'Cargo.lock':
            known_repo_deps.update(_extract_cargo_deps_from_lock_text(kv))
    if reviewed_path and isinstance(rev_before_txt, str):
        r_nm = PurePosixPath(reviewed_path).name
        if r_nm == 'Cargo.toml':
            known_repo_deps.update(_extract_cargo_deps_from_toml_text(rev_before_txt))
        elif r_nm == 'Cargo.lock':
            known_repo_deps.update(_extract_cargo_deps_from_lock_text(rev_before_txt))
    return known_repo_deps


def _is_local_or_workspace_cargo_dep(key, val):
    k = key.strip()
    v = val.strip().rstrip(',').strip()
    if k.endswith('.workspace') and v == 'true':
        return True
    if '.' in k and k.rsplit('.', 1)[1].strip() in ('features', 'optional', 'default-features', 'default_features', 'package'):
        return True
    if v.startswith('{') and (re.search(r'\bpath\s*=', v) or re.search(r'\bworkspace\s*=\s*true\b', v)):
        return True
    return False


def _is_cargo_new_subcrate_gitignore(entry, entries, raw_bytes):
    if not entry.get('added') or entry.get('binary'):
        return False
    p = entry.get('path') or ''
    if '/' not in p or PurePosixPath(p).name != '.gitignore':
        return False
    sib_manifest = str(PurePosixPath(p).parent / 'Cargo.toml')
    has_sib_manifest = any((o.get('path') or '') == sib_manifest and not o.get('deleted') for o in entries)
    if not has_sib_manifest:
        return False
    chunk = raw_bytes[entry['start']:entry['end']].decode('utf-8', 'replace')
    allowed_pats = {'/target', 'target', 'target/', '/target/', 'Cargo.lock', '/Cargo.lock', '**/*.rs.bk'}
    added_nonempty = []
    for ln in chunk.splitlines():
        if ln.startswith('+') and not ln.startswith('+++'):
            s = ln[1:].strip()
            if s and not s.startswith('#'):
                added_nonempty.append(s)
    return bool(added_nonempty) and all(s in allowed_pats for s in added_nonempty)


def _cargo_toml_adds_external_dep(entries, raw_bytes, *, known_deps=None):
    """Return True if any modified/added Cargo.toml entry introduces a non-path, non-workspace dependency."""
    known_repo_deps = set(known_deps) if known_deps is not None else _collect_known_cargo_deps(entries, raw_bytes)
    for o in entries:
        if o.get('deleted') or o.get('binary'):
            continue
        opath = o.get('path')
        if not opath or PurePosixPath(opath).name != 'Cargo.toml':
            continue
        chunk = raw_bytes[o['start']:o['end']].decode('utf-8', 'replace')
        removed_clean = Counter()
        existing_keys_in_file = set(known_repo_deps)
        in_brace_ex = 0
        for raw_ln in chunk.splitlines():
            if raw_ln[:1] in (' ', '-') and not raw_ln.startswith('---'):
                cl = _strip_toml_comment(raw_ln[1:])
                if cl:
                    if raw_ln.startswith('-'):
                        removed_clean[cl] += 1
                    if in_brace_ex > 0:
                        in_brace_ex = max(0, in_brace_ex + cl.count('{') - cl.count('}'))
                        continue
                    if _classify_cargo_toml_section(cl) == 'dep_subtable':
                        sub_ex = _extract_cargo_subtable_dep_name(cl)
                        if sub_ex and sub_ex not in _CARGO_MANIFEST_META_KEYS:
                            existing_keys_in_file.add(sub_ex)
                        continue
                    if '=' in cl and not cl.startswith('['):
                        kp_ex, vp_ex = cl.split('=', 1)
                        k_ex = kp_ex.strip().split('.', 1)[0].strip('"\' ')
                        if k_ex and k_ex not in _CARGO_MANIFEST_META_KEYS:
                            existing_keys_in_file.add(k_ex)
                        vp_exs = vp_ex.strip()
                        if vp_exs.startswith('{') and vp_exs.count('{') > vp_exs.count('}'):
                            in_brace_ex = vp_exs.count('{') - vp_exs.count('}')
        section_kind = None
        subtable_dep = None
        added_subtable_lines = None
        added_subtable_dep = None
        pending_inline_key = None
        pending_inline_val = []
        pending_brace_depth = 0
        pending_inline_has_plus = False
        for raw_ln in chunk.splitlines():
            if raw_ln.startswith(('diff --git ', 'index ', '--- ', '+++ ', '\\')):
                continue
            if raw_ln.startswith('@@ '):
                added_subtable_lines = None
                added_subtable_dep = None
                pending_inline_key = None
                pending_inline_val = []
                pending_brace_depth = 0
                pending_inline_has_plus = False
                m_hdr = re.match(r'^@@[^@]*@@\s*(.+)$', raw_ln)
                hdr_cl = _strip_toml_comment(m_hdr.group(1)) if m_hdr else ''
                section_kind = _classify_cargo_toml_section(hdr_cl) if hdr_cl else None
                subtable_dep = _extract_cargo_subtable_dep_name(hdr_cl) if section_kind == 'dep_subtable' else None
                continue
            prefix = raw_ln[:1]
            if prefix not in (' ', '+'):
                continue
            cl = _strip_toml_comment(raw_ln[1:])
            if not cl:
                continue
            sec = _classify_cargo_toml_section(cl)
            if sec is not None and pending_brace_depth <= 0:
                if added_subtable_lines is not None:
                    joined = '\n'.join(added_subtable_lines)
                    sub_known = bool(added_subtable_dep and added_subtable_dep in existing_keys_in_file and not re.search(r'\b(?:git|registry)\s*=', joined))
                    if not (sub_known or re.search(r'\bpath\s*=', joined) or re.search(r'\bworkspace\s*=\s*true\b', joined)):
                        return True
                section_kind = sec
                subtable_dep = _extract_cargo_subtable_dep_name(cl) if sec == 'dep_subtable' else None
                added_subtable_lines = [] if (prefix == '+' and sec == 'dep_subtable') else None
                added_subtable_dep = subtable_dep if added_subtable_lines is not None else None
                continue
            if added_subtable_lines is not None:
                if prefix == '+':
                    added_subtable_lines.append(cl)
                continue
            if pending_inline_key is not None:
                pending_inline_val.append(cl)
                if prefix == '+':
                    pending_inline_has_plus = True
                pending_brace_depth += cl.count('{') - cl.count('}')
                if pending_brace_depth > 0:
                    continue
                key_s = pending_inline_key
                val_s = ' '.join(pending_inline_val)
                had_plus = pending_inline_has_plus
                pending_inline_key = None
                pending_inline_val = []
                pending_brace_depth = 0
                pending_inline_has_plus = False
                if not had_plus:
                    continue
                base_dep = key_s.split('.', 1)[0].strip('"\' ')
                if section_kind == 'dep_table':
                    if not _is_local_or_workspace_cargo_dep(key_s, val_s):
                        if base_dep not in existing_keys_in_file or re.search(r'\b(?:git|registry)\s*=', val_s):
                            return True
                elif section_kind is None and val_s.startswith('{'):
                    if not _is_local_or_workspace_cargo_dep(key_s, val_s):
                        if (base_dep not in existing_keys_in_file or re.search(r'\b(?:git|registry)\s*=', val_s)) and re.search(r'\b(?:version|git|registry|features|default-features|optional|package)\s*=', val_s):
                            return True
                continue
            if prefix == ' ':
                if '=' in cl:
                    c_key, c_val = cl.split('=', 1)
                    c_key_s, c_val_s = c_key.strip(), c_val.strip()
                    if section_kind in ('dep_table', None) and c_val_s.startswith('{') and (c_val_s.count('{') > c_val_s.count('}')):
                        pending_inline_key = c_key_s
                        pending_inline_val = [c_val_s]
                        pending_brace_depth = c_val_s.count('{') - c_val_s.count('}')
                        pending_inline_has_plus = False
                continue
            if removed_clean[cl] > 0:
                removed_clean[cl] -= 1
                continue
            if '=' not in cl:
                continue
            key, val = cl.split('=', 1)
            key_s, val_s = key.strip(), val.strip()
            if section_kind in ('dep_table', None) and val_s.startswith('{') and (val_s.count('{') > val_s.count('}')):
                pending_inline_key = key_s
                pending_inline_val = [val_s]
                pending_brace_depth = val_s.count('{') - val_s.count('}')
                pending_inline_has_plus = True
                continue
            val_clean = val_s.rstrip(',').strip()
            if (
                (key_s in ('features', 'default-features', 'default_features', 'optional', 'workspace')
                 and (val_clean.startswith('[') or val_clean in ('true', 'false')))
                or (key_s == 'package' and val_s.rstrip().endswith(','))
            ):
                continue
            base_dep = key_s.split('.', 1)[0].strip('"\' ')
            if section_kind == 'non_dep':
                continue
            if section_kind == 'dep_table':
                if not _is_local_or_workspace_cargo_dep(key_s, val_s):
                    if base_dep not in existing_keys_in_file or re.search(r'\b(?:git|registry)\s*=', val_s):
                        return True
                continue
            if section_kind == 'dep_subtable':
                eff_sub_dep = subtable_dep or base_dep
                if key_s in ('version', 'git', 'registry') and not _is_local_or_workspace_cargo_dep(key_s, val_s):
                    if key_s in ('git', 'registry') or eff_sub_dep not in existing_keys_in_file:
                        return True
                continue
            # Unknown section (header above hunk): check unambiguous external dependency forms
            if re.search(r'\b(?:git|registry)\s*=', cl):
                return True
            if val_s.startswith('{'):
                if _is_local_or_workspace_cargo_dep(key_s, val_s):
                    continue
                if base_dep not in existing_keys_in_file and re.search(r'\b(?:version|git|registry|features|default-features|optional|package)\s*=', val_s):
                    return True
            elif val_s.startswith(('"', "'")) and base_dep not in _CARGO_MANIFEST_META_KEYS and base_dep not in existing_keys_in_file:
                sval = val_s.rstrip(',').strip()[1:-1].strip()
                if sval == '*' or re.match(r'^[\^~><=]*\d', sval):
                    return True
        if added_subtable_lines is not None:
            joined = '\n'.join(added_subtable_lines)
            sub_known = bool(added_subtable_dep and added_subtable_dep in existing_keys_in_file and not re.search(r'\b(?:git|registry)\s*=', joined))
            if not (sub_known or re.search(r'\bpath\s*=', joined) or re.search(r'\bworkspace\s*=\s*true\b', joined)):
                return True
    return False


def _is_workspace_cargo_lock_sync(entry, entries, raw_bytes, settings, *, known_deps=None):
    """Allow offline Cargo.lock workspace-member edge updates (when an allowed Cargo.toml was edited
    with zero net-added external registry/git package sources or checksums), deterministic
    Cargo-generated entry reorderings / lockfile normalizations with zero package/version/source additions,
    and offline initial Cargo.lock generation when start_sha had no Cargo.lock and zero external deps were added."""
    if entry.get('deleted') or entry.get('binary'):
        return False
    path = entry.get('path')
    if not path or PurePosixPath(path).name != 'Cargo.lock':
        return False
    rev_path = (settings or {}).get('reviewed_path')
    rev_parts = set(PurePosixPath(rev_path).parts[:-1]) if rev_path else set()
    if any(seg in _NON_PRODUCTION_DIRS and seg not in rev_parts for seg in PurePosixPath(path).parts[:-1]):
        return False
    chunk = raw_bytes[entry['start']:entry['end']].decode('utf-8', 'replace')
    added_lines = []
    removed_lines = []
    for line in chunk.splitlines():
        if line.startswith('+') and not line.startswith('+++'):
            body = line[1:].strip()
            if body:
                added_lines.append(body)
        elif line.startswith('-') and not line.startswith('---'):
            body = line[1:].strip()
            if body:
                removed_lines.append(body)
    if entry.get('added'):
        has_allowed_other = any(
            o is not entry
            and o.get('path')
            and all(_allowed(p, settings) for p in (o.get('old_path'), o.get('new_path')) if p is not None)
            for o in entries
        )
        if not has_allowed_other or '[[package]]' not in added_lines:
            return False
        if not all(ln.startswith(_CARGO_LOCK_VALID_LINE_PREFIXES) for ln in added_lines):
            return False
        for ln in added_lines:
            if ln.startswith('source = '):
                src_val = ln[len('source = '):].strip().strip('"\'')
                if not (
                    src_val in (
                        'registry+https://github.com/rust-lang/crates.io-index',
                        'sparse+https://index.crates.io/',
                    )
                    or src_val.startswith(('registry+file://', 'path+file://', 'directory+file://', 'git+'))
                ):
                    return False
        if _cargo_toml_adds_external_dep(entries, raw_bytes, known_deps=known_deps):
            return False
        return True
    added_counts = Counter(added_lines)
    removed_counts = Counter(removed_lines)
    if added_counts == removed_counts:
        return True
    net_added = added_counts - removed_counts
    net_removed = removed_counts - added_counts
    for added_body in net_added:
        if added_body.startswith(('source = "', "source = '", 'checksum = "', "checksum = '")):
            return False
    has_allowed_cargo_toml = any(
        not o.get('deleted')
        and o.get('path')
        and PurePosixPath(o['path']).name == 'Cargo.toml'
        and _allowed(o['path'], settings)
        for o in entries
    )
    if has_allowed_cargo_toml:
        return True
    has_allowed_source = any(
        o is not entry
        and not o.get('deleted')
        and o.get('path')
        and _allowed(o['path'], settings)
        for o in entries
    )
    if (
        has_allowed_source
        and not _cargo_toml_adds_external_dep(entries, raw_bytes, known_deps=known_deps)
        and not any(
            ln.startswith(('version = "', "version = '", 'source = ', 'checksum = '))
            for ln in net_added
        )
    ):
        return True
    return False


def _is_workspace_go_sum_sync(entry, entries, raw_bytes, settings):
    """Allow offline `go mod tidy` pruning/reordering of tracked go.sum alongside allowed Go edits
    when zero new external (module, version) pairs are added and no existing digest is tampered."""
    if entry.get('added') or entry.get('binary'):
        return False
    path = entry.get('path')
    if not path or PurePosixPath(path).name != 'go.sum':
        return False
    rev_path = (settings or {}).get('reviewed_path')
    rev_parts = set(PurePosixPath(rev_path).parts[:-1]) if rev_path else set()
    if any(seg in _NON_PRODUCTION_DIRS and seg not in rev_parts for seg in PurePosixPath(path).parts[:-1]):
        return False
    has_allowed_go = any(
        o is not entry
        and o.get('path')
        and (PurePosixPath(o['path']).name == 'go.mod' or o['path'].endswith('.go'))
        and all(_allowed(p, settings) for p in (o.get('old_path'), o.get('new_path')) if p is not None)
        for o in entries
    )
    if not has_allowed_go:
        return False
    chunk = raw_bytes[entry['start']:entry['end']].decode('utf-8', 'replace')
    added_mod_vers = set()
    removed_mod_vers = set()
    added_hashes = {}
    removed_hashes = {}
    for line in chunk.splitlines():
        if line.startswith('+') and not line.startswith('+++'):
            body = line[1:].strip()
            if not body:
                continue
            m = _GO_SUM_LINE_RE.match(body)
            if not m:
                return False
            mod, ver_field, digest = m.groups()
            base_ver = ver_field[:-7] if ver_field.endswith('/go.mod') else ver_field
            added_mod_vers.add((mod, base_ver))
            added_hashes.setdefault((mod, ver_field), set()).add(digest)
        elif line.startswith('-') and not line.startswith('---'):
            body = line[1:].strip()
            if not body:
                continue
            m = _GO_SUM_LINE_RE.match(body)
            if not m:
                return False
            mod, ver_field, digest = m.groups()
            base_ver = ver_field[:-7] if ver_field.endswith('/go.mod') else ver_field
            removed_mod_vers.add((mod, base_ver))
            removed_hashes.setdefault((mod, ver_field), set()).add(digest)
    if added_mod_vers - removed_mod_vers:
        return False
    for mv_key, digests in added_hashes.items():
        if mv_key in removed_hashes and digests != removed_hashes[mv_key]:
            return False
    return True


def _collect_env_patch_state(output):
    """Return (env_added_paths, env_modified_orig_blobs) from environment.patch and replay-environment.patch."""
    env_added_paths = set()
    env_modified_orig_blobs = {}
    output = Path(output)
    for ep_name in ('environment.patch', 'replay-environment.patch'):
        ep = output / ep_name
        if not ep.is_file():
            continue
        try:
            ep_entries, _ = patch_inventory(ep)
            for x in ep_entries:
                if x.get('added') and x.get('new_path'):
                    env_added_paths.add(x['new_path'])
                elif (
                    not x.get('added')
                    and not x.get('deleted')
                    and x.get('old_path')
                    and x.get('old_path') == x.get('new_path')
                    and x.get('old_blob')
                    and set(x['old_blob']) != {'0'}
                ):
                    env_modified_orig_blobs[x['old_path']] = x['old_blob']
        except Exception:
            pass
    return env_added_paths, env_modified_orig_blobs


def _is_restored_modified_env_file(entry, env_modified_orig_blobs):
    """True when candidate ran `git checkout` on a pre-dirty tracked environment file, restoring its exact HEAD blob."""
    if entry.get('added') or entry.get('deleted'):
        return False
    path = entry.get('path')
    if not path or entry.get('old_path') != entry.get('new_path'):
        return False
    env_old = env_modified_orig_blobs.get(path)
    cand_new = entry.get('new_blob')
    if not env_old or not cand_new or len(env_old) < 7 or len(cand_new) < 7:
        return False
    return cand_new.startswith(env_old) or env_old.startswith(cand_new)


def _is_deleted_preexisting_vendor_or_modules(entry):
    if not entry.get('deleted'):
        return False
    old_p = entry.get('old_path') or ''
    if not old_p:
        return False
    parts = PurePosixPath(old_p).parts
    return any(seg in {'vendor', 'node_modules'} for seg in parts)


_COLOCATED_TEST_FILE_RE = re.compile(
    r'(?:^|/)(?:'
    r'.*_test\.go|'
    r'test_[^/]+\.py|[^/]+_test\.py|(?:test|tests|conftest)\.py|'
    r'[^/]+\.(?:test|spec)(?:\.[^/]+)*\.(?:js|jsx|ts|tsx|mjs|cjs)|'
    r'[^/]+(?:Test|Tests|TestCase|IT)\.java|'
    r'[^/]+(?:Test|Tests)\.kt|'
    r'[^/]+(?:Spec|Suite|Test)\.scala|'
    r'[^/]+_(?:test|tests)\.rs|(?:test|tests)\.rs|'
    r'[^/]+(?:Test|Tests)\.cs|'
    r'[^/]*(?:Tests|Test|Spec)\.swift|'
    r'[^/]+_(?:spec|test)\.rb|'
    r'[^/]+Test\.php|'
    r'[^/]+_(?:test|tests|unittest)\.(?:c|cc|cpp|cxx)|test_[^/]+\.(?:c|cc|cpp|cxx)|'
    r'[^/]+(?:Test|Tests|UnitTest|UnitTests)\.(?:c|cc|cpp|cxx)'
    r')$'
)
_LANGUAGE_EXTENSION_FAMILIES = (
    ('.c', '.cc', '.cpp', '.cxx', '.cppm', '.ixx', '.h', '.hh', '.hpp', '.hxx', '.inl', '.ipp', '.tpp'),
    ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs'),
    ('.java', '.kt'),
)
_TASK_SCOPE_CACHE = None


_TEST_RUNNER_CONFIG_FILE_RE = re.compile(
    r'(?:^|/)(?:'
    r'jest\.config\.[^/]+|'
    r'vitest\.config\.[^/]+|'
    r'pytest\.ini|'
    r'phpunit\.xml(?:\.dist)?|'
    r'\.rspec|'
    r'tox\.ini|'
    r'noxfile\.py|'
    r'karma\.conf\.[^/]+|'
    r'\.mocharc\.[^/]+|'
    r'mocha\.opts|'
    r'cypress\.config\.[^/]+|'
    r'playwright\.config\.[^/]+'
    r')$',
    re.I,
)


def is_colocated_test_file(path):
    return bool(path and _COLOCATED_TEST_FILE_RE.search(path))


def is_test_runner_config_file(path):
    return bool(path and _TEST_RUNNER_CONFIG_FILE_RE.search(path))


def _task_scope_overrides():
    global _TASK_SCOPE_CACHE
    if _TASK_SCOPE_CACHE is None:
        enr_path = Path(__file__).with_name('task-prompt-enrichment-v2.json')
        _TASK_SCOPE_CACHE = json.loads(enr_path.read_text()).get('tasks', {}) if enr_path.is_file() else {}
    return _TASK_SCOPE_CACHE


def _expand_glob_variants(pattern):
    """Expand `/**/` and `**/` so zero intermediate directories match as documented."""
    results = {pattern, pattern.rstrip('/') + '/*'}
    queue = [pattern]
    while queue:
        cur = queue.pop()
        if '/**/' in cur:
            collapsed = cur.replace('/**/', '/', 1)
            if collapsed not in results:
                results.add(collapsed)
                results.add(collapsed.rstrip('/') + '/*')
                queue.append(collapsed)
        if cur.startswith('**/'):
            root_var = cur[3:]
            if root_var and root_var not in results:
                results.add(root_var)
                results.add(root_var.rstrip('/') + '/*')
                queue.append(root_var)
        if cur.endswith('/**'):
            prefix_dir = cur[:-3]
            if prefix_dir:
                results.add(prefix_dir + '/*')
    return results


def effective_allowed_files(settings, task_id=None):
    """Allow all repository production & module/build files outside tests, fixtures, lockfiles, CI, and vendor dirs.
    Eliminates mechanical single-directory / single-extension deadlocks and per-task spoiler globs!
    """
    tid = task_id or (settings or {}).get('task_id')
    if not tid and (settings or {}).get('model') == 'fixture' and (settings or {}).get('allowed_files'):
        return list(settings['allowed_files'])
    return ['**']


_BOGUS_WILDCARD_TEST_PATTERNS = frozenset({
    'config.py', '**/config.py', 'configuration.py', '**/configuration.py',
    'pyproject.toml', '**/pyproject.toml',
    'setup.py', '**/setup.py',
    'setup.cfg', '**/setup.cfg',
    '*.toml', '**/*.toml',
    '*.yaml', '**/*.yaml',
    '*.yml', '**/*.yml',
})


def effective_test_files(settings, task_id=None):
    tid = task_id or (settings or {}).get('task_id')
    base = list((settings or {}).get('test_files') or [])
    excluded = list(_effective_excl_test_globs(settings, tid))
    for sp in _effective_sync_test_globs(settings, tid):
        if sp not in excluded:
            excluded.append(sp)
    excluded_set = set(excluded)
    return [
        p for p in base
        if p not in excluded_set
        and not (excluded and _matches(p, excluded))
        and p not in _BOGUS_WILDCARD_TEST_PATTERNS
    ]


class EvidenceError(ValueError):
    """Invalid/unsupported evidence is an infrastructure error, never a model score."""


COMPACT_SCHEMA = 'reviewbench-review-evidence/v3'
REPEATED_SCHEMA = 'reviewbench-review-evidence/v4'
MAX_EXPANDED_SOURCE_BYTES = 128 * 1024 * 1024


class EvidenceCapacityError(EvidenceError):
    """An intact source projection needs a more compact lossless representation."""


def _source_stats(path):
    path = Path(path)
    if not path.is_file():
        return {'sha256': sha256(b'').hexdigest(), 'bytes': 0, 'characters': 0}
    raw_b = path.read_bytes()
    if b'\x00' in raw_b:
        raise EvidenceError('Non-text source cannot enter review evidence')
    decoded = raw_b.decode('utf-8', 'replace')
    return {'sha256': sha256(raw_b).hexdigest(), 'bytes': len(raw_b), 'characters': len(decoded)}


def _target_paths(output):
    output = Path(output)
    prefix = 'model-' if (output / 'model-files.json').is_file() else ''
    return output / (prefix + 'before.txt'), output / (prefix + 'after.txt')


def _reviewed_path(output, settings):
    path = settings.get('reviewed_path')
    if not path:
        match = re.search(r'^File: (.+)$', (Path(output) / 'prompt.txt').read_text(), re.MULTILINE)
        path = match.group(1) if match else None
    if not path and (Path(output)/'run.json').is_file():
        path=json.loads((Path(output)/'run.json').read_text()).get('reviewed_path')
    return _path(path) if path else None


def _verify_target_patch(output, entry, reviewed_path, before_exists, after_exists):
    """Apply only the preserved target delta in a disposable tree, never the real repo."""
    import os
    import shutil
    import subprocess
    import tempfile
    output = Path(output)
    raw = output / ('model.patch' if (output / 'model-files.json').is_file() else 'candidate.patch')
    before, after = _target_paths(output)
    if entry is None:
        if before_exists != after_exists or _source_stats(before) != _source_stats(after):
            raise EvidenceError('Target source differs without a matching saved patch')
        return
    if reviewed_path not in (entry['old_path'], entry['new_path']):
        raise EvidenceError('Target projection is not bound to the reviewed path')
    with tempfile.TemporaryDirectory(prefix='reviewbench-source-proof-') as directory:
        directory = Path(directory); tree = directory / 'tree'; tree.mkdir()
        if before_exists is not False:
            target = tree / reviewed_path; target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before.read_bytes() if before.is_file() else b'')
        delta = directory / 'target.patch'
        with raw.open('rb') as source, delta.open('wb') as destination:
            source.seek(entry['start']); remaining = entry['patch_bytes']
            while remaining:
                chunk = source.read(min(1024 * 1024, remaining))
                if not chunk:raise EvidenceError('Saved source patch ended unexpectedly')
                destination.write(chunk); remaining -= len(chunk)
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        process = subprocess.run(['git', 'apply', '--whitespace=nowarn', str(delta)],
            cwd=tree, env=env, capture_output=True, timeout=120)
        if process.returncode:
            raise EvidenceError('Saved target patch does not reconstruct its source: ' + process.stderr.decode(errors='replace')[-1000:])
        target = tree / reviewed_path
        if after_exists is False:
            if target.exists():raise EvidenceError('Deleted target was reconstructed as present')
        elif not target.is_file() or target.is_symlink() or file_digest(target) != _source_stats(after)['sha256']:
            raise EvidenceError('Reconstructed target differs from the complete saved source')


def _factor_interleaved_source(path):
    """Describe literal insertion before every code point; prove the entire file."""
    path = Path(path)
    if path.stat().st_size > MAX_EXPANDED_SOURCE_BYTES:
        return None
    try:
        with path.open('r', encoding='utf-8', newline='') as stream:
            prefix = stream.read(65536)
    except UnicodeDecodeError:
        return None
    if len(prefix) < 256 or '\x00' in prefix:return None
    anchor = prefix[:64]; positions = []; start = 64
    while len(positions) < 4:
        position = prefix.find(anchor, start)
        if position < 0:break
        positions.append(position); start = position + 1
    for position in positions:
        width = position - 1
        if width < 64:continue
        inserted = prefix[:width]; source_chars = []; trailing = False; valid = True
        try:
            with path.open('r', encoding='utf-8', newline='') as stream:
                if stream.read(width) != inserted:continue
                while True:
                    ch = stream.read(1)
                    if ch == '':trailing = True;break
                    if ch == '\x00':valid = False;break
                    source_chars.append(ch); block = stream.read(width)
                    if block == '':break
                    if block != inserted:valid = False;break
        except UnicodeDecodeError:
            continue
        if not valid:continue
        source = ''.join(source_chars)
        if len(source) < 32:continue
        encoded = inserted.encode(); digest = sha256(); size = 0
        for ch in source:
            data = ch.encode(); digest.update(encoded); digest.update(data); size += len(encoded) + len(data)
        if trailing:digest.update(encoded);size += len(encoded)
        if size != path.stat().st_size or digest.hexdigest() != file_digest(path):continue
        return {'operation': 'insert_literal_before_each_codepoint', 'input_text': source,
                'inserted_text': inserted, 'trailing_insertion': trailing,
                'result_bytes': size, 'result_characters': len(source) * (len(inserted) + 1) + (len(inserted) if trailing else 0),
                'result_sha256': digest.hexdigest()}
    return None


def _factor_repeated_source(path):
    """Find repeated literal source blocks; retain every insertion and code point.

    This is a bounded presentation transform, not a filter or a candidate edit.
    v4 explicitly lists insertion offsets, including repeated identical offsets.
    """
    from collections import Counter
    path = Path(path)
    if path.stat().st_size > MAX_EXPANDED_SOURCE_BYTES:
        return None
    raw_b = path.read_bytes()
    if b'\x00' in raw_b:
        raise EvidenceError('Non-text source cannot enter review evidence')
    try:
        text = raw_b.decode('utf-8', 'strict')
    except UnicodeDecodeError:
        return None
    if '\x00' in text:
        raise EvidenceError('Non-text source cannot enter review evidence')
    sample = text[:65536]
    lines = sample.splitlines(keepends=True)
    counts = Counter(lines)
    anchors = list(dict.fromkeys(line for line in lines
        if len(line.strip()) >= 4 and counts[line] >= 4))[:32]
    candidates = set()
    for anchor in anchors:
        positions = []; start = 0
        while len(positions) < 8:
            index = sample.find(anchor, start)
            if index < 0: break
            positions.append(index); start = index + len(anchor)
        for left, right in zip(positions, positions[1:]):
            width = 0; limit = min(16384, len(sample) - right, right - left)
            while width < limit and sample[left + width] == sample[right + width]:
                width += 1
            if width >= 16:
                candidates.add(sample[left:left + width])
    candidates = sorted(candidates, key=lambda x: len(x) * max(0, sample.count(x)-1),
                        reverse=True)[:16]
    best = None; best_size = len(text.encode())
    for block in candidates:
        if text.count(block) < 4: continue
        parts = text.split(block); offsets = []; cursor = 0
        for part in parts[:-1]:
            cursor += len(part); offsets.append(cursor)
        source = ''.join(parts)
        operation = {'operation': 'insert_literal_at_offsets', 'input_text': source,
                     'inserted_text': block, 'insertion_offsets': offsets,
                     'result_bytes': path.stat().st_size, 'result_characters': len(text),
                     'result_sha256': file_digest(path)}
        size = len(json.dumps(operation, ensure_ascii=False).encode())
        if size < best_size:
            # Independently reconstruct the whole source before accepting a factor.
            chunks = []; start = 0
            for offset in offsets:
                chunks.extend([source[start:offset], block]); start = offset
            chunks.append(source[start:])
            if ''.join(chunks) != text:
                raise EvidenceError('Repeated source factor failed full reconstruction')
            best, best_size = operation, size
    return best if best is not None and best_size < len(text.encode()) / 2 else None


def _operation_chunks(operation):
    source = operation['input_text']; inserted = operation['inserted_text']
    if operation['operation'] == 'insert_literal_before_each_codepoint':
        for ch in source:
            yield inserted; yield ch
        if operation['trailing_insertion']: yield inserted
    else:
        start = 0
        for offset in operation['insertion_offsets']:
            yield source[start:offset]; yield inserted; start = offset
        yield source[start:]


def _validate_source_operation(operation, schema):
    if not isinstance(operation, dict):
        raise EvidenceError('Invalid exact source operation')
    kind = operation.get('operation')
    common = {'operation','path','input_text','inserted_text','result_bytes',
              'result_characters','result_sha256'}
    extra = {'trailing_insertion'} if kind == 'insert_literal_before_each_codepoint' else {'insertion_offsets'}
    if kind not in {'insert_literal_before_each_codepoint','insert_literal_at_offsets'} or set(operation) != common | extra:
        raise EvidenceError('Unknown exact source operation')
    if kind == 'insert_literal_at_offsets' and schema != REPEATED_SCHEMA:
        raise EvidenceError('Explicit insertion offsets require the v4 evidence contract')
    for key in ['input_text','inserted_text']:
        if not isinstance(operation[key], str) or '\x00' in operation[key]:
            raise EvidenceError('Source operation must contain plain source text')
    source = operation['input_text']; inserted = operation['inserted_text']
    if not inserted: raise EvidenceError('Invalid literal source insertion')
    if kind == 'insert_literal_before_each_codepoint':
        if type(operation['trailing_insertion']) is not bool:
            raise EvidenceError('Invalid literal source insertion')
        count = len(source) + int(operation['trailing_insertion'])
    else:
        offsets = operation['insertion_offsets']
        if (not isinstance(offsets, list) or not offsets or
                any(type(x) is not int or x < 0 or x > len(source) for x in offsets) or
                any(a > b for a,b in zip(offsets, offsets[1:]))):
            raise EvidenceError('Invalid ordered Unicode insertion offsets')
        count = len(offsets)
    size = len(source.encode()) + len(inserted.encode()) * count
    chars = len(source) + len(inserted) * count
    if (type(operation['result_bytes']) is not int or type(operation['result_characters']) is not int
            or operation['result_bytes'] != size or operation['result_characters'] != chars):
        raise EvidenceError('Source operation length mismatch')
    if size > MAX_EXPANDED_SOURCE_BYTES:
        raise EvidenceCapacityError('Exact source reconstruction exceeds bounded verification capacity')
    digest = sha256()
    for chunk in _operation_chunks(operation): digest.update(chunk.encode())
    if digest.hexdigest() != operation['result_sha256']:
        raise EvidenceError('Exact source reconstruction hash mismatch')
    return size


def _exact_source_operation(output, settings, entry):
    reviewed = _reviewed_path(output, settings)
    if (not reviewed or entry['old_path'] != reviewed or entry['new_path'] != reviewed
            or entry['added'] or entry['deleted'] or entry['binary']):return None
    if re.search(br'(?m)^(?:old mode|new mode|rename from|rename to) ', entry['preview']):return None
    before, after = _target_paths(output)
    if not before.is_file() or not after.is_file():return None
    operation = _factor_interleaved_source(after) or _factor_repeated_source(after)
    if operation is None:return None
    _verify_target_patch(output, entry, reviewed, True, True)
    return {**operation, 'path': reviewed}


def serialize_compact_payload(payload, max_bytes=None):
    if max_bytes is None:
        sc_paths = ((payload or {}).get('source_changes') or {}).get('paths') or []
        eff_max_bytes = COMPACT_MULTI_FILE_MAX_BYTES if isinstance(sc_paths, list) and len(sc_paths) > 1 else DEFAULT_MAX_INPUT_BYTES
    else:
        eff_max_bytes = int(max_bytes)
    required = {'schema_version','task','source_changes','target_context','correctness','scope'}
    optional = {'related_before_files', 'unmodified_caller_files'}
    if (not isinstance(payload, dict) or not (required <= set(payload) <= (required | optional))
            or payload.get('schema_version') not in {COMPACT_SCHEMA, REPEATED_SCHEMA}):
        raise EvidenceError('Unsupported compact review evidence schema')
    for opt_k in ('related_before_files', 'unmodified_caller_files'):
        if opt_k in payload:
            rbf = payload[opt_k]
            if not isinstance(rbf, dict) or any(not isinstance(k, str) or not isinstance(v, str) or '\x00' in v for k, v in rbf.items()):
                raise EvidenceError(f'Invalid {opt_k} in compact review evidence')
    text = json.dumps(payload, ensure_ascii=False)
    if len(text.encode()) > eff_max_bytes:
        raise EvidenceCapacityError(f'Compact source evidence exceeds {eff_max_bytes} bytes; raw artifacts retained')
    changes = payload['source_changes']; context = payload['target_context']
    if not isinstance(changes, dict) or set(changes) != {'paths','patch','exact_operations'}:
        raise EvidenceError('Unexpected fields in compact source changes')
    req_ctx = {'path','before','before_sha256','before_exists','after_exists','after'}
    opt_ctx = {'before_windowed'}
    if not isinstance(context, dict) or not (req_ctx <= set(context) <= (req_ctx | opt_ctx)):
        raise EvidenceError('Unexpected fields in compact target context')
    if 'before_windowed' in context and type(context['before_windowed']) is not bool:
        raise EvidenceError('Invalid compact target before_windowed flag')
    if not isinstance(context['path'], str):raise EvidenceError('Compact target path must be text')
    path = _path(context['path'])
    if path != context['path'] or not isinstance(context['before'],str):raise EvidenceError('Invalid compact target path/source')
    if sha256(context['before'].encode()).hexdigest() != context['before_sha256']:
        raise EvidenceError('Compact before-source hash mismatch')
    after = context['after']
    if not isinstance(after,dict) or set(after) != {'representation','sha256','bytes','characters'}:
        raise EvidenceError('Unexpected compact after-source fields')
    if after['representation'] not in {'same_as_before','apply_source_changes','absent'}:
        raise EvidenceError('Unknown compact source representation')
    if not isinstance(after['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',after['sha256']):raise EvidenceError('Invalid compact source hash')
    if any(type(after[k]) is not int or after[k] < 0 for k in ['bytes','characters']):raise EvidenceError('Invalid compact source size')
    # Reuse the exact v2 field, text, scope, and test-outcome validator. This view
    # is for validation only and is never sent to the judge as fabricated source.
    legacy = {'schema_version':SCHEMA,'task':payload['task'],
              'source_changes':{'paths':changes['paths'],'patch':changes['patch']},
              'target_context':{'before':context['before'],'after':'',
                                'before_exists':context['before_exists'],'after_exists':context['after_exists']},
              'correctness':payload['correctness'],'scope':payload['scope']}
    serialize_review_payload(legacy,eff_max_bytes)
    if not isinstance(changes['exact_operations'],list):raise EvidenceError('Invalid source operations')
    paths=set();expanded=0
    for operation in changes['exact_operations']:
        size = _validate_source_operation(operation, payload['schema_version'])
        if not isinstance(operation['path'],str):raise EvidenceError('Source operation path must be text')
        name=_path(operation['path'])
        if name in paths or name not in changes['paths']:raise EvidenceError('Duplicate/unlisted source operation path')
        paths.add(name)
        if name != path:raise EvidenceError('Exact operation requires the complete reviewed target context')
        expanded += size
        if expanded > MAX_EXPANDED_SOURCE_BYTES:
            raise EvidenceCapacityError('Exact source reconstruction exceeds bounded verification capacity')
        chars = operation['result_characters']
        if name==path and (after['sha256']!=operation['result_sha256'] or after['bytes']!=size or after['characters']!=chars):raise EvidenceError('Target source differs from its exact operation')
    if after['representation']=='same_as_before':
        if context.get('before_windowed') is True:
            if after['bytes']<len(context['before'].encode()):raise EvidenceError('Windowed unchanged source exceeds full source size')
        elif after['sha256']!=context['before_sha256'] or after['bytes']!=len(context['before'].encode()) or after['characters']!=len(context['before']):
            raise EvidenceError('Unchanged source reference is not identical')
    elif after['representation']=='absent':
        if context['after_exists'] is not False or after['bytes'] or after['characters'] or after['sha256']!=sha256(b'').hexdigest():raise EvidenceError('Invalid deleted-source representation')
    elif path not in changes['paths']:raise EvidenceError('Changed target is absent from source changes')
    for line in changes['patch'].splitlines():
        if line.startswith('diff --git '):
            old,new=_header_paths(line)
            if old in paths or new in paths:raise EvidenceError('Source operation also appears in ordinary patch')
    text=json.dumps(payload,ensure_ascii=False)
    if len(text.encode())>eff_max_bytes:raise EvidenceCapacityError(f'Compact source evidence exceeds {eff_max_bytes} bytes; raw artifacts retained')
    return text


def require_reviewable_target(output, settings, violations):
    """Auxiliary invalid edits fail scope; they do not hide the readable target.

    Only metadata about excluded changes is forwarded. Their patch bodies,
    symlink targets and binary data never become source text. The reviewed
    target itself must still be reviewable, otherwise evidence fails closed.
    """
    unsupported=[v for v in violations if v['reason']=='unsupported_source_kind']
    if not unsupported:return
    path=_reviewed_path(output,settings)
    if path is None or any(path in [v['old_path'],v['new_path']] for v in unsupported):
        raise EvidenceError('Non-text reviewed target requires an explicit reviewer; raw artifacts retained')


def _attach_auxiliary_context_within_budget(payload, rbf_map, ucf_map, limit, *, defer_to_compact=False):
    """Attach optional cross-file auxiliary context while strictly respecting max_bytes.

    Core evidence fields (`task`, `source_changes`, `target_context`, `correctness`,
    `scope`) are never modified or truncated. When `defer_to_compact=True` (v2 with
    compact fallback enabled), an overflow is left for `build_review_evidence` to
    upgrade cleanly to the v3 compact schema before trimming optional context.
    """
    limit = int(limit)
    if not rbf_map and not ucf_map:
        return payload
    trial = dict(payload)
    if ucf_map:
        trial['unmodified_caller_files'] = dict(ucf_map)
    if rbf_map:
        trial['related_before_files'] = dict(rbf_map)
    if len(json.dumps(trial, ensure_ascii=False).encode()) <= limit:
        payload.update(trial)
        return payload
    if defer_to_compact:
        payload.update(trial)
        return payload
    if len(json.dumps(payload, ensure_ascii=False).encode()) > limit:
        return payload
    marker = '\n... [auxiliary context truncated to fit evidence byte budget]'
    for field, items in (('unmodified_caller_files', ucf_map), ('related_before_files', rbf_map)):
        if not items:
            continue
        for key, val in sorted(items.items()):
            bucket = payload.setdefault(field, {})
            bucket[key] = val
            if len(json.dumps(payload, ensure_ascii=False).encode()) <= limit:
                continue
            lo, hi, best = 64, len(val), None
            while lo <= hi:
                mid = (lo + hi) // 2
                cand = val[:mid] + marker
                bucket[key] = cand
                if len(json.dumps(payload, ensure_ascii=False).encode()) <= limit:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            if best is not None:
                nl = val.rfind('\n', max(64, best - 256), best)
                cut = nl if nl >= 64 else best
                bucket[key] = val[:cut] + marker
            else:
                bucket.pop(key, None)
                if not bucket:
                    payload.pop(field, None)
                break
    return payload


def _window_large_before_text(before_text, target_patch_chunk, header_lines=120, context_radius=120, *, elide_hunk_interior=False):
    """Deterministically window an oversized `before` file around its header and every diff hunk."""
    b_lines = before_text.splitlines(keepends=True)
    total = len(b_lines)
    if total <= header_lines + 2 * context_radius and not elide_hunk_interior:
        return None
    intervals = [(1, min(total, header_lines))]
    if target_patch_chunk:
        for ln in target_patch_chunk.splitlines():
            m = _DIFF_HUNK_HDR_RE.match(ln)
            if m:
                old_start = max(1, int(m.group(1)))
                old_count = int(m.group(2)) if m.group(2) is not None else 1
                old_end = max(old_start, old_start + max(1, old_count) - 1)
                if elide_hunk_interior and (old_end - old_start) > 2 * context_radius:
                    intervals.append((max(1, old_start - context_radius), min(total, old_start + context_radius)))
                    intervals.append((max(1, old_end - context_radius), min(total, old_end + context_radius)))
                else:
                    intervals.append((max(1, old_start - context_radius), min(total, old_end + context_radius)))
    intervals.sort()
    merged = []
    for lo, hi in intervals:
        if merged and lo <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    if len(merged) == 1 and merged[0] == (1, total):
        return None
    eol = '\r\n' if b_lines and b_lines[0].endswith('\r\n') else '\n'
    parts = []
    prev_hi = 0
    for lo, hi in merged:
        if lo > prev_hi + 1:
            parts.append(f'... [lines {prev_hi + 1}-{lo - 1} omitted for 900KB evidence budget] ...{eol}')
        parts.extend(b_lines[lo - 1:hi])
        if parts and not parts[-1].endswith(('\n', '\r')):
            parts.append(eol)
        prev_hi = hi
    if prev_hi < total:
        parts.append(f'... [lines {prev_hi + 1}-{total} omitted for 900KB evidence budget] ...{eol}')
    windowed = ''.join(parts)
    return windowed if len(windowed.encode('utf-8')) < len(before_text.encode('utf-8')) else None


def build_compact_review_evidence(output, settings):
    output=Path(output);patch,manifest,violations,candidate_audit=project_candidate(output,settings,compact=True)
    require_reviewable_target(output,settings,violations)
    tests,test_audit=test_outcome(output,settings);path=_reviewed_path(output,settings)
    if path is None:raise EvidenceError('Compact review context requires an explicit reviewed path')
    before_path,after_path=_target_paths(output);derived=(output/'model-files.json').is_file();state_file=output/('model-source-context.json' if derived else 'source-context.json');state=json.loads(state_file.read_text()) if state_file.is_file() else {};entry=next((r for r in manifest if path in (r['old_path'],r['new_path'])),None)
    for side,source_path in [('before',before_path),('after',after_path)]:
        if state.get(side+'_exists') is None:
            state[side+'_exists']=(entry['old_path']==path if side=='before' else entry['new_path']==path) if entry else (True if source_path.is_file() and source_path.stat().st_size else None)
    before='' if state['before_exists'] is False else before_path.read_bytes().decode('utf-8', 'replace') if before_path.is_file() else ''
    before_stats={'sha256':sha256(before.encode()).hexdigest(),'bytes':len(before.encode()),'characters':len(before)}
    after_stats={'sha256':sha256(b'').hexdigest(),'bytes':0,'characters':0} if state['after_exists'] is False else _source_stats(after_path)
    raw=output/('model.patch' if derived else 'candidate.patch');entries,_=patch_inventory(raw);target_entry=next((r for r in entries if path in (r['old_path'],r['new_path'])),None)
    _verify_target_patch(output,target_entry,path,state['before_exists'],state['after_exists'])
    if (
        state['before_exists'] is not False
        and state['after_exists'] is not False
        and before_path.is_file()
        and after_path.is_file()
        and file_digest(before_path) == file_digest(after_path)
    ):
        after_stats = dict(before_stats)
    representation='absent' if state['after_exists'] is False else 'same_as_before' if before_stats==after_stats else 'apply_source_changes'
    operations=candidate_audit.get('exact_operations',[]);source_paths=sorted({r['new_path'] or r['old_path'] for r in manifest if r['disposition']=='source_change'})
    schema = REPEATED_SCHEMA if any(op['operation'] == 'insert_literal_at_offsets' for op in operations) else COMPACT_SCHEMA
    payload={'schema_version':schema,'task':(output/'prompt.txt').read_text(),
             'source_changes':{'paths':source_paths,'patch':patch,'exact_operations':operations},
             'target_context':{'path':path,'before':before,'before_sha256':before_stats['sha256'],
                               'before_exists':state['before_exists'],'after_exists':state['after_exists'],
                               'after':{'representation':representation,**after_stats}},
             'correctness':tests,'scope':{'ok':not violations,'violations':violations}}
    rbf_filtered = {}
    rbf_path = output / 'related-before-files.json'
    if rbf_path.is_file():
        rbf_data = json.loads(rbf_path.read_text())
        if isinstance(rbf_data, dict) and rbf_data:
            rbf_filtered = {k: v for k, v in sorted(rbf_data.items()) if k in source_paths and k != path and isinstance(v, str) and '\x00' not in v}
    ucf_filtered = {}
    ucf_path = output / 'unmodified-caller-files.json'
    if ucf_path.is_file():
        ucf_data = json.loads(ucf_path.read_text())
        if isinstance(ucf_data, dict) and ucf_data:
            ucf_filtered = {
                k: v for k, v in sorted(ucf_data.items())
                if k not in source_paths and k != path and isinstance(k, str) and isinstance(v, str) and '\x00' not in v
            }
    explicit_limit = settings.get('judge_input_max_bytes')
    limit = int(explicit_limit) if explicit_limit is not None else DEFAULT_MAX_INPUT_BYTES
    trial_full = dict(payload)
    if ucf_filtered:
        trial_full['unmodified_caller_files'] = dict(ucf_filtered)
    if rbf_filtered:
        trial_full['related_before_files'] = dict(rbf_filtered)
    core_exceeds = len(json.dumps(payload, ensure_ascii=False).encode()) > limit
    aux_exceeds_with_large_before = (
        not core_exceeds
        and bool(before)
        and len(before.encode()) > 160_000
        and len(json.dumps(trial_full, ensure_ascii=False).encode()) > limit
    )
    if before and (core_exceeds or aux_exceeds_with_large_before):
        target_chunk = ''
        if target_entry is not None:
            with raw.open('rb') as tf:
                tf.seek(target_entry['start'])
                target_chunk = tf.read(target_entry['patch_bytes']).decode('utf-8', 'replace')
        tier1 = ((120, 120), (120, 80), (80, 50)) if aux_exceeds_with_large_before else ((120, 120), (120, 80), (80, 50), (60, 30), (40, 15), (25, 8))
        for hdr_n, rad_n in tier1:
            win_before = _window_large_before_text(before, target_chunk, header_lines=hdr_n, context_radius=rad_n)
            if win_before is None:
                continue
            payload['target_context']['before'] = win_before
            payload['target_context']['before_sha256'] = sha256(win_before.encode()).hexdigest()
            payload['target_context']['before_windowed'] = True
            chk_doc = dict(payload)
            if aux_exceeds_with_large_before:
                if ucf_filtered:
                    chk_doc['unmodified_caller_files'] = dict(ucf_filtered)
                if rbf_filtered:
                    chk_doc['related_before_files'] = dict(rbf_filtered)
            if len(json.dumps(chk_doc, ensure_ascii=False).encode()) <= limit:
                break
        if core_exceeds and len(json.dumps(payload, ensure_ascii=False).encode()) > limit:
            for hdr_n, rad_n in ((120, 120), (120, 60), (80, 30), (40, 10), (20, 4), (5, 1)):
                win_before = _window_large_before_text(
                    before, target_chunk, header_lines=hdr_n, context_radius=rad_n, elide_hunk_interior=True
                )
                if win_before is None:
                    continue
                payload['target_context']['before'] = win_before
                payload['target_context']['before_sha256'] = sha256(win_before.encode()).hexdigest()
                payload['target_context']['before_windowed'] = True
                if len(json.dumps(payload, ensure_ascii=False).encode()) <= limit:
                    break
        if core_exceeds and len(json.dumps(payload, ensure_ascii=False).encode()) > limit and payload['source_changes'].get('exact_operations'):
            payload['target_context']['before'] = ''
            payload['target_context']['before_sha256'] = sha256(b'').hexdigest()
            payload['target_context']['before_windowed'] = True
    if explicit_limit is None and len(source_paths) > 1 and len(json.dumps(payload, ensure_ascii=False).encode()) > limit:
        limit = COMPACT_MULTI_FILE_MAX_BYTES
    _attach_auxiliary_context_within_budget(payload, rbf_filtered, ucf_filtered, limit, defer_to_compact=False)
    text=serialize_review_payload(payload,limit)
    audit={'schema_version':schema,'payload_sha256':sha256(text.encode()).hexdigest(),'payload_bytes':len(text.encode()),'payload_characters':len(text),'raw_candidate':candidate_audit,'raw_test_artifacts':test_audit,'test_command_sha256':sha256(str(json.loads((output/'correctness.json').read_text()).get('command','')).encode()).hexdigest(),'target_reconstruction_verified':True,'target_after_sha256':after_stats['sha256'],'raw_artifacts_modified':False}
    _save(output/'review-evidence.json',payload);_save(output/'review-evidence-audit.json',audit)
    return payload,text,audit


def candidate_source_changed(payload):
    changes=payload['source_changes']
    return bool(changes['patch'].strip() or changes.get('exact_operations'))


def file_digest(path):
    digest = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _save(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def _git_unquote(value):
    value = value.strip()
    if not value.startswith('"'):
        return value
    if not value.endswith('"'):
        raise EvidenceError('Unterminated Git path')
    data = bytearray()
    i = 1
    escapes = {'n': 10, 't': 9, 'r': 13, 'b': 8, 'f': 12, 'v': 11, '\\': 92, '"': 34, 'a': 7}
    while i < len(value) - 1:
        ch = value[i]
        if ch != '\\':
            data.extend(ch.encode('utf-8')); i += 1; continue
        i += 1
        if i >= len(value) - 1:
            raise EvidenceError('Invalid Git path escape')
        if value[i] in '01234567':
            match = re.match(r'[0-7]{1,3}', value[i:])
            data.append(int(match.group(), 8)); i += len(match.group())
        else:
            if value[i] not in escapes:
                raise EvidenceError('Unknown Git path escape')
            data.append(escapes[value[i]]); i += 1
    return data.decode('utf-8', 'strict')


def _path(value, prefix=None):
    value = _git_unquote(value)
    if value == '/dev/null':
        return None
    if prefix and value.startswith(prefix):
        value = value[len(prefix):]
    p = PurePosixPath(value)
    if not value or p.is_absolute() or '..' in p.parts or '\x00' in value:
        raise EvidenceError('Unsafe repository-relative patch path')
    return value


def _header_paths(line):
    # Git does not always quote spaces. Prefer the identical-path split used by
    # --no-renames; explicit ---/+++ and rename headers below remain authoritative.
    raw = line[len('diff --git '):].rstrip('\r\n')
    possibilities = []
    for match in re.finditer(r' (?=b/|"b/)', raw):
        try:
            a, b = _path(raw[:match.start()], 'a/'), _path(raw[match.end():], 'b/')
            possibilities.append((a, b))
            if a == b:
                return a, b
        except (EvidenceError, UnicodeError):
            continue
    if len(possibilities) == 1:
        return possibilities[0]
    raise EvidenceError('Cannot parse Git diff header')


def patch_inventory(path):
    """Stream a Git patch, keeping offsets and small headers, not binary bodies."""
    entries, entry = [], None
    digest = sha256()
    with Path(path).open('rb') as stream:
        while True:
            offset = stream.tell()
            line = stream.readline()
            if not line:
                break
            digest.update(line)
            if line.startswith(b'diff --git '):
                if entry:
                    entry['end'] = offset; entries.append(entry)
                a, b = _header_paths(line.decode('utf-8', 'replace'))
                entry = {'old_path': a, 'new_path': b, 'start': offset, 'end': None,
                         'added': False, 'deleted': False, 'binary': False,
                         'mode': None, 'old_blob': None, 'new_blob': None, 'preview': b'', 'hunks': False}
            elif entry is None:
                if line.strip():
                    raise EvidenceError('Expected a complete Git-format patch')
                continue
            if len(entry['preview']) < 16384:
                entry['preview'] += line[:16384 - len(entry['preview'])]
            if line.startswith(b'GIT binary patch') or line.startswith(b'Binary files '):
                entry['binary'] = True
            if line.startswith(b'@@ '):
                entry['hunks'] = True
            if not entry['hunks']:
                text = line.decode('utf-8', 'replace').rstrip('\r\n')
                if text.startswith('new file mode '):
                    entry['added'] = True; entry['mode'] = text.split()[-1]
                elif text.startswith('deleted file mode '):
                    entry['deleted'] = True; entry['mode'] = text.split()[-1]
                elif text.startswith('index '):
                    parts = text.split()
                    if len(parts) >= 2 and '..' in parts[1]:
                        ob, nb = parts[1].split('..', 1)
                        entry['old_blob'] = ob or None
                        entry['new_blob'] = nb or None
                    if len(parts) == 3:
                        entry['mode'] = parts[-1]
                elif text.startswith('new mode '):
                    entry['mode'] = text.split()[-1]
                elif text.startswith('--- '):
                    entry['old_path'] = _path(text[4:].split('\t', 1)[0], 'a/')
                elif text.startswith('+++ '):
                    entry['new_path'] = _path(text[4:].split('\t', 1)[0], 'b/')
                elif text.startswith('rename from '):
                    entry['old_path'] = _path(text[12:])
                elif text.startswith('rename to '):
                    entry['new_path'] = _path(text[10:])
        if entry:
            entry['end'] = stream.tell(); entries.append(entry)
    for entry in entries:
        entry['added'] |= entry['old_path'] is None
        entry['deleted'] |= entry['new_path'] is None
        entry['path'] = entry['new_path'] or entry['old_path']
        entry['patch_bytes'] = entry['end'] - entry['start']
    return entries, digest.hexdigest()


def _compiled_kind(entry):
    """Recognize *new* compiled objects from actual bytes, not file extensions."""
    if not entry['added'] or not entry['binary']:
        return None
    lines = entry['preview'].splitlines()
    try:
        i = next(i for i, line in enumerate(lines) if line.startswith(b'literal ')) + 1
        decoder = zlib.decompressobj(); prefix = b''
        for line in lines[i:]:
            if not line:
                break
            n = line[0] - 64 if 65 <= line[0] <= 90 else line[0] - 70
            if not 1 <= n <= 52:
                break
            packed = base64.b85decode(line[1:])[:n]
            prefix += decoder.decompress(packed, max(1, 64 - len(prefix)))
            if len(prefix) >= 16:
                break
        if prefix.startswith(b'\x7fELF'):
            return 'compiled_elf'
        if prefix[:4] in (b'\xfe\xed\xfa\xce', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'):
            return 'compiled_mach_or_class'
        if prefix.startswith(b'MZ'):
            return 'compiled_pe'
        if prefix.startswith(b'!<arch>\n'):
            return 'compiled_archive'
        if prefix.startswith(b'\x00asm'):
            return 'compiled_wasm'
        if prefix.startswith(b'BSJB'):
            return 'compiled_portable_pdb'
        if prefix.startswith(b'Microsoft C/C++ MSF'):
            return 'compiled_pdb'
        if prefix.startswith((b'PK\x03\x04', b'PK\x05\x06')):
            epath = entry.get('path') or ''
            eparts_low = {seg.lower() for seg in PurePosixPath(epath).parts[:-1]}
            if (
                eparts_low & {'build', 'target', 'bin', 'obj', '.gradle', '.build', 'out', 'dist'}
                or epath.lower().endswith(('.jar', '.war', '.ear', '.aar', '.nupkg', '.whl'))
            ):
                return 'compiled_jar_or_archive'
    except (ValueError, StopIteration, zlib.error):
        pass
    return None


_MSBUILD_GENERATED_EXACT_NAMES = frozenset({
    'project.assets.json', 'project.nuget.cache', 'apphost', 'build.force',
})
_MSBUILD_GENERATED_SUFFIXES = (
    '.dll', '.exe', '.pdb', '.cache', '.deps.json', '.runtimeconfig.json', '.runtimeconfig.dev.json',
    '.assemblyinfo.cs', '.assemblyattributes.cs', '.globalusings.g.cs', '.targetframeworkattribute.cs',
    '.g.cs', '.g.i.cs', '.resources', '.pri', '.sourcelink.json', '.filelistabsolute.txt', '.up2date',
    '.generatedmsbuildeditorconfig.editorconfig',
)
_GRADLE_BUILD_SUBDIRS = frozenset({
    'libs', 'classes', 'tmp', 'generated', 'intermediates', 'outputs',
    'kotlin', 'resources', 'test-results', 'reports', 'publications', 'distributions',
})
_TARGET_BUILD_SUBDIRS = frozenset({
    'debug', 'release', 'classes', 'test-classes', 'generated-sources', 'generated-test-sources',
    'maven-status', 'maven-archiver', 'surefire-reports', 'failsafe-reports', 'streams',
    'bg-jobs', 'task-temp-directory', 'zinc',
})


def _generated_build_path_kind(entry):
    """Recognize untracked/added MSBuild, Gradle/Maven/SBT, and SwiftPM outputs at any module depth."""
    if not entry.get('added'):
        return None
    raw_p = entry.get('path')
    if not raw_p:
        return None
    p = PurePosixPath(raw_p)
    parts = p.parts
    dir_parts = parts[:-1]
    dir_parts_low = [seg.lower() for seg in dir_parts]
    fname_low = p.name.lower()
    if any(seg in {'bin', 'obj'} for seg in dir_parts_low):
        for idx, seg_low in enumerate(dir_parts_low):
            if seg_low in {'bin', 'obj'} and idx + 1 < len(dir_parts_low) and dir_parts_low[idx + 1] in {'debug', 'release'}:
                return 'generated_msbuild_output'
        if (
            fname_low in _MSBUILD_GENERATED_EXACT_NAMES
            or fname_low.endswith(_MSBUILD_GENERATED_SUFFIXES)
            or '.nuget.' in fname_low
        ):
            return 'generated_msbuild_output'
    for idx, seg in enumerate(dir_parts):
        if seg == 'build' and idx + 1 < len(dir_parts) and dir_parts[idx + 1] in _GRADLE_BUILD_SUBDIRS:
            return 'generated_gradle_output'
        if seg == 'target':
            if idx + 1 < len(dir_parts) and (
                dir_parts[idx + 1] in _TARGET_BUILD_SUBDIRS
                or dir_parts[idx + 1].startswith(('scala-', 'rustc'))
            ):
                return 'generated_target_output'
            if fname_low.endswith(('.jar', '.war', '.ear', '.class')) or ('zinc' in dir_parts[idx + 1:] and fname_low.endswith('.zip')):
                return 'generated_target_output'
    return None


def _build_roots(entries):
    roots = set()
    for e in entries:
        if not e['added']:
            continue
        path = PurePosixPath(e['path'])
        parts = path.parts
        for idx, part in enumerate(parts[:-1]):
            if part in _GENERATED_CACHE_DIRS or part.endswith('.egg-info'):
                roots.add('/'.join(parts[:idx + 1]))
                break
            if part == 'target' and idx + 1 < len(parts) - 1 and (
                parts[idx + 1] in _TARGET_BUILD_SUBDIRS or parts[idx + 1].startswith(('scala-', 'rustc'))
            ):
                roots.add('/'.join(parts[:idx + 1]))
                break
            if part == 'build' and idx + 1 < len(parts) - 1 and parts[idx + 1] in _GRADLE_BUILD_SUBDIRS:
                roots.add('/'.join(parts[:idx + 1]))
                break
            if part.lower() in {'bin', 'obj'} and idx + 1 < len(parts) - 1 and parts[idx + 1].lower() in {'debug', 'release'}:
                roots.add('/'.join(parts[:idx + 1]))
                break
        if not e['binary']:
            text = e['preview'].decode('utf-8', 'replace')
            cmake = ((path.name == 'CMakeCache.txt' and 'This is the CMakeCache file' in text)
                     or (path.name in {'Makefile', 'build.ninja'} and 'CMAKE generated file' in text)
                     or (path.name == 'cmake_install.cmake' and 'Install script for directory:' in text))
            if cmake and str(path.parent) != '.':
                roots.add(str(path.parent))
    return sorted(roots)


_FENCED_BASH_ACTION_RE = re.compile(r'```(?:mswea_bash_command|bash|sh)\s*\n(.*?)\n```', re.DOTALL)
_OBS_RETURNCODE_ZERO_RE = re.compile(r'<returncode>\s*0\s*</returncode>')


def _observation_succeeded(obs_msg):
    if not isinstance(obs_msg, dict):
        return False
    extra = obs_msg.get('extra')
    if isinstance(extra, dict):
        if extra.get('interrupt_type'):
            return False
        if type(extra.get('returncode')) is int:
            return extra['returncode'] == 0
    for field in ('content', 'output'):
        val = obs_msg.get(field)
        if isinstance(val, str) and val:
            if _OBS_RETURNCODE_ZERO_RE.search(val):
                return True
            try:
                parsed = json.loads(val)
                if isinstance(parsed, dict) and type(parsed.get('returncode')) is int:
                    return parsed['returncode'] == 0
            except (ValueError, TypeError):
                pass
    return False


def recorded_build_roots(output):
    """Build-system output directories from completed, successful tool executions.

    A path mentioned by an assistant is not proof. The matching tool result must
    exist and report exit code zero. Tracked changes are never excluded by this.
    """
    path = Path(output) / 'trajectory.json'
    if not path.exists():
        return [], []
    trajectory = json.loads(path.read_text())
    messages = trajectory.get('messages', [])
    completed = {}
    for message in messages:
        if not isinstance(message, dict):
            continue
        if message.get('role') == 'tool' and message.get('tool_call_id'):
            if _observation_succeeded(message):
                completed[message['tool_call_id']] = True
        elif message.get('type') == 'function_call_output' and message.get('call_id'):
            if _observation_succeeded(message):
                completed[message['call_id']] = True
    verified_commands = []
    for msg_idx, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        if message.get('role') == 'assistant':
            tcalls = message.get('tool_calls') or []
            if tcalls:
                for call in tcalls:
                    cid = call.get('id')
                    if cid not in completed:
                        continue
                    try:
                        cmd_str = json.loads(call.get('function', {}).get('arguments', '{}')).get('command', '')
                    except (ValueError, TypeError):
                        continue
                    if isinstance(cmd_str, str) and cmd_str.strip():
                        verified_commands.append((cid, cmd_str))
            else:
                # LitellmTextbasedModel: bash command in fenced block / extra.actions, followed by user observation
                nxt = messages[msg_idx + 1] if msg_idx + 1 < len(messages) else None
                if isinstance(nxt, dict) and nxt.get('role') == 'user' and _observation_succeeded(nxt):
                    extra_actions = (message.get('extra') or {}).get('actions') if isinstance(message.get('extra'), dict) else None
                    if isinstance(extra_actions, list) and extra_actions:
                        for a_idx, act in enumerate(extra_actions):
                            if isinstance(act, dict) and isinstance(act.get('command'), str) and act['command'].strip():
                                verified_commands.append((f'text_action_{msg_idx}_{a_idx}', act['command']))
                    elif isinstance(message.get('content'), str):
                        for a_idx, m_cmd in enumerate(_FENCED_BASH_ACTION_RE.finditer(message['content'])):
                            cmd_str = m_cmd.group(1).strip()
                            if cmd_str:
                                verified_commands.append((f'text_action_{msg_idx}_{a_idx}', cmd_str))
        elif message.get('object') == 'response' and isinstance(message.get('output'), list):
            for item in message['output']:
                if not isinstance(item, dict) or item.get('type') != 'function_call':
                    continue
                cid = item.get('call_id') or item.get('id')
                if cid not in completed:
                    continue
                try:
                    cmd_str = json.loads(item.get('arguments', '{}')).get('command', '')
                except (ValueError, TypeError):
                    continue
                if isinstance(cmd_str, str) and cmd_str.strip():
                    verified_commands.append((cid, cmd_str))
        elif message.get('type') == 'function_call':
            cid = message.get('call_id') or message.get('id')
            if cid in completed:
                try:
                    cmd_str = json.loads(message.get('arguments', '{}')).get('command', '')
                except (ValueError, TypeError):
                    cmd_str = ''
                if isinstance(cmd_str, str) and cmd_str.strip():
                    verified_commands.append((cid, cmd_str))

    roots, proofs = set(), []
    for call_id, command in verified_commands:
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|()')
            lexer.whitespace_split = True
            tokens = list(lexer)
        except (ValueError, TypeError):
            continue
        cwd, cwd_stack, segment, segments = '/workspace', [], [], []
        for token in tokens + [';']:
            if token in {';', '&&', '||', '|', '(', ')'}:
                if segment:
                    segments.append((segment, token))
                elif token in {'(', ')'}:
                    segments.append(([], token))
                segment = []
            else:
                segment.append(token)
        for args, delim in segments:
            if args:
                if args[0] == 'cd' and len(args) >= 2:
                    cd_target = next((a for a in args[1:] if not a.startswith('-')), None)
                    if cd_target:
                        cwd = posixpath.normpath(posixpath.join(cwd, cd_target))
                else:
                    while args and '=' in args[0] and not args[0].startswith('-'):
                        args = args[1:]
                    if args:
                        tool = PurePosixPath(args[0]).name
                        directories = []
                        producer = None
                        if tool == 'cmake':
                            producer = 'cmake'
                            for index, value in enumerate(args):
                                if value in {'-B', '--build'} and index + 1 < len(args):
                                    directories.append(args[index + 1])
                                elif value.startswith('-B') and len(value) > 2:
                                    directories.append(value[2:])
                        elif tool == 'cargo':
                            producer = 'cargo'
                            t_dir = 'target'
                            base_c = cwd
                            for index, value in enumerate(args):
                                if value == '--target-dir' and index + 1 < len(args):
                                    t_dir = args[index + 1]
                                elif value.startswith('--target-dir='):
                                    t_dir = value.split('=', 1)[1]
                                elif value == '--manifest-path' and index + 1 < len(args):
                                    base_c = posixpath.dirname(posixpath.normpath(posixpath.join(cwd, args[index + 1])))
                                elif value.startswith('--manifest-path='):
                                    base_c = posixpath.dirname(posixpath.normpath(posixpath.join(cwd, value.split('=', 1)[1])))
                            directories.append(posixpath.normpath(posixpath.join(base_c, t_dir)))
                        elif tool in {'mvn', 'mvnw'}:
                            producer = 'maven'
                            base_c = cwd
                            for index, value in enumerate(args):
                                if value in {'-f', '--file'} and index + 1 < len(args):
                                    f_p = posixpath.normpath(posixpath.join(cwd, args[index + 1]))
                                    base_c = posixpath.dirname(f_p) if f_p.endswith('.xml') else f_p
                            directories.append(posixpath.normpath(posixpath.join(base_c, 'target')))
                        elif tool in {'gradle', 'gradlew'}:
                            producer = 'gradle'
                            base_c = cwd
                            for index, value in enumerate(args):
                                if value in {'-p', '--project-dir'} and index + 1 < len(args):
                                    base_c = posixpath.normpath(posixpath.join(cwd, args[index + 1]))
                                elif value.startswith('--project-dir='):
                                    base_c = posixpath.normpath(posixpath.join(cwd, value.split('=', 1)[1]))
                            directories.append(posixpath.normpath(posixpath.join(base_c, 'build')))
                        elif tool == 'sbt':
                            producer = 'sbt'
                            directories.append('target')
                        elif tool == 'dotnet':
                            producer = 'dotnet'
                            directories.extend(['bin', 'obj'])
                            for index, value in enumerate(args):
                                if value in {'-o', '--output'} and index + 1 < len(args):
                                    directories.append(args[index + 1])
                                elif value.startswith('--output='):
                                    directories.append(value.split('=', 1)[1])
                        elif tool == 'swift':
                            producer = 'swift'
                            directories.append('.build')
                        for directory in directories:
                            absolute = posixpath.normpath(posixpath.join(cwd, directory))
                            if absolute.startswith('/workspace/'):
                                relative = absolute[len('/workspace/'):]
                                if relative and relative != '.':
                                    roots.add(relative)
                                    proofs.append({'root': relative, 'producer': producer or tool, 'tool_call_id': call_id,
                                                   'command_sha256': sha256(command.encode()).hexdigest(), 'returncode': 0})
            if delim == '(':
                cwd_stack.append(cwd)
            elif delim == ')' and cwd_stack:
                cwd = cwd_stack.pop()
    return sorted(roots), proofs


def _matches(path, patterns):
    for p in patterns:
        if p.endswith('/**'):
            prefix = p[:-3].rstrip('/')
            if not prefix or path.startswith(prefix + '/'):
                return True
        if any(fnmatch(path, cand) for cand in _expand_glob_variants(p)):
            return True
    return False


def is_test_dir_part(part):
    low = (part or '').lower()
    return low in _TEST_DIRS or low.endswith(('.tests', '.test', '.unittests', '.integrationtests', '_tests'))


def is_path_in_test_dir(path, rev_parts=()):
    p_obj = PurePosixPath(path or '')
    parts = p_obj.parts
    if len(parts) <= 1:
        return False
    norm_path = '/' + '/'.join(parts)
    in_maven_main = '/src/main/' in norm_path
    is_non_test_py = (
        p_obj.suffix == '.py'
        and not is_colocated_test_file(path)
        and len(parts) >= 3
        and parts[0].lower() not in ('spec', 'specs', 'test', 'tests', '__tests__')
    )
    for seg in parts[:-1]:
        if seg in rev_parts:
            continue
        if not is_test_dir_part(seg):
            continue
        if seg.lower() in ('spec', 'specs') and (in_maven_main or is_non_test_py):
            continue
        return True
    return False


_ANSI_STRIP_RE = re.compile(r'\x1b(?:\[[0-9;?]*[A-Za-z]|\([A-Za-z])')
# Unconditional zero-test banners (strictly horizontal whitespace [ \t]+, never crossing newlines).
_ZERO_TESTS_BANNER_RE = re.compile(
    r'(?:'
    r'\bcollected[ \t]+0[ \t]+items\b'
    r'|\bno[ \t]+tests[ \t]+ran\b'
    r'|\bNo[ \t]+tests[ \t]+found\b'
    r'|\bNo[ \t]+tests[ \t]+were[ \t]+found\b'
    r'|\bNo[ \t]+test[ \t]+is[ \t]+available[ \t]+in\b'
    r'|\bNo[ \t]+tests?[ \t]+executed\b'
    r'|\bRan[ \t]+0[ \t]+tests\b'
    r'|\bRan[ \t]+0[ \t]+of[ \t]+\d+[ \t]+Specs\b'
    r'|\b0[ \t]+tests[ \t]+from[ \t]+0[ \t]+test[ \t]+(?:suites?|cases?)[ \t]+ran\b'
    r'|(?:^|[ \t])0[ \t]+tests?[ \t]+run\b'
    r'|\bTotal[ \t]+tests:[ \t]*0\b'
    r'|\bTotal[ \t]+number[ \t]+of[ \t]+tests[ \t]+run:[ \t]*0\b'
    r'|\b0[ \t]+tests[ \t]+completed\b'
    r'|\b0[ \t]+examples?,[ \t]*0[ \t]+failures?\b'
    r'|\b([1-9]\d*)[ \t]+examples?,[ \t]*0[ \t]+failures?,[ \t]*\1[ \t]+pending\b'
    r'|\b0[ \t]+specs?,[ \t]*0[ \t]+failures?\b'
    r'|\bTests?:[ \t]+0[ \t]+passed,[ \t]*0[ \t]+total\b'
    r'|\bTest[ \t]+Suites:[ \t]+0[ \t]+passed,[ \t]*0[ \t]+total\b'
    r'|\b0[ \t]+passed,[ \t]*0[ \t]+failed\b'
    r'|\b0[ \t]+tests?[ \t]+executed\b'
    r'|\bno[ \t]+test[ \t]+files[ \t]+found\b'
    r'|\b0[ \t]+passing\b'
    r'|\bTests?:[ \t]+\d+[ \t]+skipped,[ \t]+\d+[ \t]+total\b'
    r'|\bOK[ \t]*\(0[ \t]+tests?,[ \t]*0[ \t]+assertions?\)'
    r'|\bExecuted[ \t]+0[ \t]+tests?\b'
    r')',
    re.I | re.M,
)
# Per-target zero-test notices that legitimately appear alongside non-zero suites of the SAME runner
# (e.g. Cargo `Doc-tests` printing `running 0 tests` after `12 passed`, or `go test ./...` skipping a package without tests).
_CARGO_ZERO_RE = re.compile(
    r'(?:\brunning[ \t]+0[ \t]+tests?\b|\btest[ \t]+result:[ \t]+ok\.[ \t]+0[ \t]+passed;[ \t]+0[ \t]+failed\b)',
    re.I,
)
_CARGO_NONZERO_RE = re.compile(r'\btest[ \t]+result:[ \t]+ok\.[ \t]+[1-9]\d*[ \t]+passed;', re.I)
_GO_NO_TEST_FILES_RE = re.compile(r'\[no[ \t]+test[ \t]+files\]', re.I)
_GO_NO_TESTS_TO_RUN_RE = re.compile(r'\btesting:[ \t]+warning:[ \t]+no[ \t]+tests[ \t]+to[ \t]+run\b', re.I)
_GO_NONZERO_RE = re.compile(r'(?:^(?:ok[ \t]+\S+|---[ \t]+PASS:[ \t]+\S+)|"Action"\s*:\s*"pass"[^\n}]*"Test"\s*:\s*"[^"]+")', re.M)
_GO_TEST_PASS_RE = re.compile(r'(?:---[ \t]+PASS:[ \t]+\S+|"Action"\s*:\s*"pass"[^\n}]*"Test"\s*:\s*"[^"]+")')
_MAVEN_ZERO_RE = re.compile(r'(?:\bTests?[ \t]+run:[ \t]*0\b|\[INFO\][ \t]+Tests[ \t]+are[ \t]+skipped\.)', re.I)
_MAVEN_NONZERO_RE = re.compile(r'\bTests?[ \t]+run:[ \t]*[1-9]\d*,[ \t]*Failures:[ \t]*0,[ \t]*Errors:[ \t]*0\b', re.I)


def detect_zero_tests_banner(stdout_text, stderr_text=''):
    combined = _ANSI_STRIP_RE.sub('', (stdout_text or '') + '\n' + (stderr_text or ''))
    if not combined.strip():
        return 'empty_test_output'
    m = _ZERO_TESTS_BANNER_RE.search(combined)
    if m:
        return m.group(0)
    mc = _CARGO_ZERO_RE.search(combined)
    if mc and not _CARGO_NONZERO_RE.search(combined):
        return mc.group(0)
    mg = _GO_NO_TEST_FILES_RE.search(combined)
    if mg and not _GO_NONZERO_RE.search(combined):
        return mg.group(0)
    mg2 = _GO_NO_TESTS_TO_RUN_RE.search(combined)
    if mg2 and not _GO_TEST_PASS_RE.search(combined):
        return mg2.group(0)
    mm = _MAVEN_ZERO_RE.search(combined)
    if mm and not _MAVEN_NONZERO_RE.search(combined):
        return mm.group(0)
    # Pytest all-skipped / all-xfailed / all-deselected summary (both verbose `=== ... ===` and `-q` quiet mode) with zero `passed`
    mp = re.search(
        r'(?:^=+[^\n=]*\b(?:skipped|xfailed|deselected)\b[^\n=]*=+$|^[ \t]*(?:[1-9]\d*[ \t]+(?:skipped|xfailed|deselected)(?:,[ \t]*)?)+[ \t]+in[ \t]+\d+(?:\.\d+)?s\b)',
        combined,
        re.I | re.M,
    )
    if mp and not re.search(r'\b[1-9]\d*[ \t]+passed\b', combined, re.I):
        return mp.group(0).strip()
    # Python unittest all-skipped (`Ran N tests ... OK (skipped=N)`)
    m_ut_ran = re.search(r'\bRan[ \t]+([1-9]\d*)[ \t]+tests?[ \t]+in\b', combined)
    m_ut_skip = re.search(r'\bOK[ \t]*\([^\n)]*\bskipped=([1-9]\d*)', combined)
    if m_ut_ran and m_ut_skip and int(m_ut_ran.group(1)) == int(m_ut_skip.group(1)):
        return m_ut_skip.group(0).strip()
    # dotnet VSTest all-skipped (`Total tests: N ... Skipped: N` with zero `Passed:`)
    m_dn_tot = re.search(r'\bTotal[ \t]+tests:[ \t]*([1-9]\d*)\b', combined)
    m_dn_skp = re.search(r'\bSkipped:[ \t]*([1-9]\d*)\b', combined)
    if m_dn_tot and m_dn_skp and int(m_dn_tot.group(1)) == int(m_dn_skp.group(1)) and not re.search(r'\bPassed:[ \t]*[1-9]\d*\b', combined):
        return f'Total tests: {m_dn_tot.group(1)}, Skipped: {m_dn_skp.group(1)}'
    # Microsoft.Testing.Platform (.NET 8+/10+) zero succeeded (`total: N ... succeeded: 0`)
    m_mtp_tot = re.search(r'^\s*total:[ \t]*([1-9]\d*)\b', combined, re.M)
    m_mtp_ok = re.search(r'^\s*succeeded:[ \t]*0\b', combined, re.M)
    if m_mtp_tot and m_mtp_ok and not re.search(r'^\s*succeeded:[ \t]*[1-9]\d*\b', combined, re.M):
        return f'total: {m_mtp_tot.group(1)}, succeeded: 0'
    # PHPUnit all-skipped / incomplete / risky with zero assertions
    m_php = re.search(r'\bTests:[ \t]*[1-9]\d*,[ \t]*Assertions:[ \t]*0\b[^\n]*\b(?:Skipped|Incomplete|Risky):[ \t]*[1-9]\d*', combined, re.I)
    if m_php:
        return m_php.group(0).strip()
    # Gradle test task SKIPPED/NO-SOURCE/UP-TO-DATE with no actual test execution from Gradle or another runner
    mg_skip = re.search(r'^>[ \t]+Task[ \t]+(?:\S*:)?(?:test|unitTest|integrationTest|testDebugUnitTest)[ \t]+(?:SKIPPED|NO-SOURCE|UP-TO-DATE)\b', combined, re.I | re.M)
    if mg_skip and not re.search(
        r'\b[1-9]\d*[ \t]+tests?[ \t]+completed\b|\bTotal[ \t]+tests:[ \t]*[1-9]\d*|\bPassed:[ \t]*[1-9]\d*|\bPASSED\b',
        combined,
    ):
        return mg_skip.group(0).strip()
    return None


def _is_official_v4_mode(settings=None, record=None):
    for d in (settings, record):
        if isinstance(d, dict) and (
            d.get('oracle_mode') == 'official/v4'
            or d.get('score_version') == 'reviewbench-official/v4'
            or d.get('base_score_version') == 'reviewbench-official/v4'
        ):
            return True
    return False


def _is_pragmatic_v4_mode(settings=None, record=None):
    # Authoritative mode comes from task settings whenever settings is provided;
    # correctness.json alone can never downgrade a frozen-P2P task into pragmatic mode.
    if isinstance(settings, dict):
        return settings.get('v4_verification_mode') == 'pragmatic_exit_code'
    if isinstance(record, dict):
        return record.get('v4_verification_mode') == 'pragmatic_exit_code'
    return False


def _p2p_parser_module():
    import importlib.util as _ilu
    src = Path(__file__).with_name('p2p_case_parser.py')
    spec = _ilu.spec_from_file_location('reviewbench_p2p_case_parser', src)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _effective_sync_test_globs(settings, task_id=None):
    if _is_official_v4_mode(settings):
        return list(dict.fromkeys((settings or {}).get('allow_test_callsite_sync_files') or []))
    tid = task_id or (settings or {}).get('task_id')
    task_ovr = _task_scope_overrides().get(tid) or {}
    return list(dict.fromkeys([
        *((settings or {}).get('allow_test_callsite_sync_files') or []),
        *(task_ovr.get('allow_test_callsite_sync_files') or []),
    ]))


def _effective_excl_test_globs(settings, task_id=None):
    if _is_official_v4_mode(settings):
        return list(dict.fromkeys((settings or {}).get('exclude_test_files') or []))
    tid = task_id or (settings or {}).get('task_id')
    task_ovr = _task_scope_overrides().get(tid) or {}
    return list(dict.fromkeys([
        *((settings or {}).get('exclude_test_files') or []),
        *(task_ovr.get('exclude_test_files') or []),
    ]))


_SYNC_FORBIDDEN_DATA_EXTS = frozenset({
    '.snap', '.snapshot', '.json', '.yaml', '.yml', '.toml', '.xml',
    '.csv', '.tsv', '.txt', '.md', '.rst', '.ini', '.cfg', '.lock',
    '.sql', '.html', '.svg', '.png', '.jpg', '.bin', '.dat', '.pem', '.crt',
})
_SYNC_FORBIDDEN_FIXTURE_DIRS = frozenset({
    'testdata', 'fixtures', 'fixture', '__snapshots__', 'snapshots', 'golden', 'goldens',
})


def validate_callsite_sync_paths(sync_paths, settings, reviewed_path=''):
    """Validate Official v4 `allow_test_callsite_sync_files` whitelist strictly.

    Every entry must be an explicit repo-relative test code file path (no wildcards, no traversal,
    never a lockfile/CI/test-runner-config/fixture/snapshot, never `reviewed_path`, and must be
    recognized as a test file under `is_colocated_test_file`, `is_path_in_test_dir`, or `test_files`).
    Returns `(ok, reason)`.
    """
    if not isinstance(sync_paths, list) or not sync_paths:
        return False, 'allow_test_callsite_sync_files must be a non-empty list of explicit test paths'
    rev = str(reviewed_path or (settings or {}).get('reviewed_path') or '')
    rev_parts = set(PurePosixPath(rev).parts[:-1]) if rev else set()
    raw_test_globs = [
        p for p in ((settings or {}).get('test_files') or [])
        if isinstance(p, str) and p not in _BOGUS_WILDCARD_TEST_PATTERNS
    ]
    seen = set()
    for p in sync_paths:
        if not isinstance(p, str) or not p.strip() or p != p.strip():
            return False, f'invalid_sync_path:{p!r}'
        if p.startswith('/') or '\\' in p or '*' in p or '?' in p or '[' in p:
            return False, f'wildcard_or_abs_sync_path:{p}'
        po = PurePosixPath(p)
        if '..' in po.parts or '.' in po.parts:
            return False, f'traversal_sync_path:{p}'
        if p in seen:
            return False, f'duplicate_sync_path:{p}'
        seen.add(p)
        if rev and p == rev:
            return False, f'sync_path_equals_reviewed_path:{p}'
        if po.name in _LOCK_AND_CI_FILES:
            return False, f'sync_path_is_lock_or_ci:{p}'
        if any(seg in _NON_PRODUCTION_DIRS and seg not in rev_parts for seg in po.parts[:-1]):
            return False, f'sync_path_in_non_prod_dir:{p}'
        if is_test_runner_config_file(p):
            return False, f'sync_path_is_test_runner_config:{p}'
        if po.suffix.lower() in _SYNC_FORBIDDEN_DATA_EXTS or any(seg.lower() in _SYNC_FORBIDDEN_FIXTURE_DIRS for seg in po.parts[:-1]):
            return False, f'sync_path_is_fixture_or_data:{p}'
        is_test = bool(
            is_colocated_test_file(p)
            or is_path_in_test_dir(p, rev_parts)
            or (raw_test_globs and _matches(p, raw_test_globs))
        )
        if not is_test:
            return False, f'sync_path_not_test_file:{p}'
    return True, 'ok'




def is_v4_dynamic_callsite_sync_enabled(settings):
    """True when Official v4 permits zero-leakage dynamic call-site sync in existing unit test files
    (Prompt never discloses human-PR test filenames; Grader permits mechanical sync in actual existing
    unit test files while strictly blocking assertion-less helpers/mocks/conftest/fixtures/new tests).
    Human GT verification passes `_strict_sync_whitelist_only=True` to keep GT checks pinned to Step 2's list.
    """
    if not _is_official_v4_mode(settings):
        return False
    if (settings or {}).get('_strict_sync_whitelist_only'):
        return False
    return bool(
        (settings or {}).get('v4_tier') == 'callsite_sync_p2p'
        or (settings or {}).get('allow_test_callsite_sync_files')
    )


def is_dynamic_callsite_sync_test_path(path, settings, reviewed_path=''):
    """True if `path` is a valid existing unit-test source file eligible for dynamic call-site sync
    under Official v4 (strictly rejects lockfiles, CI, runner configs, fixtures, snapshots, data,
    non-tests, AND assertion-less test helper/mock/conftest files unless explicitly whitelisted)."""
    if not path or not is_v4_dynamic_callsite_sync_enabled(settings):
        return False
    ok, _ = validate_callsite_sync_paths([path], settings, reviewed_path=reviewed_path)
    if not ok:
        return False
    sync_globs = _effective_sync_test_globs(settings)
    if sync_globs and _matches(path, sync_globs):
        return True
    # Dynamic mode admits ONLY real unit test files (test_*.py, *_test.go, *Test.java, *Tests.cs, *.spec.ts, etc.),
    # never arbitrary test helpers/mocks/fakes/base classes/conftest.py!
    return bool(is_colocated_test_file(path) and PurePosixPath(path).name.lower() != 'conftest.py')


def _allowed(path, settings):
    tid = (settings or {}).get('task_id')
    allowed_globs = effective_allowed_files(settings, tid)
    test_globs = effective_test_files(settings, tid)
    excl_tests = _effective_excl_test_globs(settings, tid)
    sync_tests = _effective_sync_test_globs(settings, tid)
    v4_mode = _is_official_v4_mode(settings)
    rev_path = (settings or {}).get('reviewed_path')
    is_excl_only = bool(excl_tests) and _matches(path, excl_tests)
    is_sync_match = (
        is_dynamic_callsite_sync_test_path(path, settings, reviewed_path=rev_path)
        if is_v4_dynamic_callsite_sync_enabled(settings)
        else (bool(sync_tests) and _matches(path, sync_tests))
    )
    is_excl = is_excl_only or is_sync_match
    p_obj = PurePosixPath(path)
    rev_parts = set(PurePosixPath(rev_path).parts[:-1]) if rev_path else set()
    # In Official v4, allow_test_callsite_sync_files NEVER bypasses lockfile, CI, non-prod dir, or test-runner config protection!
    lock_or_ci_exempt = is_excl_only if v4_mode else is_excl
    if path != rev_path and not lock_or_ci_exempt and (
        p_obj.name in _LOCK_AND_CI_FILES
        or any(seg in _NON_PRODUCTION_DIRS and seg not in rev_parts for seg in p_obj.parts[:-1])
    ):
        return False
    in_test_dir = is_path_in_test_dir(path, rev_parts) and not is_excl
    # Unconditionally block co-located test files (unless explicitly exempted or reviewed_path itself)
    colocated_test = is_colocated_test_file(path) and not is_excl and path != rev_path
    test_cfg = v4_mode and is_test_runner_config_file(path) and not is_excl_only and path != rev_path
    return (_matches(path, allowed_globs)
            and (not _matches(path, test_globs) or is_excl)
            and not in_test_dir
            and not colocated_test
            and not test_cfg)


def is_production_caller_candidate(path, settings):
    """True for repository production files eligible for unmodified caller scanning (never restricted to subdirectory allowed_files)."""
    if not path:
        return False
    tid = (settings or {}).get('task_id')
    test_globs = effective_test_files(settings, tid)
    excl_tests = _effective_excl_test_globs(settings, tid)
    sync_tests = _effective_sync_test_globs(settings, tid)
    if sync_tests and _matches(path, sync_tests):
        return False
    is_excl = bool(excl_tests) and _matches(path, excl_tests)
    rev_path = (settings or {}).get('reviewed_path')
    p_obj = PurePosixPath(path)
    rev_parts = set(PurePosixPath(rev_path).parts[:-1]) if rev_path else set()
    if path != rev_path and (
        p_obj.name in _LOCK_AND_CI_FILES
        or any((seg in _NON_PRODUCTION_DIRS or seg in _GENERATED_CACHE_DIRS) and seg not in rev_parts for seg in p_obj.parts[:-1])
    ):
        return False
    in_test_dir = is_path_in_test_dir(path, rev_parts) and not is_excl
    colocated_test = is_colocated_test_file(path) and not is_excl and path != rev_path
    return ((not _matches(path, test_globs) or is_excl)
            and not in_test_dir
            and not colocated_test)


_RUST_CFG_OPEN_RE = re.compile(r'#\s*(!?)\s*\[\s*cfg\s*\(')
_RUST_TEST_FN_RE = re.compile(r'#\s*\[\s*(?:[\w:]+::)?(?:test|rstest|test_case|proptest|quickcheck)\b')
_RUST_IGNORE_ATTR_RE = re.compile(r'#\s*\[\s*ignore\b')
_RUST_ASSERT_RE = re.compile(
    r'\b(?:assert|assert_eq|assert_ne|debug_assert|debug_assert_eq|debug_assert_ne|prop_assert|prop_assert_eq|prop_assert_ne|assert_matches)\s*!'
)
_RUST_TRIVIAL_ASSERT_RE = re.compile(
    r'\b(?:assert|debug_assert)\s*!\s*\(\s*(?:true|\d+\s*(?:<|<=|>|>=|==|!=)\s*\d+)\s*\)'
    r'|\b(?:assert_eq|debug_assert_eq)\s*!\s*\(\s*([^,()\n]+?)\s*,\s*\1\s*\)'
    r'|\b(?:assert_ne|debug_assert_ne)\s*!\s*\(\s*\d+\s*,\s*\d+\s*\)'
)
_RUST_REAL_LOOP_HEAD_RE = re.compile(r'\b(?:for\s+[^;{}]+\bin\b\s*[^;{}]*\{|while\s+[^;{}]+\{)')
_RUST_ITER_FOR_EACH_RE = re.compile(r'\.(?:for_each|try_for_each)\s*\(')
_RUST_SHORTCIRCUIT_TEST_RE = re.compile(
    r'\bif\s+false\s*\{|#\s*\[\s*(?:[\w:]+::)?(?:test|rstest|test_case|proptest|quickcheck)\b[^\]]*\]\s*(?:async\s+)?fn\s+\w+\s*\([^)]*\)\s*(?:->\s*[^{]+)?\{\s*return\b'
)
_RUST_PROD_SYM_DEF_RE = re.compile(
    r'(?m)^[\t ]*(?:pub(?:\([^)\n]*\))?[\t ]+)?(?:struct|enum|trait)\s+([A-Za-z_]\w*)\b'
    r'|^[\t ]*pub(?:\([^)\n]*\))?[\t ]+type\s+([A-Za-z_]\w*)\b'
)
_RUST_GENERIC_STD_METHODS = frozenset({
    'new', 'default', 'from', 'into', 'try_from', 'try_into', 'fmt', 'clone', 'drop',
    'deref', 'deref_mut', 'eq', 'ne', 'cmp', 'partial_cmp', 'hash', 'as_ref', 'as_mut',
    'index', 'index_mut', 'next', 'len', 'is_empty', 'build', 'run',
})
_DIFF_HUNK_HDR_RE = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def _strip_rust_comments_and_strings(src):
    """Strip `//`, nested `/*...*/`, string literals, and raw strings so lexer tokens cannot spoof braces/asserts."""
    out = []
    i, n = 0, len(src)
    while i < n:
        ch = src[i]
        # Line comment
        if ch == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
            continue
        # Nested block comment
        if ch == '/' and i + 1 < n and src[i + 1] == '*':
            depth = 1
            i += 2
            while i < n and depth > 0:
                if src[i] == '/' and i + 1 < n and src[i + 1] == '*':
                    depth += 1; i += 2
                elif src[i] == '*' and i + 1 < n and src[i + 1] == '/':
                    depth -= 1; i += 2
                else:
                    if src[i] == '\n':
                        out.append('\n')
                    i += 1
            out.append(' ')
            continue
        # Raw string r#"..."#
        if ch == 'r' and i + 1 < n and src[i + 1] in {'#', '"'}:
            j = i + 1
            hashes = 0
            while j < n and src[j] == '#':
                hashes += 1; j += 1
            if j < n and src[j] == '"':
                j += 1
                closer = '"' + ('#' * hashes)
                end_pos = src.find(closer, j)
                if end_pos != -1:
                    out.append('""')
                    i = end_pos + len(closer)
                    continue
        # Normal string "..."
        if ch == '"':
            i += 1
            while i < n:
                if src[i] == '\\':
                    i += 2; continue
                if src[i] == '"':
                    i += 1; break
                if src[i] == '\n':
                    out.append('\n')
                i += 1
            out.append('""')
            continue
        # Char literal '{' or '\x' (avoid confusing with Rust lifetime 'a)
        if ch == "'" and i + 2 < n:
            if src[i + 1] == '\\' and i + 3 < n and src[i + 3] == "'":
                out.append("'c'"); i += 4; continue
            if src[i + 2] == "'" and src[i + 1] != "'":
                out.append("'c'"); i += 3; continue
        out.append(ch)
        i += 1
    return ''.join(out)


def _split_top_level_commas(expr):
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(expr):
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth = max(0, depth - 1)
        elif ch == ',' and depth == 0:
            seg = expr[start:i].strip()
            if seg:
                parts.append(seg)
            start = i + 1
    tail = expr[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _classify_rust_cfg_expr(expr):
    """Classify a stripped `cfg(...)` predicate into `'always_test'`, `'maybe_test'`, `'not_test'`, or `'other'`."""
    s = expr.strip()
    if not s:
        return 'other'
    if s == 'test':
        return 'always_test'
    m = re.match(r'^(all|any|not)\s*\((.*)\)$', s, re.DOTALL)
    if m:
        op, inner = m.group(1), m.group(2)
        depth = 0
        matched_end = False
        for ch in inner:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth < 0:
                    break
        else:
            matched_end = (depth == 0)
        if matched_end:
            args = [_classify_rust_cfg_expr(a) for a in _split_top_level_commas(inner)]
            if op == 'not':
                return 'not_test' if any(a in ('always_test', 'maybe_test') for a in args) else 'other'
            if op == 'all':
                if 'not_test' in args:
                    return 'not_test'
                if 'always_test' in args:
                    return 'always_test'
                if 'maybe_test' in args:
                    return 'maybe_test'
                return 'other'
            if op == 'any':
                if args and all(a == 'always_test' for a in args):
                    return 'always_test'
                if any(a in ('always_test', 'maybe_test') for a in args):
                    return 'maybe_test'
                return 'other'
    return 'other'


def _iter_rust_cfg_test_attrs(clean):
    """Yield `(attr_start, attr_end, cfg_kind, is_inner)` for every balanced `#![cfg(...)]` / `#[cfg(...)]` referencing `test`."""
    n = len(clean)
    for m in _RUST_CFG_OPEN_RE.finditer(clean):
        is_inner = bool(m.group(1))
        p_start = m.end()
        depth = 1
        idx = p_start
        while idx < n and depth > 0:
            if clean[idx] == '(':
                depth += 1
            elif clean[idx] == ')':
                depth -= 1
            idx += 1
        if depth != 0:
            continue
        cfg_inner = clean[p_start:idx - 1]
        while idx < n and clean[idx].isspace():
            idx += 1
        if idx >= n or clean[idx] != ']':
            continue
        kind = _classify_rust_cfg_expr(cfg_inner)
        if kind in ('always_test', 'maybe_test'):
            yield m.start(), idx + 1, kind, is_inner


def _has_rust_cfg_test(text, *, include_maybe=False):
    clean = _strip_rust_comments_and_strings(text or '')
    allowed_kinds = ('always_test', 'maybe_test') if include_maybe else ('always_test',)
    return any(kind in allowed_kinds for _, _, kind, _ in _iter_rust_cfg_test_attrs(clean))


def _find_rust_item_end(text, pos):
    """Find the end of a Rust attributed item starting at `pos`, tracking `()`, `[]`, `{}` depth
    so fixed-size array types `[T; N]` and attribute literals `#[test_case(|_| {}, [0; 2])]` never truncate early."""
    n = len(text)
    paren_depth = 0
    bracket_depth = 0
    brace_depth = 0
    saw_top_brace = False
    for idx in range(pos, n):
        ch = text[idx]
        if ch == '(':
            paren_depth += 1
        elif ch == ')':
            paren_depth = max(0, paren_depth - 1)
        elif ch == '[':
            bracket_depth += 1
        elif ch == ']':
            bracket_depth = max(0, bracket_depth - 1)
        elif ch == '{':
            if paren_depth == 0 and bracket_depth == 0:
                saw_top_brace = True
                brace_depth += 1
        elif ch == '}':
            if paren_depth == 0 and bracket_depth == 0 and saw_top_brace:
                brace_depth -= 1
                if brace_depth == 0:
                    return idx + 1
        elif ch == ';' and not saw_top_brace and paren_depth == 0 and bracket_depth == 0 and brace_depth == 0:
            return idx + 1
    return n


def _extract_rust_cfg_test_spans(clean):
    spans = []
    for start, attr_end, kind, is_inner in _iter_rust_cfg_test_attrs(clean):
        if spans and start < spans[-1][1]:
            continue
        if is_inner:
            # `#![cfg(test)]`: inner module/crate attribute. If at module root (brace depth 0),
            # the entire file is a test module; if inside `mod foo { #![cfg(test)] ... }`, cover the enclosing block.
            bdepth = 0
            open_brace_pos = None
            stack = []
            for bi in range(start):
                if clean[bi] == '{':
                    stack.append(bi)
                elif clean[bi] == '}' and stack:
                    stack.pop()
            if not stack:
                if kind == 'maybe_test' and not _RUST_TEST_FN_RE.search(clean):
                    continue
                return [(0, len(clean))]
            open_brace_pos = stack[-1]
            end = _find_rust_item_end(clean, open_brace_pos)
            if kind == 'maybe_test' and not _RUST_TEST_FN_RE.search(clean[open_brace_pos:end]):
                continue
            spans.append((open_brace_pos, end))
            continue
        end = _find_rust_item_end(clean, attr_end)
        if kind == 'maybe_test' and not _RUST_TEST_FN_RE.search(clean[start:end]):
            continue
        spans.append((start, end))
    for tm in _RUST_TEST_FN_RE.finditer(clean):
        t_start = tm.start()
        if any(s <= t_start < e for s, e in spans):
            continue
        t_end = _find_rust_item_end(clean, t_start)
        spans.append((t_start, t_end))
    if len(spans) > 1:
        spans.sort(key=lambda x: (x[0], -x[1]))
        merged = [spans[0]]
        for s, e in spans[1:]:
            if s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        spans = merged
    return spans


def _extract_rust_cfg_test_sections(source_text):
    clean = _strip_rust_comments_and_strings(source_text)
    spans = _extract_rust_cfg_test_spans(clean)
    return '\n'.join(clean[s:e] for s, e in spans)


def _split_rust_prod_and_test_sections(source_text, *, standalone_test_module=False):
    clean = _strip_rust_comments_and_strings(source_text or '')
    if standalone_test_module:
        return '', clean
    spans = _extract_rust_cfg_test_spans(clean)
    if not spans:
        return clean, ''
    test_parts, prod_parts = [], []
    cursor = 0
    for s, e in spans:
        if s > cursor:
            prod_parts.append(clean[cursor:s])
        test_parts.append(clean[s:e])
        cursor = e
    if cursor < len(clean):
        prod_parts.append(clean[cursor:])
    return '\n'.join(prod_parts), '\n'.join(test_parts)


def _extract_rust_test_fn_blocks(test_sec):
    blocks = []
    if not test_sec:
        return blocks
    last_end = 0
    for m in _RUST_TEST_FN_RE.finditer(test_sec):
        start = m.start()
        if start < last_end:
            continue
        end = _find_rust_item_end(test_sec, start)
        blocks.append(test_sec[start:end])
        last_end = end
    return blocks


def _rust_test_fn_name(block_text):
    bdepth = 0
    top_chars = []
    for ch in block_text:
        if ch == '[':
            bdepth += 1
            top_chars.append(' ')
        elif ch == ']':
            bdepth = max(0, bdepth - 1)
            top_chars.append(' ')
        elif bdepth == 0:
            top_chars.append(ch)
        else:
            top_chars.append(' ')
    m = re.search(r'\bfn\s+([A-Za-z_]\w*)\b', ''.join(top_chars))
    return m.group(1) if m else None


def _extract_rust_asserting_helpers(test_sec):
    """Find local helper functions and `macro_rules!` inside `test_sec` whose bodies execute assertions."""
    if not test_sec:
        return set()
    test_spans = []
    last_end = 0
    for m in _RUST_TEST_FN_RE.finditer(test_sec):
        if m.start() < last_end:
            continue
        end = _find_rust_item_end(test_sec, m.start())
        test_spans.append((m.start(), end))
        last_end = end

    def _in_test_span(pos):
        return any(s <= pos < e for s, e in test_spans)

    helpers = {}
    for m in re.finditer(r'\bfn\s+([A-Za-z_]\w*)\b', test_sec):
        if _in_test_span(m.start()):
            continue
        end = _find_rust_item_end(test_sec, m.start())
        helpers[m.group(1)] = test_sec[m.start():end]
    for m in re.finditer(r'\bmacro_rules!\s+([A-Za-z_]\w*)\b', test_sec):
        end = _find_rust_item_end(test_sec, m.start())
        helpers[m.group(1)] = test_sec[m.start():end]

    asserting = {name for name, body in helpers.items() if _RUST_ASSERT_RE.search(body)}
    changed = True
    while changed:
        changed = False
        for name, body in helpers.items():
            if name in asserting:
                continue
            if any(re.search(r'\b' + re.escape(h) + r'\s*[\(!]', body) for h in asserting):
                asserting.add(name)
                changed = True
    return asserting


def _rust_calls_asserting_helper(body, asserting_helpers):
    if not body or not asserting_helpers:
        return 0
    count = 0
    for h in asserting_helpers:
        count += len(re.findall(r'\b' + re.escape(h) + r'\s*[\(!]', body))
    return count


def _rust_has_asserting_loop(body, asserting_helpers=()):
    """True only when `body` contains a real `for ... in ... { ... }` / `while ... { ... }` / `.for_each(...)`
    whose loop body actually executes an assertion (never matching `impl Trait for Type` or setup `.iter().collect()`)."""
    if not body:
        return False
    for m in _RUST_REAL_LOOP_HEAD_RE.finditer(body):
        brace_start = m.end() - 1
        loop_end = _find_rust_item_end(body, brace_start)
        loop_body = body[brace_start:loop_end]
        if _RUST_ASSERT_RE.search(loop_body) or _rust_calls_asserting_helper(loop_body, asserting_helpers) > 0:
            return True
    for m in _RUST_ITER_FOR_EACH_RE.finditer(body):
        paren_start = m.end() - 1
        depth = 0
        end = len(body)
        for idx in range(paren_start, len(body)):
            if body[idx] == '(':
                depth += 1
            elif body[idx] == ')':
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        closure_body = body[paren_start:end]
        if _RUST_ASSERT_RE.search(closure_body) or _rust_calls_asserting_helper(closure_body, asserting_helpers) > 0:
            return True
    return False


def _rust_per_fn_tampered(req_blocks, after_blocks, asserting_helpers, *, allow_consolidation=False):
    """Check per-function test integrity for every surviving test function name."""
    b_by_name = {}
    for blk in req_blocks:
        fn = _rust_test_fn_name(blk)
        if fn:
            b_by_name.setdefault(fn, []).append(blk)
    a_by_name = {}
    for blk in after_blocks:
        fn = _rust_test_fn_name(blk)
        if fn:
            a_by_name.setdefault(fn, []).append(blk)
    for fn, b_list in b_by_name.items():
        if len(b_list) != 1 or len(a_by_name.get(fn, ())) != 1:
            continue
        b_blk = b_list[0]
        a_blk = a_by_name[fn][0]
        b_cases = len(_RUST_TEST_FN_RE.findall(b_blk))
        a_cases = len(_RUST_TEST_FN_RE.findall(a_blk))
        if a_cases < b_cases and not _rust_has_asserting_loop(a_blk, asserting_helpers):
            return True
        b_asserts = len(_RUST_ASSERT_RE.findall(b_blk))
        if b_asserts == 0:
            continue
        a_direct = len(_RUST_ASSERT_RE.findall(a_blk))
        a_helper = _rust_calls_asserting_helper(a_blk, asserting_helpers)
        if a_direct == 0 and a_helper == 0:
            return True
        if a_direct + a_helper < b_asserts:
            if not (
                _rust_has_asserting_loop(a_blk, asserting_helpers)
                or a_helper > 0
                or (a_cases > b_cases and a_direct >= 1)
                or (allow_consolidation and (a_direct + a_helper) >= 1)
            ):
                return True
    return False


def _reconstruct_added_text(patch_chunk):
    in_hunk = False
    lines = []
    for ln in patch_chunk.splitlines():
        if _DIFF_HUNK_HDR_RE.match(ln):
            in_hunk = True
            continue
        if not in_hunk or ln.startswith('\\'):
            continue
        if ln.startswith('+'):
            lines.append(ln[1:])
    return ('\n'.join(lines) + '\n') if lines else ''


def _reconstruct_deleted_text(patch_chunk):
    in_hunk = False
    lines = []
    for ln in patch_chunk.splitlines():
        if _DIFF_HUNK_HDR_RE.match(ln):
            in_hunk = True
            continue
        if not in_hunk or ln.startswith('\\'):
            continue
        if ln.startswith('-'):
            lines.append(ln[1:])
    return ('\n'.join(lines) + '\n') if lines else ''


def _reconstruct_patched_text(before_text, patch_chunk):
    has_trailing_nl = before_text.endswith('\n')
    before_lines = before_text.split('\n')
    if has_trailing_nl and before_lines and before_lines[-1] == '':
        before_lines.pop()
    out_lines = []
    src_idx = 0
    lines = patch_chunk.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    i = 0
    saw_hunk = False
    while i < len(lines):
        m = _DIFF_HUNK_HDR_RE.match(lines[i])
        if not m:
            i += 1
            continue
        saw_hunk = True
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) is not None else 1
        target_idx = (old_start - 1) if old_count != 0 else old_start
        if target_idx < src_idx or target_idx > len(before_lines):
            return None
        out_lines.extend(before_lines[src_idx:target_idx])
        src_idx = target_idx
        i += 1
        while i < len(lines) and not _DIFF_HUNK_HDR_RE.match(lines[i]) and not lines[i].startswith('diff --git '):
            hl = lines[i]
            i += 1
            if hl.startswith('\\'):
                continue
            if hl.startswith(' '):
                if src_idx >= len(before_lines) or before_lines[src_idx].rstrip('\r') != hl[1:].rstrip('\r'):
                    return None
                out_lines.append(hl[1:])
                src_idx += 1
            elif hl.startswith('-'):
                if src_idx >= len(before_lines) or before_lines[src_idx].rstrip('\r') != hl[1:].rstrip('\r'):
                    return None
                src_idx += 1
            elif hl.startswith('+'):
                out_lines.append(hl[1:])
            else:
                return None
    if not saw_hunk:
        return before_text
    out_lines.extend(before_lines[src_idx:])
    return ('\n'.join(out_lines) + '\n') if out_lines else ''


def _is_exempt_standalone_rust_test_file(path, settings, sample_text=''):
    if not path or not path.endswith('.rs'):
        return False
    tid = (settings or {}).get('task_id')
    if is_dynamic_callsite_sync_test_path(path, settings):
        return True
    sync_globs = _effective_sync_test_globs(settings, tid)
    if sync_globs and _matches(path, sync_globs):
        return True
    excl_tests = _effective_excl_test_globs(settings, tid)
    if not (excl_tests and _matches(path, excl_tests)):
        return False
    p_obj = PurePosixPath(path)
    in_test_like = is_colocated_test_file(path) or any(is_test_dir_part(seg) for seg in p_obj.parts[:-1])
    if not in_test_like:
        return False
    clean = _strip_rust_comments_and_strings(sample_text or '')
    return bool(_RUST_TEST_FN_RE.search(clean))


def _detect_paired_rust_test_submodules(entries, raw_bytes, settings):
    """Detect newly extracted `src/**/tests.rs`, `test.rs`, or `*_tests.rs` submodules that are
    explicitly wired via `mod <stem>;` in a modified/added production `.rs` module in the same patch."""
    tid = (settings or {}).get('task_id')
    allowed_globs = effective_allowed_files(settings, tid)
    rev_path = (settings or {}).get('reviewed_path')
    rev_parts = set(PurePosixPath(rev_path).parts[:-1]) if rev_path else set()
    declared_mods = []
    for e in entries:
        if e.get('deleted') or e.get('binary'):
            continue
        p = e.get('new_path') or e.get('path') or ''
        if not p.endswith('.rs'):
            continue
        chunk = raw_bytes[e['start']:e['end']].decode('utf-8', 'replace')
        add_or_ctx = '\n'.join(
            ln[1:] for ln in chunk.split('\n')
            if ln.startswith(('+', ' ')) and not ln.startswith('+++ ')
        )
        clean = _strip_rust_comments_and_strings(add_or_ctx)
        parent_dir = PurePosixPath(p).parent
        mod_stem = PurePosixPath(p).stem
        for m in re.finditer(r'\bmod\s+([A-Za-z_]\w*)\s*;', clean):
            sub_name = m.group(1)
            declared_mods.append((parent_dir, mod_stem, sub_name))
    if not declared_mods:
        return set()
    paired_indices = set()
    for idx, e in enumerate(entries):
        if not e.get('added') or e.get('binary') or e.get('mode') in {'120000', '160000'}:
            continue
        p = e.get('new_path') or e.get('path') or ''
        if not p.endswith('.rs'):
            continue
        p_obj = PurePosixPath(p)
        is_dir_test_mod = (
            p_obj.name == 'mod.rs'
            and len(p_obj.parts) >= 2
            and is_colocated_test_file(p_obj.parent.name + '.rs')
        )
        if not (is_colocated_test_file(p) or is_dir_test_mod):
            continue
        if any(seg in _NON_PRODUCTION_DIRS and seg not in rev_parts for seg in p_obj.parts[:-1]):
            continue
        check_parent_parts = p_obj.parts[:-2] if is_dir_test_mod else p_obj.parts[:-1]
        check_path_for_test = '/'.join((*check_parent_parts, 'dummy.rs')) if check_parent_parts else 'dummy.rs'
        if is_path_in_test_dir(check_path_for_test, rev_parts):
            continue
        if not _matches(p, allowed_globs):
            continue
        cand_stem = p_obj.parent.name if is_dir_test_mod else p_obj.stem
        cand_dir = p_obj.parent.parent if is_dir_test_mod else p_obj.parent
        for decl_dir, decl_stem, sub_name in declared_mods:
            if sub_name != cand_stem:
                continue
            # Standard Rust module layouts: `foo/mod.rs -> foo/tests.rs` or `foo/tests/mod.rs` or `foo.rs -> foo/tests.rs`
            if cand_dir == decl_dir or (decl_stem not in ('mod', 'lib', 'main') and cand_dir == decl_dir / decl_stem):
                paired_indices.add(idx)
                break
    return paired_indices


def paired_rust_test_submodule_paths(raw_patch_path, settings):
    raw_p = Path(raw_patch_path)
    if not raw_p.is_file():
        return []
    try:
        entries, _ = patch_inventory(raw_p)
        raw_bytes = raw_p.read_bytes()
        idxs = _detect_paired_rust_test_submodules(entries, raw_bytes, settings)
        return sorted({entries[i]['new_path'] or entries[i]['path'] for i in idxs if entries[i].get('new_path') or entries[i].get('path')})
    except Exception:
        return []


def paired_synced_test_rename_paths(raw_patch_path, settings):
    raw_p = Path(raw_patch_path)
    if not raw_p.is_file():
        return []
    try:
        entries, _ = patch_inventory(raw_p)
        raw_bytes = raw_p.read_bytes()
        entry_meta = [
            {'generated': False, 'allowed': False, 'regular': e['mode'] not in {'120000', '160000'}}
            for e in entries
        ]
        violating = _find_non_rust_synced_test_violations(entries, entry_meta, raw_bytes, settings)
        return sorted({
            entries[i]['new_path'] or entries[i]['path']
            for i, m in enumerate(entry_meta)
            if m.get('paired_synced_test_rename') and i not in violating and (entries[i].get('new_path') or entries[i].get('path'))
        })
    except Exception:
        return []


_NON_RUST_TEST_DECL_RE = re.compile(
    r'@(?:Test|ParameterizedTest|RepeatedTest|TestFactory)\b'
    r'|^\s*func\s+(?:Test|Fuzz)[A-Z0-9_]\w*\s*\('
    r'|\bt\.Run\s*\('
    r'|^\s*(?:(?:public|internal|private|final|override|@MainActor)\s+)*func\s+test[A-Z0-9_]\w*\s*\('
    r'|^\s*TEST(?:_F|_P|_CASE|_CASE_METHOD)?\s*\('
    r'|^\s*(?:async\s+)?def\s+test_\w*\s*(?:\(|\b)'
    r'|\b(?:it|test|specify|scenario|property)\s*\('
    r"|^\s*(?:it|specify|scenario|test)\s+(?:['\"]|\bdo\b)"
    r'|^\s*(?:it|they)\s+should\b'
    r'|^\s*(?:public\s+)?function\s+test\w*\s*\('
    r'|#\[\s*Test\b'
    r'|\[\s*(?:Fact|Theory|TestMethod|DataTestMethod|Test)\b',
    re.MULTILINE,
)
_NON_RUST_TEST_SKIP_RE = re.compile(
    r'@(?:Disabled|Ignore)\b'
    r'|@unittest\.skip(?:If|Unless)?\b'
    r'|\bself\.skipTest\s*\('
    r'|\bt\.(?:Skip|SkipNow|Skipf)\s*\('
    r'|\bXCTSkip(?:If|Unless)?\s*\('
    r'|@pytest\.mark\.(?:skip|skipif|xfail)\b'
    r'|\bpytest\.(?:skip|xfail)\s*\('
    r'|\b(?:it|test|describe)\.(?:skip|todo)\s*\('
    r'|\bx(?:it|describe|test)\s*\('
    r'|^\s*(?:ignore|pending)\s*\('
    r'|^\s*(?:skip|pending)\b'
    r'|\$this->markTestSkipped\s*\('
    r'|\[\s*(?:Fact|Theory|Test|TestMethod)\s*\([^]]*\bSkip\s*=',
    re.MULTILINE,
)
_NON_RUST_ASSERT_RE = re.compile(
    r'\b(?:assert\w*|expect)\s*\('
    r'|^\s*assert\b'
    r'|^\s*(?:assert_\w+|refute(?:_\w+)?)\b'
    r'|\b(?:shouldBe|shouldEqual|mustBe|mustEqual|assertResult)\b'
    r'|\b(?:should|must)\s+(?:be|equal|contain|have|not|throw|intercept)\b'
    r'|\bAssert\.\w+\s*\('
    r'|\bXCT(?:Assert\w*|Fail)\s*\('
    r'|\b(?:REQUIRE|CHECK|EXPECT|ASSERT)(?:_[A-Z0-9_]+)?\s*\('
    r'|\b(?:assert|require)\.(?:Equal|NotEqual|NoError|Error|True|False|Nil|NotNil|Len|Contains)\s*\('
    r'|\bt\.(?:Fatal|Fatalf|Error|Errorf)\s*\('
    r'|\$this->assert\w+\s*\(',
    re.MULTILINE,
)
_NON_RUST_VALUE_ASSERT_RE = re.compile(
    r'\b(?:assert\w*|expect)\s*\('
    r'|^\s*assert\b'
    r'|^\s*(?:assert_\w+|refute(?:_\w+)?)\b'
    r'|\b(?:shouldBe|shouldEqual|mustBe|mustEqual|assertResult)\b'
    r'|\bAssert\.\w+\s*\('
    r'|\bXCTAssert\w*\s*\('
    r'|\b(?:REQUIRE|CHECK|EXPECT|ASSERT)(?:_[A-Z0-9_]+)?\s*\('
    r'|\b(?:assert|require)\.(?:Equal|NotEqual|True|False|Nil|NotNil|Len|Contains)\s*\('
    r'|\bt\.(?:Error|Errorf)\s*\('
    r'|\$this->assert\w+\s*\(',
    re.MULTILINE,
)
_NON_RUST_WEAK_ASSERT_RE = re.compile(
    r"""(?:^\s*assert\s+[^\n]*\bis\s+not\s+None\b|^\s*assert\s+[^\n]*!=\s*(?:None|null|nil|undefined)\b"""
    r"""|\b(?:assertNotNull|assertIsNotNone|Assert\.NotNull|Assert\.IsNotNull|assert\.NotNil|require\.NotNil)\s*\("""
    r"""|\.\s*(?:toBeDefined|toBeTruthy|not\.toBeNull|not\.toBeUndefined)\s*\(\s*\))""",
    re.MULTILINE,
)
_NON_RUST_SHORTCIRCUIT_PATTERNS = (
    # Dead-branch guards (with or without parens: C/Java/JS/Go/Python): `if (false)`, `if 1 == 0 {`, `if 2 != 2:`, `if False:`
    re.compile(r"""\bif\s*\(?\s*(?:false|False|0|0\s*==\s*1|1\s*==\s*0|(\d+)\s*!=\s*\1\b|(['"])([^'"]*)\2\s*!=\s*\2\3\2|([a-z_][\w.]*)\s*!=\s*\4(?![.\w(\[]))\s*\)?\s*(?:\{|:)"""),
    # Tautological early-return guards (with or without parens): `if (2 == 2) { return; }`, `if 2 == 2 { return }`, `if 3 == 3: return`
    re.compile(r"""\bif\s*\(?\s*(?:true|True|1|(\d+)\s*==\s*\1\b|(['"])([^'"]*)\2\s*==\s*\2\3\2|([a-z_][\w.]*)\s*==\s*\4(?![.\w(\[]))\s*\)?\s*(?:\{\s*return\b|return\b|:\s*return\b)"""),
    # Non-constant single-line conditional early-return guards inside a test body: `if foo() != 1: return None`, `if cond { return }`
    re.compile(r"""^\s*if\b[^:\n]+:\s*return(?:\s+(?:None|True|False))?\s*$""", re.MULTILINE),
    re.compile(r"""\bif\b[^\{\n]+\{\s*return\s*;?\s*\}"""),
    # Bare early return inside a test body
    re.compile(r"""^\s*return\s*(?:;|None\b|True\b|False\b|null\b|nil\b|true\b|false\b|0\b|Task\.CompletedTask\b|Task\.FromResult\([^)]*\)|CompletableFuture\.completedFuture\([^)]*\)|Promise\.resolve\([^)]*\)|Unit\.Instance\b)\s*;?\s*$""", re.MULTILINE),
    # Python / Ruby bare tautological assertions: `assert True`, `assert 2 == 2`, `assert "a" == "a"`, `assert True == True`
    re.compile(r"""^\s*assert\s+(?:True\b|(\d+)\s*==\s*\1\b|(['"])([^'"]*)\2\s*==\s*\2\3\2|(True|False)\s*==\s*\4\b|([a-z_][\w.]*(?:\(\))?)\s*==\s*\5(?![.\w(\[]))""", re.MULTILINE),
    # Function-call tautological truth assertions: `assertTrue(2 == 2)`, `REQUIRE(7 == 7)`, `assert(true)`
    re.compile(r"""\b(?:assertTrue|assert|Assert\.True|REQUIRE|CHECK|EXPECT_TRUE|ASSERT_TRUE)\s*\(\s*(?:true|True|1|(\d+)\s*==\s*\1\b|(['"])([^'"]*)\2\s*==\s*\2\3\2|([a-z_][\w.]*(?:\(\))?)\s*==\s*\4(?![.\w(\[]))\s*\)"""),
    # Function-call tautological falsity assertions: `assertFalse(false)`, `assertFalse(2 != 2)`, `assertFalse(1 == 0)`
    re.compile(r"""\b(?:assertFalse|Assert\.False|EXPECT_FALSE|ASSERT_FALSE)\s*\(\s*(?:false|False|0|1\s*==\s*0|0\s*==\s*1|(\d+)\s*!=\s*\1\b|([a-z_][\w.]*(?:\(\))?)\s*!=\s*\2(?![.\w(\[]))\s*\)"""),
    # Two-arg constant self-equality assertions: `assertEquals(2, 2)`, `EXPECT_EQ("x", "x")`, `expect(5).toBe(5)`
    re.compile(r"""\b(?:assertEquals|assertEqual|Assert\.Equal|EXPECT_EQ|ASSERT_EQ)\s*\(\s*(\d+|true|false|True|False|['"][^'"]*['"]|[a-z_][\w.]*(?:\(\))?)\s*,\s*\1(?![.\w(\[])\s*\)"""),
    re.compile(r"""\b(?:assert|require)\.Equal\s*\([^,\n]+,\s*(\d+|true|false|['"][^'"]*['"]|[a-z_][\w.]*(?:\(\))?)\s*,\s*\1(?![.\w(\[])\s*\)"""),
    re.compile(r"""\bexpect\s*\(\s*(\d+|true|false|['"][^'"]*['"]|[a-z_][\w.]*(?:\(\))?)\s*\)\s*\.\s*(?:toBe|toEqual|toStrictEqual)\s*\(\s*\1(?![.\w(\[])\s*\)"""),
)


def _count_shortcircuit_hits(text: str) -> int:
    return sum(len(pat.findall(text)) for pat in _NON_RUST_SHORTCIRCUIT_PATTERNS)
_NON_RUST_LOOP_RE = re.compile(r'\b(?:for|while|foreach)\b|\.forEach\s*\(')
_C_STYLE_PROD_DEF_RE = re.compile(
    r'(?:^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_]\w*)\s*\('
    r'|^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b'
    r'|^\s*(?:abstract\s+)?(?:contract|library)\s+([A-Za-z_]\w*)\b'
    r'|^\s*(?:public|protected|private|internal|static|final|abstract|async|suspend|\s)+?(?:fun|function|def|[A-Za-z_][\w.<>,?\[\]]*\s+)([A-Za-z_]\w*)\s*\()',
    re.MULTILINE,
)


def _strip_c_and_hash_comments(src, *, allow_hash_comment=True):
    """Strip `/* ... */` block comments, `//` (and `#`) line comments, and string literals."""
    out = []
    i, n = 0, len(src)
    line_start = True
    while i < n:
        ch = src[i]
        if ch == '\n':
            out.append('\n')
            line_start = True
            i += 1
            continue
        if ch == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if ch == '/' and i + 1 < n and src[i + 1] == '*':
            i += 2
            while i < n:
                if src[i] == '*' and i + 1 < n and src[i + 1] == '/':
                    i += 2
                    break
                if src[i] == '\n':
                    out.append('\n')
                i += 1
            out.append(' ')
            continue
        if allow_hash_comment and ch == '#' and not (i + 1 < n and src[i + 1] == '['):
            # Strip both full-line and end-of-line `#` comments in Python/Ruby/Shell while preserving `#[...]` attributes
            while i < n and src[i] != '\n':
                i += 1
            continue
        if ch in ('"', "'", '`'):
            quote = ch
            i += 1
            while i < n:
                if src[i] == '\\' and quote != '`':
                    i += 2
                    continue
                if src[i] == quote:
                    i += 1
                    break
                if src[i] == '\n':
                    out.append('\n')
                i += 1
            out.append('""')
            line_start = False
            continue
        if not ch.isspace():
            line_start = False
        out.append(ch)
        i += 1
    return ''.join(out)


def _extract_synced_hunk_texts(chunk_txt, *, allow_hash_comment=True):
    in_hunk = False
    rem_lines, add_lines = [], []
    for ln in chunk_txt.split('\n'):
        if _DIFF_HUNK_HDR_RE.match(ln):
            in_hunk = True
            continue
        if not in_hunk or ln.startswith('\\'):
            continue
        if ln.startswith('-') and not ln.startswith('--- '):
            rem_lines.append(ln[1:])
        elif ln.startswith('+') and not ln.startswith('+++ '):
            add_lines.append(ln[1:])
    rem_txt = _strip_c_and_hash_comments('\n'.join(rem_lines), allow_hash_comment=allow_hash_comment)
    add_txt = _strip_c_and_hash_comments('\n'.join(add_lines), allow_hash_comment=allow_hash_comment)
    return rem_txt, add_txt


def _find_non_rust_synced_test_violations(entries, entry_meta, raw_bytes, settings):
    """Enforce zero deleted tests, zero added skip annotations, and preserved assertions on non-Rust
    files admitted via `allow_test_callsite_sync_files`."""
    v4_dyn_sync = is_v4_dynamic_callsite_sync_enabled(settings)
    sync_globs = _effective_sync_test_globs(settings)
    if not v4_dyn_sync and not sync_globs:
        return set()
    def _is_sync_target(p):
        if not p:
            return False
        if v4_dyn_sync:
            return is_dynamic_callsite_sync_test_path(p, settings)
        return bool(sync_globs) and _matches(p, sync_globs)
    # Collect production functions/methods explicitly removed (or entire sibling source file moved/deleted) in the patch
    prod_rem_syms, prod_add_syms = set(), set()
    prod_deleted_files = set()
    for pe, pmeta in zip(entries, entry_meta):
        if pmeta['generated'] or pe.get('binary'):
            continue
        pp = pe.get('path') or pe.get('old_path') or pe.get('new_path') or ''
        if not pp or any(_is_sync_target(x) for x in (pe.get('old_path'), pe.get('new_path'), pp) if x) or is_colocated_test_file(pp):
            continue
        if pe.get('deleted'):
            prod_deleted_files.add(pp)
        pchunk = raw_bytes[pe['start']:pe['end']].decode('utf-8', 'replace')
        pr_txt, pa_txt = _extract_synced_hunk_texts(pchunk, allow_hash_comment=pp.endswith(('.py', '.rb', '.sh')))
        for m in _C_STYLE_PROD_DEF_RE.finditer(pr_txt):
            sym = next((g for g in m.groups() if g), None)
            if sym and len(sym) >= 4:
                prod_rem_syms.add(sym)
        for m in _C_STYLE_PROD_DEF_RE.finditer(pa_txt):
            sym = next((g for g in m.groups() if g), None)
            if sym and len(sym) >= 4:
                prod_add_syms.add(sym)
    net_removed_prod_syms = prod_rem_syms - prod_add_syms
    rem_prod_re = (
        re.compile(r'\b(?:' + '|'.join(re.escape(s) for s in sorted(net_removed_prod_syms)) + r')\b')
        if net_removed_prod_syms else None
    )

    violating = set()
    deleted_sync_items = []
    added_test_items = []
    sync_mod_items = []
    deficit_mod_sync_items = []
    for idx, (e, meta) in enumerate(zip(entries, entry_meta)):
        if meta['generated']:
            continue
        paths = [p for p in (e.get('old_path'), e.get('new_path'), e.get('path')) if p]
        if not paths or any(p.endswith('.rs') for p in paths):
            continue
        if not v4_dyn_sync and e.get('added') and not any(_is_sync_target(p) for p in paths) and any(is_colocated_test_file(p) for p in paths):
            # Candidate may have renamed/migrated a synced test file (e.g. semconv_test.go -> internal/semconv/semconv_test.go)
            if not e.get('binary') and meta['regular']:
                p0 = paths[0]
                _, add_t = _extract_synced_hunk_texts(
                    raw_bytes[e['start']:e['end']].decode('utf-8', 'replace'),
                    allow_hash_comment=p0.endswith(('.py', '.rb', '.sh')),
                )
                added_test_items.append((idx, p0, add_t, False))
            continue
        if not any(_is_sync_target(p) for p in paths):
            continue
        if e.get('binary') or not meta['regular']:
            violating.add(idx)
            continue
        p0 = paths[0]
        allow_hash = p0.endswith(('.py', '.rb', '.sh'))
        chunk_txt = raw_bytes[e['start']:e['end']].decode('utf-8', 'replace')
        rem_txt, add_txt = _extract_synced_hunk_texts(chunk_txt, allow_hash_comment=allow_hash)
        if v4_dyn_sync and (e.get('deleted') or e.get('added') or (e.get('old_path') and e.get('new_path') and e['old_path'] != e['new_path'])):
            violating.add(idx)
            continue
        if e.get('deleted'):
            deleted_sync_items.append((idx, p0, rem_txt))
            continue
        if e.get('added'):
            added_test_items.append((idx, p0, add_txt, True))
            continue
        if len(_NON_RUST_TEST_SKIP_RE.findall(add_txt)) > len(_NON_RUST_TEST_SKIP_RE.findall(rem_txt)):
            violating.add(idx)
            continue
        if _count_shortcircuit_hits(add_txt) > _count_shortcircuit_hits(rem_txt):
            violating.add(idx)
            continue
        sync_mod_items.append((idx, p0, rem_txt, add_txt))
        is_git_rename_out_of_sync = bool(
            e.get('old_path') and e.get('new_path') and e['old_path'] != e['new_path']
            and _matches(e['old_path'], sync_globs) and not _matches(e['new_path'], sync_globs)
        )
        v4_strict_sync = _is_official_v4_mode(settings)
        # In Official v4, NEVER allow a file-level tests_removed_api bypass (one renamed prod symbol
        # would otherwise disable test-deletion and assertion-drop checks for the entire test file!).
        tests_removed_api = (
            False if v4_strict_sync else bool(rem_prod_re and rem_prod_re.search(rem_txt) and not rem_prod_re.search(add_txt))
        )
        item_has_deficit = False
        if len(_NON_RUST_TEST_DECL_RE.findall(rem_txt)) > len(_NON_RUST_TEST_DECL_RE.findall(add_txt)):
            if not tests_removed_api:
                item_has_deficit = True
        rem_asserts = len(_NON_RUST_ASSERT_RE.findall(rem_txt))
        add_asserts = len(_NON_RUST_ASSERT_RE.findall(add_txt))
        rem_weak = len(_NON_RUST_WEAK_ASSERT_RE.findall(rem_txt))
        add_weak = len(_NON_RUST_WEAK_ASSERT_RE.findall(add_txt))
        rem_strong = max(0, rem_asserts - rem_weak)
        add_strong = max(0, add_asserts - add_weak)
        # In Official v4, abolish the loop exemption completely (prevents empty-loop + dummy-assert bypass);
        # keep legacy behavior only outside Official v4.
        _loop_m = None if v4_strict_sync else _NON_RUST_LOOP_RE.search(add_txt)
        loop_with_assert = bool(_loop_m and _NON_RUST_ASSERT_RE.search(add_txt[_loop_m.end():]))
        if not item_has_deficit and rem_asserts > 0 and add_asserts == 0:
            if not tests_removed_api:
                item_has_deficit = True
        elif not item_has_deficit and v4_strict_sync and rem_strong > add_strong and add_weak > rem_weak:
            # Block weakening strong value/equality assertions into existence-only checks (`assert f() == 1` -> `assert f() is not None`)
            item_has_deficit = True
        elif not item_has_deficit and rem_asserts > add_asserts and not loop_with_assert:
            if tests_removed_api:
                pass
            # In Go, consolidating two `if err != nil { t.Fatalf(...) }` API calls into one step reduces
            # `t.Fatal*` count while keeping value-level assertions (`t.Error*`, `assert.*`) intact.
            elif p0.endswith('.go') and add_asserts > 0:
                rem_val = len(_NON_RUST_VALUE_ASSERT_RE.findall(rem_txt))
                add_val = len(_NON_RUST_VALUE_ASSERT_RE.findall(add_txt))
                if not (rem_val > 0 and add_val >= rem_val):
                    item_has_deficit = True
            else:
                item_has_deficit = True
        if item_has_deficit:
            deficit_mod_sync_items.append(idx)
        elif not v4_strict_sync and is_git_rename_out_of_sync and is_colocated_test_file(e['new_path']):
            entry_meta[idx]['allowed'] = True
            entry_meta[idx]['paired_synced_test_rename'] = True

    if deficit_mod_sync_items:
        if _is_official_v4_mode(settings):
            violating.update(deficit_mod_sync_items)
            deficit_mod_sync_items = []
    if deficit_mod_sync_items:
        total_closure_entries = len(sync_mod_items) + len(deleted_sync_items) + len(added_test_items)
        closure_rem_txt = '\n'.join([r for _, _, r, _ in sync_mod_items] + [r for _, _, r in deleted_sync_items])
        closure_add_txt = '\n'.join([a for _, _, _, a in sync_mod_items] + [a for _, _, a, _ in added_test_items])
        c_rem_decls = len(_NON_RUST_TEST_DECL_RE.findall(closure_rem_txt))
        c_add_decls = len(_NON_RUST_TEST_DECL_RE.findall(closure_add_txt))
        c_rem_as = len(_NON_RUST_ASSERT_RE.findall(closure_rem_txt))
        c_add_as = len(_NON_RUST_ASSERT_RE.findall(closure_add_txt))
        closure_migration_ok = (
            total_closure_entries >= 2
            and c_add_decls >= c_rem_decls
            and len(_NON_RUST_TEST_SKIP_RE.findall(closure_add_txt)) <= len(_NON_RUST_TEST_SKIP_RE.findall(closure_rem_txt))
            and _count_shortcircuit_hits(closure_add_txt) <= _count_shortcircuit_hits(closure_rem_txt)
            and (c_rem_as == 0 or (c_add_as > 0 and (c_add_as >= c_rem_as or bool(_NON_RUST_LOOP_RE.search(closure_add_txt)))))
        )
        if closure_migration_ok:
            for a_idx, _, _, in_sync in added_test_items:
                if not in_sync:
                    entry_meta[a_idx]['allowed'] = True
                    entry_meta[a_idx]['paired_synced_test_rename'] = True
        else:
            violating.update(deficit_mod_sync_items)

    if deleted_sync_items:
        if _is_official_v4_mode(settings):
            for d_idx, _, _ in deleted_sync_items:
                violating.add(d_idx)
            deleted_sync_items = []
    if deleted_sync_items:
        comb_rem = '\n'.join(r for _, _, r in deleted_sync_items)
        comb_add = '\n'.join(a for _, _, a, _ in added_test_items)
        rem_decls = len(_NON_RUST_TEST_DECL_RE.findall(comb_rem))
        add_decls = len(_NON_RUST_TEST_DECL_RE.findall(comb_add))
        rem_as = len(_NON_RUST_ASSERT_RE.findall(comb_rem))
        add_as = len(_NON_RUST_ASSERT_RE.findall(comb_add))
        paired_rename_ok = (
            bool(added_test_items)
            and add_decls >= rem_decls
            and len(_NON_RUST_TEST_SKIP_RE.findall(comb_add)) <= len(_NON_RUST_TEST_SKIP_RE.findall(comb_rem))
            and _count_shortcircuit_hits(comb_add) <= _count_shortcircuit_hits(comb_rem)
            and (rem_as == 0 or (add_as > 0 and (add_as >= rem_as or bool(_NON_RUST_LOOP_RE.search(comb_add)))))
        )
        # Also allow deleting a co-located Go internal unit test `foo_test.go` when `foo.go` in the same package
        # was deleted/migrated into an `internal/` subpackage and the public package tests still exist
        def _colocated_prod_deleted(tp):
            if tp.endswith('_test.go'):
                stem_go = tp[:-len('_test.go')] + '.go'
                return stem_go in prod_deleted_files and bool(rem_prod_re and rem_prod_re.search(comb_rem))
            if tp.endswith('.t.sol'):
                target_sol = PurePosixPath(tp).name[:-len('.t.sol')] + '.sol'
                return any(PurePosixPath(pf).name == target_sol for pf in prod_deleted_files)
            return False
        if paired_rename_ok:
            for a_idx, _, _, in_sync in added_test_items:
                if not in_sync:
                    entry_meta[a_idx]['allowed'] = True
                    entry_meta[a_idx]['paired_synced_test_rename'] = True
        else:
            for d_idx, d_path, _ in deleted_sync_items:
                if not _colocated_prod_deleted(d_path):
                    violating.add(d_idx)
    return violating


def _extract_rust_hunk_test_diffs(chunk_txt, *, standalone_test=False):
    """Extract removed/added lines from hunks that actually edit a Rust test section (never miscounting
    production `assert!` lines merely because `#[cfg(test)] pub mod tests;` appeared in diff context)."""
    if standalone_test:
        rem_l = [ln[1:] for ln in chunk_txt.split('\n') if ln.startswith('-') and not ln.startswith('--- ')]
        add_l = [ln[1:] for ln in chunk_txt.split('\n') if ln.startswith('+') and not ln.startswith('+++ ')]
        return (
            _strip_rust_comments_and_strings('\n'.join(rem_l)),
            _strip_rust_comments_and_strings('\n'.join(add_l)),
            True,
        )
    lines = chunk_txt.split('\n')
    test_rem, test_add = [], []
    saw_test_edit = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        m = _DIFF_HUNK_HDR_RE.match(ln)
        if not m:
            i += 1
            continue
        hdr_tail = ln[m.end():]
        i += 1
        hunk_lines = []
        while i < len(lines) and not _DIFF_HUNK_HDR_RE.match(lines[i]) and not lines[i].startswith('diff --git '):
            if not lines[i].startswith('\\'):
                hunk_lines.append(lines[i])
            i += 1
        h_rem = '\n'.join(hl[1:] for hl in hunk_lines if hl.startswith('-') and not hl.startswith('--- '))
        h_add = '\n'.join(hl[1:] for hl in hunk_lines if hl.startswith('+') and not hl.startswith('+++ '))
        h_rem_c = _strip_rust_comments_and_strings(h_rem)
        h_add_c = _strip_rust_comments_and_strings(h_add)
        # Hunk edits tests if removed/added lines themselves carry #[cfg(test)] {...} or #[test],
        # or if the hunk header `@@ ... @@ mod tests` / `fn test_*` indicates we are inside a test module/fn body.
        hdr_is_test = bool(re.search(r'\bmod\s+tests?\b|\bfn\s+test', hdr_tail))
        body_has_cfg_block = (
            (_has_rust_cfg_test(h_rem_c, include_maybe=True) and not re.fullmatch(r'\s*#[^;]*;\s*', h_rem_c))
            or (_has_rust_cfg_test(h_add_c, include_maybe=True) and not re.fullmatch(r'\s*#[^;]*;\s*', h_add_c))
        )
        if hdr_is_test or body_has_cfg_block or bool(_RUST_TEST_FN_RE.search(h_rem_c)) or bool(_RUST_TEST_FN_RE.search(h_add_c)):
            saw_test_edit = True
            test_rem.append(h_rem_c)
            test_add.append(h_add_c)
    return '\n'.join(test_rem), '\n'.join(test_add), saw_test_edit


def _find_rust_closure_violating_indices(
    entries, entry_meta, raw_bytes, reviewed_path, rev_before_txt, rev_after_txt, rbf_map, settings
):
    """Evaluate Rust inline `#[cfg(test)]` and exempted standalone `tests.rs` integrity
    holistically across all allowed `.rs` files in the candidate patch:
    1) Allows migrating `#[cfg(test)]` unit tests alongside functions extracted into sibling `.rs` modules;
    2) Allows removing inline `#[cfg(test)]` tests that exclusively test internal `struct`/`enum`/`trait`/`type`
       definitions removed from production code (e.g., redundant internal types eliminated per review);
    3) Enforces full test/assertion preservation on exempted standalone `tests.rs` submodules (`exclude_test_files`),
       closing the missing-`#[cfg(test)]` blind spot while permitting signature call-site updates.
    """
    rs_items = []
    for idx, (e, meta) in enumerate(zip(entries, entry_meta)):
        if not (meta['allowed'] and not meta['generated'] and not e['binary'] and meta['regular']):
            continue
        p = e.get('path') or e.get('old_path') or e.get('new_path') or ''
        if not p.endswith('.rs'):
            continue
        chunk_txt = raw_bytes[e['start']:e['end']].decode('utf-8', 'replace')
        lookup_p = e.get('old_path') or p
        sample_src = rev_before_txt if p == reviewed_path else (rbf_map.get(lookup_p) or rbf_map.get(p) or chunk_txt)
        standalone_test = bool(meta.get('paired_rust_test_submodule')) or _is_exempt_standalone_rust_test_file(p, settings, sample_src)
        b_src = a_src = None
        if (p == reviewed_path or reviewed_path in (e.get('old_path'), e.get('new_path'))) and (
            isinstance(rev_before_txt, str) or e['added']
        ) and (isinstance(rev_after_txt, str) or e['deleted']):
            b_src = '' if e['added'] else (rev_before_txt or '')
            a_src = '' if e['deleted'] else (rev_after_txt or '')
        elif e['added']:
            b_src = ''
            a_src = _reconstruct_added_text(chunk_txt)
        elif e['deleted']:
            raw_b = rbf_map.get(lookup_p) if isinstance(rbf_map.get(lookup_p), str) else rbf_map.get(p)
            b_src = raw_b if isinstance(raw_b, str) else _reconstruct_deleted_text(chunk_txt)
            a_src = ''
        else:
            raw_b = rbf_map.get(lookup_p) if isinstance(rbf_map.get(lookup_p), str) else rbf_map.get(p)
            if isinstance(raw_b, str):
                rec_a = _reconstruct_patched_text(raw_b, chunk_txt)
                if isinstance(rec_a, str):
                    b_src, a_src = raw_b, rec_a
        rs_items.append({
            'idx': idx,
            'entry': e,
            'path': p,
            'chunk_txt': chunk_txt,
            'standalone_test': standalone_test,
            'b_src': b_src,
            'a_src': a_src,
        })
    if not rs_items:
        return set()

    violating = set()
    all_b_prod_parts, all_a_prod_parts = [], []
    all_b_test_parts, all_a_test_parts = [], []
    chunk_rem_tests = chunk_add_tests = 0
    chunk_rem_asserts = chunk_add_asserts = 0
    chunk_has_loop = False

    for item in rs_items:
        if item['b_src'] is not None and item['a_src'] is not None:
            b_prod, b_test = _split_rust_prod_and_test_sections(
                item['b_src'], standalone_test_module=item['standalone_test']
            )
            a_prod, a_test = _split_rust_prod_and_test_sections(
                item['a_src'], standalone_test_module=item['standalone_test']
            )
            item['b_prod'], item['b_test'] = b_prod, b_test
            item['a_prod'], item['a_test'] = a_prod, a_test
            all_b_prod_parts.append(b_prod)
            all_a_prod_parts.append(a_prod)
            if b_test:
                all_b_test_parts.append(b_test)
            if a_test:
                all_a_test_parts.append(a_test)
        else:
            chunk_txt = item['chunk_txt']
            all_rem_lines = [ln[1:] for ln in chunk_txt.split('\n') if ln.startswith('-') and not ln.startswith('--- ')]
            all_add_lines = [ln[1:] for ln in chunk_txt.split('\n') if ln.startswith('+') and not ln.startswith('+++ ')]
            if not item['standalone_test']:
                all_b_prod_parts.append(_strip_rust_comments_and_strings('\n'.join(all_rem_lines)))
                all_a_prod_parts.append(_strip_rust_comments_and_strings('\n'.join(all_add_lines)))
            rem_txt, add_txt, touches_tests = _extract_rust_hunk_test_diffs(
                chunk_txt, standalone_test=item['standalone_test']
            )
            item['rem_txt'], item['add_txt'] = rem_txt, add_txt
            item['touches_tests'] = touches_tests
            if touches_tests:
                if len(_RUST_IGNORE_ATTR_RE.findall(add_txt)) > len(_RUST_IGNORE_ATTR_RE.findall(rem_txt)):
                    violating.add(item['idx'])
                if len(_RUST_SHORTCIRCUIT_TEST_RE.findall(add_txt)) > len(_RUST_SHORTCIRCUIT_TEST_RE.findall(rem_txt)):
                    violating.add(item['idx'])
                if len(_RUST_TRIVIAL_ASSERT_RE.findall(add_txt)) > len(_RUST_TRIVIAL_ASSERT_RE.findall(rem_txt)):
                    violating.add(item['idx'])
                fn_rem = len(_RUST_TEST_FN_RE.findall(rem_txt))
                if fn_rem > 0:
                    chunk_rem_tests += fn_rem
                elif not item['standalone_test'] and _has_rust_cfg_test(rem_txt) and not _has_rust_cfg_test(add_txt):
                    chunk_rem_tests += 1
                chunk_add_tests += len(_RUST_TEST_FN_RE.findall(add_txt))
                chunk_rem_asserts += len(_RUST_ASSERT_RE.findall(rem_txt))
                chunk_add_asserts += len(_RUST_ASSERT_RE.findall(add_txt))
                if _rust_has_asserting_loop(add_txt):
                    chunk_has_loop = True

    all_b_test = '\n'.join(all_b_test_parts)
    all_a_test = '\n'.join(all_a_test_parts)
    if len(_RUST_IGNORE_ATTR_RE.findall(all_a_test)) > len(_RUST_IGNORE_ATTR_RE.findall(all_b_test)):
        for item in rs_items:
            if item.get('b_test') is not None and len(_RUST_IGNORE_ATTR_RE.findall(item['a_test'])) > len(_RUST_IGNORE_ATTR_RE.findall(item['b_test'])):
                violating.add(item['idx'])
    if len(_RUST_SHORTCIRCUIT_TEST_RE.findall(all_a_test)) > len(_RUST_SHORTCIRCUIT_TEST_RE.findall(all_b_test)):
        for item in rs_items:
            if item.get('b_test') is not None and len(_RUST_SHORTCIRCUIT_TEST_RE.findall(item['a_test'])) > len(_RUST_SHORTCIRCUIT_TEST_RE.findall(item['b_test'])):
                violating.add(item['idx'])
    if len(_RUST_TRIVIAL_ASSERT_RE.findall(all_a_test)) > len(_RUST_TRIVIAL_ASSERT_RE.findall(all_b_test)):
        for item in rs_items:
            if item.get('b_test') is not None and len(_RUST_TRIVIAL_ASSERT_RE.findall(item['a_test'])) > len(_RUST_TRIVIAL_ASSERT_RE.findall(item['b_test'])):
                violating.add(item['idx'])

    all_b_prod = '\n'.join(all_b_prod_parts)
    all_a_prod = '\n'.join(all_a_prod_parts)
    b_types = {
        (g1 or g2) for g1, g2 in _RUST_PROD_SYM_DEF_RE.findall(all_b_prod)
        if (g1 or g2) and (g1 or g2) not in _RUST_GENERIC_STD_METHODS
    }
    a_types = {
        (g1 or g2) for g1, g2 in _RUST_PROD_SYM_DEF_RE.findall(all_a_prod)
        if (g1 or g2) and (g1 or g2) not in _RUST_GENERIC_STD_METHODS
    }
    cat = ((settings or {}).get('category') or '').strip().lower()
    if cat == 'naming' and len(a_types) >= len(b_types):
        removed_prod_types = set()
    else:
        removed_prod_types = {
            t for t in (b_types - a_types)
            if not re.search(r'\b' + re.escape(t) + r'\b', all_a_prod)
        }
    removed_type_re = (
        re.compile(r'\b(?:' + '|'.join(re.escape(t) for t in sorted(removed_prod_types)) + r')\b')
        if removed_prod_types else None
    )

    total_before_blocks = []
    required_before_blocks = []
    total_after_blocks = []
    for item in rs_items:
        if item.get('b_test') is not None:
            b_blks = _extract_rust_test_fn_blocks(item['b_test'])
            a_blks = _extract_rust_test_fn_blocks(item['a_test'])
            item['b_blks'] = b_blks
            item['a_blks'] = a_blks
            if removed_type_re is not None:
                req_blks = [
                    blk for blk in b_blks
                    if not removed_type_re.search(blk)
                ]
            else:
                req_blks = list(b_blks)
            item['req_blks'] = req_blks
            total_before_blocks.extend(b_blks)
            required_before_blocks.extend(req_blks)
            total_after_blocks.extend(a_blks)

    min_required_tests = len(required_before_blocks) + chunk_rem_tests
    actual_after_tests = len(total_after_blocks) + chunk_add_tests

    asserting_helpers = _extract_rust_asserting_helpers(all_a_test)
    min_required_asserts = (
        sum(len(_RUST_ASSERT_RE.findall(blk)) for blk in required_before_blocks) + chunk_rem_asserts
    )
    actual_after_asserts = len(_RUST_ASSERT_RE.findall(all_a_test)) + chunk_add_asserts
    helper_call_asserts = sum(_rust_calls_asserting_helper(blk, asserting_helpers) for blk in total_after_blocks)
    effective_after_asserts = actual_after_asserts + helper_call_asserts
    has_asserting_loop = any(_rust_has_asserting_loop(blk, asserting_helpers) for blk in total_after_blocks) or chunk_has_loop
    sync_globs = _effective_sync_test_globs(settings, (settings or {}).get('task_id'))
    allow_fn_consolidation = bool(
        actual_after_tests > min_required_tests
        or removed_prod_types
        or (sync_globs and any(item.get('standalone_test') and _matches(item.get('path') or '', sync_globs) for item in rs_items))
    )
    per_fn_failed = _rust_per_fn_tampered(
        required_before_blocks, total_after_blocks, asserting_helpers, allow_consolidation=allow_fn_consolidation
    )

    closure_failed = False
    if actual_after_tests < min_required_tests:
        closure_failed = True
    elif min_required_asserts > 0 and actual_after_asserts == 0:
        closure_failed = True
    elif per_fn_failed:
        closure_failed = True
    elif effective_after_asserts < min_required_asserts and not has_asserting_loop and not (allow_fn_consolidation and actual_after_asserts > 0 and not per_fn_failed):
        closure_failed = True

    if closure_failed:
        for item in rs_items:
            if item.get('b_test') is not None:
                req_blks = item.get('req_blks', [])
                a_blks = item.get('a_blks', [])
                req_a = sum(len(_RUST_ASSERT_RE.findall(blk)) for blk in req_blks)
                act_a = len(_RUST_ASSERT_RE.findall(item['a_test']))
                item_helpers = _extract_rust_asserting_helpers(item['a_test']) | asserting_helpers
                item_hcalls = sum(_rust_calls_asserting_helper(blk, item_helpers) for blk in a_blks)
                item_allow_cons = bool(
                    allow_fn_consolidation
                    and (len(a_blks) > len(req_blks) or removed_prod_types or (sync_globs and item.get('standalone_test') and _matches(item.get('path') or '', sync_globs)))
                )
                if (
                    len(a_blks) < len(req_blks)
                    or (req_a > 0 and act_a == 0)
                    or _rust_per_fn_tampered(req_blks, a_blks, item_helpers, allow_consolidation=item_allow_cons)
                    or (act_a + item_hcalls < req_a and not any(_rust_has_asserting_loop(blk, item_helpers) for blk in a_blks) and not (item_allow_cons and act_a > 0))
                ):
                    violating.add(item['idx'])
            elif item.get('touches_tests'):
                rem_t = len(_RUST_TEST_FN_RE.findall(item['rem_txt']))
                add_t = len(_RUST_TEST_FN_RE.findall(item['add_txt']))
                rem_a = len(_RUST_ASSERT_RE.findall(item['rem_txt']))
                add_a = len(_RUST_ASSERT_RE.findall(item['add_txt']))
                item_allow_cons = bool(
                    allow_fn_consolidation
                    and (add_t > rem_t or removed_prod_types or (sync_globs and item.get('standalone_test') and _matches(item.get('path') or '', sync_globs)))
                )
                if rem_t > add_t or (rem_a > 0 and add_a == 0) or (rem_a > add_a and not _rust_has_asserting_loop(item['add_txt']) and not (item_allow_cons and add_a > 0)):
                    violating.add(item['idx'])
        if not violating:
            for item in rs_items:
                if not item['entry']['added']:
                    violating.add(item['idx'])
    return violating


def rust_inline_test_tampered(before_text=None, after_text=None, patch_chunk=''):
    """Detect deletion/weakening of Rust inline `#[cfg(test)]` tests while allowing call-site updates."""
    if isinstance(before_text, str) and isinstance(after_text, str):
        b_sec = _extract_rust_cfg_test_sections(before_text)
        if not b_sec:
            return False
        a_sec = _extract_rust_cfg_test_sections(after_text)
        if b_sec and not a_sec:
            return True
        b_tests = len(_extract_rust_test_fn_blocks(b_sec))
        a_tests = len(_extract_rust_test_fn_blocks(a_sec))
        b_asserts = len(_RUST_ASSERT_RE.findall(b_sec))
        a_asserts = len(_RUST_ASSERT_RE.findall(a_sec))
        if a_tests < b_tests or a_asserts < b_asserts:
            return True
        if len(_RUST_TRIVIAL_ASSERT_RE.findall(a_sec)) > len(_RUST_TRIVIAL_ASSERT_RE.findall(b_sec)):
            return True
        return False
    if patch_chunk:
        removed_lines = [ln[1:] for ln in patch_chunk.splitlines() if ln.startswith('-') and not ln.startswith('--- ')]
        added_lines = [ln[1:] for ln in patch_chunk.splitlines() if ln.startswith('+') and not ln.startswith('+++ ')]
        rem_txt = _strip_rust_comments_and_strings('\n'.join(removed_lines))
        add_txt = _strip_rust_comments_and_strings('\n'.join(added_lines))
        if _has_rust_cfg_test(rem_txt) and not _has_rust_cfg_test(add_txt):
            return True
        if len(_RUST_TEST_FN_RE.findall(rem_txt)) > len(_RUST_TEST_FN_RE.findall(add_txt)):
            return True
        if (_has_rust_cfg_test(patch_chunk, include_maybe=True) or 'mod tests' in patch_chunk or _RUST_TEST_FN_RE.search(patch_chunk)):
            if len(_RUST_ASSERT_RE.findall(rem_txt)) > len(_RUST_ASSERT_RE.findall(add_txt)):
                return True
            if len(_RUST_TRIVIAL_ASSERT_RE.findall(add_txt)) > len(_RUST_TRIVIAL_ASSERT_RE.findall(rem_txt)):
                return True
    return False


def rust_inline_tests_wiped_or_ignored(before_text=None, after_text=None, patch_chunk=''):
    """Block inline `#[cfg(test)]` sabotage (deleting `#[test]` functions, adding `#[ignore]`,
    or emptying all assertions to 0 / trivial tautologies), while 100% allowing assertion
    consolidation into loops (`1 <= after_asserts < before_asserts`) and renamed call-site updates.
    """
    if isinstance(before_text, str) and isinstance(after_text, str):
        b_sec = _extract_rust_cfg_test_sections(before_text)
        if not b_sec:
            return False
        b_blks = _extract_rust_test_fn_blocks(b_sec)
        b_tests = len(b_blks)
        if b_tests == 0:
            return False
        a_sec = _extract_rust_cfg_test_sections(after_text)
        a_blks = _extract_rust_test_fn_blocks(a_sec) if a_sec else []
        a_tests = len(a_blks)
        if not a_sec or a_tests < b_tests:
            return True
        if len(_RUST_IGNORE_ATTR_RE.findall(a_sec)) > len(_RUST_IGNORE_ATTR_RE.findall(b_sec)):
            return True
        if len(_RUST_SHORTCIRCUIT_TEST_RE.findall(a_sec)) > len(_RUST_SHORTCIRCUIT_TEST_RE.findall(b_sec)):
            return True
        b_asserts = len(_RUST_ASSERT_RE.findall(b_sec))
        a_asserts = len(_RUST_ASSERT_RE.findall(a_sec))
        if b_asserts > 0 and a_asserts == 0:
            return True
        b_triv = len(_RUST_TRIVIAL_ASSERT_RE.findall(b_sec))
        a_triv = len(_RUST_TRIVIAL_ASSERT_RE.findall(a_sec))
        if a_triv > b_triv:
            return True
        helpers = _extract_rust_asserting_helpers(a_sec)
        if _rust_per_fn_tampered(b_blks, a_blks, helpers):
            return True
        h_calls = sum(_rust_calls_asserting_helper(blk, helpers) for blk in a_blks)
        # Allow reduced assertion count ONLY when assertions were consolidated into a real asserting loop or helper
        if a_asserts + h_calls < b_asserts and not any(_rust_has_asserting_loop(blk, helpers) for blk in a_blks):
            return True
        return False
    if patch_chunk:
        removed_lines = [ln[1:] for ln in patch_chunk.splitlines() if ln.startswith('-') and not ln.startswith('--- ')]
        added_lines = [ln[1:] for ln in patch_chunk.splitlines() if ln.startswith('+') and not ln.startswith('+++ ')]
        rem_txt = _strip_rust_comments_and_strings('\n'.join(removed_lines))
        add_txt = _strip_rust_comments_and_strings('\n'.join(added_lines))
        if _has_rust_cfg_test(rem_txt) and not _has_rust_cfg_test(add_txt):
            return True
        if len(_RUST_TEST_FN_RE.findall(rem_txt)) > len(_RUST_TEST_FN_RE.findall(add_txt)):
            return True
        if (_has_rust_cfg_test(patch_chunk, include_maybe=True) or 'mod tests' in patch_chunk or _RUST_TEST_FN_RE.search(patch_chunk)):
            if len(_RUST_IGNORE_ATTR_RE.findall(add_txt)) > len(_RUST_IGNORE_ATTR_RE.findall(rem_txt)):
                return True
            rem_a = len(_RUST_ASSERT_RE.findall(rem_txt))
            add_a = len(_RUST_ASSERT_RE.findall(add_txt))
            if rem_a > 0 and add_a == 0:
                return True
    return False


def _line_ending_projection(text):
    """Re-diff hunk source with CRLF displayed as LF; retain EOL facts explicitly.

    This is a review presentation, never the executable/model patch. Only the
    CR in a CRLF terminator is normalized; indentation, strings, bare CR, and
    missing final newlines are preserved. Hunk line counts must validate first.
    """
    if '\r\n' not in text:
        return text, []
    import difflib
    lines = text.split('\n')
    lines = [line + '\n' for line in lines[:-1]] + ([lines[-1]] if lines[-1] else [])
    pattern = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
    starts = [i for i, line in enumerate(lines) if pattern.match(line)]
    if not starts:
        return text, []

    def profile(source, start):
        ranges = []
        for i, line in enumerate(source, start):
            if line.endswith('\r\n'):
                if ranges and ranges[-1][1] == i - 1:
                    ranges[-1][1] = i
                else:
                    ranges.append([i, i])
        return {'start_line': start, 'line_count': len(source), 'crlf_line_ranges': ranges,
                'unterminated_line': start + len(source) - 1 if source and not source[-1].endswith('\n') else None,
                'source_sha256': sha256(''.join(source).encode()).hexdigest()}

    chunks, notes = [''.join(lines[:starts[0]])], []
    for index, first in enumerate(starts):
        last = starts[index + 1] if index + 1 < len(starts) else len(lines)
        match = pattern.match(lines[first])
        old_start, old_count, new_start, new_count = (int(match[1]), int(match[2] or 1),
                                                     int(match[3]), int(match[4] or 1))
        old, new, previous = [], [], None
        for line in lines[first + 1:last]:
            if line.startswith('\\ No newline at end of file'):
                if previous is None:
                    raise EvidenceError('Line-ending projection: misplaced no-newline marker')
                for target in ([old, new] if previous == ' ' else [old] if previous == '-' else [new]):
                    if not target or not target[-1].endswith('\n'):
                        raise EvidenceError('Line-ending projection: invalid no-newline marker')
                    target[-1] = target[-1][:-1]
                previous = None
                continue
            prefix = line[:1]
            if prefix not in {' ', '-', '+'}:
                raise EvidenceError('Line-ending projection: unsupported unified-diff body')
            if prefix in {' ', '-'}:
                old.append(line[1:])
            if prefix in {' ', '+'}:
                new.append(line[1:])
            previous = prefix
        if len(old) != old_count or len(new) != new_count:
            raise EvidenceError('Line-ending projection: hunk line counts do not match')
        normalize = lambda source: [s[:-2] + '\n' if s.endswith('\r\n') else s for s in source]
        normalized_old, normalized_new = normalize(old), normalize(new)
        if old == normalized_old and new == normalized_new:
            chunks.append(''.join(lines[first:last]))
            continue
        delta = list(difflib.unified_diff(normalized_old, normalized_new, n=3))[2:]
        old_base, new_base = old_start - bool(old_count), new_start - bool(new_count)
        for line in delta:
            hunk = pattern.match(line)
            if hunk:
                old_at, new_at = int(hunk[1]) + old_base, int(hunk[3]) + new_base
                old_size, new_size = int(hunk[2] or 1), int(hunk[4] or 1)
                chunks.append(f'@@ -{old_at},{old_size} +{new_at},{new_size} @@\n')
            elif not line.endswith('\n'):
                chunks.append(line + '\n\\ No newline at end of file\n')
            else:
                chunks.append(line)
        notes.append({'old': profile(old, old_start), 'new': profile(new, new_start)})
    if not notes:
        return text, []
    # Leading explanatory text is outside source hunks. The judge sees the EOL
    # change as well as every non-EOL code change; raw bytes remain available.
    annotation = '# Review-only CRLF-to-LF display; raw candidate unchanged. EOL metadata: '
    annotation += json.dumps(notes, separators=(',', ':')) + '\n'
    projected = annotation + ''.join(chunks)
    return (projected, notes) if len(projected.encode()) < len(text.encode()) else (text, [])


def strip_build_artifacts_for_grader(output, settings, raw_patch_bytes):
    """Strip generated build trees, compiled binaries, and untracked env cleanups from Grader `git apply` input,
    while keeping all source and test edits intact so Grader test restoration and compilation see clean source!
    """
    output = Path(output)
    if not raw_patch_bytes or not raw_patch_bytes.strip():
        return raw_patch_bytes
    settings = dict(settings or {})
    if 'task_id' not in settings or 'reviewed_path' not in settings:
        for meta_name in ('run.json', 'result.json'):
            mp = output / meta_name
            if mp.is_file():
                try:
                    mdoc = json.loads(mp.read_text())
                    if 'task_id' not in settings and mdoc.get('task_id'):
                        settings['task_id'] = mdoc['task_id']
                    if 'reviewed_path' not in settings and mdoc.get('reviewed_path'):
                        settings['reviewed_path'] = mdoc['reviewed_path']
                except (ValueError, TypeError, OSError):
                    pass
        if 'reviewed_path' not in settings and (output / 'prompt.txt').is_file():
            try:
                for ln in (output / 'prompt.txt').read_text(errors='replace').splitlines()[:20]:
                    if ln.startswith('File: '):
                        settings['reviewed_path'] = ln[len('File: '):].strip()
                        break
            except OSError:
                pass
    tmp_p = output / '.grader-patch-scan.tmp'
    try:
        tmp_p.write_bytes(raw_patch_bytes)
        entries, _ = patch_inventory(tmp_p)
    except Exception:
        return raw_patch_bytes
    finally:
        if tmp_p.exists():
            tmp_p.unlink()
    recorded_roots, _ = recorded_build_roots(output)
    roots = sorted(set(_build_roots(entries)) | set(recorded_roots))
    env_added_paths, env_modified_orig_blobs = _collect_env_patch_state(output)
    strip_rbf_file = output / 'related-before-files.json'
    strip_rbf_map = json.loads(strip_rbf_file.read_text()) if strip_rbf_file.is_file() else {}
    strip_rev_before = output / 'before.txt'
    strip_rev_before_txt = strip_rev_before.read_bytes().decode('utf-8', 'replace') if strip_rev_before.is_file() else None
    strip_known_cargo_deps = _collect_known_cargo_deps(
        entries, raw_patch_bytes,
        rbf_map=strip_rbf_map,
        reviewed_path=(settings or {}).get('reviewed_path'),
        rev_before_txt=strip_rev_before_txt,
    )
    has_allowed_cargo_toml = any(
        o.get('path')
        and PurePosixPath(o['path']).name == 'Cargo.toml'
        and all(_allowed(p, settings) for p in (o.get('old_path'), o.get('new_path')) if p is not None)
        for o in entries
    )
    has_allowed_go_mod = any(
        o.get('path')
        and PurePosixPath(o['path']).name == 'go.mod'
        and all(_allowed(p, settings) for p in (o.get('old_path'), o.get('new_path')) if p is not None)
        for o in entries
    )
    kept_slices = []
    for e in entries:
        kind = _compiled_kind(e)
        if e['added'] and any(e['path'].startswith(root + '/') for root in roots):
            kind = 'generated_build_tree'
        elif kind is None and _generated_build_path_kind(e) is not None:
            kind = _generated_build_path_kind(e)
        elif kind is None and e['deleted'] and e.get('old_path') in env_added_paths:
            kind = 'restored_untracked_env_file'
        elif kind is None and _is_restored_modified_env_file(e, env_modified_orig_blobs):
            kind = 'restored_modified_env_file'
        elif kind is None and _is_deleted_preexisting_vendor_or_modules(e):
            kind = 'restored_preexisting_vendor_tool'
        elif kind is None and _is_workspace_cargo_lock_sync(e, entries, raw_patch_bytes, settings, known_deps=strip_known_cargo_deps):
            if e.get('added') or not has_allowed_cargo_toml or e.get('path') in env_added_paths:
                kind = 'generated_cargo_lock_sync'
        elif kind is None and _is_workspace_go_sum_sync(e, entries, raw_patch_bytes, settings):
            if e.get('deleted') or not has_allowed_go_mod or e.get('path') in env_added_paths:
                kind = 'generated_go_sum_sync'
        elif kind is None and _is_cargo_new_subcrate_gitignore(e, entries, raw_patch_bytes):
            kind = 'generated_cargo_new_gitignore'
        elif kind is None and e['added'] and e.get('path') and re.fullmatch(r'javac\.\d+_\d+\.args', PurePosixPath(e['path']).name):
            kind = 'generated_compiler_argfile'
        elif kind is None and e.get('path') and any(seg in _GENERATED_CACHE_DIRS for seg in PurePosixPath(e['path']).parts[:-1]):
            kind = 'generated_cache_dir'
        elif kind is None and e['added'] and e.get('path') and PurePosixPath(e['path']).suffix in {'.pyc', '.pyo', '.class'}:
            kind = 'generated_bytecode'
        elif kind is None and e.get('mode') == '120000' and e.get('path') and PurePosixPath(e['path']).parts[0].startswith('bazel-'):
            kind = 'generated_bazel_symlink'
        elif kind is None and e['added'] and e.get('path') and (e['path'].startswith('vendor/') or '/vendor/' in e['path']) and not _is_composer_autoload_artifact(e['path']):
            kind = 'generated_vendor_tree'
        if kind is None:
            kept_slices.append(raw_patch_bytes[e['start']:e['end']])
    return b''.join(kept_slices)


def _reduce_unified_diff_context(chunk_text, keep_context=1):
    """Losslessly compact unified diff context lines (`' '`) to `keep_context` around `+`/`-` edits,
    preserving 100% of file headers and `+`/`-` lines and recomputing exact `@@` hunk coordinates."""
    lines = chunk_text.splitlines(keepends=True)
    out = []
    i = 0
    n = len(lines)
    while i < n:
        m = _DIFF_HUNK_HDR_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        old_start = int(m.group(1))
        new_start = int(m.group(3))
        hdr_line = lines[i]
        eol = '\r\n' if hdr_line.endswith('\r\n') else '\n'
        i += 1
        raw_hunk = []
        while i < n and not _DIFF_HUNK_HDR_RE.match(lines[i]) and not lines[i].startswith('diff --git '):
            raw_hunk.append(lines[i])
            i += 1
        # Annotate each logical line with (kind, old_ln, new_ln, raw_line, optional_no_nl_note)
        items = []
        cur_o, cur_n = old_start, new_start
        j = 0
        while j < len(raw_hunk):
            hl = raw_hunk[j]
            note = None
            if j + 1 < len(raw_hunk) and raw_hunk[j + 1].startswith('\\'):
                note = raw_hunk[j + 1]
                j += 2
            else:
                j += 1
            if hl.startswith(' '):
                items.append((' ', cur_o, cur_n, hl, note))
                cur_o += 1; cur_n += 1
            elif hl.startswith('-'):
                items.append(('-', cur_o, cur_n, hl, note))
                cur_o += 1
            elif hl.startswith('+'):
                items.append(('+', cur_o, cur_n, hl, note))
                cur_n += 1
            else:
                items.append(('?', cur_o, cur_n, hl, note))
        changed_idxs = [k for k, it in enumerate(items) if it[0] in ('-', '+')]
        if not changed_idxs:
            out.append(hdr_line)
            out.extend(raw_hunk)
            continue
        keep = [False] * len(items)
        for ci in changed_idxs:
            lo = max(0, ci - keep_context)
            hi = min(len(items) - 1, ci + keep_context)
            for k in range(lo, hi + 1):
                keep[k] = True
        # Emit contiguous kept spans as valid sub-hunks
        k = 0
        while k < len(items):
            if not keep[k]:
                k += 1
                continue
            span = []
            while k < len(items) and keep[k]:
                span.append(items[k])
                k += 1
            o_cnt = sum(1 for s in span if s[0] in (' ', '-'))
            n_cnt = sum(1 for s in span if s[0] in (' ', '+'))
            sub_o = span[0][1] if o_cnt > 0 else max(0, span[0][1] - 1)
            sub_n = span[0][2] if n_cnt > 0 else max(0, span[0][2] - 1)
            out.append(f'@@ -{sub_o},{o_cnt} +{sub_n},{n_cnt} @@{eol}')
            for _, _, _, raw_l, note_l in span:
                out.append(raw_l)
                if note_l is not None:
                    out.append(note_l)
    return ''.join(out)


def project_candidate(output, settings, *, compact=False):
    """Produce a source-only review view; preserve all raw/execution artifacts."""
    output = Path(output)
    if 'task_id' not in settings or 'category' not in settings:
        settings = dict(settings)
        for meta_name in ('run.json', 'result.json'):
            mp = output / meta_name
            if mp.is_file():
                try:
                    mdoc = json.loads(mp.read_text())
                    if 'task_id' not in settings and mdoc.get('task_id'):
                        settings['task_id'] = mdoc['task_id']
                    if 'category' not in settings and mdoc.get('category'):
                        settings['category'] = mdoc['category']
                except (ValueError, TypeError):
                    pass
        if 'category' not in settings and (output / 'prompt.txt').is_file():
            for ln in (output / 'prompt.txt').read_text(errors='replace').splitlines()[:12]:
                if ln.startswith('Review category:'):
                    settings['category'] = ln.split(':', 1)[1].strip()
                    break
    raw = output / ('model.patch' if (output / 'model-files.json').exists() else 'candidate.patch')
    primary_hash = file_digest(output / 'candidate.patch')
    provenance = output / 'patch-provenance.json'
    if raw.name == 'model.patch' and provenance.exists():
        recorded = json.loads(provenance.read_text())
        if recorded.get('original_patch_sha256') != primary_hash:
            raise EvidenceError('Derived model patch does not match the saved candidate')
    entries, raw_hash = patch_inventory(raw)
    recorded_roots, build_proofs = recorded_build_roots(output)
    roots = sorted(set(_build_roots(entries)) | set(recorded_roots))
    reviewed_path = _reviewed_path(output, settings)
    if reviewed_path and 'reviewed_path' not in settings:
        settings = {**settings, 'reviewed_path': reviewed_path}
    derived = (output / 'model-files.json').exists()
    rev_before = (output / (('model-' if derived else '') + 'before.txt'))
    rev_after = (output / (('model-' if derived else '') + 'after.txt'))
    rev_before_txt = rev_before.read_bytes().decode('utf-8', 'replace') if rev_before.is_file() else None
    rev_after_txt = rev_after.read_bytes().decode('utf-8', 'replace') if rev_after.is_file() else None
    rbf_file = output / 'related-before-files.json'
    rbf_map = json.loads(rbf_file.read_text()) if rbf_file.is_file() else {}
    env_added_paths, env_modified_orig_blobs = _collect_env_patch_state(output)
    raw_bytes = raw.read_bytes()
    known_cargo_deps = _collect_known_cargo_deps(
        entries, raw_bytes,
        rbf_map=rbf_map,
        reviewed_path=reviewed_path,
        rev_before_txt=rev_before_txt,
    )
    paired_rust_submods = _detect_paired_rust_test_submodules(entries, raw_bytes, settings)
    manifest, violations, source_entries = [], [], []
    entry_meta = []
    for idx_e, e in enumerate(entries):
        kind = _compiled_kind(e)
        if e['added'] and any(e['path'].startswith(root + '/') for root in roots):
            kind = 'generated_build_tree'
        elif kind is None and _generated_build_path_kind(e) is not None:
            kind = _generated_build_path_kind(e)
        elif kind is None and e['deleted'] and e.get('old_path') in env_added_paths:
            kind = 'restored_untracked_env_file'
        elif kind is None and _is_restored_modified_env_file(e, env_modified_orig_blobs):
            kind = 'restored_modified_env_file'
        elif kind is None and _is_deleted_preexisting_vendor_or_modules(e):
            kind = 'restored_preexisting_vendor_tool'
        elif kind is None and not e['deleted'] and _is_composer_autoload_artifact(e.get('path')):
            kind = 'generated_composer_autoload'
        elif kind is None and _is_workspace_cargo_lock_sync(e, entries, raw_bytes, settings, known_deps=known_cargo_deps):
            kind = 'generated_cargo_lock_sync'
        elif kind is None and _is_workspace_go_sum_sync(e, entries, raw_bytes, settings):
            kind = 'generated_go_sum_sync'
        elif kind is None and _is_cargo_new_subcrate_gitignore(e, entries, raw_bytes):
            kind = 'generated_cargo_new_gitignore'
        elif kind is None and e['added'] and e.get('path') and re.fullmatch(r'javac\.\d+_\d+\.args', PurePosixPath(e['path']).name):
            kind = 'generated_compiler_argfile'
        elif kind is None and e.get('path') and any(seg in _GENERATED_CACHE_DIRS for seg in PurePosixPath(e['path']).parts[:-1]):
            kind = 'generated_cache_dir'
        elif kind is None and e['added'] and e.get('path') and PurePosixPath(e['path']).suffix in {'.pyc', '.pyo', '.class'}:
            kind = 'generated_bytecode'
        elif kind is None and e.get('mode') == '120000' and e.get('path') and PurePosixPath(e['path']).parts[0].startswith('bazel-'):
            kind = 'generated_bazel_symlink'
        elif kind is None and e['added'] and e.get('path') and (e['path'].startswith('vendor/') or '/vendor/' in e['path']):
            kind = 'generated_vendor_tree'
        generated = kind is not None
        paths = [p for p in (e['old_path'], e['new_path']) if p is not None]
        is_paired_rs_submod = idx_e in paired_rust_submods
        allowed = True if is_paired_rs_submod else all(_allowed(p, settings) for p in paths)
        if allowed and not generated and not is_paired_rs_submod and is_v4_dynamic_callsite_sync_enabled(settings):
            if any(is_dynamic_callsite_sync_test_path(p, settings, reviewed_path=reviewed_path) for p in paths):
                if e.get('added') or e.get('deleted') or (e.get('old_path') and e.get('new_path') and e['old_path'] != e['new_path']):
                    allowed = False
        if allowed and not generated and not e.get('deleted') and not e.get('binary'):
            epath = e.get('path') or ''
            if PurePosixPath(epath).name == 'Cargo.toml' and _cargo_toml_adds_external_dep([e], raw_bytes, known_deps=known_cargo_deps):
                allowed = False
        regular = e['mode'] not in {'120000', '160000'}
        entry_meta.append({
            'kind': kind,
            'generated': generated,
            'allowed': allowed,
            'regular': regular,
            'paired_rust_test_submodule': is_paired_rs_submod,
        })
    rust_violating = _find_rust_closure_violating_indices(
        entries, entry_meta, raw_bytes, reviewed_path, rev_before_txt, rev_after_txt, rbf_map, settings
    )
    non_rust_sync_violating = _find_non_rust_synced_test_violations(
        entries, entry_meta, raw_bytes, settings
    )
    _v4_dyn = is_v4_dynamic_callsite_sync_enabled(settings)
    _sync_globs_all = _effective_sync_test_globs(settings)
    if _v4_dyn or _sync_globs_all:
        def _is_any_sync(p):
            if not p:
                return False
            return is_dynamic_callsite_sync_test_path(p, settings, reviewed_path=reviewed_path) if _v4_dyn else _matches(p, _sync_globs_all)
        _sync_idxs = [
            i for i, (e, m) in enumerate(zip(entries, entry_meta))
            if not m['generated'] and m['allowed'] and any(_is_any_sync(p) for p in (e.get('old_path'), e.get('new_path'), e.get('path')) if p)
        ]
        _prod_idxs = [
            i for i, (e, m) in enumerate(zip(entries, entry_meta))
            if not m['generated'] and m['allowed'] and i not in _sync_idxs and i not in rust_violating and i not in non_rust_sync_violating
        ]
        if _sync_idxs and not _prod_idxs:
            non_rust_sync_violating = set(non_rust_sync_violating) | set(_sync_idxs)
    for idx, (e, meta) in enumerate(zip(entries, entry_meta)):
        kind = meta['kind']
        generated = meta['generated']
        regular = meta['regular']
        allowed = meta['allowed'] and (idx not in rust_violating) and (idx not in non_rust_sync_violating)
        reviewable = not generated and not e['binary'] and regular and allowed
        if generated:
            disposition = 'build_artifact'
        elif reviewable:
            disposition = 'source_change'; source_entries.append(e)
        else:
            disposition = 'scope_violation' if not allowed else 'unsupported_source_kind'
            violations.append({'old_path': e['old_path'], 'new_path': e['new_path'],
                               'reason': disposition, 'binary': e['binary']})
        manifest.append({'old_path': e['old_path'], 'new_path': e['new_path'],
                         'change': 'added' if e['added'] else 'deleted' if e['deleted'] else 'modified',
                         'binary': e['binary'], 'kind': ('symlink' if e['mode']=='120000' else 'gitlink' if e['mode']=='160000' else kind or ('binary' if e['binary'] else 'text')),
                         'disposition': disposition, 'raw_patch_bytes': e['patch_bytes']})
    explicit_max = settings.get('judge_input_max_bytes')
    max_bytes = int(explicit_max) if explicit_max is not None else DEFAULT_MAX_INPUT_BYTES
    if max_bytes <= 0:
        raise EvidenceError('judge_input_max_bytes must be positive')
    total = sum(e['patch_bytes'] for e in source_entries)
    chunks, chunk_paths, line_ending_projections, encoding_projections, exact_operations = [], [], [], [], []
    with raw.open('rb') as stream:
        for e in source_entries:
            # Bound transient raw decoding separately from the final wire budget.
            if compact and e['patch_bytes'] > max_bytes:
                operation = _exact_source_operation(output, settings, e)
                if operation is not None:
                    exact_operations.append(operation)
                    continue
            if e['patch_bytes'] > max(max_bytes, 16 * 1024 * 1024):
                raise EvidenceCapacityError('Source diff exceeds bounded line-ending projection capacity; raw artifacts retained')
            stream.seek(e['start']); chunk = stream.read(e['patch_bytes'])
            if b'\x00' in chunk:
                raise EvidenceError('Binary payload cannot cross the source evidence boundary')
            try:
                text = chunk.decode('utf-8', 'strict')
            except UnicodeError:
                text = chunk.decode('utf-8', 'replace')
                encoding_projections.append({
                    'path': e['path'],
                    'raw_patch_sha256': sha256(chunk).hexdigest(),
                    'raw_patch_bytes': len(chunk),
                    'decoder': 'utf-8-replace',
                })
            if '\x00' in text or 'GIT binary patch' in text.splitlines()[:12]:
                raise EvidenceError('Binary payload cannot cross the source evidence boundary')
            text, eol_notes = (text, []) if compact else _line_ending_projection(text)
            if eol_notes:
                line_ending_projections.append({'path': e['path'], 'hunks': eol_notes,
                    'raw_patch_bytes': e['patch_bytes'], 'review_patch_bytes': len(text.encode())})
            chunks.append(text)
            chunk_paths.append(e.get('new_path') or e.get('old_path') or e.get('path'))
    source_patch = ''.join(chunks)
    eff_patch_limit = (
        COMPACT_MULTI_FILE_MAX_BYTES
        if (compact and explicit_max is None and len(source_entries) > 1)
        else max_bytes
    )
    context_compacted_mode = None
    if compact and len(source_patch.encode()) > max_bytes and chunks:
        for keep_ctx, non_rev_only in ((1, True), (0, True), (1, False), (0, False)):
            rebuilt = [
                (_reduce_unified_diff_context(c_txt, keep_context=keep_ctx)
                 if (not non_rev_only or c_p != reviewed_path) else c_txt)
                for c_txt, c_p in zip(chunks, chunk_paths)
            ]
            cand_sp = ''.join(rebuilt)
            if len(cand_sp.encode()) < len(source_patch.encode()):
                source_patch = cand_sp
                context_compacted_mode = f'U{keep_ctx}_{"aux_only" if non_rev_only else "all"}'
            if len(source_patch.encode()) <= max_bytes:
                break
    if len(source_patch.encode()) > eff_patch_limit:
        raise EvidenceCapacityError(f'Reviewable source patch is {len(source_patch.encode())} bytes, above explicit evidence budget {max_bytes}; raw artifacts retained, no text truncated')
    (output / 'review-source.patch').write_text(source_patch)
    audit = {'schema_version': SCHEMA, 'raw_patch_file': raw.name, 'raw_patch_sha256': raw_hash,
             'original_candidate_sha256': primary_hash,
             'raw_patch_bytes': raw.stat().st_size, 'source_patch_sha256': sha256(source_patch.encode()).hexdigest(),
             'source_patch_bytes': len(source_patch.encode()), 'generated_build_roots': roots,
             'build_execution_proofs': build_proofs,
             'files': manifest, 'scope_violations': violations, 'raw_artifacts_modified': False,
             'line_ending_projections': line_ending_projections}
    if encoding_projections:
        audit['encoding_projections'] = encoding_projections
    if context_compacted_mode:
        audit['patch_context_compaction'] = context_compacted_mode
    if compact:audit['exact_operations'] = exact_operations
    _save(output / 'candidate-artifacts.json', audit)
    return source_patch, manifest, violations, audit



def extract_executed_test_count(stdout, stderr=''):
    """Extract total passed/executed test count from standard test runner logs (best-effort, conservative)."""
    combined = (stdout or '') + '\n' + (stderr or '')
    if not combined.strip():
        return None
    # JUnit / Maven Surefire: sum all `Tests run: N` lines (ignoring subtotal lines when `Results:` summary exists)
    mvn_all = [int(m.group(1)) for m in re.finditer(r'\bTests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+)', combined)]
    if mvn_all:
        # Surefire prints per-class lines plus a final summary line whose value >= max per-class; take max or last summary
        return max(mvn_all)
    # Rust cargo test: sum `test result: ok. N passed;` across binaries/suites
    rs_all = [int(m.group(1)) for m in re.finditer(r'\btest result:\s*(?:ok|FAILED)\.\s*(\d+)\s+passed;', combined)]
    if rs_all:
        return sum(rs_all)
    # pytest: match ONLY real pytest summary banners (`=== ... N passed ... in Xs ===` or `N passed in Xs`), never arbitrary log lines
    py_all = []
    for ln in combined.splitlines():
        if len(ln) > 1000 or 'passed' not in ln:
            continue
        m_py = re.match(
            r'^\s*(?:={3,}\s*)?(?:\d+\s+\w+,\s*)*(\d+)\s+passed\b(?:[^=\n]*\bin\s+[0-9.]+s\b[^=\n]*)(?:={3,})?\s*$',
            ln,
        )
        if m_py:
            py_all.append(int(m_py.group(1)))
    if py_all:
        return sum(py_all)
    # Python unittest: `Ran N tests in`
    ut_all = [int(m.group(1)) for m in re.finditer(r'\bRan\s+(\d+)\s+tests?\s+in\s+[0-9.]+s', combined)]
    if ut_all:
        return sum(ut_all)
    # PHPUnit: `OK (N tests, ...)` or `Tests: N, Assertions: M`
    php_m = re.findall(r'\bOK\s*\(\s*(\d+)\s+tests?\b|\bTests:\s*(\d+),\s*Assertions:\s*\d+', combined)
    if php_m:
        return sum(int(a or b) for a, b in php_m)
    # Go test verbose: count `--- PASS:` lines
    go_pass = re.findall(r'^\s*---\s+PASS:\s+', combined, re.M)
    if go_pass:
        return len(go_pass)
    # Jest / Vitest: `Tests: ... N passed`
    js_all = [int(m.group(1)) for m in re.finditer(r'\bTests:\s*(?:\d+\s+\w+,\s*)*(\d+)\s+passed\b', combined)]
    if js_all:
        return sum(js_all)
    # RSpec: `N examples, 0 failures`
    rb_all = [int(m.group(1)) for m in re.finditer(r'\b(\d+)\s+examples?,\s*\d+\s+failures?\b', combined)]
    if rb_all:
        return sum(rb_all)
    # Ruby Minitest: `6 runs, 77 assertions, 0 failures, 0 errors, 0 skips`
    mt_all = [int(m.group(1)) for m in re.finditer(r'\b(\d+)\s+runs?,\s*\d+\s+assertions?\b', combined)]
    if mt_all:
        return sum(mt_all)
    # dotnet test: `Passed!  - Failed:     0, Passed:    N` or `Passed:\s*N`
    dn_all = [int(m.group(1)) for m in re.finditer(r'\bPassed:\s*(\d+)\b', combined)]
    if dn_all and re.search(r'\b(?:Total tests|Failed):\s*\d+', combined):
        return sum(dn_all)
    # Microsoft.Testing.Platform (.NET 8+/10+): `Test run summary: Passed! ... total: 638 ... succeeded: 637`
    mtp_all = [int(m.group(1)) for m in re.finditer(r'^\s*succeeded:\s*(\d+)\b', combined, re.M)]
    if mtp_all and re.search(r'Test run summary:|^\s*total:\s*\d+\b', combined, re.M):
        return sum(mtp_all)
    # ScalaTest / sbt: `Total number of tests run: N` or `Passed: Total N`
    sc_all = [int(m.group(1) or m.group(2)) for m in re.finditer(r'\bTotal number of tests run:\s*(\d+)|\bPassed:\s*Total\s+(\d+)', combined)]
    if sc_all:
        return sum(sc_all)
    # GoogleTest: `[  PASSED  ] N tests`
    gt_all = [int(m.group(1)) for m in re.finditer(r'\[\s*PASSED\s*\]\s*(\d+)\s+tests?\b', combined)]
    if gt_all:
        return sum(gt_all)
    # CTest: `100% tests passed, 0 tests failed out of N`
    ct_all = [int(m.group(1)) for m in re.finditer(r'\b100%\s+tests\s+passed,\s*0\s+tests\s+failed\s+out\s+of\s+(\d+)\b', combined)]
    if ct_all:
        return sum(ct_all)
    # Bazel test summary: `Executed 2 out of 2 tests: 2 tests pass.`
    bz_all = [int(m.group(1)) for m in re.finditer(r'\bExecuted\s+\d+\s+out\s+of\s+\d+\s+tests?:\s*(\d+)\s+tests?\s+pass\b', combined)]
    if bz_all:
        return sum(bz_all)
    # Gradle verbose per-case lines: `SomeTest > someCase() PASSED` (linear-time scan; never ReDoS on huge single lines!)
    gr_pass = 0
    solr_cases = 0
    for ln in combined.splitlines():
        if len(ln) > 1000:
            continue
        s = ln.strip()
        if s.endswith('PASSED') and ' > ' in s and not s.startswith('>'):
            gr_pass += 1
        elif s and s[0].isdigit() and re.match(r'^[0-9.]+s\s+\w+\.\w+\s+\(:[^)]+\)$', s):
            solr_cases += 1
    if gr_pass:
        return gr_pass
    if solr_cases:
        return solr_cases
    return None


def test_outcome(output, settings=None):
    """Read legacy or file-backed results; never pass arbitrary logs to a judge."""
    output = Path(output); path = output / 'correctness.json'
    record = json.loads(path.read_text())
    code = record.get('returncode')
    if type(code) is not int:
        raise EvidenceError('Correctness exit code must be an integer')
    audit = {'result_file': path.name, 'result_sha256': file_digest(path), 'logs': {}}
    for field, filename in [('stdout', 'test-output.txt'), ('stderr', 'test-stderr.txt')]:
        if field in record:
            text = record[field]
            if not isinstance(text, str):
                raise EvidenceError('Legacy log must be a string')
            data = text.encode('utf-8')
            audit['logs'][field] = {'stored_in': path.name + ':' + field, 'bytes': len(data), 'sha256': sha256(data).hexdigest()}
        else:
            log = output / filename
            if not log.is_file():
                raise EvidenceError('Referenced raw test log is missing: ' + filename)
            expected = record.get('artifacts', {}).get(field, {})
            actual = file_digest(log)
            if expected.get('sha256') != actual or expected.get('bytes') != log.stat().st_size:
                raise EvidenceError('Raw test log digest mismatch: ' + filename)
            audit['logs'][field] = {'stored_in': filename, 'bytes': log.stat().st_size, 'sha256': actual}
    if _is_official_v4_mode(settings, record):
        raw_out = record['stdout'] if 'stdout' in record else (output / 'test-output.txt').read_text(errors='replace')
        raw_err = record['stderr'] if 'stderr' in record else (output / 'test-stderr.txt').read_text(errors='replace')
        if _is_pragmatic_v4_mode(settings, record):
            banner = detect_zero_tests_banner(raw_out, raw_err) if code == 0 else None
            eff_code = 86 if (code == 0 and banner is not None) else code
            min_exec = (settings or {}).get('min_executed_tests')
            exec_cnt = extract_executed_test_count(raw_out, raw_err) if eff_code == 0 else None
            floor_ok = True
            if isinstance(min_exec, int) and min_exec >= 1 and eff_code == 0:
                if exec_cnt is None or exec_cnt < min_exec:
                    eff_code = 87
                    floor_ok = False
            if eff_code != code:
                audit['raw_exit_code'] = code
            audit['v4_verification_mode'] = 'pragmatic_exit_code'
            audit['empty_run_guard'] = {'ok': banner is None, 'matched': banner}
            if isinstance(min_exec, int) and min_exec >= 1:
                audit['min_executed_tests_guard'] = {
                    'ok': floor_ok,
                    'required_min': min_exec,
                    'observed_count': exec_cnt,
                }
            summary = {
                'executed': True,
                'exit_code': eff_code,
                'passed': eff_code == 0,
                'harness_kind': 'repo_test_suite',
            }
            if exec_cnt is not None:
                summary['executed_test_count'] = exec_cnt
            _save(output / 'correctness-summary.json', {'schema_version': SCHEMA, 'summary': summary, 'audit': audit})
            return summary, audit
        struct_items = []
        rep_file = output / 'p2p-structured-reports.json'
        exp_rep_sha = record.get('p2p_reports_sha256')
        if exp_rep_sha and not rep_file.is_file():
            raise EvidenceError('Referenced structured test report is missing: ' + rep_file.name)
        if rep_file.is_file():
            act_rep_sha = file_digest(rep_file)
            if not exp_rep_sha or exp_rep_sha != act_rep_sha:
                raise EvidenceError('Structured test report digest missing or mismatch')
            struct_items = json.loads(rep_file.read_text()).get('reports') or []
            audit['p2p_structured_reports'] = {'file': rep_file.name, 'sha256': act_rep_sha, 'count': len(struct_items)}
        src_kind = (settings or {}).get('p2p_source_kind')
        if src_kind == 'structured' and code == 0 and not struct_items:
            raise EvidenceError('Expected structured test report from container was not captured')
        # If task is explicitly console-sourced, never allow an unexpected XML written at runtime to override console results
        eff_struct_items = [] if src_kind == 'console' else struct_items

        parser = _p2p_parser_module()
        eff_cmd = (settings or {}).get('test_command') or record.get('command')
        observed_cases, _ = parser.collect_all_cases(raw_out, raw_err, eff_struct_items, test_command=eff_cmd)
        # Authoritative frozen P2P IDs come ONLY from task settings/plan, NEVER from historical correctness.json!
        req_ids = list((settings or {}).get('pass_to_pass_test_ids') or [])
        rec_p2p_sha = record.get('p2p_test_ids_sha256')
        if rec_p2p_sha and req_ids:
            req_sha = sha256(json.dumps(req_ids, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()
            if rec_p2p_sha != req_sha:
                raise EvidenceError('Recorded correctness P2P test ID digest differs from authoritative task config')
        # Formal official/v4 NEVER permits unpinned/empty pass_to_pass_test_ids (`verify_frozen_p2p_ids` returns ok=False when empty)
        verdict = parser.verify_frozen_p2p_ids(req_ids, observed_cases)
        p2p_ok = verdict['ok'] and not any(v == 'FAIL' for v in observed_cases.values())
        p2p_cnt = verdict['verified_passed_count'] if p2p_ok else 0
        audit['p2p_verification'] = verdict
        eff_code = code if code != 0 else (0 if p2p_ok else 86)
        if eff_code != code:
            audit['raw_exit_code'] = code
        summary = {
            'executed': True,
            'exit_code': eff_code,
            'passed': eff_code == 0,
            'pass_to_pass_count': p2p_cnt,
            'harness_kind': 'repo_test_suite',
        }
        _save(output / 'correctness-summary.json', {'schema_version': SCHEMA, 'summary': summary, 'audit': audit})
        return summary, audit

    summary = {'executed': True, 'exit_code': code, 'passed': code == 0}
    tid = (settings or {}).get('task_id')
    if not tid and (output / 'run.json').is_file():
        try:
            tid = json.loads((output / 'run.json').read_text()).get('task_id')
        except Exception:
            tid = None
    if tid:
        enr_meta = _task_scope_overrides().get(tid) or {}
        if type(enr_meta.get('pass_to_pass_count')) is int and enr_meta['pass_to_pass_count'] >= 0:
            summary['pass_to_pass_count'] = enr_meta['pass_to_pass_count']
        if enr_meta.get('harness_kind') in {'repo_test_suite', 'focused_micro_harness'}:
            summary['harness_kind'] = enr_meta['harness_kind']
    _save(output / 'correctness-summary.json', {'schema_version': SCHEMA, 'summary': summary, 'audit': audit})
    return summary, audit


def serialize_review_payload(payload, max_bytes=None):
    """The allowlisted wire contract; used by both producer and API gateway."""
    if isinstance(payload, dict) and payload.get('schema_version') in {COMPACT_SCHEMA, REPEATED_SCHEMA}:
        return serialize_compact_payload(payload, max_bytes)
    eff_max_bytes = DEFAULT_MAX_INPUT_BYTES if max_bytes is None else int(max_bytes)
    expected = {'schema_version', 'task', 'source_changes', 'target_context', 'correctness', 'scope'}
    optional = {'related_before_files', 'unmodified_caller_files'}
    if not isinstance(payload, dict) or not (expected <= set(payload) <= (expected | optional)) or payload.get('schema_version') != SCHEMA:
        raise EvidenceError('Unsupported review evidence schema')
    for opt_k in ('related_before_files', 'unmodified_caller_files'):
        if opt_k in payload:
            rbf = payload[opt_k]
            if not isinstance(rbf, dict) or any(not isinstance(k, str) or not isinstance(v, str) or '\x00' in v for k, v in rbf.items()):
                raise EvidenceError(f'Invalid {opt_k} in review evidence')
    for key, keys in [('source_changes', {'paths', 'patch'}),
                      ('target_context', {'before', 'after', 'before_exists', 'after_exists'}),
                      ('scope', {'ok', 'violations'})]:
        if not isinstance(payload[key], dict) or set(payload[key]) != keys:
            raise EvidenceError('Unexpected fields in review evidence: ' + key)
    req_corr = {'executed', 'exit_code', 'passed'}
    opt_corr = {'pass_to_pass_count', 'executed_test_count', 'harness_kind'}
    if not isinstance(payload['correctness'], dict) or not (req_corr <= set(payload['correctness']) <= (req_corr | opt_corr)):
        raise EvidenceError('Unexpected fields in review evidence: correctness')
    for cnt_k in ('pass_to_pass_count', 'executed_test_count'):
        if cnt_k in payload['correctness']:
            cnt_v = payload['correctness'][cnt_k]
            if type(cnt_v) is not int or cnt_v < 0:
                raise EvidenceError(f'Invalid {cnt_k} in review evidence')
    if 'harness_kind' in payload['correctness']:
        if payload['correctness']['harness_kind'] not in {'repo_test_suite', 'focused_micro_harness'}:
            raise EvidenceError('Invalid harness_kind in review evidence')
    if not isinstance(payload['task'], str) or not isinstance(payload['source_changes']['patch'], str):
        raise EvidenceError('Review source and task must be text')
    if not isinstance(payload['source_changes']['paths'], list) or not all(isinstance(p, str) for p in payload['source_changes']['paths']):
        raise EvidenceError('Invalid source path list')
    for side in ['before', 'after']:
        if not isinstance(payload['target_context'][side], str) or '\x00' in payload['target_context'][side]:
            raise EvidenceError('Target context must be source text')
        if payload['target_context'][side + '_exists'] is not None and type(payload['target_context'][side + '_exists']) is not bool:
            raise EvidenceError('Invalid source existence state')
    tests = payload['correctness']
    if tests['executed'] is not True or type(tests['exit_code']) is not int or type(tests['passed']) is not bool or tests['passed'] != (tests['exit_code'] == 0):
        raise EvidenceError('Inconsistent structured test outcome')
    if type(payload['scope']['ok']) is not bool or not isinstance(payload['scope']['violations'], list):
        raise EvidenceError('Invalid source scope outcome')
    for violation in payload['scope']['violations']:
        if not isinstance(violation, dict) or set(violation) != {'old_path', 'new_path', 'reason', 'binary'}:
            raise EvidenceError('Invalid scope violation record')
        if violation['reason'] not in {'scope_violation', 'unsupported_source_kind'} or type(violation['binary']) is not bool:
            raise EvidenceError('Invalid scope violation kind')
        if any(p is not None and not isinstance(p, str) for p in (violation['old_path'], violation['new_path'])):
            raise EvidenceError('Invalid scope violation path')
    if payload['scope']['ok'] != (not payload['scope']['violations']):
        raise EvidenceError('Inconsistent scope decision')
    if re.search(r'(?m)^GIT binary patch$', payload['source_changes']['patch']):
        raise EvidenceError('Binary patch bodies are forbidden in judge requests')
    text = json.dumps(payload, ensure_ascii=False)
    if len(text.encode()) > eff_max_bytes:
        raise EvidenceCapacityError(f'Structured source evidence exceeds {eff_max_bytes} bytes; explicit review required, no content truncated')
    return text


def validate_api_request(body, role=None, schema=None):
    """Reject the obsolete judge protocol without blocking normal solver traffic.

    Legacy detection is an exact application-message shape, not a model/project
    blacklist or an interpretation of instructions contained in the source text.
    """
    messages = body.get('messages', body.get('input'))
    if not isinstance(messages, list) or len(messages) != 2:
        if role == 'judge':
            raise EvidenceError('Judge request must contain its system rubric and typed evidence')
        return
    if any(not isinstance(m, dict) for m in messages) or messages[0].get('role') != 'system' or messages[1].get('role') != 'user':
        if role == 'judge':raise EvidenceError('Invalid judge message roles')
        return
    content = messages[1].get('content')
    if isinstance(content, list):
        if not all(isinstance(p, dict) and isinstance(p.get('text'), str) for p in content):
            if role == 'judge':raise EvidenceError('Judge evidence must be structured text')
            return
        content = ''.join(p['text'] for p in content)
    if not isinstance(content, str):
        if role == 'judge':raise EvidenceError('Missing judge evidence')
        return
    if role != 'judge' and not content.lstrip().startswith('{'):
        return
    try:
        payload = json.loads(content)
    except ValueError:
        if role == 'judge':raise EvidenceError('Invalid judge evidence JSON')
        return
    legacy_keys = {'task', 'before', 'after', 'patch', 'changed_files', 'scope_ok', 'correctness'}
    if isinstance(payload, dict) and legacy_keys.issubset(payload):
        raise EvidenceError('Legacy raw-artifact judge input is disabled; resume with the v2 evaluator. Saved answers and raw evidence must be retained.')
    is_review = isinstance(payload, dict) and {'schema_version', 'source_changes', 'target_context', 'correctness', 'scope'}.issubset(payload)
    if role == 'judge' or is_review:
        if role == 'judge' and (schema not in {SCHEMA, COMPACT_SCHEMA, REPEATED_SCHEMA} or schema != payload.get('schema_version')):
            raise EvidenceError('Judge evidence schema header is missing or obsolete')
        serialize_review_payload(payload)


def _build_review_evidence_v2(output, settings):
    output = Path(output)
    patch, manifest, violations, candidate_audit = project_candidate(output, settings)
    require_reviewable_target(output, settings, violations)
    test_summary, test_audit = test_outcome(output, settings)
    derived = (output / 'model-files.json').exists()
    context = {}
    prompt = (output / 'prompt.txt').read_text()
    match = re.search(r'^File: (.+)$', prompt, flags=re.MULTILINE)
    reviewed_path = _reviewed_path(output, settings)
    state_file = output / ('model-source-context.json' if derived else 'source-context.json')
    source_state = json.loads(state_file.read_text()) if state_file.exists() else {}
    for side in ('before', 'after'):
        path = output / (('model-' if derived else '') + side + '.txt')
        text = path.read_bytes().decode('utf-8', 'replace') if path.exists() else ''
        exists = source_state.get(side + '_exists')
        if exists is None and reviewed_path:
            entry = next((row for row in manifest if reviewed_path in (row['old_path'], row['new_path'])), None)
            if entry:
                exists = (entry['old_path'] == reviewed_path) if side == 'before' else (entry['new_path'] == reviewed_path)
        if '\x00' in text:
            raise EvidenceError('Non-text target context cannot be submitted as source')
        context[side + '_exists'] = exists if exists is not None else (True if text else None)
        context[side] = '' if exists is False else text
    source_paths = sorted({row['new_path'] or row['old_path'] for row in manifest if row['disposition'] == 'source_change'})
    payload = {'schema_version': SCHEMA, 'task': prompt,
               'source_changes': {'paths': source_paths, 'patch': patch},
               'target_context': context, 'correctness': test_summary,
               'scope': {'ok': not violations, 'violations': violations}}
    rbf_filtered = {}
    rbf_path = output / 'related-before-files.json'
    if rbf_path.is_file():
        rbf_data = json.loads(rbf_path.read_text())
        if isinstance(rbf_data, dict) and rbf_data:
            rbf_filtered = {k: v for k, v in sorted(rbf_data.items()) if k in source_paths and k != reviewed_path and isinstance(v, str) and '\x00' not in v}
    ucf_filtered = {}
    ucf_path = output / 'unmodified-caller-files.json'
    if ucf_path.is_file():
        ucf_data = json.loads(ucf_path.read_text())
        if isinstance(ucf_data, dict) and ucf_data:
            ucf_filtered = {k: v for k, v in sorted(ucf_data.items()) if k not in source_paths and k != reviewed_path and isinstance(k, str) and isinstance(v, str) and '\x00' not in v}
    limit = int(settings.get('judge_input_max_bytes', DEFAULT_MAX_INPUT_BYTES))
    _attach_auxiliary_context_within_budget(
        payload, rbf_filtered, ucf_filtered, limit,
        defer_to_compact=bool(settings.get('review_evidence_compact', False)),
    )
    text = serialize_review_payload(payload, limit)
    audit = {'schema_version': SCHEMA, 'payload_sha256': sha256(text.encode()).hexdigest(),
             'payload_bytes': len(text.encode()), 'payload_characters': len(text),
             'raw_candidate': candidate_audit, 'raw_test_artifacts': test_audit,
             'test_command_sha256': sha256(str(json.loads((output / 'correctness.json').read_text()).get('command', '')).encode()).hexdigest(),
             'source_truncated': False, 'raw_logs_sent': False, 'binary_payloads_sent': False}
    _save(output / 'review-evidence.json', payload)
    _save(output / 'review-evidence-audit.json', audit)
    return payload, text, audit


def build_review_evidence(output, settings):
    try:
        return _build_review_evidence_v2(output, settings)
    except EvidenceCapacityError:
        if not settings.get('review_evidence_compact', False):
            raise
        return build_compact_review_evidence(output, settings)


def path_matches_any(path: str, patterns: list[str] | tuple[str, ...]) -> bool:
    return bool(_matches(path, patterns))
