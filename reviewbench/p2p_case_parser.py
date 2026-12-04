"""Deterministic per-test-case ID & status parser for ReviewBench Official v4 PASS_TO_PASS verification.

Design invariants:
1. Single authoritative source: when structured reports (JUnit XML, TRX, CTest LastTest.log, RSpec JSON,
   Mocha JSON, Erlang CommonTest suite.log) yield >= 1 cases, structured reports are authoritative and
   never merged with console representations of the same runner (preventing `virtual_ecosystem#912`
   22 -> 44 duplication).
2. Strict case-vs-suite granularity: ONLY individual test cases enter the returned `cases` map.
   Suite-level summary rows (`PASS foo.spec.tsx`, Vitest `✓ foo.test.ts (7 tests) 19767ms`,
   `Test run Suite finished`, `//pkg:target PASSED`, Cypress spec summary table rows) NEVER enter `cases`.
3. Canonical identity across structured reports and console crash tracking:
   - GTest `[ RUN ]` / `[ OK ]` / `[ FAILED ]` canonicalizes `Suite.Case` -> `Suite::Case` to match JUnit XML.
   - Mocha preserves full indentation-derived `describe` ancestry and parses numbered `1) <title>` failures.
   - MUnit tracks emitted suite headers (`sbt::<suite>::<case>`) and strips ScalaTest trailing durations.
   - Cargo handles both single-line, `- should panic`, and split `--nocapture` output.
   - DuckDB parses duration-bearing completion rows per invocation and ignores final progress-only rows.
4. Ambiguous `✓ / ✔ / ✖` lines (`MOCHA_VITEST_CHECK_RE`) are strictly gated to JS/TS/PHP-testdox commands
   with an authoritative runner summary line, blocking setup noise like `✓ dependencies prepared`.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any

ANSI_ESCAPE_RE = re.compile(r"\x1b(?:\[[0-9;?]*[A-Za-z]|\([A-Za-z])")
TRAILING_DURATION_RE = re.compile(r"\s+\(?\d+(?:\.\d+)?\s*(?:ms|s|m|ns|µs|us)\)?\s*$")
ZERO_TESTS_BANNER_RE = re.compile(
    r"(?:\bcollected\s+0\s+items\b|\bno\s+tests\s+ran\b|\bNo\s+tests\s+found\b|\b0\s+examples,\s*0\s+failures\b|\b0\s+specs,\s*0\s+failures\b)",
    re.I,
)
JS_OR_TESTDOX_CMD_RE = re.compile(
    r"(?:\b(?:vitest|jest|mocha|jasmine|yarn|npm|pnpm|npx|bun|node|deno|qunit|cypress)\b|react-scripts|vue-cli-service|ng\s+test|phpunit.*--testdox|\.sh\b)",
    re.I,
)
JS_SUMMARY_PROOF_RE = re.compile(
    r"(?:\bTests:?\s+\d+\s+(?:passed|failed)\b|\bTest\s+Files\s+\d+\s+(?:passed|failed)\b|\b\d+\s+(?:passing|failing)\s*(?:\(|$)|\bTest\s+Suites:\s+\d+|\bOK\s*\(\d+\s+tests?)",
    re.I,
)


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text or "")


def _merge_status(dest: dict[str, str], case_id: str, status: str) -> None:
    cid = case_id.strip()
    if not cid or len(cid) > 1024:
        return
    prev = dest.get(cid)
    if prev == "FAIL":
        return
    if status == "FAIL":
        dest[cid] = "FAIL"
    elif status == "PASS":
        dest[cid] = "PASS"
    elif prev is None:
        dest[cid] = status


def canonical_gtest_id(raw_id: str) -> str:
    """Convert GTest console `Suite.Case` (including parameterized `Inst/Suite.Case/Param`) to JUnit `Suite::Case`."""
    s = raw_id.strip()
    if "::" in s:
        return s
    m = re.match(r"^([^./]+(?:/[^./]+)*)\.(.+)$", s)
    if m:
        return f"{m.group(1)}::{m.group(2)}"
    return s


def parse_junit_or_trx_xml_text(xml_text: str, out: dict[str, str]) -> int:
    count = 0
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return 0

    tag_local = root.tag.rsplit("}", 1)[-1]
    if tag_local == "TestRun" or root.findall(".//{*}UnitTestResult"):
        for ur in root.iter():
            if ur.tag.rsplit("}", 1)[-1] == "UnitTestResult":
                tname = (ur.attrib.get("testName") or "").strip()
                outcome = (ur.attrib.get("outcome") or "").strip().lower()
                if not tname:
                    continue
                if outcome == "passed":
                    _merge_status(out, f"trx::{tname}", "PASS")
                elif outcome in {"failed", "error", "timeout", "aborted"}:
                    _merge_status(out, f"trx::{tname}", "FAIL")
                else:
                    _merge_status(out, f"trx::{tname}", "SKIP")
                count += 1
        return count

    if tag_local not in {"testsuites", "testsuite"}:
        return 0

    for parent in root.iter():
        p_local = parent.tag.rsplit("}", 1)[-1]
        suite_name = (parent.attrib.get("name") or "").strip() if p_local == "testsuite" else ""
        for tc in list(parent):
            if tc.tag.rsplit("}", 1)[-1] != "testcase":
                continue
            cname = (tc.attrib.get("classname") or suite_name or "").strip()
            name = (tc.attrib.get("name") or "").strip()
            if not name:
                continue
            status_attr = (tc.attrib.get("status") or "").strip().lower()
            result_attr = (tc.attrib.get("result") or "").strip().lower()
            child_tags = {ch.tag.rsplit("}", 1)[-1].lower() for ch in list(tc)}
            cid = f"{cname}::{name}" if cname and cname != name else name
            if "failure" in child_tags or "error" in child_tags or result_attr in {"failed", "error"}:
                _merge_status(out, cid, "FAIL")
            elif "skipped" in child_tags or status_attr == "notrun" or result_attr in {"skipped", "ignored"}:
                _merge_status(out, cid, "SKIP")
            else:
                _merge_status(out, cid, "PASS")
            count += 1
    return count


def parse_ctest_last_test_log(log_text: str, out: dict[str, str]) -> int:
    count = 0
    cur_name = ""
    for raw_ln in log_text.splitlines():
        m_start = re.match(r"^\d+/\d+\s+Testing:\s+(.+?)\s*$", raw_ln)
        if m_start:
            cur_name = m_start.group(1).strip()
            continue
        if cur_name:
            if raw_ln.strip() == "Test Passed.":
                _merge_status(out, f"ctest::{cur_name}", "PASS")
                cur_name = ""
                count += 1
            elif "Test Failed." in raw_ln or "***Failed" in raw_ln or "***Exception" in raw_ln:
                _merge_status(out, f"ctest::{cur_name}", "FAIL")
                cur_name = ""
                count += 1
            elif "***Not Run" in raw_ln or "Test Skipped" in raw_ln:
                _merge_status(out, f"ctest::{cur_name}", "SKIP")
                cur_name = ""
                count += 1
    return count


def parse_rspec_json_text(json_text: str, out: dict[str, str]) -> int:
    try:
        doc = json.loads(json_text)
    except Exception:
        return 0
    if not isinstance(doc, dict) or not isinstance(doc.get("examples"), list):
        return 0
    count = 0
    for ex in doc["examples"]:
        if not isinstance(ex, dict):
            continue
        cid = (ex.get("id") or ex.get("full_description") or "").strip()
        st = (ex.get("status") or "").strip().lower()
        if not cid or not st:
            continue
        if st == "passed":
            _merge_status(out, f"rspec::{cid}", "PASS")
        elif st == "failed":
            _merge_status(out, f"rspec::{cid}", "FAIL")
        else:
            _merge_status(out, f"rspec::{cid}", "SKIP")
        count += 1
    return count


def parse_mocha_json_text(json_text: str, out: dict[str, str]) -> int:
    """Parse Mocha `--reporter json` documents (standalone file or embedded stdout JSON block)."""
    doc = None
    try:
        doc = json.loads(json_text)
    except Exception:
        idx = json_text.rfind('{\n  "stats":')
        if idx == -1:
            idx = json_text.rfind('{"stats":')
        if idx != -1:
            try:
                doc = json.loads(json_text[idx:])
            except Exception:
                doc = None
    if not isinstance(doc, dict) or not isinstance(doc.get("stats"), dict):
        return 0
    if not any(isinstance(doc.get(k), list) for k in ("passes", "failures", "pending")):
        return 0
    count = 0
    for key, status in (("passes", "PASS"), ("failures", "FAIL"), ("pending", "SKIP")):
        items = doc.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            title = (item.get("fullTitle") or item.get("title") or "").strip()
            fpath = (item.get("file") or "").strip()
            if fpath.startswith("/workspace/"):
                fpath = fpath[len("/workspace/"):]
            if not title:
                continue
            cid = f"mocha::{fpath}::{title}" if fpath else f"mocha::{title}"
            _merge_status(out, cid, status)
            count += 1
    return count


def parse_erlang_ct_suite_log(log_text: str, out: dict[str, str]) -> int:
    count = 0
    cur_case = ""
    for raw_ln in log_text.splitlines():
        if raw_ln.startswith("=case "):
            cur_case = raw_ln.split(None, 1)[1].strip() if len(raw_ln.split(None, 1)) > 1 else ""
        elif cur_case and raw_ln.startswith("=result "):
            res = raw_ln.split(None, 1)[1].strip().lower() if len(raw_ln.split(None, 1)) > 1 else ""
            if not cur_case.endswith((":init_per_suite", ":end_per_suite", ":init_per_group", ":end_per_group")):
                if res == "ok":
                    _merge_status(out, f"ct::{cur_case}", "PASS")
                    count += 1
                elif "skip" in res:
                    _merge_status(out, f"ct::{cur_case}", "SKIP")
                    count += 1
                else:
                    _merge_status(out, f"ct::{cur_case}", "FAIL")
                    count += 1
            cur_case = ""
    return count


PYTEST_LINE_RE = re.compile(
    r"^(\S+::\S+(?:\[[^\r\n]+\])?)\s+(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)(?:\s+\[\s*\d+%\])?\s*$"
)
PYTEST_SUMMARY_FAIL_RE = re.compile(r"^(FAILED|ERROR)\s+(\S+::\S+)")
CARGO_TEST_RE = re.compile(r"^test\s+(\S+)(?:\s+-\s+should\s+panic)?\s+\.\.\.\s+(ok|FAILED|ignored)\b")
CARGO_START_RE = re.compile(r"^test\s+(\S+)(?:\s+-\s+should\s+panic)?\s+\.\.\.(?:\s+(?!(?:ok|FAILED|ignored)\b).*)?$")
CARGO_END_RE = re.compile(r"^(ok|FAILED|ignored)\s*$")
GO_TEST_RE = re.compile(r"^\s*---\s+(PASS|FAIL|SKIP):\s+(\S+)\s+\(")
GTEST_RUN_RE = re.compile(r"^\[\s*RUN\s*\]\s+(\S+\.\S+)\s*$")
GTEST_RE = re.compile(r"^\[\s*(OK|FAILED|SKIPPED)\s*\]\s+(\S+\.\S+?)(?:\s+\(\d+(?:\.\d+)?\s*m?s\))?\s*$")
CTEST_CONSOLE_RE = re.compile(
    r"^\s*\d+/\d+\s+Test\s+#\d+:\s+(\S+)\s+\.+\s*(\*\*\*Failed|\*\*\*Exception:[^\r\n]+|\*\*\*Not Run[^\r\n]*|Passed)\b"
)
CTEST_START_RE = re.compile(r"^\s*Start\s+\d+:\s+(\S+)\s*$")
UNITTEST_PY_RE = re.compile(r"^([A-Za-z0-9_]+)\s+\(([A-Za-z0-9_.]+)\)\s+\.\.\.\s+(ok|FAIL|ERROR|skipped)\b")
CPYTHON_REGRTEST_RE = re.compile(
    r"^(?:\d+:\d+:\d+(?:\s+load\s+avg:\s*[0-9.]+)?\s+)?\[\s*\d+/\d+(?:/\d+)?\]\s+(test_[A-Za-z0-9_.]+)\s+(passed|failed|skipped)\b"
)
MINITEST_VERBOSE_RE = re.compile(r"^([A-Za-z0-9_:]+#[A-Za-z0-9_?!=-]+)\s*=\s*[0-9.]+\s*s\s*=\s*([.FESN])\s*$")
DOTNET_CONSOLE_RE = re.compile(r"^\s*(Passed|Failed|Skipped)\s+([A-Za-z0-9_.<>`+\[\], -]+?)\s+\[<")
SWIFT_TEST_RE = re.compile(r"^Test Case '([^']+)'\s+(passed|failed|skipped)\b")
CLICKHOUSE_STATELESS_RE = re.compile(r"^(\d{5}_[A-Za-z0-9_]+):\s+\[\s*(OK|FAIL|SKIPPED)\s*\]")
CLICKHOUSE_PERF_RE = re.compile(r"^median\t(\d+)\t([0-9.eE+-]+)\s*$")
DUCKDB_DONE_RE = re.compile(r"^\[(\d+)/(\d+)\]\s+\(\d+%\):\s+(\S+)\s+[0-9.]+\s*s:\s+(\S+)\s*$")
DUCKDB_PROG_RE = re.compile(r"^\[(\d+)/(\d+)\]\s+\(\d+%\):\s+(\S+)\s*$")
BOOST_ENTER_RE = re.compile(r'^Entering test case "([^"]+)"')
BOOST_LEAVE_RE = re.compile(r'^Leaving test case "([^"]+)"; testing time:')
BOOST_RESULT_RE = re.compile(r'^Test case "([^"]+)"\s+(has passed|has failed|was skipped|is skipped)\b')
FOUNDRY_RE = re.compile(r"^\[(PASS|FAIL[^\]]*)\]\s+([A-Za-z0-9_]+\([^)]*\))(?:\s+\([^)]*\))?\s*$")
SBT_SUITE_HEADER_RE = re.compile(r"^\[info\]\s+([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_$]+)+):?\s*$")
SBT_MUNIT_PASS_RE = re.compile(r"^\[info\]\s+\+\s+(.+?)\s+\d+(?:\.\d+)?m?s\s*$")
SBT_MUNIT_FAIL_RE = re.compile(r"^\[error\]\s+==>\s+X\s+(.+?)(?:\s+\d+(?:\.\d+)?m?s.*)?$")
SBT_SCALATEST_RE = re.compile(r"^\[info\]\s+-\s+(.+?)(\s+\*\*\*\s+FAILED\s+\*\*\*)?\s*$")
UTEST_MILL_PASS_RE = re.compile(r"^(?:\[\d+(?:-\d+)?\]\s+)?\+\s+([A-Za-z0-9_]+(?:\.[A-Za-z0-9_ -]+)+)\s+\d+(?:\.\d+)?m?s\b")
UTEST_MILL_FAIL_RE = re.compile(r"^(?:\[\d+(?:-\d+)?\]\s+)?X\s+([A-Za-z0-9_]+(?:\.[A-Za-z0-9_ -]+)+)\s+\d+(?:\.\d+)?m?s\b")
CATCH2_DURATION_CASE_RE = re.compile(r"^[0-9]+\.[0-9]+\s+s:\s+(.+?)\s*$")
VITEST_SUITE_ROW_RE = re.compile(
    r"^(?:\[log\]\s+)?[✓✔✖✗×✕]\s+(\S+\.(?:test|spec)\.[A-Za-z0-9]+)\s+\(\d+\s+tests?\b"
)
MOCHA_VITEST_CHECK_RE = re.compile(r"^(?:\[log\]\s+)?([✓✔✖✗×✕])\s+(.+?)\s*$")
MOCHA_SKIP_RE = re.compile(r"^(?:\[log\]\s+)?○\s+skipped\s+(.+?)\s*$")
MOCHA_NUMBERED_FAIL_RE = re.compile(r"^(\s*)(\d+)\)\s+(.+?)\s*$")
MOCHA_SUMMARY_LINE_RE = re.compile(
    r"^(?:\d+\s+(?:passing|failing|pending)\b|Test\s+Suites:|Tests?:|Test\s+Files|Snapshots:|Time:|Start\s+at|Duration|Ran\s+all\s+test|Done\s+in|Coverage|All\s+files\s*\||File\s*\||---+|\|)"
)
TAP_LINE_RE = re.compile(r"^(ok|not ok)\s+\d+\s+-?\s*([^\r\n#]+?)(?:\s+#\s*(SKIP|TODO).*)?$")
JEST_VITEST_SPEC_RE = re.compile(r"^\s*(PASS|FAIL)\s+(\S+\.(?:test|spec)\.[A-Za-z0-9]+)\b")
RIPPLED_SUITE_SUMMARY_RE = re.compile(r"^([a-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+){2,})\s+had\s+(\d+)\s+failures?\.$")
RIPPLED_CASE_RE = re.compile(r"^((?:ripple|xrpl)\.[A-Za-z0-9_.]+)\s+(.+?)\s*$")


def _format_js_case_id(
    current_js_spec: str | None,
    indent_stack: list[tuple[int, str]],
    desc: str,
) -> str:
    # Vitest verbose lines already embed full hierarchy with ` > `
    if " > " in desc:
        if current_js_spec and not desc.startswith(current_js_spec):
            return f"check::{current_js_spec}::{desc}"
        return f"check::{desc}"
    parts = [title for _, title in indent_stack]
    parts.append(desc)
    full = " > ".join(parts)
    if current_js_spec:
        return f"check::{current_js_spec}::{full}"
    return f"check::{full}"


def parse_console_test_cases(
    text: str,
    out: dict[str, str],
    *,
    test_command: str | None = None,
) -> list[str]:
    clean = strip_ansi(text)
    if ZERO_TESTS_BANNER_RE.search(clean) and not re.search(r"\b[1-9]\d*\s+(?:passed|passing)\b", clean):
        return []

    if '"stats"' in clean and ('"passes"' in clean or '"failures"' in clean):
        mocha_parsed: dict[str, str] = {}
        if parse_mocha_json_text(clean, mocha_parsed) > 0:
            for k, v in mocha_parsed.items():
                _merge_status(out, k, v)
            return []

    allow_check_lines = bool(
        (test_command is None or JS_OR_TESTDOX_CMD_RE.search(test_command))
        and JS_SUMMARY_PROOF_RE.search(clean)
    )

    started_stack: list[str] = []
    in_solidity_cmdline = False
    pending_rippled: list[tuple[str, str]] = []
    saw_rippled_summary = False
    pending_cargo_case: str | None = None
    current_sbt_suite: str | None = None
    current_js_spec: str | None = None
    js_indent_stack: list[tuple[int, str]] = []
    in_mocha_failure_summary = False
    duckdb_run_idx = 0
    duckdb_saw_done = False
    duckdb_last_total = -1
    duckdb_prog_seen: list[tuple[int, str]] = []

    for raw_ln in clean.splitlines():
        ln = raw_ln.strip("\r")
        s = ln.strip()
        if not s:
            continue

        # Go `-json` structured event stream
        if s.startswith("{") and s.endswith("}") and '"Action"' in s:
            try:
                ev = json.loads(s)
                if isinstance(ev, dict) and isinstance(ev.get("Test"), str) and ev["Test"]:
                    pkg = ev.get("Package") or ""
                    cid = f"go::{pkg}::{ev['Test']}" if pkg else f"go::{ev['Test']}"
                    act = ev.get("Action")
                    if act == "run":
                        started_stack.append(cid)
                    elif act in {"pass", "fail", "skip"}:
                        if cid in started_stack:
                            started_stack.remove(cid)
                        _merge_status(out, cid, act.upper())
                    continue
            except Exception:
                pass

        # Track started-but-not-yet-finished tests for crash attribution (canonicalized to match XML!)
        m_grun = GTEST_RUN_RE.match(s)
        if m_grun:
            started_stack.append(canonical_gtest_id(m_grun.group(1)))
            continue
        m_gorun = re.match(r"^===\s+RUN\s+(\S+)", s)
        if m_gorun:
            started_stack.append(f"go::{m_gorun.group(1)}")
            continue
        m_cstart = CTEST_START_RE.match(ln)
        if m_cstart:
            started_stack.append(f"ctest::{m_cstart.group(1)}")
            continue
        m_benter = BOOST_ENTER_RE.match(s)
        if m_benter:
            started_stack.append(f"boost::{m_benter.group(1)}")
            continue
        m_bleave = BOOST_LEAVE_RE.match(s)
        if m_bleave:
            cid = f"boost::{m_bleave.group(1)}"
            if cid in started_stack:
                started_stack.remove(cid)
            if cid not in out:
                _merge_status(out, cid, "PASS")
            continue
        m_bres = BOOST_RESULT_RE.match(s)
        if m_bres:
            cid = f"boost::{m_bres.group(1)}"
            if cid in started_stack:
                started_stack.remove(cid)
            st_tok = m_bres.group(2)
            _merge_status(out, cid, "PASS" if st_tok == "has passed" else ("FAIL" if st_tok == "has failed" else "SKIP"))
            continue

        # Solidity cmdlineTests.sh section
        if s in {"Running general commandline tests...", "Interactive tests..."}:
            in_solidity_cmdline = True
            continue
        if in_solidity_cmdline:
            if s.endswith("tests successful.") or s.startswith("Summary:"):
                in_solidity_cmdline = False
                continue
            m_sol = re.match(r"^-\s+([A-Za-z0-9_./-]+)\s*$", s)
            if m_sol:
                _merge_status(out, f"solc_cmd::{m_sol.group(1)}", "PASS")
                continue

        # XRPL rippled Beast unit_test
        m_rip_sum = RIPPLED_SUITE_SUMMARY_RE.match(s)
        if m_rip_sum:
            saw_rippled_summary = True
            suite_p, fails = m_rip_sum.group(1), int(m_rip_sum.group(2))
            for sp, cname in pending_rippled:
                if sp == suite_p:
                    cid = f"beast::{sp}::{cname}"
                    if cid in started_stack:
                        started_stack.remove(cid)
                    _merge_status(out, cid, "PASS" if fails == 0 else "FAIL")
            continue
        m_rip_case = RIPPLED_CASE_RE.match(s)
        if m_rip_case and not s.endswith("."):
            sp, cname = m_rip_case.group(1), m_rip_case.group(2)
            pending_rippled.append((sp, cname))
            started_stack.append(f"beast::{sp}::{cname}")

        m = PYTEST_LINE_RE.match(s)
        if m:
            cid, st = m.group(1), m.group(2)
            _merge_status(out, cid, "PASS" if st in {"PASSED", "XPASS"} else ("SKIP" if st in {"SKIPPED", "XFAIL"} else "FAIL"))
            continue
        m = PYTEST_SUMMARY_FAIL_RE.match(s)
        if m:
            _merge_status(out, m.group(2), "FAIL")
            continue

        # Cargo single-line and split `--nocapture`
        m = CARGO_TEST_RE.match(s)
        if m:
            cid, st = f"cargo::{m.group(1)}", m.group(2)
            if pending_cargo_case == cid:
                pending_cargo_case = None
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, "PASS" if st == "ok" else ("SKIP" if st == "ignored" else "FAIL"))
            continue
        m = CARGO_START_RE.match(s)
        if m:
            cid = f"cargo::{m.group(1)}"
            pending_cargo_case = cid
            started_stack.append(cid)
            continue
        if pending_cargo_case is not None:
            m_ce = CARGO_END_RE.match(s)
            if m_ce:
                st = m_ce.group(1)
                cid = pending_cargo_case
                pending_cargo_case = None
                if cid in started_stack:
                    started_stack.remove(cid)
                _merge_status(out, cid, "PASS" if st == "ok" else ("SKIP" if st == "ignored" else "FAIL"))
                continue

        m = GO_TEST_RE.match(ln)
        if m:
            st, name = m.group(1), m.group(2)
            cid = f"go::{name}"
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, st)
            continue

        m = GTEST_RE.match(s)
        if m:
            st, raw_cid = m.group(1), m.group(2)
            cid = canonical_gtest_id(raw_cid)
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, "PASS" if st == "OK" else ("SKIP" if st == "SKIPPED" else "FAIL"))
            continue

        m = CTEST_CONSOLE_RE.match(ln)
        if m:
            name, st = m.group(1), m.group(2)
            cid = f"ctest::{name}"
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, "PASS" if st == "Passed" else ("SKIP" if "Not Run" in st else "FAIL"))
            continue

        m = UNITTEST_PY_RE.match(s)
        if m:
            meth, cls, st = m.group(1), m.group(2), m.group(3)
            _merge_status(out, f"{cls}.{meth}", "PASS" if st == "ok" else ("SKIP" if st == "skipped" else "FAIL"))
            continue

        m = CPYTHON_REGRTEST_RE.match(s)
        if m:
            name, st = m.group(1), m.group(2)
            _merge_status(out, f"regrtest::{name}", "PASS" if st == "passed" else ("SKIP" if st == "skipped" else "FAIL"))
            continue

        m = MINITEST_VERBOSE_RE.match(s)
        if m:
            cid, sym = m.group(1), m.group(2)
            _merge_status(out, f"minitest::{cid}", "PASS" if sym == "." else ("SKIP" if sym in {"S", "N"} else "FAIL"))
            continue

        m = DOTNET_CONSOLE_RE.match(ln)
        if m:
            st, name = m.group(1), m.group(2).strip()
            _merge_status(out, f"trx::{name}", "PASS" if st == "Passed" else ("SKIP" if st == "Skipped" else "FAIL"))
            continue

        m = SWIFT_TEST_RE.match(s)
        if m:
            name, st = m.group(1), m.group(2)
            _merge_status(out, f"swift::{name}", "PASS" if st == "passed" else ("SKIP" if st == "skipped" else "FAIL"))
            continue

        m = FOUNDRY_RE.match(s)
        if m:
            st_tok, name = m.group(1), m.group(2)
            _merge_status(out, f"forge::{name}", "PASS" if st_tok == "PASS" else "FAIL")
            continue

        # SBT MUnit / ScalaTest with suite header tracking & duration stripping
        m = SBT_SUITE_HEADER_RE.match(s)
        if m:
            current_sbt_suite = m.group(1).strip()
            continue
        m = SBT_MUNIT_PASS_RE.match(s)
        if m:
            cname = m.group(1).strip()
            cid = f"sbt::{current_sbt_suite}::{cname}" if current_sbt_suite else f"sbt::{cname}"
            _merge_status(out, cid, "PASS")
            continue
        m = SBT_MUNIT_FAIL_RE.match(s)
        if m:
            raw_fail = m.group(1).strip()
            if current_sbt_suite and raw_fail.startswith(current_sbt_suite + "."):
                cname = raw_fail[len(current_sbt_suite) + 1 :]
                cid = f"sbt::{current_sbt_suite}::{cname}"
            elif current_sbt_suite:
                cid = f"sbt::{current_sbt_suite}::{raw_fail}"
            else:
                cid = f"sbt::{raw_fail}"
            _merge_status(out, cid, "FAIL")
            continue
        m = SBT_SCALATEST_RE.match(s)
        if m:
            cname = TRAILING_DURATION_RE.sub("", m.group(1).strip()).strip()
            cid = f"sbt::{current_sbt_suite}::{cname}" if current_sbt_suite else f"sbt::{cname}"
            _merge_status(out, cid, "FAIL" if m.group(2) else "PASS")
            continue

        m = UTEST_MILL_PASS_RE.match(s)
        if m:
            _merge_status(out, f"utest::{m.group(1).strip()}", "PASS")
            continue
        m = UTEST_MILL_FAIL_RE.match(s)
        if m:
            _merge_status(out, f"utest::{m.group(1).strip()}", "FAIL")
            continue

        m = CLICKHOUSE_STATELESS_RE.match(s)
        if m:
            name, st = m.group(1), m.group(2)
            _merge_status(out, f"ch_stateless::{name}", "PASS" if st == "OK" else ("SKIP" if st == "SKIPPED" else "FAIL"))
            continue
        m = CLICKHOUSE_PERF_RE.match(s)
        if m:
            _merge_status(out, f"ch_perf::query{m.group(1)}", "PASS")
            continue

        # DuckDB unittest: duration-bearing completion rows (`[0/6] (0%): path  0.634 s: path`) vs progress rows
        m = DUCKDB_DONE_RE.match(s)
        if m:
            cur_i, tot_i, done_path = int(m.group(1)), int(m.group(2)), m.group(4)
            if cur_i == 0 or tot_i != duckdb_last_total:
                if cur_i == 0:
                    duckdb_run_idx += 1
                elif duckdb_run_idx == 0:
                    duckdb_run_idx = 1
                duckdb_last_total = tot_i
            duckdb_saw_done = True
            cid = f"duckdb::r{duckdb_run_idx}::{done_path}"
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, "PASS")
            continue
        m = DUCKDB_PROG_RE.match(s)
        if m:
            cur_i, tot_i, prog_path = int(m.group(1)), int(m.group(2)), m.group(3)
            if cur_i == 0:
                duckdb_run_idx += 1
                duckdb_last_total = tot_i
            elif duckdb_run_idx == 0:
                duckdb_run_idx = 1
                duckdb_last_total = tot_i
            if cur_i < tot_i:
                cid = f"duckdb::r{duckdb_run_idx}::{prog_path}"
                started_stack.append(cid)
                duckdb_prog_seen.append((duckdb_run_idx, prog_path))
            continue

        # Jest/Vitest suite header ONLY for scoping child cases; NEVER emit suite header as a case!
        m = JEST_VITEST_SPEC_RE.match(s)
        if m:
            current_js_spec = m.group(2)
            js_indent_stack = []
            in_mocha_failure_summary = False
            continue

        if allow_check_lines:
            # Vitest suite summary row: `✓ emitter/test/foo.test.ts (7 tests) 19767ms` -> context ONLY!
            m_vs = VITEST_SUITE_ROW_RE.match(s)
            if m_vs:
                current_js_spec = m_vs.group(1)
                js_indent_stack = []
                continue

            if re.match(r"^\d+\s+failing\b", s):
                in_mocha_failure_summary = True
                js_indent_stack = []
                continue
            if MOCHA_SUMMARY_LINE_RE.match(s):
                js_indent_stack = []
                continue

            if not in_mocha_failure_summary:
                raw_no_log = re.sub(r"^\[log\]\s?", "", ln)
                ind = len(raw_no_log) - len(raw_no_log.lstrip(" "))

                m = MOCHA_SKIP_RE.match(s)
                if m:
                    desc = TRAILING_DURATION_RE.sub("", m.group(1)).strip()
                    if desc:
                        while js_indent_stack and js_indent_stack[-1][0] >= ind:
                            js_indent_stack.pop()
                        cid = _format_js_case_id(current_js_spec, js_indent_stack, desc)
                        _merge_status(out, cid, "SKIP")
                    continue

                m = MOCHA_VITEST_CHECK_RE.match(s)
                if m:
                    sym, raw_desc = m.group(1), m.group(2)
                    desc = TRAILING_DURATION_RE.sub("", raw_desc).strip()
                    if desc and not re.match(r"^(?:\d+\s+modules\s+transformed\.?|built\s+in\b)", desc, re.I):
                        while js_indent_stack and js_indent_stack[-1][0] >= ind:
                            js_indent_stack.pop()
                        cid = _format_js_case_id(current_js_spec, js_indent_stack, desc)
                        _merge_status(out, cid, "PASS" if sym in {"✓", "✔"} else "FAIL")
                    continue

                # Mocha spec reporter inline failure: `    1) Batching property set properly`
                m = MOCHA_NUMBERED_FAIL_RE.match(raw_no_log)
                if m and ind >= 2 and not m.group(3).startswith(("at ", "Error:", "AssertionError")):
                    desc = TRAILING_DURATION_RE.sub("", m.group(3)).strip()
                    if desc:
                        while js_indent_stack and js_indent_stack[-1][0] >= ind:
                            js_indent_stack.pop()
                        cid = _format_js_case_id(current_js_spec, js_indent_stack, desc)
                        _merge_status(out, cid, "FAIL")
                    continue

                # Track indented describe/context block headers for Mocha/Jest hierarchy
                if ind >= 2 and not s.startswith(("-", "●", "at ", "expect(", "Error", "AssertionError", "›", "↳", "·", "➤", ">")):
                    while js_indent_stack and js_indent_stack[-1][0] >= ind:
                        js_indent_stack.pop()
                    js_indent_stack.append((ind, s))
                    continue

        # Catch2 `--durations yes` / `--reporter compact` standalone case rows (`0.000 s: Scenario name`)
        m_c2 = CATCH2_DURATION_CASE_RE.match(s)
        if m_c2 and re.search(r"(?:All\s+tests\s+passed|test\s+cases:|Passed\s+all\s+\d+\s+test\s+cases)", clean):
            _merge_status(out, f"catch2::{m_c2.group(1).strip()}", "PASS")
            continue

        m = TAP_LINE_RE.match(s)
        if m:
            ok_tok, desc, skip_tok = m.group(1), m.group(2).strip(), m.group(3)
            if skip_tok:
                _merge_status(out, f"tap::{desc}", "SKIP")
            else:
                _merge_status(out, f"tap::{desc}", "PASS" if ok_tok == "ok" else "FAIL")
            continue

    # DuckDB fallback ONLY when `--durations` was not enabled AND DuckDB printed an explicit all-passed summary
    if not duckdb_saw_done and duckdb_prog_seen and re.search(r"(?:All\s+tests\s+passed|Passed\s+all\s+\d+\s+test\s+cases)", clean):
        for ridx, pth in duckdb_prog_seen:
            cid = f"duckdb::r{ridx}::{pth}"
            if cid in started_stack:
                started_stack.remove(cid)
            _merge_status(out, cid, "PASS")

    if not saw_rippled_summary and pending_rippled and re.search(r"\d+\s+suites?,\s+\d+\s+cases?,\s+\d+\s+tests?\s+total,\s+0\s+failures", clean):
        for sp, cname in pending_rippled:
            _merge_status(out, f"beast::{sp}::{cname}", "PASS")

    return started_stack


def collect_all_cases(
    stdout_text: str = "",
    stderr_text: str = "",
    structured_xml_or_logs: list[dict[str, str]] | None = None,
    *,
    test_command: str | None = None,
) -> tuple[dict[str, str], list[str]]:
    structured_cases: dict[str, str] = {}
    for item in structured_xml_or_logs or []:
        kind = item.get("kind", "")
        content = item.get("content", "")
        if not content:
            continue
        if kind in {"junit_xml", "trx_xml", "xml"}:
            parse_junit_or_trx_xml_text(content, structured_cases)
        elif kind == "ctest_log":
            parse_ctest_last_test_log(content, structured_cases)
        elif kind == "rspec_json":
            parse_rspec_json_text(content, structured_cases)
        elif kind == "mocha_json":
            parse_mocha_json_text(content, structured_cases)
        elif kind == "erlang_ct_log":
            parse_erlang_ct_suite_log(content, structured_cases)

    combined = (stdout_text or "") + "\n" + (stderr_text or "")
    console_cases: dict[str, str] = {}
    incomplete = parse_console_test_cases(combined, console_cases, test_command=test_command)

    if structured_cases:
        if test_command and "qunit" in test_command and "rspec" in test_command:
            for k, v in console_cases.items():
                if k.startswith("tap::"):
                    structured_cases[k] = v
        return structured_cases, incomplete

    return console_cases, incomplete


def verify_frozen_p2p_ids(required_ids: list[str], observed_cases: dict[str, str]) -> dict[str, Any]:
    req = list(dict.fromkeys(required_ids or []))
    if not req:
        return {
            "ok": False,
            "required_count": 0,
            "verified_passed_count": 0,
            "missing_ids": [],
            "failed_ids": [],
            "skipped_ids": [],
            "reason": "missing_frozen_p2p_test_ids",
        }
    passed_ok = []
    missing = []
    failed = []
    skipped = []
    for cid in req:
        st = observed_cases.get(cid)
        if st == "PASS":
            passed_ok.append(cid)
        elif st == "FAIL":
            failed.append(cid)
        elif st == "SKIP":
            skipped.append(cid)
        else:
            missing.append(cid)
    ok = (len(passed_ok) == len(req)) and not missing and not failed and not skipped
    return {
        "ok": ok,
        "required_count": len(req),
        "verified_passed_count": len(passed_ok),
        "missing_ids": missing,
        "failed_ids": failed,
        "skipped_ids": skipped,
        "reason": "ok" if ok else f"missing={len(missing)},failed={len(failed)},skipped={len(skipped)}",
    }
