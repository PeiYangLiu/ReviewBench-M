"""Within-file Type-1-style clone coverage, not a semantic similarity score."""

from collections import defaultdict
from pathlib import PurePosixPath


def duplicated_tokens(tokens, minimum=50):
    """Count the union of tokens in repeated, non-overlapping minimum-token windows.

    A rolling hash indexes windows, but every collision is checked for exact
    equality. Overlapping occurrences alone are NOT a clone pair. An occurrence
    counts only if another equal occurrence is at least `minimum` tokens away.
    Identifier and literal values are never normalized.
    """
    if type(minimum) is not int or minimum < 2:
        raise ValueError("duplicate minimum must be an integer >= 2")
    length = len(tokens)
    if length < 2 * minimum:
        return 0
    vocabulary = {}
    ids = [vocabulary.setdefault(token, len(vocabulary) + 1) for token in tokens]
    mask, base = (1 << 64) - 1, 1_000_003
    power = pow(base, minimum - 1, 1 << 64)
    rolling = 0
    for value in ids[:minimum]:
        rolling = (rolling * base + value) & mask
    groups = defaultdict(list)
    for start in range(length - minimum + 1):
        if start:
            rolling = ((rolling - ids[start - 1] * power) * base
                       + ids[start + minimum - 1]) & mask
        bucket = groups[rolling]
        for occurrences in bucket:
            first = occurrences[0]
            if ids[first:first + minimum] == ids[start:start + minimum]:
                occurrences.append(start)
                break
        else:
            bucket.append([start])
    coverage = [0] * (length + 1)
    for bucket in groups.values():
        for positions in bucket:
            first, last = positions[0], positions[-1]
            if last - first < minimum:
                continue
            for start in positions:
                if start - first >= minimum or last - start >= minimum:
                    coverage[start] += 1
                    coverage[start + minimum] -= 1
    active = count = 0
    for difference in coverage[:-1]:
        active += difference
        count += active > 0
    return count


def clone_metrics(source, lexer_alias, minimum, *, filename=None):
    from pygments import lex
    from pygments.lexers import get_lexer_by_name
    from pygments.token import Comment, Error, Text

    eff_alias = lexer_alias
    if filename:
        ext = PurePosixPath(filename).suffix.lower()
        if ext == ".jsx":
            eff_alias = "jsx"
        elif ext == ".tsx":
            eff_alias = "tsx"
    if eff_alias in {"javascript", "js"}:
        candidate_aliases = ["javascript", "jsx"]
    elif eff_alias in {"typescript", "ts"}:
        candidate_aliases = ["typescript", "tsx"]
    else:
        candidate_aliases = [eff_alias]

    tokens = None
    for cand in candidate_aliases:
        lexer = get_lexer_by_name(cand, stripnl=False, ensurenl=False)
        cur_tokens = []
        had_error = False
        for kind, value in lex(source, lexer):
            if kind in Error:
                had_error = True
                break
            if kind in Comment or (kind in Text and value.isspace()):
                continue
            if value:
                cur_tokens.append((str(kind), value))
        if not had_error:
            tokens = cur_tokens
            break
    if tokens is None:
        raise ValueError("lexer emitted an error token; clone coverage unavailable")
    count = duplicated_tokens(tokens, minimum)
    return {"lexical_token_count": len(tokens), "duplicate_token_count": count,
            "duplicate_token_ratio": count / len(tokens) if tokens else None}
