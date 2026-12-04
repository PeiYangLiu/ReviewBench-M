"""Pinned Lizard measurements; Python AST/Radon extensions; no source execution."""

import ast
from contextlib import redirect_stderr
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import version
import io
import math
from pathlib import Path, PurePosixPath
import platform
from statistics import fmean

from . import SCHEMA_VERSION, __version__
from .duplicates import clone_metrics
from .metrics import METRICS, percentile

# Explicit allowlist: Lizard silently falls back to C for unknown extensions.
# Unknown languages must instead retain raw size and unavailable metric reasons.
LANGUAGES = {
    "Python": (".py", "python"), "JavaScript": (".js", "javascript"),
    "TypeScript": (".ts", "typescript"), "C": (".c", "c"),
    "C++": (".cpp", "cpp"), "C#": (".cs", "csharp"),
    "Java": (".java", "java"), "Go": (".go", "go"),
    "Rust": (".rs", "rust"), "Ruby": (".rb", "ruby"),
    "PHP": (".php", "php"), "Scala": (".scala", "scala"),
    "Kotlin": (".kt", "kotlin"), "Swift": (".swift", "swift"),
    "Objective-C": (".m", "objective-c"),
    "Solidity": (".sol", "solidity"),
    "Erlang": (".erl", "erlang"),
    "Shell": (".sh", "bash"),
}
EXTENSIONS = {
    ".py": "Python", ".pyi": "Python", ".pyw": "Python",
    ".js": "JavaScript", ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript",
    ".c": "C", ".h": "C++", ".cc": "C++", ".cpp": "C++", ".cxx": "C++",
    ".hpp": "C++", ".hh": "C++", ".hxx": "C++",
    ".cppm": "C++", ".ixx": "C++", ".tpp": "C++", ".ipp": "C++",
    ".cs": "C#",
    ".java": "Java", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
    ".php": "PHP", ".scala": "Scala", ".kt": "Kotlin", ".kts": "Kotlin",
    ".swift": "Swift", ".m": "Objective-C", ".mm": "Objective-C",
    ".sol": "Solidity",
    ".erl": "Erlang", ".hrl": "Erlang",
    ".sh": "Shell", ".bash": "Shell",
}
ALIASES = {name.lower(): name for name in LANGUAGES}
ALIASES.update({"c/c++": "C++", "cpp": "C++", "csharp": "C#", "js": "JavaScript",
                "ts": "TypeScript", "py": "Python", "golang": "Go", "objectivec": "Objective-C",
                "sol": "Solidity", "erl": "Erlang", "bash": "Shell", "sh": "Shell"})
PYTHON_METRICS = {name for name in METRICS if name.startswith(("python_", "halstead_"))}
PYTHON_METRICS.add("maintainability_index")
FUNCTION_METRICS = {name for name in METRICS if name.startswith(("cc_", "function_nloc_", "parameter_count_"))}
FUNCTION_METRICS.discard("cc_total")


def _sanitize_rust_lifetimes_for_lizard(source: str) -> str:
    """Normalize Rust lifetime/label tokens (`'a`, `'static`, `'_`, `'r#id`) to safe identifiers
    without touching comments, strings, raw strings, byte literals, or real char literals (`'x'`, `'\\n'`)."""
    n = len(source)
    out: list[str] = []
    i = 0
    while i < n:
        ch = source[i]
        # Line comment //
        if ch == "/" and i + 1 < n and source[i + 1] == "/":
            nl = source.find("\n", i + 2)
            if nl == -1:
                out.append(source[i:])
                break
            out.append(source[i:nl + 1])
            i = nl + 1
            continue
        # Nested block comment /* ... */
        if ch == "/" and i + 1 < n and source[i + 1] == "*":
            start = i
            i += 2
            depth = 1
            while i < n and depth > 0:
                if source[i] == "/" and i + 1 < n and source[i + 1] == "*":
                    depth += 1
                    i += 2
                elif source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            out.append(source[start:i])
            continue
        # Raw string r#*"..."#*, br#*"..."#*, cr#*"..."#*
        if ch in ("r", "b", "c") and (i == 0 or not (source[i - 1].isalnum() or source[i - 1] == "_")):
            p = i
            if ch in ("b", "c") and p + 1 < n and source[p + 1] == "r":
                p += 2
            elif ch == "r":
                p += 1
            else:
                p = -1
            if p != -1:
                hashes = 0
                while p < n and source[p] == "#":
                    hashes += 1
                    p += 1
                if p < n and source[p] == '"':
                    closing = '"' + ("#" * hashes)
                    end_q = source.find(closing, p + 1)
                    if end_q == -1:
                        out.append(source[i:])
                        break
                    end_pos = end_q + len(closing)
                    out.append(source[i:end_pos])
                    i = end_pos
                    continue
            # Byte char literal b'...'
            if ch == "b" and i + 1 < n and source[i + 1] == "'":
                start = i
                i += 2
                while i < n and source[i] not in ("\n", "\r"):
                    if source[i] == "\\" and i + 1 < n:
                        i += 2
                        continue
                    if source[i] == "'":
                        i += 1
                        break
                    i += 1
                out.append(source[start:i])
                continue
        # Double-quoted string "..."
        if ch == '"':
            start = i
            i += 1
            while i < n:
                if source[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if source[i] == '"':
                    i += 1
                    break
                i += 1
            out.append(source[start:i])
            continue
        # Single quote: distinguish char literal vs lifetime/label
        if ch == "'":
            # 1. Escaped char literal '\n', '\x7f', '\u{10ffff}', '\''
            if i + 1 < n and source[i + 1] == "\\":
                j = i + 2
                closed = -1
                while j < n and j - i <= 16 and source[j] not in ("\n", "\r"):
                    if source[j] == "'":
                        closed = j + 1
                        break
                    j += 1
                if closed != -1:
                    out.append(source[i:closed])
                    i = closed
                    continue
            # 2. Single Unicode scalar char literal 'x'
            if i + 2 < n and source[i + 1] not in ("'", "\\", "\n", "\r") and source[i + 2] == "'":
                out.append(source[i:i + 3])
                i += 3
                continue
            # 3. Raw lifetime 'r#ident
            if source.startswith("'r#", i) and i + 3 < n and (source[i + 3].isalpha() or source[i + 3] == "_"):
                j = i + 4
                while j < n and (source[j].isalnum() or source[j] == "_"):
                    j += 1
                if not (j < n and source[j] == "'"):
                    out.append("_r_" + source[i + 3:j])
                    i = j
                    continue
            # 4. Lifetime or loop label 'a, 'static, '_, 'outer
            if i + 1 < n and (source[i + 1].isalpha() or source[i + 1] == "_"):
                j = i + 2
                while j < n and (source[j].isalnum() or source[j] == "_"):
                    j += 1
                if not (j < n and source[j] == "'"):
                    out.append("_" + source[i + 1:j])
                    i = j
                    continue
        out.append(ch)
        i += 1
    return "".join(out)


def _analyze_shell_source(source: str):
    """Static POSIX/Bash function & McCabe cyclomatic complexity analyzer using Pygments BashLexer."""
    from pygments import lex
    from pygments.lexers import get_lexer_by_name
    from pygments.token import Comment, Name, Operator, Punctuation, String, Text

    lexer = get_lexer_by_name("bash", stripnl=False, ensurenl=False)
    raw_tokens = []
    line_no = 1
    code_lines = set()
    for kind, value in lex(source, lexer):
        start_ln = line_no
        nl_cnt = value.count("\n")
        end_ln = line_no + nl_cnt
        line_no = end_ln
        if kind in Comment or (kind in Text and value.isspace()):
            continue
        if not value:
            continue
        for offset, seg in enumerate(value.splitlines() or [value]):
            if seg.strip():
                code_lines.add(start_ln + offset)
        raw_tokens.append((kind, value, start_ln, end_ln))

    branch_words = {"if", "elif", "for", "while", "until", "select"}
    branch_ops = {"&&", "||", ";;", ";&", ";;&"}
    n_tok = len(raw_tokens)
    functions = []

    def _is_word(tok_idx: int) -> bool:
        k, v, _, _ = raw_tokens[tok_idx]
        if k in String or k in Comment:
            return False
        return bool(v) and all(c.isalnum() or c in "_-:" for c in v) and v not in {"function", "if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac", "in"}

    idx = 0
    while idx < n_tok:
        k, val, s_ln, _ = raw_tokens[idx]
        fn_name = None
        body_open_idx = None
        if k not in String and val == "function" and idx + 1 < n_tok and _is_word(idx + 1):
            fn_name = raw_tokens[idx + 1][1]
            j = idx + 2
            if j + 1 < n_tok and raw_tokens[j][1] == "(" and raw_tokens[j + 1][1] == ")":
                j += 2
            elif j < n_tok and raw_tokens[j][1] == "()":
                j += 1
            if j < n_tok and raw_tokens[j][0] not in String and raw_tokens[j][1] in {"{", "("}:
                body_open_idx = j
        elif (k in Name or _is_word(idx)):
            if idx + 2 < n_tok and raw_tokens[idx + 1][1] == "(" and raw_tokens[idx + 2][1] == ")":
                if idx + 3 < n_tok and raw_tokens[idx + 3][0] not in String and raw_tokens[idx + 3][1] in {"{", "("}:
                    fn_name = val
                    body_open_idx = idx + 3
            elif idx + 1 < n_tok and raw_tokens[idx + 1][1] == "()":
                if idx + 2 < n_tok and raw_tokens[idx + 2][0] not in String and raw_tokens[idx + 2][1] in {"{", "("}:
                    fn_name = val
                    body_open_idx = idx + 2
        if fn_name is not None and body_open_idx is not None:
            open_ch = raw_tokens[body_open_idx][1]
            close_ch = "}" if open_ch == "{" else ")"
            depth = 1
            m = body_open_idx + 1
            while m < n_tok and depth > 0:
                mk, mv, _, _ = raw_tokens[m]
                if mk not in String:
                    if mv == open_ch:
                        depth += 1
                    elif mv == close_ch:
                        depth -= 1
                m += 1
            if depth == 0:
                body_end_idx = m - 1
                end_ln = raw_tokens[body_end_idx][3]
                fn_lines = {ln for ln in code_lines if s_ln <= ln <= end_ln}
                cc = 1
                for b_i in range(body_open_idx + 1, body_end_idx):
                    bk, bv, _, _ = raw_tokens[b_i]
                    if bk in String:
                        continue
                    if bv in branch_words or bv in branch_ops:
                        cc += 1
                    elif bk in (Operator, Punctuation) and bv in branch_ops:
                        cc += 1
                tok_cnt = (body_end_idx - idx) + 1
                functions.append({
                    "name": fn_name,
                    "signature": f"{fn_name}()",
                    "start_line": s_ln,
                    "end_line": end_ln,
                    "cc": cc,
                    "nloc": len(fn_lines),
                    "parameter_count": 0,
                    "token_count": tok_cnt,
                })
        idx += 1
    if not functions and code_lines:
        top_cc = 1
        for b_i in range(n_tok):
            bk, bv, _, _ = raw_tokens[b_i]
            if bk in String:
                continue
            if bv in branch_words or bv in branch_ops:
                top_cc += 1
            elif bk in (Operator, Punctuation) and bv in branch_ops:
                top_cc += 1
        functions.append({
            "name": "<script_top_level>",
            "signature": "<script_top_level>",
            "start_line": min(code_lines),
            "end_line": max(code_lines),
            "cc": top_cc,
            "nloc": len(code_lines),
            "parameter_count": 0,
            "token_count": n_tok,
        })
    return len(code_lines), n_tok, functions


def _ensure_erlang_reader_patched():
    import lizard_languages.erlang as erl_mod
    if getattr(erl_mod.ErlangReader, "_rb_nl_patched", False):
        return
    from pygments import lex as _p_lex, lexers as _p_lexers
    import pygments.token as _p_tok

    def _get_comment(token):
        return token.lstrip("%") if token.startswith("%") else None

    def _gen_tokens(source_code, addition="", token_class=None):
        lexer = _p_lexers.get_lexer_by_name("erlang", stripnl=False, ensurenl=False)
        for kind, val in _p_lex(source_code, lexer=lexer):
            if kind in _p_tok.Whitespace or (kind in _p_tok.Text and val.isspace()):
                nl_cnt = val.count("\n")
                for _ in range(nl_cnt):
                    yield "\n"
            elif kind in _p_tok.Comment:
                yield val.rstrip("\n")
                for _ in range(val.count("\n")):
                    yield "\n"
            else:
                yield val

    erl_mod.ErlangReader.get_comment_from_token = staticmethod(_get_comment)
    erl_mod.ErlangReader.generate_tokens = staticmethod(_gen_tokens)
    erl_mod.ErlangReader._rb_nl_patched = True


@dataclass(frozen=True)
class Config:
    cc_threshold: int = 10
    duplicate_min_tokens: int = 50
    max_source_bytes: int = 10 * 1024 * 1024
    max_churn_match_pairs: int = 2_000_000

    def __post_init__(self):
        for name, minimum in (("cc_threshold", 1), ("duplicate_min_tokens", 2), ("max_source_bytes", 1), ("max_churn_match_pairs", 1)):
            value = getattr(self, name)
            if type(value) is not int or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")


def language_for(filename, override=None):
    if override:
        if not isinstance(override, str):
            raise ValueError("language override must be a string")
        return ALIASES.get(override.lower(), override)
    mapped = EXTENSIONS.get(PurePosixPath(filename).suffix.lower(), "Unsupported")
    return ALIASES.get(mapped.lower(), mapped)


def provenance(config):
    implementation = sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        implementation.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return {"schema_version": SCHEMA_VERSION, "implementation_version": __version__,
            "implementation_sha256": implementation.hexdigest(),
            "python_version": platform.python_version(),
            "analyzers": {name: version(name) for name in ("lizard", "radon", "Pygments")},
            "config": asdict(config),
            "scope": "complete_target_file",
            "cc_definition": "Lizard default per-function cyclomatic_complexity; not Radon CC",
            "mi_definition": "max(0,min(100,(171-5.2*ln(V)-0.23*G-16.2*ln(SLOC))*100/171)); no comment bonus",
            "duplicate_definition": "within-file exact Pygments token windows; comments/formatting removed; non-overlap required",
            "executes_source": False, "calls_llm": False}


def _max_nesting(tree):
    controls = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                ast.AsyncWith, ast.IfExp, ast.Match)
    if hasattr(ast, "TryStar"):
        controls += (ast.TryStar,)
    definitions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)

    def depth(node, current):
        if isinstance(node, definitions):
            return current
        current += isinstance(node, controls)
        return max([current, *(depth(child, current) for child in ast.iter_child_nodes(node))])

    functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return max((max((depth(stmt, 0) for stmt in fn.body), default=0) for fn in functions), default=None)


def _python_metrics(source, tree):
    from radon.complexity import ComplexityVisitor
    from radon.metrics import h_visit_ast
    from radon.raw import analyze

    raw = analyze(source)
    halstead = h_visit_ast(tree).total
    complexity = ComplexityVisitor.from_ast(tree).total_complexity
    mi = None
    if halstead.volume > 0 and raw.sloc > 0:
        mi = min(100.0, max(0.0, (171 - 5.2 * math.log(halstead.volume)
                    - 0.23 * complexity - 16.2 * math.log(raw.sloc)) * 100 / 171))
    return {"python_sloc": raw.sloc, "python_lloc": raw.lloc,
            "python_comment_ratio": raw.comments / raw.loc if raw.loc else None,
            "python_nesting_max": _max_nesting(tree), "halstead_volume": halstead.volume,
            "halstead_difficulty": halstead.difficulty, "halstead_effort": halstead.effort,
            "maintainability_index": mi}, {"halstead": halstead._asdict(),
            "mi_inputs": {"halstead_volume": halstead.volume, "radon_complexity": complexity,
                          "sloc": raw.sloc, "comment_bonus": False},
            "comment_lines": raw.comments, "multiline_string_lines": raw.multi}


def analyze_source(data, filename, *, language=None, config=None):
    """`None` means explicitly absent; an empty byte string means a present empty file."""
    import lizard
    from lizard_languages import get_reader_for

    config = config or Config()
    language = language_for(filename, language)
    result = {"filename": filename, "language": language, "exists": data is not None,
              "sha256": sha256(data).hexdigest() if data is not None else None,
              "status": "absent" if data is None else "ok", "syntax_validation": "not_performed",
              "metrics": dict.fromkeys(METRICS), "unavailable": {}, "functions": [], "details": {}}
    values = result["metrics"]
    missing = result["unavailable"]
    if data is None:
        missing.update(dict.fromkeys(METRICS, "file_explicitly_absent"))
        return result
    if not isinstance(data, bytes):
        raise TypeError("source must be bytes or None")
    if len(data) > config.max_source_bytes:
        raise ValueError(f"source exceeds max_source_bytes={config.max_source_bytes}; not truncated")
    values["source_bytes"] = len(data)
    try:
        source = data.decode("utf-8-sig")
        if "\x00" in source:
            raise ValueError("NUL byte in source")
    except (UnicodeDecodeError, ValueError) as exc:
        result.update(status="invalid_source", error=str(exc))
        missing.update({name: "non_utf8_or_binary_source" for name in METRICS if values[name] is None})
        return result
    values["physical_loc"] = len(source.splitlines())
    if language not in LANGUAGES:
        result["status"] = "unsupported_language"
        missing.update({name: "unsupported_language" for name in METRICS if values[name] is None})
        return result
    raw_ext = PurePosixPath(filename).suffix.lower()
    if language == "JavaScript" and raw_ext == ".jsx":
        synthetic_name = "source.jsx"
        lexer_alias = "jsx"
    elif language == "TypeScript" and raw_ext == ".tsx":
        synthetic_name = "source.tsx"
        lexer_alias = "tsx"
    else:
        synthetic_name = "source" + LANGUAGES[language][0]
        lexer_alias = LANGUAGES[language][1]
    if language != "Shell" and get_reader_for(synthetic_name) is None:
        raise RuntimeError(f"Pinned Lizard has no reader for {language}")
    tree = None
    if language == "Python":
        try:
            tree = ast.parse(source, filename=filename)
        except (SyntaxError, ValueError, RecursionError) as exc:
            result.update(status="invalid_source", syntax_validation="failed", error=str(exc))
            missing.update({name: "invalid_python_syntax" for name in METRICS if values[name] is None})
            return result
        result["syntax_validation"] = "python_ast_parse_passed"
    if language == "Shell":
        try:
            file_nloc, file_token_count, functions = _analyze_shell_source(source)
        except (IndexError, ValueError, RecursionError) as exc:
            result.update(status="analyzer_error", error=str(exc))
            missing.update({name: "lizard_analysis_failed" for name in METRICS if values[name] is None})
            return result
    else:
        diagnostics = io.StringIO()
        lizard_input = _sanitize_rust_lifetimes_for_lizard(source) if language == "Rust" else source
        if language == "Erlang":
            _ensure_erlang_reader_patched()
        try:
            with redirect_stderr(diagnostics):
                info = lizard.analyze_file.analyze_source_code(synthetic_name, lizard_input)
            if diagnostics.getvalue():
                raise ValueError(diagnostics.getvalue().strip())
            functions = [{"name": fn.name, "signature": fn.long_name, "start_line": fn.start_line,
                          "end_line": fn.end_line, "cc": fn.cyclomatic_complexity, "nloc": fn.nloc,
                          "parameter_count": fn.parameter_count, "token_count": fn.token_count}
                         for fn in info.function_list]
            file_nloc, file_token_count = info.nloc, info.token_count
        except (IndexError, ValueError, RecursionError) as exc:
            result.update(status="analyzer_error", error=str(exc))
            missing.update({name: "lizard_analysis_failed" for name in METRICS if values[name] is None})
            return result
    result["functions"] = functions
    values.update(nloc=file_nloc, token_count=file_token_count, function_count=len(functions),
                  cc_total=sum(fn["cc"] for fn in functions))
    if functions:
        cc = [fn["cc"] for fn in functions]
        nloc = [fn["nloc"] for fn in functions]
        parameters = [fn["parameter_count"] for fn in functions]
        values.update(cc_mean=fmean(cc), cc_max=max(cc), cc_p90=percentile(cc, .9),
                      cc_above_threshold_ratio=sum(c > config.cc_threshold for c in cc) / len(cc),
                      function_nloc_mean=fmean(nloc), function_nloc_max=max(nloc),
                      function_nloc_p90=percentile(nloc, .9), parameter_count_mean=fmean(parameters),
                      parameter_count_max=max(parameters))
    else:
        missing.update(dict.fromkeys(FUNCTION_METRICS, "no_functions_detected"))
    try:
        values.update(clone_metrics(source, lexer_alias, config.duplicate_min_tokens, filename=filename))
        if values["duplicate_token_ratio"] is None:
            missing["duplicate_token_ratio"] = "no_lexical_tokens"
    except ValueError as exc:
        for name in ("lexical_token_count", "duplicate_token_count", "duplicate_token_ratio"):
            missing[name] = str(exc)
    if tree is not None:
        try:
            python_values, details = _python_metrics(source, tree)
            values.update(python_values)
            result["details"].update(details)
            if values["maintainability_index"] is None:
                missing["maintainability_index"] = "undefined_when_halstead_volume_or_sloc_is_zero"
            if values["python_nesting_max"] is None:
                missing["python_nesting_max"] = "no_python_functions"
            if values["python_comment_ratio"] is None:
                missing["python_comment_ratio"] = "empty_file"
        except (SyntaxError, ValueError, RecursionError) as exc:
            missing.update(dict.fromkeys(PYTHON_METRICS, "radon_analysis_failed: " + str(exc)))
    else:
        missing.update(dict.fromkeys(PYTHON_METRICS, "python_only_metric"))
    return result
