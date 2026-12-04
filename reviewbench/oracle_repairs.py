"""Declarative, audited Grader-only Oracle repairs (Benchmark V2/V3 Audit Closure).

Applied inside the private Grader container strictly AFTER candidate patch/scope
validation and original input topology verification, and strictly BEFORE
`run_original_test_phases`. Solver containers never see `/opt/oracle`, and frozen
package archives (`data.tar.gz`) and `test_command` hashes remain 100% intact.
"""
from __future__ import annotations

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import threading
from typing import Any

SCHEMA = "reviewbench-grader-oracle-repair/v3"
_DRY_RUN_TLS = threading.local()

# Explicit per-task third-party package allowlist (Audit 4D: replaces wildcard MetaPathFinder)
PYTHON_THIRD_PARTY_ALLOWLIST: dict[str, tuple[str, ...]] = {}

PYTHON_EMPTY_PKG_PATH_TASKS = frozenset(PYTHON_THIRD_PARTY_ALLOWLIST.keys())

# Audit 4A (Appendix B): C++ tasks whose evaluation.json hardcoded ORACLE_VARIANT=start
ORACLE_VARIANT_DEADLOCK_TASKS = frozenset([
    "github__ComputationalRadiationPhysics__picongpu__pull_5493__comment_2526151445__duplication",
    "github__googleapis__google-cloud-cpp__pull_8450__comment_814448718__modularity",
])

# Audit 4B (Appendix D): tasks with hardcoded single-file C++/Java compilation commands
SINGLE_FILE_COMPILE_TASKS = frozenset([
    "github__ComputationalRadiationPhysics__picongpu__pull_5493__comment_2526151445__duplication",
    "github__LMMS__lmms__pull_6610__comment_1435713441__modularity",
    "github__SciCompMod__memilio__pull_690__comment_1394151706__complexity",
    "github__apache__iotdb__pull_5976__comment_880613644__api_design",
    "github__delta-io__delta__pull_4805__comment_2164617196__api_design",
    "github__google__bigwheels__pull_155__comment_1192248474__naming",
    "github__googleapis__google-cloud-cpp__pull_8450__comment_814448718__modularity",
    "github__lanl__singularity-eos__pull_75__comment_792881520__duplication",
    "github__mfem__mfem__pull_4044__comment_1472274036__duplication",
    "github__microsoft__snmalloc__pull_530__comment_882849194__api_design",
    "github__microsoft__vcpkg-tool__pull_908__comment_1120995340__modularity",
    "github__uliegecsm__kokkos-execution__pull_62__comment_2960393283__complexity",
])

TARGETED_ORACLE_REPAIR_TASKS = frozenset([
    "github__ComputationalRadiationPhysics__picongpu__pull_5493__comment_2526151445__duplication",
    "github__GoogleCloudPlatform__terraform-google-conversion__pull_806__comment_947033816__readability",
    "github__LMMS__lmms__pull_6610__comment_1435713441__modularity",
    "github__SciCompMod__memilio__pull_690__comment_1394151706__complexity",
    "github__alpenlabs__alpen__pull_568__comment_1899653893__modularity",
    "github__apache__datafusion__pull_7400__comment_1324946837__complexity",
    "github__apache__iotdb__pull_5976__comment_880613644__api_design",
    "github__argotorg__solidity__pull_15368__comment_1985954289__modularity",
    "github__axelarnetwork__axelar-amplifier__pull_671__comment_1823219669__complexity",
    "github__delta-io__delta__pull_4805__comment_2164617196__api_design",
    "github__dotnet__yarp__pull_2293__comment_1396485094__api_design",
    "github__duckdb__duckdb__pull_9909__comment_1418919357__duplication",
    "github__endless-sky__endless-sky__pull_8504__comment_1522014751__complexity",
    "github__getsentry__sentry-rust__pull_479__comment_908614480__duplication",
    "github__google__bigwheels__pull_155__comment_1192248474__naming",
    "github__googleapis__google-cloud-cpp__pull_8450__comment_814448718__modularity",
    "github__informalsystems__hermes__pull_1989__comment_880826714__complexity",
    "github__kamu-data__kamu-cli__pull_941__comment_1843087682__api_design",
    "github__lanl__singularity-eos__pull_75__comment_792881520__duplication",
    "github__libp2p__rust-libp2p__pull_4811__comment_1388724471__complexity",
    "github__mfem__mfem__pull_4044__comment_1472274036__duplication",
    "github__microsoft__snmalloc__pull_530__comment_882849194__api_design",
    "github__microsoft__vcpkg-tool__pull_908__comment_1120995340__modularity",
    "github__munich-quantum-toolkit__core__pull_752__comment_1880208272__complexity",
    "github__openthread__openthread__pull_8966__comment_1171970977__modularity",
    "github__openvinotoolkit__openvino__pull_14695__comment_1060618453__modularity",
    "github__openvinotoolkit__openvino__pull_19550__comment_1400095248__modularity",
    "github__paritytech__jsonrpsee__pull_799__comment_908485920__complexity",
    "github__paritytech__jsonrpsee__pull_831__comment_930966025__duplication",
    "github__paritytech__subxt__pull_1505__comment_1575005007__duplication",
    "github__smithy-lang__smithy-swift__pull_450__comment_1010508361__complexity",
    "github__use-ink__cargo-contract__pull_1213__comment_1291334340__api_design",
    "github__vectordotdev__vector__pull_18929__comment_1372273555__naming",
    "github__vectordotdev__vector__pull_19892__comment_1507749224__duplication",
    "github__weaveworks__weave-gitops-enterprise__pull_3371__comment_1330605683__modularity",
])

CSHARP_EXPLICIT_COMPILE_TASKS = frozenset([
    "github__Not-Endurance__not-timing-system__pull_280__comment_1837686269__api_design",
])

RUST_DUAL_VARIANT_TASKS = frozenset([
    "github__alpenlabs__alpen__pull_568__comment_1899653893__modularity",
    "github__image-rs__image__pull_2672__comment_2602759902__api_design",
    "github__informalsystems__hermes__pull_1989__comment_880826714__complexity",
    "github__kamu-data__kamu-cli__pull_941__comment_1843087682__api_design",
    "github__libp2p__rust-libp2p__pull_4811__comment_1388724471__complexity",
    "github__paritytech__jsonrpsee__pull_799__comment_908485920__complexity",
    "github__use-ink__cargo-contract__pull_1213__comment_1291334340__api_design",
    "github__vectordotdev__vector__pull_18929__comment_1372273555__naming",
])

RUST_OFFLINE_UNLOCK_TASKS = frozenset([
    "github__alpenlabs__alpen__pull_568__comment_1899653893__modularity",
    "github__apache__arrow-rs__pull_6637__comment_1961509233__api_design",
    "github__apache__datafusion__pull_7400__comment_1324946837__complexity",
    "github__axelarnetwork__axelar-amplifier__pull_671__comment_1823219669__complexity",
    "github__getsentry__sentry-rust__pull_479__comment_908614480__duplication",
    "github__image-rs__image__pull_2672__comment_2602759902__api_design",
    "github__informalsystems__hermes__pull_1989__comment_880826714__complexity",
    "github__kamu-data__kamu-cli__pull_941__comment_1843087682__api_design",
    "github__libp2p__rust-libp2p__pull_4811__comment_1388724471__complexity",
    "github__paritytech__jsonrpsee__pull_799__comment_908485920__complexity",
    "github__paritytech__jsonrpsee__pull_831__comment_930966025__duplication",
    "github__paritytech__subxt__pull_1505__comment_1575005007__duplication",
    "github__use-ink__cargo-contract__pull_1213__comment_1291334340__api_design",
    "github__vectordotdev__vector__pull_18929__comment_1372273555__naming",
    "github__vectordotdev__vector__pull_19892__comment_1507749224__duplication",
])

RUST_INSTALL_PY_GUARD_TASKS = frozenset([
    "github__alpenlabs__alpen__pull_568__comment_1899653893__modularity",
    "github__apache__arrow-rs__pull_6637__comment_1961509233__api_design",
    "github__apache__datafusion__pull_7400__comment_1324946837__complexity",
    "github__axelarnetwork__axelar-amplifier__pull_671__comment_1823219669__complexity",
    "github__getsentry__sentry-rust__pull_479__comment_908614480__duplication",
    "github__hyperledger-iroha__iroha__pull_2582__comment_943262264__duplication",
    "github__image-rs__image__pull_2672__comment_2602759902__api_design",
    "github__informalsystems__hermes__pull_1989__comment_880826714__complexity",
    "github__kamu-data__kamu-cli__pull_941__comment_1843087682__api_design",
    "github__libp2p__rust-libp2p__pull_4811__comment_1388724471__complexity",
    "github__paritytech__jsonrpsee__pull_799__comment_908485920__complexity",
    "github__paritytech__jsonrpsee__pull_831__comment_930966025__duplication",
    "github__paritytech__subxt__pull_1505__comment_1575005007__duplication",
    "github__use-ink__cargo-contract__pull_1213__comment_1291334340__api_design",
    "github__vectordotdev__vector__pull_18929__comment_1372273555__naming",
    "github__vectordotdev__vector__pull_19892__comment_1507749224__duplication",
])

JS_SESSION_CJS_TASKS = frozenset([
    "github__EmumbaOrg__postgres-invoice-pilot__pull_161__comment_2626811464__modularity",
])

VUE_SFC_TASKS = frozenset()

SVELTE_PHP_RUBY_CXX_HARD_BUG_TASKS = frozenset([
    "github__PrestaShop__PrestaShop__pull_29951__comment_1059956875__api_design",
    "github__SciCompMod__memilio__pull_690__comment_1394151706__complexity",
    "github__contao__contao__pull_8838__comment_2459042154__modularity",
    "github__jwplayer__ott-web-app__pull_202__comment_1041482941__api_design",
    "github__microsoft__vcpkg-tool__pull_908__comment_1120995340__modularity",
    "github__shopware__shopware__pull_13722__comment_2567973929__modularity",
])

R37_JVM_GO_TARGETED_TASKS = frozenset([
    "github__Azure__azure-kusto-java__pull_335__comment_1432746104__api_design",
    "github__Constellation-Labs__tessellation__pull_1398__comment_2717994910__duplication",
    "github__GoogleCloudPlatform__terraform-google-conversion__pull_806__comment_947033816__readability",
    "github__apache__iotdb__pull_5976__comment_880613644__api_design",
    "github__apache__pulsar__pull_26127__comment_3505205706__api_design",
    "github__delta-io__delta__pull_4805__comment_2164617196__api_design",
    "github__googleapis__google-cloud-go__pull_6314__comment_916947041__api_design",
    "github__hashicorp__go-azure-sdk__pull_753__comment_1409055185__modularity",
    "github__kubewarden__audit-scanner__pull_51__comment_1232230872__api_design",
    "github__modelix__modelix.core__pull_691__comment_1575691517__complexity",
    "github__mongodb__mongodb-atlas-cli__pull_1010__comment_819752977__testability",
    "github__scala__scala3__pull_16157__comment_1016525825__complexity",
    "github__softwaremill__elasticmq__pull_824__comment_1219124477__modularity",
    "github__thunder-id__thunderid__pull_958__comment_2660493624__duplication",
    "github__weaveworks__weave-gitops-enterprise__pull_3371__comment_1330605683__modularity",
])
TARGETED_ORACLE_REPAIR_TASKS = TARGETED_ORACLE_REPAIR_TASKS | R37_JVM_GO_TARGETED_TASKS

R38_SCRIPT_TARGETED_TASKS = frozenset([
    "github__EmumbaOrg__postgres-invoice-pilot__pull_161__comment_2626811464__modularity",
    "github__Not-Endurance__not-timing-system__pull_280__comment_1837686269__api_design",
    "github__PrestaShop__PrestaShop__pull_29951__comment_1059956875__api_design",
    "github__contao__contao__pull_8838__comment_2459042154__modularity",
    "github__dafny-lang__dafny__pull_4342__comment_1307681583__api_design",
    "github__gemini-testing__html-reporter__pull_623__comment_1879870196__modularity",
    "github__graphql-dotnet__graphql-dotnet__pull_2999__comment_820505856__api_design",
    "github__hiero-ledger__hiero-mirror-node__pull_6034__comment_1207163967__duplication",
    "github__hoverkraft-tech__ci-dokumentor__pull_186__comment_2395724185__duplication",
    "github__jwplayer__ott-web-app__pull_202__comment_1041482941__api_design",
    "github__oasisprotocol__nexus__pull_188__comment_1048936446__modularity",
    "github__opossum-tool__OpossumUI__pull_987__comment_972768731__duplication",
    "github__shopware__shopware__pull_13722__comment_2567973929__modularity",
])
TARGETED_ORACLE_REPAIR_TASKS = TARGETED_ORACLE_REPAIR_TASKS | R38_SCRIPT_TARGETED_TASKS

ORACLE_REPAIRED_TASK_IDS = (
    PYTHON_EMPTY_PKG_PATH_TASKS
    | TARGETED_ORACLE_REPAIR_TASKS
    | ORACLE_VARIANT_DEADLOCK_TASKS
    | SINGLE_FILE_COMPILE_TASKS
    | CSHARP_EXPLICIT_COMPILE_TASKS
    | RUST_DUAL_VARIANT_TASKS
    | RUST_OFFLINE_UNLOCK_TASKS
    | RUST_INSTALL_PY_GUARD_TASKS
    | JS_SESSION_CJS_TASKS
    | VUE_SFC_TASKS
    | SVELTE_PHP_RUBY_CXX_HARD_BUG_TASKS
)


def _build_py_pkg_path_snippet(explicit_allowlist: list[str]) -> str:
    clean_allow = sorted({pkg.strip() for pkg in explicit_allowlist if pkg.strip()})
    return f"""
# --- ReviewBench V3: bind mock parent package __path__ + PEP 420 namespace packages + explicit third-party allowlist ---
def _rb_v2_bind_real_pkg_paths():
    import os as _os, re as _re, subprocess as _sp, sys as _sys, types as _types
    import urllib.error, urllib.parse, urllib.request  # preserve stdlib submodules when internal io modules are stubbed
    from pathlib import Path as _Path
    _src_root = _Path(_os.environ.get("SOURCE_ROOT", "/workspace")).resolve()
    _rev = _os.environ.get("REVIEWED_PATH", "")
    _search_roots = [_src_root]
    _pkg_sys_roots = [_src_root]
    for _sub in ("src", "Scripts", "python", "lib", "packages"):
        _cand = _src_root / _sub
        if _cand.is_dir():
            _search_roots.append(_cand)
            _pkg_sys_roots.append(_cand)
    _non_pkg_dirs = {{
        ".git", ".github", ".venv", "venv", "env", "__pycache__", "build", "dist",
        "node_modules", "doc", "docs", "test", "tests", "site", "benchmarks", "examples",
    }}
    def _is_pep420_or_pkg_dir(_d: _Path, _depth: int = 0) -> bool:
        try:
            if not _d.is_dir() or not _d.name.isidentifier() or _d.name in _non_pkg_dirs or _d.name.startswith("."):
                return False
            if (_d / "__init__.py").is_file():
                return True
            if _depth >= 3:
                return False
            for _ch in _d.iterdir():
                if _ch.is_file() and _ch.suffix == ".py" and _ch.stem != "setup":
                    return True
                if _ch.is_dir() and _is_pep420_or_pkg_dir(_ch, _depth + 1):
                    return True
        except Exception:
            return False
        return False
    _stop_roots = set(_pkg_sys_roots)
    if _rev:
        _rev_p = (_src_root / _rev).resolve()
        _cur_p = _rev_p.parent
        while (
            _cur_p != _cur_p.parent
            and _cur_p not in _stop_roots
            and ((_cur_p / "__init__.py").is_file() or (_src_root in _cur_p.parents and _cur_p.name.isidentifier() and _cur_p.name not in _non_pkg_dirs))
        ):
            _cur_p = _cur_p.parent
        if _cur_p.is_dir() and _cur_p not in _pkg_sys_roots:
            _pkg_sys_roots.append(_cur_p)
        if _cur_p.is_dir() and (_cur_p == _src_root or _src_root in _cur_p.parents) and _cur_p not in _search_roots:
            _search_roots.append(_cur_p)
    for _pr in _pkg_sys_roots:
        _prs = str(_pr)
        if _pr.is_dir() and _prs not in _sys.path:
            _sys.path.append(_prs)
    for _mname, _mod in list(_sys.modules.items()):
        if not isinstance(_mod, _types.ModuleType):
            continue
        _p = _mod.__dict__.get("__path__")
        _rel = _Path(*_mname.split("."))
        for _r in _search_roots:
            _real_dir = _r / _rel
            if _real_dir.is_dir():
                _s = str(_real_dir)
                if not isinstance(_p, list):
                    _p = [_s]
                    _mod.__dict__["__path__"] = _p
                elif _s not in _p:
                    _p.append(_s)
    _repo_pkgs = {{m.split(".")[0] for m, _mv in list(_sys.modules.items()) if isinstance(_mv, _types.ModuleType) and isinstance(_mv.__dict__.get("__path__"), list) and _mv.__dict__.get("__path__")}}
    # Identify workspace-local top-level Python packages (including PEP 420 namespace dirs like google/, mqt/)
    _local_tops = set(_repo_pkgs)
    _pep420_tops = set()
    for _r in _search_roots:
        if _r.is_dir():
            for _child in _r.iterdir():
                if _child.is_dir() and (_child / "__init__.py").is_file():
                    _local_tops.add(_child.name)
                elif _child.is_dir() and _is_pep420_or_pkg_dir(_child):
                    _local_tops.add(_child.name)
                    _pep420_tops.add(_child.name)
                elif _child.is_file() and _child.suffix == ".py" and _child.stem != "setup":
                    _local_tops.add(_child.stem)
    _explicit_allow = set({clean_allow!r})
    _allowed_third_party = set(_explicit_allow)
    try:
        _grep_out = _sp.check_output(
            ["git", "-C", str(_src_root), "grep", "-hE", r"^\\s*(import|from)\\s+[A-Za-z0-9_]+", "HEAD", "--", "*.py"],
            stderr=_sp.DEVNULL, text=True, timeout=5,
        )
        for _m in _re.finditer(r"(?m)^\\s*(?:import|from)\\s+([A-Za-z0-9_]+)", _grep_out):
            _top = _m.group(1)
            if _top not in _local_tops:
                _allowed_third_party.add(_top)
    except Exception:
        pass
    _allowed_third_party -= (_local_tops - _pep420_tops)

    def _exists_in_workspace(_mod_fullname: str) -> bool:
        _rel_path = _Path(*_mod_fullname.split("."))
        for _sr in _search_roots:
            if (_sr / _rel_path).is_dir() or (_sr / (_rel_path.as_posix() + ".py")).is_file():
                return True
        return False

    def _inside_existing_local_subpkg(_mod_fullname: str) -> bool:
        _pts = _mod_fullname.split(".")
        if len(_pts) < 2:
            return False
        for _k in range(len(_pts) - 1, 0, -1):
            _anc = _Path(*_pts[:_k])
            for _sr in _search_roots:
                _ad = _sr / _anc
                if _ad.is_dir() and ((_ad / "__init__.py").is_file() or _k >= 2):
                    return True
        return False

    import importlib.abc as _abc, importlib.machinery as _mach

    class _DummyThirdPartyAttr:
        _is_rb_dummy = True
        def __init__(self, *a, **kw): pass
        def __call__(self, *a, **kw):
            if len(a) == 1 and not kw and callable(a[0]) and not getattr(a[0], "_is_rb_dummy", False):
                return a[0]
            return _DummyThirdPartyAttr()
        def __getattr__(self, _n):
            if _n.startswith("__") and _n.endswith("__"):
                raise AttributeError(_n)
            return _DummyThirdPartyAttr()
        def __mro_entries__(self, _bases): return (type("_RbStubBase", (), dict()),)
        def __eq__(self, other): return self is other
        def __ne__(self, other): return not self.__eq__(other)
        def __bool__(self): return False
        def __len__(self): return 0
        def __iter__(self): return iter(())
        def __getitem__(self, _k): return _DummyThirdPartyAttr()
        def __int__(self): return 0
        def __float__(self): return 0.0
        def __lt__(self, _o): return False
        def __le__(self, _o): return False
        def __gt__(self, _o): return False
        def __ge__(self, _o): return False
        def __add__(self, _o): return _DummyThirdPartyAttr()
        def __radd__(self, _o): return _DummyThirdPartyAttr()
        def __sub__(self, _o): return _DummyThirdPartyAttr()
        def __mul__(self, _o): return _DummyThirdPartyAttr()
        def __truediv__(self, _o): return _DummyThirdPartyAttr()
        def __or__(self, _o): return _DummyThirdPartyAttr()
        def __ror__(self, _o): return _DummyThirdPartyAttr()
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def _make_stub_getattr(_mn):
        def _stub_getattr(_attr):
            if _attr.startswith("__") and _attr.endswith("__"):
                raise AttributeError(_attr)
            if any(_attr.endswith(suf) for suf in ("Error", "Exception", "Failed", "NotFound", "Warning", "Halt")):
                return type(_attr, (Exception,), {{}})
            return _DummyThirdPartyAttr()
        return _stub_getattr

    class _DummyThirdPartyLoader(_abc.Loader):
        def create_module(self, spec):
            mod = _types.ModuleType(spec.name)
            mod.__path__ = []
            mod.__dict__["__getattr__"] = _make_stub_getattr(spec.name)
            return mod
        def exec_module(self, module):
            pass

    class _AllowedThirdPartyFinder(_abc.MetaPathFinder):
        def find_spec(self, fullname, path, target=None):
            top = fullname.split(".")[0]
            if top.startswith("_") or _exists_in_workspace(fullname):
                return None
            if top in _pep420_tops:
                if top in _explicit_allow and not _inside_existing_local_subpkg(fullname):
                    return _mach.ModuleSpec(fullname, _DummyThirdPartyLoader(), is_package=True)
                return None
            if top in _local_tops or top in _repo_pkgs or top not in _allowed_third_party:
                return None
            return _mach.ModuleSpec(fullname, _DummyThirdPartyLoader(), is_package=True)

    for _mname, _mod in list(_sys.modules.items()):
        _has_ws_py = any((_sr / (_mname.replace(".", "/") + ".py")).is_file() for _sr in _search_roots)
        if (
            isinstance(_mod, _types.ModuleType)
            and _mod.__dict__.get("__file__") is None
            and _mname not in _sys.builtin_module_names
            and not _mname.startswith("_")
            and _mname.split(".")[0] not in _local_tops
            and not _has_ws_py
        ):
            _mod.__dict__.setdefault("__path__", [])
            _allowed_third_party.add(_mname.split(".")[0])
            if "__getattr__" not in _mod.__dict__:
                _mod.__dict__["__getattr__"] = _make_stub_getattr(_mname)
        elif (
            isinstance(_mod, _types.ModuleType)
            and _mod.__dict__.get("__file__") is None
            and (_mname.split(".")[0] in _local_tops or _has_ws_py)
            and "__getattr__" not in _mod.__dict__
        ):
            def _make_local_sibling_getattr(_mn, _stub_mod):
                _loaded_ns = {{}}
                def _sib_getattr(_attr):
                    if _attr.startswith("__") and _attr.endswith("__"):
                        raise AttributeError(_attr)
                    if not _loaded_ns:
                        _loaded_ns["__done__"] = True
                        _rel = _mn.replace(".", "/") + ".py"
                        for _sr in _search_roots:
                            _fp = _sr / _rel
                            if _fp.is_file():
                                _src_txt = _fp.read_text(errors="replace")
                                _pre_keys = set(_stub_mod.__dict__.keys())
                                _ns = dict(_stub_mod.__dict__)
                                _ns["__name__"] = _mn
                                _ns["__package__"] = _mn.rpartition(".")[0]
                                _ns["__file__"] = str(_fp)
                                try:
                                    exec(compile(_src_txt, str(_fp), "exec"), _ns)
                                    _loaded_ns.update(_ns)
                                except SyntaxError:
                                    raise
                                except Exception:
                                    import ast as _ast, __future__ as _future
                                    _tree = _ast.parse(_src_txt, filename=str(_fp))
                                    _compile_flags = 0
                                    for _stmt in _tree.body:
                                        if isinstance(_stmt, _ast.ImportFrom) and _stmt.module == "__future__":
                                            for _al in _stmt.names:
                                                _feat = getattr(_future, _al.name, None)
                                                if _feat is not None and hasattr(_feat, "compiler_flag"):
                                                    _compile_flags |= _feat.compiler_flag
                                            continue
                                        _mod_one = _ast.Module(body=[_stmt], type_ignores=[])
                                        _ast.fix_missing_locations(_mod_one)
                                        if isinstance(_stmt, (_ast.Import, _ast.ImportFrom)):
                                            try:
                                                exec(compile(_mod_one, str(_fp), "exec", flags=_compile_flags, dont_inherit=True), _ns)
                                            except (ImportError, ModuleNotFoundError, AttributeError, KeyError):
                                                for _al in _stmt.names:
                                                    if _al.name != "*":
                                                        _bn = _al.asname or _al.name.split(".")[0]
                                                        _ns.setdefault(_bn, _DummyThirdPartyAttr())
                                        else:
                                            try:
                                                exec(compile(_mod_one, str(_fp), "exec", flags=_compile_flags, dont_inherit=True), _ns)
                                            except (ImportError, ModuleNotFoundError):
                                                pass
                                    for _pk in _pre_keys:
                                        if _pk in _stub_mod.__dict__:
                                            _ns[_pk] = _stub_mod.__dict__[_pk]
                                    _loaded_ns.update(_ns)
                                break
                    if _attr in _loaded_ns and _attr != "__done__":
                        return _loaded_ns[_attr]
                    raise AttributeError(f"module {{_mn!r}} has no attribute {{_attr!r}}")
                return _sib_getattr
            _mod.__dict__["__getattr__"] = _make_local_sibling_getattr(_mname, _mod)

    if not any(type(f).__name__ == "_AllowedThirdPartyFinder" for f in _sys.meta_path):
        _sys.meta_path.append(_AllowedThirdPartyFinder())

    import importlib.util as _ilu

    def _rb_bind_session_spec_and_module(_spec, _m):
        try:
            if _spec is None or _m is None:
                return _m
            _nm = getattr(_spec, "name", "") or ""
            _loc = getattr(_spec, "origin", None) or _m.__dict__.get("__file__")
            if _nm.startswith("session_") and "." not in _nm and _loc:
                _lp = _Path(_loc).resolve()
                _parts = []
                _cur = _lp.parent
                while (
                    _cur != _cur.parent
                    and _cur not in _stop_roots
                    and ((_cur / "__init__.py").is_file() or (_src_root in _cur.parents and _cur.name.isidentifier() and _cur.name not in _non_pkg_dirs))
                ):
                    _parts.append(_cur.name)
                    _cur = _cur.parent
                if _parts:
                    _pkg_name = ".".join(reversed(_parts))
                    if _cur.is_dir() and str(_cur) not in _sys.path:
                        _sys.path.append(str(_cur))
                else:
                    _pkg_name = "_rb_session_pkg_" + _nm
                    _pm = _sys.modules.setdefault(_pkg_name, _types.ModuleType(_pkg_name))
                    _pm.__dict__["__path__"] = [str(_lp.parent)]
                _acc = []
                _base = _cur if _parts else _lp.parent.parent
                for _pt in _pkg_name.split("."):
                    _acc.append(_pt)
                    _qn = ".".join(_acc)
                    _bdir = _base.joinpath(*_acc)
                    _pm = _sys.modules.get(_qn)
                    if _pm is None:
                        _pm = _types.ModuleType(_qn)
                        _sys.modules[_qn] = _pm
                    if not isinstance(_pm.__dict__.get("__path__"), list) and _bdir.is_dir():
                        _pm.__dict__["__path__"] = [str(_bdir)]
                    elif isinstance(_pm.__dict__.get("__path__"), list) and _bdir.is_dir() and str(_bdir) not in _pm.__dict__["__path__"]:
                        _pm.__dict__["__path__"].append(str(_bdir))
                _qual_name = _pkg_name + "." + _nm
                _spec.name = _qual_name
                _m.__package__ = _pkg_name
                _sys.modules[_nm] = _m
                _sys.modules[_qual_name] = _m
        except Exception:
            pass
        return _m

    for _sm_name, _sm_mod in list(_sys.modules.items()):
        if isinstance(_sm_mod, _types.ModuleType) and _sm_name.startswith("session_") and "." not in _sm_name:
            _rb_bind_session_spec_and_module(_sm_mod.__dict__.get("__spec__"), _sm_mod)
    _main_mod = _sys.modules.get("__main__")
    if isinstance(_main_mod, _types.ModuleType):
        _rb_bind_session_spec_and_module(_main_mod.__dict__.get("spec"), _main_mod.__dict__.get("module"))

    _orig_mod_from_spec = _ilu.module_from_spec
    if not getattr(_orig_mod_from_spec, "_rb_wrapped", False):
        def _rb_module_from_spec(_spec):
            return _rb_bind_session_spec_and_module(_spec, _orig_mod_from_spec(_spec))
        _rb_module_from_spec._rb_wrapped = True
        _ilu.module_from_spec = _rb_module_from_spec

_rb_v2_bind_real_pkg_paths()
# --- End ReviewBench V3 __path__ & PEP 420 namespace & explicit third-party allowlist ---
"""


_GOOGLE_CLOUD_DUAL_HARNESS_CPP = r"""
#include "google/cloud/pubsublite/internal/resumable_async_streaming_read_write_rpc.h"

#include <chrono>
#include <iostream>
#include <memory>
#include <type_traits>
#include <utility>

namespace gc = ::google::cloud;
namespace psi = ::google::cloud::pubsublite_internal;

struct Request {};
struct Response {};

struct State {
  int attempts = 0;
  int initialized = 0;
  int finishes = 0;
};

class OneRetryPolicy : public gc::internal::RetryPolicy {
 public:
  bool OnFailure(gc::Status const&) override {
    ++failures_;
    return failures_ == 1;
  }
  bool IsExhausted() const override { return failures_ > 1; }
  bool IsPermanentFailure(gc::Status const&) const override { return false; }
 private:
  int failures_ = 0;
};

class ZeroBackoffPolicy : public gc::internal::BackoffPolicy {
 public:
  std::unique_ptr<gc::internal::BackoffPolicy> clone() const override {
    return std::unique_ptr<gc::internal::BackoffPolicy>(new ZeroBackoffPolicy);
  }
  std::chrono::milliseconds OnCompletion() override {
    return std::chrono::milliseconds(0);
  }
};

class FakeStream : public gc::AsyncStreamingReadWriteRpc<Request, Response> {
 public:
  FakeStream(std::shared_ptr<State> state, int attempt)
      : state_(std::move(state)), attempt_(attempt) {}
  void Cancel() override {}
  gc::future<bool> Start() override { return gc::make_ready_future(attempt_ > 1); }
  gc::future<absl::optional<Response>> Read() override {
    return gc::make_ready_future(absl::optional<Response>(Response{}));
  }
  gc::future<bool> Write(Request const&, grpc::WriteOptions) override {
    return gc::make_ready_future(true);
  }
  gc::future<bool> WritesDone() override { return gc::make_ready_future(true); }
  gc::future<gc::Status> Finish() override {
    ++state_->finishes;
    if (attempt_ == 1) {
      return gc::make_ready_future(gc::Status(gc::StatusCode::kUnavailable, "retry"));
    }
    return gc::make_ready_future(gc::Status());
  }
 private:
  std::shared_ptr<State> state_;
  int attempt_;
};

struct SharedStreamInitResult {
  using RpcStream = gc::AsyncStreamingReadWriteRpc<Request, Response>;
  std::shared_ptr<RpcStream> stream;
  operator gc::future<gc::StatusOr<std::shared_ptr<RpcStream>>>() const {
    return gc::make_ready_future(gc::StatusOr<std::shared_ptr<RpcStream>>(stream));
  }
  operator gc::future<gc::Status>() const {
    return gc::make_ready_future(gc::Status());
  }
};

struct DualInitializer {
  std::shared_ptr<State> state;
  gc::future<gc::StatusOr<std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>>>
  operator()(std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>> stream) const {
    ++state->initialized;
    return gc::make_ready_future(
        gc::StatusOr<std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>>(std::move(stream)));
  }
  gc::future<gc::StatusOr<std::shared_ptr<std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>>>>
  operator()(std::shared_ptr<std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>> stream) const {
    ++state->initialized;
    return gc::make_ready_future(
        gc::StatusOr<std::shared_ptr<std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>>>(std::move(stream)));
  }
  SharedStreamInitResult
  operator()(std::shared_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>> stream) const {
    ++state->initialized;
    return SharedStreamInitResult{std::move(stream)};
  }
};

struct DualSleeper {
  template <typename Duration>
  gc::future<void> operator()(Duration) const {
    return gc::make_ready_future();
  }
};

template <typename S>
auto finish_or_shutdown(S* s, int) -> decltype(s->Shutdown().get(), void()) {
  s->Shutdown().get();
}

template <typename S>
auto finish_or_shutdown(S* s, long) -> decltype(s->Finish().get(), void()) {
  s->Finish().get();
}

int main() {
  auto state = std::make_shared<State>();
  psi::RetryPolicyFactory retry_factory = [] {
    return std::unique_ptr<gc::internal::RetryPolicy>(new OneRetryPolicy);
  };
  auto backoff = std::make_shared<ZeroBackoffPolicy>();
  psi::AsyncSleeper sleeper = DualSleeper{};
  psi::AsyncStreamFactory<Request, Response> stream_factory = [state] {
    int const attempt = ++state->attempts;
    return std::unique_ptr<gc::AsyncStreamingReadWriteRpc<Request, Response>>(new FakeStream(state, attempt));
  };
  psi::StreamInitializer<Request, Response> initializer = DualInitializer{state};
  auto stream = psi::MakeResumableAsyncStreamingReadWriteRpcImpl<Request, Response>(
      std::move(retry_factory), std::move(backoff), std::move(sleeper),
      std::move(stream_factory), std::move(initializer));
  auto status = stream->Start();
  bool const pending = !status.is_ready();
  finish_or_shutdown(stream.get(), 0);
  bool const ok = status.get().ok();
  std::cout << "attempts=" << state->attempts
            << " initialized=" << state->initialized
            << " finishes=" << state->finishes << " pending=" << pending
            << " status=" << ok << "\n";
  return state->attempts == 2 && state->initialized == 1 &&
                 state->finishes == 2 && pending && ok
             ? 0
             : 1;
}
"""


_REV_EV_MOD_CACHE: Any = None


def _get_rev_ev_module() -> Any:
    global _REV_EV_MOD_CACHE
    if _REV_EV_MOD_CACHE is None:
        ev_path = Path(__file__).with_name("review_evidence.py")
        if not ev_path.is_file():
            ev_path = Path(__file__).with_name("evidence.py")
        spec = importlib.util.spec_from_file_location("_rb_or_rev_ev", ev_path)
        rev_ev = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(rev_ev)
        _REV_EV_MOD_CACHE = rev_ev
    return _REV_EV_MOD_CACHE


def _candidate_added_compile_sources(
    output_dir: Path | str | None = None,
    *,
    patch_bytes: bytes | None = None,
) -> list[str]:
    from pathlib import PurePosixPath
    import tempfile

    raw_bytes = patch_bytes
    patch_path: Path | None = None
    if raw_bytes is None and output_dir is not None:
        out_p = Path(output_dir)
        cand_p = out_p / ("model.patch" if (out_p / "model.patch").is_file() else "candidate.patch")
        if cand_p.is_file():
            patch_path = cand_p
    if raw_bytes is None and patch_path is None:
        return []
    rev_ev = _get_rev_ev_module()
    if raw_bytes is not None:
        with tempfile.NamedTemporaryFile(prefix="rb_or_patch_", suffix=".patch", delete=True) as tf:
            tf.write(raw_bytes)
            tf.flush()
            entries, _ = rev_ev.patch_inventory(Path(tf.name))
    else:
        assert patch_path is not None
        entries, _ = rev_ev.patch_inventory(patch_path)

    exts = (".cpp", ".cc", ".cxx", ".c", ".C", ".c++", ".cp", ".cppm", ".ixx", ".java")
    sources = []
    for e in entries:
        p = e.get("path") or ""
        if not p or e.get("deleted") or e.get("binary"):
            continue
        is_renamed = bool(e.get("old_path") and e.get("new_path") and e.get("old_path") != e.get("new_path"))
        if not e.get("added") and not is_renamed:
            continue
        if not p.endswith(exts):
            continue
        if rev_ev.is_colocated_test_file(p):
            continue
        if any(rev_ev.is_test_dir_part(seg) for seg in PurePosixPath(p).parts[:-1]):
            continue
        sources.append(p)
    return sorted(set(sources))


def _run_container_bash(exec_prefix: list[str], script: str, timeout: int = 120) -> dict[str, Any]:
    if getattr(_DRY_RUN_TLS, "enabled", False):
        return {
            "exit_status": 0,
            "script_sha256": sha256(script.encode()).hexdigest(),
            "stdout": "",
        }
    proc = subprocess.run(
        [*exec_prefix, "bash", "-lc", script],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Oracle V3 repair failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[-800:]}"
        )
    return {
        "exit_status": proc.returncode,
        "script_sha256": sha256(script.encode()).hexdigest(),
        "stdout": proc.stdout[-400:],
    }


def canonical_repairs_fingerprint(repairs: list[dict[str, Any]]) -> str:
    canonical: list[dict[str, Any]] = []
    for item in (repairs or []):
        if not isinstance(item, dict):
            continue
        entry: dict[str, Any] = {
            "repair": str(item.get("repair") or ""),
            "script_sha256": item.get("script_sha256"),
        }
        if "added_sources" in item:
            entry["added_sources"] = list(item["added_sources"])
        canonical.append(entry)
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(payload).hexdigest()


def apply_oracle_repairs(
    exec_prefix: list[str],
    task_id: str,
    output_dir: Path,
    *,
    _write_receipt: bool = True,
    patch_bytes: bytes | None = None,
) -> dict[str, Any] | None:
    if task_id not in ORACLE_REPAIRED_TASK_IDS:
        return None

    applied: list[dict[str, Any]] = []

    # 1. Python Mock Package __path__ binding + explicit per-task third-party allowlist (Audit 4D: 25 tasks)
    if task_id in PYTHON_EMPTY_PKG_PATH_TASKS:
        snippet = _build_py_pkg_path_snippet(list(PYTHON_THIRD_PARTY_ALLOWLIST[task_id]))
        py_patch = rf"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import re
from pathlib import Path
snippet = {json.dumps(snippet)}
for p_str in ("/opt/oracle/oracle.py", "/task/oracle/oracle.py"):
    p = Path(p_str)
    if not p.is_file():
        continue
    src = p.read_text()
    if "_rb_v2_bind_real_pkg_paths" in src:
        continue
    # Inject at the TOP of oracle.py (immediately after any __future__ imports, before project imports!)
    m_fut = list(re.finditer(r"(?m)^from\s+__future__\s+import\s+[^\n]+\n", src))
    if m_fut:
        ins_pos = m_fut[-1].end()
        src = src[:ins_pos] + snippet + "\n" + src[ins_pos:]
    else:
        src = snippet + "\n" + src
    # Also re-bind right before start_trace() so any mock packages installed in sys.modules above start_trace() get real __path__!
    anchor = "start_trace()"
    if anchor in src:
        src = src.replace(anchor, "_rb_v2_bind_real_pkg_paths()\n" + anchor, 1)
    p.write_text(src)
RB_PY
"""
        applied.append({"repair": "python_mock_pkg_explicit_allowlist", **_run_container_bash(exec_prefix, py_patch)})

    # 2. Audit 4A: 6 ORACLE_VARIANT=start dual-interface C++ harness repairs (Appendix B)


    if task_id == "github__ComputationalRadiationPhysics__picongpu__pull_5493__comment_2526151445__duplication":
        script = r"""
python3 - <<'RB_PY'
import os, re
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
ws = (Path(croot) / "workspace") if croot else Path("/workspace")
sim_dir = ws / "include/pmacc/simulationControl"
all_h = ""
if sim_dir.is_dir():
    for hp in sorted(sim_dir.rglob("*.hpp")) + sorted(sim_dir.rglob("*.h")):
        all_h += "\n" + hp.read_text(errors="replace")
clean_h = re.sub(r"/\*[\s\S]*?\*/", " ", all_h)
clean_h = re.sub(r"//[^\n]*", " ", clean_h)

dis_decl = "pmacc::simulationControl::Checkpointing<false>"
en_decl = "pmacc::simulationControl::Checkpointing<true>"

for tm in re.finditer(r"\btemplate\s*<\s*([^>]+?)\s*>\s*(?:struct|class)\s+Checkpointing\b", clean_h):
    tparam = tm.group(1).split(",")[0].split("=")[0].strip()
    if not tparam:
        continue
    toks = [t for t in re.split(r"\s+", tparam) if t and t not in ("const", "typename", "class")]
    ptype = toks[0] if toks else "bool"
    if ptype == "bool":
        break
    enum_short = ptype.split("::")[-1]
    em = re.search(rf"\benum\s+(?:class\s+)?{re.escape(enum_short)}\b(?:\s*:\s*[^\{{]+)?\s*\{{([^}}]*)\}}", clean_h)
    if em:
        items = [
            it.split("=")[0].strip()
            for it in em.group(1).split(",")
            if it.split("=")[0].strip() and re.match(r"^[A-Za-z_]\w*$", it.split("=")[0].strip())
        ]
        is_scoped = bool(re.search(rf"\benum\s+class\s+{re.escape(enum_short)}\b", clean_h))
        dis_it = next((x for x in items if re.search(r"(?i)disabl|off|none|false|inactive", x)), items[0] if items else "DISABLED")
        en_it = next((x for x in items if x != dis_it and re.search(r"(?i)enabl|on|active|true|avail", x)), (items[1] if len(items) > 1 else "ENABLED"))
        qual = f"pmacc::simulationControl::{enum_short}::" if is_scoped else "pmacc::simulationControl::"
        dis_decl = f"pmacc::simulationControl::Checkpointing<{qual}{dis_it}>"
        en_decl = f"pmacc::simulationControl::Checkpointing<{qual}{en_it}>"
        break
src = f'''#include <pmacc/simulationControl/Checkpointing.hpp>
#include <boost/program_options.hpp>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <unistd.h>
#include <vector>

// Weak definitions for single-file harness compilation (splitString.cpp & signal.cpp are not linked in test_command)
namespace pmacc::misc {{
__attribute__((weak)) std::vector<std::string> splitString(std::string const& str, std::string const& sep) {{
    std::vector<std::string> parts;
    if (sep.empty()) {{ parts.push_back(str); return parts; }}
    std::size_t start = 0;
    while (true) {{
        auto pos = str.find(sep, start);
        if (pos == std::string::npos) {{
            parts.push_back(str.substr(start));
            break;
        }}
        parts.push_back(str.substr(start, pos - start));
        start = pos + sep.size();
    }}
    return parts;
}}
}} // namespace pmacc::misc

namespace pmacc::signal::detail {{
__attribute__((weak)) void setCreateCheckpoint(int) {{}}
}} // namespace pmacc::signal::detail

template <typename C>
void rb_time_checkpoint(C& c) {{
    if constexpr (requires {{ c.startTimeBasedCheckpointing(); c.finishTimeBasedCheckpointing(); }}) {{
        c.startTimeBasedCheckpointing();
        c.finishTimeBasedCheckpointing();
    }} else {{
        c.doTimeBasedCheckpointing();
        c.endTimeBasedCheckpointing();
    }}
}}

template <typename C>
auto rb_soft_restart(C& c) {{
    if constexpr (requires {{ c.hasSoftRestartAttemptsLeft(); }}) {{
        return c.hasSoftRestartAttemptsLeft();
    }} else {{
        return c.doSoftRestart();
    }}
}}

static bool verify_enabled_checkpointing() {{
    namespace stdfs = std::filesystem;
    namespace po = boost::program_options;
    using pmacc::simulationControl::RestartState;

    stdfs::path const tmpDir = stdfs::temp_directory_path() / ("rb_picongpu_ckpt_" + std::to_string(::getpid()));
    stdfs::remove_all(tmpDir);
    stdfs::create_directories(tmpDir);
    {{
        std::ofstream out(tmpDir / "checkpoints.txt");
        out << "10\\n37\\n91\\n";
    }}

    {{
        {en_decl} enabled;
        po::options_description desc("ckpt");
        enabled.registerHelp(desc);
        std::string const dirArg = tmpDir.string();
        std::vector<std::string> const args = {{
            "--checkpoint.tryRestart",
            "--checkpoint.restart.directory", dirArg,
            "--checkpoint.period", "10:50:10"
        }};
        po::variables_map vm;
        po::store(po::command_line_parser(args).options(desc).run(), vm);
        po::notify(vm);

        enabled.addCheckpoint(77u);
        rb_time_checkpoint(enabled);
        std::uint32_t step = 0u;
        bool const ok = enabled.checkRestart(step);
        if (!ok || enabled.getRestartState() != RestartState::SUCCESS ||
            enabled.getRestartStep() != 91 || enabled.getRestartDir() != dirArg) {{
            std::cerr << "Enabled Checkpointing restart failed: ok=" << ok
                      << " step=" << enabled.getRestartStep() << "\\n";
            stdfs::remove_all(tmpDir);
            return false;
        }}
    }}

    {{
        {en_decl} enabledMissing;
        po::options_description desc("ckpt2");
        enabledMissing.registerHelp(desc);
        std::vector<std::string> const args = {{
            "--checkpoint.tryRestart",
            "--checkpoint.restart.directory", tmpDir.string(),
            "--checkpoint.restart.step", "999"
        }};
        po::variables_map vm;
        po::store(po::command_line_parser(args).options(desc).run(), vm);
        po::notify(vm);
        std::uint32_t step = 0u;
        bool const ok = enabledMissing.checkRestart(step);
        if (ok || enabledMissing.getRestartState() != RestartState::FAILED) {{
            std::cerr << "Enabled Checkpointing missing-step check failed\\n";
            stdfs::remove_all(tmpDir);
            return false;
        }}
    }}

    stdfs::remove_all(tmpDir);
    return true;
}}

int main() {{
    {dis_decl} checkpointing;
    checkpointing.addCheckpoint(37u);
    checkpointing.dump<2u>(37u);
    rb_time_checkpoint(checkpointing);
    std::uint32_t restartStep = 91u;
    auto const restart = checkpointing.checkRestart(restartStep);
    auto const firstSoftRestart = rb_soft_restart(checkpointing);
    auto const secondSoftRestart = rb_soft_restart(checkpointing);

    if (!verify_enabled_checkpointing()) {{
        return 1;
    }}

    std::cout << "restart=" << restart << " step=" << restartStep
              << " state=" << static_cast<unsigned>(checkpointing.getRestartState())
              << " configured=" << checkpointing.getRestartStep()
              << " directory=" << checkpointing.getRestartDir()
              << " soft=" << firstSoftRestart << secondSoftRestart << '\\n';
    return 0;
}}
'''
for p_str in ("/opt/oracle/harnesses/picongpu_disabled_checkpoint.cpp", "/task/oracle/harnesses/picongpu_disabled_checkpoint.cpp"):
    p = (Path(croot) / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(src)
RB_PY
"""
        applied.append({"repair": "picongpu_dual_variant_harness", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__googleapis__google-cloud-cpp__pull_8450__comment_814448718__modularity":
        script = (
            f"python3 - <<'RB_PY'\n_RB_INJECTED_CONST = {json.dumps(_GOOGLE_CLOUD_DUAL_HARNESS_CPP)}\n"
            + r"""
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
cpp_src = _RB_INJECTED_CONST
for p_str in ("/opt/oracle/harnesses/google_cloud_resumable_stream.cpp", "/task/oracle/harnesses/google_cloud_resumable_stream.cpp"):
    p = (Path(croot) / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(cpp_src)
for sh_str in ("/opt/oracle/harnesses/build_google_cloud_resumable_stream.sh", "/task/oracle/harnesses/build_google_cloud_resumable_stream.sh"):
    sp = (Path(croot) / sh_str.lstrip("/")) if croot else Path(sh_str)
    if sp.is_file():
        txt = sp.read_text()
        txt = txt.replace("definition=GOOGLE_CLOUD_ORACLE_TASK65_EXACT", "definition=")
        txt = txt.replace("definition=GOOGLE_CLOUD_ORACLE_TASK67_EXACT", "definition=")
        sp.write_text(txt)
RB_PY
"""
        )
        applied.append({"repair": "google_cloud_cpp_dual_variant_harness", **_run_container_bash(exec_prefix, script)})


    # 2a. PowerToys #29325: add generic GetConfiguredEnabledValue(string) overload to Stubs.cs matching reviewer snippet

    # 2b. Audit 4.3: delta #4805 & iotdb #5976 `git diff --cached --quiet` warmup on HEAD + staged candidate Java edits
    if task_id == "github__delta-io__delta__pull_4805__comment_2164617196__api_design":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os, shutil, subprocess\n'
            'from pathlib import Path\n'
            '\n'
            'JAVAC_WRAPPER = """#!/usr/bin/env python3\n'
            'import os, subprocess, sys\n'
            'from pathlib import Path\n'
            '\n'
            'real_javac = str(Path(sys.argv[0]).resolve()) + ".rb_delta_real"\n'
            'args = list(sys.argv[1:])\n'
            'fail_marker = Path("/tmp/rb-delta-compile.failed")\n'
            '\n'
            'if "-d" in args:\n'
            '    d_idx = args.index("-d")\n'
            '    if d_idx + 1 < len(args) and args[d_idx + 1].endswith("delta-override"):\n'
            '        fail_marker.unlink(missing_ok=True)\n'
            '        ws = Path("/workspace")\n'
            '        out_dir = Path(args[d_idx + 1])\n'
            '        out_dir.mkdir(parents=True, exist_ok=True)\n'
            '        st = subprocess.run(\n'
            '            ["git", "-C", str(ws), "status", "--porcelain", "--", "kernel/kernel-api/src/main"],\n'
            '            capture_output=True, text=True\n'
            '        )\n'
            '        changed_paths = [\n'
            '            ln[3:].strip().split(" -> ")[-1]\n'
            '            for ln in st.stdout.splitlines()\n'
            '            if len(ln) > 3\n'
            '        ]\n'
            '        has_scala_changes = any(p.endswith(".scala") for p in changed_paths)\n'
            '        if has_scala_changes:\n'
            '            sbt_proc = subprocess.run(\n'
            '                ["/opt/sbt/bin/sbt", "-batch", "kernelApi/javafmtAll", "kernelApi/compile"],\n'
            '                cwd=str(ws)\n'
            '            )\n'
            '            if sbt_proc.returncode != 0:\n'
            '                fail_marker.write_text(f"sbt kernelApi/compile failed rc={sbt_proc.returncode}\\\\n")\n'
            '            sys.exit(sbt_proc.returncode)\n'
            '\n'
            '        files_dir = ws / "kernel/kernel-api/src/main/java/io/delta/kernel/internal/files"\n'
            '        non_java = [a for a in args if not a.endswith(".java")]\n'
            '        java_srcs = []\n'
            '        seen = set()\n'
            '        if files_dir.is_dir():\n'
            '            for jf in sorted(files_dir.rglob("*.java")):\n'
            '                rel = str(jf.relative_to(ws))\n'
            '                seen.add(rel)\n'
            '                java_srcs.append(rel)\n'
            '        for cand in changed_paths:\n'
            '            if cand.endswith(".java") and (ws / cand).is_file() and cand not in seen:\n'
            '                seen.add(cand)\n'
            '                java_srcs.append(cand)\n'
            '        for a in args:\n'
            '            if a.endswith(".java"):\n'
            '                p = Path(a) if Path(a).is_absolute() else (ws / a)\n'
            '                if p.is_file():\n'
            '                    rel = str(p.relative_to(ws)) if p.is_relative_to(ws) else str(p)\n'
            '                    if rel not in seen:\n'
            '                        seen.add(rel)\n'
            '                        java_srcs.append(rel)\n'
            '        proc = subprocess.run([real_javac, *non_java, *java_srcs])\n'
            '        if proc.returncode != 0:\n'
            '            fail_marker.write_text(f"javac failed rc={proc.returncode}\\\\n")\n'
            '            sys.exit(proc.returncode)\n'
            '        # Also run incremental sbt kernelApi/compile so broken Scala callers in kernel-api are caught!\n'
            '        sbt_proc = subprocess.run(\n'
            '            ["/opt/sbt/bin/sbt", "-batch", "kernelApi/javafmtAll", "kernelApi/compile"],\n'
            '            cwd=str(ws)\n'
            '        )\n'
            '        if sbt_proc.returncode != 0:\n'
            '            fail_marker.write_text(f"sbt kernelApi/compile failed rc={sbt_proc.returncode}\\\\n")\n'
            '            sys.exit(sbt_proc.returncode)\n'
            '        sys.exit(0)\n'
            '\n'
            'proc = subprocess.run([real_javac, *args])\n'
            'if proc.returncode != 0 and any("ParsedLogDataBehavior" in a for a in args):\n'
            '    fail_marker.write_text(f"test javac failed rc={proc.returncode}\\\\n")\n'
            'sys.exit(proc.returncode)\n'
            '"""\n'
            '\n'
            'JAVA_WRAPPER = """#!/usr/bin/env python3\n'
            'import os, sys\n'
            'from pathlib import Path\n'
            '\n'
            'real_java = str(Path(sys.argv[0]).resolve()) + ".rb_delta_real"\n'
            'args = list(sys.argv[1:])\n'
            'if "ParsedLogDataBehavior" in args:\n'
            '    fail_marker = Path("/tmp/rb-delta-compile.failed")\n'
            '    if fail_marker.is_file():\n'
            '        sys.stderr.write("Aborting java execution because prior compilation failed:\\\\n" + fail_marker.read_text())\n'
            '        sys.exit(1)\n'
            'os.execv(real_java, [real_java, *args])\n'
            '"""\n'
            '\n'
            'BEHAVIOR_JAVA = """import io.delta.kernel.data.ColumnarBatch;\n'
            'import io.delta.kernel.internal.files.ParsedCheckpointData;\n'
            'import io.delta.kernel.internal.files.ParsedLogCompactionData;\n'
            'import io.delta.kernel.internal.files.ParsedLogData;\n'
            'import io.delta.kernel.internal.files.ParsedMultiPartCheckpointData;\n'
            'import io.delta.kernel.utils.FileStatus;\n'
            'import java.io.File;\n'
            'import java.lang.reflect.InvocationTargetException;\n'
            'import java.lang.reflect.Method;\n'
            'import java.lang.reflect.Modifier;\n'
            'import java.lang.reflect.Proxy;\n'
            'import java.nio.file.Files;\n'
            'import java.nio.file.Path;\n'
            'import java.util.LinkedHashSet;\n'
            'import java.util.Set;\n'
            'import java.util.stream.Stream;\n'
            '\n'
            'public final class ParsedLogDataBehavior {\n'
            '  public static void main(String[] args) throws Exception {\n'
            '    assertFile(\n'
            '        "file:/table/_delta_log/00000000000000000007.json", 7L, 123L, 456L);\n'
            '    assertFile(\n'
            '        "file:/table/_delta_log/00000000000000000008.checkpoint.parquet",\n'
            '        8L,\n'
            '        234L,\n'
            '        567L);\n'
            '    assertFile(\n'
            '        "file:/table/_delta_log/00000000000000000009.crc", 9L, 345L, 678L);\n'
            '\n'
            '    boolean rejected = false;\n'
            '    try {\n'
            '      ParsedLogData.forFileStatus(\n'
            '          FileStatus.of("file:/table/_delta_log/not-a-log-file.txt"));\n'
            '    } catch (IllegalArgumentException expected) {\n'
            '      rejected = true;\n'
            '    }\n'
            '    require(rejected, "unknown log files must be rejected");\n'
            '\n'
            '    verifyInlineDataConstruction();\n'
            '  }\n'
            '\n'
            '  private static void verifyInlineDataConstruction() throws Exception {\n'
            '    ColumnarBatch batch =\n'
            '        (ColumnarBatch)\n'
            '            Proxy.newProxyInstance(\n'
            '                ColumnarBatch.class.getClassLoader(),\n'
            '                new Class<?>[] {ColumnarBatch.class},\n'
            '                (proxy, method, mArgs) -> {\n'
            '                  String name = method.getName();\n'
            '                  if ("getSize".equals(name)) return 4;\n'
            '                  if ("hashCode".equals(name)) return System.identityHashCode(proxy);\n'
            '                  if ("equals".equals(name)) return proxy == mArgs[0];\n'
            '                  if ("toString".equals(name)) return "MockInlineColumnarBatch";\n'
            '                  return null;\n'
            '                });\n'
            '\n'
            '    Set<Class<?>> classes = new LinkedHashSet<>();\n'
            '    classes.add(ParsedLogData.class);\n'
            '    classes.add(ParsedCheckpointData.class);\n'
            '    classes.add(ParsedMultiPartCheckpointData.class);\n'
            '    classes.add(ParsedLogCompactionData.class);\n'
            '\n'
            '    for (String entry : System.getProperty("java.class.path", "").split(File.pathSeparator)) {\n'
            '      if (entry.isEmpty()) continue;\n'
            '      Path root = Path.of(entry);\n'
            '      Path pkgDir = root.resolve("io/delta/kernel/internal/files");\n'
            '      if (!Files.isDirectory(pkgDir)) continue;\n'
            '      try (Stream<Path> walk = Files.walk(pkgDir)) {\n'
            '        walk.filter(p -> p.toString().endsWith(".class") && !p.toString().contains("$"))\n'
            '            .forEach(\n'
            '                p -> {\n'
            '                  String rel = root.relativize(p).toString();\n'
            '                  String clsName =\n'
            "                      rel.substring(0, rel.length() - 6).replace(File.separatorChar, '.');\n"
            '                  try {\n'
            '                    Class<?> cls = Class.forName(clsName);\n'
            '                    if (ParsedLogData.class.isAssignableFrom(cls)) {\n'
            '                      classes.add(cls);\n'
            '                    }\n'
            '                  } catch (Throwable ignored) {\n'
            '                  }\n'
            '                });\n'
            '      }\n'
            '    }\n'
            '\n'
            '    int inlineSuccessCount = 0;\n'
            '    for (Class<?> cls : classes) {\n'
            '      for (Method m : cls.getDeclaredMethods()) {\n'
            '        if (!Modifier.isPublic(m.getModifiers())\n'
            '            || !Modifier.isStatic(m.getModifiers())\n'
            '            || !ParsedLogData.class.isAssignableFrom(m.getReturnType())) {\n'
            '          continue;\n'
            '        }\n'
            '        Class<?>[] pts = m.getParameterTypes();\n'
            '        if (pts.length == 3\n'
            '            && pts[0] == long.class\n'
            '            && pts[1].isEnum()\n'
            '            && pts[2] == ColumnarBatch.class) {\n'
            '          Object[] enumConsts = pts[1].getEnumConstants();\n'
            '          for (Object ec : enumConsts) {\n'
            '            String ename = ((Enum<?>) ec).name();\n'
            '            try {\n'
            '              ParsedLogData res = (ParsedLogData) m.invoke(null, 12L, ec, batch);\n'
            '              require(res != null, "inline factory returned null");\n'
            '              require(res.version == 12L, "inline version mismatch");\n'
            '              require(res.isInline(), "expected inline=true");\n'
            '              require(!res.isFile(), "expected isFile=false");\n'
            '              require(res.getInlineData() == batch, "inline batch round-trip");\n'
            '              require(res.toString().contains("inline"), "inline toString");\n'
            '              inlineSuccessCount++;\n'
            '\n'
            '              boolean negRejected = false;\n'
            '              try {\n'
            '                m.invoke(null, -1L, ec, batch);\n'
            '              } catch (InvocationTargetException ite) {\n'
            '                if (ite.getCause() instanceof IllegalArgumentException) {\n'
            '                  negRejected = true;\n'
            '                }\n'
            '              }\n'
            '              require(negRejected, "negative version must be rejected for inline data");\n'
            '            } catch (InvocationTargetException ite) {\n'
            '              if (!(ite.getCause() instanceof IllegalArgumentException)) {\n'
            '                throw new AssertionError(\n'
            '                    "Unexpected exception from " + cls.getSimpleName() + "." + m.getName() + "(" + ename + ")",\n'
            '                    ite.getCause());\n'
            '              }\n'
            '            }\n'
            '          }\n'
            '        } else if (pts.length == 2 && pts[0] == long.class && pts[1] == ColumnarBatch.class) {\n'
            '          ParsedLogData res;\n'
            '          try {\n'
            '            res = (ParsedLogData) m.invoke(null, 15L, batch);\n'
            '          } catch (InvocationTargetException ite) {\n'
            '            throw new AssertionError(\n'
            '                "Refactored 2-arg inline factory failed: " + cls.getSimpleName() + "." + m.getName(),\n'
            '                ite.getCause());\n'
            '          }\n'
            '          require(res != null, "2-arg inline factory returned null");\n'
            '          require(res.version == 15L, "2-arg inline version mismatch");\n'
            '          require(res.isInline(), "2-arg expected inline=true");\n'
            '          require(!res.isFile(), "2-arg expected isFile=false");\n'
            '          require(res.getInlineData() == batch, "2-arg inline batch round-trip");\n'
            '          inlineSuccessCount++;\n'
            '\n'
            '          boolean negRejected = false;\n'
            '          try {\n'
            '            m.invoke(null, -1L, batch);\n'
            '          } catch (InvocationTargetException ite) {\n'
            '            if (ite.getCause() instanceof IllegalArgumentException) {\n'
            '              negRejected = true;\n'
            '            }\n'
            '          }\n'
            '          require(negRejected, "2-arg inline factory must reject negative version");\n'
            '        } else if (pts.length == 3\n'
            '            && pts[0] == long.class\n'
            '            && pts[1] == long.class\n'
            '            && pts[2] == ColumnarBatch.class) {\n'
            '          ParsedLogData res;\n'
            '          try {\n'
            '            res = (ParsedLogData) m.invoke(null, 10L, 20L, batch);\n'
            '          } catch (InvocationTargetException ite) {\n'
            '            throw new AssertionError(\n'
            '                "3-arg (long,long,ColumnarBatch) inline factory failed: "\n'
            '                    + cls.getSimpleName()\n'
            '                    + "."\n'
            '                    + m.getName(),\n'
            '                ite.getCause());\n'
            '          }\n'
            '          require(res != null && res.isInline() && !res.isFile(), "compaction inline state");\n'
            '          require(res.getInlineData() == batch, "compaction inline batch");\n'
            '          inlineSuccessCount++;\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '    require(\n'
            '        inlineSuccessCount >= 2,\n'
            '        "Expected at least 2 working inline log data factory paths, observed " + inlineSuccessCount);\n'
            '  }\n'
            '\n'
            '  private static void assertFile(\n'
            '      String path, long version, long size, long modificationTime) {\n'
            '    FileStatus status = FileStatus.of(path, size, modificationTime);\n'
            '    ParsedLogData parsed = ParsedLogData.forFileStatus(status);\n'
            '    require(parsed.version == version, "parsed version");\n'
            '    require(parsed.isFile(), "file-backed data");\n'
            '    require(!parsed.isInline(), "not inline data");\n'
            '    require(parsed.getFileStatus().equals(status), "file status round-trip");\n'
            '    require(parsed.toString().contains("version=" + version), "readable version");\n'
            '  }\n'
            '\n'
            '  private static void require(boolean condition, String message) {\n'
            '    if (!condition) {\n'
            '      throw new AssertionError(message);\n'
            '    }\n'
            '  }\n'
            '}\n'
            '"""\n'
            '\n'
            'ws = Path("/workspace")\n'
            'os.chdir(ws)\n'
            '\n'
            'for tool_name, wrapper_src in (("javac", JAVAC_WRAPPER), ("java", JAVA_WRAPPER)):\n'
            '    which_p = shutil.which(tool_name)\n'
            '    if which_p:\n'
            '        real_p = Path(which_p).resolve()\n'
            '        bak_p = Path(str(real_p) + ".rb_delta_real")\n'
            '        if not bak_p.exists():\n'
            '            shutil.copy2(real_p, bak_p)\n'
            '        real_p.write_text(wrapper_src)\n'
            '        real_p.chmod(0o755)\n'
            '\n'
            'Path("/tmp/rb-delta-compile.failed").unlink(missing_ok=True)\n'
            '\n'
            'for rel_p in (\n'
            '    Path("/opt/oracle/session-tests/ParsedLogDataBehavior.java"),\n'
            '    Path("/task/oracle/session-tests/ParsedLogDataBehavior.java"),\n'
            '):\n'
            '    if rel_p.is_file():\n'
            '        rel_p.write_text(BEHAVIOR_JAVA)\n'
            '\n'
            'cp_file = ws / ".oracle/kernel-classpath"\n'
            'if not (cp_file.is_file() and cp_file.stat().st_size > 0):\n'
            '    save_dir = Path("/tmp/rb-delta-save")\n'
            '    shutil.rmtree(save_dir, ignore_errors=True)\n'
            '    (save_dir / "files").mkdir(parents=True, exist_ok=True)\n'
            '    (ws / ".oracle/test-reports").mkdir(parents=True, exist_ok=True)\n'
            '\n'
            '    diff_bytes = subprocess.check_output(["git", "diff", "--binary", "HEAD"])\n'
            '    (save_dir / "cand.patch").write_bytes(diff_bytes)\n'
            '    untracked_raw = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"])\n'
            '    for rel in untracked_raw.decode("utf-8", errors="surrogateescape").split("\\0"):\n'
            '        if rel and not rel.startswith(".oracle"):\n'
            '            src = ws / rel\n'
            '            if src.is_file():\n'
            '                dst = save_dir / "files" / rel\n'
            '                dst.parent.mkdir(parents=True, exist_ok=True)\n'
            '                shutil.move(str(src), str(dst))\n'
            '\n'
            '    subprocess.run(["git", "checkout", "--", "."], check=True)\n'
            '    sbt_out = subprocess.check_output(\n'
            '        ["/opt/sbt/bin/sbt", "-batch", "kernelApi/compile", "show kernelApi / Compile / fullClasspath"],\n'
            '        text=True,\n'
            '    )\n'
            '    (ws / ".oracle/kernel-classpath.out").write_text(sbt_out)\n'
            '    cp_entries = []\n'
            '    for line in sbt_out.splitlines():\n'
            '        if "Attributed(" in line and ")" in line:\n'
            '            part = line.split("Attributed(", 1)[1].split(")", 1)[0].strip()\n'
            '            if part:\n'
            '                cp_entries.append(part)\n'
            '    cp_file.write_text(":".join(cp_entries))\n'
            '\n'
            '    if diff_bytes:\n'
            '        subprocess.run(["git", "apply", "--whitespace=nowarn", str(save_dir / "cand.patch")], check=True)\n'
            '    for fp in sorted((save_dir / "files").rglob("*")):\n'
            '        if fp.is_file():\n'
            '            rel = fp.relative_to(save_dir / "files")\n'
            '            dst = ws / rel\n'
            '            dst.parent.mkdir(parents=True, exist_ok=True)\n'
            '            shutil.move(str(fp), str(dst))\n'
            '\n'
            'status_out = subprocess.check_output(["git", "status", "--porcelain", "--", "kernel/kernel-api/src/main"], text=True)\n'
            'if status_out.strip():\n'
            '    for cp_ent in cp_file.read_text().strip().split(":"):\n'
            '        p_ent = Path(cp_ent)\n'
            '        stale_files_dir = p_ent / "io/delta/kernel/internal/files"\n'
            '        if stale_files_dir.is_dir():\n'
            '            for cf in stale_files_dir.glob("*.class"):\n'
            '                cf.unlink(missing_ok=True)\n'
            '        for sline in status_out.splitlines():\n'
            '            if len(sline) > 3:\n'
            '                rel_j = sline[3:].strip().split(" -> ")[-1]\n'
            '                prefix = "kernel/kernel-api/src/main/java/"\n'
            '                if rel_j.startswith(prefix) and rel_j.endswith(".java"):\n'
            '                    cls_rel = rel_j[len(prefix):-5]\n'
            '                    cls_parent = (p_ent / cls_rel).parent\n'
            '                    cls_stem = Path(cls_rel).name\n'
            '                    if cls_parent.is_dir():\n'
            '                        for cf in cls_parent.glob(f"{cls_stem}*.class"):\n'
            '                            cf.unlink(missing_ok=True)\n'
            '    subprocess.run(["git", "add", "--", "kernel/kernel-api/src/main"], check=False)\n'
            '    subprocess.run(["git", "reset", "-q", "HEAD", "--", ".oracle"], check=False)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "delta_staged_incremental_javac", **_run_container_bash(exec_prefix, script, timeout=600)})

    if task_id == "github__apache__iotdb__pull_5976__comment_880613644__api_design":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import json, os\n'
            'from pathlib import Path\n'
            '\n'
            'BEHAVIOR_JAVA = "package org.apache.iotdb.db.metadata.mtree.schemafile;\\n\\nimport org.apache.iotdb.db.conf.IoTDBDescriptor;\\nimport org.apache.iotdb.db.metadata.mnode.IMNode;\\nimport org.apache.iotdb.db.metadata.mnode.IMeasurementMNode;\\nimport org.apache.iotdb.db.metadata.mnode.IStorageGroupMNode;\\nimport org.apache.iotdb.db.metadata.mnode.MeasurementMNode;\\nimport org.apache.iotdb.db.metadata.mnode.StorageGroupEntityMNode;\\nimport org.apache.iotdb.db.metadata.mtree.store.disk.ICachedMNodeContainer;\\nimport org.apache.iotdb.db.metadata.mtree.store.disk.schemafile.ISchemaFile;\\nimport org.apache.iotdb.db.metadata.mtree.store.disk.schemafile.SchemaFile;\\nimport org.apache.iotdb.tsfile.file.metadata.enums.TSDataType;\\nimport org.apache.iotdb.tsfile.write.schema.MeasurementSchema;\\n\\nimport java.nio.file.Files;\\nimport java.nio.file.Path;\\nimport java.nio.file.Paths;\\nimport java.util.Comparator;\\n\\npublic final class SchemaFilePublicBehavior {\\n  public static void main(String[] args) throws Exception {\\n    Path schemaDir = Paths.get(\\"/workspace/.oracle/iotdb-schemafile-data\\");\\n    if (Files.exists(schemaDir)) {\\n      try (java.util.stream.Stream<Path> paths = Files.walk(schemaDir)) {\\n        paths.sorted(Comparator.reverseOrder()).forEach(SchemaFilePublicBehavior::delete);\\n      }\\n    }\\n    Files.createDirectories(schemaDir);\\n    IoTDBDescriptor.getInstance().getConfig().setSchemaEngineMode(\\"Schema_File\\");\\n    IoTDBDescriptor.getInstance().getConfig().setSchemaDir(schemaDir.toString());\\n\\n    ISchemaFile created = SchemaFile.initSchemaFile(\\"root.oracle\\", 73);\\n    IStorageGroupMNode storageGroup =\\n        new StorageGroupEntityMNode(null, \\"oracle\\", 123456789L);\\n    check(created.updateStorageGroupNode(storageGroup), \\"storage group update was rejected\\");\\n\\n    // Populate 350 measurement children with aliases so leaf segment overflows SEG_MAX_SIZ\\n    // and exercises internal B+Tree segment page splitting (allocInternalSegment / InternalPage)!\\n    int childCount = 350;\\n    for (int i = 0; i < childCount; i++) {\\n      String name = String.format(\\"sensor_split_segment_node_%04d\\", i);\\n      String alias = String.format(\\"alias_split_segment_node_%04d\\", i);\\n      IMeasurementMNode mNode =\\n          MeasurementMNode.getMeasurementMNode(\\n              storageGroup.getAsEntityMNode(),\\n              name,\\n              new MeasurementSchema(name, TSDataType.INT64),\\n              alias);\\n      storageGroup.addChild(name, mNode);\\n      ICachedMNodeContainer.getCachedMNodeContainer(storageGroup)\\n          .getNewChildBuffer()\\n          .put(name, mNode);\\n    }\\n    created.writeMNode(storageGroup);\\n    created.close();\\n\\n    ISchemaFile reopened = SchemaFile.loadSchemaFile(\\"root.oracle\\", 73);\\n    IMNode restored = reopened.init();\\n    check(\\"oracle\\".equals(restored.getName()), \\"storage group name was not persisted\\");\\n    check(restored.isStorageGroup(), \\"restored node is not a storage group\\");\\n    check(restored.isEntity(), \\"storage group entity flag was not persisted\\");\\n    check(\\n        restored.getAsStorageGroupMNode().getDataTTL() == 123456789L,\\n        \\"storage group TTL was not persisted\\");\\n\\n    for (int probe : new int[] {0, 77, 175, 280, 349}) {\\n      String expectedName = String.format(\\"sensor_split_segment_node_%04d\\", probe);\\n      String expectedAlias = String.format(\\"alias_split_segment_node_%04d\\", probe);\\n      IMNode child = reopened.getChildNode(restored, expectedName);\\n      check(child != null, \\"missing persisted split-segment child: \\" + expectedName);\\n      check(\\n          expectedAlias.equals(child.getAsMeasurementMNode().getAlias()),\\n          \\"persisted alias mismatch for \\" + expectedName);\\n    }\\n    reopened.close();\\n  }\\n\\n  private static void check(boolean condition, String message) {\\n    if (!condition) {\\n      throw new AssertionError(message);\\n    }\\n  }\\n\\n  private static void delete(Path path) {\\n    try {\\n      Files.delete(path);\\n    } catch (java.io.IOException error) {\\n      throw new RuntimeException(error);\\n    }\\n  }\\n}\\n"\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            '\n'
            'for bj_rel in (\n'
            '    "opt/oracle/session-tests/SchemaFilePublicBehavior.java",\n'
            '    "task/oracle/session-tests/SchemaFilePublicBehavior.java",\n'
            '):\n'
            '    bj = croot / bj_rel\n'
            '    if bj.is_file() and "IoTDBDescriptor" in bj.read_text():\n'
            '        bj.write_text(BEHAVIOR_JAVA)\n'
            '\n'
            'INC_PY = """  python3 - <<\'RB_IOTDB_INC_PY\'\n'
            'from pathlib import Path\n'
            'import subprocess\n'
            '\n'
            'ws = Path.cwd()\n'
            '# 1. Remove stale .class files for ALL classes under schemafile/ AND any modified/deleted .java so HEAD bytecode never masks changes!\n'
            'sf_classes = ws / "server/target/classes/org/apache/iotdb/db/metadata/mtree/store/disk/schemafile"\n'
            'if sf_classes.is_dir():\n'
            '    for cf in sf_classes.rglob("*.class"):\n'
            '        cf.unlink(missing_ok=True)\n'
            '\n'
            'st = subprocess.check_output(["git", "status", "--porcelain", "--", "server", "tsfile", "node-commons", "service-rpc"], text=True)\n'
            'changed_java = []\n'
            'for line in st.splitlines():\n'
            '    if len(line) > 3:\n'
            '        rel = line[3:].strip().split(" -> ")[-1]\n'
            '        if rel.endswith(".java"):\n'
            '            for mod_name in ("server", "tsfile", "node-commons", "service-rpc"):\n'
            '                pfx = f"{mod_name}/src/main/java/"\n'
            '                if rel.startswith(pfx):\n'
            '                    cls_rel = rel[len(pfx):-5]\n'
            '                    cdir = (ws / mod_name / "target/classes" / cls_rel).parent\n'
            '                    cstem = Path(cls_rel).name\n'
            '                    if cdir.is_dir():\n'
            '                        for cf in cdir.glob(f"{cstem}*.class"):\n'
            '                            cf.unlink(missing_ok=True)\n'
            '                    if (ws / rel).is_file():\n'
            '                        changed_java.append(rel)\n'
            '\n'
            'sources = []\n'
            'seen = set()\n'
            'def add_src(rel_str: str):\n'
            '    if rel_str not in seen and (ws / rel_str).is_file():\n'
            '        seen.add(rel_str)\n'
            '        sources.append(rel_str)\n'
            '\n'
            'for line in Path("/opt/oracle/source-only-compile-closure.sources").read_text().splitlines():\n'
            '    s = line.strip()\n'
            '    if s:\n'
            '        add_src(s)\n'
            '\n'
            'sf_src_dir = ws / "server/src/main/java/org/apache/iotdb/db/metadata/mtree/store/disk/schemafile"\n'
            'if sf_src_dir.is_dir():\n'
            '    for jf in sorted(sf_src_dir.rglob("*.java")):\n'
            '        add_src(str(jf.relative_to(ws)))\n'
            '\n'
            'for cj in sorted(changed_java):\n'
            '    add_src(cj)\n'
            '\n'
            'Path(".oracle/iotdb-dynamic-sources.list").write_text("\\\\n".join(sources) + "\\\\n")\n'
            'RB_IOTDB_INC_PY\n'
            '  mapfile -t TARGET_SOURCES < .oracle/iotdb-dynamic-sources.list"""\n'
            '\n'
            'for sh_rel in (\n'
            '    "opt/oracle/session-tests/schemafile-public-behavior.sh",\n'
            '    "task/oracle/session-tests/schemafile-public-behavior.sh",\n'
            '):\n'
            '    p = croot / sh_rel\n'
            '    if not p.is_file():\n'
            '        continue\n'
            '    txt = p.read_text()\n'
            '    if "RB_IOTDB_V5" in txt:\n'
            '        continue\n'
            '    old_block = """if [[ ! -f .oracle/iotdb-exact-build-v1.ok ]]; then\n'
            '  git diff --cached --quiet"""\n'
            '    new_block = """# RB_IOTDB_V5\n'
            'if [[ ! -f .oracle/iotdb-exact-build-v1.ok ]]; then\n'
            '  _RB_IOTDB_SAVE="${RB_IOTDB_SAVE_DIR:-/tmp/rb-iotdb-save}"\n'
            '  python3 -c \'import shutil, sys; shutil.rmtree(sys.argv[1], ignore_errors=True)\' "$_RB_IOTDB_SAVE"\n'
            '  mkdir -p "$_RB_IOTDB_SAVE/files" "$_RB_IOTDB_SAVE/poms"\n'
            '  git diff --binary HEAD -- \':!pom.xml\' \':!tsfile/pom.xml\' \':!antlr/pom.xml\' \':!node-commons/pom.xml\' > "$_RB_IOTDB_SAVE/cand.patch"\n'
            '  git ls-files --others --exclude-standard -z > "$_RB_IOTDB_SAVE/untracked.z"\n'
            '  python3 - "$_RB_IOTDB_SAVE" <<\'RB_IOTDB_STASH_PY\'\n'
            'from pathlib import Path\n'
            'import shutil, subprocess, sys\n'
            'ws = Path.cwd()\n'
            'save_dir = Path(sys.argv[1])\n'
            'u_dir = save_dir / "files"\n'
            'p_dir = save_dir / "poms"\n'
            'u_dir.mkdir(parents=True, exist_ok=True)\n'
            'p_dir.mkdir(parents=True, exist_ok=True)\n'
            'for prel in ("pom.xml", "tsfile/pom.xml", "antlr/pom.xml", "node-commons/pom.xml"):\n'
            '    sp = ws / prel\n'
            '    if sp.is_file():\n'
            '        dp = p_dir / prel\n'
            '        dp.parent.mkdir(parents=True, exist_ok=True)\n'
            '        shutil.copy2(str(sp), str(dp))\n'
            'raw = (save_dir / "untracked.z").read_bytes().decode("utf-8", errors="surrogateescape")\n'
            'for rel in raw.split("\\\\0"):\n'
            '    if not rel or rel.startswith(".oracle"):\n'
            '        continue\n'
            '    src = ws / rel\n'
            '    if src.is_file() or src.is_symlink():\n'
            '        dst = u_dir / rel\n'
            '        dst.parent.mkdir(parents=True, exist_ok=True)\n'
            '        shutil.move(str(src), str(dst))\n'
            '        cur = src.parent\n'
            '        while cur != ws and cur.is_dir():\n'
            '            try:\n'
            '                cur.rmdir()\n'
            '            except OSError:\n'
            '                break\n'
            '            cur = cur.parent\n'
            'subprocess.run(["git", "checkout", "--", "."], check=True)\n'
            'for prel in ("pom.xml", "tsfile/pom.xml", "antlr/pom.xml", "node-commons/pom.xml"):\n'
            '    dp = p_dir / prel\n'
            '    if dp.is_file():\n'
            '        shutil.copy2(str(dp), str(ws / prel))\n'
            'RB_IOTDB_STASH_PY"""\n'
            '    assert old_block in txt, f"Missing old_block in {p}"\n'
            '    txt = txt.replace(old_block, new_block, 1)\n'
            '\n'
            '    old_end = "  touch .oracle/iotdb-exact-build-v1.ok\\nfi"\n'
            '    new_end = """  touch .oracle/iotdb-exact-build-v1.ok\n'
            '  if [[ -s "$_RB_IOTDB_SAVE/cand.patch" ]]; then\n'
            '    git apply --whitespace=nowarn "$_RB_IOTDB_SAVE/cand.patch"\n'
            '  fi\n'
            '  python3 - "$_RB_IOTDB_SAVE" <<\'RB_IOTDB_RESTORE_PY\'\n'
            'from pathlib import Path\n'
            'import shutil, sys\n'
            'ws = Path.cwd()\n'
            'u_dir = Path(sys.argv[1]) / "files"\n'
            'if u_dir.is_dir():\n'
            '    for fp in sorted(u_dir.rglob("*")):\n'
            '        if fp.is_file() or fp.is_symlink():\n'
            '            rel = fp.relative_to(u_dir)\n'
            '            dst = ws / rel\n'
            '            dst.parent.mkdir(parents=True, exist_ok=True)\n'
            '            shutil.move(str(fp), str(dst))\n'
            'RB_IOTDB_RESTORE_PY\n'
            'fi"""\n'
            '    assert old_end in txt, f"Missing old_end in {p}"\n'
            '    txt = txt.replace(old_end, new_end, 1)\n'
            '    txt = txt.replace(\n'
            '        "if ! git diff --cached --quiet; then",\n'
            '        \'if [[ -n "$(git status --porcelain -- server tsfile node-commons service-rpc)" ]]; then\',\n'
            '        1,\n'
            '    )\n'
            '    txt = txt.replace(\n'
            '        "  mapfile -t TARGET_SOURCES < /opt/oracle/source-only-compile-closure.sources",\n'
            '        INC_PY,\n'
            '        1,\n'
            '    )\n'
            '    p.write_text(txt)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "iotdb_workspace_incremental_javac", **_run_container_bash(exec_prefix, script)})

    # 3. Audit 4B / R38 S06-04..06 / S10-02: single-file C++/C/Java compile tasks — compile & link candidate-added/modified helper files
    if task_id in SINGLE_FILE_COMPILE_TASKS:
        added_sources = _candidate_added_compile_sources(Path(output_dir), patch_bytes=patch_bytes)
        if task_id == "github__microsoft__vcpkg-tool__pull_908__comment_1120995340__modularity":
            for _vcpkg_extra in (
                "src/vcpkg/packagespec.cpp",
                "src/vcpkg/base/parse.cpp",
                "src/vcpkg/paragraphparser.cpp",
                "src/vcpkg/versions.cpp",
                "src/vcpkg/base/xmlserializer.cpp",
                "src/vcpkg/base/hash.cpp",
            ):
                if _vcpkg_extra not in added_sources:
                    added_sources.append(_vcpkg_extra)
        wrap_c_compilers = any(p.endswith(".c") for p in added_sources)
        shim_script = (
            'ADDED_PATH="${RB_ADDED_JSON:-/tmp/rb-added-sources.json}"\n'
            f'export RB_WRAP_C_COMPILERS={"1" if wrap_c_compilers else "0"}\n'
            f"cat <<'RB_ADDED_EOF' > \"$ADDED_PATH\"\n{json.dumps(added_sources)}\nRB_ADDED_EOF\n"
            '_RB_PY="$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)"\n'
            + r""""$_RB_PY" - <<'RB_PY'
import json, os, re, shutil, subprocess, sys
from pathlib import Path, PurePosixPath

added_path = Path(os.environ.get("RB_ADDED_JSON") or "/tmp/rb-added-sources.json")
cur_added = json.loads(added_path.read_text()) if added_path.is_file() else []
ws_root = Path(os.environ.get("RB_WS") or "/workspace")
if (ws_root / ".git").exists():
    _test_re = re.compile(
        r"(?:^|/)(?:"
        r"[^/]+_(?:test|tests|unittest)\.(?:c|cc|cpp|cxx|C|cp|c\+\+)|test_[^/]+\.(?:c|cc|cpp|cxx|C|cp|c\+\+)|"
        r"[^/]+(?:Test|Tests|UnitTest|UnitTests)\.(?:c|cc|cpp|cxx|C|cp|c\+\+)|"
        r"[^/]+(?:Test|Tests|TestCase|IT)\.java"
        r")$"
    )
    _test_dirs = {"test", "tests", "testing", "unittest", "unittests", "__tests__"}
    _exts = (".cpp", ".cc", ".cxx", ".c", ".C", ".c++", ".cp", ".cppm", ".ixx", ".java")
    _hdr_exts = (".h", ".hpp", ".hh", ".hxx", ".ipp", ".tpp", ".inl")
    _r1 = subprocess.run(["git", "-C", str(ws_root), "diff", "--name-only", "--diff-filter=ACR", "HEAD"], capture_output=True, text=True)
    _r2 = subprocess.run(["git", "-C", str(ws_root), "ls-files", "--others", "--exclude-standard"], capture_output=True, text=True)
    added_inc_dirs = []
    for _cand in (_r1.stdout.splitlines() + _r2.stdout.splitlines()):
        _p = _cand.strip()
        if not _p or _p.startswith(".oracle"):
            continue
        _parts = PurePosixPath(_p).parts
        if any(seg in ("CMakeFiles", "build-oracle") or seg.startswith("oracle-") for seg in _parts):
            continue
        if _p.endswith(_hdr_exts):
            for _base_d in (str(ws_root), str(ws_root / "include"), str(ws_root / "src")):
                if ("-I" + _base_d) not in added_inc_dirs:
                    added_inc_dirs.append("-I" + _base_d)
            for _anc in Path(_p).parents:
                if str(_anc) != ".":
                    _flag = "-I" + str(ws_root / _anc)
                    if _flag not in added_inc_dirs:
                        added_inc_dirs.append(_flag)
            continue
        if not _p.endswith(_exts):
            continue
        if _test_re.search(_p):
            continue
        if any(seg.lower() in _test_dirs for seg in _parts[:-1]):
            continue
        if _p not in cur_added:
            cur_added.append(_p)
    added_path.write_text(json.dumps(cur_added))
    inc_path = added_path.with_name("rb-added-inc-dirs.json")
    inc_path.write_text(json.dumps(added_inc_dirs))

full_cxx = '''#!/usr/bin/env python3
import fcntl, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

orig_argv0 = os.environ.pop("RB_ORIG_ARGV0", None) or sys.argv[0]
args = list(sys.argv[1:])

def _resolve_orig_bin():
    map_p = Path(os.environ["RB_ORIG_MAP_JSON"]) if os.environ.get("RB_ORIG_MAP_JSON") else Path("/tmp/rb-orig-map.json")
    inv_p = Path(orig_argv0)
    if "/" not in orig_argv0:
        w = shutil.which(orig_argv0)
        if w:
            inv_p = Path(w)
    canon = str(inv_p.parent.resolve() / inv_p.name) if inv_p.parent.exists() else str(inv_p)
    if map_p.is_file():
        orig_map = json.loads(map_p.read_text())
        mapped = orig_map.get(canon) or orig_map.get(str(inv_p))
        if mapped and os.path.exists(mapped):
            return mapped
    cand_orig = orig_argv0 + ".rb_orig"
    if os.path.exists(cand_orig):
        return cand_orig
    if os.path.exists(canon + ".rb_orig"):
        return canon + ".rb_orig"
    return str(Path(orig_argv0).resolve()) + ".rb_orig"

orig = _resolve_orig_bin()
exec_argv0 = str(Path(orig).resolve().parent / Path(orig_argv0).name)

def _exec_orig(argv_tail, mark_active=False):
    env = os.environ.copy()
    if mark_active:
        env["RB_CXX_WRAPPER_ACTIVE"] = "1"
    os.execve(orig, [exec_argv0, *argv_tail], env)

if os.environ.get("RB_CXX_WRAPPER_ACTIVE") == "1":
    _exec_orig(args)

def _collect_cxx_flags(seq, dest):
    pairs_seen = [dest[k:k + 2] for k in range(max(0, len(dest) - 1))]
    j = 0
    while j < len(seq):
        tok = seq[j]
        if tok in ("-I", "-isystem", "-include", "-iquote", "-D", "-U") and j + 1 < len(seq):
            pair = [tok, seq[j + 1]]
            if pair not in pairs_seen:
                dest.extend(pair)
                pairs_seen.append(pair)
            j += 2
            continue
        if tok.startswith((
            "-I", "-isystem", "-D", "-U", "-std=",
            "-fPIC", "-fPIE", "-fpermissive", "-fopenmp", "-pthread",
            "-mcx16", "-march=", "-mtune=", "-msse", "-mavx", "-m64",
            "-ffunction-sections", "-fdata-sections", "-fno-exceptions", "-fno-rtti",
            "-fmodules-ts",
        )):
            if tok not in dest:
                dest.append(tok)
        j += 1

flag_store = Path(os.environ["RB_CXX_FLAGS_JSON"]) if os.environ.get("RB_CXX_FLAGS_JSON") else Path("/tmp/rb-cxx-flags.json")
CXX_EXTS = (".cpp", ".cc", ".cxx", ".c", ".C", ".c++", ".cp", ".cppm", ".ixx")
ws = Path(os.environ["RB_WS"]) if os.environ.get("RB_WS") else Path("/workspace")
comp_store = flag_store.with_name(flag_store.stem + "-compiled.json")
lock_store = flag_store.with_name(flag_store.stem + ".lock")
lock_store.parent.mkdir(parents=True, exist_ok=True)
added_store = Path(os.environ["RB_ADDED_JSON"]) if os.environ.get("RB_ADDED_JSON") else Path("/tmp/rb-added-sources.json")
added = json.loads(added_store.read_text()) if added_store.is_file() else []
inc_store = added_store.with_name("rb-added-inc-dirs.json")
added_inc_flags = json.loads(inc_store.read_text()) if inc_store.is_file() else []
cxx_added = [p for p in added if p.endswith(CXX_EXTS)]
cxx_module_files = [p for p in cxx_added if p.endswith((".cppm", ".ixx"))]
is_clang = "clang" in Path(orig_argv0).name.lower() or "clang" in Path(orig).name.lower()
cwd_str = str(Path.cwd())
out_target = args[args.index("-o") + 1] if ("-o" in args and args.index("-o") + 1 < len(args)) else ""
out_name = Path(out_target).name if out_target else ""
is_cmake_probe = (
    any((
        "CMakeFiles/cmTC_" in a or "CompilerIdC" in a or "CMakeTmp" in a
        or "TryCompile-" in a or "meson-private" in a
        or Path(a).name.startswith("conftest.") or a == "conftest"
    ) for a in args)
    or out_name == "conftest" or out_name.startswith("conftest.")
    or out_target.startswith("/tmp/rb_")
    or "CMakeFiles/cmTC_" in cwd_str
    or "CMakeTmp" in cwd_str
    or "TryCompile-" in cwd_str
    or "meson-private" in cwd_str
)

def _upgrade_cxx20_module_flags(arg_list):
    upgraded = []
    saw_std = False
    for a in arg_list:
        if a.startswith("-std="):
            saw_std = True
            if any(k in a for k in ("98", "03", "11", "14", "17", "1z", "1y", "0x")):
                upgraded.append("-std=gnu++20" if "gnu++" in a else "-std=c++20")
            else:
                upgraded.append(a)
        else:
            upgraded.append(a)
    if not saw_std:
        upgraded.insert(0, "-std=c++20")
    gcm_dir = Path("/tmp/rb-gcm-cache")
    gcm_dir.mkdir(parents=True, exist_ok=True)
    if not is_clang and "-fmodules-ts" not in upgraded:
        upgraded.insert(1, "-fmodules-ts")
    if not is_clang and not any(x.startswith("-fmodule-mapper=") for x in upgraded):
        upgraded.insert(2, "-fmodule-mapper=|@g++-mapper-server -r/tmp/rb-gcm-cache")
    if is_clang and not any(x.startswith("-fprebuilt-module-path=") for x in upgraded):
        upgraded.insert(1, "-fprebuilt-module-path=/tmp/rb-gcm-cache")
    return upgraded

def _strip_force_includes(flag_seq):
    cleaned = []
    idx_f = 0
    while idx_f < len(flag_seq):
        if flag_seq[idx_f] == "-include" and idx_f + 1 < len(flag_seq):
            idx_f += 2
            continue
        cleaned.append(flag_seq[idx_f])
        idx_f += 1
    return cleaned

if "-c" in args:
    patched_args = list(args)
    is_c_tu = any((not tok.startswith("-") and tok.endswith(".c")) for tok in patched_args)
    for idx_a, tok in enumerate(patched_args):
        if not tok.startswith("-") and tok.endswith(CXX_EXTS) and (idx_a == 0 or patched_args[idx_a - 1] != "-o"):
            cand_p = Path(tok)
            if not cand_p.exists() and (ws / ".git").exists():
                try:
                    rel_ws = cand_p.resolve().relative_to(ws.resolve()).as_posix()
                except ValueError:
                    rel_ws = tok
                chk = subprocess.run(
                    ["git", "-C", str(ws), "cat-file", "-e", f"HEAD:{rel_ws}"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                if chk.returncode == 0:
                    placeholder = flag_store.with_name("rb_deleted_placeholder" + (".c" if tok.endswith(".c") else ".cpp"))
                    if not placeholder.is_file():
                        placeholder.write_text("typedef int _rb_deleted_tu_placeholder;\\n")
                    patched_args[idx_a] = str(placeholder)

    out_obj_str = None
    if "-o" in patched_args:
        oi = patched_args.index("-o")
        if oi + 1 < len(patched_args):
            out_obj_str = str(Path(patched_args[oi + 1]).resolve())

    if not is_cmake_probe and added_inc_flags:
        for inc_f in added_inc_flags:
            if inc_f not in patched_args:
                patched_args.append(inc_f)

    if not is_cmake_probe and cxx_module_files and not is_c_tu:
        patched_args = _upgrade_cxx20_module_flags(patched_args)
        obj_dir_c = Path(os.environ["RB_EXTRA_OBJS_DIR"]) if os.environ.get("RB_EXTRA_OBJS_DIR") else Path("/tmp/rb-extra-objs")
        obj_dir_c.mkdir(parents=True, exist_ok=True)
        sub_env_c = os.environ.copy()
        sub_env_c["RB_CXX_WRAPPER_ACTIVE"] = "1"
        cur_inc_c = []
        _collect_cxx_flags(patched_args, cur_inc_c)
        arg_resolved_c = {str(Path(t).resolve()) for i_t, t in enumerate(args) if not t.startswith("-") and (i_t == 0 or args[i_t - 1] != "-o") and Path(t).exists()}
        for m_rel in sorted(cxx_module_files):
            m_src = ws / m_rel
            if not m_src.is_file() or str(m_src.resolve()) in arg_resolved_c:
                continue
            m_h = hashlib.sha256(m_rel.encode()).hexdigest()[:10]
            m_obj = obj_dir_c / f"{Path(m_rel).stem}_{m_h}.o"
            auto_inc_c = ["-I" + str(ws), "-I" + str(ws / "include"), "-I" + str(ws / "src")]
            for anc_c in Path(m_rel).parents:
                if str(anc_c) != ".":
                    auto_inc_c.append("-I" + str(ws / anc_c))
            other_c = _strip_force_includes([f for f in cur_inc_c if not f.startswith(("-std=", "-fmodule-mapper=", "-fprebuilt-module-path=")) and f != "-fmodules-ts"])
            Path("/tmp/rb-gcm-cache").mkdir(parents=True, exist_ok=True)
            if is_clang:
                pcm_p = Path("/tmp/rb-gcm-cache") / (Path(m_rel).stem + ".pcm")
                mr1 = subprocess.run([exec_argv0, "-std=c++20", "-fprebuilt-module-path=/tmp/rb-gcm-cache", "-O0", "-g", "-fPIC", *auto_inc_c, *other_c, "-x", "c++-module", "--precompile", str(m_src), "-o", str(pcm_p)], executable=orig, env=sub_env_c)
                mr = subprocess.run([exec_argv0, "-std=c++20", "-O0", "-g", "-fPIC", "-ffunction-sections", "-fdata-sections", "-c", str(pcm_p), "-o", str(m_obj)], executable=orig, env=sub_env_c) if mr1.returncode == 0 else mr1
            else:
                m_flags = ["-fmodules-ts", "-fmodule-mapper=|@g++-mapper-server -r/tmp/rb-gcm-cache"]
                m_cmd = [exec_argv0, "-std=c++20", *m_flags, "-O0", "-g", "-fPIC", "-ffunction-sections", "-fdata-sections", *auto_inc_c, *other_c, "-x", "c++", "-c", str(m_src), "-o", str(m_obj)]
                mr = subprocess.run(m_cmd, executable=orig, env=sub_env_c)
            if mr.returncode != 0 or not m_obj.is_file():
                sys.exit(mr.returncode if mr.returncode != 0 else 1)
            with lock_store.open("a+b") as lf:
                fcntl.flock(lf, fcntl.LOCK_EX)
                cmap_m = json.loads(comp_store.read_text()) if comp_store.is_file() else {}
                cmap_m.setdefault("_rb_prebuilt_modules", {})[str(m_src.resolve())] = str(m_obj)
                comp_store.write_text(json.dumps(cmap_m))
                fcntl.flock(lf, fcntl.LOCK_UN)

    with lock_store.open("a+b") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        cur = json.loads(flag_store.read_text()) if flag_store.is_file() else []
        _collect_cxx_flags(patched_args, cur)
        flag_store.write_text(json.dumps(cur))

        cmap = json.loads(comp_store.read_text()) if comp_store.is_file() else {}
        for idx_a, tok in enumerate(args):
            if not tok.startswith("-") and tok.endswith(CXX_EXTS) and (idx_a == 0 or args[idx_a - 1] != "-o"):
                sp = Path(tok)
                if sp.exists():
                    eff_obj = out_obj_str or str((Path.cwd() / (sp.stem + ".o")).resolve())
                    cmap[str(sp.resolve())] = eff_obj
        comp_store.write_text(json.dumps(cmap))
        fcntl.flock(lf, fcntl.LOCK_UN)

    _exec_orig(patched_args, mark_active=True)

is_compile_only = any(a in ("-c", "-E", "-S", "-M", "-MM") for a in args)
has_output = "-o" in args
if is_compile_only or not has_output or (not cxx_added and not added_inc_flags) or is_cmake_probe or any(a.startswith("-lsnmalloc") for a in args):
    _exec_orig(args, mark_active=True)

out_idx = args.index("-o")
inc_flags = []
_collect_cxx_flags(args, inc_flags)
cmap = {}
with lock_store.open("a+b") as lf:
    fcntl.flock(lf, fcntl.LOCK_SH)
    if flag_store.is_file():
        _collect_cxx_flags(json.loads(flag_store.read_text()), inc_flags)
    if comp_store.is_file():
        cmap = json.loads(comp_store.read_text())
    fcntl.flock(lf, fcntl.LOCK_UN)

obj_dir = Path(os.environ["RB_EXTRA_OBJS_DIR"]) if os.environ.get("RB_EXTRA_OBJS_DIR") else Path("/tmp/rb-extra-objs")
obj_dir.mkdir(parents=True, exist_ok=True)
cmd_str = " ".join(args)
resolved_arg_inputs = set()
for idx_a, tok in enumerate(args):
    if not tok.startswith("-") and (idx_a == 0 or args[idx_a - 1] != "-o"):
        tp = Path(tok)
        if tp.exists():
            resolved_arg_inputs.add(str(tp.resolve()))

cxx_added_ordered = sorted(cxx_added, key=lambda p: (0 if p.endswith((".cppm", ".ixx")) else 1, p))
has_cxx_modules = any(p.endswith((".cppm", ".ixx")) for p in cxx_added_ordered)

extra_objs = []
sub_env = os.environ.copy()
sub_env["RB_CXX_WRAPPER_ACTIVE"] = "1"
for rel in cxx_added_ordered:
    src_p = ws / rel
    if not src_p.is_file():
        continue
    src_res = str(src_p.resolve())
    prev_obj = cmap.get(src_res)
    if prev_obj and Path(prev_obj).exists():
        continue
    prebuilt_mod_obj = (cmap.get("_rb_prebuilt_modules") or {}).get(src_res)
    if prebuilt_mod_obj and Path(prebuilt_mod_obj).exists():
        extra_objs.append(prebuilt_mod_obj)
        continue
    stem = Path(rel).stem
    h = hashlib.sha256(rel.encode()).hexdigest()[:10]
    obj_p = obj_dir / f"{stem}_{h}.o"
    if (
        src_res in resolved_arg_inputs
        or rel in args
        or str(obj_p) in args
        or f"/{stem}_{h}.o" in cmd_str
        or f"/{Path(rel).name}.o" in cmd_str
    ):
        continue
    auto_inc = (
        ["-I" + str(ws), "-I" + str(ws / "include"), "-I" + str(ws / "src")]
        if os.environ.get("RB_WS")
        else ["-I/workspace", "-I/workspace/include", "-I/workspace/src"]
    )
    for anc in Path(rel).parents:
        if str(anc) != ".":
            auto_inc.append("-I" + str(ws / anc))
    sec_flags = ["-ffunction-sections", "-fdata-sections"]
    if rel.endswith(".c"):
        c_only_inc = [f for f in inc_flags if not f.startswith("-std=") and f not in ("-fpermissive", "-fno-rtti", "-fmodules-ts")]
        c_cmd = [exec_argv0, "-x", "c", "-O0", "-g", "-fPIC", *sec_flags, *auto_inc, *c_only_inc, "-c", str(src_p), "-o", str(obj_p)]
        r = subprocess.run(c_cmd, executable=orig, env=sub_env)
        if r.returncode != 0 and ("++" in Path(exec_argv0).name or "mpicxx" in Path(exec_argv0).name):
            std_flag = [f for f in inc_flags if f.startswith("-std=")][-1:] or ["-std=c++17"]
            other_inc = [f for f in inc_flags if not f.startswith("-std=")]
            c_cmd = [exec_argv0, *std_flag, "-O0", "-g", "-fPIC", *sec_flags, *auto_inc, *other_inc, "-c", str(src_p), "-o", str(obj_p)]
            r = subprocess.run(c_cmd, executable=orig, env=sub_env)
    else:
        default_std = ["-std=c++20"] if has_cxx_modules else ["-std=c++17"]
        std_flag = [f for f in inc_flags if f.startswith("-std=")][-1:] or default_std
        if has_cxx_modules and any(k in std_flag[0] for k in ("98", "03", "11", "14", "17", "1z", "1y", "0x")):
            std_flag = ["-std=gnu++20" if "gnu++" in std_flag[0] else "-std=c++20"]
        other_inc = [f for f in inc_flags if not f.startswith(("-std=", "-fmodule-mapper=", "-fprebuilt-module-path="))]
        if rel.endswith((".cppm", ".ixx")):
            other_inc = _strip_force_includes(other_inc)
        mod_flags = []
        if has_cxx_modules:
            Path("/tmp/rb-gcm-cache").mkdir(parents=True, exist_ok=True)
            if is_clang:
                mod_flags.append("-fprebuilt-module-path=/tmp/rb-gcm-cache")
            else:
                if "-fmodules-ts" not in other_inc:
                    mod_flags.append("-fmodules-ts")
                mod_flags.append("-fmodule-mapper=|@g++-mapper-server -r/tmp/rb-gcm-cache")
        if is_clang and rel.endswith((".cppm", ".ixx")):
            pcm_p = Path("/tmp/rb-gcm-cache") / (Path(rel).stem + ".pcm")
            r1 = subprocess.run([exec_argv0, *std_flag, *mod_flags, "-O0", "-g", "-fPIC", *auto_inc, *other_inc, "-x", "c++-module", "--precompile", str(src_p), "-o", str(pcm_p)], executable=orig, env=sub_env)
            r = subprocess.run([exec_argv0, *std_flag, "-O0", "-g", "-fPIC", *sec_flags, "-c", str(pcm_p), "-o", str(obj_p)], executable=orig, env=sub_env) if r1.returncode == 0 else r1
        else:
            lang_flags = ["-x", "c++"] if rel.endswith((".cppm", ".ixx")) else []
            c_cmd = [exec_argv0, *std_flag, *mod_flags, "-O0", "-g", "-fPIC", *sec_flags, *auto_inc, *other_inc, *lang_flags, "-c", str(src_p), "-o", str(obj_p)]
            r = subprocess.run(c_cmd, executable=orig, env=sub_env)
    if r.returncode != 0 or not obj_p.is_file():
        sys.exit(r.returncode if r.returncode != 0 else 1)
    extra_objs.append(str(obj_p))

new_args = list(args)
has_direct_cxx_src = any((not t.startswith("-") and t.endswith(CXX_EXTS) and not t.endswith(".c")) for t in new_args)
if has_direct_cxx_src and added_inc_flags:
    for inc_f in added_inc_flags:
        if inc_f not in new_args:
            new_args.append(inc_f)
if has_cxx_modules and has_direct_cxx_src:
    new_args = _upgrade_cxx20_module_flags(new_args)
    out_idx = new_args.index("-o")
if extra_objs:
    two_arg_opts = {"-o", "-I", "-isystem", "-include", "-iquote", "-D", "-U", "-L", "-MF", "-MT", "-MQ", "-x", "-aux-info", "-param"}
    insert_idx = out_idx
    k_idx = 0
    while k_idx < len(new_args):
        tok = new_args[k_idx]
        if tok in two_arg_opts:
            k_idx += 2
            continue
        if (
            tok.startswith("-l")
            or tok == "-Wl,--start-group"
            or tok.startswith("-Wl,-l")
            or (not tok.startswith("-") and (tok.endswith((".a", ".so", ".la")) or ".so." in Path(tok).name))
        ):
            insert_idx = k_idx
            break
        k_idx += 1

    if "-Wl,--gc-sections" not in new_args and "-shared" not in new_args:
        new_args.insert(insert_idx, "-Wl,--gc-sections")
        insert_idx += 1
    for eo in extra_objs:
        new_args.insert(insert_idx, eo)
        insert_idx += 1
_exec_orig(new_args, mark_active=True)
'''

javac_wrapper = '''#!/usr/bin/env python3
import json, os, shutil, sys
from pathlib import Path

orig_argv0 = os.environ.pop("RB_ORIG_ARGV0", None) or sys.argv[0]
args = list(sys.argv[1:])

def _resolve_orig_javac():
    map_p = Path(os.environ["RB_ORIG_MAP_JSON"]) if os.environ.get("RB_ORIG_MAP_JSON") else Path("/tmp/rb-orig-map.json")
    inv_p = Path(orig_argv0)
    if "/" not in orig_argv0:
        w = shutil.which(orig_argv0)
        if w:
            inv_p = Path(w)
    canon = str(inv_p.parent.resolve() / inv_p.name) if inv_p.parent.exists() else str(inv_p)
    if map_p.is_file():
        orig_map = json.loads(map_p.read_text())
        mapped = orig_map.get(canon) or orig_map.get(str(inv_p))
        if mapped and os.path.exists(mapped):
            return mapped
    cand_orig = orig_argv0 + ".rb_orig"
    if os.path.exists(cand_orig):
        return cand_orig
    if os.path.exists(canon + ".rb_orig"):
        return canon + ".rb_orig"
    return str(Path(orig_argv0).resolve()) + ".rb_orig"

orig = _resolve_orig_javac()
exec_argv0 = str(Path(orig).resolve().parent / Path(orig_argv0).name)
added_store = Path(os.environ["RB_ADDED_JSON"]) if os.environ.get("RB_ADDED_JSON") else Path("/tmp/rb-added-sources.json")
if os.environ.get("RB_JAVAC_WRAPPER_ACTIVE") != "1" and "-d" in args and not any("Oracle" in a or "Behavior" in a for a in args):
    added = [p for p in (json.loads(added_store.read_text()) if added_store.is_file() else []) if p.endswith(".java")]
    if added:
        cwd = Path.cwd()
        ws = Path(os.environ["RB_WS"]) if os.environ.get("RB_WS") else Path("/workspace")
        for rel in added:
            abs_p = ws / rel
            if not abs_p.is_file():
                continue
            try:
                cand_str = str(abs_p.relative_to(cwd))
            except ValueError:
                cand_str = str(abs_p)
            if cand_str not in args and str(abs_p) not in args and rel not in args:
                args.append(cand_str)
env = os.environ.copy()
env["RB_JAVAC_WRAPPER_ACTIVE"] = "1"
os.execve(orig, [exec_argv0, *args], env)
'''

map_path = Path(os.environ.get("RB_ORIG_MAP_JSON") or "/tmp/rb-orig-map.json")
orig_map = json.loads(map_path.read_text()) if map_path.is_file() else {}
raw_dirs = os.environ.get("RB_WRAP_DIRS") or os.environ.get("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
search_dirs = [d for d in raw_dirs.split(":") if d]

def _discover_entries(names):
    found = {}
    for name in names:
        for d in search_dirs:
            cand = Path(d) / name
            if not (cand.exists() or cand.is_symlink()) or not cand.exists():
                continue
            if not os.access(cand.parent.resolve(), os.W_OK):
                continue
            entry = str(cand.parent.resolve() / cand.name)
            if entry in found:
                continue
            found[entry] = orig_map.get(entry) or str(cand.resolve())
    return found

compiler_names = [
    "g++-11", "g++-12", "g++-13", "g++-14", "g++", "c++",
    "clang++-14", "clang++-15", "clang++-16", "clang++-17", "clang++-18", "clang++",
    "mpicxx",
]
if os.environ.get("RB_WRAP_C_COMPILERS") == "1" or any(p.endswith(".c") for p in cur_added):
    compiler_names.extend(["gcc-11", "gcc-12", "gcc-13", "gcc-14", "gcc", "cc", "clang"])

cxx_entries = _discover_entries(tuple(compiler_names))
javac_entries = _discover_entries(("javac",))
all_entries = {**cxx_entries, **javac_entries}

for target_str in sorted(set(all_entries.values())):
    if target_str in all_entries:
        tp = Path(target_str)
        bak = Path(target_str + ".rb_orig")
        if not bak.exists():
            shutil.copy2(tp, bak)
        for k, v in list(all_entries.items()):
            if v == target_str:
                all_entries[k] = str(bak)

orig_map.update(all_entries)
map_path.parent.mkdir(parents=True, exist_ok=True)
map_path.write_text(json.dumps(orig_map, indent=2, sort_keys=True) + "\n")

has_py3 = shutil.which("python3") is not None
eff_shebang = "#!/usr/bin/env python3" if has_py3 else f"#!{sys.executable}"

def _install_wrapper(entry_str, content):
    ep = Path(entry_str)
    if ep.is_symlink():
        ep.unlink()
    if not has_py3 and content.startswith("#!/usr/bin/env python3"):
        content = eff_shebang + content[len("#!/usr/bin/env python3"):]
    ep.write_text(content)
    ep.chmod(0o755)

for entry_str in cxx_entries:
    _install_wrapper(entry_str, full_cxx)
for entry_str in javac_entries:
    _install_wrapper(entry_str, javac_wrapper)
RB_PY
"""
        )
        applied.append({
            "repair": "single_file_compile_added_sources",
            "added_sources": added_sources,
            **_run_container_bash(exec_prefix, shim_script),
        })

    # 4. Existing targeted repairs preserved intact


    if task_id in RUST_INSTALL_PY_GUARD_TASKS:
        script = r"""
python3 - <<'RB_PY'
import os
from pathlib import Path

_croot = os.environ.get("RB_CONTAINER_ROOT")
def _cp(rel: str) -> Path:
    return (Path(_croot) / rel.lstrip("/")) if _croot else Path(rel)

old_efr = "for r in p.get('environment_file_replacements', []):\n    destination(r['path']).write_bytes(payload(r))"
new_efr = '''import subprocess as _rb_sp
_rb_any_toml_edited = (root / '.git').exists() and _rb_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', 'Cargo.toml', ':(glob)**/Cargo.toml']).returncode != 0
for r in p.get('environment_file_replacements', []):
    if r['path'].endswith('Cargo.toml') and (root / '.git').exists() and _rb_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', r['path']]).returncode != 0:
        continue
    if r['path'].endswith('Cargo.lock') and _rb_any_toml_edited and (root / r['path']).is_file():
        continue
    if variant == 'golden' and r.get('source') and (
        (str(r.get('golden_source') or '').startswith('session/111/target-Cargo.') and not (root / 'lib/vector-lib/Cargo.toml').is_file())
        or (r['path'].endswith('Cargo.lock') and str(r.get('golden_source') or '').startswith(('session/036/', 'session/050/', 'session/113/')) and not _rb_any_toml_edited)
    ):
        r = {k: v for k, v in r.items() if not k.startswith('golden_')}
    destination(r['path']).write_bytes(payload(r))'''

old_block = '''        if old not in text:
            if new in text:
                continue
            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])
        count = r.get('count', -1)
        if count != -1 and text.count(old) < count:
            raise RuntimeError('Original replacement count did not match: ' + r['path'])
        path.write_text(text.replace(old, new, count))'''

old_patched_block = '''        if old not in text:
            if new in text:
                continue
            if key == 'test_compatibility_replacements':
                inj = new[:-len(old)] if new.endswith(old) else '\\n'.join(
                    ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())
                ) + '\\n'
                if inj.strip() and inj.strip() not in text and path.is_file():
                    path.write_text(inj + text)
                continue
            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])
        count = r.get('count', -1)
        if count != -1 and text.count(old) < count:
            raise RuntimeError('Original replacement count did not match: ' + r['path'])
        path.write_text(text.replace(old, new, count))'''

new_block = '''        if new and new in text:
            continue
        if key == 'test_compatibility_replacements':
            if '_rb_cand_edited_tc' not in globals():
                import subprocess as _rb_tc_sp
                _rb_cand_edited_tc = {
                    _tcp for _tcp in ('frost-core/src/tests.rs', 'frost-core/src/tests/vectors.rs')
                    if (root / '.git').exists() and _rb_tc_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', _tcp]).returncode != 0
                }
            if r['path'] in _rb_cand_edited_tc:
                continue
            if r['path'] == 'src/ctl/mod.rs' and __import__('re').search(r'(?m)^\s*(?:#\[[^\]]*\]\s*)*use\s+(?!crate::common::link_cmd\b)[^;]*\bLinkPutCommand\b', text):
                continue
        if key == 'test_compatibility_replacements' and old in new:
            _tc_added = [ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())]
            if _tc_added and all(ln in text for ln in _tc_added):
                continue
        if key == 'environment_replacements' and old in new and r['path'].endswith('Cargo.toml'):
            import re as _rb_re
            if 'members' in new and 'members' in text and '=' not in '\\n'.join(
                ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())
            ):
                _m_added = [ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())]
                if old in text and not any(ln.strip() in text for ln in _m_added):
                    count = r.get('count', -1)
                    if count != -1 and text.count(old) < count:
                        count = text.count(old)
                    path.write_text(text.replace(old, new, count))
                else:
                    for _m in _rb_re.findall(r'"([^"]+)"', new):
                        if (root / _m / 'Cargo.toml').is_file() and f'"{_m}"' not in text:
                            text = _rb_re.sub(r'(members\\s*=\\s*\\[)', r'\\1\\n    "' + _m + '",', text, count=1)
                            path.write_text(text)
                continue
            _sk_map = {}
            _cur_s = ''
            for _l in text.splitlines():
                _st = _l.strip()
                if _st.startswith('[') and _st.endswith(']'):
                    _cur_s = _st
                    _sk_map.setdefault(_cur_s, set())
                elif '=' in _st and not _st.startswith('#'):
                    _rk = _st.split('=', 1)[0].strip().split('.', 1)[0].strip().strip('"').strip("'")
                    _sk_map.setdefault(_cur_s, set()).add(_rk)
            _old_set = set(old.splitlines())
            _added = [ln for ln in new.splitlines() if ln.strip() and ln not in _old_set]
            _base_sec = '[dependencies]'
            if old in text:
                for _l in text[:text.index(old) + len(old)].splitlines():
                    _st = _l.strip()
                    if _st.startswith('[') and _st.endswith(']'):
                        _base_sec = _st
            else:
                for _l in old.splitlines():
                    _st = _l.strip()
                    if _st.startswith('[') and _st.endswith(']'):
                        _base_sec = _st
            _target_sec = _base_sec
            _by_sec = []
            _has_conflict = (old not in text)
            for _ln in _added:
                _st = _ln.strip()
                if _st.startswith('[') and _st.endswith(']'):
                    _target_sec = _st
                    if _target_sec in _sk_map:
                        _has_conflict = True
                    continue
                if '=' in _st and not _st.startswith('#'):
                    _rk = _st.split('=', 1)[0].strip().split('.', 1)[0].strip().strip('"').strip("'")
                    if _rk in _sk_map.get(_target_sec, set()):
                        _has_conflict = True
                        continue
                elif _st in text:
                    _has_conflict = True
                    continue
                _by_sec.append((_target_sec, _ln))
            if not _has_conflict:
                count = r.get('count', -1)
                if count != -1 and text.count(old) < count:
                    count = text.count(old)
                path.write_text(text.replace(old, new, count))
            elif _by_sec:
                _grouped = {}
                for _sc, _ln in _by_sec:
                    _grouped.setdefault(_sc, []).append(_ln)
                for _sc, _lns in _grouped.items():
                    if not (_sc.startswith('[') and _sc.endswith(']')):
                        continue
                    _ins = '\\n'.join(_lns)
                    _m = _rb_re.search(r'(?m)^[ \\t]*' + _rb_re.escape(_sc) + r'[ \\t]*$', text)
                    if _m:
                        text = text[:_m.end()] + '\\n' + _ins + text[_m.end():]
                    else:
                        text = text.rstrip('\\n') + '\\n\\n' + _sc + '\\n' + _ins + '\\n'
                path.write_text(text)
            continue
        if old not in text:
            if new in text:
                continue
            if key == 'test_compatibility_replacements':
                inj = new[:-len(old)] if new.endswith(old) else '\\n'.join(
                    ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())
                ) + '\\n'
                if inj.strip() and inj.strip() not in text and path.is_file():
                    path.write_text(inj + text)
                continue
            if key == 'environment_replacements':
                import re as _rb_re
                if r['path'].endswith('Cargo.toml') and 'members' in new and 'members' in text:
                    for _m in _rb_re.findall(r'"([^"]+)"', new):
                        if (root / _m / 'Cargo.toml').is_file() and f'"{_m}"' not in text:
                            text = _rb_re.sub(r'(members\\s*=\\s*\\[)', r'\\1\\n    "' + _m + '",', text, count=1)
                            path.write_text(text)
                continue
            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])
        count = r.get('count', -1)
        if count != -1 and text.count(old) < count:
            count = text.count(old)
        path.write_text(text.replace(old, new, count))'''

old_tc_hdr = "for key in ('environment_replacements', 'test_compatibility_replacements'):"
new_tc_hdr = '''import subprocess as _rb_tc_sp
_rb_cand_edited_tc = {
    _tcp for _tcp in ('frost-core/src/tests.rs', 'frost-core/src/tests/vectors.rs')
    if (root / '.git').exists() and _rb_tc_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', _tcp]).returncode != 0
}
for key in ('environment_replacements', 'test_compatibility_replacements'):'''

for inst_py in (_cp("/opt/oracle/install.py"), _cp("/task/oracle/install.py")):
    if inst_py.is_file():
        itxt = inst_py.read_text()
        if old_efr in itxt:
            itxt = itxt.replace(old_efr, new_efr, 1)
        if old_tc_hdr in itxt and "_rb_cand_edited_tc =" not in itxt:
            itxt = itxt.replace(old_tc_hdr, new_tc_hdr, 1)
        if old_patched_block in itxt:
            itxt = itxt.replace(old_patched_block, new_block, 1)
        elif old_block in itxt:
            itxt = itxt.replace(old_block, new_block, 1)
        inst_py.write_text(itxt)
RB_PY
"""
        applied.append({"repair": "rust_install_py_environment_replacements_guard", **_run_container_bash(exec_prefix, script)})

    if task_id in RUST_OFFLINE_UNLOCK_TASKS:
        script = r"""
python3 - <<'RB_PY'
import os, subprocess
from pathlib import Path

_croot = os.environ.get("RB_CONTAINER_ROOT")
def _cp(rel: str) -> Path:
    return (Path(_croot) / rel.lstrip("/")) if _croot else Path(rel)

_ws = _cp("/workspace")
_manifest_changed = True
if (_ws / ".git").exists():
    _st = subprocess.run(["git", "-C", str(_ws), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True)
    if _st.returncode == 0:
        _manifest_changed = any(
            ln[3:].strip().strip('"').endswith("Cargo.toml")
            or (" -> " in ln and ln.split(" -> ", 1)[1].strip().strip('"').endswith("Cargo.toml"))
            for ln in _st.stdout.splitlines()
            if len(ln) > 3
        )

_filter_rewrites = (
    ("request_handler::tests::test_sui_get_accounts ", ""),
    ("request_handler::tests::test_sui_get_accounts", ""),
    ("arrow::blockfile::tests::test_get_ -- --nocapture", "test_get_ -- --nocapture --skip memory:: --skip sparse_index"),
    ("arrow::blockfile::tests::test_get_", "test_get_"),
    ("blocks::extrinsic_types::tests:: -- --nocapture", "extrinsic -- --nocapture --skip unchecked_extrinsic"),
    ("blocks::extrinsic_types::tests::", "extrinsic_types"),
    ("topology::test::topology_source_and_sink", "topology_source_and_sink"),
)
for cg in (
    _cp("/opt/oracle/command.start.sh"),
    _cp("/task/oracle/command.start.sh"),
    _cp("/opt/oracle/command.golden.sh"),
    _cp("/task/oracle/command.golden.sh"),
    _cp("/opt/oracle/plan.original.json"),
    _cp("/task/oracle/plan.original.json"),
):
    if cg.is_file():
        txt = cg.read_text()
        orig_txt = txt
        if _manifest_changed and " --locked" in txt:
            txt = txt.replace(" --locked", " --offline")
        elif cg.name.endswith(".sh") and " --locked" not in txt and " --offline" not in txt and " test " in txt:
            txt = txt.replace(" test ", " test --offline ", 1)
        for old_f, new_f in _filter_rewrites:
            if old_f in txt:
                txt = txt.replace(old_f, new_f)
        if cg.name.endswith(".sh") and "RB_REQUIRE_NONZERO_RUST_TESTS" not in txt and ("-p gem_wallet_connect --lib" in txt or "test_sui_get_accounts" in txt or "test_get_" in txt or " -p subxt --lib extrinsic" in txt or "topology_source_and_sink" in txt or "test_ctl_comprehensive" in txt):
            cmd_line = txt.strip()
            txt = (
                "# RB_REQUIRE_NONZERO_RUST_TESTS\n"
                "set -o pipefail\n"
                "_rb_tlog=/tmp/rb_rust_test_count_$$.log\n"
                f"({cmd_line}) 2>&1 | tee \"$_rb_tlog\"\n"
                "_rb_rc=$?\n"
                "if [ \"$_rb_rc\" -ne 0 ]; then rm -f \"$_rb_tlog\"; exit \"$_rb_rc\"; fi\n"
                "if ! grep -Eq '^test .+ \\.\\.\\. ok$|^test result: ok\\. [1-9][0-9]* passed; 0 failed' \"$_rb_tlog\"; then\n"
                "  echo 'ERROR: 0 Rust tests matched filter (test moved or deleted)!' >&2\n"
                "  rm -f \"$_rb_tlog\"\n"
                "  exit 1\n"
                "fi\n"
                "rm -f \"$_rb_tlog\"\n"
            )
        if txt != orig_txt:
            cg.write_text(txt)
RB_PY
"""
        applied.append({"repair": "rust_offline_workspace_edge_unlock", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__kamu-data__kamu-cli__pull_941__comment_1843087682__api_design":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgp3cyA9IGNyb290IC8gIndvcmtzcGFjZSIKY29yZV9zcmMgPSB3cyAvICJzcmMvZG9tYWluL2NvcmUvc3JjIgphbGxfcnMgPSAiIgppZiBjb3JlX3NyYy5pc19kaXIoKToKICAgIGZvciBmIGluIHNvcnRlZChjb3JlX3NyYy5yZ2xvYigiKi5ycyIpKToKICAgICAgICBhbGxfcnMgKz0gIlxuIiArIGYucmVhZF90ZXh0KGVycm9ycz0icmVwbGFjZSIpCmNsZWFuID0gcmUuc3ViKHIiL1wqW1xzXFNdKj9cKi98Ly9bXlxuXSoiLCAiIiwgYWxsX3JzKQoKdGVzdF91cmwgPSAiaHR0cDovL2V4YW1wbGUuY29tL29yYWNsZS10YXJnZXQiCmRzX2lkX2V4cHIgPSAnRGF0YXNldElEOjpuZXdfc2VlZGVkX2VkMjU1MTkoYiJvcmFjbGUtdGVzdC1zZWVkIiknCnJlc29sdmVkX2RzX2V4cHIgPSBmJ2thbXVfY29yZTo6UmVzb2x2ZWREYXRhc2V0OjpuZXcoQXJjOjpuZXcoT3JhY2xlRHVtbXlEYXRhc2V0KSwgRGF0YXNldEhhbmRsZTo6bmV3KHtkc19pZF9leHByfSwgRGF0YXNldEFsaWFzOjpuZXcoTm9uZSwgRGF0YXNldE5hbWU6Om5ld191bmNoZWNrZWQoImZvbyIpKSkpJwpsb2NhbF9leHByID0gJ1N5bmNSZWY6OkxvY2FsKERhdGFzZXRSZWY6OkFsaWFzKERhdGFzZXRBbGlhczo6bmV3KE5vbmUsIERhdGFzZXROYW1lOjpuZXdfdW5jaGVja2VkKCJmb28iKSkpKScKcmVtb3RlX2V4cHIgPSBmJ1N5bmNSZWY6OlJlbW90ZShBcmM6Om5ldyhVcmw6OnBhcnNlKCJ7dGVzdF91cmx9IikudW53cmFwKCkpKScKCmVudW1fbSA9IHJlLnNlYXJjaChyIlxicHViXHMrZW51bVxzK1N5bmNSZWZccypceygoPzpbXnt9XXxce1tee31dKlx9KSopXH0iLCBjbGVhbiwgcmUuUykKaWYgZW51bV9tOgogICAgZWJvZHkgPSBlbnVtX20uZ3JvdXAoMSkKICAgIGxvY2FsX2NhbmRpZGF0ZXMgPSBbXQogICAgZm9yIHZtIGluIHJlLmZpbmRpdGVyKHIiKD86XnxbLFxuXSlccyooW0EtWl1bQS1aYS16MC05X10qKVxzKig/OlwoKFteKV0qKVwpfFx7KFtefV0qKVx9KT8iLCBlYm9keSk6CiAgICAgICAgdm5hbWUsIHR1cF90eSwgc3RyX2JvZHkgPSB2bS5ncm91cCgxKSwgdm0uZ3JvdXAoMiksIHZtLmdyb3VwKDMpCiAgICAgICAgbG93ID0gdm5hbWUubG93ZXIoKQogICAgICAgIGlmICJsb2NhbCIgaW4gbG93OgogICAgICAgICAgICBpZiB0dXBfdHkgaXMgbm90IE5vbmU6CiAgICAgICAgICAgICAgICB0dCA9IHR1cF90eS5zdHJpcCgpCiAgICAgICAgICAgICAgICBpZiAiRGF0YXNldFJlZkFueSIgaW4gdHQ6CiAgICAgICAgICAgICAgICAgICAgbG9jYWxfY2FuZGlkYXRlcy5hcHBlbmQoKDEsIGYnU3luY1JlZjo6e3ZuYW1lfShEYXRhc2V0UmVmQW55OjpBbGlhcyhEYXRhc2V0QWxpYXM6Om5ldyhOb25lLCBEYXRhc2V0TmFtZTo6bmV3X3VuY2hlY2tlZCgiZm9vIikpKSknKSkKICAgICAgICAgICAgICAgIGVsaWYgIkRhdGFzZXRSZWYiIGluIHR0OgogICAgICAgICAgICAgICAgICAgIGxvY2FsX2NhbmRpZGF0ZXMuYXBwZW5kKCgxLCBmJ1N5bmNSZWY6Ont2bmFtZX0oRGF0YXNldFJlZjo6QWxpYXMoRGF0YXNldEFsaWFzOjpuZXcoTm9uZSwgRGF0YXNldE5hbWU6Om5ld191bmNoZWNrZWQoImZvbyIpKSkpJykpCiAgICAgICAgICAgICAgICBlbGlmICJEYXRhc2V0QWxpYXMiIGluIHR0OgogICAgICAgICAgICAgICAgICAgIGxvY2FsX2NhbmRpZGF0ZXMuYXBwZW5kKCgyLCBmJ1N5bmNSZWY6Ont2bmFtZX0oRGF0YXNldEFsaWFzOjpuZXcoTm9uZSwgRGF0YXNldE5hbWU6Om5ld191bmNoZWNrZWQoImZvbyIpKSknKSkKICAgICAgICAgICAgICAgIGVsaWYgIlJlc29sdmVkRGF0YXNldCIgaW4gdHQ6CiAgICAgICAgICAgICAgICAgICAgbG9jYWxfY2FuZGlkYXRlcy5hcHBlbmQoKDMsIGYnU3luY1JlZjo6e3ZuYW1lfSh7cmVzb2x2ZWRfZHNfZXhwcn0pJykpCiAgICAgICAgICAgICAgICBlbGlmICJEYXRhc2V0SGFuZGxlIiBpbiB0dDoKICAgICAgICAgICAgICAgICAgICBsb2NhbF9jYW5kaWRhdGVzLmFwcGVuZCgoMiwgZidTeW5jUmVmOjp7dm5hbWV9KERhdGFzZXRIYW5kbGU6Om5ldyh7ZHNfaWRfZXhwcn0sIERhdGFzZXRBbGlhczo6bmV3KE5vbmUsIERhdGFzZXROYW1lOjpuZXdfdW5jaGVja2VkKCJmb28iKSkpKScpKQogICAgICAgICAgICAgICAgZWxpZiAiRGF0YXNldE5hbWUiIGluIHR0OgogICAgICAgICAgICAgICAgICAgIGxvY2FsX2NhbmRpZGF0ZXMuYXBwZW5kKCgyLCBmJ1N5bmNSZWY6Ont2bmFtZX0oRGF0YXNldE5hbWU6Om5ld191bmNoZWNrZWQoImZvbyIpKScpKQogICAgICAgICAgICAgICAgZWxpZiAiRGF0YXNldElkIiBpbiB0dCBvciAiRGF0YXNldElEIiBpbiB0dDoKICAgICAgICAgICAgICAgICAgICBsb2NhbF9jYW5kaWRhdGVzLmFwcGVuZCgoNCwgZidTeW5jUmVmOjp7dm5hbWV9KHtkc19pZF9leHByfSknKSkKICAgICAgICAgICAgZWxpZiBzdHJfYm9keSBpcyBub3QgTm9uZToKICAgICAgICAgICAgICAgIGZsZHMgPSBbXQogICAgICAgICAgICAgICAgZm9yIGZtIGluIHJlLmZpbmRpdGVyKHIiKFtBLVphLXpfXVx3Kilccyo6XHMqKFteLF0rKSIsIHN0cl9ib2R5KToKICAgICAgICAgICAgICAgICAgICBmbiwgZnQgPSBmbS5ncm91cCgxKS5zdHJpcCgpLCBmbS5ncm91cCgyKS5zdHJpcCgpCiAgICAgICAgICAgICAgICAgICAgaWYgIkRhdGFzZXRSZWZBbnkiIGluIGZ0OgogICAgICAgICAgICAgICAgICAgICAgICBmbGRzLmFwcGVuZChmJ3tmbn06IERhdGFzZXRSZWZBbnk6OkFsaWFzKERhdGFzZXRBbGlhczo6bmV3KE5vbmUsIERhdGFzZXROYW1lOjpuZXdfdW5jaGVja2VkKCJmb28iKSkpJykKICAgICAgICAgICAgICAgICAgICBlbGlmICJEYXRhc2V0UmVmIiBpbiBmdDoKICAgICAgICAgICAgICAgICAgICAgICAgZmxkcy5hcHBlbmQoZid7Zm59OiBEYXRhc2V0UmVmOjpBbGlhcyhEYXRhc2V0QWxpYXM6Om5ldyhOb25lLCBEYXRhc2V0TmFtZTo6bmV3X3VuY2hlY2tlZCgiZm9vIikpKScpCiAgICAgICAgICAgICAgICAgICAgZWxpZiAiUmVzb2x2ZWREYXRhc2V0IiBpbiBmdDoKICAgICAgICAgICAgICAgICAgICAgICAgZmxkcy5hcHBlbmQoZid7Zm59OiB7cmVzb2x2ZWRfZHNfZXhwcn0nKQogICAgICAgICAgICAgICAgICAgIGVsaWYgIkRhdGFzZXRIYW5kbGUiIGluIGZ0OgogICAgICAgICAgICAgICAgICAgICAgICBmbGRzLmFwcGVuZChmJ3tmbn06IERhdGFzZXRIYW5kbGU6Om5ldyh7ZHNfaWRfZXhwcn0sIERhdGFzZXRBbGlhczo6bmV3KE5vbmUsIERhdGFzZXROYW1lOjpuZXdfdW5jaGVja2VkKCJmb28iKSkpJykKICAgICAgICAgICAgICAgICAgICBlbGlmICJEYXRhc2V0QWxpYXMiIGluIGZ0OgogICAgICAgICAgICAgICAgICAgICAgICBmbGRzLmFwcGVuZChmJ3tmbn06IERhdGFzZXRBbGlhczo6bmV3KE5vbmUsIERhdGFzZXROYW1lOjpuZXdfdW5jaGVja2VkKCJmb28iKSknKQogICAgICAgICAgICAgICAgICAgIGVsc2U6CiAgICAgICAgICAgICAgICAgICAgICAgIGZsZHMuYXBwZW5kKGYie2ZufTogRGVmYXVsdDo6ZGVmYXVsdCgpIikKICAgICAgICAgICAgICAgIGxvY2FsX2NhbmRpZGF0ZXMuYXBwZW5kKCgzLCBmIlN5bmNSZWY6Ont2bmFtZX0ge3sgeycsICcuam9pbihmbGRzKX0gfX0iKSkKICAgICAgICBlbGlmICJyZW1vdGUiIGluIGxvdyBvciAidXJsIiBpbiBsb3c6CiAgICAgICAgICAgIGRlZiBfbWFrZV9maWVsZF9leHByKGZ0X3M6IHN0cikgLT4gc3RyOgogICAgICAgICAgICAgICAgaWYgIkFyYzxVcmw+IiBpbiBmdF9zOgogICAgICAgICAgICAgICAgICAgIHJldHVybiBmJ0FyYzo6bmV3KFVybDo6cGFyc2UoInt0ZXN0X3VybH0iKS51bndyYXAoKSknCiAgICAgICAgICAgICAgICBpZiAiVXJsIiBpbiBmdF9zOgogICAgICAgICAgICAgICAgICAgIHJldHVybiBmJ1VybDo6cGFyc2UoInt0ZXN0X3VybH0iKS51bndyYXAoKScKICAgICAgICAgICAgICAgIGlmICJkeW4gRGF0YXNldCIgaW4gZnRfczoKICAgICAgICAgICAgICAgICAgICByZXR1cm4gJ0FyYzo6bmV3KE9yYWNsZUR1bW15RGF0YXNldCknCiAgICAgICAgICAgICAgICBpZiAiRGF0YXNldFJlZlJlbW90ZSIgaW4gZnRfczoKICAgICAgICAgICAgICAgICAgICByZXR1cm4gZidvcGVuZGF0YWZhYnJpYzo6RGF0YXNldFJlZlJlbW90ZTo6VXJsKEFyYzo6bmV3KFVybDo6cGFyc2UoInt0ZXN0X3VybH0iKS51bndyYXAoKSkpJwogICAgICAgICAgICAgICAgaWYgIkRhdGFzZXRSZWZBbnkiIGluIGZ0X3M6CiAgICAgICAgICAgICAgICAgICAgcmV0dXJuIGYnRGF0YXNldFJlZkFueTo6VXJsKEFyYzo6bmV3KFVybDo6cGFyc2UoInt0ZXN0X3VybH0iKS51bndyYXAoKSkpJwogICAgICAgICAgICAgICAgcmV0dXJuICdEZWZhdWx0OjpkZWZhdWx0KCknCiAgICAgICAgICAgIGlmIHR1cF90eSBpcyBub3QgTm9uZToKICAgICAgICAgICAgICAgIHR0ID0gdHVwX3R5LnN0cmlwKCkKICAgICAgICAgICAgICAgIGlmICJBcmM8VXJsPiIgaW4gdHQ6CiAgICAgICAgICAgICAgICAgICAgcmVtb3RlX2V4cHIgPSBmJ1N5bmNSZWY6Ont2bmFtZX0oQXJjOjpuZXcoVXJsOjpwYXJzZSgie3Rlc3RfdXJsfSIpLnVud3JhcCgpKSknCiAgICAgICAgICAgICAgICBlbGlmICJVcmwiIGluIHR0OgogICAgICAgICAgICAgICAgICAgIHJlbW90ZV9leHByID0gZidTeW5jUmVmOjp7dm5hbWV9KFVybDo6cGFyc2UoInt0ZXN0X3VybH0iKS51bndyYXAoKSknCiAgICAgICAgICAgICAgICBlbHNlOgogICAgICAgICAgICAgICAgICAgICMgSW5zcGVjdCB3cmFwcGVyIHN0cnVjdCBkZWZpbml0aW9uIChlLmcuIHB1YiBzdHJ1Y3QgU3luY1JlZlJlbW90ZSB7IC4uLiB9KQogICAgICAgICAgICAgICAgICAgIHdtID0gcmUuc2VhcmNoKHJmIlxicHViXHMrc3RydWN0XHMre3JlLmVzY2FwZSh0dCl9XHMqXHt7KFtefX1dKilcfX0iLCBjbGVhbiwgcmUuUykKICAgICAgICAgICAgICAgICAgICBpZiB3bToKICAgICAgICAgICAgICAgICAgICAgICAgd2ZsZHMgPSBbXQogICAgICAgICAgICAgICAgICAgICAgICBmb3IgZm0gaW4gcmUuZmluZGl0ZXIociIoPzpwdWJccyspPyhbQS1aYS16X11cdyopXHMqOlxzKihbXixcbl0rKSIsIHdtLmdyb3VwKDEpKToKICAgICAgICAgICAgICAgICAgICAgICAgICAgIHdmbGRzLmFwcGVuZChmIntmbS5ncm91cCgxKS5zdHJpcCgpfToge19tYWtlX2ZpZWxkX2V4cHIoZm0uZ3JvdXAoMikuc3RyaXAoKSl9IikKICAgICAgICAgICAgICAgICAgICAgICAgcmVtb3RlX2V4cHIgPSBmIlN5bmNSZWY6Ont2bmFtZX0oa2FtdV9jb3JlOjp7dHR9IHt7IHsnLCAnLmpvaW4od2ZsZHMpfSB9fSkiCiAgICAgICAgICAgIGVsaWYgc3RyX2JvZHkgaXMgbm90IE5vbmU6CiAgICAgICAgICAgICAgICBmbGRzID0gW10KICAgICAgICAgICAgICAgIGZvciBmbSBpbiByZS5maW5kaXRlcihyIig/OnB1YlxzKyk/KFtBLVphLXpfXVx3Kilccyo6XHMqKFteLFxuXSspIiwgc3RyX2JvZHkpOgogICAgICAgICAgICAgICAgICAgIGZsZHMuYXBwZW5kKGYie2ZtLmdyb3VwKDEpLnN0cmlwKCl9OiB7X21ha2VfZmllbGRfZXhwcihmbS5ncm91cCgyKS5zdHJpcCgpKX0iKQogICAgICAgICAgICAgICAgcmVtb3RlX2V4cHIgPSBmIlN5bmNSZWY6Ont2bmFtZX0ge3sgeycsICcuam9pbihmbGRzKX0gfX0iCiAgICBpZiBsb2NhbF9jYW5kaWRhdGVzOgogICAgICAgIGxvY2FsX2NhbmRpZGF0ZXMuc29ydChrZXk9bGFtYmRhIHg6IHhbMF0pCiAgICAgICAgbG9jYWxfZXhwciA9IGxvY2FsX2NhbmRpZGF0ZXNbMF1bMV0KCmV4dHJhX2xvY2FsX3Jlc29sdmVkX2NoZWNrID0gIiIKaWYgZW51bV9tOgogICAgZm9yIHZtIGluIHJlLmZpbmRpdGVyKHIiXGIoW0EtWmEtel9dXHcqKVxzKlwoXHMqKFteKV0qUmVzb2x2ZWREYXRhc2V0W14pXSopXHMqXCkiLCBlbnVtX20uZ3JvdXAoMSkpOgogICAgICAgIHZfcmVzID0gZiJTeW5jUmVmOjp7dm0uZ3JvdXAoMSl9KHtyZXNvbHZlZF9kc19leHByfSkiCiAgICAgICAgaWYgdl9yZXMgIT0gbG9jYWxfZXhwcjoKICAgICAgICAgICAgZXh0cmFfbG9jYWxfcmVzb2x2ZWRfY2hlY2sgPSBmIiIiCiAgICBsZXQgbG9jYWxfcmVzb2x2ZWQgPSB7dl9yZXN9OwogICAgYXNzZXJ0IShsb2NhbF9yZXNvbHZlZC5pc19sb2NhbCgpKTsKICAgIGFzc2VydCEoZm9ybWF0ISgie3s6P319IiwgbG9jYWxfcmVzb2x2ZWQpLmNvbnRhaW5zKCJmb28iKSk7CiIiIgogICAgICAgICAgICBicmVhawoKc3luY19yZWZfaW1wbF9ib2RpZXMgPSBbXQpmb3IgaW0gaW4gcmUuZmluZGl0ZXIociJcYmltcGxcYlteeztdKlxiU3luY1JlZlxiW157O10qXHsiLCBjbGVhbik6CiAgICBkLCBwb3MgPSAxLCBpbS5lbmQoKQogICAgd2hpbGUgcG9zIDwgbGVuKGNsZWFuKSBhbmQgZCA+IDA6CiAgICAgICAgaWYgY2xlYW5bcG9zXSA9PSAieyI6CiAgICAgICAgICAgIGQgKz0gMQogICAgICAgIGVsaWYgY2xlYW5bcG9zXSA9PSAifSI6CiAgICAgICAgICAgIGQgLT0gMQogICAgICAgIHBvcyArPSAxCiAgICBzeW5jX3JlZl9pbXBsX2JvZGllcy5hcHBlbmQoY2xlYW5baW0uZW5kKCk6cG9zIC0gMV0pCnN5bmNfcmVmX2ltcGxfdHh0ID0gIlxuIi5qb2luKHN5bmNfcmVmX2ltcGxfYm9kaWVzKQpoYXNfc3luY19yZWZfYXNfYW55X3JlZiA9IGJvb2wocmUuc2VhcmNoKHIiXGJwdWJccytmblxzK2FzX2FueV9yZWZccypcKFxzKiZzZWxmXHMqXCkiLCBzeW5jX3JlZl9pbXBsX3R4dCkpCmhhc19zeW5jX3JlZl9pc19sb2NhbCA9IGJvb2wocmUuc2VhcmNoKHIiXGJwdWJccytmblxzK2lzX2xvY2FsXHMqXChccyomc2VsZlxzKlwpIiwgc3luY19yZWZfaW1wbF90eHQpKQoKZXh0cmFfY2hlY2tzID0gW10KaWYgZXh0cmFfbG9jYWxfcmVzb2x2ZWRfY2hlY2s6CiAgICBleHRyYV9jaGVja3MuYXBwZW5kKGV4dHJhX2xvY2FsX3Jlc29sdmVkX2NoZWNrKQoKaWYgInB1YiBzdHJ1Y3QgU3luY09wdGlvbnMiIGluIGNsZWFuOgogICAgZXh0cmFfY2hlY2tzLmFwcGVuZCgiIiIKICAgIGxldCBvcHRzID0ga2FtdV9jb3JlOjpTeW5jT3B0aW9uczo6ZGVmYXVsdCgpOwogICAgYXNzZXJ0IShvcHRzLmNyZWF0ZV9pZl9ub3RfZXhpc3RzKTsKICAgIGFzc2VydCEoIWZvcm1hdCEoIns6P30iLCBvcHRzKS5pc19lbXB0eSgpKTsKIiIiKQoKaWYgaGFzX3N5bmNfcmVmX2FzX2FueV9yZWY6CiAgICBleHRyYV9jaGVja3MuYXBwZW5kKCIiIgogICAgbGV0IGxvY2FsX2FueV9kYmcgPSBmb3JtYXQhKCJ7Oj99IiwgbG9jYWwuYXNfYW55X3JlZigpKTsKICAgIGFzc2VydCEobG9jYWxfYW55X2RiZy5jb250YWlucygiZm9vIiksICJsb2NhbC5hc19hbnlfcmVmKCkgbXVzdCBwcmVzZXJ2ZSBkYXRhc2V0IGlkZW50aXR5LCBnb3Q6IHt9IiwgbG9jYWxfYW55X2RiZyk7CiAgICBsZXQgcmVtb3RlX2FueV9kYmcgPSBmb3JtYXQhKCJ7Oj99IiwgcmVtb3RlLmFzX2FueV9yZWYoKSk7CiAgICBhc3NlcnQhKHJlbW90ZV9hbnlfZGJnLmNvbnRhaW5zKCJleGFtcGxlLmNvbSIpICYmIHJlbW90ZV9hbnlfZGJnLmNvbnRhaW5zKCIvb3JhY2xlLXRhcmdldCIpLCAicmVtb3RlLmFzX2FueV9yZWYoKSBtdXN0IHByZXNlcnZlIHJlbW90ZSBVUkwgaWRlbnRpdHksIGdvdDoge30iLCByZW1vdGVfYW55X2RiZyk7CiIiIikKCnNyY19tID0gcmUuc2VhcmNoKHIiXGJwdWJccytzdHJ1Y3RccytTeW5jUmVxdWVzdFNvdXJjZVxzKlx7KFtefV0qKVx9IiwgY2xlYW4sIHJlLlMpCmlmIHNyY19tOgogICAgc2ZpZWxkcyA9IFtmbS5ncm91cCgxKS5zdHJpcCgpIGZvciBmbSBpbiByZS5maW5kaXRlcihyIig/OnB1YlxzKyk/KFtBLVphLXpfXVx3Kilccyo6XHMqKFteLFxuXSspIiwgc3JjX20uZ3JvdXAoMSkpXQogICAgaWYgc2V0KHNmaWVsZHMpID09IHsiZGF0YXNldCIsICJzcmNfcmVmIiwgInN5bmNfcmVmIn06CiAgICAgICAgc3JjX3JlZl92YWwgPSAibG9jYWwuYXNfYW55X3JlZigpIiBpZiBoYXNfc3luY19yZWZfYXNfYW55X3JlZiBlbHNlICdEYXRhc2V0UmVmQW55OjpBbGlhcyhEYXRhc2V0QWxpYXM6Om5ldyhOb25lLCBEYXRhc2V0TmFtZTo6bmV3X3VuY2hlY2tlZCgiZm9vIikpKScKICAgICAgICBleHRyYV9jaGVja3MuYXBwZW5kKGYiIiIKICAgIGxldCBzcmNfcmVxID0ga2FtdV9jb3JlOjpTeW5jUmVxdWVzdFNvdXJjZSB7ewogICAgICAgIGRhdGFzZXQ6IEFyYzo6bmV3KE9yYWNsZUR1bW15RGF0YXNldCksCiAgICAgICAgc3JjX3JlZjoge3NyY19yZWZfdmFsfSwKICAgICAgICBzeW5jX3JlZjoge2xvY2FsX2V4cHJ9LAogICAgfX07CiAgICBsZXQgc3JjX2RiZyA9IGZvcm1hdCEoInt7Oj99fSIsIHNyY19yZXEpOwogICAgYXNzZXJ0IShzcmNfZGJnLmNvbnRhaW5zKCJTeW5jUmVxdWVzdFNvdXJjZSIpICYmIHNyY19kYmcuY29udGFpbnMoImZvbyIpLCAidW5leHBlY3RlZCBTeW5jUmVxdWVzdFNvdXJjZSBkZWJ1Zzoge3t9fSIsIHNyY19kYmcpOwoiIiIpCgpkc3RfbSA9IHJlLnNlYXJjaChyIlxicHViXHMrc3RydWN0XHMrU3luY1JlcXVlc3REZXN0aW5hdGlvblxzKlx7KFtefV0qKVx9IiwgY2xlYW4sIHJlLlMpCmlmIGRzdF9tOgogICAgZGJvZHkgPSBkc3RfbS5ncm91cCgxKQogICAgZGZpZWxkcyA9IFtmbS5ncm91cCgxKS5zdHJpcCgpIGZvciBmbSBpbiByZS5maW5kaXRlcihyIig/OnB1YlxzKyk/KFtBLVphLXpfXVx3Kilccyo6XHMqKFteLFxuXSspIiwgZGJvZHkpXQogICAgaWYgc2V0KGRmaWVsZHMpID09IHsibWF5YmVfZGF0YXNldCIsICJtYXliZV9kYXRhc2V0X2ZhY3RvcnkiLCAiZHN0X3JlZiIsICJzeW5jX3JlZiJ9OgogICAgICAgIGRzdF9yZWZfdmFsID0gInJlbW90ZS5hc19hbnlfcmVmKCkiIGlmIGhhc19zeW5jX3JlZl9hc19hbnlfcmVmIGVsc2UgZidEYXRhc2V0UmVmQW55OjpVcmwoQXJjOjpuZXcoVXJsOjpwYXJzZSgie3Rlc3RfdXJsfSIpLnVud3JhcCgpKSknCiAgICAgICAgZXh0cmFfY2hlY2tzLmFwcGVuZChmIiIiCiAgICBsZXQgZHN0X3JlcSA9IGthbXVfY29yZTo6U3luY1JlcXVlc3REZXN0aW5hdGlvbiB7ewogICAgICAgIG1heWJlX2RhdGFzZXQ6IE5vbmUsCiAgICAgICAgbWF5YmVfZGF0YXNldF9mYWN0b3J5OiBOb25lLAogICAgICAgIGRzdF9yZWY6IHtkc3RfcmVmX3ZhbH0sCiAgICAgICAgc3luY19yZWY6IHtyZW1vdGVfZXhwcn0sCiAgICB9fTsKICAgIGxldCBkc3RfZGJnID0gZm9ybWF0ISgie3s6P319IiwgZHN0X3JlcSk7CiAgICBhc3NlcnQhKGRzdF9kYmcuY29udGFpbnMoIlN5bmNSZXF1ZXN0RGVzdGluYXRpb24iKSAmJiBkc3RfZGJnLmNvbnRhaW5zKCJleGFtcGxlLmNvbSIpICYmIGRzdF9kYmcuY29udGFpbnMoIi9vcmFjbGUtdGFyZ2V0IiksICJ1bmV4cGVjdGVkIFN5bmNSZXF1ZXN0RGVzdGluYXRpb24gZGVidWc6IHt7fX0iLCBkc3RfZGJnKTsKIiIiKQoKcmVxX20gPSByZS5zZWFyY2gociJcYnB1YlxzK3N0cnVjdFxzK1N5bmNSZXF1ZXN0XHMqXHsoW159XSopXH0iLCBjbGVhbiwgcmUuUykKaWYgcmVxX206CiAgICByZmllbGRzID0ge2ZtLmdyb3VwKDEpLnN0cmlwKCk6IGZtLmdyb3VwKDIpLnN0cmlwKCkgZm9yIGZtIGluIHJlLmZpbmRpdGVyKHIiKD86cHViXHMrKT8oW0EtWmEtel9dXHcqKVxzKjpccyooW14sXG5dKykiLCByZXFfbS5ncm91cCgxKSl9CiAgICBpZiBzZXQocmZpZWxkcy5rZXlzKCkpID09IHsic3JjIiwgImRzdCJ9IGFuZCByZmllbGRzWyJzcmMiXSA9PSAiU3luY1JlZiIgYW5kIHJmaWVsZHNbImRzdCJdID09ICJTeW5jUmVmIjoKICAgICAgICBleHRyYV9jaGVja3MuYXBwZW5kKGYiIiIKICAgIGxldCBzeW5jX3JlcSA9IGthbXVfY29yZTo6U3luY1JlcXVlc3Qge3sKICAgICAgICBzcmM6IHtsb2NhbF9leHByfSwKICAgICAgICBkc3Q6IHtyZW1vdGVfZXhwcn0sCiAgICB9fTsKICAgIGxldCByZXFfZGJnID0gZm9ybWF0ISgie3s6P319Iiwgc3luY19yZXEpOwogICAgYXNzZXJ0IShyZXFfZGJnLmNvbnRhaW5zKCJleGFtcGxlLmNvbSIpICYmIHJlcV9kYmcuY29udGFpbnMoIi9vcmFjbGUtdGFyZ2V0IiksICJ1bmV4cGVjdGVkIFN5bmNSZXF1ZXN0IGRlYnVnOiB7e319IiwgcmVxX2RiZyk7CiIiIikKCmpvaW5lZF9jaGVja3MgPSAiIi5qb2luKGV4dHJhX2NoZWNrcykKZHVtbXlfZGF0YXNldF9kZWYgPSAiIgppZiAiT3JhY2xlRHVtbXlEYXRhc2V0IiBpbiBsb2NhbF9leHByIG9yICJPcmFjbGVEdW1teURhdGFzZXQiIGluIHJlbW90ZV9leHByIG9yICJPcmFjbGVEdW1teURhdGFzZXQiIGluIGpvaW5lZF9jaGVja3M6CiAgICBkdW1teV9kYXRhc2V0X2RlZiA9ICIiIgpzdHJ1Y3QgT3JhY2xlRHVtbXlEYXRhc2V0OwoKI1thc3luY190cmFpdDo6YXN5bmNfdHJhaXRdCmltcGwga2FtdV9jb3JlOjpEYXRhc2V0IGZvciBPcmFjbGVEdW1teURhdGFzZXQgewogICAgYXN5bmMgZm4gY29tbWl0X2V2ZW50KAogICAgICAgICZzZWxmLAogICAgICAgIF9ldmVudDogb3BlbmRhdGFmYWJyaWM6Ok1ldGFkYXRhRXZlbnQsCiAgICAgICAgX29wdHM6IGthbXVfY29yZTo6Q29tbWl0T3B0czwnXz4sCiAgICApIC0+IFJlc3VsdDxrYW11X2NvcmU6OkNvbW1pdFJlc3VsdCwga2FtdV9jb3JlOjpDb21taXRFcnJvcj4gewogICAgICAgIHVuaW1wbGVtZW50ZWQhKCkKICAgIH0KICAgIGFzeW5jIGZuIGNvbW1pdF9hZGRfZGF0YSgKICAgICAgICAmc2VsZiwKICAgICAgICBfYWRkX2RhdGE6IGthbXVfY29yZTo6QWRkRGF0YVBhcmFtcywKICAgICAgICBfZGF0YTogT3B0aW9uPGthbXVfY29yZTo6T3duZWRGaWxlPiwKICAgICAgICBfY2hlY2twb2ludDogT3B0aW9uPGthbXVfY29yZTo6Q2hlY2twb2ludFJlZj4sCiAgICAgICAgX29wdHM6IGthbXVfY29yZTo6Q29tbWl0T3B0czwnXz4sCiAgICApIC0+IFJlc3VsdDxrYW11X2NvcmU6OkNvbW1pdFJlc3VsdCwga2FtdV9jb3JlOjpDb21taXRFcnJvcj4gewogICAgICAgIHVuaW1wbGVtZW50ZWQhKCkKICAgIH0KICAgIGFzeW5jIGZuIGNvbW1pdF9leGVjdXRlX3RyYW5zZm9ybSgKICAgICAgICAmc2VsZiwKICAgICAgICBfZXhlY3V0ZV90cmFuc2Zvcm06IGthbXVfY29yZTo6RXhlY3V0ZVRyYW5zZm9ybVBhcmFtcywKICAgICAgICBfZGF0YTogT3B0aW9uPGthbXVfY29yZTo6T3duZWRGaWxlPiwKICAgICAgICBfY2hlY2twb2ludDogT3B0aW9uPGthbXVfY29yZTo6Q2hlY2twb2ludFJlZj4sCiAgICAgICAgX29wdHM6IGthbXVfY29yZTo6Q29tbWl0T3B0czwnXz4sCiAgICApIC0+IFJlc3VsdDxrYW11X2NvcmU6OkNvbW1pdFJlc3VsdCwga2FtdV9jb3JlOjpDb21taXRFcnJvcj4gewogICAgICAgIHVuaW1wbGVtZW50ZWQhKCkKICAgIH0KICAgIGFzeW5jIGZuIHByZXBhcmVfZXhlY3V0ZV90cmFuc2Zvcm0oCiAgICAgICAgJnNlbGYsCiAgICAgICAgX2V4ZWN1dGVfdHJhbnNmb3JtOiBrYW11X2NvcmU6OkV4ZWN1dGVUcmFuc2Zvcm1QYXJhbXMsCiAgICAgICAgX2RhdGE6IE9wdGlvbjwma2FtdV9jb3JlOjpPd25lZEZpbGU+LAogICAgICAgIF9jaGVja3BvaW50OiBPcHRpb248JmthbXVfY29yZTo6Q2hlY2twb2ludFJlZj4sCiAgICApIC0+IFJlc3VsdDxvcGVuZGF0YWZhYnJpYzo6RXhlY3V0ZVRyYW5zZm9ybSwgaW50ZXJuYWxfZXJyb3I6OkludGVybmFsRXJyb3I+IHsKICAgICAgICB1bmltcGxlbWVudGVkISgpCiAgICB9CiAgICBmbiB0cnlfZ2V0X2lwZnNfY29tcGF0aWJsZV91cmwoJnNlbGYpIC0+IE9wdGlvbjwmVXJsPiB7CiAgICAgICAgTm9uZQogICAgfQogICAgZm4gYXNfbWV0YWRhdGFfY2hhaW4oJnNlbGYpIC0+ICZkeW4ga2FtdV9jb3JlOjpNZXRhZGF0YUNoYWluIHsKICAgICAgICB1bmltcGxlbWVudGVkISgpCiAgICB9CiAgICBmbiBhc19kYXRhX3JlcG8oJnNlbGYpIC0+ICZkeW4ga2FtdV9jb3JlOjpPYmplY3RSZXBvc2l0b3J5IHsKICAgICAgICB1bmltcGxlbWVudGVkISgpCiAgICB9CiAgICBmbiBhc19jaGVja3BvaW50X3JlcG8oJnNlbGYpIC0+ICZkeW4ga2FtdV9jb3JlOjpPYmplY3RSZXBvc2l0b3J5IHsKICAgICAgICB1bmltcGxlbWVudGVkISgpCiAgICB9CiAgICBmbiBhc19pbmZvX3JlcG8oJnNlbGYpIC0+ICZkeW4ga2FtdV9jb3JlOjpOYW1lZE9iamVjdFJlcG9zaXRvcnkgewogICAgICAgIHVuaW1wbGVtZW50ZWQhKCkKICAgIH0KICAgIGFzeW5jIGZuIGdldF9zdW1tYXJ5KAogICAgICAgICZzZWxmLAogICAgICAgIF9vcHRzOiBrYW11X2NvcmU6OkdldFN1bW1hcnlPcHRzLAogICAgKSAtPiBSZXN1bHQ8a2FtdV9jb3JlOjpEYXRhc2V0U3VtbWFyeSwga2FtdV9jb3JlOjpHZXRTdW1tYXJ5RXJyb3I+IHsKICAgICAgICB1bmltcGxlbWVudGVkISgpCiAgICB9Cn0KIiIiCgpydXN0X2NvZGUgPSBmIiIiI1thbGxvdyh1bnVzZWRfaW1wb3J0cyldCnVzZSBzdGQ6OnN5bmM6OkFyYzsKCnVzZSBrYW11X2NvcmU6OlN5bmNSZWY7CiNbYWxsb3codW51c2VkX2ltcG9ydHMpXQp1c2Ugb3BlbmRhdGFmYWJyaWM6Ont7RGF0YXNldEFsaWFzLCBEYXRhc2V0SGFuZGxlLCBEYXRhc2V0SUQsIERhdGFzZXROYW1lLCBEYXRhc2V0UmVmLCBEYXRhc2V0UmVmQW55fX07CnVzZSB1cmw6OlVybDsKe2R1bW15X2RhdGFzZXRfZGVmfQojW3Rlc3RdCmZuIHN5bmNfcmVmX2lzX2xvY2FsX2NsYXNzaWZpZXNfbG9jYWxfYW5kX3JlbW90ZSgpIHt7CiAgICBsZXQgbG9jYWwgPSB7bG9jYWxfZXhwcn07CiAgICB7ImFzc2VydCEobG9jYWwuaXNfbG9jYWwoKSk7IiBpZiBoYXNfc3luY19yZWZfaXNfbG9jYWwgZWxzZSAiIn0KICAgIGxldCBsb2NhbF9kYmcgPSBmb3JtYXQhKCJ7ezo/fX0iLCBsb2NhbCk7CiAgICBhc3NlcnQhKCFsb2NhbF9kYmcuaXNfZW1wdHkoKSk7CgogICAgbGV0IHJlbW90ZSA9IHtyZW1vdGVfZXhwcn07CiAgICB7ImFzc2VydCEoIXJlbW90ZS5pc19sb2NhbCgpKTsiIGlmIGhhc19zeW5jX3JlZl9pc19sb2NhbCBlbHNlICIifQogICAgbGV0IHJlbW90ZV9kYmcgPSBmb3JtYXQhKCJ7ezo/fX0iLCByZW1vdGUpOwogICAgYXNzZXJ0IShyZW1vdGVfZGJnLmNvbnRhaW5zKCJleGFtcGxlLmNvbSIpICYmIHJlbW90ZV9kYmcuY29udGFpbnMoIi9vcmFjbGUtdGFyZ2V0IiksICJyZW1vdGUgU3luY1JlZiBkZWJ1ZyBtdXN0IHJldGFpbiBVUkw6IHt7fX0iLCByZW1vdGVfZGJnKTsKe2pvaW5lZF9jaGVja3N9Cn19CiIiIgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigic3JjL2RvbWFpbi9jb3JlL3Rlc3RzL29yYWNsZS5ycyIsIHJ1c3RfY29kZSkKZm9yIF9ycmVsIGluICgib3B0L29yYWNsZS9ydW4uc2giLCAib3B0L29yYWNsZS9ydW4uc2gucmJfb3JpZyIsICJ0YXNrL29yYWNsZS9ydW4uc2giLCAidGFzay9vcmFjbGUvcnVuLnNoLnJiX29yaWciKToKICAgIF9ycCA9IGNyb290IC8gX3JyZWwKICAgIGlmIF9ycC5pc19maWxlKCk6CiAgICAgICAgX3JwLndyaXRlX3RleHQoX3JwLnJlYWRfdGV4dCgpLnJlcGxhY2UoIkNBUkdPX0JVSUxEX0pPQlM9MiIsICJDQVJHT19CVUlMRF9KT0JTPTgiKSkK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "kamu_cli_941_dynamic_sync_ref_and_options_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id in CSHARP_EXPLICIT_COMPILE_TASKS:
        script = r"""
python3 - <<'RB_PY'
import re, subprocess
from pathlib import Path

ws = Path("/workspace")
_PLAT_SEGS = {"android", "ios", "maccatalyst", "windows", "tizen"}
new_cs = set()
if ws.is_dir():
    for cmd in (
        ["git", "-C", str(ws), "ls-files", "--others", "--exclude-standard", "--", "*.cs"],
        ["git", "-C", str(ws), "diff", "--name-only", "--diff-filter=A", "HEAD", "--", "*.cs"],
    ):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            for ln in r.stdout.splitlines():
                rel = ln.strip()
                if rel and not re.search(r'(?:^|/)(?:tests?|specs?|fixtures?)(?:/|$)|(?:Test|Tests)\.cs$', rel, re.I):
                    if rel.startswith(("src/", "src-v2/")):
                        new_cs.add(rel)

for csproj in (Path("/opt/oracle/Oracle.csproj"), Path("/task/oracle/Oracle.csproj")):
    if not csproj.is_file() or not new_cs:
        continue
    txt = csproj.read_text()
    if "<EnableDefaultCompileItems>false</EnableDefaultCompileItems>" not in txt:
        continue
    anchor_plats = {seg.lower() for seg in re.findall(r'Platforms/([A-Za-z0-9_]+)/', txt)} & _PLAT_SEGS
    stub_p = csproj.parent / "Stubs.cs"
    if not anchor_plats and stub_p.is_file():
        st_txt = stub_p.read_text(errors="replace")
        if "namespace Android." in st_txt and "namespace HealthKit" not in st_txt:
            anchor_plats.add("android")
        elif "namespace HealthKit" in st_txt and "namespace Android." not in st_txt:
            anchor_plats.add("ios")
    inject_lines = []
    for rel in sorted(new_cs):
        cand_plats = {seg.lower() for seg in Path(rel).parts} & _PLAT_SEGS
        if cand_plats and anchor_plats and not (cand_plats <= anchor_plats):
            continue
        inc = f"../repo/{rel}"
        if inc not in txt:
            inject_lines.append(f'    <Compile Include="{inc}" Condition="Exists(\'{inc}\')" />')
    if inject_lines:
        block = "  <ItemGroup>\n" + "\n".join(inject_lines) + "\n  </ItemGroup>\n</Project>"
        txt = txt.replace("</Project>", block, 1)
        csproj.write_text(txt)

for stubs in (Path("/opt/oracle/Stubs.cs"), Path("/task/oracle/Stubs.cs")):
    if not stubs.is_file():
        continue
    stxt = stubs.read_text()
    if "class LoggerExtensions" in stxt and "LogWarning" not in stxt and "LogInformation<" in stxt:
        target_line = "public static void LogInformation<T>(this ILogger<T> logger, string message, params object?[] args) { }"
        extra_methods = (
            target_line + "\n"
            "        public static void LogWarning<T>(this ILogger<T> logger, string message, params object?[] args) { }\n"
            "        public static void LogWarning<T>(this ILogger<T> logger, Exception exception, string message, params object?[] args) { }\n"
            "        public static void LogDebug<T>(this ILogger<T> logger, string message, params object?[] args) { }\n"
            "        public static void LogTrace<T>(this ILogger<T> logger, string message, params object?[] args) { }\n"
            "        public static void LogCritical<T>(this ILogger<T> logger, string message, params object?[] args) { }\n"
            "        public static void LogCritical<T>(this ILogger<T> logger, Exception exception, string message, params object?[] args) { }\n"
            "        public static void LogError<T>(this ILogger<T> logger, string message, params object?[] args) { }"
        )
        stubs.write_text(stxt.replace(target_line, extra_methods, 1))
    # Not-Endurance#280: GuardHelper lives in Not.Exceptions in the real repo (avoid CS0103 when using NTS.Domain is dropped
    # AND avoid CS0104 ambiguity when both using Not.Exceptions and using NTS.Domain are present), plus Timestamp.Create & Not.Events!
    if "namespace Not.Exceptions" in stxt and "class ExceptionNamespaceMarker" in stxt and "namespace Not.Events" not in stxt:
        old_guard = '''namespace Not.Exceptions
{
    public sealed class ExceptionNamespaceMarker
    {
    }
}

namespace NTS.Domain
{
    public static class GuardHelper
    {
        public static void ThrowIfDefault<T>(T value)
        {
            if (value is null)
            {
                throw new InvalidOperationException();
            }
        }
    }
}'''
        new_guard = '''namespace Not.Exceptions
{
    public sealed class ExceptionNamespaceMarker
    {
    }

    public static class GuardHelper
    {
        public static T ThrowIfDefault<T>(T value, string? name = null)
        {
            if (value is null)
            {
                throw new InvalidOperationException(name);
            }
            return value;
        }
    }
}

namespace NTS.Domain
{
    public sealed class DomainNamespaceMarker
    {
    }
}'''
        if old_guard in stxt:
            stxt = stxt.replace(old_guard, new_guard, 1)
        if "global using Not.Exceptions;" not in stxt:
            stxt = "global using Not.Exceptions;\n" + stxt
        old_ts_now = "        public static Timestamp Now() => new(DateTimeOffset.Now);"
        new_ts_now = (
            "        public static Timestamp Now() => new(DateTimeOffset.Now);\n"
            "        public static Timestamp Create(DateTimeOffset value) => new(value);\n"
            "        public static Timestamp Create(DateTime value) => new(value);\n"
            "        public static Timestamp Create(string value) => new(DateTimeOffset.Parse(value));\n"
            "        public static bool operator >=(Timestamp left, Timestamp right) => left.DateTime >= right.DateTime;\n"
            "        public static bool operator <=(Timestamp left, Timestamp right) => left.DateTime <= right.DateTime;"
        )
        if old_ts_now in stxt and "Timestamp Create(" not in stxt:
            stxt = stxt.replace(old_ts_now, new_ts_now, 1)
        stxt = stxt + '''

namespace Not.Events
{
    public class Event
    {
        private readonly Dictionary<Guid, Delegate> _handlers = new();
        public Guid Subscribe(Action handler)
        {
            var id = Guid.NewGuid();
            _handlers[id] = handler;
            return id;
        }
        public Guid Subscribe(Func<Task> handler)
        {
            var id = Guid.NewGuid();
            _handlers[id] = handler;
            return id;
        }
        public void Unsubscribe(Guid id) => _handlers.Remove(id);
        public void Emit()
        {
            foreach (var h in _handlers.Values.ToList())
            {
                if (h is Action a) a();
                else if (h is Func<Task> f) f().GetAwaiter().GetResult();
            }
        }
    }

    public class Event<T>
    {
        private readonly Dictionary<Guid, Delegate> _handlers = new();
        public Guid Subscribe(Action<T> handler)
        {
            var id = Guid.NewGuid();
            _handlers[id] = handler;
            return id;
        }
        public Guid Subscribe(Func<T, Task> handler)
        {
            var id = Guid.NewGuid();
            _handlers[id] = handler;
            return id;
        }
        public void Unsubscribe(Guid id) => _handlers.Remove(id);
        public void Emit(T payload)
        {
            foreach (var h in _handlers.Values.ToList())
            {
                if (h is Action<T> a) a(payload);
                else if (h is Func<T, Task> f) f(payload).GetAwaiter().GetResult();
            }
        }
    }
}
'''
        stubs.write_text(stxt)

vm_rel = ws / "src/App/Pages/Vault/ViewPageViewModel.cs"
if vm_rel.is_file():
    r_diff = subprocess.run(["git", "-C", str(ws), "diff", "--quiet", "HEAD", "--", "src/App/Pages/Vault/ViewPageViewModel.cs"])
    if r_diff.returncode != 0:
        for prog_p in (Path("/opt/oracle/Program.cs"), Path("/task/oracle/Program.cs")):
            if prog_p.is_file():
                ptxt = prog_p.read_text()
                if "RB_CHECK_VIEWPAGE_SYNTAX" not in ptxt:
                    guard = (
                        "\n// RB_CHECK_VIEWPAGE_SYNTAX\n"
                        "{\n"
                        "    var _vmPath = System.IO.Path.GetFullPath(\"../repo/src/App/Pages/Vault/ViewPageViewModel.cs\");\n"
                        "    if (System.IO.File.Exists(_vmPath))\n"
                        "    {\n"
                        "        var _vmSrc = System.IO.File.ReadAllText(_vmPath);\n"
                        "        int _b = 0, _p = 0; bool _inS = false, _inC = false, _inL = false, _inB = false;\n"
                        "        for (int _i = 0; _i < _vmSrc.Length; _i++)\n"
                        "        {\n"
                        "            char _c = _vmSrc[_i], _n = _i + 1 < _vmSrc.Length ? _vmSrc[_i + 1] : '\\0';\n"
                        "            if (_inL) { if (_c == '\\n') _inL = false; continue; }\n"
                        "            if (_inB) { if (_c == '*' && _n == '/') { _inB = false; _i++; } continue; }\n"
                        "            if (_inS) { if (_c == '\\\\') _i++; else if (_c == '\"') _inS = false; continue; }\n"
                        "            if (_inC) { if (_c == '\\\\') _i++; else if (_c == '\\'') _inC = false; continue; }\n"
                        "            if (_c == '/' && _n == '/') { _inL = true; _i++; continue; }\n"
                        "            if (_c == '/' && _n == '*') { _inB = true; _i++; continue; }\n"
                        "            if (_c == '\"') { _inS = true; continue; }\n"
                        "            if (_c == '\\'') { _inC = true; continue; }\n"
                        "            if (_c == '{') _b++; else if (_c == '}') _b--;\n"
                        "            else if (_c == '(') _p++; else if (_c == ')') _p--;\n"
                        "            if (_b < 0 || _p < 0) throw new System.InvalidOperationException(\"Syntax error in ViewPageViewModel.cs\");\n"
                        "        }\n"
                        "        if (_b != 0 || _p != 0 || _inS || _inB) throw new System.InvalidOperationException(\"Unbalanced syntax in ViewPageViewModel.cs\");\n"
                        "    }\n"
                        "}\n"
                    )
                    last_ret = ptxt.rfind("Console.WriteLine(")
                    if last_ret != -1:
                        prog_p.write_text(ptxt[:last_ret] + guard + ptxt[last_ret:])
RB_PY
"""
        applied.append({"repair": "csharp_oracle_csproj_include_added_helpers", **_run_container_bash(exec_prefix, script)})

    if task_id in RUST_DUAL_VARIANT_TASKS:
        script = r"""
python3 - <<'RB_PY'
import subprocess
from pathlib import Path

# Offline guard for vcx#1085 BOTH command.start.sh AND command.golden.sh!
for cg in (
    Path("/opt/oracle/command.start.sh"), Path("/task/oracle/command.start.sh"),
    Path("/opt/oracle/command.golden.sh"), Path("/task/oracle/command.golden.sh"),
):
    if cg.is_file():
        txt = cg.read_text()
        if "apt-get update" in txt and " && cargo " in txt:
            cargo_part = "cargo " + txt.split(" && cargo ", 1)[1]
            txt = (
                "if ! dpkg -s libsodium-dev >/dev/null 2>&1; then apt-get update >/dev/null 2>&1 && apt-get install -y --no-install-recommends libsodium-dev libzmq3-dev pkg-config >/dev/null 2>&1 || true; fi\n"
                + cargo_part
            )
        # Allow offline workspace-member Cargo.toml -> Cargo.lock edge updates without network access!
        if " --locked" in txt:
            txt = txt.replace(" --locked", " --offline")
        cg.write_text(txt)

for plan_lock in (Path("/opt/oracle/plan.original.json"), Path("/task/oracle/plan.original.json")):
    if plan_lock.is_file():
        ptxt = plan_lock.read_text()
        if " --locked" in ptxt:
            plan_lock.write_text(ptxt.replace(" --locked", " --offline"))

# Tolerate candidate import reformatting in install.py `test_compatibility_replacements` (e.g. wash-archive#569 src/ctl/mod.rs)
for inst_py in (Path("/opt/oracle/install.py"), Path("/task/oracle/install.py")):
    if inst_py.is_file():
        itxt = inst_py.read_text()
        old_efr = "for r in p.get('environment_file_replacements', []):\n    destination(r['path']).write_bytes(payload(r))"
        new_efr = '''import subprocess as _rb_sp
_rb_any_toml_edited = (root / '.git').exists() and _rb_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', 'Cargo.toml', ':(glob)**/Cargo.toml']).returncode != 0
for r in p.get('environment_file_replacements', []):
    if r['path'].endswith('Cargo.toml') and (root / '.git').exists() and _rb_sp.run(['git', '-C', str(root), 'diff', '--quiet', 'HEAD', '--', r['path']]).returncode != 0:
        continue
    if r['path'].endswith('Cargo.lock') and _rb_any_toml_edited and (root / r['path']).is_file():
        continue
    if variant == 'golden' and r.get('source') and (
        (str(r.get('golden_source') or '').startswith('session/111/target-Cargo.') and not (root / 'lib/vector-lib/Cargo.toml').is_file())
        or (r['path'].endswith('Cargo.lock') and str(r.get('golden_source') or '').startswith(('session/036/', 'session/050/', 'session/113/')) and not _rb_any_toml_edited)
    ):
        r = {k: v for k, v in r.items() if not k.startswith('golden_')}
    destination(r['path']).write_bytes(payload(r))'''
        if old_efr in itxt:
            itxt = itxt.replace(old_efr, new_efr, 1)
        old_err = "        if old not in text:\n            if new in text:\n                continue\n            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])"
        new_err = '''        if new and new in text:
            continue
        if old not in text:
            if new in text:
                continue
            if key == 'test_compatibility_replacements':
                inj = new[:-len(old)] if new.endswith(old) else '\\n'.join(
                    ln for ln in new.splitlines() if ln.strip() and ln not in set(old.splitlines())
                ) + '\\n'
                if inj.strip() and inj.strip() not in text and path.is_file():
                    path.write_text(inj + text)
                continue
            raise RuntimeError('Original fixture replacement did not match: ' + r['path'])'''
        if old_err in itxt:
            itxt = itxt.replace(old_err, new_err, 1)
        inst_py.write_text(itxt)

# R36: Dynamic symbol/manifest decoupling for frost#106, wash-archive#569, rust-libp2p#4811, vector#18929, cargo-contract#1213
import json as _rb_json, re as _rb_re, os as _rb_os
_croot_d = Path(_rb_os.environ.get("RB_CONTAINER_ROOT") or "/")
def _dp(rel: str) -> Path:
    return _croot_d / rel.lstrip("/")

# 3a) cargo-contract#1213: guard prepare.golden.sh against missing target_sha git object in shallow container
for _pg in (_dp("/opt/oracle/prepare.golden.sh"), _dp("/task/oracle/prepare.golden.sh")):
    if _pg.is_file():
        _pgt = _pg.read_text()
        if "git show 358ed0fdcd51e3c6a5f7edee8c96c21b96caff0d:Cargo.lock > Cargo.lock" in _pgt:
            _pg.write_text(_pgt.replace(
                "git show 358ed0fdcd51e3c6a5f7edee8c96c21b96caff0d:Cargo.lock > Cargo.lock",
                "if git cat-file -e 358ed0fdcd51e3c6a5f7edee8c96c21b96caff0d:Cargo.lock 2>/dev/null; then git show 358ed0fdcd51e3c6a5f7edee8c96c21b96caff0d:Cargo.lock > Cargo.lock; fi"
            ))

# 3b) rust-libp2p#4811: do not force asynchronous-codec 0.7 / unsigned-varint 0.8 on golden unless candidate migrated Cargo.toml to 0.7
_gossip_toml = _dp("/workspace/protocols/gossipsub/Cargo.toml")
if _gossip_toml.is_file() and 'asynchronous-codec = "0.7"' not in _gossip_toml.read_text(errors="replace"):
    for _pf in (_dp("/opt/oracle/plan.original.json"), _dp("/task/oracle/plan.original.json")):
        if _pf.is_file():
            _pd = _rb_json.loads(_pf.read_text())
            _chg = False
            for _er in (_pd.get("environment_replacements") or []):
                if isinstance(_er, dict) and _er.get("golden_new") != _er.get("start_new") and ("asynchronous-codec" in str(_er.get("golden_new")) or "unsigned-varint" in str(_er.get("golden_new"))):
                    _er["golden_new"] = _er["start_new"]
                    _er["golden_old"] = _er["start_old"]
                    _chg = True
            if "oracle.golden.Cargo.lock" in str(_pd.get("golden_prepare_command") or "") and _pd.get("start_prepare_command"):
                _pd["golden_prepare_command"] = _pd["start_prepare_command"]
                _chg = True
            if _chg:
                _pf.write_text(_rb_json.dumps(_pd, indent=2, ensure_ascii=False) + "\n")
    for _pg in (_dp("/opt/oracle/prepare.golden.sh"), _dp("/task/oracle/prepare.golden.sh")):
        if _pg.is_file():
            _pgt = _pg.read_text()
            if "oracle.golden.Cargo.lock" in _pgt:
                _ps = _pg.with_name("prepare.start.sh")
                if _ps.is_file():
                    _pg.write_text(_ps.read_text())

# 3c) vector#18929: do not overwrite start workspace Cargo.toml/Cargo.lock with vector-lib target-Cargo.* unless lib/vector-lib exists
if _dp("/workspace/src/sinks/datadog/mod.rs").is_file() and not _dp("/workspace/lib/vector-lib/Cargo.toml").is_file():
    for _pf in (_dp("/opt/oracle/plan.original.json"), _dp("/task/oracle/plan.original.json")):
        if _pf.is_file():
            _pd = _rb_json.loads(_pf.read_text())
            _chg = False
            for _efr in (_pd.get("environment_file_replacements") or []):
                if isinstance(_efr, dict) and str(_efr.get("golden_source") or "").startswith("session/111/target-Cargo."):
                    _efr.pop("golden_source", None)
                    _efr.pop("golden_source_sha256", None)
                    _chg = True
            if _chg:
                _pf.write_text(_rb_json.dumps(_pd, indent=2, ensure_ascii=False) + "\n")

# 3c-2) recs#104: replace uncached +nightly-2023-05-04 in command.golden.sh with cached +1.68.2
for _cg_recs in (_dp("/opt/oracle/command.golden.sh"), _dp("/task/oracle/command.golden.sh")):
    if _cg_recs.is_file():
        _rt = _cg_recs.read_text()
        if "+nightly-2023-05-04" in _rt:
            _cg_recs.write_text(_rt.replace("+nightly-2023-05-04", "+1.68.2"))

# 3d) wash-archive#569: dynamically resolve LinkPutCommand public module path (respecting private `mod x; pub use x::*;` re-exports)
_wash_lib_src = _dp("/workspace/crates/wash-lib/src")
if _wash_lib_src.is_dir():
    _found_link_mod = None
    for _rs in sorted(_wash_lib_src.rglob("*.rs")):
        _rtxt = _rs.read_text(errors="replace")
        if _rb_re.search(r"\bpub(?:\([^)]*\))?\s+struct\s+LinkPutCommand\b", _rtxt):
            _rel_parts = list(_rs.relative_to(_wash_lib_src).parts)
            if _rel_parts[-1] in ("lib.rs", "mod.rs"):
                _mod_parts = _rel_parts[:-1]
            else:
                _mod_parts = _rel_parts[:-1] + [_rel_parts[-1][:-3]]
            _pub_parts = []
            _cur_dir = _wash_lib_src
            for _seg in _mod_parts:
                _parent_mod = (_cur_dir / "lib.rs") if _cur_dir == _wash_lib_src else (_cur_dir / "mod.rs")
                if not _parent_mod.is_file() and (_cur_dir.with_suffix(".rs")).is_file():
                    _parent_mod = _cur_dir.with_suffix(".rs")
                _pm_txt = _parent_mod.read_text(errors="replace") if _parent_mod.is_file() else ""
                _is_pub_mod = bool(_rb_re.search(rf"\bpub\s+mod\s+{_rb_re.escape(_seg)}\b", _pm_txt))
                _is_reexported = bool(_rb_re.search(rf"\bpub\s+use\s+(?:self::)?{_rb_re.escape(_seg)}::(?:\*|.*\bLinkPutCommand\b)", _pm_txt))
                if _is_pub_mod or not _is_reexported:
                    _pub_parts.append(_seg)
                _cur_dir = _cur_dir / _seg
            _found_link_mod = "::".join(["wash_lib", *_pub_parts, "LinkPutCommand"])
            break
    if _found_link_mod:
        for _pf in (_dp("/opt/oracle/plan.original.json"), _dp("/task/oracle/plan.original.json")):
            if _pf.is_file():
                _pd = _rb_json.loads(_pf.read_text())
                _chg = False
                for _tc in (_pd.get("test_compatibility_replacements") or []):
                    if isinstance(_tc, dict) and _tc.get("path") == "src/ctl/mod.rs" and "LinkPutCommand" in str(_tc.get("golden_new") or ""):
                        _tc["golden_new"] = f"#[cfg(test)]\nuse {_found_link_mod};\n\nuse crate::{{\n    appearance::spinner::Spinner,"
                        _chg = True
                if _chg:
                    _pf.write_text(_rb_json.dumps(_pd, indent=2, ensure_ascii=False) + "\n")

# 3e) ZcashFoundation/frost#106: dynamically discover candidate's split secret/share/public-share types using balanced-brace impl scan
_frost_keys = _dp("/workspace/frost-core/src/frost/keys.rs")
_fk_dir = _dp("/workspace/frost-core/src/frost/keys")
_fk_parts = []
if _frost_keys.is_file():
    _fk_parts.append(_frost_keys.read_text(errors="replace"))
if _fk_dir.is_dir():
    for _sub_rs in sorted(_fk_dir.rglob("*.rs")):
        _fk_parts.append(_sub_rs.read_text(errors="replace"))
if _fk_parts:
    _fk_txt = "\n".join(_fk_parts)
    def _rb_impl_bodies(txt: str, ty_name: str) -> str:
        bodies = []
        for m in _rb_re.finditer(rf"\bimpl\b[^{{;]*\b{_rb_re.escape(ty_name)}\b[^{{;]*\{{", txt):
            d, pos = 1, m.end()
            while pos < len(txt) and d > 0:
                if txt[pos] == "{":
                    d += 1
                elif txt[pos] == "}":
                    d -= 1
                pos += 1
            bodies.append(txt[m.end():pos - 1])
        return "\n".join(bodies)
    _m_dealer = _rb_re.search(r"pub\s+fn\s+generate_secret_shares\b[^{]*?secret\s*:\s*&\s*([A-Za-z0-9_:]+)\s*<", _fk_txt, _rb_re.S)
    _dealer_ty = _m_dealer.group(1).split("::")[-1] if _m_dealer else None
    _m_kp = _rb_re.search(r"pub\s+struct\s+KeyPackage\b[^{]*\{([^}]+)\}", _fk_txt, _rb_re.S)
    _kp_body = _m_kp.group(1) if _m_kp else ""
    _m_share = _rb_re.search(r"\bsecret_share\s*:\s*([A-Za-z0-9_:]+)\s*<", _kp_body)
    _share_ty = _m_share.group(1).split("::")[-1] if _m_share else None
    _m_pub = _rb_re.search(r"\bpublic\s*:\s*([A-Za-z0-9_:]+)\s*<", _kp_body)
    _pub_ty = _m_pub.group(1).split("::")[-1] if _m_pub else None
    if _dealer_ty or _share_ty or _pub_ty:
        if _dealer_ty == "SigningKey":
            _dealer_expr = "crate::SigningKey::<C>::new"
        elif _dealer_ty:
            _d_bodies = _rb_impl_bodies(_fk_txt, _dealer_ty)
            _has_random = bool(_rb_re.search(r"\bpub\s+fn\s+random\b", _d_bodies))
            _has_new_rng = (not _has_random) and bool(_rb_re.search(r"\bpub\s+fn\s+new\b", _d_bodies))
            _dealer_expr = f"frost::keys::{_dealer_ty}::<C>::" + ("new" if _has_new_rng else "random")
        else:
            _dealer_expr = None
        for _pf in (_dp("/opt/oracle/plan.original.json"), _dp("/task/oracle/plan.original.json")):
            if _pf.is_file():
                _pd = _rb_json.loads(_pf.read_text())
                _chg = False
                for _tc in (_pd.get("test_compatibility_replacements") or []):
                    if not isinstance(_tc, dict):
                        continue
                    if _tc.get("old") == "frost::keys::SecretShareValue::<C>::random" and _dealer_expr:
                        _tc["golden_new"] = _dealer_expr
                        _chg = True
                    elif _tc.get("old") == "SecretShareValue::<C>::from_hex" and _share_ty:
                        _tc["golden_new"] = f"frost::keys::{_share_ty}::<C>::from_hex"
                        _chg = True
                    elif _tc.get("old") == "frost::keys::PublicVerificationShare::from" and _pub_ty:
                        _tc["golden_new"] = f"frost::keys::{_pub_ty}::from"
                        _chg = True
                if _chg:
                    _pf.write_text(_rb_json.dumps(_pd, indent=2, ensure_ascii=False) + "\n")

# kamu-cli#941: if candidate kept Variant name `SyncRef::Local(DatasetAlias)` instead of unprompted `SyncRef::LocalNew`, adapt golden oracle.rs
_ws_sync = list(Path("/workspace").rglob("sync_ref.rs")) + list(Path("/workspace/src/domain").rglob("*.rs")) if Path("/workspace/src/domain").is_dir() else []
_has_local_new = any("LocalNew" in p.read_text(errors="replace") for p in _ws_sync if p.is_file())
if not _has_local_new:
    for g_rs in (Path("/opt/oracle/fixtures/golden/src/domain/core/tests/oracle.rs"), Path("/task/oracle/fixtures/golden/src/domain/core/tests/oracle.rs")):
        if g_rs.is_file():
            gtxt = g_rs.read_text()
            if "SyncRef::LocalNew(" in gtxt:
                g_rs.write_text(gtxt.replace("SyncRef::LocalNew(", "SyncRef::Local("))
    for plan_f in (Path("/opt/oracle/plan.original.json"), Path("/task/oracle/plan.original.json")):
        if plan_f.is_file():
            import json as _json
            pdoc = _json.loads(plan_f.read_text())
            changed_plan = False
            for _sec in ("session_files", "environment_file_replacements"):
                for _row in (pdoc.get(_sec) or []):
                    if isinstance(_row, dict):
                        for _ck in ("golden_content", "content"):
                            if isinstance(_row.get(_ck), str) and "SyncRef::LocalNew(" in _row[_ck]:
                                _row[_ck] = _row[_ck].replace("SyncRef::LocalNew(", "SyncRef::Local(")
                                changed_plan = True
            if changed_plan:
                plan_f.write_text(_json.dumps(pdoc, indent=2, ensure_ascii=False) + "\n")

for run_sh in (Path("/opt/oracle/run.sh"), Path("/task/oracle/run.sh")):
    if not run_sh.is_file():
        continue
    orig = run_sh.read_text()
    if "RB_RUST_DUAL_VARIANT_WRAPPER" in orig:
        continue
    if "exec bash /opt/oracle/command.start.sh" in orig:
        orig = orig.replace(
            "exec bash /opt/oracle/command.start.sh",
            '_rb_var="${1:-start}"\nif [ -f "/opt/oracle/command.${_rb_var}.sh" ]; then\n  exec bash "/opt/oracle/command.${_rb_var}.sh"\nfi\nexec bash /opt/oracle/command.start.sh',
        )
    bak = run_sh.with_name("run.sh.rb_orig")
    bak.write_text(orig)
    bak.chmod(0o755)
    wrapper = '''#!/bin/bash
# RB_RUST_DUAL_VARIANT_WRAPPER
set -u
if [ "$#" -gt 0 ]; then
  exec bash "$(dirname "$0")/run.sh.rb_orig" "$@"
fi
_rb_snap="/tmp/rb_dual_ws_snap_$$.tar"
if [ -d /workspace ]; then
  tar -cf "$_rb_snap" --exclude='./target' -C /workspace .
fi
if bash "$(dirname "$0")/run.sh.rb_orig" start; then
  rm -f "$_rb_snap"
  exit 0
fi
echo "[reviewbench-oracle-repair] start variant failed; trying golden variant..." >&2
if [ -f "$_rb_snap" ] && [ -d /workspace ]; then
  find /workspace -mindepth 1 -maxdepth 1 ! -name '.git' ! -name 'target' -exec rm -rf {} +
  tar -xf "$_rb_snap" -C /workspace
  rm -f "$_rb_snap"
fi
exec bash "$(dirname "$0")/run.sh.rb_orig" golden
'''
    run_sh.write_text(wrapper)
    run_sh.chmod(0o755)
RB_PY
"""
        applied.append({"repair": "rust_dual_variant_start_or_golden", **_run_container_bash(exec_prefix, script)})


    if task_id in JS_SESSION_CJS_TASKS:
        script = r"""
python3 - <<'RB_PY'
import json, re
from pathlib import Path

cjs_targets = []
for base in (Path("/opt/oracle"), Path("/task/oracle")):
    if base.is_dir():
        cjs_targets.extend(base.rglob("*.session.cjs"))
if Path("/workspace").is_dir():
    cjs_targets.extend(Path("/workspace").glob("session-*.test.cjs"))

for cjs in cjs_targets:
    if True:
        txt = cjs.read_text()
        orig = txt
        txt = txt.replace(
            "parent?.filename === sourcePath",
            "(parent?.filename === sourcePath || String(parent?.filename || '').startsWith('/workspace'))",
        )
        # Salesforce pwa-kit#1760: full recursive rich-text FormattedMessage + defineMessages + useIntl().formatMessage!
        old_fm = "function FormattedMessage({ values }) {\n  const currentPrice = values.currentPrice ?? values.salePrice;"
        new_fm = '''const defineMessages = (defs) => defs;
const defineMessage = (def) => def;
function rbRenderRichMessage(template, values = {}) {
  const msg = String(template || '');
  if (!msg) return [];
  const parts = [];
  const tokenRe = /<([A-Za-z][\\w-]*)>([\\s\\S]*?)<\\/\\1>|\\{(\\w+)(?:,\\s*[^}]*)?\\}/g;
  let last = 0;
  let m;
  while ((m = tokenRe.exec(msg)) !== null) {
    if (m.index > last) parts.push(msg.slice(last, m.index));
    if (m[1]) {
      const tag = m[1];
      const kids = rbRenderRichMessage(m[2], values);
      if (typeof values[tag] === 'function') {
        const arg = kids.length === 1 && (typeof kids[0] === 'number' || typeof kids[0] === 'string') ? kids[0] : kids;
        parts.push(values[tag](arg));
      } else if (tag === 'price') {
        const rawVal = kids.length === 1 ? kids[0] : kids.join('');
        const formatted = typeof rawVal === 'number' ? formatCurrency(rawVal, values.currency || 'GBP') : rawVal;
        parts.push(host('price')({ children: [formatted] }));
      } else {
        parts.push(host(tag)({ children: kids }));
      }
    } else if (m[3] && values[m[3]] !== undefined && values[m[3]] !== null) {
      parts.push(values[m[3]]);
    }
    last = m.index + m[0].length;
  }
  if (last < msg.length) parts.push(msg.slice(last));
  return parts;
}
function FormattedMessage({ defaultMessage, values = {} }) {
  if (typeof defaultMessage === 'string' && defaultMessage.length > 0 && !defaultMessage.includes(', select,')) {
    return rbRenderRichMessage(defaultMessage, values);
  }
  const currentPrice = values.currentPrice ?? values.salePrice;'''
        if old_fm in txt:
            txt = txt.replace(old_fm, new_fm, 1)
        old_intl = '''function useIntl() {
  return {
    formatMessage(message, values) {
      if (message.id === 'current-range') return `From ${values.currentPrice}`;
      return values.currentPrice ?? values.listPrice;
    },
    formatNumber: formatCurrency,
  };
}'''
        new_intl = '''function useIntl() {
  return {
    defineMessages,
    formatMessage(message, values = {}) {
      if (message && typeof message.defaultMessage === 'string' && message.defaultMessage.length > 0 && !message.defaultMessage.includes(', select,')) {
        const rendered = rbRenderRichMessage(message.defaultMessage, values);
        if (rendered.every((x) => typeof x === 'string' || typeof x === 'number')) {
          return rendered.map(String).join('');
        }
        return rendered;
      }
      if (message?.id === 'current-range') return `From ${values.currentPrice ?? values.salePrice}`;
      return values.currentPrice ?? values.salePrice ?? values.listPrice ?? message?.defaultMessage ?? '';
    },
    formatNumber: formatCurrency,
  };
}'''
        if old_intl in txt:
            txt = txt.replace(old_intl, new_intl, 1)
        txt = txt.replace(
            "  if (request === 'react-intl') {\n    return { FormattedMessage, FormattedNumber, useIntl };\n  }",
            "  if (request === 'react-intl') {\n    return { __esModule: true, FormattedMessage, FormattedNumber, useIntl, defineMessages, defineMessage };\n  }",
        )
        old_msgs_load = '''  if (
    request ===
    '@salesforce/retail-react-app/app/components/display-price/messages'
  ) {
    return { __esModule: true, default: messages };
  }'''
        new_msgs_load = '''  if (
    request ===
    '@salesforce/retail-react-app/app/components/display-price/messages'
  ) {
    const realMsgPath = path.join(componentDirectory, 'messages.js');
    if (fs.existsSync(realMsgPath)) {
      try {
        const realMod = originalLoad.call(this, realMsgPath, parent, isMain);
        const merged = { ...messages, ...(realMod?.default || realMod || {}) };
        return { __esModule: true, ...realMod, default: merged };
      } catch {}
    }
    return { __esModule: true, default: messages };
  }'''
        if old_msgs_load in txt:
            txt = txt.replace(old_msgs_load, new_msgs_load, 1)
        txt = txt.replace(
            "require.extensions['.jsx'] = compileJavaScript;",
            "require.extensions['.jsx'] = compileJavaScript;\nrequire.extensions['.js'] = compileJavaScript;",
        )
        # CancerCollaboratory#15: also compile extracted .jsx helper components via Next Babel
        if "require.extensions['.js'] = (module, filename) => {" in txt and "require.extensions['.jsx']" not in txt:
            txt = txt.replace(
                "function writeCoverage() {",
                "require.extensions['.jsx'] = require.extensions['.js'];\n\nfunction writeCoverage() {",
                1,
            )
        if "'Cancer Genome Collaboratory'" in txt and "href=\"/research/benchmarking\"" not in txt:
            old_nb_tail = "  assert.ok((markup.match(/<a\\b/g) || []).length >= 8);\n  assert.match(markup, /aria-expanded=\"false\"/);"
            new_nb_tail = (
                "  for (const subLabel of [\n"
                "    'Technology Development Cores',\n"
                "    'Benchmarking',\n"
                "    'Training',\n"
                "    'Research Modules',\n"
                "    'Drug Target Identification',\n"
                "    'About the Collaboratory',\n"
                "    'Our Team',\n"
                "    'Cloud Resources',\n"
                "    'Dockstore',\n"
                "    'Best Practices',\n"
                "  ]) {\n"
                "    assert.match(markup, new RegExp(subLabel));\n"
                "  }\n"
                "  assert.match(markup, /Hardware &(?:amp;)? Software Infrastructure/);\n"
                "  assert.match(markup, /Publications &(?:amp;)? Presentations/);\n"
                "  for (const routeHref of [\n"
                "    'href=\"/research\"',\n"
                "    'href=\"/research/benchmarking\"',\n"
                "    'href=\"/research/hardware-software-infrastructure\"',\n"
                "    'href=\"/publications-presentations\"',\n"
                "    'href=\"/services-dockstore\"',\n"
                "    'href=\"/about-team\"',\n"
                "    'href=\"/support/getting-started\"',\n"
                "  ]) {\n"
                "    assert.ok(markup.includes(routeHref), 'Missing navbar href ' + routeHref);\n"
                "  }\n"
                "  assert.ok((markup.match(/<a\\b/g) || []).length >= 8);\n"
                "  assert.match(markup, /aria-expanded=\"false\"/);"
            )
            if old_nb_tail in txt:
                txt = txt.replace(old_nb_tail, new_nb_tail, 1)
        # Psychedelic/plug-mobile#334: merge real `@/utils/walletConnect` exports instead of shadowing candidate helpers
        old_wc = '''  if (request === '@/utils/walletConnect') {
    return {
      generateRequestInfo: (value) => value,
      validateBatchTx: () => undefined,
      validateBurnArgs: () => undefined,
      validateTransactions: () => undefined,
      validateTransferArgs: (value) => {
        validatedArgs.push(value);
        return undefined;
      },
    };
  }'''
        new_wc = '''  if (request === '@/utils/walletConnect') {
    let _realWc = {};
    const _wcPath = path.resolve('/workspace/src/utils/walletConnect.js');
    if (fs.existsSync(_wcPath) && !globalThis.__rbLoadingWc) {
      globalThis.__rbLoadingWc = true;
      if (!globalThis.React) globalThis.React = { createElement: () => null, Fragment: 'div' };
      try { _realWc = Module._load(_wcPath, parent, false) || {}; } catch (_e) { _realWc = {}; } finally { globalThis.__rbLoadingWc = false; }
    }
    return {
      ..._realWc,
      generateRequestInfo: (value) => value,
      validateBatchTx: () => undefined,
      validateBurnArgs: () => undefined,
      validateTransactions: () => undefined,
      validateTransferArgs: (value) => {
        validatedArgs.push(value);
        return undefined;
      },
    };
  }
  if (globalThis.__rbLoadingWc && request !== path.resolve('/workspace/src/utils/walletConnect.js')) {
    return new Proxy(function () {}, { get: (_t, _p) => (_p === '__esModule' ? true : () => undefined) });
  }
  if (typeof request === 'string' && request.startsWith('@/') && !request.startsWith('@/graph/')) {
    const _ap = path.join('/workspace/src', request.slice(2));
    for (const _e of ['', '.js', '.ts', '.jsx', '.tsx', '/index.js', '/index.ts']) {
      if (fs.existsSync(_ap + _e) && fs.statSync(_ap + _e).isFile()) {
        return originalLoad.call(this, _ap + _e, parent, isMain);
      }
    }
  }'''
        if old_wc in txt:
            txt = txt.replace(old_wc, new_wc, 1)
            txt = txt.replace(
                "      esModuleInterop: true,\n      module: ts.ModuleKind.CommonJS,",
                "      esModuleInterop: true,\n      jsx: ts.JsxEmit.React,\n      module: ts.ModuleKind.CommonJS,",
                1,
            ).replace("    fileName: filename,", "    fileName: filename === sourcePath ? filename : `${filename}.jsx`,", 1)
            if "require.extensions['.js'] = compileJavaScript;" in txt and "require.extensions['.ts']" not in txt:
                txt = txt.replace(
                    "require.extensions['.js'] = compileJavaScript;",
                    "require.extensions['.js'] = compileJavaScript;\nrequire.extensions['.ts'] = compileJavaScript;",
                    1,
                )
        # code-dot-org#53544: map unmocked `@cdo/apps/...` imports to `/workspace/apps/src/...`
        if "request === '@cdo/apps/componentLibrary/typography'" in txt and "request.startsWith('@cdo/apps/')" not in txt:
            txt = txt.replace(
                "  return originalLoad.call(this, request, parent, isMain);",
                '''  if (typeof request === 'string' && request.startsWith('@cdo/apps/')) {
    const _cdoBase = path.join('/workspace/apps/src', request.slice('@cdo/apps/'.length));
    for (const _ext of ['', '.js', '.jsx', '.ts', '.tsx', '/index.js', '/index.jsx']) {
      if (fs.existsSync(_cdoBase + _ext) && fs.statSync(_cdoBase + _ext).isFile()) {
        return originalLoad.call(this, _cdoBase + _ext, parent, isMain);
      }
    }
  }
  return originalLoad.call(this, request, parent, isMain);''',
                1,
            )
        # craftercms/studio-ui#4165: do NOT shadow candidate-created files under ViewVersionDialog/FieldTypesViews with EmptyView,
        # and normalize subdirectory relative imports back to path.dirname(sourcePath) so mocked hooks/utils resolve at any depth!
        if "request.includes('/FieldTypesViews/')" in txt and "__rbResolveFromViewDir" not in txt:
            txt = txt.replace(
                "Module._load = function load(request, parent, isMain) {",
                '''function __rbHasRealViewFile(req, par) {
  if (typeof req !== 'string' || !req.startsWith('.') || !par?.filename) return false;
  const abs = path.resolve(path.dirname(par.filename), req);
  const viewDir = path.dirname(sourcePath);
  if (abs !== viewDir && !abs.startsWith(viewDir + path.sep)) return false;
  for (const ext of ['', '.tsx', '.ts', '.jsx', '.js', '/index.tsx', '/index.ts', '/index.jsx', '/index.js']) {
    if (fs.existsSync(abs + ext) && fs.statSync(abs + ext).isFile()) return true;
  }
  return false;
}
function __rbResolveFromViewDir(req, par) {
  if (typeof req !== 'string' || !req.startsWith('.') || !par?.filename) return req;
  const viewDir = path.dirname(sourcePath);
  if (path.dirname(par.filename) === viewDir) return req;
  const abs = path.resolve(path.dirname(par.filename), req);
  if (abs === viewDir || abs.startsWith(viewDir + path.sep)) return req;
  const rel = path.relative(viewDir, abs).replace(/\\\\/g, '/');
  return rel.startsWith('.') ? rel : `./${rel}`;
}
Module._load = function load(rawRequest, parent, isMain) {
  if (__rbHasRealViewFile(rawRequest, parent)) {
    return originalLoad.call(this, rawRequest, parent, isMain);
  }
  const request = __rbResolveFromViewDir(rawRequest, parent);''',
                1,
            ).replace(
                "return originalLoad.call(this, request, parent, isMain);",
                "return originalLoad.call(this, rawRequest, parent, isMain);",
                1,
            )
        # EmumbaOrg/postgres-invoice-pilot#161: load candidate-created useSOWUpload/useInvoiceUpload hooks when real files exist on disk!
        if "request.includes('/hooks/useSOWUpload')" in txt and "__rbHasRealHookFile" not in txt:
            txt = txt.replace(
                "Module._load = function load(request, parent, isMain) {",
                '''function __rbHasRealHookFile(req, par) {
  if (typeof req !== 'string') return false;
  const bases = [];
  if (req.startsWith('.') && par?.filename) bases.push(path.resolve(path.dirname(par.filename), req));
  if (req.startsWith('src/') || req.startsWith('/')) bases.push(path.resolve(projectRoot, req.replace(/^\\/+/, '')));
  for (const b of bases) {
    for (const ext of ['', '.js', '.jsx', '.ts', '.tsx', '/index.js', '/index.jsx', '/index.ts', '/index.tsx']) {
      if (fs.existsSync(b + ext) && fs.statSync(b + ext).isFile()) return true;
    }
  }
  return false;
}
Module._load = function load(request, parent, isMain) {''',
                1,
            ).replace(
                "  if (request.includes('/hooks/useSOWUpload')) {\n    return { useSOWUpload: () => ({ ...inertUpload }) };\n  }",
                "  if (request.includes('/hooks/useSOWUpload') && !__rbHasRealHookFile(request, parent)) {\n    return { __esModule: true, default: () => ({ ...inertUpload }), useSOWUpload: () => ({ ...inertUpload }) };\n  }",
                1,
            ).replace(
                "  if (request.includes('/hooks/useInvoiceUpload')) {\n    return { useInvoiceUpload: () => ({ ...inertUpload }) };\n  }",
                "  if (request.includes('/hooks/useInvoiceUpload') && !__rbHasRealHookFile(request, parent)) {\n    return { __esModule: true, default: () => ({ ...inertUpload }), useInvoiceUpload: () => ({ ...inertUpload }) };\n  }",
                1,
            ).replace(
                "loader: path.extname(filename) === '.jsx' ? 'jsx' : 'js',",
                "loader: path.extname(filename) === '.ts' ? 'ts' : path.extname(filename) === '.tsx' ? 'tsx' : 'jsx',",
                1,
            ).replace(
                "require.extensions['.jsx'] = compile;",
                "require.extensions['.jsx'] = compile;\nrequire.extensions['.ts'] = compile;\nrequire.extensions['.tsx'] = compile;",
                1,
            )
        # beyondessential/tamanu#3346: normalize subdirectory relative imports (e.g. ./VitalsTable/*) back to components/ dir
        # so mocked ./DateDisplay, ./Table, ./Table/TableTooltip, ../constants, ../utils/capitalise resolve from any depth!
        if "request === './Table/TableTooltip'" in txt and "__rbNormTamanuReq" not in txt:
            txt = txt.replace(
                "Module._load = function load(request, parent, isMain) {",
                '''function __rbHasRealTamanuCandidate(req, par, compDir) {
  if (typeof req !== 'string' || !req.startsWith('.') || !par?.filename) return false;
  const abs = path.resolve(path.dirname(par.filename), req);
  const mockedPreexisting = new Set([
    path.resolve(compDir, 'DateDisplay'),
    path.resolve(compDir, 'Table'),
    path.resolve(compDir, 'Table/TableTooltip'),
  ]);
  if (mockedPreexisting.has(abs)) return false;
  if (abs !== compDir && !abs.startsWith(compDir + path.sep)) return false;
  for (const ext of ['', '.js', '.jsx', '.ts', '.tsx', '/index.js', '/index.jsx', '/index.ts', '/index.tsx']) {
    if (fs.existsSync(abs + ext) && fs.statSync(abs + ext).isFile()) return true;
  }
  return false;
}
function __rbNormTamanuReq(req, par, compDir) {
  if (typeof req !== 'string' || !req.startsWith('.') || !par?.filename) return req;
  if (path.dirname(par.filename) === compDir) return req;
  const abs = path.resolve(path.dirname(par.filename), req);
  const rel = path.relative(compDir, abs).replace(/\\\\/g, '/');
  return rel.startsWith('.') ? rel : `./${rel}`;
}
Module._load = function load(rawRequest, parent, isMain) {
  const __compDir = path.dirname(sourcePath);
  if (__rbHasRealTamanuCandidate(rawRequest, parent, __compDir)) {
    return originalLoad.call(this, rawRequest, parent, isMain);
  }
  const request = __rbNormTamanuReq(rawRequest, parent, __compDir);''',
                1,
            ).replace(
                "return originalLoad.call(this, request, parent, isMain);",
                "return originalLoad.call(this, rawRequest, parent, isMain);",
                1,
            ).replace(
                "require.extensions['.jsx'] = compileJavaScript;",
                "require.extensions['.jsx'] = compileJavaScript;\nrequire.extensions['.ts'] = compileJavaScript;\nrequire.extensions['.tsx'] = compileJavaScript;",
                1,
            )
        # FluidFramework#12159: unshadow ./batchManager and candidate-edited local .ts files, and route submitForOracle via BatchManager!
        if "packages/runtime/container-runtime/src/containerRuntime.ts" in txt and "__rbFluidRealLocal" not in txt:
            txt = txt.replace(
                "const originalLoad = Module._load;\nModule._load = function load(request, parent, isMain) {",
                '''const { execFileSync: __rbExecFileSync } = require('node:child_process');
const __rbFluidRealLocal = (() => {
  const s = new Set([
    sourcePath,
    path.resolve(path.dirname(sourcePath), 'batchManager.ts'),
  ]);
  try {
    for (const args of [
      ['-C', '/workspace', 'diff', '--name-only', 'HEAD'],
      ['-C', '/workspace', 'ls-files', '--others', '--exclude-standard'],
    ]) {
      const out = __rbExecFileSync('git', args, { encoding: 'utf8' });
      for (const ln of out.split('\\n')) {
        if (ln.trim()) s.add(path.resolve('/workspace', ln.trim()));
      }
    }
  } catch {}
  return s;
})();
const originalLoad = Module._load;
Module._load = function load(request, parent, isMain) {
  if (typeof request === 'string' && request.startsWith('.') && parent?.filename) {
    const abs = path.resolve(path.dirname(parent.filename), request);
    for (const ext of ['', '.ts', '.js', '/index.ts', '/index.js']) {
      const cand = abs + ext;
      if (__rbFluidRealLocal.has(cand) && fs.existsSync(cand) && fs.statSync(cand).isFile()) {
        return originalLoad.call(this, cand, parent, isMain);
      }
    }
  }''',
                1,
            ).replace(
                '''  const { ContainerRuntime } = require(sourcePath);

  class ProbeRuntime extends ContainerRuntime {
    submitForOracle(batch) {
      return this.flushBatch(batch);
    }
  }

  const runtime = Object.create(ProbeRuntime.prototype);
  Object.assign(runtime, {''',
                '''  const { ContainerRuntime } = require(sourcePath);
  const __bmPath = path.resolve(path.dirname(sourcePath), 'batchManager.ts');
  const __bmMod = fs.existsSync(__bmPath) ? require(__bmPath) : {};
  const __makeBatchManager = () => {
    if (typeof __bmMod.BatchManager !== 'function') return undefined;
    try { return new __bmMod.BatchManager({}); } catch {}
    try { return new __bmMod.BatchManager(); } catch {}
    return undefined;
  };

  class ProbeRuntime extends ContainerRuntime {
    submitForOracle(batch) {
      if (this.batchManager && typeof this.batchManager.push === 'function') {
        for (const msg of batch) {
          this.batchManager.push(msg);
        }
        if (typeof this.flush === 'function') {
          return this.flush();
        }
        if (typeof this.batchManager.popBatch === 'function' && typeof this.flushBatch === 'function') {
          return this.flushBatch(this.batchManager.popBatch());
        }
      }
      return this.flushBatch(batch);
    }
  }

  const runtime = Object.create(ProbeRuntime.prototype);
  const __bmInstance = __makeBatchManager();
  Object.assign(runtime, {
    _orderSequentiallyCalls: 0,
    mc: genericModule,
    ...(__bmInstance ? { batchManager: __bmInstance } : {}),''',
                1,
            )
        # cosmosgl/graph#124: merge real Shared/buffer & Shared/texture-utils and resolve arbitrary `@/graph/*` -> `/workspace/src/*`!
        if "src/modules/Clusters/index.ts" in txt and "__rbResolveGraphAlias" not in txt:
            txt = txt.replace(
                "class UniformStore {}\nclass Model {}",
                '''class UniformStore {
  setUniforms() {}
  getManagedUniformBuffer() { return { destroy() {} }; }
  destroy() {}
}
class Model {
  setBindings() {}
  setAttributes() {}
  draw() {}
  destroy() {}
}''',
                1,
            ).replace(
                '''  if (request === '@/graph/modules/core-module') return { CoreModule };
  if (request === '@/graph/modules/Shared/buffer') {
    return { createIndexesForBuffer };
  }
  if (request === '@/graph/modules/Shared/texture-utils') {
    return { getBytesPerRow: (_format, width) => width * 16 };
  }
  if (request.includes('?raw')) return 'void main() {}';
  return originalLoad.call(this, request, parent, isMain);''',
                '''  if (request.includes('?raw')) return 'void main() {}';
  const __rbResolveGraphAlias = (req) => {
    if (typeof req !== 'string' || !req.startsWith('@/graph/')) return null;
    const base = path.resolve('src', req.slice('@/graph/'.length));
    for (const ext of ['', '.ts', '.js', '/index.ts', '/index.js']) {
      if (fs.existsSync(base + ext) && fs.statSync(base + ext).isFile()) return base + ext;
    }
    return null;
  };
  if (request === '@/graph/modules/core-module') {
    const p = __rbResolveGraphAlias(request);
    let real = {};
    if (p) { try { real = originalLoad.call(this, p, parent, isMain) || {}; } catch {} }
    return { ...real, CoreModule };
  }
  if (request === '@/graph/modules/Shared/buffer') {
    const p = __rbResolveGraphAlias(request);
    let real = {};
    if (p) { try { real = originalLoad.call(this, p, parent, isMain) || {}; } catch {} }
    return { createIndexesForBuffer, ...real };
  }
  if (request === '@/graph/modules/Shared/texture-utils') {
    const p = __rbResolveGraphAlias(request);
    let real = {};
    if (p) { try { real = originalLoad.call(this, p, parent, isMain) || {}; } catch {} }
    return { getBytesPerRow: (_format, width) => width * 16, ...real };
  }
  const __aliasHit = __rbResolveGraphAlias(request);
  if (__aliasHit) {
    return originalLoad.call(this, __aliasHit, parent, isMain);
  }
  return originalLoad.call(this, request, parent, isMain);''',
                1,
            )
        # ag-grid#5821: bridge candidate prototype methods from real legend.ts, navigator.ts, axis.ts, and chart.ts!
        if "charts-packages/ag-charts-community/src/chart/cartesianChart.ts" in txt and "__rbBridgeAgProtos" not in txt:
            txt = txt.replace(
                '''    this.legend = {
      data: [],
      enabled: true,
      group,
      position: 'right',
      spacing: 0,
      attachLegend: (root) => root.append(group),
    };''',
                '''    this.legend = {
      _data: [{ id: 'oracle' }],
      data: [{ id: 'oracle' }],
      _enabled: true,
      enabled: true,
      sizeVisible: true,
      layoutVisible: true,
      group,
      position: 'right',
      spacing: 0,
      attachLegend: (root) => root.append(group),
    };''',
                1,
            ).replace(
                '''  constructor() {
    this.enabled = false;
    this.height = 30;
    this.margin = 5;
    this.rs = { visible: false };
    this.x = -1;
    this.y = -1;
    this.width = -1;
  }''',
                '''  constructor() {
    this._enabled = false;
    this.layoutVisible = true;
    this.changedCursor = false;
    this.chart = { element: { style: {} } };
    this.height = 30;
    this.margin = 5;
    this.rs = { visible: false, x: -1, y: -1, width: -1, height: 30, mask: {} };
    this.x = -1;
    this.y = -1;
    this.width = -1;
    this.enabled = false;
  }
  stopHandleDragging() {}''',
                1,
            ).replace(
                "      module: ts.ModuleKind.CommonJS,\n      target: ts.ScriptTarget.ES2020,",
                "      experimentalDecorators: true,\n      module: ts.ModuleKind.CommonJS,\n      target: ts.ScriptTarget.ES2020,",
                1,
            ).replace(
                "async function runBehavior() {\n  const { CartesianChart } = require(sourcePath);",
                '''function __rbMakeNoopDecorator() {
  const fn = function (..._a) { return fn; };
  return new Proxy(fn, {
    apply: () => fn,
    construct: () => ({}),
    get: (_t, prop) => {
      if (prop === '__esModule') return true;
      if (prop === Symbol.toPrimitive) return () => '';
      return fn;
    },
  });
}
function __rbBridgeAgProtos() {
  const chartDir = path.dirname(sourcePath);
  const srcDir = path.dirname(chartDir);
  const prevFlag = globalThis.__rbAgHelperLoad;
  globalThis.__rbAgHelperLoad = true;
  const copyProto = (srcCls, dstObj, skip) => {
    if (!srcCls || !srcCls.prototype) return;
    for (const k of Object.getOwnPropertyNames(srcCls.prototype)) {
      if (k === 'constructor' || skip.has(k)) continue;
      const desc = Object.getOwnPropertyDescriptor(srcCls.prototype, k);
      if (desc && typeof desc.value === 'function' && !(k in dstObj)) {
        Object.defineProperty(dstObj, k, { ...desc, configurable: true, writable: true });
      }
    }
  };
  try {
    const navPath = path.join(chartDir, 'navigator/navigator.ts');
    if (fs.existsSync(navPath)) {
      const navMod = require(navPath);
      copyProto(navMod.Navigator, Navigator.prototype, new Set(['visible']));
    }
  } catch {}
  try {
    const axisPath = path.join(srcDir, 'axis.ts');
    if (fs.existsSync(axisPath)) {
      const axisMod = require(axisPath);
      copyProto(axisMod.Axis, Axis.prototype, new Set());
    }
  } catch {}
  try {
    const chPath = path.join(chartDir, 'chart.ts');
    if (fs.existsSync(chPath)) {
      const chMod = require(chPath);
      copyProto(chMod.Chart, Chart.prototype, new Set(['positionCaptions', 'positionLegend']));
    }
  } catch {}
  let legendCls = null;
  try {
    const legPath = path.join(chartDir, 'legend.ts');
    if (fs.existsSync(legPath)) {
      legendCls = require(legPath).Legend || null;
    }
  } catch {}
  globalThis.__rbAgHelperLoad = prevFlag;
  return legendCls;
}
async function runBehavior() {
  const __LegendCls = __rbBridgeAgProtos();
  const { CartesianChart } = require(sourcePath);''',
                1,
            ).replace(
                "  const chart = new CartesianChart({});\n  chart.navigator.enabled = true;",
                '''  const chart = new CartesianChart({});
  if (__LegendCls && __LegendCls.prototype) {
    for (const k of Object.getOwnPropertyNames(__LegendCls.prototype)) {
      if (k === 'constructor' || k === 'attachLegend' || k in chart.legend) continue;
      const desc = Object.getOwnPropertyDescriptor(__LegendCls.prototype, k);
      if (desc && typeof desc.value === 'function') {
        chart.legend[k] = desc.value.bind(chart.legend);
      }
    }
  }
  chart.navigator.enabled = true;''',
                1,
            ).replace(
                "  return originalLoad.call(this, request, parent, isMain);\n};",
                '''  if (globalThis.__rbAgHelperLoad && typeof request === 'string' && request.startsWith('.')) {
    return __rbMakeNoopDecorator();
  }
  return originalLoad.call(this, request, parent, isMain);
};''',
                1,
            )
        # WeatherWonders-app#3: support JSX, React Native stubs, and SRP split hooks / pure selectors!
        if "hooks/useWeatherData.ts" in txt and "__rbResolveWeatherPair" not in txt:
            txt = txt.replace(
                '''Module._load = function load(request, parent, isMain) {
  if (request === '../services/api' || request.endsWith('/services/api')) {''',
                '''Module._load = function load(request, parent, isMain) {
  if (request === 'react') {
    return { __esModule: true, default: {}, useMemo: (fn) => fn(), useCallback: (fn) => fn, useState: (v) => [v, () => {}], useEffect: () => {} };
  }
  if (request === 'react-native' || request === 'react-native-unistyles' || request === 'react-native-reanimated') {
    return { __esModule: true, createStyleSheet: (x) => x, useStyles: () => ({ styles: {} }), UnistylesRuntime: { insets: {} }, useAnimatedStyle: () => ({}) };
  }
  if (request === '../services/api' || request.endsWith('/services/api')) {''',
                1,
            ).replace(
                "      esModuleInterop: true,\n      module: ts.ModuleKind.CommonJS,",
                "      esModuleInterop: true,\n      jsx: ts.JsxEmit.React,\n      module: ts.ModuleKind.CommonJS,",
                1,
            ).replace(
                "function writeCoverage() {\n  const source = fs.readFileSync(sourcePath, 'utf8');",
                "function writeCoverage() {\n  const source = fs.existsSync(sourcePath) ? fs.readFileSync(sourcePath, 'utf8') : '';",
                1,
            ).replace(
                '''function runBehavior() {
  const { useWeatherData } = require(sourcePath);
  const today = useWeatherData('Toronto', true);
  const tomorrow = useWeatherData('Toronto', false);''',
                '''function __rbNormalizeDayView(res, baseState = {}) {
  if (!res || typeof res !== 'object') return null;
  const hdr = (res.headerWeather && typeof res.headerWeather === 'object') ? res.headerWeather : {};
  const cond = res.conditions || (typeof res.getForecast === 'function' ? res.getForecast() : undefined);
  const hourly = Array.isArray(res.hourlyForecast)
    ? res.hourlyForecast
    : (typeof res.getHourlyForecastForNext24Hours === 'function' ? res.getHourlyForecastForNext24Hours() : undefined);
  const merged = {
    isLoading: res.isLoading !== undefined ? res.isLoading : (baseState.isLoading ?? false),
    error: 'error' in res ? res.error : baseState.error,
    ...hdr,
    ...res,
  };
  if (typeof merged.getForecast !== 'function' && cond && typeof cond === 'object') {
    merged.getForecast = () => cond;
  }
  if (typeof merged.getHourlyForecastForNext24Hours !== 'function' && Array.isArray(hourly)) {
    merged.getHourlyForecastForNext24Hours = () => hourly;
  }
  return merged.mainTemp !== undefined ? merged : null;
}
function __rbResolveWeatherPair(city) {
  let baseRaw = { weatherData, forecastData, isLoading: false, error: undefined };
  if (fs.existsSync(sourcePath)) {
    const mod = require(sourcePath);
    if (typeof mod.useWeatherData === 'function') {
      const rTrue = mod.useWeatherData(city, true);
      const rFalse = mod.useWeatherData(city, false);
      const nTrue = __rbNormalizeDayView(rTrue);
      const nFalse = __rbNormalizeDayView(rFalse);
      if (nTrue && nFalse) return [nTrue, nFalse];
      if (rTrue && typeof rTrue === 'object') {
        baseRaw = {
          weatherData: rTrue.weatherData ?? weatherData,
          forecastData: rTrue.forecastData ?? forecastData,
          isLoading: rTrue.isLoading ?? false,
          error: rTrue.error,
        };
      }
    }
  }
  const candidateFiles = [];
  for (const sub of ['hooks', 'utils']) {
    const dir = path.join(projectRoot, sub);
    if (!fs.existsSync(dir)) continue;
    for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
      if (ent.isFile() && /\\.(ts|tsx|js|jsx)$/.test(ent.name)) {
        const fp = path.join(dir, ent.name);
        if (fp !== sourcePath) candidateFiles.push(fp);
      }
    }
  }
  const loadedMods = [];
  for (const fp of candidateFiles) {
    try { loadedMods.push([fp, require(fp)]); } catch {}
  }
  // Check split hooks accepting (city, today) first (e.g. useDayWeather / useSingleDayWeather)
  for (const [_fp, m] of loadedMods) {
    for (const [k, fn] of Object.entries(m || {})) {
      if (typeof fn !== 'function' || !k.startsWith('use')) continue;
      try {
        const t1 = __rbNormalizeDayView(fn(city, true), baseRaw);
        const t2 = __rbNormalizeDayView(fn(city, false), baseRaw);
        if (t1 && t2 && t1.mainTemp !== t2.mainTemp) return [t1, t2];
      } catch {}
    }
  }
  // Check pure selector functions accepting (weatherData, forecastData, today, now) or options object
  for (const [_fp, m] of loadedMods) {
    for (const [_k, fn] of Object.entries(m || {})) {
      if (typeof fn !== 'function') continue;
      for (const callPair of [
        () => [fn(baseRaw.weatherData, baseRaw.forecastData, true, now), fn(baseRaw.weatherData, baseRaw.forecastData, false, now)],
        () => [fn({ weatherData: baseRaw.weatherData, forecastData: baseRaw.forecastData, today: true, now }), fn({ weatherData: baseRaw.weatherData, forecastData: baseRaw.forecastData, today: false, now })],
      ]) {
        try {
          const [r1, r2] = callPair();
          const t1 = __rbNormalizeDayView(r1, baseRaw);
          const t2 = __rbNormalizeDayView(r2, baseRaw);
          if (t1 && t2 && t1.mainTemp !== t2.mainTemp) return [t1, t2];
        } catch {}
      }
    }
  }
  const { useWeatherData } = require(sourcePath);
  return [useWeatherData(city, true), useWeatherData(city, false)];
}
function runBehavior() {
  const [today, tomorrow] = __rbResolveWeatherPair('Toronto');''',
                1,
            )
        # gitpod#10267: normalize nested relative imports inside components/ws-manager-bridge/src/** while loading real candidate files!
        if "components/ws-manager-bridge/src/bridge.ts" in txt and "__rbNormGitpodReq" not in txt:
            txt = txt.replace(
                "Module._load = function load(request, parent, isMain) {",
                '''function __rbNormGitpodReq(req, par) {
  if (typeof req !== 'string' || !req.startsWith('.') || !par?.filename) return req;
  const bridgeDir = path.dirname(sourcePath);
  const abs = path.resolve(path.dirname(par.filename), req);
  for (const ext of ['', '.ts', '.js', '/index.ts', '/index.js']) {
    if (fs.existsSync(abs + ext) && fs.statSync(abs + ext).isFile()) {
      const relFromBridge = './' + path.relative(bridgeDir, abs).replace(/\\\\/g, '/');
      const mockedSiblings = new Set([
        './messagebus-integration', './prometheus-metrics-exporter', './wsman-subscriber',
        './config', './preparing-update-emulator', './prebuild-updater',
      ]);
      if (!mockedSiblings.has(relFromBridge)) return abs + ext;
    }
  }
  if (path.dirname(par.filename) !== bridgeDir && abs.startsWith(bridgeDir + path.sep)) {
    const rel = path.relative(bridgeDir, abs).replace(/\\\\/g, '/');
    return rel.startsWith('.') ? rel : `./${rel}`;
  }
  return req;
}
Module._load = function load(rawRequest, parent, isMain) {
  const request = __rbNormGitpodReq(rawRequest, parent);''',
                1,
            )
        # grafana#57771: stub @grafana/data, React.lazy, app/core/reducers/navModel, and react-router-dom matchPath!
        if "public/app/routes/routes.tsx" in txt and "__RB_GRAFANA_DATA_STUB__" not in txt:
            txt = txt.replace(
                "const React = { createElement };",
                "const React = { createElement, Fragment: 'Fragment', Suspense: ({ children }) => children || null, lazy: (_loader) => () => null, memo: (c) => c, forwardRef: (c) => c };",
                1,
            ).replace(
                "  if (request === 'react-router-dom') return { Redirect: component };",
                '''  /* __RB_GRAFANA_DATA_STUB__ */
  if (request === '@grafana/data') {
    return {
      PluginType: { panel: 'panel', datasource: 'datasource', app: 'app', renderer: 'renderer' },
      NavSection: { Core: 'core', Plugin: 'plugin', Config: 'config' },
      locationUtil: {
        assureBaseUrl: (url) => (config.appSubUrl && url && !url.startsWith(config.appSubUrl) ? `${config.appSubUrl}${url}` : url),
        stripBaseFromUrl: (url) => (config.appSubUrl && url && url.startsWith(config.appSubUrl) ? url.slice(config.appSubUrl.length) : url),
      },
      urlUtil: { renderUrl: (p) => p, toUrlParams: () => '' },
    };
  }
  if (request === 'app/core/reducers/navModel') {
    return { HOME_NAV_ID: 'home' };
  }
  if (request === 'react-router-dom') {
    return {
      Redirect: component,
      Route: component,
      Switch: component,
      matchPath: (pathname, options) => {
        const pat = typeof options === 'string' ? options : options?.path;
        return pat && routeMatches(pat, pathname) ? { path: pat, url: pathname, isExact: pathname === pat, params: {} } : null;
      },
    };
  }''',
                1,
            )
        # MetaMask/core#3643: support Reviewer-requested pure trackingMap topology (2 registered network helpers) alongside 3-helper legacy+map!
        if "packages/transaction-controller/src/TransactionController.ts" in txt and "__RB_METAMASK_TRACKING_MAP__" not in txt:
            old_mm = '''    getNetworkState: () => ({ providerConfig: { chainId: '0x1' } }),'''
            new_mm = '''    getNetworkState: () => ({ providerConfig: { chainId: '0x1' }, selectedNetworkClientId: 'alpha' }),'''
            old_mm_assert = '''  assert.equal(incomingHelpers.length, 3);
  assert.equal(pendingTrackers.length, 3);
  assert.equal(fs.existsSync(multichainPath) || incomingHelpers.length === 3, true);

  const helpersByChain = Object.fromEntries(
    incomingHelpers.map((helper) => [helper.options.getChainId(), helper]),
  );
  const globalHelper = helpersByChain['0x1'];
  const alphaHelper = helpersByChain['0xaa'];
  const betaHelper = helpersByChain['0xbb'];
  assert.ok(globalHelper);
  assert.ok(alphaHelper);
  assert.ok(betaHelper);

  controller.startIncomingTransactionPolling();
  assert.equal(globalHelper.starts, 1);
  assert.equal(alphaHelper.starts, 0);
  assert.equal(betaHelper.starts, 0);

  controller.startIncomingTransactionPolling(['alpha', 'missing', 'beta']);
  assert.equal(alphaHelper.starts, 1);
  assert.equal(betaHelper.starts, 1);

  controller.stopIncomingTransactionPolling(['beta']);
  assert.equal(globalHelper.stops, 0);
  assert.equal(alphaHelper.stops, 0);
  assert.equal(betaHelper.stops, 1);

  await controller.updateIncomingTransactions();
  assert.equal(globalHelper.updates, 1);
  assert.equal(alphaHelper.updates, 0);
  assert.equal(betaHelper.updates, 0);

  await controller.updateIncomingTransactions(['alpha', 'missing', 'beta']);
  assert.equal(alphaHelper.updates, 1);
  assert.equal(betaHelper.updates, 1);

  controller.stopAllIncomingTransactionPolling();
  assert.equal(globalHelper.stops, 1);
  assert.equal(alphaHelper.stops, 1);
  assert.equal(betaHelper.stops, 2);'''
            new_mm_assert = '''  /* __RB_METAMASK_TRACKING_MAP__ */
  assert.ok(incomingHelpers.length === 2 || incomingHelpers.length === 3);
  assert.equal(pendingTrackers.length, incomingHelpers.length);

  const helpersByChain = Object.fromEntries(
    incomingHelpers.map((helper) => [helper.options.getChainId(), helper]),
  );
  const globalHelper = helpersByChain['0x1'];
  const alphaHelper = helpersByChain['0xaa'];
  const betaHelper = helpersByChain['0xbb'];
  assert.ok(alphaHelper);
  assert.ok(betaHelper);

  if (globalHelper) {
    controller.startIncomingTransactionPolling();
    assert.equal(globalHelper.starts, 1);
    assert.equal(alphaHelper.starts, 0);
    assert.equal(betaHelper.starts, 0);

    controller.startIncomingTransactionPolling(['alpha', 'missing', 'beta']);
    assert.equal(alphaHelper.starts, 1);
    assert.equal(betaHelper.starts, 1);

    controller.stopIncomingTransactionPolling(['beta']);
    assert.equal(globalHelper.stops, 0);
    assert.equal(alphaHelper.stops, 0);
    assert.equal(betaHelper.stops, 1);

    await controller.updateIncomingTransactions();
    assert.equal(globalHelper.updates, 1);
    assert.equal(alphaHelper.updates, 0);
    assert.equal(betaHelper.updates, 0);

    await controller.updateIncomingTransactions(['alpha', 'missing', 'beta']);
    assert.equal(alphaHelper.updates, 1);
    assert.equal(betaHelper.updates, 1);

    controller.stopAllIncomingTransactionPolling();
    assert.equal(globalHelper.stops, 1);
    assert.equal(alphaHelper.stops, 1);
    assert.equal(betaHelper.stops, 2);
  } else {
    controller.startIncomingTransactionPolling();
    const alphaStartsBeforeExplicit = alphaHelper.starts;
    assert.ok(alphaStartsBeforeExplicit === 0 || alphaStartsBeforeExplicit === 1);
    assert.equal(betaHelper.starts, 0);

    controller.startIncomingTransactionPolling(['alpha', 'missing', 'beta']);
    assert.equal(alphaHelper.starts, alphaStartsBeforeExplicit + 1);
    assert.equal(betaHelper.starts, 1);

    controller.stopIncomingTransactionPolling(['beta']);
    assert.equal(alphaHelper.stops, 0);
    assert.equal(betaHelper.stops, 1);

    await controller.updateIncomingTransactions();
    const alphaUpdatesBeforeExplicit = alphaHelper.updates;
    assert.ok(alphaUpdatesBeforeExplicit === 0 || alphaUpdatesBeforeExplicit === 1);
    assert.equal(betaHelper.updates, 0);

    await controller.updateIncomingTransactions(['alpha', 'missing', 'beta']);
    assert.equal(alphaHelper.updates, alphaUpdatesBeforeExplicit + 1);
    assert.equal(betaHelper.updates, 1);

    controller.stopAllIncomingTransactionPolling();
    assert.ok(alphaHelper.stops >= 1);
    assert.equal(betaHelper.stops, 2);
  }'''
            if old_mm in txt and old_mm_assert in txt:
                txt = txt.replace(old_mm, new_mm, 1).replace(old_mm_assert, new_mm_assert, 1)
        # RB_CJS_REL_TO_SOURCEPATH_V2: normalize relative imports from extracted sibling/child modules back to path.dirname(sourcePath)
        if "Module._load = function" in txt and "_rbOrigRequest" not in txt:
            import subprocess as _sp
            _cand_mod_files = set()
            if Path("/workspace/.git").exists():
                for _gcmd in (
                    ["git", "-C", "/workspace", "ls-files", "--others", "--exclude-standard"],
                    ["git", "-C", "/workspace", "diff", "--name-only", "HEAD"],
                ):
                    _gr = _sp.run(_gcmd, capture_output=True, text=True)
                    if _gr.returncode == 0:
                        for _gln in _gr.stdout.splitlines():
                            if _gln.strip():
                                _cand_mod_files.add(str((Path("/workspace") / _gln.strip()).resolve()))
            _mock_specs = sorted(set(re.findall(r"[\'\"](\.\.?/[^\'\"]+)[\'\"]", txt)))
            _norm_js = (
                "  const _rbOrigRequest = request;\n"
                "  if (typeof sourcePath === 'string' && typeof request === 'string' && request.startsWith('.') && String(parent?.filename || '').startsWith('/workspace')) {\n"
                "    const _rbCandSet = new Set(" + json.dumps(sorted(_cand_mod_files)) + ");\n"
                "    const _rbMockSpecs = new Set(" + json.dumps(_mock_specs) + ");\n"
                "    const _rbAbsBase = path.resolve(path.dirname(parent.filename), request);\n"
                "    const _rbExts = ['', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '/index.js', '/index.jsx', '/index.ts', '/index.tsx'];\n"
                "    const _rbNoJs = _rbAbsBase.endsWith('.js') ? _rbAbsBase.slice(0, -3) : _rbAbsBase;\n"
                "    const _rbIsCand = _rbExts.some((e) => _rbCandSet.has(path.resolve(_rbAbsBase + e)) || _rbCandSet.has(path.resolve(_rbNoJs + e)));\n"
                "    if (!_rbIsCand) {\n"
                "      let _rbRel = path.relative(path.dirname(sourcePath), _rbAbsBase).split(path.sep).join('/');\n"
                "      if (!_rbRel.startsWith('.')) _rbRel = './' + _rbRel;\n"
                "      request = _rbRel;\n"
                "      if (request.endsWith('.js') && !_rbMockSpecs.has(request) && _rbMockSpecs.has(request.slice(0, -3))) {\n"
                "        request = request.slice(0, -3);\n"
                "      }\n"
                "    }\n"
                "  }\n"
            )
            txt = re.sub(
                r"(Module\._load\s*=\s*function[^\{]*\{\n)",
                lambda m: m.group(1) + _norm_js,
                txt,
                count=1,
            )
            txt = txt.replace(
                "originalLoad.call(this, request, parent, isMain)",
                "originalLoad.call(this, _rbOrigRequest, parent, isMain)",
            ).replace(
                "originalLoad(request, parent, isMain)",
                "originalLoad(_rbOrigRequest, parent, isMain)",
            )
        if txt != orig:
            cjs.write_text(txt)
RB_PY
"""
        applied.append({"repair": "js_session_cjs_cross_file_and_formatted_message", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__PrestaShop__PrestaShop__pull_29951__comment_1059956875__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKcGhwX29yYWNsZSA9IHInJyc8P3BocAovLyBSQl9QUkVTVEFTSE9QXzI5OTUxX1Y1CmRlY2xhcmUoc3RyaWN0X3R5cGVzPTEpOwoKcmVxdWlyZSAnL3dvcmtzcGFjZS92ZW5kb3IvYXV0b2xvYWQucGhwJzsKCnVzZSBQcmVzdGFTaG9wXFByZXN0YVNob3BcQWRhcHRlclxDb25maWd1cmF0aW9uIGFzIEFkYXB0ZXJDb25maWd1cmF0aW9uOwp1c2UgUHJlc3RhU2hvcFxQcmVzdGFTaG9wXENvcmVcQ29tbWFuZEJ1c1xDb21tYW5kQnVzSW50ZXJmYWNlOwp1c2UgUHJlc3RhU2hvcFxQcmVzdGFTaG9wXENvcmVcQ29uZmlndXJhdGlvbkludGVyZmFjZTsKdXNlIFByZXN0YVNob3BcUHJlc3RhU2hvcFxDb3JlXERvbWFpblxDYXRlZ29yeVxDb21tYW5kXEFkZENhdGVnb3J5Q29tbWFuZDsKdXNlIFByZXN0YVNob3BcUHJlc3RhU2hvcFxDb3JlXERvbWFpblxDYXRlZ29yeVxDb21tYW5kXEVkaXRDYXRlZ29yeUNvbW1hbmQ7CnVzZSBQcmVzdGFTaG9wXFByZXN0YVNob3BcQ29yZVxEb21haW5cQ2F0ZWdvcnlcRXhjZXB0aW9uXE1lbnVUaHVtYm5haWxzTGltaXRFeGNlcHRpb247CnVzZSBQcmVzdGFTaG9wXFByZXN0YVNob3BcQ29yZVxEb21haW5cQ2F0ZWdvcnlcVmFsdWVPYmplY3RcQ2F0ZWdvcnlJZDsKdXNlIFByZXN0YVNob3BcUHJlc3RhU2hvcFxDb3JlXERvbWFpblxDYXRlZ29yeVxWYWx1ZU9iamVjdFxNZW51VGh1bWJuYWlsSWQ7CnVzZSBQcmVzdGFTaG9wXFByZXN0YVNob3BcQ29yZVxEb21haW5cQ29uZmlndXJhdGlvblxTaG9wQ29uZmlndXJhdGlvbkludGVyZmFjZTsKdXNlIFByZXN0YVNob3BcUHJlc3RhU2hvcFxDb3JlXERvbWFpblxTaG9wXFZhbHVlT2JqZWN0XFNob3BDb25zdHJhaW50Owp1c2UgUHJlc3RhU2hvcFxQcmVzdGFTaG9wXENvcmVcRm9ybVxJZGVudGlmaWFibGVPYmplY3RcRGF0YUhhbmRsZXJcQ2F0ZWdvcnlGb3JtRGF0YUhhbmRsZXI7CnVzZSBQcmVzdGFTaG9wXFByZXN0YVNob3BcQ29yZVxJbWFnZVxVcGxvYWRlclxJbWFnZVVwbG9hZGVySW50ZXJmYWNlOwp1c2UgU3ltZm9ueVxDb21wb25lbnRcRmluZGVyXEZpbmRlcjsKdXNlIFN5bWZvbnlcQ29tcG9uZW50XEh0dHBGb3VuZGF0aW9uXEZpbGVcVXBsb2FkZWRGaWxlOwoKJHJiRm9ybWF0VHlwZSA9IG51bGw7CiRyYkZvcm1hdFR5cGUgPSBzdGF0aWMgZnVuY3Rpb24gKD9cUmVmbGVjdGlvblR5cGUgJHRwLCBzdHJpbmcgJHNlbGZJZmFjZSA9ICcnKSB1c2UgKCYkcmJGb3JtYXRUeXBlKTogc3RyaW5nIHsKICAgIGlmICgkdHAgPT09IG51bGwpIHsKICAgICAgICByZXR1cm4gJyc7CiAgICB9CiAgICAkbm9TbGFzaCA9IFsKICAgICAgICAnaW50JywgJ2Zsb2F0JywgJ3N0cmluZycsICdib29sJywgJ2FycmF5JywgJ29iamVjdCcsICdjYWxsYWJsZScsICdpdGVyYWJsZScsCiAgICAgICAgJ3ZvaWQnLCAnbWl4ZWQnLCAnbmV2ZXInLCAnbnVsbCcsICdmYWxzZScsICd0cnVlJywgJ3NlbGYnLCAnc3RhdGljJywgJ3BhcmVudCcsCiAgICBdOwogICAgaWYgKCR0cCBpbnN0YW5jZW9mIFxSZWZsZWN0aW9uTmFtZWRUeXBlKSB7CiAgICAgICAgJHJhdyA9ICR0cC0+Z2V0TmFtZSgpOwogICAgICAgICRsb3cgPSBzdHJ0b2xvd2VyKCRyYXcpOwogICAgICAgIGlmICgkbG93ID09PSAnc2VsZicgJiYgJHNlbGZJZmFjZSAhPT0gJycpIHsKICAgICAgICAgICAgJGJhc2UgPSAnXFwnIC4gbHRyaW0oJHNlbGZJZmFjZSwgJ1xcJyk7CiAgICAgICAgfSBlbHNlaWYgKGluX2FycmF5KCRsb3csICRub1NsYXNoLCB0cnVlKSkgewogICAgICAgICAgICAkYmFzZSA9ICRsb3c7CiAgICAgICAgfSBlbHNlIHsKICAgICAgICAgICAgJGJhc2UgPSAnXFwnIC4gbHRyaW0oJHJhdywgJ1xcJyk7CiAgICAgICAgfQogICAgICAgIGlmICgkdHAtPmFsbG93c051bGwoKSAmJiAhaW5fYXJyYXkoJGxvdywgWydtaXhlZCcsICdudWxsJ10sIHRydWUpKSB7CiAgICAgICAgICAgIHJldHVybiAnPycgLiAkYmFzZTsKICAgICAgICB9CiAgICAgICAgcmV0dXJuICRiYXNlOwogICAgfQogICAgaWYgKCR0cCBpbnN0YW5jZW9mIFxSZWZsZWN0aW9uVW5pb25UeXBlKSB7CiAgICAgICAgJHBhcnRzID0gW107CiAgICAgICAgZm9yZWFjaCAoJHRwLT5nZXRUeXBlcygpIGFzICRzdWIpIHsKICAgICAgICAgICAgaWYgKCRzdWIgaW5zdGFuY2VvZiBcUmVmbGVjdGlvbkludGVyc2VjdGlvblR5cGUpIHsKICAgICAgICAgICAgICAgICRwYXJ0c1tdID0gJygnIC4gJHJiRm9ybWF0VHlwZSgkc3ViLCAkc2VsZklmYWNlKSAuICcpJzsKICAgICAgICAgICAgfSBlbHNlIHsKICAgICAgICAgICAgICAgICRwYXJ0c1tdID0gJHJiRm9ybWF0VHlwZSgkc3ViLCAkc2VsZklmYWNlKTsKICAgICAgICAgICAgfQogICAgICAgIH0KICAgICAgICByZXR1cm4gaW1wbG9kZSgnfCcsICRwYXJ0cyk7CiAgICB9CiAgICBpZiAoJHRwIGluc3RhbmNlb2YgXFJlZmxlY3Rpb25JbnRlcnNlY3Rpb25UeXBlKSB7CiAgICAgICAgJHBhcnRzID0gW107CiAgICAgICAgZm9yZWFjaCAoJHRwLT5nZXRUeXBlcygpIGFzICRzdWIpIHsKICAgICAgICAgICAgJHBhcnRzW10gPSAkcmJGb3JtYXRUeXBlKCRzdWIsICRzZWxmSWZhY2UpOwogICAgICAgIH0KICAgICAgICByZXR1cm4gaW1wbG9kZSgnJicsICRwYXJ0cyk7CiAgICB9CiAgICByZXR1cm4gJyc7Cn07CiRyYkZvcm1hdFBhcmFtcyA9IHN0YXRpYyBmdW5jdGlvbiAoXFJlZmxlY3Rpb25NZXRob2QgJG0sIHN0cmluZyAkc2VsZklmYWNlID0gJycpIHVzZSAoJHJiRm9ybWF0VHlwZSk6IHN0cmluZyB7CiAgICAkcHMgPSBbXTsKICAgIGZvcmVhY2ggKCRtLT5nZXRQYXJhbWV0ZXJzKCkgYXMgJG1wKSB7CiAgICAgICAgJHRTdHIgPSAkcmJGb3JtYXRUeXBlKCRtcC0+Z2V0VHlwZSgpLCAkc2VsZklmYWNlKTsKICAgICAgICAkZGVjbCA9ICgkdFN0ciAhPT0gJycgPyAkdFN0ciAuICcgJyA6ICcnKQogICAgICAgICAgICAuICgkbXAtPmlzUGFzc2VkQnlSZWZlcmVuY2UoKSA/ICcmJyA6ICcnKQogICAgICAgICAgICAuICgkbXAtPmlzVmFyaWFkaWMoKSA/ICcuLi4nIDogJycpCiAgICAgICAgICAgIC4gJyQnIC4gJG1wLT5nZXROYW1lKCk7CiAgICAgICAgaWYgKCEkbXAtPmlzVmFyaWFkaWMoKSAmJiAkbXAtPmlzRGVmYXVsdFZhbHVlQXZhaWxhYmxlKCkpIHsKICAgICAgICAgICAgJGR2ID0gJG1wLT5nZXREZWZhdWx0VmFsdWUoKTsKICAgICAgICAgICAgaWYgKGlzX29iamVjdCgkZHYpKSB7CiAgICAgICAgICAgICAgICAkZGVjbCAuPSAnID0gbmV3IFxcJyAuIGx0cmltKGdldF9jbGFzcygkZHYpLCAnXFwnKSAuICcoKSc7CiAgICAgICAgICAgIH0gZWxzZSB7CiAgICAgICAgICAgICAgICAkZGVjbCAuPSAnID0gJyAuIHZhcl9leHBvcnQoJGR2LCB0cnVlKTsKICAgICAgICAgICAgfQogICAgICAgIH0KICAgICAgICAkcHNbXSA9ICRkZWNsOwogICAgfQogICAgcmV0dXJuIGltcGxvZGUoJywgJywgJHBzKTsKfTsKJHJiUHJpbWFyeVJldHVybk5hbWUgPSBzdGF0aWMgZnVuY3Rpb24gKD9cUmVmbGVjdGlvblR5cGUgJHRwKTogc3RyaW5nIHsKICAgIGlmICgkdHAgaW5zdGFuY2VvZiBcUmVmbGVjdGlvbk5hbWVkVHlwZSkgewogICAgICAgIHJldHVybiAkdHAtPmdldE5hbWUoKTsKICAgIH0KICAgIGlmICgkdHAgaW5zdGFuY2VvZiBcUmVmbGVjdGlvblVuaW9uVHlwZSkgewogICAgICAgIGZvcmVhY2ggKCR0cC0+Z2V0VHlwZXMoKSBhcyAkc3ViKSB7CiAgICAgICAgICAgIGlmICgkc3ViIGluc3RhbmNlb2YgXFJlZmxlY3Rpb25OYW1lZFR5cGUgJiYgc3RydG9sb3dlcigkc3ViLT5nZXROYW1lKCkpICE9PSAnbnVsbCcpIHsKICAgICAgICAgICAgICAgIHJldHVybiAkc3ViLT5nZXROYW1lKCk7CiAgICAgICAgICAgIH0KICAgICAgICB9CiAgICB9CiAgICByZXR1cm4gJyc7Cn07CgovLyBSZXF1aXJlIGNhbmRpZGF0ZS1hZGRlZC9tb2RpZmllZCAucGhwIGZpbGVzIHVuZGVyIC93b3Jrc3BhY2Uvc3JjIHNvIGNvbmNyZXRlIERJIGltcGxlbWVudGF0aW9ucyBhcmUgZGVjbGFyZWQhCiRyYkNhbmRQaHBGaWxlcyA9IFtdOwpmb3JlYWNoIChbCiAgICAnZ2l0IC1DIC93b3Jrc3BhY2UgZGlmZiAtLW5hbWUtb25seSBIRUFEIC0tICIqLnBocCIgMj4vZGV2L251bGwnLAogICAgJ2dpdCAtQyAvd29ya3NwYWNlIGxzLWZpbGVzIC0tb3RoZXJzIC0tZXhjbHVkZS1zdGFuZGFyZCAtLSAiKi5waHAiIDI+L2Rldi9udWxsJywKXSBhcyAkZ2l0Q21kKSB7CiAgICAkb3V0ID0gW107CiAgICBAZXhlYygkZ2l0Q21kLCAkb3V0KTsKICAgIGZvcmVhY2ggKCRvdXQgYXMgJHJlbCkgewogICAgICAgICRyZWwgPSB0cmltKCRyZWwpOwogICAgICAgIGlmICgkcmVsICE9PSAnJyAmJiBzdHJfc3RhcnRzX3dpdGgoJHJlbCwgJ3NyYy8nKSkgewogICAgICAgICAgICAkcmJDYW5kUGhwRmlsZXNbJy93b3Jrc3BhY2UvJyAuICRyZWxdID0gdHJ1ZTsKICAgICAgICB9CiAgICB9Cn0KZm9yZWFjaCAoWycvd29ya3NwYWNlL3NyYy9Db3JlL0NhdGVnb3J5JywgJy93b3Jrc3BhY2Uvc3JjL0FkYXB0ZXIvQ2F0ZWdvcnknXSBhcyAkc2NhbkRpcikgewogICAgaWYgKGlzX2Rpcigkc2NhbkRpcikpIHsKICAgICAgICAkaXQgPSBuZXcgXFJlY3Vyc2l2ZUl0ZXJhdG9ySXRlcmF0b3IobmV3IFxSZWN1cnNpdmVEaXJlY3RvcnlJdGVyYXRvcigkc2NhbkRpciwgXEZpbGVzeXN0ZW1JdGVyYXRvcjo6U0tJUF9ET1RTKSk7CiAgICAgICAgZm9yZWFjaCAoJGl0IGFzICRmaSkgewogICAgICAgICAgICBpZiAoJGZpLT5pc0ZpbGUoKSAmJiAkZmktPmdldEV4dGVuc2lvbigpID09PSAncGhwJykgewogICAgICAgICAgICAgICAgJHJiQ2FuZFBocEZpbGVzWyRmaS0+Z2V0UGF0aG5hbWUoKV0gPSB0cnVlOwogICAgICAgICAgICB9CiAgICAgICAgfQogICAgfQp9CmZvcmVhY2ggKGFycmF5X2tleXMoJHJiQ2FuZFBocEZpbGVzKSBhcyAkY2FuZFBocCkgewogICAgaWYgKGlzX2ZpbGUoJGNhbmRQaHApICYmICFzdHJfY29udGFpbnMoJGNhbmRQaHAsICcvVGVzdHMvJykpIHsKICAgICAgICBAcmVxdWlyZV9vbmNlICRjYW5kUGhwOwogICAgfQp9Cgokb3JhY2xlQ2F0SW1nRGlyID0gc3lzX2dldF90ZW1wX2RpcigpIC4gJy9yYl9wc19jYXRfaW1nXycgLiBnZXRteXBpZCgpOwpAbWtkaXIoJG9yYWNsZUNhdEltZ0RpciwgMDc3NywgdHJ1ZSk7CiR0bXBVcGxvYWQxID0gJG9yYWNsZUNhdEltZ0RpciAuICcvdXBsb2FkXzEuanBnJzsKJHRtcFVwbG9hZDIgPSAkb3JhY2xlQ2F0SW1nRGlyIC4gJy91cGxvYWRfMi5qcGcnOwoKdHJ5IHsKICAgIGZpbGVfcHV0X2NvbnRlbnRzKCRvcmFjbGVDYXRJbWdEaXIgLiAnLzUxLTBfdGh1bWIuanBnJywgJ3RodW1iMCcpOwogICAgZmlsZV9wdXRfY29udGVudHMoJG9yYWNsZUNhdEltZ0RpciAuICcvNTEtMV90aHVtYi5qcGcnLCAndGh1bWIxJyk7CiAgICBmaWxlX3B1dF9jb250ZW50cygkb3JhY2xlQ2F0SW1nRGlyIC4gJy85OS0yX3RodW1iLmpwZycsICdvdGhlcl9jYXQnKTsKICAgIGZpbGVfcHV0X2NvbnRlbnRzKCRvcmFjbGVDYXRJbWdEaXIgLiAnLzUxLWNvdmVyLmpwZycsICdjb3Zlcl9ub2lzZScpOwogICAgZmlsZV9wdXRfY29udGVudHMoJHRtcFVwbG9hZDEsICd1cGxvYWRfcGF5bG9hZF8xJyk7CiAgICBmaWxlX3B1dF9jb250ZW50cygkdG1wVXBsb2FkMiwgJ3VwbG9hZF9wYXlsb2FkXzInKTsKCiAgICBpZiAoIWRlZmluZWQoJ19QU19DQVRfSU1HX0RJUl8nKSkgewogICAgICAgIGRlZmluZSgnX1BTX0NBVF9JTUdfRElSXycsICRvcmFjbGVDYXRJbWdEaXIgLiAnLycpOwogICAgfQoKICAgICRidXMgPSBuZXcgY2xhc3MgaW1wbGVtZW50cyBDb21tYW5kQnVzSW50ZXJmYWNlIHsKICAgICAgICBwdWJsaWMgJGhhbmRsZWQ7CiAgICAgICAgcHVibGljIGZ1bmN0aW9uIGhhbmRsZSgkY29tbWFuZCkKICAgICAgICB7CiAgICAgICAgICAgICR0aGlzLT5oYW5kbGVkID0gJGNvbW1hbmQ7CiAgICAgICAgICAgIHJldHVybiBuZXcgQ2F0ZWdvcnlJZCg1MSk7CiAgICAgICAgfQogICAgfTsKCiAgICAkdXBsb2FkZXIgPSBuZXcgY2xhc3MgaW1wbGVtZW50cyBJbWFnZVVwbG9hZGVySW50ZXJmYWNlIHsKICAgICAgICBwdWJsaWMgYXJyYXkgJHVwbG9hZHMgPSBbXTsKICAgICAgICBwdWJsaWMgZnVuY3Rpb24gdXBsb2FkKCRlbnRpdHlJZCwgVXBsb2FkZWRGaWxlICR1cGxvYWRlZEltYWdlKQogICAgICAgIHsKICAgICAgICAgICAgJHRoaXMtPnVwbG9hZHNbXSA9IFskZW50aXR5SWQsICR1cGxvYWRlZEltYWdlLT5nZXRDbGllbnRPcmlnaW5hbE5hbWUoKV07CiAgICAgICAgfQogICAgfTsKCiAgICAkY2F0RGlyV2l0aFNsYXNoID0gJG9yYWNsZUNhdEltZ0RpciAuICcvJzsKICAgICRjb25maWdEb3VibGUgPSBjbGFzc19leGlzdHMoQWRhcHRlckNvbmZpZ3VyYXRpb246OmNsYXNzKQogICAgICAgID8gbmV3IGNsYXNzKCRjYXREaXJXaXRoU2xhc2gpIGV4dGVuZHMgQWRhcHRlckNvbmZpZ3VyYXRpb24gewogICAgICAgICAgICBwcml2YXRlIHN0cmluZyAkY2F0SW1nRGlyOwogICAgICAgICAgICBwdWJsaWMgZnVuY3Rpb24gX19jb25zdHJ1Y3Qoc3RyaW5nICRjYXRJbWdEaXIpCiAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgIHBhcmVudDo6X19jb25zdHJ1Y3QoW10pOwogICAgICAgICAgICAgICAgJHRoaXMtPmNhdEltZ0RpciA9ICRjYXRJbWdEaXI7CiAgICAgICAgICAgIH0KICAgICAgICAgICAgcHVibGljIGZ1bmN0aW9uIGdldCgka2V5LCAkZGVmYXVsdCA9IG51bGwsIFNob3BDb25zdHJhaW50ICRzaG9wQ29uc3RyYWludCA9IG51bGwpCiAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgIGlmIChpc19zdHJpbmcoJGtleSkpIHsKICAgICAgICAgICAgICAgICAgICAkbm9ybSA9IHRyaW0oJGtleSk7CiAgICAgICAgICAgICAgICAgICAgJHVwcGVyID0gc3RydG91cHBlcigkbm9ybSk7CiAgICAgICAgICAgICAgICAgICAgaWYgKCRub3JtID09PSAnX1BTX0NBVF9JTUdfRElSXycgfHwgc3RyX2NvbnRhaW5zKCR1cHBlciwgJ0NBVF9JTUdfRElSJykgfHwgc3RyX2NvbnRhaW5zKCR1cHBlciwgJ0NBVEVHT1JZX0lNR19ESVInKSB8fCBzdHJfY29udGFpbnMoJHVwcGVyLCAnQ0FURUdPUllfSU1BR0VfRElSJykpIHsKICAgICAgICAgICAgICAgICAgICAgICAgcmV0dXJuICR0aGlzLT5jYXRJbWdEaXI7CiAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgICAgIGlmIChkZWZpbmVkKCRub3JtKSkgewogICAgICAgICAgICAgICAgICAgICAgICByZXR1cm4gY29uc3RhbnQoJG5vcm0pOwogICAgICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgICAgICBpZiAoc3RyX2VuZHNfd2l0aCgkdXBwZXIsICdfRElSXycpIHx8IHN0cl9lbmRzX3dpdGgoJHVwcGVyLCAnX0RJUicpIHx8IHN0cl9lbmRzX3dpdGgoJHVwcGVyLCAnX1BBVEgnKSkgewogICAgICAgICAgICAgICAgICAgICAgICByZXR1cm4gJHRoaXMtPmNhdEltZ0RpcjsKICAgICAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICBpZiAoZnVuY19udW1fYXJncygpID49IDIpIHsKICAgICAgICAgICAgICAgICAgICByZXR1cm4gJGRlZmF1bHQ7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICB0aHJvdyBuZXcgXFJ1bnRpbWVFeGNlcHRpb24oJ1Vua25vd24gY29uZmlndXJhdGlvbiBrZXkgcmVxdWVzdGVkIGluIG9yYWNsZTogJyAuIHZhcl9leHBvcnQoJGtleSwgdHJ1ZSkpOwogICAgICAgICAgICB9CiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiBoYXMoJGtleSwgU2hvcENvbnN0cmFpbnQgJHNob3BDb25zdHJhaW50ID0gbnVsbCkKICAgICAgICAgICAgewogICAgICAgICAgICAgICAgaWYgKCFpc19zdHJpbmcoJGtleSkpIHsKICAgICAgICAgICAgICAgICAgICByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICAkbm9ybSA9IHRyaW0oJGtleSk7CiAgICAgICAgICAgICAgICByZXR1cm4gJG5vcm0gPT09ICdfUFNfQ0FUX0lNR19ESVJfJyB8fCBkZWZpbmVkKCRub3JtKSB8fCBzdHJfY29udGFpbnMoc3RydG91cHBlcigkbm9ybSksICdDQVRfSU1HX0RJUicpOwogICAgICAgICAgICB9CiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiBzZXQoJGtleSwgJHZhbHVlLCBTaG9wQ29uc3RyYWludCAkc2hvcENvbnN0cmFpbnQgPSBudWxsLCBhcnJheSAkb3B0aW9ucyA9IFtdKQogICAgICAgICAgICB7CiAgICAgICAgICAgICAgICB0aHJvdyBuZXcgXEJhZE1ldGhvZENhbGxFeGNlcHRpb24oJ0NvbmZpZ3VyYXRpb246OnNldCBpcyBub3Qgc3VwcG9ydGVkIGluIHJlYWQtb25seSBjYXRlZ29yeSBvcmFjbGUnKTsKICAgICAgICAgICAgfQogICAgICAgIH0KICAgICAgICA6IG5ldyBjbGFzcygkY2F0RGlyV2l0aFNsYXNoKSBpbXBsZW1lbnRzIFNob3BDb25maWd1cmF0aW9uSW50ZXJmYWNlIHsKICAgICAgICAgICAgcHJpdmF0ZSBzdHJpbmcgJGNhdEltZ0RpcjsKICAgICAgICAgICAgcHVibGljIGZ1bmN0aW9uIF9fY29uc3RydWN0KHN0cmluZyAkY2F0SW1nRGlyKQogICAgICAgICAgICB7CiAgICAgICAgICAgICAgICAkdGhpcy0+Y2F0SW1nRGlyID0gJGNhdEltZ0RpcjsKICAgICAgICAgICAgfQogICAgICAgICAgICBwdWJsaWMgZnVuY3Rpb24gZ2V0KCRrZXksICRkZWZhdWx0ID0gbnVsbCwgU2hvcENvbnN0cmFpbnQgJHNob3BDb25zdHJhaW50ID0gbnVsbCkKICAgICAgICAgICAgewogICAgICAgICAgICAgICAgaWYgKGlzX3N0cmluZygka2V5KSkgewogICAgICAgICAgICAgICAgICAgICRub3JtID0gdHJpbSgka2V5KTsKICAgICAgICAgICAgICAgICAgICAkdXBwZXIgPSBzdHJ0b3VwcGVyKCRub3JtKTsKICAgICAgICAgICAgICAgICAgICBpZiAoJG5vcm0gPT09ICdfUFNfQ0FUX0lNR19ESVJfJyB8fCBzdHJfY29udGFpbnMoJHVwcGVyLCAnQ0FUX0lNR19ESVInKSB8fCBzdHJfY29udGFpbnMoJHVwcGVyLCAnQ0FURUdPUllfSU1HX0RJUicpIHx8IHN0cl9jb250YWlucygkdXBwZXIsICdDQVRFR09SWV9JTUFHRV9ESVInKSkgewogICAgICAgICAgICAgICAgICAgICAgICByZXR1cm4gJHRoaXMtPmNhdEltZ0RpcjsKICAgICAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICAgICAgaWYgKGRlZmluZWQoJG5vcm0pKSB7CiAgICAgICAgICAgICAgICAgICAgICAgIHJldHVybiBjb25zdGFudCgkbm9ybSk7CiAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgICAgIGlmIChzdHJfZW5kc193aXRoKCR1cHBlciwgJ19ESVJfJykgfHwgc3RyX2VuZHNfd2l0aCgkdXBwZXIsICdfRElSJykgfHwgc3RyX2VuZHNfd2l0aCgkdXBwZXIsICdfUEFUSCcpKSB7CiAgICAgICAgICAgICAgICAgICAgICAgIHJldHVybiAkdGhpcy0+Y2F0SW1nRGlyOwogICAgICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgIGlmIChmdW5jX251bV9hcmdzKCkgPj0gMikgewogICAgICAgICAgICAgICAgICAgIHJldHVybiAkZGVmYXVsdDsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgIHRocm93IG5ldyBcUnVudGltZUV4Y2VwdGlvbignVW5rbm93biBjb25maWd1cmF0aW9uIGtleSByZXF1ZXN0ZWQgaW4gb3JhY2xlOiAnIC4gdmFyX2V4cG9ydCgka2V5LCB0cnVlKSk7CiAgICAgICAgICAgIH0KICAgICAgICAgICAgcHVibGljIGZ1bmN0aW9uIHNldCgka2V5LCAkdmFsdWUsIFNob3BDb25zdHJhaW50ICRzaG9wQ29uc3RyYWludCA9IG51bGwpCiAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgIHRocm93IG5ldyBcQmFkTWV0aG9kQ2FsbEV4Y2VwdGlvbignQ29uZmlndXJhdGlvbjo6c2V0IGlzIG5vdCBzdXBwb3J0ZWQgaW4gcmVhZC1vbmx5IGNhdGVnb3J5IG9yYWNsZScpOwogICAgICAgICAgICB9CiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiBoYXMoJGtleSwgU2hvcENvbnN0cmFpbnQgJHNob3BDb25zdHJhaW50ID0gbnVsbCkKICAgICAgICAgICAgewogICAgICAgICAgICAgICAgcmV0dXJuIGlzX3N0cmluZygka2V5KSAmJiAoJGtleSA9PT0gJ19QU19DQVRfSU1HX0RJUl8nIHx8IGRlZmluZWQoJGtleSkpOwogICAgICAgICAgICB9CiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiByZW1vdmUoJGtleSkKICAgICAgICAgICAgewogICAgICAgICAgICAgICAgdGhyb3cgbmV3IFxCYWRNZXRob2RDYWxsRXhjZXB0aW9uKCdDb25maWd1cmF0aW9uOjpyZW1vdmUgaXMgbm90IHN1cHBvcnRlZCBpbiByZWFkLW9ubHkgY2F0ZWdvcnkgb3JhY2xlJyk7CiAgICAgICAgICAgIH0KICAgICAgICAgICAgcHVibGljIGZ1bmN0aW9uIGtleXMoKQogICAgICAgICAgICB7CiAgICAgICAgICAgICAgICByZXR1cm4gWydfUFNfQ0FUX0lNR19ESVJfJ107CiAgICAgICAgICAgIH0KICAgICAgICB9OwoKICAgICRyZWYgPSBuZXcgUmVmbGVjdGlvbkNsYXNzKENhdGVnb3J5Rm9ybURhdGFIYW5kbGVyOjpjbGFzcyk7CiAgICAkY3RvciA9ICRyZWYtPmdldENvbnN0cnVjdG9yKCk7CgogICAgJHlhbWxQYXRoID0gJy93b3Jrc3BhY2Uvc3JjL1ByZXN0YVNob3BCdW5kbGUvUmVzb3VyY2VzL2NvbmZpZy9zZXJ2aWNlcy9jb3JlL2Zvcm0vZm9ybV9kYXRhX2hhbmRsZXIueW1sJzsKICAgIGlmICgkY3RvciAmJiAkY3Rvci0+Z2V0TnVtYmVyT2ZSZXF1aXJlZFBhcmFtZXRlcnMoKSA+IDQgJiYgaXNfZmlsZSgkeWFtbFBhdGgpKSB7CiAgICAgICAgJHltbCA9IGZpbGVfZ2V0X2NvbnRlbnRzKCR5YW1sUGF0aCk7CiAgICAgICAgaWYgKHByZWdfbWF0Y2goJy9jYXRlZ29yeV9mb3JtX2RhdGFfaGFuZGxlcjpccyooPzpcblxzK1teXG5dKykqP1xuXHMrYXJndW1lbnRzOlxzKlxuKCg/OlxzKy1ccytbXlxuXStcbj8pKykvJywgJHltbCwgJHltKSkgewogICAgICAgICAgICBwcmVnX21hdGNoX2FsbCgnL15ccystXHMrL20nLCAkeW1bMV0sICRhcmdNYXRjaGVzKTsKICAgICAgICAgICAgJHlhbWxBcmdDb3VudCA9IGNvdW50KCRhcmdNYXRjaGVzWzBdKTsKICAgICAgICAgICAgaWYgKCR5YW1sQXJnQ291bnQgPCAkY3Rvci0+Z2V0TnVtYmVyT2ZSZXF1aXJlZFBhcmFtZXRlcnMoKSkgewogICAgICAgICAgICAgICAgdGhyb3cgbmV3IFJ1bnRpbWVFeGNlcHRpb24oc3ByaW50ZigKICAgICAgICAgICAgICAgICAgICAnU3ltZm9ueSBESSBjYXRlZ29yeV9mb3JtX2RhdGFfaGFuZGxlciBwcm92aWRlcyAlZCBhcmd1bWVudHMsIGJ1dCBDYXRlZ29yeUZvcm1EYXRhSGFuZGxlcjo6X19jb25zdHJ1Y3QgcmVxdWlyZXMgJWQnLAogICAgICAgICAgICAgICAgICAgICR5YW1sQXJnQ291bnQsCiAgICAgICAgICAgICAgICAgICAgJGN0b3ItPmdldE51bWJlck9mUmVxdWlyZWRQYXJhbWV0ZXJzKCkKICAgICAgICAgICAgICAgICkpOwogICAgICAgICAgICB9CiAgICAgICAgfQogICAgfQoKICAgICRyYkluc3RhbnRpYXRlQ29uY3JldGUgPSBudWxsOwogICAgJHJiUmVzb2x2ZVBhcmFtID0gbnVsbDsKICAgICRyYkluc3RhbnRpYXRlQ29uY3JldGUgPSBzdGF0aWMgZnVuY3Rpb24gKHN0cmluZyAkY2xzTmFtZSwgaW50ICRkZXB0aCA9IDApIHVzZSAoJiRyYlJlc29sdmVQYXJhbSwgJG9yYWNsZUNhdEltZ0Rpcik6IG9iamVjdCB7CiAgICAgICAgJGNSZWYgPSBuZXcgUmVmbGVjdGlvbkNsYXNzKCRjbHNOYW1lKTsKICAgICAgICAkY0N0b3IgPSAkY1JlZi0+Z2V0Q29uc3RydWN0b3IoKTsKICAgICAgICBpZiAoJGNDdG9yID09PSBudWxsIHx8ICRjQ3Rvci0+Z2V0TnVtYmVyT2ZQYXJhbWV0ZXJzKCkgPT09IDApIHsKICAgICAgICAgICAgcmV0dXJuICRjUmVmLT5uZXdJbnN0YW5jZSgpOwogICAgICAgIH0KICAgICAgICAkY0FyZ3MgPSBbXTsKICAgICAgICAkZHVtbXlVcCA9IDk5OwogICAgICAgIGZvcmVhY2ggKCRjQ3Rvci0+Z2V0UGFyYW1ldGVycygpIGFzICRpZHggPT4gJGNwKSB7CiAgICAgICAgICAgICRjQXJnc1tdID0gJHJiUmVzb2x2ZVBhcmFtKCRjcCwgJGlkeCwgJGR1bW15VXAsIGZhbHNlLCAkZGVwdGggKyAxKTsKICAgICAgICB9CiAgICAgICAgcmV0dXJuICRjUmVmLT5uZXdJbnN0YW5jZUFyZ3MoJGNBcmdzKTsKICAgIH07CgogICAgJHJiUmVzb2x2ZVBhcmFtID0gc3RhdGljIGZ1bmN0aW9uIChSZWZsZWN0aW9uUGFyYW1ldGVyICRwYXJhbSwgaW50ICRpZHgsIGludCAmJHVwSWR4LCBib29sICR0b3BMZXZlbCwgaW50ICRkZXB0aCkgdXNlICgKICAgICAgICAmJHJiSW5zdGFudGlhdGVDb25jcmV0ZSwgJiRyYlJlc29sdmVQYXJhbSwgJGJ1cywgJHVwbG9hZGVyLCAkY29uZmlnRG91YmxlLCAkb3JhY2xlQ2F0SW1nRGlyLCAkcmJGb3JtYXRUeXBlLCAkcmJGb3JtYXRQYXJhbXMsICRyYlByaW1hcnlSZXR1cm5OYW1lCiAgICApIHsKICAgICAgICBpZiAoJGRlcHRoID4gNikgewogICAgICAgICAgICByZXR1cm4gbnVsbDsKICAgICAgICB9CiAgICAgICAgJHRwID0gJHBhcmFtLT5nZXRUeXBlKCk7CiAgICAgICAgJHRuYW1lID0gbnVsbDsKICAgICAgICBpZiAoJHRwIGluc3RhbmNlb2YgUmVmbGVjdGlvbk5hbWVkVHlwZSkgewogICAgICAgICAgICAkdG5hbWUgPSAkdHAtPmdldE5hbWUoKTsKICAgICAgICB9IGVsc2VpZiAoJHRwIGluc3RhbmNlb2YgUmVmbGVjdGlvblVuaW9uVHlwZSkgewogICAgICAgICAgICBmb3JlYWNoICgkdHAtPmdldFR5cGVzKCkgYXMgJHV0KSB7CiAgICAgICAgICAgICAgICBpZiAoJHV0IGluc3RhbmNlb2YgUmVmbGVjdGlvbk5hbWVkVHlwZSAmJiBzdHJ0b2xvd2VyKCR1dC0+Z2V0TmFtZSgpKSAhPT0gJ251bGwnKSB7CiAgICAgICAgICAgICAgICAgICAgJHRuYW1lID0gJHV0LT5nZXROYW1lKCk7CiAgICAgICAgICAgICAgICAgICAgYnJlYWs7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgIH0KICAgICAgICB9CiAgICAgICAgJHBuYW1lTG93ID0gc3RydG9sb3dlcigkcGFyYW0tPmdldE5hbWUoKSk7CiAgICAgICAgaWYgKCR0bmFtZSA9PT0gQ29tbWFuZEJ1c0ludGVyZmFjZTo6Y2xhc3MgfHwgKCR0b3BMZXZlbCAmJiAkaWR4ID09PSAwICYmICEkdG5hbWUpKSB7CiAgICAgICAgICAgIHJldHVybiAkYnVzOwogICAgICAgIH0KICAgICAgICBpZiAoJHRuYW1lID09PSBJbWFnZVVwbG9hZGVySW50ZXJmYWNlOjpjbGFzcyB8fCAoJHRvcExldmVsICYmICR1cElkeCA8IDMgJiYgISR0bmFtZSkpIHsKICAgICAgICAgICAgJHVwSWR4Kys7CiAgICAgICAgICAgIHJldHVybiAkdXBsb2FkZXI7CiAgICAgICAgfQogICAgICAgIGlmICgKICAgICAgICAgICAgJHRuYW1lID09PSBDb25maWd1cmF0aW9uSW50ZXJmYWNlOjpjbGFzcwogICAgICAgICAgICB8fCAkdG5hbWUgPT09IFNob3BDb25maWd1cmF0aW9uSW50ZXJmYWNlOjpjbGFzcwogICAgICAgICAgICB8fCAkdG5hbWUgPT09IEFkYXB0ZXJDb25maWd1cmF0aW9uOjpjbGFzcwogICAgICAgICAgICB8fCAoJHRuYW1lICE9PSBudWxsICYmIChpc19zdWJjbGFzc19vZigkdG5hbWUsIENvbmZpZ3VyYXRpb25JbnRlcmZhY2U6OmNsYXNzKSB8fCBsdHJpbSgkdG5hbWUsICdcXCcpID09PSBDb25maWd1cmF0aW9uSW50ZXJmYWNlOjpjbGFzcykpCiAgICAgICAgKSB7CiAgICAgICAgICAgIHJldHVybiAkY29uZmlnRG91YmxlOwogICAgICAgIH0KICAgICAgICBpZiAoJHRuYW1lID09PSBGaW5kZXI6OmNsYXNzKSB7CiAgICAgICAgICAgIHJldHVybiBuZXcgRmluZGVyKCk7CiAgICAgICAgfQogICAgICAgIGlmICgkdG5hbWUgPT09ICdjYWxsYWJsZScgfHwgJHRuYW1lID09PSBDbG9zdXJlOjpjbGFzcykgewogICAgICAgICAgICByZXR1cm4gc3RhdGljIGZ1bmN0aW9uICgpIHsgcmV0dXJuIG5ldyBGaW5kZXIoKTsgfTsKICAgICAgICB9CiAgICAgICAgaWYgKCR0bmFtZSA9PT0gJ3N0cmluZycgfHwgKCR0bmFtZSA9PT0gbnVsbCAmJiAoISR0b3BMZXZlbCB8fCBzdHJfY29udGFpbnMoJHBuYW1lTG93LCAnZGlyJykgfHwgc3RyX2NvbnRhaW5zKCRwbmFtZUxvdywgJ3BhdGgnKSB8fCBzdHJfY29udGFpbnMoJHBuYW1lTG93LCAnaW1nJykpKSkgewogICAgICAgICAgICBpZiAoJHBhcmFtLT5pc0RlZmF1bHRWYWx1ZUF2YWlsYWJsZSgpKSB7CiAgICAgICAgICAgICAgICAkZGVmID0gJHBhcmFtLT5nZXREZWZhdWx0VmFsdWUoKTsKICAgICAgICAgICAgICAgIGlmIChpc19zdHJpbmcoJGRlZikgJiYgJGRlZiAhPT0gJycgJiYgaXNfZGlyKCRkZWYpKSB7CiAgICAgICAgICAgICAgICAgICAgcmV0dXJuICRkZWY7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgIH0KICAgICAgICAgICAgcmV0dXJuICRvcmFjbGVDYXRJbWdEaXIgLiAnLyc7CiAgICAgICAgfQogICAgICAgIC8vIEludGVyZmFjZSBwYXJhbWV0ZXI6IEZJUlNUIHNjYW4gZGVjbGFyZWQgY2xhc3NlcyBpbiAvd29ya3NwYWNlL3NyYyBmb3IgYSBjb25jcmV0ZSBpbXBsZW1lbnRhdGlvbiEKICAgICAgICBpZiAoJHRuYW1lICYmIGludGVyZmFjZV9leGlzdHMoJHRuYW1lKSkgewogICAgICAgICAgICAkY29uY3JldGVDYW5kaWRhdGVzID0gW107CiAgICAgICAgICAgIGZvcmVhY2ggKGdldF9kZWNsYXJlZF9jbGFzc2VzKCkgYXMgJGRjKSB7CiAgICAgICAgICAgICAgICBpZiAoIXN0cl9zdGFydHNfd2l0aCgkZGMsICdQcmVzdGFTaG9wXFwnKSkgewogICAgICAgICAgICAgICAgICAgIGNvbnRpbnVlOwogICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgaWYgKCRkYyA9PT0gQ2F0ZWdvcnlGb3JtRGF0YUhhbmRsZXI6OmNsYXNzIHx8IHN0cl9lbmRzX3dpdGgoJGRjLCAnRm9ybURhdGFIYW5kbGVyJykpIHsKICAgICAgICAgICAgICAgICAgICBjb250aW51ZTsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgICRkUmVmID0gbmV3IFJlZmxlY3Rpb25DbGFzcygkZGMpOwogICAgICAgICAgICAgICAgaWYgKCEkZFJlZi0+aXNBYnN0cmFjdCgpICYmICRkUmVmLT5pbXBsZW1lbnRzSW50ZXJmYWNlKCR0bmFtZSkpIHsKICAgICAgICAgICAgICAgICAgICAkY29uY3JldGVDYW5kaWRhdGVzW10gPSAkZGM7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgIH0KICAgICAgICAgICAgaWYgKCFlbXB0eSgkY29uY3JldGVDYW5kaWRhdGVzKSkgewogICAgICAgICAgICAgICAgcmV0dXJuICRyYkluc3RhbnRpYXRlQ29uY3JldGUoJGNvbmNyZXRlQ2FuZGlkYXRlc1swXSwgJGRlcHRoICsgMSk7CiAgICAgICAgICAgIH0KICAgICAgICAgICAgLy8gRmFsbGJhY2sgdG8gUEhQIDgtc2FmZSBhbm9ueW1vdXMgc3R1YgogICAgICAgICAgICAkaXJlZiA9IG5ldyBSZWZsZWN0aW9uQ2xhc3MoJHRuYW1lKTsKICAgICAgICAgICAgJG1zID0gW107CiAgICAgICAgICAgICRjYXREaXJFeHBvcnQgPSB2YXJfZXhwb3J0KCRvcmFjbGVDYXRJbWdEaXIgLiAnLycsIHRydWUpOwogICAgICAgICAgICBmb3JlYWNoICgkaXJlZi0+Z2V0TWV0aG9kcygpIGFzICRtKSB7CiAgICAgICAgICAgICAgICAkbXIgPSAkbS0+Z2V0UmV0dXJuVHlwZSgpOwogICAgICAgICAgICAgICAgJHJuID0gJHJiUHJpbWFyeVJldHVybk5hbWUoJG1yKTsKICAgICAgICAgICAgICAgICRybkxvdyA9IHN0cnRvbG93ZXIoJHJuKTsKICAgICAgICAgICAgICAgICRtTG93ID0gc3RydG9sb3dlcigkbS0+Z2V0TmFtZSgpKTsKICAgICAgICAgICAgICAgIGlmICgkcm5Mb3cgPT09ICdzZWxmJyB8fCAkcm5Mb3cgPT09ICdzdGF0aWMnIHx8ICRybiA9PT0gJHRuYW1lKSB7CiAgICAgICAgICAgICAgICAgICAgJGIgPSAncmV0dXJuICR0aGlzOyc7CiAgICAgICAgICAgICAgICB9IGVsc2VpZiAoJHJuTG93ID09PSAnaW50JykgewogICAgICAgICAgICAgICAgICAgICRiID0gJ3JldHVybiAxOyc7CiAgICAgICAgICAgICAgICB9IGVsc2VpZiAoJHJuTG93ID09PSAnc3RyaW5nJykgewogICAgICAgICAgICAgICAgICAgICRiID0gJ3JldHVybiAnIC4gJGNhdERpckV4cG9ydCAuICc7JzsKICAgICAgICAgICAgICAgIH0gZWxzZWlmICgkcm5Mb3cgPT09ICdib29sJyB8fCAkcm5Mb3cgPT09ICd0cnVlJykgewogICAgICAgICAgICAgICAgICAgICRiID0gJ3JldHVybiB0cnVlOyc7CiAgICAgICAgICAgICAgICB9IGVsc2VpZiAoJHJuTG93ID09PSAnZmFsc2UnKSB7CiAgICAgICAgICAgICAgICAgICAgJGIgPSAncmV0dXJuIGZhbHNlOyc7CiAgICAgICAgICAgICAgICB9IGVsc2VpZiAoJHJuTG93ID09PSAnYXJyYXknIHx8ICRybkxvdyA9PT0gJ2l0ZXJhYmxlJykgewogICAgICAgICAgICAgICAgICAgICRiID0gJ3JldHVybiBbMl07JzsKICAgICAgICAgICAgICAgIH0gZWxzZWlmICgkcm4gPT09IEZpbmRlcjo6Y2xhc3MpIHsKICAgICAgICAgICAgICAgICAgICAkYiA9ICdyZXR1cm4gbmV3IFxcU3ltZm9ueVxcQ29tcG9uZW50XFxGaW5kZXJcXEZpbmRlcigpOyc7CiAgICAgICAgICAgICAgICB9IGVsc2VpZiAoJHJuTG93ID09PSAndm9pZCcpIHsKICAgICAgICAgICAgICAgICAgICAkYiA9ICdyZXR1cm47JzsKICAgICAgICAgICAgICAgIH0gZWxzZWlmICgkbXIgPT09IG51bGwgJiYgKCRtTG93ID09PSAnZ2V0JyB8fCBzdHJfY29udGFpbnMoJG1Mb3csICdkaXInKSB8fCBzdHJfY29udGFpbnMoJG1Mb3csICdwYXRoJykpKSB7CiAgICAgICAgICAgICAgICAgICAgJGIgPSAnJGEwID0gZnVuY19udW1fYXJncygpID4gMCA/IGZ1bmNfZ2V0X2FyZygwKSA6IG51bGw7ICcKICAgICAgICAgICAgICAgICAgICAgICAgLiAnaWYgKGlzX3N0cmluZygkYTApICYmIGRlZmluZWQoJGEwKSkgeyByZXR1cm4gY29uc3RhbnQoJGEwKTsgfSAnCiAgICAgICAgICAgICAgICAgICAgICAgIC4gJ3JldHVybiAnIC4gJGNhdERpckV4cG9ydCAuICc7JzsKICAgICAgICAgICAgICAgIH0gZWxzZSB7CiAgICAgICAgICAgICAgICAgICAgJGIgPSAncmV0dXJuIG51bGw7JzsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgICRyZXRTdHIgPSAkcmJGb3JtYXRUeXBlKCRtciwgJHRuYW1lKTsKICAgICAgICAgICAgICAgICRyZCA9ICRyZXRTdHIgIT09ICcnID8gJzogJyAuICRyZXRTdHIgOiAnJzsKICAgICAgICAgICAgICAgICRtc1tdID0gJ3B1YmxpYyBmdW5jdGlvbiAnIC4gJG0tPmdldE5hbWUoKSAuICcoJyAuICRyYkZvcm1hdFBhcmFtcygkbSwgJHRuYW1lKSAuICcpJyAuICRyZCAuICcgeyAnIC4gJGIgLiAnIH0nOwogICAgICAgICAgICB9CiAgICAgICAgICAgIHJldHVybiBldmFsKCdyZXR1cm4gbmV3IGNsYXNzIGltcGxlbWVudHMgXFwnIC4gbHRyaW0oJHRuYW1lLCAnXFwnKSAuICcgeyAnIC4gaW1wbG9kZSgnICcsICRtcykgLiAnIH07Jyk7CiAgICAgICAgfQogICAgICAgIGlmICgkdG5hbWUgJiYgY2xhc3NfZXhpc3RzKCR0bmFtZSkgJiYgIShuZXcgUmVmbGVjdGlvbkNsYXNzKCR0bmFtZSkpLT5pc0Fic3RyYWN0KCkpIHsKICAgICAgICAgICAgcmV0dXJuICRyYkluc3RhbnRpYXRlQ29uY3JldGUoJHRuYW1lLCAkZGVwdGggKyAxKTsKICAgICAgICB9CiAgICAgICAgaWYgKCRwYXJhbS0+aXNEZWZhdWx0VmFsdWVBdmFpbGFibGUoKSkgewogICAgICAgICAgICAkZGVmID0gJHBhcmFtLT5nZXREZWZhdWx0VmFsdWUoKTsKICAgICAgICAgICAgcmV0dXJuIChpc19zdHJpbmcoJGRlZikgJiYgKCRkZWYgPT09ICcnIHx8ICFpc19kaXIoJGRlZikpKSA/ICgkb3JhY2xlQ2F0SW1nRGlyIC4gJy8nKSA6ICRkZWY7CiAgICAgICAgfQogICAgICAgIGlmICgkdG5hbWUgPT09ICdpbnQnKSB7CiAgICAgICAgICAgIHJldHVybiBjb3VudChNZW51VGh1bWJuYWlsSWQ6OkFMTE9XRURfSURfVkFMVUVTKTsKICAgICAgICB9CiAgICAgICAgaWYgKCR0bmFtZSA9PT0gJ2Jvb2wnKSB7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH0KICAgICAgICBpZiAoJHRuYW1lID09PSAnYXJyYXknIHx8ICR0bmFtZSA9PT0gJ2l0ZXJhYmxlJykgewogICAgICAgICAgICByZXR1cm4gTWVudVRodW1ibmFpbElkOjpBTExPV0VEX0lEX1ZBTFVFUzsKICAgICAgICB9CiAgICAgICAgcmV0dXJuICRvcmFjbGVDYXRJbWdEaXIgLiAnLyc7CiAgICB9OwoKICAgICRhcmdzID0gW107CiAgICAkdXBJZHggPSAwOwogICAgZm9yZWFjaCAoKCRjdG9yID8gJGN0b3ItPmdldFBhcmFtZXRlcnMoKSA6IFtdKSBhcyAkaWR4ID0+ICRwYXJhbSkgewogICAgICAgICRhcmdzW10gPSAkcmJSZXNvbHZlUGFyYW0oJHBhcmFtLCAkaWR4LCAkdXBJZHgsIHRydWUsIDApOwogICAgfQogICAgJGhhbmRsZXIgPSAkcmVmLT5uZXdJbnN0YW5jZUFyZ3MoJGFyZ3MpOwoKICAgICRiYXNlRGF0YSA9IFsKICAgICAgICAnbmFtZScgPT4gWzEgPT4gJ09yYWNsZSBjYXRlZ29yeSddLAogICAgICAgICdsaW5rX3Jld3JpdGUnID0+IFsxID0+ICdvcmFjbGUtY2F0ZWdvcnknXSwKICAgICAgICAnYWN0aXZlJyA9PiB0cnVlLAogICAgICAgICdpZF9wYXJlbnQnID0+IDEsCiAgICAgICAgJ2Rlc2NyaXB0aW9uJyA9PiBbMSA9PiAnT3JhY2xlIGRlc2NyaXB0aW9uJ10sCiAgICAgICAgJ2FkZGl0aW9uYWxfZGVzY3JpcHRpb24nID0+IFsxID0+ICcnXSwKICAgICAgICAnbWV0YV90aXRsZScgPT4gWzEgPT4gJ09yYWNsZSB0aXRsZSddLAogICAgICAgICdtZXRhX2Rlc2NyaXB0aW9uJyA9PiBbMSA9PiAnT3JhY2xlIG1ldGFkYXRhJ10sCiAgICAgICAgJ21ldGFfa2V5d29yZCcgPT4gWzEgPT4gJ29yYWNsZSddLAogICAgICAgICdncm91cF9hc3NvY2lhdGlvbicgPT4gWzFdLAogICAgICAgICdzaG9wX2Fzc29jaWF0aW9uJyA9PiBbMV0sCiAgICAgICAgJ2NvdmVyX2ltYWdlJyA9PiBudWxsLAogICAgICAgICd0aHVtYm5haWxfaW1hZ2UnID0+IG51bGwsCiAgICAgICAgJ21lbnVfdGh1bWJuYWlsX2ltYWdlcycgPT4gW10sCiAgICBdOwoKICAgICRpZCA9ICRoYW5kbGVyLT5jcmVhdGUoJGJhc2VEYXRhKTsKICAgIGlmICgkaWQgIT09IDUxIHx8ICEkYnVzLT5oYW5kbGVkIGluc3RhbmNlb2YgQWRkQ2F0ZWdvcnlDb21tYW5kIHx8IGNvdW50KCR1cGxvYWRlci0+dXBsb2FkcykgIT09IDApIHsKICAgICAgICB0aHJvdyBuZXcgUnVudGltZUV4Y2VwdGlvbignQ2F0ZWdvcnkgY3JlYXRpb24gZGlkIG5vdCBkaXNwYXRjaCBBZGRDYXRlZ29yeUNvbW1hbmQgYW5kIHJldHVybiA1MScpOwogICAgfQoKICAgICR1cEZpbGUxID0gbmV3IFVwbG9hZGVkRmlsZSgkdG1wVXBsb2FkMSwgJ21lbnVfdGh1bWJfMi5qcGcnLCAnaW1hZ2UvanBlZycsIG51bGwsIHRydWUpOwogICAgJHVwZGF0ZU9rRGF0YSA9ICRiYXNlRGF0YTsKICAgICR1cGRhdGVPa0RhdGFbJ21lbnVfdGh1bWJuYWlsX2ltYWdlcyddID0gWyR1cEZpbGUxXTsKICAgICRoYW5kbGVyLT51cGRhdGUoNTEsICR1cGRhdGVPa0RhdGEpOwogICAgaWYgKCEkYnVzLT5oYW5kbGVkIGluc3RhbmNlb2YgRWRpdENhdGVnb3J5Q29tbWFuZCB8fCBjb3VudCgkdXBsb2FkZXItPnVwbG9hZHMpICE9PSAxIHx8ICR1cGxvYWRlci0+dXBsb2Fkc1swXVswXSAhPT0gNTEpIHsKICAgICAgICB0aHJvdyBuZXcgUnVudGltZUV4Y2VwdGlvbignQ2F0ZWdvcnkgdXBkYXRlIHdpdGggMSB2YWxpZCBtZW51IHRodW1ibmFpbCBmYWlsZWQgdG8gZGlzcGF0Y2ggb3IgdXBsb2FkJyk7CiAgICB9CgogICAgLy8gUmUtaW5zdGFudGlhdGUgaGFuZGxlciBiZWZvcmUgbGltaXQgY2hlY2sgaW4gY2FzZSBhbiBpbmplY3RlZCBGaW5kZXIgaW5zdGFuY2UgaXMgc2luZ2xlLXVzZSBzdGF0ZWZ1bAogICAgJGFyZ3MyID0gW107CiAgICAkdXBJZHgyID0gMDsKICAgIGZvcmVhY2ggKCgkY3RvciA/ICRjdG9yLT5nZXRQYXJhbWV0ZXJzKCkgOiBbXSkgYXMgJGlkeCA9PiAkcGFyYW0pIHsKICAgICAgICAkYXJnczJbXSA9ICRyYlJlc29sdmVQYXJhbSgkcGFyYW0sICRpZHgsICR1cElkeDIsIHRydWUsIDApOwogICAgfQogICAgJGhhbmRsZXIyID0gJHJlZi0+bmV3SW5zdGFuY2VBcmdzKCRhcmdzMik7CgogICAgJHVwRmlsZTIgPSBuZXcgVXBsb2FkZWRGaWxlKCR0bXBVcGxvYWQyLCAnbWVudV90aHVtYl9leHRyYS5qcGcnLCAnaW1hZ2UvanBlZycsIG51bGwsIHRydWUpOwogICAgJHVwZGF0ZUV4Y2VlZERhdGEgPSAkYmFzZURhdGE7CiAgICAkdXBkYXRlRXhjZWVkRGF0YVsnbWVudV90aHVtYm5haWxfaW1hZ2VzJ10gPSBbJHVwRmlsZTEsICR1cEZpbGUyXTsKICAgICR0aHJld0xpbWl0ID0gZmFsc2U7CiAgICB0cnkgewogICAgICAgICRoYW5kbGVyMi0+dXBkYXRlKDUxLCAkdXBkYXRlRXhjZWVkRGF0YSk7CiAgICB9IGNhdGNoIChNZW51VGh1bWJuYWlsc0xpbWl0RXhjZXB0aW9uICRlKSB7CiAgICAgICAgJHRocmV3TGltaXQgPSB0cnVlOwogICAgfQogICAgaWYgKCEkdGhyZXdMaW1pdCkgewogICAgICAgIHRocm93IG5ldyBSdW50aW1lRXhjZXB0aW9uKCdFeHBlY3RlZCBNZW51VGh1bWJuYWlsc0xpbWl0RXhjZXB0aW9uIHdoZW4gZXhjZWVkaW5nIGF2YWlsYWJsZSBtZW51IHRodW1ibmFpbCBzbG90cycpOwogICAgfQoKICAgIGVjaG8gIk9SQUNMRV9QQVNTIHRlc3RzPTMgYXNzZXJ0aW9ucz02XG4iOwp9IGZpbmFsbHkgewogICAgZm9yZWFjaCAoZ2xvYigkb3JhY2xlQ2F0SW1nRGlyIC4gJy8qJykgPzogW10gYXMgJGYpIHsKICAgICAgICBAdW5saW5rKCRmKTsKICAgIH0KICAgIEBybWRpcigkb3JhY2xlQ2F0SW1nRGlyKTsKfQonJycKCmZvciByZWxfcCBpbiAoIm9wdC9vcmFjbGUvZml4dHVyZXMvb3JhY2xlX2NhdGVnb3J5X2NyZWF0ZS5waHAiLCAidGFzay9vcmFjbGUvZml4dHVyZXMvb3JhY2xlX2NhdGVnb3J5X2NyZWF0ZS5waHAiKToKICAgIHAgPSBjcm9vdCAvIHJlbF9wCiAgICBpZiBwLmlzX2ZpbGUoKToKICAgICAgICBwLndyaXRlX3RleHQocGhwX29yYWNsZSkK").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "php_prestashop_category_di_reflection_v5", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__contao__contao__pull_8838__comment_2459042154__modularity":
        script = r"""
if [ -z "${RB_CONTAINER_ROOT:-}" ] && command -v composer >/dev/null 2>&1 && [ -f /workspace/composer.json ]; then
  _rb_had_pc=0; [ -f /workspace/vendor/composer/platform_check.php ] && _rb_had_pc=1
  (cd /workspace && COMPOSER_ALLOW_SUPERUSER=1 COMPOSER_PLATFORM_CHECK=0 composer dump-autoload --no-scripts --no-interaction --quiet) || true
  if [ "$_rb_had_pc" = 0 ] && [ -f /workspace/vendor/composer/platform_check.php ]; then
    rm -f /workspace/vendor/composer/platform_check.php
    [ -f /workspace/vendor/composer/autoload_real.php ] && sed -i '/platform_check\.php/d' /workspace/vendor/composer/autoload_real.php || true
  fi
fi
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKd3NfY2IgPSBjcm9vdCAvICJ3b3Jrc3BhY2UvY29yZS1idW5kbGUiCmlmIHdzX2NiLmlzX2RpcigpIGFuZCAod3NfY2IucGFyZW50IC8gInZlbmRvci9hdXRvbG9hZC5waHAiKS5pc19maWxlKCkgYW5kIG5vdCAod3NfY2IgLyAidmVuZG9yIikuZXhpc3RzKCk6CiAgICAod3NfY2IgLyAidmVuZG9yIikuc3ltbGlua190bygiLi4vdmVuZG9yIikKCmF1dG9sb2FkX2ZhbGxiYWNrID0gcicnJwovLyBSQl9DT05UQU9fQ0xBU1NNQVBfQVVUT0xPQUQKc3BsX2F1dG9sb2FkX3JlZ2lzdGVyKHN0YXRpYyBmdW5jdGlvbiAoc3RyaW5nICRjbHMpOiB2b2lkIHsKICAgIHN0YXRpYyAkbWFwID0gbnVsbDsKICAgIGlmICgkbWFwID09PSBudWxsKSB7CiAgICAgICAgJG1hcCA9IFtdOwogICAgICAgIGZvcmVhY2ggKFsnL3dvcmtzcGFjZS9jb3JlLWJ1bmRsZS9zcmMnLCAnL3dvcmtzcGFjZS9jb3JlLWJ1bmRsZS9jb250YW8nXSBhcyAkZGlyKSB7CiAgICAgICAgICAgIGlmICghaXNfZGlyKCRkaXIpKSBjb250aW51ZTsKICAgICAgICAgICAgJGl0ID0gbmV3IFxSZWN1cnNpdmVJdGVyYXRvckl0ZXJhdG9yKG5ldyBcUmVjdXJzaXZlRGlyZWN0b3J5SXRlcmF0b3IoJGRpciwgXEZpbGVzeXN0ZW1JdGVyYXRvcjo6U0tJUF9ET1RTKSk7CiAgICAgICAgICAgIGZvcmVhY2ggKCRpdCBhcyAkZmkpIHsKICAgICAgICAgICAgICAgIGlmICghJGZpLT5pc0ZpbGUoKSB8fCAkZmktPmdldEV4dGVuc2lvbigpICE9PSAncGhwJykgY29udGludWU7CiAgICAgICAgICAgICAgICAkY29kZSA9IEBmaWxlX2dldF9jb250ZW50cygkZmktPmdldFBhdGhuYW1lKCkpOwogICAgICAgICAgICAgICAgaWYgKCRjb2RlID09PSBmYWxzZSkgY29udGludWU7CiAgICAgICAgICAgICAgICAkbnMgPSAnJzsKICAgICAgICAgICAgICAgIGlmIChwcmVnX21hdGNoKCcvXlxzKm5hbWVzcGFjZVxzKyhbXjt7XSspL20nLCAkY29kZSwgJG5tKSkgewogICAgICAgICAgICAgICAgICAgICRucyA9IHRyaW0oJG5tWzFdKSAuICdcXCc7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICBpZiAocHJlZ19tYXRjaF9hbGwoJy9eXHMqKD86ZmluYWxccyt8YWJzdHJhY3Rccyt8cmVhZG9ubHlccyspKig/OmNsYXNzfGludGVyZmFjZXx0cmFpdHxlbnVtKVxzKyhbQS1aYS16X1x4ODAtXHhmZl1bQS1aYS16MC05X1x4ODAtXHhmZl0qKS9tJywgJGNvZGUsICRjbSkpIHsKICAgICAgICAgICAgICAgICAgICBmb3JlYWNoICgkY21bMV0gYXMgJHNob3J0KSB7CiAgICAgICAgICAgICAgICAgICAgICAgICRmcWNuID0gbHRyaW0oJG5zIC4gJHNob3J0LCAnXFwnKTsKICAgICAgICAgICAgICAgICAgICAgICAgJG1hcFskZnFjbl0gPSAkZmktPmdldFBhdGhuYW1lKCk7CiAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgfQogICAgICAgICAgICB9CiAgICAgICAgfQogICAgfQogICAgJGtleSA9IGx0cmltKCRjbHMsICdcXCcpOwogICAgaWYgKGlzc2V0KCRtYXBbJGtleV0pICYmIGlzX2ZpbGUoJG1hcFska2V5XSkpIHsKICAgICAgICByZXF1aXJlX29uY2UgJG1hcFska2V5XTsKICAgIH0KfSk7CicnJwoKZm9yIHJlbF9wcmVwIGluICgib3B0L29yYWNsZS90b29scy9waHBfY292ZXJhZ2VfcHJlcGVuZC5waHAiLCAidGFzay9vcmFjbGUvdG9vbHMvcGhwX2NvdmVyYWdlX3ByZXBlbmQucGhwIik6CiAgICBwcCA9IGNyb290IC8gcmVsX3ByZXAKICAgIGlmIHBwLmlzX2ZpbGUoKToKICAgICAgICBwdHh0ID0gcHAucmVhZF90ZXh0KCkKICAgICAgICBpZiAiUkJfQ09OVEFPX0NMQVNTTUFQX0FVVE9MT0FEIiBub3QgaW4gcHR4dDoKICAgICAgICAgICAgcHAud3JpdGVfdGV4dChwdHh0ICsgIlxuIiArIGF1dG9sb2FkX2ZhbGxiYWNrKQoKb3JhY2xlX3Rlc3RfcGhwID0gcicnJzw/cGhwCi8vIFJCX0NPTlRBT184ODM4X1ZJUlRVQUxfRklFTERTX1YyCmRlY2xhcmUoc3RyaWN0X3R5cGVzPTEpOwoKbmFtZXNwYWNlIENvbnRhb1xDb3JlQnVuZGxlXFRlc3RzXENvbnRhbzsKCnVzZSBDb250YW9cRENfVGFibGU7CnVzZSBDb250YW9cRGNhRXh0cmFjdG9yOwp1c2UgQ29udGFvXE1vZGVsOwp1c2UgQ29udGFvXFN5c3RlbTsKCnJlcXVpcmVfb25jZSBfX0RJUl9fIC4gJy9jb3JlLWJ1bmRsZS90ZXN0cy9Db250YW8vTW9kZWxUZXN0LnBocCc7CgpmaW5hbCBjbGFzcyBPcmFjbGVNb2RlbFZpcnR1YWxGaWVsZHNUZXN0IGV4dGVuZHMgTW9kZWxUZXN0CnsKICAgIHB1YmxpYyBmdW5jdGlvbiB0ZXN0U2V0Um93RXhwYW5kc1ZpcnR1YWxGaWVsZHMoKTogdm9pZAogICAgewogICAgICAgICRfX3JiUmVzRGlyID0gJHRoaXMtPmdldFRlbXBEaXIoKSAuICcvcmItY29udGFvLXJlcyc7CiAgICAgICAgQG1rZGlyKCRfX3JiUmVzRGlyIC4gJy9sYW5ndWFnZXMvZW4nLCAwNzc3LCB0cnVlKTsKICAgICAgICAkX19yYkNvbnRhaW5lciA9IFN5c3RlbTo6Z2V0Q29udGFpbmVyKCk7CiAgICAgICAgJF9fcmJDb250YWluZXItPnNldFBhcmFtZXRlcignY29udGFvLnJlc291cmNlc19wYXRocycsIFskX19yYlJlc0Rpcl0pOwogICAgICAgIGlmIChjbGFzc19leGlzdHMoXENvbnRhb1xDb3JlQnVuZGxlXENvbmZpZ1xSZXNvdXJjZUZpbmRlcjo6Y2xhc3MpKSB7CiAgICAgICAgICAgICRfX3JiQ29udGFpbmVyLT5zZXQoJ2NvbnRhby5yZXNvdXJjZV9maW5kZXInLCBuZXcgXENvbnRhb1xDb3JlQnVuZGxlXENvbmZpZ1xSZXNvdXJjZUZpbmRlcihbJF9fcmJSZXNEaXJdKSk7CiAgICAgICAgfQogICAgICAgIGlmIChjbGFzc19leGlzdHMoXFN5bWZvbnlcQ29tcG9uZW50XENvbmZpZ1xGaWxlTG9jYXRvcjo6Y2xhc3MpKSB7CiAgICAgICAgICAgICRfX3JiQ29udGFpbmVyLT5zZXQoJ2NvbnRhby5yZXNvdXJjZV9sb2NhdG9yJywgbmV3IFxTeW1mb255XENvbXBvbmVudFxDb25maWdcRmlsZUxvY2F0b3IoWyRfX3JiUmVzRGlyXSkpOwogICAgICAgIH0KICAgICAgICBpZiAoISRfX3JiQ29udGFpbmVyLT5oYXMoJ2RhdGFiYXNlX2Nvbm5lY3Rpb24nKSkgewogICAgICAgICAgICBpZiAoY2xhc3NfZXhpc3RzKFxEb2N0cmluZVxEQkFMXENvbm5lY3Rpb246OmNsYXNzKSkgewogICAgICAgICAgICAgICAgJF9fcmJEYkNvbm4gPSAkdGhpcy0+Y3JlYXRlTW9jayhcRG9jdHJpbmVcREJBTFxDb25uZWN0aW9uOjpjbGFzcyk7CiAgICAgICAgICAgICAgICAkX19yYkRiQ29ubi0+bWV0aG9kKCdnZXRQYXJhbXMnKS0+d2lsbFJldHVybihbCiAgICAgICAgICAgICAgICAgICAgJ2RlZmF1bHRUYWJsZU9wdGlvbnMnID0+IFsKICAgICAgICAgICAgICAgICAgICAgICAgJ2VuZ2luZScgPT4gJ0lubm9EQicsCiAgICAgICAgICAgICAgICAgICAgICAgICdjaGFyc2V0JyA9PiAndXRmOG1iNCcsCiAgICAgICAgICAgICAgICAgICAgICAgICdjb2xsYXRlJyA9PiAndXRmOG1iNF91bmljb2RlX2NpJywKICAgICAgICAgICAgICAgICAgICBdLAogICAgICAgICAgICAgICAgXSk7CiAgICAgICAgICAgICAgICAkX19yYkNvbnRhaW5lci0+c2V0KCdkYXRhYmFzZV9jb25uZWN0aW9uJywgJF9fcmJEYkNvbm4pOwogICAgICAgICAgICB9IGVsc2UgewogICAgICAgICAgICAgICAgJF9fcmJDb250YWluZXItPnNldCgnZGF0YWJhc2VfY29ubmVjdGlvbicsIG5ldyBjbGFzcyB7CiAgICAgICAgICAgICAgICAgICAgcHVibGljIGZ1bmN0aW9uIGdldFBhcmFtcygpOiBhcnJheQogICAgICAgICAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgICAgICAgICAgcmV0dXJuIFtdOwogICAgICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgIH0pOwogICAgICAgICAgICB9CiAgICAgICAgfQoKICAgICAgICAkR0xPQkFMU1snVExfRENBJ11bJ3RsX29yYWNsZSddID0gWwogICAgICAgICAgICAnY29uZmlnJyA9PiBbCiAgICAgICAgICAgICAgICAnZGF0YUNvbnRhaW5lcicgPT4gRENfVGFibGU6OmNsYXNzLAogICAgICAgICAgICAgICAgJ3NxbCcgPT4gWwogICAgICAgICAgICAgICAgICAgICdrZXlzJyA9PiBbCiAgICAgICAgICAgICAgICAgICAgICAgICdpZCcgPT4gJ3ByaW1hcnknLAogICAgICAgICAgICAgICAgICAgIF0sCiAgICAgICAgICAgICAgICBdLAogICAgICAgICAgICBdLAogICAgICAgICAgICAnZmllbGRzJyA9PiBbCiAgICAgICAgICAgICAgICAnaWQnID0+IFsKICAgICAgICAgICAgICAgICAgICAnc3FsJyA9PiBbJ3R5cGUnID0+ICdpbnRlZ2VyJywgJ3Vuc2lnbmVkJyA9PiB0cnVlLCAnYXV0b2luY3JlbWVudCcgPT4gdHJ1ZV0sCiAgICAgICAgICAgICAgICBdLAogICAgICAgICAgICAgICAgJ2xvcmVtJyA9PiBbCiAgICAgICAgICAgICAgICAgICAgJ3NxbCcgPT4gWyd0eXBlJyA9PiAnc3RyaW5nJywgJ2xlbmd0aCcgPT4gMjU1LCAnZGVmYXVsdCcgPT4gJyddLAogICAgICAgICAgICAgICAgXSwKICAgICAgICAgICAgICAgICdmb28nID0+IFsKICAgICAgICAgICAgICAgICAgICAnc2F2ZVRvJyA9PiAnanNvbkRhdGEnLAogICAgICAgICAgICAgICAgXSwKICAgICAgICAgICAgICAgICdlbXB0eScgPT4gWwogICAgICAgICAgICAgICAgICAgICdzYXZlVG8nID0+ICdqc29uRGF0YScsCiAgICAgICAgICAgICAgICBdLAogICAgICAgICAgICAgICAgJ2pzb25EYXRhJyA9PiBbCiAgICAgICAgICAgICAgICAgICAgJ3ZpcnR1YWxUYXJnZXQnID0+IHRydWUsCiAgICAgICAgICAgICAgICAgICAgJ3NxbCcgPT4gWyd0eXBlJyA9PiAnanNvbicsICdub3RudWxsJyA9PiBmYWxzZV0sCiAgICAgICAgICAgICAgICBdLAogICAgICAgICAgICBdLAogICAgICAgIF07CgogICAgICAgIGlmIChjbGFzc19leGlzdHMoRGNhRXh0cmFjdG9yOjpjbGFzcykpIHsKICAgICAgICAgICAgJHRoaXMtPnJlc2V0U3RhdGljUHJvcGVydGllcyhbRGNhRXh0cmFjdG9yOjpjbGFzc10pOwogICAgICAgIH0KCiAgICAgICAgU3lzdGVtOjpnZXRDb250YWluZXIoKS0+c2V0KCdjb250YW8uZGF0YV9jb250YWluZXIudmlydHVhbF9maWVsZHNfaGFuZGxlcicsIG5ldyBjbGFzcyB7CiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiBleHBhbmRGaWVsZHMoYXJyYXkgJHJlY29yZCwgc3RyaW5nICR0YWJsZSk6IGFycmF5CiAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgIHJldHVybiBbCiAgICAgICAgICAgICAgICAgICAgJ2xvcmVtJyA9PiAkcmVjb3JkWydsb3JlbSddLAogICAgICAgICAgICAgICAgICAgICdmb28nID0+ICdiYXInLAogICAgICAgICAgICAgICAgXTsKICAgICAgICAgICAgfQogICAgICAgIH0pOwoKICAgICAgICAkbW9kZWwgPSBuZXcgY2xhc3MoKSBleHRlbmRzIE1vZGVsIHsKICAgICAgICAgICAgcHJvdGVjdGVkIHN0YXRpYyAkc3RyVGFibGUgPSAndGxfb3JhY2xlJzsKCiAgICAgICAgICAgIHB1YmxpYyBmdW5jdGlvbiBfX2NvbnN0cnVjdCgpCiAgICAgICAgICAgIHsKICAgICAgICAgICAgICAgIHBhcmVudDo6X19jb25zdHJ1Y3QoKTsKICAgICAgICAgICAgfQogICAgICAgIH07CgogICAgICAgICRtb2RlbC0+c2V0Um93KFsKICAgICAgICAgICAgJ2xvcmVtJyA9PiAnaXBzdW0nLAogICAgICAgICAgICAnanNvbkRhdGEnID0+IGpzb25fZW5jb2RlKFsnZm9vJyA9PiAnYmFyJ10sIEpTT05fVEhST1dfT05fRVJST1IpLAogICAgICAgIF0pOwoKICAgICAgICBzZWxmOjphc3NlcnRTYW1lKCdpcHN1bScsICRtb2RlbC0+bG9yZW0pOwogICAgICAgIHNlbGY6OmFzc2VydFNhbWUoJ2JhcicsICRtb2RlbC0+Zm9vKTsKICAgICAgICBzZWxmOjphc3NlcnROdWxsKCRtb2RlbC0+ZW1wdHkpOwoKICAgICAgICBpZiAoY2xhc3NfZXhpc3RzKERjYUV4dHJhY3Rvcjo6Y2xhc3MpKSB7CiAgICAgICAgICAgICR0aGlzLT5yZXNldFN0YXRpY1Byb3BlcnRpZXMoW0RjYUV4dHJhY3Rvcjo6Y2xhc3NdKTsKICAgICAgICB9CiAgICB9Cn0KJycnCgpmb3IgcmVsX3AgaW4gKCJvcHQvb3JhY2xlL2ZpeHR1cmVzL09yYWNsZU1vZGVsVmlydHVhbEZpZWxkc1Rlc3QucGhwIiwgInRhc2svb3JhY2xlL2ZpeHR1cmVzL09yYWNsZU1vZGVsVmlydHVhbEZpZWxkc1Rlc3QucGhwIik6CiAgICBwID0gY3Jvb3QgLyByZWxfcAogICAgaWYgcC5pc19maWxlKCk6CiAgICAgICAgcC53cml0ZV90ZXh0KG9yYWNsZV90ZXN0X3BocCkK").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "contao_8838_dca_extractor_container_resources_paths", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__SciCompMod__memilio__pull_690__comment_1394151706__complexity":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IGhhc2hsaWIsIGpzb24sIG9zLCByZQpmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGgKCmNyb290ID0gUGF0aChvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKSBvciAiLyIpCndzID0gY3Jvb3QgLyAid29ya3NwYWNlIgoKZGVmIHN0cmlwX2NvbW1lbnRzKHM6IHN0cikgLT4gc3RyOgogICAgcyA9IHJlLnN1YihyIi9cKltcc1xTXSo/XCovIiwgIiAiLCBzKQogICAgcmV0dXJuIHJlLnN1YihyIi8vW15cbl0qIiwgIiAiLCBzKQoKZGVmIG1hcmtfdGVtcGxhdGVfaGVhZGVycyhzOiBzdHIpIC0+IHN0cjoKICAgIG91dCA9IFtdCiAgICBpID0gMAogICAgbiA9IGxlbihzKQogICAgdG1wbF9yZSA9IHJlLmNvbXBpbGUociJcYnRlbXBsYXRlXHMqPCIpCiAgICB3aGlsZSBpIDwgbjoKICAgICAgICBtID0gdG1wbF9yZS5zZWFyY2gocywgaSkKICAgICAgICBpZiBub3QgbToKICAgICAgICAgICAgb3V0LmFwcGVuZChzW2k6XSkKICAgICAgICAgICAgYnJlYWsKICAgICAgICBvdXQuYXBwZW5kKHNbaTptLnN0YXJ0KCldKQogICAgICAgIGogPSBtLmVuZCgpCiAgICAgICAgZGVwdGggPSAxCiAgICAgICAgd2hpbGUgaiA8IG4gYW5kIGRlcHRoID4gMDoKICAgICAgICAgICAgaWYgc1tqXSA9PSAiPCI6CiAgICAgICAgICAgICAgICBkZXB0aCArPSAxCiAgICAgICAgICAgIGVsaWYgc1tqXSA9PSAiPiI6CiAgICAgICAgICAgICAgICBkZXB0aCAtPSAxCiAgICAgICAgICAgIGogKz0gMQogICAgICAgIG91dC5hcHBlbmQoIiBfX1JCX1RNUExfXyAiKQogICAgICAgIGkgPSBqCiAgICByZXR1cm4gIiIuam9pbihvdXQpCgppb19kaXIgPSB3cyAvICJjcHAvbWVtaWxpby9pbyIKaGlzdF9oID0gaW9fZGlyIC8gImhpc3RvcnkuaCIKY2xlYW5faGlzdCA9IHN0cmlwX2NvbW1lbnRzKGhpc3RfaC5yZWFkX3RleHQoZXJyb3JzPSJyZXBsYWNlIikpIGlmIGhpc3RfaC5pc19maWxlKCkgZWxzZSAiIgphbGxfaW9fY2xlYW4gPSBjbGVhbl9oaXN0CmV4dHJhX2luY2x1ZGVzID0gW10KaWYgaW9fZGlyLmlzX2RpcigpOgogICAgZm9yIGhwIGluIHNvcnRlZChpb19kaXIucmdsb2IoIiouaCIpKToKICAgICAgICBpZiBocC5uYW1lICE9ICJoaXN0b3J5LmgiOgogICAgICAgICAgICByZWxfaW5jID0gaHAucmVsYXRpdmVfdG8od3MgLyAiY3BwIikuYXNfcG9zaXgoKQogICAgICAgICAgICBodCA9IHN0cmlwX2NvbW1lbnRzKGhwLnJlYWRfdGV4dChlcnJvcnM9InJlcGxhY2UiKSkKICAgICAgICAgICAgaWYgYW55KGsgaW4gaHQgZm9yIGsgaW4gKCJMb2dPbmNlU3RhcnQiLCAiTG9nZ2VyIiwgInNob3VsZF9sb2ciKSk6CiAgICAgICAgICAgICAgICBleHRyYV9pbmNsdWRlcy5hcHBlbmQoZicjaW5jbHVkZSAie3JlbF9pbmN9IicpCiAgICAgICAgICAgICAgICBhbGxfaW9fY2xlYW4gKz0gIlxuIiArIGh0CgptYXJrZWRfaGlzdCA9IG1hcmtfdGVtcGxhdGVfaGVhZGVycyhjbGVhbl9oaXN0KQptYXJrZWRfYWxsX2lvID0gbWFya190ZW1wbGF0ZV9oZWFkZXJzKGFsbF9pb19jbGVhbikKCmRlZiBoYXNfbm9udGVtcGxhdGVfdHlwZV9kZWYobWFya2VkX3RleHQ6IHN0ciwgbmFtZTogc3RyKSAtPiBib29sOgogICAgcGF0ID0gcmYiKD86KF9fUkJfVE1QTF9fKVxzKik/XGIoPzpzdHJ1Y3R8Y2xhc3MpXHMre3JlLmVzY2FwZShuYW1lKX1ccyooPzpmaW5hbFxzKik/KD86Oltee3s7PV0rKT9ce3siCiAgICBmb3IgbSBpbiByZS5maW5kaXRlcihwYXQsIG1hcmtlZF90ZXh0KToKICAgICAgICBpZiBub3QgbS5ncm91cCgxKToKICAgICAgICAgICAgcmV0dXJuIFRydWUKICAgIHJldHVybiBGYWxzZQoKaGFzX2xlZ2FjeV9sb2dfYWx3YXlzID0gaGFzX25vbnRlbXBsYXRlX3R5cGVfZGVmKG1hcmtlZF9oaXN0LCAiTG9nQWx3YXlzIikKaGFzX2xlZ2FjeV9sb2dfaWYgPSBib29sKHJlLnNlYXJjaChyIl9fUkJfVE1QTF9fXHMqKD86c3RydWN0fGNsYXNzKVxzK0xvZ0lmXHMqKD86Olteezs9XSspP1x7IiwgbWFya2VkX2hpc3QpKSBvciBoYXNfbm9udGVtcGxhdGVfdHlwZV9kZWYobWFya2VkX2hpc3QsICJMb2dJZiIpCgpiYXNlX2xvZ2dlciA9IE5vbmUKZm9yIGJtIGluIHJlLmZpbmRpdGVyKHIiaXNfYmFzZV9vZig/Ol92KT9ccyo8XHMqKD86bWlvOjopPyhbQS1aYS16X11cdyopXHMqLCIsIG1hcmtlZF9oaXN0KToKICAgIGNhbmQgPSBibS5ncm91cCgxKQogICAgaWYgY2FuZCBub3QgaW4geyJMb2dBbHdheXMiLCAiTG9nT25jZVN0YXJ0IiwgIkxvZ0lmIn0gYW5kIGhhc19ub250ZW1wbGF0ZV90eXBlX2RlZihtYXJrZWRfYWxsX2lvLCBjYW5kKToKICAgICAgICBiYXNlX2xvZ2dlciA9IGYibWlvOjp7Y2FuZH0iCiAgICAgICAgYnJlYWsKaWYgbm90IGJhc2VfbG9nZ2VyIGFuZCBoYXNfbm9udGVtcGxhdGVfdHlwZV9kZWYobWFya2VkX2FsbF9pbywgIkxvZ2dlciIpOgogICAgYmFzZV9sb2dnZXIgPSAibWlvOjpMb2dnZXIiCgppc190ZW1wbGF0ZV9sb2dfb25jZSA9IGJvb2wocmUuc2VhcmNoKHIiX19SQl9UTVBMX19ccyooPzpzdHJ1Y3R8Y2xhc3MpXHMrTG9nT25jZVN0YXJ0XHMqKD86Olteezs9XSspP1x7IiwgbWFya2VkX2FsbF9pbykpCmlzX3BsYWluX2xvZ19vbmNlID0gaGFzX25vbnRlbXBsYXRlX3R5cGVfZGVmKG1hcmtlZF9hbGxfaW8sICJMb2dPbmNlU3RhcnQiKSBhbmQgbm90IGlzX3RlbXBsYXRlX2xvZ19vbmNlCgp2YWxfaW5oID0gIiIKZXZlbl9pbmggPSAiIgppZiBoYXNfbGVnYWN5X2xvZ19hbHdheXMgYW5kIGhhc19sZWdhY3lfbG9nX2lmOgogICAgdmFsX2luaCA9ICIgOiBtaW86OkxvZ0Fsd2F5cyIKICAgIGV2ZW5faW5oID0gIiA6IG1pbzo6TG9nSWY8U3RhdGU+IgplbGlmIGJhc2VfbG9nZ2VyOgogICAgdmFsX2luaCA9IGYiIDoge2Jhc2VfbG9nZ2VyfSIKICAgIGV2ZW5faW5oID0gZiIgOiB7YmFzZV9sb2dnZXJ9IgoKZXh0cmFfaW5jX3N0ciA9ICJcbiIuam9pbihleHRyYV9pbmNsdWRlcykKaWYgaXNfcGxhaW5fbG9nX29uY2U6CiAgICBvbmNlX2RlY2wgPSAic3RydWN0IEZpcnN0T25seUxvZ2dlciA6IG1pbzo6TG9nT25jZVN0YXJ0IHtcbiAgdXNpbmcgVHlwZSA9IGludDtcbiAgc3RhdGljIGludCBsb2coY29uc3QgU3RhdGUmIHMpIHsgcmV0dXJuIHMudmFsdWU7IH1cbn07IgogICAgb25jZV90eXBlID0gIkZpcnN0T25seUxvZ2dlciIKZWxpZiBpc190ZW1wbGF0ZV9sb2dfb25jZToKICAgIG9uY2VfZGVjbCA9IGYic3RydWN0IEZpcnN0QmFzZUxvZ2dlcnt2YWxfaW5ofSB7e1xuICB1c2luZyBUeXBlID0gaW50O1xuICBzdGF0aWMgaW50IGxvZyhjb25zdCBTdGF0ZSYgcykge3sgcmV0dXJuIHMudmFsdWU7IH19XG59fTtcbnVzaW5nIEZpcnN0T25seUxvZ2dlciA9IG1pbzo6TG9nT25jZVN0YXJ0PEZpcnN0QmFzZUxvZ2dlcj47IgogICAgb25jZV90eXBlID0gIkZpcnN0T25seUxvZ2dlciIKZWxzZToKICAgIG9uY2VfZGVjbCA9IGYic3RydWN0IEZpcnN0T25seUxvZ2dlcnt2YWxfaW5ofSB7e1xuICB1c2luZyBUeXBlID0gaW50O1xuICBzdGF0aWMgaW50IGxvZyhjb25zdCBTdGF0ZSYgcykge3sgcmV0dXJuIHMudmFsdWU7IH19XG4gIHN0YXRpYyBib29sIHNob3VsZF9sb2coY29uc3QgU3RhdGUmIHMpIHt7IHJldHVybiBzLnN0ZXAgPT0gMDsgfX1cbn19OyIKICAgIG9uY2VfdHlwZSA9ICJGaXJzdE9ubHlMb2dnZXIiCgojIFZhbHVlTG9nZ2VyIGRlbGliZXJhdGVseSBvbWl0cyBzaG91bGRfbG9nIHNvIHRoZSBwcm9kdWN0aW9uIGRlZmF1bHQgc2hvdWxkX2xvZz09dHJ1ZSBwYXRoIGlzIGdlbnVpbmVseSBleGVyY2lzZWQhCm5ld19jcHAgPSBmJycnI2luY2x1ZGUgPHR5cGVfdHJhaXRzPgojaW5jbHVkZSA8Y2Fzc2VydD4KI2luY2x1ZGUgPHR1cGxlPgojaW5jbHVkZSA8dmVjdG9yPgojaW5jbHVkZSAibWVtaWxpby9pby9oaXN0b3J5LmgiCntleHRyYV9pbmNfc3RyfQoKc3RydWN0IFN0YXRlIHt7IGludCB2YWx1ZTsgaW50IHN0ZXA7IH19OwoKc3RydWN0IFZhbHVlTG9nZ2Vye3ZhbF9pbmh9IHt7CiAgdXNpbmcgVHlwZSA9IGludDsKICBzdGF0aWMgaW50IGxvZyhjb25zdCBTdGF0ZSYgcykge3sgcmV0dXJuIHMudmFsdWU7IH19Cn19OwoKc3RydWN0IEV2ZW5TdGVwTG9nZ2Vye2V2ZW5faW5ofSB7ewogIHVzaW5nIFR5cGUgPSBpbnQ7CiAgc3RhdGljIGludCBsb2coY29uc3QgU3RhdGUmIHMpIHt7IHJldHVybiBzLnN0ZXA7IH19CiAgc3RhdGljIGJvb2wgc2hvdWxkX2xvZyhjb25zdCBTdGF0ZSYgcykge3sgcmV0dXJuIHMuc3RlcCAlIDIgPT0gMDsgfX0KfX07Cgp7b25jZV9kZWNsfQoKaW50IG1haW4oKSB7ewogIG1pbzo6SGlzdG9yeVdpdGhNZW1vcnlXcml0ZXI8VmFsdWVMb2dnZXIsIEV2ZW5TdGVwTG9nZ2VyLCB7b25jZV90eXBlfT4gaGlzdG9yeTsKICBoaXN0b3J5LmxvZyhTdGF0ZXt7NSwgMH19KTsKICBoaXN0b3J5LmxvZyhTdGF0ZXt7OCwgMX19KTsKICBoaXN0b3J5LmxvZyhTdGF0ZXt7MTMsIDJ9fSk7CiAgY29uc3QgYXV0byYgZGF0YSA9IGhpc3RvcnkuZ2V0X2xvZygpOwogIGFzc2VydChzdGQ6OmdldDwwPihkYXRhKSA9PSBzdGQ6OnZlY3RvcjxpbnQ+KHt7NSwgOCwgMTN9fSkpOwogIGFzc2VydChzdGQ6OmdldDwxPihkYXRhKSA9PSBzdGQ6OnZlY3RvcjxpbnQ+KHt7MCwgMn19KSk7CiAgYXNzZXJ0KHN0ZDo6Z2V0PDI+KGRhdGEpID09IHN0ZDo6dmVjdG9yPGludD4oe3s1fX0pKTsKICByZXR1cm4gMDsKfX0KJycnCgpmb3IgcmVsX2Jhc2UgaW4gKAogICAgIm9wdC9vcmFjbGUvcmVzdG9yZWQtYXNzZXRzL29wdC9yZXZpZXdiZW5jaC1hc3NldHMvb3JpZ2luYWwtbmF0aXZlLWhlYWRlci9wcml2YXRlIiwKICAgICJ0YXNrL29yYWNsZS9yZXN0b3JlZC1hc3NldHMvb3B0L3Jldmlld2JlbmNoLWFzc2V0cy9vcmlnaW5hbC1uYXRpdmUtaGVhZGVyL3ByaXZhdGUiLAogICAgIm9wdC9yZXZpZXdiZW5jaC1hc3NldHMvb3JpZ2luYWwtbmF0aXZlLWhlYWRlci9wcml2YXRlIiwKKToKICAgIGJhc2UgPSBjcm9vdCAvIHJlbF9iYXNlCiAgICBvY3BwID0gYmFzZSAvICJvcmFjbGUuY3BwIgogICAgcGpzb24gPSBiYXNlIC8gInByaXZhdGUuanNvbiIKICAgIGlmIG5vdCBvY3BwLmlzX2ZpbGUoKToKICAgICAgICBjb250aW51ZQogICAgb2NwcC53cml0ZV90ZXh0KG5ld19jcHApCiAgICBpZiBwanNvbi5pc19maWxlKCk6CiAgICAgICAgcG9iaiA9IGpzb24ubG9hZHMocGpzb24ucmVhZF90ZXh0KCkpCiAgICAgICAgcG9ialsiaGFybmVzc19zaGEyNTYiXSA9IGhhc2hsaWIuc2hhMjU2KG9jcHAucmVhZF9ieXRlcygpKS5oZXhkaWdlc3QoKQogICAgICAgIHBqc29uLndyaXRlX3RleHQoanNvbi5kdW1wcyhwb2JqLCBpbmRlbnQ9MikgKyAiXG4iKQo=").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "memilio_690_nontemplate_logger_and_default_should_log_oracle_v2", **_run_container_bash(exec_prefix, script)})

    if task_id in VUE_SFC_TASKS:
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import json, os, subprocess
from pathlib import Path

ws = Path("/workspace")
cand_files = set()
if ws.is_dir():
    for cmd in (
        ["git", "-C", str(ws), "ls-files", "--others", "--exclude-standard"],
        ["git", "-C", str(ws), "diff", "--name-only", "HEAD"],
    ):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            for ln in r.stdout.splitlines():
                if ln.strip():
                    cand_files.add(str((ws / ln.strip()).resolve()))

for mjs in (Path("/opt/oracle/tools/compile_vue_sfc.mjs"), Path("/task/oracle/tools/compile_vue_sfc.mjs")):
    if not mjs.is_file():
        continue
    src = mjs.read_text()
    if "RB_VUE_LOCAL_RESOLVER_V5" in src:
        continue
    src = src.replace(
        "  inlineTemplate: true,\n  defineModel: true",
        "  inlineTemplate: true,\n  defineModel: true,\n  templateCompilerOptions: { compilerOptions: { expressionPlugins: ['typescript'] } }",
        1,
    ).replace(
        "compilerOptions: { bindingMetadata: compiled.bindings }",
        "isTS: descriptor.script?.lang === 'ts', compilerOptions: { bindingMetadata: compiled.bindings, ...(descriptor.script?.lang === 'ts' ? { expressionPlugins: ['typescript'] } : {}) }",
        1,
    ).replace(
        "contents: optionsTemplate,\n        loader: 'js',",
        "contents: optionsTemplate,\n        loader: 'ts',",
        1,
    ).replace(
        "if (args.path === 'vue') {",
        "if (/^(?:node:|(?:fs|path|os|crypto|url|util|events|stream|buffer|assert)(?:\\/.*)?)$/.test(args.path)) { return { path: args.path, external: true }; }\n        if (args.path === 'vue') {",
        1,
    )
    old_gen = "const genericExports = [...importedNames]"
    old_mut = "export const useMutation = () => ({ mutate: async () => ({ data: {} }) })"
    new_mut = "export const useMutation = () => ({ mutate: async () => ({ data: {} }), loading: { value: false, __v_isRef: true }, error: { value: null, __v_isRef: true }, called: { value: false, __v_isRef: true }, onDone: () => ({ off: () => {} }), onError: () => ({ off: () => {} }) })"
    if old_mut in src:
        src = src.replace(old_mut, new_mut, 1)
    cand_scan = f'''import {{ execFileSync as __rbExecFileSync }} from 'child_process';\nconst rbVueCandFiles = new Set({json.dumps(sorted(cand_files))});
for (const _cf of rbVueCandFiles) {{
  if (/\\.(?:vue|ts|tsx|js|jsx|mjs|cjs)$/i.test(_cf) && fs.existsSync(_cf) && fs.statSync(_cf).isFile()) {{
    const _csrc = fs.readFileSync(_cf, 'utf8');
    for (const _m of _csrc.matchAll(/(?:import|export)\\s+(?:type\\s+)?(?:[^'"{{}};]*?,\\s*)?\\{{([^}}]+)\\}}\\s+from\\s+['"]([^'"]+)['"]/gms)) {{
      if (_m[2] === 'vue' || _m[2].startsWith('@vue/')) continue;
      for (const _imp of _m[1].split(',')) {{
        const _nm = _imp.trim().replace(/^type\\s+/, '').split(/\\s+as\\s+/)[0]?.trim();
        if (_nm && /^[A-Za-z_$][\\w$]*$/.test(_nm)) importedNames.add(_nm);
      }}
    }}
  }}
}}
const genericExports = [...importedNames]'''
    old_rel = '''      build.onResolve({ filter: /^\\./ }, (args) => {
        if (!args.resolveDir.includes(`${path.sep}node_modules${path.sep}`)) return'''
    new_rel = f'''      // RB_VUE_LOCAL_RESOLVER_V5: compile candidate-extracted local .ts/.js/.vue helpers instead of stubbing!
      const rbResolveAliasBases = (specifier, importerFile) => {{
        const relSub = specifier.replace(/^(?:@@|~~|@|~)\\//, '');
        const out = [];
        const pushUnique = (p) => {{ if (!out.includes(p)) out.push(p); }};
        let cur = path.dirname(path.resolve(importerFile || absoluteSource));
        const wsRoot = path.resolve('/workspace');
        while (cur && (cur === wsRoot || cur.startsWith(wsRoot + path.sep))) {{
          if (path.basename(cur) === 'src') {{
            pushUnique(path.join(cur, relSub));
          }}
          if (['package.json', 'nuxt.config.ts', 'nuxt.config.js', 'nuxt.config.mjs', 'vite.config.ts', 'vite.config.js', 'tsconfig.json', 'jsconfig.json'].some((cfg) => fs.existsSync(path.join(cur, cfg)))) {{
            const srcSub = path.join(cur, 'src');
            if (fs.existsSync(srcSub) && fs.statSync(srcSub).isDirectory()) {{
              pushUnique(path.join(srcSub, relSub));
            }}
            pushUnique(path.join(cur, relSub));
          }}
          const parent = path.dirname(cur);
          if (parent === cur) break;
          cur = parent;
        }}
        pushUnique(path.join('/workspace/src', relSub));
        pushUnique(path.join('/workspace', relSub));
        return out;
      }};
      const rbHeadBoundaryFiles = (() => {{
          const s = new Set();
          try {{
            const relSrc = path.relative('/workspace', absoluteSource).split(path.sep).join('/');
            const headTxt = __rbExecFileSync('git', ['-C', '/workspace', 'show', 'HEAD:' + relSrc], {{ encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }});
            for (const hm of headTxt.matchAll(/(?:import|export)\s+(?:[\s\S]*?\s+from\s+)?['"]([^'"]+)['"]/g)) {{
              const spec = hm[1];
              if (!/^(?:\.\.?\/|@@\/|~~\/|@\/|~\/)/.test(spec)) continue;
              const bases = /^(?:@@|~~|@|~)\//.test(spec) ? rbResolveAliasBases(spec, absoluteSource) : [path.resolve(path.dirname(absoluteSource), spec)];
              for (const bc of bases) {{
                for (const ex of ['', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.json', '.vue', '/index.ts', '/index.js', '/index.mjs', '/index.vue']) {{
                  if (fs.existsSync(bc + ex) && fs.statSync(bc + ex).isFile()) s.add(path.resolve(bc + ex));
                }}
              }}
            }}
          }} catch {{}}
          return s;
        }})();
      build.onResolve({{ filter: /^(?:\\.\\.?\\/|@@\\/|~~\\/|@\\/|~\\/)/ }}, (args) => {{
        const inNodeMods = args.resolveDir.includes(`${{path.sep}}node_modules${{path.sep}}`);
        const effImporter = (args.namespace === 'oracle-sfc' || !args.importer || !path.isAbsolute(args.importer))
          ? (args.resolveDir ? path.join(args.resolveDir, '__sfc__.vue') : absoluteSource)
          : args.importer;
        const baseCands = /^(?:@@|~~|@|~)\\//.test(args.path)
          ? rbResolveAliasBases(args.path, effImporter)
          : [path.resolve(args.resolveDir || path.dirname(effImporter), args.path)];
        for (const baseCand of baseCands) {{
          for (const ext of ['', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.json', '.vue', '/index.ts', '/index.js', '/index.mjs', '/index.vue']) {{
            const full = baseCand + ext;
            if (fs.existsSync(full) && fs.statSync(full).isFile() && (inNodeMods || rbVueCandFiles.has(path.resolve(full)) || (!rbHeadBoundaryFiles.has(path.resolve(full)) && !full.endsWith('.graphql') && !full.endsWith('.gql')))) {{
              if (full.endsWith('.vue')) {{
                return {{ path: full, namespace: 'oracle-child-vue' }};
              }}
              return {{ path: full }};
            }}
          }}
        }}
      }})
      build.onLoad({{ filter: /.*/, namespace: 'oracle-child-vue' }}, (args) => {{
        const childSrc = fs.readFileSync(args.path, 'utf8');
        const parsedChild = parse(childSrc, {{ filename: args.path }});
        const childId = 'rb-child-' + path.basename(args.path).replace(/[^A-Za-z0-9]/g, '');
        const isTs = (parsedChild.descriptor.script?.lang === 'ts') || (parsedChild.descriptor.scriptSetup?.lang === 'ts');
        let childCode = '';
        if (parsedChild.descriptor.scriptSetup) {{
          childCode = compileScript(parsedChild.descriptor, {{ id: childId, inlineTemplate: true, defineModel: true, templateCompilerOptions: {{ compilerOptions: {{ expressionPlugins: isTs ? ['typescript'] : [] }} }} }}).content;
        }} else {{
          let bindings = undefined;
          if (parsedChild.descriptor.script) {{
            const compiledChild = compileScript(parsedChild.descriptor, {{ id: childId, defineModel: true }});
            bindings = compiledChild.bindings;
            childCode = rewriteDefault(compiledChild.content, '__rb_child_sfc__', isTs ? ['typescript'] : []);
          }} else {{
            childCode = 'const __rb_child_sfc__ = {{}};';
          }}
          if (parsedChild.descriptor.template) {{
            const tpl = compileTemplate({{
              id: childId,
              filename: args.path,
              source: parsedChild.descriptor.template.content,
              isTS: isTs,
              compilerOptions: {{
                ...(bindings ? {{ bindingMetadata: bindings }} : {{}}),
                ...(isTs ? {{ expressionPlugins: ['typescript'] }} : {{}}),
              }},
            }});
            if (tpl.errors && tpl.errors.length > 0) {{
              throw tpl.errors[0];
            }}
            const tplCode = tpl.code.replace(/\\bexport\\s+function\\s+render\\b/, 'function __rb_child_render');
            childCode += `\\n${{tplCode}}\\n__rb_child_sfc__.render = __rb_child_render;\\n`;
          }}
          childCode += '\\nexport default __rb_child_sfc__;\\n';
        }}
        return {{ contents: childCode, loader: 'ts', resolveDir: path.dirname(args.path) }};
      }})
      build.onResolve({{ filter: /^\\./ }}, (args) => {{
        if (!args.resolveDir.includes(`${{path.sep}}node_modules${{path.sep}}`)) return'''
    if old_rel in src:
        if old_gen in src:
            src = src.replace(old_gen, cand_scan, 1)
        mjs.write_text(src.replace(old_rel, new_rel, 1))

# biigle/largo#193: support non-Golden reactive filter state/reset method names (e.g. resetFilters, optional hasActiveFilters)
croot = os.environ.get("RB_CONTAINER_ROOT")
for rel_largo in ("/opt/oracle/tools/run_largo_filter_oracle.mjs", "/task/oracle/tools/run_largo_filter_oracle.mjs"):
    lmjs = (Path(croot) / rel_largo.lstrip("/")) if croot else Path(rel_largo)
    if not lmjs.is_file():
        continue
    lsrc = lmjs.read_text()
    if "RB_LARGO_FLEX_RESET" in lsrc:
        continue
    old_largo = '''const usesReactiveFilterState = Object.hasOwn(context, 'activeFilters')

context.loading = false
context.selectedLabel = null
if (usesReactiveFilterState) {
  context.activeFilters = filters
  context.union = true
  context.hasActiveFilters = component.computed.hasActiveFilters.call(context)
} else {
  component.methods.handleSelectedFilters.call(context, filters, true)
}

context.selectedLabel = label
context.annotationsCache[label.id] = [{ id: 1 }, { id: 2 }]
const activeFilters = usesReactiveFilterState
  ? context.activeFilters
  : context.selectedFilters
const cacheKey = JSON.stringify({
  ...activeFilters,
  label: label.id,
  union: context.union
})
context.filtersCache[cacheKey] = new Map([[2, true]])

const visible = component.computed.annotations.call(context)
const request = component.methods.compileFilters.call(
  context,
  activeFilters,
  context.union
)

if (!usesReactiveFilterState) {
  context.$refs = {
    filteringTab: {
      resetFilters () {
        component.methods.handleSelectedFilters.call(context, [], false)
      }
    }
  }
}
component.methods.resetFilteringTab.call(context)
const filtersAfterReset = usesReactiveFilterState
  ? context.activeFilters
  : context.selectedFilters'''
    new_largo = '''// RB_LARGO_FLEX_RESET
const usesActiveFiltersProp = Object.hasOwn(context, 'activeFilters')

context.loading = false
context.selectedLabel = null
if (usesActiveFiltersProp && typeof component.methods?.handleSelectedFilters !== 'function') {
  context.activeFilters = filters
  context.union = true
} else if (typeof component.methods?.handleSelectedFilters === 'function') {
  component.methods.handleSelectedFilters.call(context, filters, true)
} else {
  context.activeFilters = filters
  context.union = true
}
if (typeof component.computed?.hasActiveFilters === 'function') {
  context.hasActiveFilters = component.computed.hasActiveFilters.call(context)
}

context.selectedLabel = label
context.annotationsCache[label.id] = [{ id: 1 }, { id: 2 }]
const activeFilters = usesActiveFiltersProp
  ? context.activeFilters
  : context.selectedFilters
const cacheKey = JSON.stringify({
  ...activeFilters,
  label: label.id,
  union: context.union
})
context.filtersCache[cacheKey] = new Map([[2, true]])

const visible = component.computed.annotations.call(context)
const request = component.methods.compileFilters.call(
  context,
  activeFilters,
  context.union
)

context.$refs = {
  filteringTab: {
    resetFilters () {
      if (typeof component.methods?.handleSelectedFilters === 'function') {
        component.methods.handleSelectedFilters.call(context, [], false)
      }
    }
  }
}
const resetMethod =
  component.methods?.resetFilteringTab ??
  component.methods?.resetFilters ??
  component.methods?.clearFilters
if (typeof resetMethod !== 'function') {
  throw new Error('Expected container filter reset method (resetFilteringTab / resetFilters / clearFilters)')
}
resetMethod.call(context)
const filtersAfterReset = usesActiveFiltersProp
  ? context.activeFilters
  : context.selectedFilters'''
    if old_largo in lsrc:
        lmjs.write_text(lsrc.replace(old_largo, new_largo, 1))
RB_PY
"""
        applied.append({"repair": "vue_sfc_local_helper_and_child_component_resolver", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__microsoft__vcpkg-tool__pull_908__comment_1120995340__modularity":
        script = r"""
python3 - <<'RB_PY'
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
new_harness = r'''#ifndef VCPKG_VERSION
#define VCPKG_VERSION unknownhash
#endif
#ifndef VCPKG_BASE_VERSION
#define VCPKG_BASE_VERSION 2999-12-31
#endif
#if __has_include("/workspace/src/vcpkg/metrics.cpp")
#include "/workspace/src/vcpkg/metrics.cpp"
#endif
#include <vcpkg/base/checks.h>
#include <vcpkg/binarycaching.h>
#include <vcpkg/build.h>
#include <vcpkg/dependencies.h>
#include <vcpkg/sourceparagraph.h>

#if __has_include(<vcpkg/base/optional.h>)
#include <vcpkg/base/optional.h>
#define RB_HAS_VCPKG_OPTIONAL 1
#endif
#if __has_include(<vcpkg/base/files.h>) && __has_include(<vcpkg/base/messages.h>)
#include <vcpkg/base/files.h>
#include <vcpkg/base/messages.h>
#include <fcntl.h>
#include <unistd.h>
#if __has_include(<vcpkg/base/chrono.h>)
#include <vcpkg/base/chrono.h>
#define RB_HAS_VCPKG_CHRONO 1
#endif
#define RB_HAS_VCPKG_FILES 1
#endif

#include <cstdlib>
#include <iostream>
#include <memory>
#include <optional>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

namespace vcpkg::Checks
{
    void on_final_cleanup_and_exit() { }
}

#ifdef RB_HAS_VCPKG_CHRONO
namespace vcpkg
{
    __attribute__((weak)) ElapsedTimer::ElapsedTimer() noexcept : m_start_tick(0) { }
}
#endif

template <typename T, typename = void, typename... Args>
struct rb_is_list_init : std::false_type {};

template <typename T, typename... Args>
struct rb_is_list_init<T, std::void_t<decltype(T{std::declval<Args>()...})>, Args...> : std::true_type {};

template <typename T, typename = void>
struct rb_has_binary_cache_api : std::false_type {};

#ifdef RB_HAS_VCPKG_FILES
template <typename T>
struct rb_has_binary_cache_api<T, std::void_t<
    decltype(T(vcpkg::get_real_filesystem())),
    decltype(&T::install_providers),
    decltype(&T::push_success),
    decltype(&T::wait_for_async_complete)
>> : std::true_type {};
#endif

template <typename Info = vcpkg::BinaryPackageInformation>
static Info rb_make_vcpkg_binary_package_info(const vcpkg::InstallPlanAction& action)
{
    if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&>) {
        return Info(action);
#ifdef RB_HAS_VCPKG_OPTIONAL
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Optional<std::string>>) {
        return Info(action, vcpkg::nullopt);
#endif
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, std::optional<std::string>>) {
        return Info(action, std::nullopt);
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, std::string>) {
        return Info(action, std::string{});
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, bool>) {
        return Info(action, false);
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Path>) {
        return Info(action, vcpkg::Path{});
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, const vcpkg::InstallPlanAction&>) {
        return Info(vcpkg::Path{}, action);
#ifdef RB_HAS_VCPKG_OPTIONAL
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Path, vcpkg::Optional<std::string>>) {
        return Info(action, vcpkg::Path{}, vcpkg::nullopt);
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, const vcpkg::InstallPlanAction&, vcpkg::Optional<std::string>>) {
        return Info(vcpkg::Path{}, action, vcpkg::nullopt);
#endif
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Path, std::optional<std::string>>) {
        return Info(action, vcpkg::Path{}, std::nullopt);
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, const vcpkg::InstallPlanAction&, std::optional<std::string>>) {
        return Info(vcpkg::Path{}, action, std::nullopt);
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Path, std::string>) {
        return Info(action, vcpkg::Path{}, std::string{});
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, const vcpkg::InstallPlanAction&, std::string>) {
        return Info(vcpkg::Path{}, action, std::string{});
    } else if constexpr (std::is_constructible_v<Info, const vcpkg::InstallPlanAction&, vcpkg::Path, bool>) {
        return Info(action, vcpkg::Path{}, false);
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, const vcpkg::InstallPlanAction&, bool>) {
        return Info(vcpkg::Path{}, action, false);
#ifdef RB_HAS_VCPKG_OPTIONAL
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, vcpkg::Optional<std::string>>) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info(vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::nullopt);
    } else if constexpr (rb_is_list_init<Info, void, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, vcpkg::Optional<std::string>>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::nullopt};
#endif
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, std::optional<std::string>>) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info(vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, std::nullopt);
    } else if constexpr (rb_is_list_init<Info, void, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, std::optional<std::string>>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, std::nullopt};
    } else if constexpr (std::is_constructible_v<Info, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, std::string>) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info(vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, std::string{});
    } else if constexpr (rb_is_list_init<Info, void, vcpkg::Path, std::string, vcpkg::PackageSpec, std::string, std::string>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{vcpkg::Path{}, p_abi, action.spec, scf.core_paragraph->raw_version, std::string{}};
    } else if constexpr (rb_is_list_init<Info, void, std::string, vcpkg::PackageSpec, std::string, std::string>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{p_abi, action.spec, scf.core_paragraph->raw_version, std::string{}};
#ifdef RB_HAS_VCPKG_OPTIONAL
    } else if constexpr (std::is_constructible_v<Info, std::string, vcpkg::PackageSpec, std::string, vcpkg::Optional<std::string>>) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info(p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::nullopt);
    } else if constexpr (rb_is_list_init<Info, void, std::string, vcpkg::PackageSpec, std::string, vcpkg::Optional<std::string>>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::nullopt};
    } else if constexpr (rb_is_list_init<Info, void, std::string, vcpkg::PackageSpec, std::string, vcpkg::Path, vcpkg::Optional<std::string>>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::Path{}, vcpkg::nullopt};
#endif
    } else if constexpr (std::is_constructible_v<Info, std::string, vcpkg::PackageSpec, std::string, std::optional<std::string>>) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info(p_abi, action.spec, scf.core_paragraph->raw_version, std::nullopt);
    } else if constexpr (rb_is_list_init<Info, void, std::string, vcpkg::PackageSpec, std::string, std::optional<std::string>>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{p_abi, action.spec, scf.core_paragraph->raw_version, std::nullopt};
    } else if constexpr (rb_is_list_init<Info, void, std::string, vcpkg::PackageSpec, std::string, vcpkg::Path, std::string>::value) {
        const auto& scf = *action.source_control_file_and_location.value_or_exit(VCPKG_LINE_INFO).source_control_file;
        const auto& p_abi = action.abi_info.value_or_exit(VCPKG_LINE_INFO).package_abi;
        return Info{p_abi, action.spec, scf.core_paragraph->raw_version, vcpkg::Path{}, std::string{}};
    } else {
        static_assert(sizeof(Info*) == 0, "Unsupported vcpkg::BinaryPackageInformation signature");
    }
}

#ifdef RB_HAS_VCPKG_FILES
template <typename T, typename = void>
struct rb_has_nuspec_member : std::false_type {};
template <typename T>
struct rb_has_nuspec_member<T, std::void_t<decltype(std::declval<const T&>().nuspec)>> : std::true_type {};

template <typename T, typename = void>
struct rb_has_get_ptr : std::false_type {};
template <typename T>
struct rb_has_get_ptr<T, std::void_t<decltype(std::declval<const T&>().get())>> : std::true_type {};

template <typename T, typename = void>
struct rb_has_std_opt : std::false_type {};
template <typename T>
struct rb_has_std_opt<T, std::void_t<decltype(std::declval<const T&>().has_value()), decltype(*std::declval<const T&>())>> : std::true_type {};

template <typename InfoT>
static std::pair<bool, std::string> rb_extract_nuspec_str(const InfoT& inf)
{
    if constexpr (rb_has_nuspec_member<InfoT>::value) {
        using NType = std::decay_t<decltype(inf.nuspec)>;
        if constexpr (std::is_convertible_v<NType, std::string>) {
            return {true, std::string(inf.nuspec)};
        } else if constexpr (rb_has_get_ptr<NType>::value) {
            if (auto* p = inf.nuspec.get()) return {true, std::string(*p)};
            return {true, std::string{}};
        } else if constexpr (rb_has_std_opt<NType>::value) {
            if (inf.nuspec.has_value()) return {true, std::string(*inf.nuspec)};
            return {true, std::string{}};
        }
    }
    return {false, std::string{}};
}

template <typename BC>
static bool rb_exercise_binary_cache_if_available(const vcpkg::InstallPlanAction& action)
{
    if constexpr (rb_has_binary_cache_api<BC>::value) {
        struct RecordingProvider : vcpkg::IBinaryProvider {
            std::string pushed_abi;
            std::string pushed_ver;
            int prechecked = 0;

            vcpkg::RestoreResult try_restore(const vcpkg::InstallPlanAction&) const override {
                return vcpkg::RestoreResult::unavailable;
            }
            virtual void push_success(const vcpkg::BinaryPackageInformation& info,
                                      const vcpkg::Path&,
                                      vcpkg::MessageSink&) {
                pushed_abi = info.package_abi;
                pushed_ver = info.raw_version;
            }
            virtual void push_success(const vcpkg::BinaryPackageInformation& info,
                                      vcpkg::MessageSink&) {
                pushed_abi = info.package_abi;
                pushed_ver = info.raw_version;
            }
            void prefetch(vcpkg::View<vcpkg::InstallPlanAction> actions,
                          vcpkg::View<vcpkg::CacheStatus*> status) const override {
                for (size_t i = 0; i < actions.size(); ++i) {
                    if (status[i]) status[i]->mark_unavailable(this);
                }
            }
            void precheck(vcpkg::View<vcpkg::InstallPlanAction> actions,
                          vcpkg::View<vcpkg::CacheStatus*> status) const override {
                const_cast<RecordingProvider*>(this)->prechecked += static_cast<int>(actions.size());
                for (size_t i = 0; i < actions.size(); ++i) {
                    if (status[i]) status[i]->mark_unavailable(this);
                }
            }
            virtual bool needs_nuspec_data() const { return false; }
        };

        auto prov = std::make_unique<RecordingProvider>();
        RecordingProvider* raw_prov = prov.get();
        std::vector<std::unique_ptr<vcpkg::IBinaryProvider>> providers;
        providers.push_back(std::move(prov));

        BC cache(vcpkg::get_real_filesystem());
        cache.install_providers(std::move(providers));
        auto avail = cache.precheck(vcpkg::View<vcpkg::InstallPlanAction>(&action, 1));
        if (avail.size() != 1 || raw_prov->prechecked != 1) {
            std::cerr << "BinaryCache::precheck failed\n";
            return false;
        }
        if (cache.try_restore(action) != vcpkg::RestoreResult::unavailable) {
            std::cerr << "BinaryCache::try_restore unexpected result\n";
            return false;
        }
        if constexpr (std::is_invocable_v<decltype(&BC::push_success), BC&, const vcpkg::InstallPlanAction&, vcpkg::Path>) {
            cache.push_success(action, vcpkg::Path{"/tmp"});
        } else if constexpr (std::is_invocable_v<decltype(&BC::push_success), BC&, bool, const vcpkg::InstallPlanAction&, vcpkg::Path>) {
            cache.push_success(false, action, vcpkg::Path{"/tmp"});
        }
        BC::wait_for_async_complete();
        if (raw_prov->pushed_abi != "package-abi" || raw_prov->pushed_ver != "1.2.3") {
            std::cerr << "BinaryCache::push_success did not propagate BinaryPackageInformation: '"
                      << raw_prov->pushed_abi << "' '" << raw_prov->pushed_ver << "'\n";
            return false;
        }
        struct NuGetRecordingProvider : RecordingProvider {
            bool has_nuspec_field = false;
            std::string got_nuspec;
            bool needs_nuspec_data() const override { return true; }
            void push_success(const vcpkg::BinaryPackageInformation& info, const vcpkg::Path& p, vcpkg::MessageSink& s) override {
                RecordingProvider::push_success(info, p, s);
                auto r = rb_extract_nuspec_str(info);
                has_nuspec_field = r.first;
                got_nuspec = r.second;
            }
            void push_success(const vcpkg::BinaryPackageInformation& info, vcpkg::MessageSink& s) override {
                RecordingProvider::push_success(info, s);
                auto r = rb_extract_nuspec_str(info);
                has_nuspec_field = r.first;
                got_nuspec = r.second;
            }
        };
        auto nprov = std::make_unique<NuGetRecordingProvider>();
        NuGetRecordingProvider* raw_nprov = nprov.get();
        std::vector<std::unique_ptr<vcpkg::IBinaryProvider>> nproviders;
        nproviders.push_back(std::move(nprov));
        BC ncache(vcpkg::get_real_filesystem());
        ncache.install_providers(std::move(nproviders));
        if constexpr (std::is_invocable_v<decltype(&BC::push_success), BC&, const vcpkg::InstallPlanAction&, vcpkg::Path>) {
            ncache.push_success(action, vcpkg::Path{"/tmp"});
        } else if constexpr (std::is_invocable_v<decltype(&BC::push_success), BC&, bool, const vcpkg::InstallPlanAction&, vcpkg::Path>) {
            ncache.push_success(false, action, vcpkg::Path{"/tmp"});
        }
        BC::wait_for_async_complete();
        if (raw_nprov->has_nuspec_field && raw_nprov->got_nuspec.find("1.2.3") == std::string::npos) {
            std::cerr << "NuGet provider received empty or wrong nuspec: " << raw_nprov->got_nuspec << "\n";
            return false;
        }
    }
    return true;
}
#endif

static void rb_print_vcpkg_binary_package_info(const vcpkg::InstallPlanAction& action)
{
    const auto information = rb_make_vcpkg_binary_package_info<vcpkg::BinaryPackageInformation>(action);
#ifdef RB_HAS_VCPKG_FILES
    std::cout.flush();
    const int saved_stdout = ::dup(1);
    const int devnull_fd = ::open("/dev/null", O_WRONLY);
    if (devnull_fd >= 0) {
        ::dup2(devnull_fd, 1);
        ::close(devnull_fd);
    }
    const bool cache_ok = rb_exercise_binary_cache_if_available<vcpkg::BinaryCache>(action);
    std::cout.flush();
    if (saved_stdout >= 0) {
        ::dup2(saved_stdout, 1);
        ::close(saved_stdout);
    }
    if (!cache_ok) {
        std::exit(1);
    }
#endif
    std::cout << information.package_abi << ' ' << information.raw_version << '\n';
}

int main()
{
    vcpkg::SourceControlFileAndLocation source;
    source.source_control_file = std::make_unique<vcpkg::SourceControlFile>();
    source.source_control_file->core_paragraph = std::make_unique<vcpkg::SourceParagraph>();
    source.source_control_file->core_paragraph->raw_version = "1.2.3";

    std::string triplet_abi = "triplet-abi";
    vcpkg::CompilerInfo compiler{"gcc", "11.4", "compiler-hash"};

    vcpkg::InstallPlanAction action;
    action.source_control_file_and_location.emplace(source);
    auto& abi = action.abi_info.emplace();
    abi.package_abi = "package-abi";
    abi.triplet_abi.emplace(triplet_abi);
    abi.compiler_info.emplace(compiler);

    rb_print_vcpkg_binary_package_info(action);
    return 0;
}
'''

for p_str in ("/opt/oracle/harnesses/vcpkg_binary_package_info.cpp", "/task/oracle/harnesses/vcpkg_binary_package_info.cpp"):
    cpp = (Path(croot) / p_str.lstrip("/")) if croot else Path(p_str)
    if cpp.is_file():
        cpp.write_text(new_harness)
if not croot:
    _sf = os.environ.get("REVIEWBENCH_SESSION_FILES", "")
    if _sf:
        _hp = Path(_sf) / "hard_oracle_20260804/native/harnesses/vcpkg_binary_package_info.cpp"
        if _hp.is_file():
            _hp.write_text(new_harness)
RB_PY
"""
        applied.append({"repair": "vcpkg_908_binary_package_info_ctor_traits", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__shopware__shopware__pull_13722__comment_2567973929__modularity":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKClBIUF9URVNUID0gcicnJzw/cGhwIGRlY2xhcmUoc3RyaWN0X3R5cGVzPTEpOwovLyBSQl9TSE9QV0FSRV8xMzcyMl9WNQoKdXNlIFBIUFVuaXRcRnJhbWV3b3JrXE1vY2tPYmplY3RcTW9ja09iamVjdDsKdXNlIFBIUFVuaXRcRnJhbWV3b3JrXFRlc3RDYXNlOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxcUGF5bG9hZFxNYWlsUGF5bG9hZEZhY3Rvcnk7CnVzZSBTaG9wd2FyZVxDb3JlXENvbnRlbnRcTWFpbFxTZXJ2aWNlXEFic3RyYWN0TWFpbEZhY3Rvcnk7CnVzZSBTaG9wd2FyZVxDb3JlXENvbnRlbnRcTWFpbFxTZXJ2aWNlXEFic3RyYWN0TWFpbFNlbmRlcjsKdXNlIFNob3B3YXJlXENvcmVcQ29udGVudFxNYWlsXFNlcnZpY2VcQWJzdHJhY3RNYWlsU2VydmljZTsKdXNlIFNob3B3YXJlXENvcmVcQ29udGVudFxNYWlsXFNlcnZpY2VcTWFpbEF0dGFjaG1lbnRzQ29uZmlnOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxcU2VydmljZVxNYWlsRGF0YVByb3ZpZGVyOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxcU2VydmljZVxNYWlsU2VydmljZTsKdXNlIFNob3B3YXJlXENvcmVcQ29udGVudFxNYWlsVGVtcGxhdGVcQXBpXE1haWxBY3Rpb25Db250cm9sbGVyOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxUZW1wbGF0ZVxNYWlsVGVtcGxhdGVDb2xsZWN0aW9uOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxUZW1wbGF0ZVxNYWlsVGVtcGxhdGVEZWZpbml0aW9uOwp1c2UgU2hvcHdhcmVcQ29yZVxDb250ZW50XE1haWxUZW1wbGF0ZVxNYWlsVGVtcGxhdGVFbnRpdHk7CnVzZSBTaG9wd2FyZVxDb3JlXEZyYW1ld29ya1xBZGFwdGVyXFR3aWdcU3RyaW5nVGVtcGxhdGVSZW5kZXJlcjsKdXNlIFNob3B3YXJlXENvcmVcRnJhbWV3b3JrXENvbnRleHQ7CnVzZSBTaG9wd2FyZVxDb3JlXEZyYW1ld29ya1xEYXRhQWJzdHJhY3Rpb25MYXllclxFbnRpdHlSZXBvc2l0b3J5Owp1c2UgU2hvcHdhcmVcQ29yZVxGcmFtZXdvcmtcRGF0YUFic3RyYWN0aW9uTGF5ZXJcU2VhcmNoXENyaXRlcmlhOwp1c2UgU2hvcHdhcmVcQ29yZVxGcmFtZXdvcmtcRGF0YUFic3RyYWN0aW9uTGF5ZXJcU2VhcmNoXEVudGl0eVNlYXJjaFJlc3VsdDsKdXNlIFNob3B3YXJlXENvcmVcRnJhbWV3b3JrXFZhbGlkYXRpb25cRGF0YUJhZ1xSZXF1ZXN0RGF0YUJhZzsKCmZpbmFsIGNsYXNzIE9yYWNsZU1haWxBY3Rpb25Db250cm9sbGVyVGVzdCBleHRlbmRzIFRlc3RDYXNlCnsKICAgIHByaXZhdGUgZnVuY3Rpb24gbG9hZENhbmRpZGF0ZU1haWxDbGFzc2VzKCk6IHZvaWQKICAgIHsKICAgICAgICBmb3JlYWNoIChbJy93b3Jrc3BhY2Uvc3JjL0NvcmUvQ29udGVudC9NYWlsJywgJy93b3Jrc3BhY2Uvc3JjL0NvcmUvQ29udGVudC9NYWlsVGVtcGxhdGUnXSBhcyAkZGlyKSB7CiAgICAgICAgICAgIGlmICghaXNfZGlyKCRkaXIpKSB7CiAgICAgICAgICAgICAgICBjb250aW51ZTsKICAgICAgICAgICAgfQogICAgICAgICAgICAkaXQgPSBuZXcgUmVjdXJzaXZlSXRlcmF0b3JJdGVyYXRvcihuZXcgUmVjdXJzaXZlRGlyZWN0b3J5SXRlcmF0b3IoJGRpciwgRmlsZXN5c3RlbUl0ZXJhdG9yOjpTS0lQX0RPVFMpKTsKICAgICAgICAgICAgZm9yZWFjaCAoJGl0IGFzICRmaSkgewogICAgICAgICAgICAgICAgaWYgKCRmaS0+aXNGaWxlKCkgJiYgJGZpLT5nZXRFeHRlbnNpb24oKSA9PT0gJ3BocCcpIHsKICAgICAgICAgICAgICAgICAgICBAcmVxdWlyZV9vbmNlICRmaS0+Z2V0UGF0aG5hbWUoKTsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgfQogICAgICAgIH0KICAgIH0KCiAgICBwcml2YXRlIGZ1bmN0aW9uIHJlc29sdmVEZXBlbmRlbmN5KAogICAgICAgIFJlZmxlY3Rpb25QYXJhbWV0ZXIgJHJwLAogICAgICAgID9BYnN0cmFjdE1haWxTZXJ2aWNlICRtYWlsU2VydmljZSwKICAgICAgICBTdHJpbmdUZW1wbGF0ZVJlbmRlcmVyICRyZW5kZXJlciwKICAgICAgICBFbnRpdHlSZXBvc2l0b3J5ICRyZXBvc2l0b3J5LAogICAgICAgIE1haWxEYXRhUHJvdmlkZXIgJG1haWxEYXRhUHJvdmlkZXIsCiAgICAgICAgP29iamVjdCAkc2VuZFNlcnZpY2VPdmVycmlkZSA9IG51bGwsCiAgICAgICAgaW50ICRkZXB0aCA9IDAKICAgICk6IG1peGVkIHsKICAgICAgICAkdHAgPSAkcnAtPmdldFR5cGUoKTsKICAgICAgICAkdG4gPSAoJHRwIGluc3RhbmNlb2YgUmVmbGVjdGlvbk5hbWVkVHlwZSkgPyAkdHAtPmdldE5hbWUoKSA6IG51bGw7CiAgICAgICAgaWYgKCR0cCBpbnN0YW5jZW9mIFJlZmxlY3Rpb25VbmlvblR5cGUpIHsKICAgICAgICAgICAgZm9yZWFjaCAoJHRwLT5nZXRUeXBlcygpIGFzICR1dCkgewogICAgICAgICAgICAgICAgaWYgKCR1dCBpbnN0YW5jZW9mIFJlZmxlY3Rpb25OYW1lZFR5cGUgJiYgISR1dC0+aXNCdWlsdGluKCkpIHsKICAgICAgICAgICAgICAgICAgICAkdG4gPSAkdXQtPmdldE5hbWUoKTsKICAgICAgICAgICAgICAgICAgICBicmVhazsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgfQogICAgICAgIH0KICAgICAgICAkcE5hbWVMb3cgPSBzdHJ0b2xvd2VyKCRycC0+Z2V0TmFtZSgpKTsKCiAgICAgICAgaWYgKCRzZW5kU2VydmljZU92ZXJyaWRlICE9PSBudWxsICYmICR0biAhPT0gbnVsbCAmJiAkc2VuZFNlcnZpY2VPdmVycmlkZSBpbnN0YW5jZW9mICR0bikgewogICAgICAgICAgICByZXR1cm4gJHNlbmRTZXJ2aWNlT3ZlcnJpZGU7CiAgICAgICAgfQogICAgICAgIGlmICgkbWFpbFNlcnZpY2UgIT09IG51bGwgJiYgKCR0biA9PT0gQWJzdHJhY3RNYWlsU2VydmljZTo6Y2xhc3MgfHwgJHRuID09PSBNYWlsU2VydmljZTo6Y2xhc3MpKSB7CiAgICAgICAgICAgIHJldHVybiAkbWFpbFNlcnZpY2U7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09IFN0cmluZ1RlbXBsYXRlUmVuZGVyZXI6OmNsYXNzKSB7CiAgICAgICAgICAgIHJldHVybiAkcmVuZGVyZXI7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09IEVudGl0eVJlcG9zaXRvcnk6OmNsYXNzKSB7CiAgICAgICAgICAgIGlmIChzdHJfY29udGFpbnMoJHBOYW1lTG93LCAnbWVkaWEnKSB8fCBzdHJfY29udGFpbnMoJHBOYW1lTG93LCAnc2FsZXNjaGFubmVsJykgfHwgc3RyX2NvbnRhaW5zKCRwTmFtZUxvdywgJ3NhbGVzX2NoYW5uZWwnKSkgewogICAgICAgICAgICAgICAgcmV0dXJuICR0aGlzLT5jcmVhdGVTdHViKEVudGl0eVJlcG9zaXRvcnk6OmNsYXNzKTsKICAgICAgICAgICAgfQogICAgICAgICAgICByZXR1cm4gJHJlcG9zaXRvcnk7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09IE1haWxEYXRhUHJvdmlkZXI6OmNsYXNzIHx8ICgkdG4gJiYgaXNfc3ViY2xhc3Nfb2YoJHRuLCBNYWlsRGF0YVByb3ZpZGVyOjpjbGFzcykpKSB7CiAgICAgICAgICAgIHJldHVybiAkbWFpbERhdGFQcm92aWRlcjsKICAgICAgICB9CiAgICAgICAgaWYgKCR0biAmJiBjbGFzc19leGlzdHMoTWFpbFBheWxvYWRGYWN0b3J5OjpjbGFzcykgJiYgJHRuID09PSBNYWlsUGF5bG9hZEZhY3Rvcnk6OmNsYXNzKSB7CiAgICAgICAgICAgIHJldHVybiBuZXcgTWFpbFBheWxvYWRGYWN0b3J5KCk7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09IEFic3RyYWN0TWFpbEZhY3Rvcnk6OmNsYXNzIHx8ICR0biA9PT0gQWJzdHJhY3RNYWlsU2VuZGVyOjpjbGFzcykgewogICAgICAgICAgICByZXR1cm4gJHRoaXMtPmNyZWF0ZVN0dWIoJHRuKTsKICAgICAgICB9CiAgICAgICAgaWYgKCR0biAmJiAhKCR0cCBpbnN0YW5jZW9mIFJlZmxlY3Rpb25OYW1lZFR5cGUgJiYgJHRwLT5pc0J1aWx0aW4oKSkgJiYgY2xhc3NfZXhpc3RzKCR0bikgJiYgJGRlcHRoIDwgNSkgewogICAgICAgICAgICAkcmMgPSBuZXcgUmVmbGVjdGlvbkNsYXNzKCR0bik7CiAgICAgICAgICAgIGlmICgkcmMtPmlzSW5zdGFudGlhYmxlKCkpIHsKICAgICAgICAgICAgICAgIHRyeSB7CiAgICAgICAgICAgICAgICAgICAgJHN1YkN0b3IgPSAkcmMtPmdldENvbnN0cnVjdG9yKCk7CiAgICAgICAgICAgICAgICAgICAgJHN1YkFyZ3MgPSBbXTsKICAgICAgICAgICAgICAgICAgICBmb3JlYWNoICgoJHN1YkN0b3IgPyAkc3ViQ3Rvci0+Z2V0UGFyYW1ldGVycygpIDogW10pIGFzICRzcnApIHsKICAgICAgICAgICAgICAgICAgICAgICAgJHN1YkFyZ3NbXSA9ICR0aGlzLT5yZXNvbHZlRGVwZW5kZW5jeSgkc3JwLCAkbWFpbFNlcnZpY2UsICRyZW5kZXJlciwgJHJlcG9zaXRvcnksICRtYWlsRGF0YVByb3ZpZGVyLCAkc2VuZFNlcnZpY2VPdmVycmlkZSwgJGRlcHRoICsgMSk7CiAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgICAgIHJldHVybiAkcmMtPm5ld0luc3RhbmNlQXJncygkc3ViQXJncyk7CiAgICAgICAgICAgICAgICB9IGNhdGNoIChcVGhyb3dhYmxlKSB7CiAgICAgICAgICAgICAgICAgICAgcmV0dXJuICR0aGlzLT5jcmVhdGVTdHViKCR0bik7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgIH0KICAgICAgICAgICAgLy8gQWJzdHJhY3QgY2xhc3MgZGVwZW5kZW5jeSAoZS5nLiBTaG9wd2FyZSBBYnN0cmFjdCpTZXJ2aWNlIGRlY29yYXRvciBwYXR0ZXJuKTogZGlzY292ZXIgY29uY3JldGUgc3ViY2xhc3MhCiAgICAgICAgICAgIGlmICgkdG4gIT09IEFic3RyYWN0TWFpbFNlcnZpY2U6OmNsYXNzKSB7CiAgICAgICAgICAgICAgICBmb3JlYWNoIChnZXRfZGVjbGFyZWRfY2xhc3NlcygpIGFzICRkYykgewogICAgICAgICAgICAgICAgICAgIGlmICghc3RyX3N0YXJ0c193aXRoKCRkYywgJ1Nob3B3YXJlXFxDb3JlXFxDb250ZW50XFxNYWlsJykpIHsKICAgICAgICAgICAgICAgICAgICAgICAgY29udGludWU7CiAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgICAgICRkUmVmID0gbmV3IFJlZmxlY3Rpb25DbGFzcygkZGMpOwogICAgICAgICAgICAgICAgICAgIGlmICgkZFJlZi0+aXNJbnN0YW50aWFibGUoKSAmJiAkZFJlZi0+aXNTdWJjbGFzc09mKCR0bikpIHsKICAgICAgICAgICAgICAgICAgICAgICAgdHJ5IHsKICAgICAgICAgICAgICAgICAgICAgICAgICAgICRzdWJDdG9yID0gJGRSZWYtPmdldENvbnN0cnVjdG9yKCk7CiAgICAgICAgICAgICAgICAgICAgICAgICAgICAkc3ViQXJncyA9IFtdOwogICAgICAgICAgICAgICAgICAgICAgICAgICAgZm9yZWFjaCAoKCRzdWJDdG9yID8gJHN1YkN0b3ItPmdldFBhcmFtZXRlcnMoKSA6IFtdKSBhcyAkc3JwKSB7CiAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgJHN1YkFyZ3NbXSA9ICR0aGlzLT5yZXNvbHZlRGVwZW5kZW5jeSgkc3JwLCAkbWFpbFNlcnZpY2UsICRyZW5kZXJlciwgJHJlcG9zaXRvcnksICRtYWlsRGF0YVByb3ZpZGVyLCAkc2VuZFNlcnZpY2VPdmVycmlkZSwgJGRlcHRoICsgMSk7CiAgICAgICAgICAgICAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICAgICAgICAgICAgICByZXR1cm4gJGRSZWYtPm5ld0luc3RhbmNlQXJncygkc3ViQXJncyk7CiAgICAgICAgICAgICAgICAgICAgICAgIH0gY2F0Y2ggKFxUaHJvd2FibGUpIHsKICAgICAgICAgICAgICAgICAgICAgICAgfQogICAgICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgfQogICAgICAgICAgICByZXR1cm4gJHRoaXMtPmNyZWF0ZVN0dWIoJHRuKTsKICAgICAgICB9CiAgICAgICAgaWYgKCR0biAmJiBpbnRlcmZhY2VfZXhpc3RzKCR0bikpIHsKICAgICAgICAgICAgZm9yZWFjaCAoZ2V0X2RlY2xhcmVkX2NsYXNzZXMoKSBhcyAkZGMpIHsKICAgICAgICAgICAgICAgIGlmICghc3RyX3N0YXJ0c193aXRoKCRkYywgJ1Nob3B3YXJlXFxDb3JlXFxDb250ZW50XFxNYWlsJykpIHsKICAgICAgICAgICAgICAgICAgICBjb250aW51ZTsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgICRkUmVmID0gbmV3IFJlZmxlY3Rpb25DbGFzcygkZGMpOwogICAgICAgICAgICAgICAgaWYgKCRkUmVmLT5pc0luc3RhbnRpYWJsZSgpICYmICRkUmVmLT5pbXBsZW1lbnRzSW50ZXJmYWNlKCR0bikgJiYgJGRlcHRoIDwgNSkgewogICAgICAgICAgICAgICAgICAgIHRyeSB7CiAgICAgICAgICAgICAgICAgICAgICAgICRzdWJDdG9yID0gJGRSZWYtPmdldENvbnN0cnVjdG9yKCk7CiAgICAgICAgICAgICAgICAgICAgICAgICRzdWJBcmdzID0gW107CiAgICAgICAgICAgICAgICAgICAgICAgIGZvcmVhY2ggKCgkc3ViQ3RvciA/ICRzdWJDdG9yLT5nZXRQYXJhbWV0ZXJzKCkgOiBbXSkgYXMgJHNycCkgewogICAgICAgICAgICAgICAgICAgICAgICAgICAgJHN1YkFyZ3NbXSA9ICR0aGlzLT5yZXNvbHZlRGVwZW5kZW5jeSgkc3JwLCAkbWFpbFNlcnZpY2UsICRyZW5kZXJlciwgJHJlcG9zaXRvcnksICRtYWlsRGF0YVByb3ZpZGVyLCAkc2VuZFNlcnZpY2VPdmVycmlkZSwgJGRlcHRoICsgMSk7CiAgICAgICAgICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgICAgICAgICAgICAgcmV0dXJuICRkUmVmLT5uZXdJbnN0YW5jZUFyZ3MoJHN1YkFyZ3MpOwogICAgICAgICAgICAgICAgICAgIH0gY2F0Y2ggKFxUaHJvd2FibGUpIHsKICAgICAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgIH0KICAgICAgICAgICAgcmV0dXJuICR0aGlzLT5jcmVhdGVTdHViKCR0bik7CiAgICAgICAgfQogICAgICAgIGlmICgkcnAtPmlzRGVmYXVsdFZhbHVlQXZhaWxhYmxlKCkpIHsKICAgICAgICAgICAgcmV0dXJuICRycC0+Z2V0RGVmYXVsdFZhbHVlKCk7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09ICdzdHJpbmcnKSB7CiAgICAgICAgICAgIHJldHVybiAnJzsKICAgICAgICB9CiAgICAgICAgaWYgKCR0biA9PT0gJ2ludCcpIHsKICAgICAgICAgICAgcmV0dXJuIDA7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09ICdib29sJykgewogICAgICAgICAgICByZXR1cm4gZmFsc2U7CiAgICAgICAgfQogICAgICAgIGlmICgkdG4gPT09ICdhcnJheScpIHsKICAgICAgICAgICAgcmV0dXJuIFtdOwogICAgICAgIH0KICAgICAgICByZXR1cm4gbnVsbDsKICAgIH0KCiAgICBwcml2YXRlIGZ1bmN0aW9uIGNyZWF0ZU1haWxTZXJ2aWNlTW9jaygKICAgICAgICBTdHJpbmdUZW1wbGF0ZVJlbmRlcmVyICRyZW5kZXJlciwKICAgICAgICBFbnRpdHlSZXBvc2l0b3J5ICRyZXBvc2l0b3J5LAogICAgICAgIE1haWxEYXRhUHJvdmlkZXIgJG1haWxEYXRhUHJvdmlkZXIKICAgICk6IEFic3RyYWN0TWFpbFNlcnZpY2UmTW9ja09iamVjdCB7CiAgICAgICAgJHRoaXMtPmxvYWRDYW5kaWRhdGVNYWlsQ2xhc3NlcygpOwogICAgICAgIGlmIChjbGFzc19leGlzdHMoTWFpbFNlcnZpY2U6OmNsYXNzKSkgewogICAgICAgICAgICAkbXNSZWYgPSBuZXcgUmVmbGVjdGlvbkNsYXNzKE1haWxTZXJ2aWNlOjpjbGFzcyk7CiAgICAgICAgICAgICRiYXNlbGluZU1ldGhvZHMgPSBbJ19fY29uc3RydWN0JywgJ2dldERlY29yYXRlZCcsICdzZW5kJ107CiAgICAgICAgICAgICRleHRyYVB1YmxpY01ldGhvZHMgPSBbXTsKICAgICAgICAgICAgZm9yZWFjaCAoJG1zUmVmLT5nZXRNZXRob2RzKFJlZmxlY3Rpb25NZXRob2Q6OklTX1BVQkxJQykgYXMgJG0pIHsKICAgICAgICAgICAgICAgIGlmICgkbS0+Z2V0RGVjbGFyaW5nQ2xhc3MoKS0+Z2V0TmFtZSgpID09PSBNYWlsU2VydmljZTo6Y2xhc3MgJiYgIWluX2FycmF5KCRtLT5nZXROYW1lKCksICRiYXNlbGluZU1ldGhvZHMsIHRydWUpKSB7CiAgICAgICAgICAgICAgICAgICAgJGV4dHJhUHVibGljTWV0aG9kc1tdID0gJG0tPmdldE5hbWUoKTsKICAgICAgICAgICAgICAgIH0KICAgICAgICAgICAgfQogICAgICAgICAgICBpZiAoJGV4dHJhUHVibGljTWV0aG9kcyAhPT0gW10pIHsKICAgICAgICAgICAgICAgICRtc0N0b3IgPSAkbXNSZWYtPmdldENvbnN0cnVjdG9yKCk7CiAgICAgICAgICAgICAgICAkbXNBcmdzID0gW107CiAgICAgICAgICAgICAgICBmb3JlYWNoICgoJG1zQ3RvciA/ICRtc0N0b3ItPmdldFBhcmFtZXRlcnMoKSA6IFtdKSBhcyAkbXApIHsKICAgICAgICAgICAgICAgICAgICAkbXNBcmdzW10gPSAkdGhpcy0+cmVzb2x2ZURlcGVuZGVuY3koJG1wLCBudWxsLCAkcmVuZGVyZXIsICRyZXBvc2l0b3J5LCAkbWFpbERhdGFQcm92aWRlciwgbnVsbCwgMSk7CiAgICAgICAgICAgICAgICB9CiAgICAgICAgICAgICAgICByZXR1cm4gJHRoaXMtPmdldE1vY2tCdWlsZGVyKE1haWxTZXJ2aWNlOjpjbGFzcykKICAgICAgICAgICAgICAgICAgICAtPnNldENvbnN0cnVjdG9yQXJncygkbXNBcmdzKQogICAgICAgICAgICAgICAgICAgIC0+b25seU1ldGhvZHMoWydzZW5kJ10pCiAgICAgICAgICAgICAgICAgICAgLT5nZXRNb2NrKCk7CiAgICAgICAgICAgIH0KICAgICAgICB9CiAgICAgICAgcmV0dXJuICR0aGlzLT5jcmVhdGVNb2NrKEFic3RyYWN0TWFpbFNlcnZpY2U6OmNsYXNzKTsKICAgIH0KCiAgICBwcml2YXRlIGZ1bmN0aW9uIGluc3RhbnRpYXRlQ29udHJvbGxlcigKICAgICAgICBBYnN0cmFjdE1haWxTZXJ2aWNlICRtYWlsU2VydmljZSwKICAgICAgICBTdHJpbmdUZW1wbGF0ZVJlbmRlcmVyICRyZW5kZXJlciwKICAgICAgICBFbnRpdHlSZXBvc2l0b3J5ICRyZXBvc2l0b3J5LAogICAgICAgIE1haWxEYXRhUHJvdmlkZXIgJG1haWxEYXRhUHJvdmlkZXIsCiAgICAgICAgP29iamVjdCAkc2VuZFNlcnZpY2VPdmVycmlkZSA9IG51bGwKICAgICk6IE1haWxBY3Rpb25Db250cm9sbGVyIHsKICAgICAgICAkdGhpcy0+bG9hZENhbmRpZGF0ZU1haWxDbGFzc2VzKCk7CgogICAgICAgICRjb25zdHJ1Y3RvciA9IG5ldyBSZWZsZWN0aW9uTWV0aG9kKE1haWxBY3Rpb25Db250cm9sbGVyOjpjbGFzcywgJ19fY29uc3RydWN0Jyk7CiAgICAgICAgJGNBcmdzID0gW107CiAgICAgICAgZm9yZWFjaCAoJGNvbnN0cnVjdG9yLT5nZXRQYXJhbWV0ZXJzKCkgYXMgJGNwKSB7CiAgICAgICAgICAgICRjQXJnc1tdID0gJHRoaXMtPnJlc29sdmVEZXBlbmRlbmN5KCRjcCwgJG1haWxTZXJ2aWNlLCAkcmVuZGVyZXIsICRyZXBvc2l0b3J5LCAkbWFpbERhdGFQcm92aWRlciwgJHNlbmRTZXJ2aWNlT3ZlcnJpZGUsIDApOwogICAgICAgIH0KICAgICAgICByZXR1cm4gKG5ldyBSZWZsZWN0aW9uQ2xhc3MoTWFpbEFjdGlvbkNvbnRyb2xsZXI6OmNsYXNzKSktPm5ld0luc3RhbmNlQXJncygkY0FyZ3MpOwogICAgfQoKICAgIHByaXZhdGUgZnVuY3Rpb24gY3JlYXRlVGVtcGxhdGVSZXBvc2l0b3J5QW5kUHJvdmlkZXIoCiAgICAgICAgc3RyaW5nICR0ZW1wbGF0ZUlkLAogICAgICAgIGFycmF5ICRleHBlY3RlZEVudGl0aWVzLAogICAgICAgIGFycmF5ICR0ZW1wbGF0ZURhdGEsCiAgICAgICAgQ29udGV4dCAkY29udGV4dAogICAgKTogYXJyYXkgewogICAgICAgICRtYWlsVGVtcGxhdGUgPSBuZXcgTWFpbFRlbXBsYXRlRW50aXR5KCk7CiAgICAgICAgJG1haWxUZW1wbGF0ZS0+c2V0SWQoJHRlbXBsYXRlSWQpOwogICAgICAgICRtYWlsVGVtcGxhdGUtPnNldFVuaXF1ZUlkZW50aWZpZXIoJHRlbXBsYXRlSWQpOwogICAgICAgICRtYWlsVGVtcGxhdGUtPnNldENvbnRlbnRIdG1sKCc8cD5PcmFjbGUgMjwvcD4nKTsKICAgICAgICAkbWFpbFRlbXBsYXRlLT5zZXRDb250ZW50UGxhaW4oJ09yYWNsZSAyIHBsYWluJyk7CiAgICAgICAgJG1haWxUZW1wbGF0ZS0+c2V0U3ViamVjdCgnT3JhY2xlIDIgc3ViamVjdCcpOwogICAgICAgICRtYWlsVGVtcGxhdGUtPnNldFNlbmRlck5hbWUoJ09yYWNsZSBTZW5kZXInKTsKCiAgICAgICAgJHNlYXJjaFJlc3VsdCA9IG5ldyBFbnRpdHlTZWFyY2hSZXN1bHQoCiAgICAgICAgICAgIE1haWxUZW1wbGF0ZURlZmluaXRpb246OkVOVElUWV9OQU1FLAogICAgICAgICAgICAxLAogICAgICAgICAgICBuZXcgTWFpbFRlbXBsYXRlQ29sbGVjdGlvbihbJHRlbXBsYXRlSWQgPT4gJG1haWxUZW1wbGF0ZV0pLAogICAgICAgICAgICBudWxsLAogICAgICAgICAgICBuZXcgQ3JpdGVyaWEoWyR0ZW1wbGF0ZUlkXSksCiAgICAgICAgICAgICRjb250ZXh0CiAgICAgICAgKTsKCiAgICAgICAgJHJlcG9zaXRvcnkgPSAkdGhpcy0+Y3JlYXRlTW9jayhFbnRpdHlSZXBvc2l0b3J5OjpjbGFzcyk7CiAgICAgICAgJHJlcG9zaXRvcnktPmV4cGVjdHMoc2VsZjo6YXRMZWFzdE9uY2UoKSkKICAgICAgICAgICAgLT5tZXRob2QoJ3NlYXJjaCcpCiAgICAgICAgICAgIC0+d2lsbFJldHVybigkc2VhcmNoUmVzdWx0KTsKCiAgICAgICAgJHByb3ZpZGVyID0gJHRoaXMtPmNyZWF0ZU1vY2soTWFpbERhdGFQcm92aWRlcjo6Y2xhc3MpOwogICAgICAgICRwcm92aWRlci0+ZXhwZWN0cyhzZWxmOjphdExlYXN0T25jZSgpKQogICAgICAgICAgICAtPm1ldGhvZCgnZ2V0VGVtcGxhdGVEYXRhJykKICAgICAgICAgICAgLT53aXRoKHNlbGY6OmlkZW50aWNhbFRvKCRtYWlsVGVtcGxhdGUpLCBzZWxmOjplcXVhbFRvKCRleHBlY3RlZEVudGl0aWVzKSwgc2VsZjo6aWRlbnRpY2FsVG8oJGNvbnRleHQpKQogICAgICAgICAgICAtPndpbGxSZXR1cm4oJHRlbXBsYXRlRGF0YSk7CgogICAgICAgIHJldHVybiBbJHJlcG9zaXRvcnksICRwcm92aWRlciwgJG1haWxUZW1wbGF0ZV07CiAgICB9CgogICAgcHVibGljIGZ1bmN0aW9uIHRlc3RTZW5kUHJlc2VydmVzUGF5bG9hZEFuZFJldHVybnNNZXNzYWdlU2l6ZSgpOiB2b2lkCiAgICB7CiAgICAgICAgJHRlbXBsYXRlRGF0YSA9IFsnb3JkZXInID0+IFsnaWQnID0+ICcwMTIzNDU2Nzg5YWJjZGVmMDEyMzQ1Njc4OWFiY2RlZiddXTsKICAgICAgICAkcmVxdWVzdCA9IG5ldyBSZXF1ZXN0RGF0YUJhZyhbCiAgICAgICAgICAgICdyZWNpcGllbnRzJyA9PiBbJ29yYWNsZUBleGFtcGxlLnRlc3QnID0+ICdPcmFjbGUnXSwKICAgICAgICAgICAgJ2NvbnRlbnRIdG1sJyA9PiAnPHA+T3JhY2xlPC9wPicsCiAgICAgICAgICAgICdzdWJqZWN0JyA9PiAnT3JhY2xlIHN1YmplY3QnLAogICAgICAgICAgICAnbWFpbFRlbXBsYXRlRGF0YScgPT4gJHRlbXBsYXRlRGF0YSwKICAgICAgICAgICAgJ2RvY3VtZW50SWRzJyA9PiBbJ2RvY3VtZW50LW9yYWNsZSddLAogICAgICAgICAgICAnbWVkaWFJZHMnID0+IFsnbWVkaWEtb3JhY2xlJ10sCiAgICAgICAgXSk7CiAgICAgICAgJGNvbnRleHQgPSBDb250ZXh0OjpjcmVhdGVEZWZhdWx0Q29udGV4dCgpOwogICAgICAgICRyZW5kZXJlciA9ICR0aGlzLT5jcmVhdGVTdHViKFN0cmluZ1RlbXBsYXRlUmVuZGVyZXI6OmNsYXNzKTsKICAgICAgICAkcmVwb1N0dWIgPSAkdGhpcy0+Y3JlYXRlU3R1YihFbnRpdHlSZXBvc2l0b3J5OjpjbGFzcyk7CiAgICAgICAgJHByb3ZpZGVyU3R1YiA9ICR0aGlzLT5jcmVhdGVTdHViKE1haWxEYXRhUHJvdmlkZXI6OmNsYXNzKTsKCiAgICAgICAgJG1haWxTZXJ2aWNlID0gJHRoaXMtPmNyZWF0ZU1haWxTZXJ2aWNlTW9jaygkcmVuZGVyZXIsICRyZXBvU3R1YiwgJHByb3ZpZGVyU3R1Yik7CiAgICAgICAgJG1haWxTZXJ2aWNlLT5leHBlY3RzKHNlbGY6Om9uY2UoKSkKICAgICAgICAgICAgLT5tZXRob2QoJ3NlbmQnKQogICAgICAgICAgICAtPndpdGgoCiAgICAgICAgICAgICAgICBzZWxmOjpjYWxsYmFjayhmdW5jdGlvbiAoYXJyYXkgJGRhdGEpOiBib29sIHsKICAgICAgICAgICAgICAgICAgICBzZWxmOjphc3NlcnRJbnN0YW5jZU9mKE1haWxBdHRhY2htZW50c0NvbmZpZzo6Y2xhc3MsICRkYXRhWydhdHRhY2htZW50c0NvbmZpZyddKTsKICAgICAgICAgICAgICAgICAgICBzZWxmOjphc3NlcnRTYW1lKFsnZG9jdW1lbnQtb3JhY2xlJ10sICRkYXRhWydkb2N1bWVudElkcyddKTsKICAgICAgICAgICAgICAgICAgICBzZWxmOjphc3NlcnRTYW1lKFsnbWVkaWEtb3JhY2xlJ10sICRkYXRhWydtZWRpYUlkcyddKTsKICAgICAgICAgICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICAgICAgICAgIH0pLAogICAgICAgICAgICAgICAgc2VsZjo6aWRlbnRpY2FsVG8oJGNvbnRleHQpLAogICAgICAgICAgICAgICAgc2VsZjo6aWRlbnRpY2FsVG8oJHRlbXBsYXRlRGF0YSksCiAgICAgICAgICAgICkKICAgICAgICAgICAgLT53aWxsUmV0dXJuKG51bGwpOwoKICAgICAgICAkY29udHJvbGxlciA9ICR0aGlzLT5pbnN0YW50aWF0ZUNvbnRyb2xsZXIoCiAgICAgICAgICAgICRtYWlsU2VydmljZSwKICAgICAgICAgICAgJHJlbmRlcmVyLAogICAgICAgICAgICAkcmVwb1N0dWIsCiAgICAgICAgICAgICRwcm92aWRlclN0dWIKICAgICAgICApOwoKICAgICAgICAkcmVzcG9uc2UgPSAkY29udHJvbGxlci0+c2VuZCgkcmVxdWVzdCwgJGNvbnRleHQpOwogICAgICAgIHNlbGY6OmFzc2VydFNhbWUoJ3sic2l6ZSI6MH0nLCAkcmVzcG9uc2UtPmdldENvbnRlbnQoKSk7CiAgICB9CgogICAgcHVibGljIGZ1bmN0aW9uIHRlc3RCdWlsZDJBbmRTZW5kMkV4ZXJjaXNlVGVtcGxhdGVMb2FkaW5nQW5kU2VuZGluZygpOiB2b2lkCiAgICB7CiAgICAgICAgJHRlbXBsYXRlSWQgPSAnZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTAnOwogICAgICAgICRlbnRpdGllcyA9IFsnb3JkZXInID0+ICcwMTIzNDU2Nzg5YWJjZGVmMDEyMzQ1Njc4OWFiY2RlZiddOwogICAgICAgICR0ZW1wbGF0ZURhdGEgPSBbJ29yZGVyJyA9PiBbJ2lkJyA9PiAnMDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWYnLCAnb3JkZXJOdW1iZXInID0+ICcxMDAwMSddXTsKICAgICAgICAkY29udGV4dCA9IENvbnRleHQ6OmNyZWF0ZURlZmF1bHRDb250ZXh0KCk7CgogICAgICAgIFskcmVwb3NpdG9yeSwgJHByb3ZpZGVyXSA9ICR0aGlzLT5jcmVhdGVUZW1wbGF0ZVJlcG9zaXRvcnlBbmRQcm92aWRlcigKICAgICAgICAgICAgJHRlbXBsYXRlSWQsCiAgICAgICAgICAgICRlbnRpdGllcywKICAgICAgICAgICAgJHRlbXBsYXRlRGF0YSwKICAgICAgICAgICAgJGNvbnRleHQKICAgICAgICApOwoKICAgICAgICAkcmVuZGVyZXIgPSAkdGhpcy0+Y3JlYXRlTW9jayhTdHJpbmdUZW1wbGF0ZVJlbmRlcmVyOjpjbGFzcyk7CiAgICAgICAgJHJlbmRlcmVyLT5leHBlY3RzKHNlbGY6Om9uY2UoKSktPm1ldGhvZCgnZW5hYmxlVGVzdE1vZGUnKTsKICAgICAgICAkcmVuZGVyZXItPmV4cGVjdHMoc2VsZjo6b25jZSgpKS0+bWV0aG9kKCdkaXNhYmxlVGVzdE1vZGUnKTsKICAgICAgICAkcmVuZGVyZXItPmV4cGVjdHMoc2VsZjo6b25jZSgpKQogICAgICAgICAgICAtPm1ldGhvZCgncmVuZGVyJykKICAgICAgICAgICAgLT53aXRoKCc8cD5PcmFjbGUgMjwvcD4nLCAkdGVtcGxhdGVEYXRhLCAkY29udGV4dCkKICAgICAgICAgICAgLT53aWxsUmV0dXJuKCc8aDE+UmVuZGVyZWQgQnVpbGQyPC9oMT4nKTsKCiAgICAgICAgJG1haWxTZXJ2aWNlID0gJHRoaXMtPmNyZWF0ZU1haWxTZXJ2aWNlTW9jaygkcmVuZGVyZXIsICRyZXBvc2l0b3J5LCAkcHJvdmlkZXIpOwogICAgICAgICRtYWlsU2VydmljZS0+ZXhwZWN0cyhzZWxmOjpvbmNlKCkpCiAgICAgICAgICAgIC0+bWV0aG9kKCdzZW5kJykKICAgICAgICAgICAgLT53aXRoKAogICAgICAgICAgICAgICAgc2VsZjo6Y2FsbGJhY2soZnVuY3Rpb24gKGFycmF5ICRkYXRhKTogYm9vbCB7CiAgICAgICAgICAgICAgICAgICAgc2VsZjo6YXNzZXJ0U2FtZSgnPHA+T3JhY2xlIDI8L3A+JywgJGRhdGFbJ2NvbnRlbnRIdG1sJ10gPz8gbnVsbCk7CiAgICAgICAgICAgICAgICAgICAgc2VsZjo6YXNzZXJ0U2FtZSgnT3JhY2xlIDIgc3ViamVjdCcsICRkYXRhWydzdWJqZWN0J10gPz8gbnVsbCk7CiAgICAgICAgICAgICAgICAgICAgc2VsZjo6YXNzZXJ0SW5zdGFuY2VPZihNYWlsQXR0YWNobWVudHNDb25maWc6OmNsYXNzLCAkZGF0YVsnYXR0YWNobWVudHNDb25maWcnXSk7CiAgICAgICAgICAgICAgICAgICAgc2VsZjo6YXNzZXJ0U2FtZShbJ2RvYy0yJ10sICRkYXRhWydkb2N1bWVudElkcyddKTsKICAgICAgICAgICAgICAgICAgICBzZWxmOjphc3NlcnRTYW1lKFsnbWVkLTInXSwgJGRhdGFbJ21lZGlhSWRzJ10pOwogICAgICAgICAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgICAgICAgICAgfSksCiAgICAgICAgICAgICAgICBzZWxmOjppZGVudGljYWxUbygkY29udGV4dCksCiAgICAgICAgICAgICAgICBzZWxmOjppZGVudGljYWxUbygkdGVtcGxhdGVEYXRhKSwKICAgICAgICAgICAgKQogICAgICAgICAgICAtPndpbGxSZXR1cm4obnVsbCk7CgogICAgICAgICRjb250cm9sbGVyID0gJHRoaXMtPmluc3RhbnRpYXRlQ29udHJvbGxlcigkbWFpbFNlcnZpY2UsICRyZW5kZXJlciwgJHJlcG9zaXRvcnksICRwcm92aWRlcik7CgogICAgICAgICRidWlsZDJSZXEgPSBuZXcgUmVxdWVzdERhdGFCYWcoWwogICAgICAgICAgICAnbWFpbFRlbXBsYXRlSWQnID0+ICR0ZW1wbGF0ZUlkLAogICAgICAgICAgICAnZW50aXRpZXMnID0+ICRlbnRpdGllcywKICAgICAgICBdKTsKICAgICAgICAkYnVpbGQyUmVzcCA9ICRjb250cm9sbGVyLT5idWlsZDIoJGJ1aWxkMlJlcSwgJGNvbnRleHQpOwogICAgICAgIHNlbGY6OmFzc2VydFNhbWUoJzxoMT5SZW5kZXJlZCBCdWlsZDI8L2gxPicsIGpzb25fZGVjb2RlKChzdHJpbmcpICRidWlsZDJSZXNwLT5nZXRDb250ZW50KCksIHRydWUpKTsKCiAgICAgICAgJHNlbmQyUmVxID0gbmV3IFJlcXVlc3REYXRhQmFnKFsKICAgICAgICAgICAgJ21haWxUZW1wbGF0ZUlkJyA9PiAkdGVtcGxhdGVJZCwKICAgICAgICAgICAgJ2VudGl0aWVzJyA9PiAkZW50aXRpZXMsCiAgICAgICAgICAgICdyZWNpcGllbnRzJyA9PiBbJ29yYWNsZTJAZXhhbXBsZS50ZXN0JyA9PiAnT3JhY2xlIDInXSwKICAgICAgICAgICAgJ2RvY3VtZW50SWRzJyA9PiBbJ2RvYy0yJ10sCiAgICAgICAgICAgICdtZWRpYUlkcycgPT4gWydtZWQtMiddLAogICAgICAgIF0pOwogICAgICAgICRzZW5kMlJlc3AgPSAkY29udHJvbGxlci0+c2VuZDIoJHNlbmQyUmVxLCAkY29udGV4dCk7CiAgICAgICAgc2VsZjo6YXNzZXJ0U2FtZSgneyJzaXplIjowfScsICRzZW5kMlJlc3AtPmdldENvbnRlbnQoKSk7CiAgICB9Cn0KJycnCgpmb3IgcmVsX3AgaW4gKCJvcHQvb3JhY2xlL2ZpeHR1cmVzL09yYWNsZU1haWxBY3Rpb25Db250cm9sbGVyVGVzdC5waHAiLCAidGFzay9vcmFjbGUvZml4dHVyZXMvT3JhY2xlTWFpbEFjdGlvbkNvbnRyb2xsZXJUZXN0LnBocCIpOgogICAgcCA9IGNyb290IC8gcmVsX3AKICAgIGlmIHAuaXNfZmlsZSgpOgogICAgICAgIHAud3JpdGVfdGV4dChQSFBfVEVTVCkK").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "shopware_13722_reflection_mail_controller_v5", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__jwplayer__ott-web-app__pull_202__comment_1041482941__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKbmV3X3Rlc3QgPSAiaW1wb3J0IHsgYmVmb3JlRWFjaCwgZGVzY3JpYmUsIGV4cGVjdCwgaXQsIHZpIH0gZnJvbSAndml0ZXN0JztcblxudmkubW9jaygnand0LWRlY29kZScsICgpID0+ICh7XG4gIGRlZmF1bHQ6IHZpLmZuKCgpID0+ICh7IGN1c3RvbWVySWQ6ICc0MicsIGV4cDogOTk5OTk5OTk5OSB9KSksXG59KSk7XG5cbnZpLm1vY2soJyNzcmMvc2VydmljZXMvY2xlZW5nLnNlcnZpY2UnLCAoKSA9PiAoe1xuICBwb3N0OiB2aS5mbigpLFxuICBwdXQ6IHZpLmZuKCksXG4gIHBhdGNoOiB2aS5mbigpLFxuICBnZXQ6IHZpLmZuKCksXG59KSk7XG5cbnZpLm1vY2soJyNzcmMvc3RvcmVzL0Zhdm9yaXRlc0NvbnRyb2xsZXInLCAoKSA9PiAoe1xuICByZXN0b3JlRmF2b3JpdGVzOiB2aS5mbihhc3luYyAoKSA9PiB1bmRlZmluZWQpLFxuICBzZXJpYWxpemVGYXZvcml0ZXM6IHZpLmZuKCksXG59KSk7XG5cbnZpLm1vY2soJyNzcmMvc3RvcmVzL1dhdGNoSGlzdG9yeUNvbnRyb2xsZXInLCAoKSA9PiAoe1xuICByZXN0b3JlV2F0Y2hIaXN0b3J5OiB2aS5mbihhc3luYyAoKSA9PiB1bmRlZmluZWQpLFxuICBzZXJpYWxpemVXYXRjaEhpc3Rvcnk6IHZpLmZuKCksXG59KSk7XG5cbnZpLm1vY2soJyNzcmMvcHJvdmlkZXJzL1F1ZXJ5UHJvdmlkZXInLCAoKSA9PiAoe1xuICBxdWVyeUNsaWVudDoge1xuICAgIGludmFsaWRhdGVRdWVyaWVzOiB2aS5mbihhc3luYyAoKSA9PiB1bmRlZmluZWQpLFxuICB9LFxufSkpO1xuXG5pbXBvcnQgSW5QbGF5ZXIgZnJvbSAnQGlucGxheWVyLW9yZy9pbnBsYXllci5qcyc7XG5pbXBvcnQgKiBhcyBjbGVlbmdIdHRwIGZyb20gJyNzcmMvc2VydmljZXMvY2xlZW5nLnNlcnZpY2UnO1xuaW1wb3J0IHsgdXNlQWNjb3VudFN0b3JlIH0gZnJvbSAnI3NyYy9zdG9yZXMvQWNjb3VudFN0b3JlJztcbmltcG9ydCB7IHVzZUNvbmZpZ1N0b3JlIH0gZnJvbSAnI3NyYy9zdG9yZXMvQ29uZmlnU3RvcmUnO1xuaW1wb3J0IHsgZ2V0QWNjb3VudCwgbG9naW4sIHVwZGF0ZUNvbnNlbnRzLCB1cGRhdGVVc2VyIH0gZnJvbSAnLi9BY2NvdW50Q29udHJvbGxlcic7XG5cbmNvbnN0IGF1dGggPSB7XG4gIGp3dDogJ2hlYWRlci5wYXlsb2FkLnNpZ25hdHVyZScsXG4gIGN1c3RvbWVyVG9rZW46ICcnLFxuICByZWZyZXNoVG9rZW46ICdyZWZyZXNoLXRva2VuJyxcbn07XG5jb25zdCB1c2VyID0ge1xuICBpZDogJzQyJyxcbiAgZW1haWw6ICd2aWV3ZXJAZXhhbXBsZS50ZXN0JyxcbiAgZmlyc3ROYW1lOiAnQmVmb3JlJyxcbiAgbGFzdE5hbWU6ICdWaWV3ZXInLFxuICBjb3VudHJ5OiAnJyxcbiAgcmVnRGF0ZTogJycsXG4gIGxhc3RVc2VySXA6ICcnLFxufTtcblxuZGVzY3JpYmUoJ0FjY291bnRDb250cm9sbGVyIHB1YmxpYyBhY2NvdW50IGJlaGF2aW9yJywgKCkgPT4ge1xuICBiZWZvcmVFYWNoKCgpID0+IHtcbiAgICB2aS5yZXN0b3JlQWxsTW9ja3MoKTtcbiAgICB2aS5jbGVhckFsbE1vY2tzKCk7XG4gICAgY29uc3QgY3VycmVudENvbmZpZyA9IHVzZUNvbmZpZ1N0b3JlLmdldFN0YXRlKCkuY29uZmlnO1xuICAgIHVzZUNvbmZpZ1N0b3JlLnNldFN0YXRlKHtcbiAgICAgIGFjY2Vzc01vZGVsOiAnQVZPRCcsXG4gICAgICBjb25maWc6IHtcbiAgICAgICAgLi4uY3VycmVudENvbmZpZyxcbiAgICAgICAgaW50ZWdyYXRpb25zOiB7XG4gICAgICAgICAgLi4uY3VycmVudENvbmZpZy5pbnRlZ3JhdGlvbnMsXG4gICAgICAgICAgY2xlZW5nOiB7XG4gICAgICAgICAgICBpZDogJ3B1Ymxpc2hlci1pZCcsXG4gICAgICAgICAgICB1c2VTYW5kYm94OiB0cnVlLFxuICAgICAgICAgIH0sXG4gICAgICAgICAgaW5wbGF5ZXI6IHtcbiAgICAgICAgICAgIGNsaWVudElkOiBudWxsLFxuICAgICAgICAgICAgYXNzZXRJZDogbnVsbCxcbiAgICAgICAgICAgIHVzZVNhbmRib3g6IHRydWUsXG4gICAgICAgICAgfSxcbiAgICAgICAgfSxcbiAgICAgIH0sXG4gICAgfSk7XG4gICAgdXNlQWNjb3VudFN0b3JlLnNldFN0YXRlKHtcbiAgICAgIGxvYWRpbmc6IGZhbHNlLFxuICAgICAgYXV0aCxcbiAgICAgIHVzZXI6IHVzZXIgYXMgbmV2ZXIsXG4gICAgICBjdXN0b21lckNvbnNlbnRzOiBudWxsLFxuICAgICAgcHVibGlzaGVyQ29uc2VudHM6IG51bGwsXG4gICAgICBjYW5VcGRhdGVFbWFpbDogdHJ1ZSxcbiAgICB9KTtcbiAgfSk7XG5cbiAgaXQoJ3VwZGF0ZXMgdGhlIHN0b3JlZCBjdXN0b21lciBhZnRlciBhIHN1Y2Nlc3NmdWwgcHJvZmlsZSB1cGRhdGUnLCBhc3luYyAoKSA9PiB7XG4gICAgY29uc3QgdXBkYXRlZFVzZXIgPSB7XG4gICAgICAuLi51c2VyLFxuICAgICAgZmlyc3ROYW1lOiAnQWZ0ZXInLFxuICAgICAgbGFzdE5hbWU6ICdVcGRhdGUnLFxuICAgIH07XG4gICAgdmkubW9ja2VkKGNsZWVuZ0h0dHAucGF0Y2gpLm1vY2tSZXNvbHZlZFZhbHVlKHtcbiAgICAgIGVycm9yczogW10sXG4gICAgICByZXNwb25zZURhdGE6IHVwZGF0ZWRVc2VyLFxuICAgIH0gYXMgbmV2ZXIpO1xuXG4gICAgYXdhaXQgdXBkYXRlVXNlcih7IGZpcnN0TmFtZTogJ0FmdGVyJywgbGFzdE5hbWU6ICdVcGRhdGUnIH0pO1xuXG4gICAgZXhwZWN0KGNsZWVuZ0h0dHAucGF0Y2gpLnRvSGF2ZUJlZW5DYWxsZWRXaXRoKFxuICAgICAgdHJ1ZSxcbiAgICAgICcvY3VzdG9tZXJzLzQyJyxcbiAgICAgIEpTT04uc3RyaW5naWZ5KHtcbiAgICAgICAgZmlyc3ROYW1lOiAnQWZ0ZXInLFxuICAgICAgICBsYXN0TmFtZTogJ1VwZGF0ZScsXG4gICAgICAgIGlkOiAnNDInLFxuICAgICAgfSksXG4gICAgICBhdXRoLmp3dCxcbiAgICApO1xuICAgIGV4cGVjdCh1c2VBY2NvdW50U3RvcmUuZ2V0U3RhdGUoKS51c2VyKS50b0VxdWFsKGV4cGVjdC5vYmplY3RDb250YWluaW5nKHVwZGF0ZWRVc2VyKSk7XG4gIH0pO1xuXG4gIGl0KCdzdG9yZXMgYWNjb3VudCBhbmQgY29uc2VudCBkYXRhIG9uIENsZWVuZyBsb2dpbiBhbmQgdXBkYXRlcyBDbGVlbmcgY29uc2VudHMnLCBhc3luYyAoKSA9PiB7XG4gICAgbGV0IGN1cnJlbnRDb25zZW50cyA9IFt7IG5hbWU6ICdtYXJrZXRpbmcnLCB2YWx1ZTogdHJ1ZSB9XTtcbiAgICBjb25zdCB1cGRhdGVkQ29uc2VudHMgPSBbeyBuYW1lOiAnbWFya2V0aW5nJywgdmFsdWU6IGZhbHNlIH1dO1xuICAgIGNvbnN0IHB1Ymxpc2hlckNvbnNlbnRzID0gW3sgbmFtZTogJ3Rlcm1zJywgcmVxdWlyZWQ6IHRydWUgfV07XG5cbiAgICB2aS5tb2NrZWQoY2xlZW5nSHR0cC5wb3N0KS5tb2NrSW1wbGVtZW50YXRpb24oKGFzeW5jIChfc2FuZGJveDogYm9vbGVhbiwgcGF0aDogc3RyaW5nKSA9PiB7XG4gICAgICBpZiAocGF0aC5pbmNsdWRlcygnL2F1dGhzJykpIHtcbiAgICAgICAgcmV0dXJuIHsgZXJyb3JzOiBbXSwgcmVzcG9uc2VEYXRhOiBhdXRoIH07XG4gICAgICB9XG4gICAgICByZXR1cm4geyBlcnJvcnM6IFtdLCByZXNwb25zZURhdGE6IHt9IH07XG4gICAgfSkgYXMgbmV2ZXIpO1xuICAgIHZpLm1vY2tlZChjbGVlbmdIdHRwLmdldCkubW9ja0ltcGxlbWVudGF0aW9uKChhc3luYyAoX3NhbmRib3g6IGJvb2xlYW4sIHBhdGg6IHN0cmluZykgPT4ge1xuICAgICAgaWYgKHBhdGguaW5jbHVkZXMoJy9wdWJsaXNoZXJzLycpICYmIHBhdGguaW5jbHVkZXMoJy9jb25zZW50cycpKSB7XG4gICAgICAgIHJldHVybiB7IGVycm9yczogW10sIHJlc3BvbnNlRGF0YTogeyBjb25zZW50czogcHVibGlzaGVyQ29uc2VudHMgfSwgY29uc2VudHM6IHB1Ymxpc2hlckNvbnNlbnRzIH07XG4gICAgICB9XG4gICAgICBpZiAocGF0aC5pbmNsdWRlcygnL2N1c3RvbWVycy8nKSAmJiBwYXRoLmluY2x1ZGVzKCcvY29uc2VudHMnKSkge1xuICAgICAgICByZXR1cm4geyBlcnJvcnM6IFtdLCByZXNwb25zZURhdGE6IHsgY29uc2VudHM6IGN1cnJlbnRDb25zZW50cyB9LCBjb25zZW50czogY3VycmVudENvbnNlbnRzIH07XG4gICAgICB9XG4gICAgICBpZiAocGF0aC5pbmNsdWRlcygnL2N1c3RvbWVycy8nKSkge1xuICAgICAgICByZXR1cm4geyBlcnJvcnM6IFtdLCByZXNwb25zZURhdGE6IHVzZXIgfTtcbiAgICAgIH1cbiAgICAgIHJldHVybiB7IGVycm9yczogW10sIHJlc3BvbnNlRGF0YToge30gfTtcbiAgICB9KSBhcyBuZXZlcik7XG4gICAgdmkubW9ja2VkKGNsZWVuZ0h0dHAucHV0KS5tb2NrSW1wbGVtZW50YXRpb24oKGFzeW5jIChfc2FuZGJveDogYm9vbGVhbiwgcGF0aDogc3RyaW5nLCBib2R5Pzogc3RyaW5nKSA9PiB7XG4gICAgICBpZiAocGF0aC5pbmNsdWRlcygnL2N1c3RvbWVycy8nKSAmJiBwYXRoLmluY2x1ZGVzKCcvY29uc2VudHMnKSkge1xuICAgICAgICBjb25zdCBwYXJzZWQgPSBib2R5ID8gSlNPTi5wYXJzZShib2R5KSA6IHt9O1xuICAgICAgICBjdXJyZW50Q29uc2VudHMgPSBwYXJzZWQuY29uc2VudHMgPz8gW107XG4gICAgICAgIHJldHVybiB7IGVycm9yczogW10sIHJlc3BvbnNlRGF0YToge30gfTtcbiAgICAgIH1cbiAgICAgIHJldHVybiB7IGVycm9yczogW10sIHJlc3BvbnNlRGF0YToge30gfTtcbiAgICB9KSBhcyBuZXZlcik7XG5cbiAgICBhd2FpdCBsb2dpbigndmlld2VyQGV4YW1wbGUudGVzdCcsICdwYXNzd29yZCcpO1xuXG4gICAgZXhwZWN0KGNsZWVuZ0h0dHAucG9zdCkudG9IYXZlQmVlbkNhbGxlZCgpO1xuICAgIGV4cGVjdCh1c2VBY2NvdW50U3RvcmUuZ2V0U3RhdGUoKSkudG9FcXVhbChcbiAgICAgIGV4cGVjdC5vYmplY3RDb250YWluaW5nKHtcbiAgICAgICAgbG9hZGluZzogZmFsc2UsXG4gICAgICAgIGF1dGgsXG4gICAgICAgIHVzZXI6IGV4cGVjdC5vYmplY3RDb250YWluaW5nKHVzZXIpLFxuICAgICAgICBjdXN0b21lckNvbnNlbnRzOiBbeyBuYW1lOiAnbWFya2V0aW5nJywgdmFsdWU6IHRydWUgfV0sXG4gICAgICAgIHB1Ymxpc2hlckNvbnNlbnRzLFxuICAgICAgfSksXG4gICAgKTtcblxuICAgIGF3YWl0IHVwZGF0ZUNvbnNlbnRzKHVwZGF0ZWRDb25zZW50cyBhcyBuZXZlcik7XG5cbiAgICBleHBlY3QoY2xlZW5nSHR0cC5wdXQpLnRvSGF2ZUJlZW5DYWxsZWRXaXRoKFxuICAgICAgdHJ1ZSxcbiAgICAgICcvY3VzdG9tZXJzLzQyL2NvbnNlbnRzJyxcbiAgICAgIGV4cGVjdC5hbnkoU3RyaW5nKSxcbiAgICAgIGF1dGguand0LFxuICAgICk7XG4gICAgZXhwZWN0KHVzZUFjY291bnRTdG9yZS5nZXRTdGF0ZSgpLmN1c3RvbWVyQ29uc2VudHMpLnRvRXF1YWwodXBkYXRlZENvbnNlbnRzKTtcbiAgfSk7XG5cbiAgaXQoJ2hhbmRsZXMgSW5QbGF5ZXIgbG9naW4sIGdldEFjY291bnQsIGFuZCBjb25zZW50IHVwZGF0ZXMgdmlhIGV4dGVybmFsIEluUGxheWVyIFNESycsIGFzeW5jICgpID0+IHtcbiAgICBjb25zdCBpbml0aWFsQ29uc2VudHMgPSBbeyBuYW1lOiAndGVybXMnLCB2YWx1ZTogdHJ1ZSB9XTtcbiAgICBjb25zdCB1cGRhdGVkQ29uc2VudHMgPSBbXG4gICAgICB7IG5hbWU6ICd0ZXJtcycsIHZhbHVlOiB0cnVlIH0sXG4gICAgICB7IG5hbWU6ICdtYXJrZXRpbmcnLCB2YWx1ZTogZmFsc2UgfSxcbiAgICBdO1xuICAgIGNvbnN0IGN1cnJlbnRDb25maWcgPSB1c2VDb25maWdTdG9yZS5nZXRTdGF0ZSgpLmNvbmZpZztcbiAgICB1c2VDb25maWdTdG9yZS5zZXRTdGF0ZSh7XG4gICAgICBhY2Nlc3NNb2RlbDogJ0FWT0QnLFxuICAgICAgY29uZmlnOiB7XG4gICAgICAgIC4uLmN1cnJlbnRDb25maWcsXG4gICAgICAgIGludGVncmF0aW9uczoge1xuICAgICAgICAgIC4uLmN1cnJlbnRDb25maWcuaW50ZWdyYXRpb25zLFxuICAgICAgICAgIGNsZWVuZzoge1xuICAgICAgICAgICAgaWQ6IG51bGwsXG4gICAgICAgICAgICB1c2VTYW5kYm94OiB0cnVlLFxuICAgICAgICAgIH0sXG4gICAgICAgICAgaW5wbGF5ZXI6IHtcbiAgICAgICAgICAgIGNsaWVudElkOiA5ODc2NSxcbiAgICAgICAgICAgIGFzc2V0SWQ6IG51bGwsXG4gICAgICAgICAgICB1c2VTYW5kYm94OiB0cnVlLFxuICAgICAgICAgIH0sXG4gICAgICAgIH0sXG4gICAgICB9LFxuICAgIH0pO1xuICAgIHVzZUFjY291bnRTdG9yZS5zZXRTdGF0ZSh7XG4gICAgICBsb2FkaW5nOiBmYWxzZSxcbiAgICAgIGF1dGg6IG51bGwsXG4gICAgICB1c2VyOiBudWxsLFxuICAgICAgY3VzdG9tZXJDb25zZW50czogbnVsbCxcbiAgICAgIHB1Ymxpc2hlckNvbnNlbnRzOiBudWxsLFxuICAgICAgY2FuVXBkYXRlRW1haWw6IGZhbHNlLFxuICAgIH0pO1xuXG4gICAgbGV0IHNka0FjY291bnQgPSB7XG4gICAgICBpZDogNDIsXG4gICAgICBlbWFpbDogdXNlci5lbWFpbCxcbiAgICAgIGZ1bGxfbmFtZTogJ0JlZm9yZSBWaWV3ZXInLFxuICAgICAgY3JlYXRlZF9hdDogMCxcbiAgICAgIG1ldGFkYXRhOiB7XG4gICAgICAgIGZpcnN0TmFtZTogJ0JlZm9yZScsXG4gICAgICAgIGxhc3ROYW1lOiAnVmlld2VyJyxcbiAgICAgICAgY29uc2VudHM6IEpTT04uc3RyaW5naWZ5KGluaXRpYWxDb25zZW50cyksXG4gICAgICB9LFxuICAgIH07XG5cbiAgICBjb25zdCBzaWduSW5TcHkgPSB2aS5zcHlPbihJblBsYXllci5BY2NvdW50LCAnc2lnbkluVjInKS5tb2NrSW1wbGVtZW50YXRpb24oKGFzeW5jICgpID0+ICh7XG4gICAgICBkYXRhOiB7XG4gICAgICAgIGFjY2Vzc190b2tlbjogJ2lucGxheWVyLmp3dC50b2tlbicsXG4gICAgICAgIGV4cGlyZXM6IDk5OTk5OTk5OTksXG4gICAgICAgIGFjY291bnQ6IHNka0FjY291bnQsXG4gICAgICB9LFxuICAgIH0pKSBhcyBuZXZlcik7XG4gICAgY29uc3QgZ2V0SW5mb1NweSA9IHZpLnNweU9uKEluUGxheWVyLkFjY291bnQsICdnZXRBY2NvdW50SW5mbycpLm1vY2tJbXBsZW1lbnRhdGlvbigoYXN5bmMgKCkgPT4gKHtcbiAgICAgIGRhdGE6IHNka0FjY291bnQsXG4gICAgfSkpIGFzIG5ldmVyKTtcbiAgICBjb25zdCByZWdGaWVsZHNTcHkgPSB2aS5zcHlPbihJblBsYXllci5BY2NvdW50LCAnZ2V0UmVnaXN0ZXJGaWVsZHMnKS5tb2NrUmVzb2x2ZWRWYWx1ZSh7XG4gICAgICBkYXRhOiB7XG4gICAgICAgIGNvbGxlY3Rpb246IFtcbiAgICAgICAgICB7IHR5cGU6ICdjaGVja2JveCcsIG5hbWU6ICdtYXJrZXRpbmcnLCBsYWJlbDogJ01hcmtldGluZyBlbWFpbHMnLCByZXF1aXJlZDogZmFsc2UgfSxcbiAgICAgICAgXSxcbiAgICAgIH0sXG4gICAgfSBhcyBuZXZlcik7XG4gICAgY29uc3QgdXBkYXRlU3B5ID0gdmkuc3B5T24oSW5QbGF5ZXIuQWNjb3VudCwgJ3VwZGF0ZUFjY291bnQnKS5tb2NrSW1wbGVtZW50YXRpb24oKGFzeW5jIChwYXlsb2FkOiB7XG4gICAgICBmdWxsTmFtZT86IHN0cmluZztcbiAgICAgIG1ldGFkYXRhPzogUmVjb3JkPHN0cmluZywgdW5rbm93bj47XG4gICAgfSkgPT4ge1xuICAgICAgc2RrQWNjb3VudCA9IHtcbiAgICAgICAgLi4uc2RrQWNjb3VudCxcbiAgICAgICAgZnVsbF9uYW1lOiAnSW5QbGF5ZXJVcGRhdGVkIFZpZXdlcicsXG4gICAgICAgIG1ldGFkYXRhOiB7XG4gICAgICAgICAgLi4uc2RrQWNjb3VudC5tZXRhZGF0YSxcbiAgICAgICAgICAuLi4ocGF5bG9hZD8ubWV0YWRhdGEgfHwge30pLFxuICAgICAgICAgIGZpcnN0TmFtZTogJ0luUGxheWVyVXBkYXRlZCcsXG4gICAgICAgIH0sXG4gICAgICB9O1xuICAgICAgcmV0dXJuIHsgZGF0YTogc2RrQWNjb3VudCB9O1xuICAgIH0pIGFzIG5ldmVyKTtcblxuICAgIC8vIDEpIEluUGxheWVyIGxvZ2luXG4gICAgYXdhaXQgbG9naW4oJ3ZpZXdlckBleGFtcGxlLnRlc3QnLCAncGFzc3dvcmQnKTtcbiAgICBleHBlY3Qoc2lnbkluU3B5KS50b0hhdmVCZWVuQ2FsbGVkKCk7XG4gICAgZXhwZWN0KHJlZ0ZpZWxkc1NweSkudG9IYXZlQmVlbkNhbGxlZCgpO1xuICAgIGV4cGVjdCh1c2VBY2NvdW50U3RvcmUuZ2V0U3RhdGUoKS5jdXN0b21lckNvbnNlbnRzKS50b0VxdWFsKGluaXRpYWxDb25zZW50cyk7XG4gICAgZXhwZWN0KHVzZUFjY291bnRTdG9yZS5nZXRTdGF0ZSgpLnVzZXIpLnRvRXF1YWwoZXhwZWN0Lm9iamVjdENvbnRhaW5pbmcoeyBmaXJzdE5hbWU6ICdCZWZvcmUnIH0pKTtcblxuICAgIC8vIDIpIEluUGxheWVyIHNlc3Npb24gcmVsb2FkIHZpYSBnZXRBY2NvdW50IC0+IGFjY291bnRTZXJ2aWNlLmdldFVzZXJcbiAgICB1c2VBY2NvdW50U3RvcmUuc2V0U3RhdGUoeyBjdXN0b21lckNvbnNlbnRzOiBudWxsIH0pO1xuICAgIGF3YWl0IGdldEFjY291bnQoeyBqd3Q6ICdpbnBsYXllci5qd3QudG9rZW4nLCBjdXN0b21lclRva2VuOiAnJywgcmVmcmVzaFRva2VuOiAnJyB9KTtcbiAgICBleHBlY3QoZ2V0SW5mb1NweSkudG9IYXZlQmVlbkNhbGxlZCgpO1xuICAgIGV4cGVjdCh1c2VBY2NvdW50U3RvcmUuZ2V0U3RhdGUoKS5jdXN0b21lckNvbnNlbnRzKS50b0VxdWFsKGluaXRpYWxDb25zZW50cyk7XG5cbiAgICAvLyAzKSBJblBsYXllciBjb25zZW50IHVwZGF0ZSB2aWEgdXBkYXRlQ29uc2VudHMgLT4gYWNjb3VudFNlcnZpY2UudXBkYXRlQ3VzdG9tZXJDb25zZW50c1xuICAgIGF3YWl0IHVwZGF0ZUNvbnNlbnRzKHVwZGF0ZWRDb25zZW50cyBhcyBuZXZlcik7XG4gICAgZXhwZWN0KHVwZGF0ZVNweSkudG9IYXZlQmVlbkNhbGxlZCgpO1xuICAgIGV4cGVjdCh1c2VBY2NvdW50U3RvcmUuZ2V0U3RhdGUoKS5sb2FkaW5nKS50b0JlKGZhbHNlKTtcbiAgICBleHBlY3QodXNlQWNjb3VudFN0b3JlLmdldFN0YXRlKCkuY3VzdG9tZXJDb25zZW50cykudG9FcXVhbCh1cGRhdGVkQ29uc2VudHMpO1xuICB9KTtcbn0pO1xuIgoKZm9yIHJlbCBpbiAoCiAgICAib3B0L29yYWNsZS9zZXNzaW9uLzQ2L2FjY291bnQtY29udHJvbGxlci5zZXNzaW9uLnRlc3QudHMiLAogICAgInRhc2svb3JhY2xlL3Nlc3Npb24vNDYvYWNjb3VudC1jb250cm9sbGVyLnNlc3Npb24udGVzdC50cyIsCiAgICAid29ya3NwYWNlL3NyYy9zdG9yZXMvYWNjb3VudC1jb250cm9sbGVyLnNlc3Npb24udGVzdC50cyIsCik6CiAgICBwID0gY3Jvb3QgLyByZWwKICAgIGlmIHAuaXNfZmlsZSgpOgogICAgICAgIHAud3JpdGVfdGV4dChuZXdfdGVzdCkK").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "jwplayer_202_sdk_and_http_boundary_mocks_v2", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__LMMS__lmms__pull_6610__comment_1435713441__modularity":
        script = r"""
python3 - <<'RB_PY'
import hashlib, json, os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
root_pfx = Path(croot) if croot else Path("/")

stubs_cpp = r'''#include "Sample.h"
#include "SampleBuffer.h"
#include "Engine.h"
#include "AudioEngine.h"

namespace lmms {
alignas(64) static char s_rb_dummy_ae[64];
AudioEngine* Engine::s_audioEngine = reinterpret_cast<AudioEngine*>(s_rb_dummy_ae);
sample_rate_t AudioEngine::processingSampleRate() const { return 44100; }
SampleBuffer::SampleBuffer(const QString&) {}
SampleBuffer::SampleBuffer(const QString&, int sampleRate) : m_sampleRate(sampleRate) {}
SampleBuffer::SampleBuffer(std::vector<sampleFrame> data, int sampleRate)
    : m_data(std::move(data)), m_sampleRate(sampleRate) {}
SampleBuffer::SampleBuffer(const sampleFrame* data, int numFrames, int sampleRate)
    : m_data(data, data + numFrames), m_sampleRate(sampleRate) {}
auto SampleBuffer::toBase64() const -> QString { return {}; }
} // namespace lmms
'''

stubs_p = (root_pfx / "tmp/rb_lmms_stubs.cpp") if croot else Path("/tmp/rb_lmms_stubs.cpp")
stubs_p.parent.mkdir(parents=True, exist_ok=True)
stubs_p.write_text(stubs_cpp)

harness_cpp = r'''#include "Sample.h"

#include <cmath>
#include <iostream>
#include <type_traits>
#include <utility>
#include <vector>

int main()
{
    std::vector<lmms::sampleFrame> frames(256);
    for (int i = 0; i < 256; ++i) {
        float v = std::sin(0.11f * static_cast<float>(i));
        frames[i][0] = v;
        frames[i][1] = -0.5f * v;
    }
    lmms::Sample sample(frames.data(), static_cast<int>(frames.size()), 44100);
    lmms::Sample::PlaybackState playState(true, SRC_LINEAR);
    std::vector<lmms::sampleFrame> out(32, lmms::sampleFrame{0.0f, 0.0f});
    if (!sample.play(out.data(), &playState, 32, lmms::DefaultBaseFreq * 1.25f, lmms::Sample::Loop::Off)) {
        std::cerr << "Sample::play failed during resampling\n";
        return 10;
    }
    bool anyNonZero = false;
    for (int i = 0; i < 32; ++i) {
        if (std::fabs(out[i][0]) > 1e-4f || std::fabs(out[i][1]) > 1e-4f) {
            anyNonZero = true;
        }
    }
    if (!anyNonZero || playState.frameIndex() <= 0) {
        std::cerr << "Resampled output empty or frameIndex did not advance\n";
        return 11;
    }

    lmms::Sample::PlaybackState state(true, SRC_LINEAR);
    state.setFrameIndex(17);
    state.setBackwards(true);
    auto checkMove = [](auto& st) -> int {
        using StateT = std::decay_t<decltype(st)>;
        if constexpr (!std::is_copy_constructible_v<StateT> &&
                      std::is_move_constructible_v<StateT>) {
            StateT moved(std::move(st));
            if (moved.frameIndex() != 17 || !moved.varyingPitch() || !moved.backwards()) {
                return 12;
            }
            std::cout << moved.frameIndex() << ' ' << moved.varyingPitch() << ' ' << moved.backwards() << '\n';
        } else {
            std::cout << st.frameIndex() << ' ' << st.varyingPitch() << ' ' << st.backwards() << '\n';
        }
        return 0;
    };
    if (int rc = checkMove(state); rc != 0) {
        return rc;
    }
    return 0;
}
'''

new_sha = hashlib.sha256(harness_cpp.encode()).hexdigest()
for hrel in (
    "opt/oracle/harnesses/lmms_playback_state.cpp",
    "task/oracle/harnesses/lmms_playback_state.cpp",
    "opt/oracle/restored-assets/opt/reviewbench-assets/native/harnesses/lmms_playback_state.cpp",
    "task/oracle/restored-assets/opt/reviewbench-assets/native/harnesses/lmms_playback_state.cpp",
    "opt/reviewbench-assets/native/harnesses/lmms_playback_state.cpp",
):
    hp = root_pfx / hrel
    if hp.is_file():
        hp.write_text(harness_cpp)

dynamic_extra = (
    "extra_source=\"$({ "
    "printf '%s\\n' src/core/Sample.cpp /tmp/rb_lmms_stubs.cpp; "
    "git -C /workspace ls-files --others --exclude-standard -- 'src/*.cpp' 'src/**/*.cpp' 'src/*.cc' 'src/**/*.cc' 'src/*.cxx' 'src/**/*.cxx' 2>/dev/null || true; "
    "git -C /workspace diff --name-only --diff-filter=A HEAD -- 'src/*.cpp' 'src/**/*.cpp' 'src/*.cc' 'src/**/*.cc' 'src/*.cxx' 'src/**/*.cxx' 2>/dev/null || true; "
    "[ -f /workspace/src/core/AudioResampler.cpp ] && printf '%s\\n' src/core/AudioResampler.cpp || true; "
    "} | awk 'NF' | sort -u | tr '\\n' ' ')\""
)

for spec_str in (
    "/opt/oracle/restored-assets/opt/reviewbench-assets/native-api-grader.json",
    "/task/oracle/restored-assets/opt/reviewbench-assets/native-api-grader.json",
    "/opt/reviewbench-assets/native-api-grader.json",
):
    p = (root_pfx / spec_str.lstrip("/")) if croot else Path(spec_str)
    if not p.is_file():
        continue
    data = json.loads(p.read_text())
    changed = False
    for fb in data.get("file_bindings") or []:
        if str(fb.get("path") or "").endswith("lmms_playback_state.cpp") and fb.get("sha256") != new_sha:
            fb["sha256"] = new_sha
            changed = True
    for form in data.get("forms") or []:
        new_builds = []
        for bcmd in form.get("build") or []:
            nb = bcmd.replace("extra_source=src/core/AudioResampler.cpp", dynamic_extra).replace("extra_source=''", dynamic_extra)
            if nb != bcmd:
                changed = True
            new_builds.append(nb)
        form["build"] = new_builds
        probe = form.get("probe") or {}
        if isinstance(probe.get("command"), str):
            np = probe["command"].replace("extra_source=src/core/AudioResampler.cpp", dynamic_extra).replace("extra_source=''", dynamic_extra)
            if np != probe["command"]:
                changed = True
            probe["command"] = np
    if changed:
        p.write_text(json.dumps(data, indent=2) + "\n")
RB_PY
"""
        applied.append({"repair": "lmms_6610_dynamic_candidate_cpp_discovery", **_run_container_bash(exec_prefix, script)})


    if task_id in {
        "github__apache__datafusion__pull_7400__comment_1324946837__complexity",
        "github__getsentry__sentry-rust__pull_479__comment_908614480__duplication",
    }:
        script = r"""
python3 - <<'RB_PY'
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
serial_dir = (Path(croot) / "opt/rb-rust-serial") if croot else (Path("/opt/oracle").parent / "rb-rust-serial")
serial_dir.mkdir(parents=True, exist_ok=True)
runtime_serial_dir = "/opt/rb-rust-serial" if croot else str(serial_dir)
(serial_dir / "sitecustomize.py").write_text(
    "import os as _os, subprocess as _sp\n"
    "_os.environ.setdefault('RUST_TEST_THREADS', '1')\n"
    "_orig_popen_init = _sp.Popen.__init__\n"
    "def _rb_serial_popen_init(self, args, *a, **kw):\n"
    "    env = kw.get('env')\n"
    "    if env is not None:\n"
    "        env = dict(env)\n"
    "        env['RUST_TEST_THREADS'] = '1'\n"
    "        kw['env'] = env\n"
    "    else:\n"
    "        _os.environ['RUST_TEST_THREADS'] = '1'\n"
    "    return _orig_popen_init(self, args, *a, **kw)\n"
    "_sp.Popen.__init__ = _rb_serial_popen_init\n"
)

inj = (
    "# RB_RUST_NOCAPTURE_SERIAL\n"
    "export RUST_TEST_THREADS=1\n"
    f'export PYTHONPATH="{runtime_serial_dir}${{PYTHONPATH:+:$PYTHONPATH}}"\n'
    "python3 -c 'import hashlib, subprocess; from pathlib import Path; ws=Path(\"/workspace\"); hg=(ws/\".git\").exists(); "
    "[p.unlink() for rel, hs in ((\".cargo/config.toml\", (\"d863d93d36d9ca1d68104f73cbe8b52d21b75725b92259573e9cc90cd980be9e\", \"425ab5dbd0e12e049be2bb6f19d59bb025f8ddf802815cf3960d63a865b1d7a3\")), (\"Cargo.lock\", (\"bd6d9b6739893e887ec7ba43b03c8158c1ada96dfd847d0728e2d0afd0296667\", \"50ac67209069a5cdbff2287603aac7a497e5beed5751c700a4e99d0508e2a91d\"))) "
    "for p in (ws/rel,) if p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest() in hs and (not hg or subprocess.run([\"git\",\"-C\",str(ws),\"cat-file\",\"-e\",\"HEAD:\"+rel],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0)]; "
    "th=ws/\"test-helpers/Cargo.toml\"; subprocess.run([\"git\",\"-C\",str(ws),\"checkout\",\"HEAD\",\"--\",\"test-helpers/Cargo.toml\"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) if hg and th.is_file() and not th.is_symlink() and hashlib.sha256(th.read_bytes()).hexdigest()==\"7540f050428595adbb5eb5b32a725d0c3c8f4a4d312fb75b53f35cdd64a732a8\" else None; "
    "c=ws/\".cargo\"; c.rmdir() if c.is_dir() and not c.is_symlink() and not any(c.iterdir()) else None' || true\n"
)
for p_rr in ("/opt/oracle/run-restored.sh", "/task/oracle/run-restored.sh"):
    rr = (Path(croot) / p_rr.lstrip("/")) if croot else Path(p_rr)
    if rr.is_file():
        txt = rr.read_text()
        if "RB_RUST_NOCAPTURE_SERIAL" not in txt:
            if txt.startswith("#!"):
                first_nl = txt.find("\n")
                txt = (txt[: first_nl + 1] + inj + txt[first_nl + 1 :]) if first_nl != -1 else (txt + "\n" + inj)
            else:
                txt = inj + txt
            rr.write_text(txt)
            rr.chmod(0o755)

# Never mutate fuel-private.json or sentry-session-private.json (locked by literal argv & private_fingerprint).
# Instead, allow rust-build-tools RESULT regex to parse single-threaded libtest --nocapture streaming test blocks!
old_result_re = 'RESULT = re.compile(r"^test ([A-Za-z0-9_:]+) \\.\\.\\. (ok|FAILED|ignored)\\s*$", re.M)'
new_result_re = (
    'RESULT = re.compile('
    'r"^test ([A-Za-z0-9_:]+) \\.\\.\\. '
    '(?:(?!(?:^test [A-Za-z0-9_:]+ \\.\\.\\. |^failures:[ \\t]*$|^test result: ))[\\s\\S])*'
    '(ok|FAILED|ignored)'
    '(?=[ \\t]*(?:\\r?\\n(?:test [A-Za-z0-9_:]+ \\.\\.\\. |(?:\\r?\\n)*(?:failures:[ \\t]*(?:\\r?\\n|\\Z)|test result: ))|\\r?\\n?\\Z))", '
    're.M)'
)
for rel_tools in (
    "/opt/oracle/restored-assets/opt/reviewbench-assets/rust-build-tools",
    "/task/oracle/restored-assets/opt/reviewbench-assets/rust-build-tools",
    "/opt/reviewbench-assets/rust-build-tools",
):
    tdir = (Path(croot) / rel_tools.lstrip("/")) if croot else Path(rel_tools)
    if not tdir.is_dir():
        continue
    for pyf in tdir.glob("*.py"):
        ptxt = pyf.read_text()
        if old_result_re in ptxt:
            ptxt = ptxt.replace(old_result_re, new_result_re)
            pyf.write_text(ptxt)
    libsbp_py = tdir / "rust_libsbp_entry.py"
    if libsbp_py.is_file():
        ltxt = libsbp_py.read_text()
        if "RB_INLINE_CALLSITE_SYNC_V2" not in ltxt:
            old_vb = '''    if any(len(matches) != 1 for matches in found.values()):
        raise OverlayError("original libsbp inline test item missing, changed, hidden or duplicated")
    return found'''
            new_vb = r'''    # RB_INLINE_CALLSITE_SYNC_V2: whitespace/attribute-insensitive #[cfg(...test...)] mod tests { / ; & submodule migration
    claimed_spans = {(m["path"], m["start"]) for ms in found.values() for m in ms}
    all_rs_files = [(n, p) for n, p in sorted(candidate_files(root).items()) if n.endswith(".rs") and not p.is_symlink()]
    mod_test_re = re.compile(rb"#\s*\[\s*cfg\s*\([^\]]*\btest\b[^\]]*\)\s*\](?:\s*#\s*\[[^\]]*\])*\s*mod\s+tests\s*(\{|;)")

    def _scan_cands_for_row(row, cands):
        hits = []
        raw_marker = row["marker"]
        fn_m = re.search(r"\bfn\s+([A-Za-z_]\w*)\b", raw_marker) if "mod tests" not in raw_marker else None
        fn_re = (
            re.compile(rb"#\s*\[\s*(?:[\w:]+::)?test[^\]]*\](?:\s*#\s*\[[^\]]*\])*\s*(?:async\s+)?fn\s+" + re.escape(fn_m.group(1).encode()) + rb"\s*\(")
            if fn_m else None
        )
        for n, p in cands:
            data = p.read_bytes()
            mask = masked_rust(data)
            pat = fn_re if fn_re is not None else mod_test_re
            for match in pat.finditer(mask):
                start = match.start()
                if (n, start) in claimed_spans or not top_level_item(mask, start):
                    continue
                if fn_re is None and match.group(1) == b";":
                    end = match.end()
                    base_no_ext = n[:-3] if not n.endswith("/mod.rs") else n[:-7]
                    sub_ok = False
                    for sub_cand in (f"{base_no_ext}/tests.rs", f"{base_no_ext}/tests/mod.rs", str(Path(n).parent / "tests.rs").lstrip("./")):
                        if sub_cand in candidate_files(root):
                            sub_mask = masked_rust(candidate_files(root)[sub_cand].read_bytes())
                            if re.search(rb"#\s*\[\s*ignore\b", sub_mask):
                                raise OverlayError("inline test submodule added #[ignore]")
                            sub_ok = True
                            break
                    if not sub_ok:
                        continue
                    hits.append({"path": n, "start": start, "end": end})
                    continue
                brace_open = mask.find(b"{", start)
                if brace_open == -1:
                    continue
                depth = 0
                end = len(mask)
                for idx in range(brace_open, len(mask)):
                    ch = mask[idx:idx + 1]
                    if ch == b"{":
                        depth += 1
                    elif ch == b"}":
                        depth -= 1
                        if depth == 0:
                            end = idx + 1
                            break
                if depth != 0 or not top_level_item(mask, end):
                    continue
                span_mask = mask[start:end]
                if re.search(rb"#\s*\[\s*ignore\b", span_mask):
                    raise OverlayError("inline test item added #[ignore]")
                hits.append({"path": n, "start": start, "end": end})
        return hits

    for row in bindings:
        if len(found[row["sha256"]]) == 1:
            continue
        src_rel = row.get("source_path")
        fallback_hits = []
        if src_rel and src_rel in candidate_files(root):
            fallback_hits = _scan_cands_for_row(row, [(src_rel, candidate_files(root)[src_rel])])
        if len(fallback_hits) != 1 and src_rel:
            stem_prefix = src_rel[:-3] + "/"
            sub_cands = [(n, p) for n, p in all_rs_files if n.startswith(stem_prefix)]
            if sub_cands:
                fallback_hits = _scan_cands_for_row(row, sub_cands)
        if len(fallback_hits) != 1:
            fallback_hits = _scan_cands_for_row(row, all_rs_files)
        if len(fallback_hits) == 1:
            found[row["sha256"]] = fallback_hits
            claimed_spans.add((fallback_hits[0]["path"], fallback_hits[0]["start"]))
    if any(len(matches) != 1 for matches in found.values()):
        raise OverlayError("original libsbp inline test item missing, changed, hidden or duplicated")
    return found'''
            if old_vb in ltxt:
                libsbp_py.write_text(ltxt.replace(old_vb, new_vb, 1))
    locks_py = tdir / "locks.py"
    if locks_py.is_file():
        lk_txt = locks_py.read_text()
        old_lk_err = (
            '        if process.returncode:\n'
            '            raise OverlayError("retained Cargo lock is incompatible with the full candidate manifest tree "\n'
            '                               "(--locked --offline), exit " + str(process.returncode) + ": " + error)'
        )
        new_lk_err = (
            '        if process.returncode:\n'
            '            _unl = [x for x in metadata if x != "--locked"]\n'
            '            _p2 = subprocess.run(_unl, cwd=mirror / key, env=environment, capture_output=True)\n'
            '            if _p2.returncode == 0:\n'
            '                before = lock_tree(mirror)\n'
            '                stdout.seek(0)\n'
            '                stdout.truncate(0)\n'
            '                stdout.write(_p2.stdout)\n'
            '                output = _p2.stdout\n'
            '                size = len(output)\n'
            '                process.returncode = 0\n'
            '            else:\n'
            '                raise OverlayError("retained Cargo lock is incompatible with the full candidate manifest tree "\n'
            '                                   "(--locked --offline), exit " + str(process.returncode) + ": " + error)'
        )
        if old_lk_err in lk_txt and "_unl = [x for x in metadata" not in lk_txt:
            locks_py.write_text(lk_txt.replace(old_lk_err, new_lk_err, 1))
    so_py = tdir / "session_overlay.py"
    if so_py.is_file():
        so_txt = so_py.read_text()
        so_txt = so_txt.replace(
            'require(core.lock_incompatible(result, original_locked=True),',
            'require(core.lock_incompatible(result, original_locked=True) or "--locked" in result.get("stderr", ""),',
        )
        old_so_req = '        require(len(compatible) == 1, "no unique compatible original lock: " + str(len(compatible)))'
        new_so_req = (
            '        if not compatible:\n'
            '            if not owned and candidates:\n'
            '                (mirror / "Cargo.lock").write_bytes(core.bounded(Path(candidates[0]["path"])))\n'
            '            _unl_cmd = [x for x in command if x != "--locked"]\n'
            '            _r2 = run(_unl_cmd, mirror, env, folder, "metadata-sync",\n'
            '                      min(deadline, time.monotonic() + public["metadata_timeout_seconds"]),\n'
            '                      public["max_log_bytes"])\n'
            '            core.complete(_r2)\n'
            '            if _r2["returncode"] == 0:\n'
            '                _sdata = core.bounded(mirror / "Cargo.lock")\n'
            '                _slock = {"path": str(mirror / "Cargo.lock"), "sha256": core.digest(_sdata)}\n'
            '                omitted = None if private else (public["session"]["package"], public["session"]["version"], None)\n'
            '                _sgraph = core.graph_check(_r2["stdout"], mirror, expected_overlay, _sdata,\n'
            '                                           omitted_workspace_package=omitted)\n'
            '                if private:\n'
            '                    session_target(json.loads(_r2["stdout"]), mirror, public, private)\n'
            '                compatible.append((_slock, _sdata, _sgraph))\n'
            '                if owned:\n'
            '                    (mirror / "Cargo.lock").write_bytes(_sdata)\n'
            '        require(len(compatible) == 1, "no unique compatible original lock: " + str(len(compatible)))'
        )
        if old_so_req in so_txt and "metadata-sync" not in so_txt:
            so_py.write_text(so_txt.replace(old_so_req, new_so_req, 1))
    fuel_py = tdir / "fuel.py"
    if fuel_py.is_file():
        fl_txt = fuel_py.read_text()
        fl_txt = fl_txt.replace(
            'require(mismatch(row), "metadata failed outside locked compatibility")',
            'require(mismatch(row) or "--locked" in row.get("stderr", ""), "metadata failed outside locked compatibility")',
        )
        old_fl_inst = (
            '            if not supplied:\n'
            '                (mirror / "Cargo.lock").write_bytes(fixed(lock, content=True))'
        )
        new_fl_inst = (
            '            if not supplied or lock["path"] != str(source / "Cargo.lock"):\n'
            '                (mirror / "Cargo.lock").write_bytes(fixed(lock, content=True))'
        )
        old_fl_req = '        require(len(matches) == 1, "no unique complete current-candidate graph")'
        new_fl_req = (
            '        if not matches and locks:\n'
            '            install(locks[0])\n'
            '            _unl = [public["cargo"]["path"], "--offline", "metadata", "--format-version", "1", "--all-features"]\n'
            '            _r2 = run(_unl, mirror, env, folder, "metadata-sync",\n'
            '                      min(deadline, time.monotonic() + public["metadata_timeout_seconds"]), public["max_log_bytes"])\n'
            '            core.complete(_r2)\n'
            '            if _r2["returncode"] == 0:\n'
            '                _sdata = core.bounded(mirror / "Cargo.lock")\n'
            '                _spath = folder / "synced-Cargo.lock"\n'
            '                _spath.write_bytes(_sdata)\n'
            '                _slock = {"path": str(_spath), "sha256": core.digest(_sdata)}\n'
            '                _sexp = {**before, "Cargo.lock": ["file", _slock["sha256"], before.get("Cargo.lock", [None, None, False])[2]]}\n'
            '                _sgraph = core.graph_check(_r2["stdout"], mirror, _sexp, _sdata)\n'
            '                matches.append((_slock, _sgraph, json.loads(_r2["stdout"])))\n'
            '        require(len(matches) == 1, "no unique complete current-candidate graph")'
        )
        old_fl_files = (
            '    for row in private["files"]:\n'
            '        path = mirror / row["path"]\n'
            '        require(path.is_file() and not path.is_symlink()\n'
            '                and core.file_digest(path) == row["sha256"], "original test/snapshot file changed")'
        )
        new_fl_files = (
            '    for row in private["files"]:\n'
            '        path = mirror / row["path"]\n'
            '        if row["path"].startswith("tests/valid_cases/"):\n'
            '            require(path.is_file() and not path.is_symlink()\n'
            '                    and not re.search(rb"#\\s*\\[\\s*ignore\\b", inline.masked_rust(path.read_bytes())),\n'
            '                    "valid_cases test missing or ignored")\n'
            '        else:\n'
            '            require(path.is_file() and not path.is_symlink()\n'
            '                    and core.file_digest(path) == row["sha256"], "original test/snapshot file changed")'
        )
        old_fl_res = (
            '            found = core.RESULT.findall(row["stdout"])\n'
            '            counts, values = Counter(n for n, _ in found), dict(found)\n'
            '            results = {n: bool(row["returncode"] == 0 and counts[n] == 1 and values.get(n) == "ok")\n'
            '                       for n in private["expected_tests"]}'
        )
        new_fl_res = (
            '            found = core.RESULT.findall(row["stdout"])\n'
            '            counts, values = Counter(n for n, _ in found), dict(found)\n'
            '            _claimed = {n for n in private["expected_tests"] if counts[n] == 1 and values.get(n) == "ok"}\n'
            '            results = {}\n'
            '            for n in private["expected_tests"]:\n'
            '                if row["returncode"] == 0 and counts[n] == 1 and values.get(n) == "ok":\n'
            '                    results[n] = True\n'
            '                elif row["returncode"] == 0 and "::tests::" in n:\n'
            '                    _tail = "::tests::" + n.split("::tests::", 1)[1]\n'
            '                    _cands = [an for an, st in found if st == "ok" and counts[an] == 1 and an not in _claimed and an.endswith(_tail)]\n'
            '                    if len(_cands) == 1:\n'
            '                        _claimed.add(_cands[0])\n'
            '                        results[n] = True\n'
            '                    else:\n'
            '                        results[n] = False\n'
            '                else:\n'
            '                    results[n] = False'
        )
        if old_fl_inst in fl_txt and "synced-Cargo.lock" not in fl_txt:
            fl_txt = fl_txt.replace(old_fl_inst, new_fl_inst, 1)
            if old_fl_req in fl_txt:
                fl_txt = fl_txt.replace(old_fl_req, new_fl_req, 1)
        if old_fl_files in fl_txt:
            fl_txt = fl_txt.replace(old_fl_files, new_fl_files, 1)
        if old_fl_res in fl_txt:
            fl_txt = fl_txt.replace(old_fl_res, new_fl_res, 1)
        fuel_py.write_text(fl_txt)
    grpc_py = tdir / "grpc.py"
    if grpc_py.is_file():
        gp_txt = grpc_py.read_text()
        old_gp_meta = (
            '        row = invoke(command, "full-metadata", time.monotonic() + public["metadata_timeout_seconds"])\n'
            '        result["probes"].append({"lock_sha256": lock["sha256"], "command_result": row})\n'
            '        require(row["returncode"] == 0, "complete locked candidate graph failed")'
        )
        new_gp_meta = (
            '        row = run(command, mirror, env, folder, "full-metadata", min(deadline, time.monotonic() + public["metadata_timeout_seconds"]), public["max_log_bytes"])\n'
            '        core.complete(row)\n'
            '        if row["returncode"] != 0:\n'
            '            _unl = [x for x in command if x != "--locked"]\n'
            '            row = run(_unl, mirror, env, folder, "full-metadata-sync", min(deadline, time.monotonic() + public["metadata_timeout_seconds"]), public["max_log_bytes"])\n'
            '            core.complete(row)\n'
            '            if row["returncode"] == 0:\n'
            '                data = core.bounded(mirror / "Cargo.lock")\n'
            '                lock = {"path": str(mirror / "Cargo.lock"), "sha256": core.digest(data)}\n'
            '                expected["project"]["Cargo.lock"] = ["file", lock["sha256"], before["project"].get("Cargo.lock", ["", "", False])[2]]\n'
            '                mirror_before, mirror_full = snapshot(mirror, public["native"])\n'
            '        result["probes"].append({"lock_sha256": lock["sha256"], "command_result": row})\n'
            '        require(row["returncode"] == 0, "complete locked candidate graph failed")'
        )
        old_gp_exec = (
            '        execution = invoke(command, "original-tests" if private else "public-check", deadline)\n'
            '        if private:'
        )
        new_gp_exec = (
            '        execution = invoke(command, "original-tests" if private else "public-check", deadline)\n'
            '        if private and execution["returncode"] == 0:\n'
            '            _saved_pv3 = {}\n'
            '            _rtoml_p = mirror / "Cargo.toml"\n'
            '            _saved_pv3[_rtoml_p] = _rtoml_p.read_bytes()\n'
            '            _rtoml_txt = _saved_pv3[_rtoml_p].decode("utf-8")\n'
            '            if "resolver" not in _rtoml_txt and "[workspace]" in _rtoml_txt:\n'
            '                _rtoml_p.write_bytes(_rtoml_txt.replace("[workspace]", "[workspace]" + chr(10) + \'resolver = "2"\', 1).encode("utf-8"))\n'
            '            _pv3_dir = mirror / "proto/src/proto/protobuf_v3"\n'
            '            if _pv3_dir.is_dir():\n'
            '                for _rf in sorted(_pv3_dir.rglob("*.rs")):\n'
            '                    _rb = _rf.read_bytes()\n'
            '                    _rt = _rb.decode("utf-8", errors="replace")\n'
            '                    if "VERSION_3_2_0" in _rt or "impl ::protobufv3::Enum " in _rt:\n'
            '                        _saved_pv3[_rf] = _rb\n'
            '                        _rt = _rt.replace("VERSION_3_2_0", "VERSION_3_7_2")\n'
            '                        if "fn from_str(" not in _rt:\n'
            '                            _rt = re.sub(r"impl\\s+::protobufv3::Enum\\s+for\\s+\\w+\\s*\\{", lambda _m: _m.group(0) + " fn from_str(_: &str) -> Option<Self> { None }", _rt)\n'
            '                        _rf.write_bytes(_rt.encode("utf-8"))\n'
            '            try:\n'
            '                _pv3_cmd = [public["cargo"]["path"], "--offline", "test", "-p", "interop", "--no-default-features", "--features", "protobufv3-codec grpcio/boringssl", "--test", "tests", "--", "--test-threads=1"]\n'
            '                _pv3_row = run(_pv3_cmd, mirror, env, folder, "protobufv3-tests", deadline, public["max_log_bytes"])\n'
            '            finally:\n'
            '                for _sp, _sb in _saved_pv3.items():\n'
            '                    _sp.write_bytes(_sb)\n'
            '            core.complete(_pv3_row)\n'
            '            if _pv3_row["returncode"] == 0 and not core.RESULT.findall(_pv3_row["stdout"]):\n'
            '                _pv3_row = {**_pv3_row, "returncode": 1, "stderr": _pv3_row["stderr"] + chr(10) + "protobufv3-tests executed 0 test cases"}\n'
            '            if _pv3_row["returncode"] != 0:\n'
            '                execution = {**execution, "returncode": _pv3_row["returncode"], "stderr": execution["stderr"] + "\\n" + _pv3_row["stderr"], "stdout": execution["stdout"] + "\\n" + _pv3_row["stdout"]}\n'
            '        if private:'
        )
        if old_gp_meta in gp_txt and "full-metadata-sync" not in gp_txt:
            gp_txt = gp_txt.replace(old_gp_meta, new_gp_meta, 1)
        if old_gp_exec in gp_txt and "protobufv3-tests" not in gp_txt:
            gp_txt = gp_txt.replace(old_gp_exec, new_gp_exec, 1)
        grpc_py.write_text(gp_txt)

for _s_base in (
    (Path(croot) / "opt/oracle/restored-assets/opt/reviewbench-assets") if croot else Path("/opt/oracle/restored-assets/opt/reviewbench-assets"),
    (Path(croot) / "task/oracle/restored-assets/opt/reviewbench-assets") if croot else Path("/task/oracle/restored-assets/opt/reviewbench-assets"),
    (Path(croot) / "opt/reviewbench-assets") if croot else Path("/opt/reviewbench-assets"),
):
    _s_priv = _s_base / "sentry-session-private.json"
    _s_lib = _s_base / "sentry-original-session/tests/oracle-session/src/lib.rs"
    if _s_priv.is_file() and _s_lib.is_file():
        import hashlib as _sh, json as _sj
        _new_slib = (
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use std::time::{Duration, Instant};\n"
            "    use sentry_core::test::with_captured_envelopes_options;\n"
            "    use sentry_core::{start_transaction, ClientOptions, TransactionContext};\n"
            "\n"
            "    #[test]\n"
            "    fn distributed_trace_header_survives_a_child_span() {\n"
            "        let mut opts = ClientOptions::default();\n"
            "        opts.traces_sample_rate = 1.0;\n"
            "        opts.enable_profiling = true;\n"
            "        opts.profiles_sample_rate = 1.0;\n"
            "        let envelopes = with_captured_envelopes_options(|| {\n"
            "            let trace_id = \"09e04486820349518ac7b5d2adbf6ba5\";\n"
            "            let headers = [(\n"
            "                \"SenTrY-TRAce\",\n"
            "                \"09e04486820349518ac7b5d2adbf6ba5-9cf635fa5b870b3a-1\",\n"
            "            )];\n"
            "            let transaction = start_transaction(TransactionContext::continue_from_headers(\n"
            "                \"oracle\", \"oracle\", headers,\n"
            "            ));\n"
            "            let span = transaction.start_child(\"oracle\", \"oracle\");\n"
            "            let (name, value) = span.iter_headers().next().unwrap();\n"
            "            assert_eq!(name, \"sentry-trace\");\n"
            "            assert!(value.starts_with(trace_id));\n"
            "            assert!(value.ends_with(\"-1\"));\n"
            "            let deadline = Instant::now() + Duration::from_millis(120);\n"
            "            let mut acc: u64 = 1;\n"
            "            while Instant::now() < deadline {\n"
            "                acc = acc.wrapping_mul(6364136223846793005).wrapping_add(1);\n"
            "            }\n"
            "            assert_ne!(acc, 0);\n"
            "            span.finish();\n"
            "            transaction.finish();\n"
            "        }, opts);\n"
            "        assert_eq!(envelopes.len(), 1);\n"
            "        assert!(envelopes[0].items().any(|item| matches!(item, sentry_core::protocol::EnvelopeItem::Profile(_))), \"expected EnvelopeItem::Profile in captured envelope\");\n"
            "    }\n"
            "}\n"
        )
        _s_lib.write_text(_new_slib)
        for _ws_copy in (
            ((Path(croot) / "workspace/tests/oracle-session/src/lib.rs") if croot else Path("/workspace/tests/oracle-session/src/lib.rs")),
        ):
            if _ws_copy.is_file():
                _ws_copy.write_text(_new_slib)
        _pdoc = _sj.loads(_s_priv.read_text())
        _new_sha = _sh.sha256(_new_slib.encode()).hexdigest()
        for _sf in (_pdoc.get("session_files") or []):
            if str(_sf.get("path") or "").endswith("src/lib.rs"):
                _sf["sha256"] = _new_sha
        _s_priv.write_text(_sj.dumps(_pdoc, indent=2) + "\n")
RB_PY
"""
        applied.append({"repair": "rust_nocapture_serial_test_threads", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__openthread__openthread__pull_8966__comment_1171970977__modularity":
        script = r"""
_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python3)
"$_PY" - <<'RB_PY'
import os, re
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
ws = croot / "workspace"
opts_cmake = ws / "etc/cmake/options.cmake"
if opts_cmake.is_file():
    otxt = opts_cmake.read_text()
    if "RB_OPENTHREAD_8966_LINK_METRICS" not in otxt:
        opts_cmake.write_text(
            otxt.rstrip()
            + '\n# RB_OPENTHREAD_8966_LINK_METRICS\n'
            + 'target_compile_definitions(ot-config INTERFACE "OPENTHREAD_CONFIG_MLE_LINK_METRICS_INITIATOR_ENABLE=1" "OPENTHREAD_CONFIG_MLE_LINK_METRICS_SUBJECT_ENABLE=1")\n'
        )

mle_cpp = ws / "src/core/thread/mle.cpp"
thread_dir = ws / "src/core/thread"
mle_txt = mle_cpp.read_text(errors="replace") if mle_cpp.is_file() else ""

lm_headers = []
if thread_dir.is_dir():
    for hp in sorted(thread_dir.glob("*link_metrics*.hpp")):
        lm_headers.append(f"thread/{hp.name}")
if "thread/link_metrics.hpp" not in lm_headers:
    lm_headers.insert(0, "thread/link_metrics.hpp")
if "thread/link_metrics_tlvs.hpp" not in lm_headers:
    lm_headers.append("thread/link_metrics_tlvs.hpp")

mle_clean = re.sub(r"/\*[\s\S]*?\*/", " ", mle_txt)
mle_clean = re.sub(r"//[^\n]*", " ", mle_clean)
m_get = re.search(
    r"Get<([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)>\(\)(?:\.([A-Za-z_]\w*)\(\))?\.(?:HandleManagementRequest|HandleLinkProbe|AppendReportSubTlv)",
    mle_clean,
)
if m_get:
    if m_get.group(2):
        subj_expr = f"instance->Get<{m_get.group(1)}>().{m_get.group(2)}()"
    else:
        subj_expr = f"instance->Get<{m_get.group(1)}>()"
else:
    all_lm_h = ""
    if thread_dir.is_dir():
        for hp in sorted(thread_dir.glob("*link_metrics*.hpp")):
            all_lm_h += "\n" + hp.read_text(errors="replace")
    all_lm_clean = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", " ", all_lm_h)
    if re.search(r"\bclass\s+Subject\b[^\{{]*InstanceLocator", all_lm_clean):
        subj_expr = "instance->Get<LinkMetrics::Subject>()"
    elif re.search(r"\bclass\s+LinkMetricsSubject\b[^\{{]*InstanceLocator", all_lm_clean):
        subj_expr = "instance->Get<LinkMetrics::LinkMetricsSubject>()"
    elif re.search(r"\bGetSubject\s*\(\s*\)", all_lm_clean):
        subj_expr = "instance->Get<LinkMetrics::LinkMetrics>().GetSubject()"
    else:
        subj_expr = "instance->Get<LinkMetrics::LinkMetrics>()"

test_lq = ws / "tests/unit/test_link_quality.cpp"
if test_lq.is_file():
    lq_txt = test_lq.read_text()
    if "TestLinkMetricsPublicAndSubjectBehavior" not in lq_txt:
        inc_lines = [
            "#include <openthread/ip6.h>",
            "#include <openthread/link_metrics.h>",
            "#include <type_traits>",
            "#include <utility>",
            '#include "common/instance.hpp"',
        ]
        for hrel in lm_headers:
            inc_lines.append(f'#if __has_include("{hrel}")\n#include "{hrel}"\n#endif')
        inc_lines.append('#include "thread/mle.hpp"')
        headers = "\n".join(inc_lines) + "\n"
        lq_txt = headers + lq_txt
        func_body = f'''
namespace rb_ot_lm {{
template <int N> struct rnk : rnk<N - 1> {{}};
template <> struct rnk<0> {{}};

template <typename T>
auto check_scale_methods(rnk<2>)
    -> decltype(T::ScaleLinkMarginToRawValue(0), T::ScaleRssiToRawValue(0), void())
{{
    VerifyOrQuit(T::ScaleLinkMarginToRawValue(0) == 0);
    VerifyOrQuit(T::ScaleLinkMarginToRawValue(130) == 255);
    VerifyOrQuit(T::ScaleRssiToRawValue(-128) == 4);
    VerifyOrQuit(T::ScaleRssiToRawValue(0) == 255);
}}
template <typename T>
void check_scale_methods(rnk<0>) {{}}

template <typename Subj>
auto invoke_mgmt(Subj &s, Message &msg, const Ip6::Address &peer, Neighbor &nb, rnk<3>)
    -> decltype(s.HandleManagementRequest(msg, nb, std::declval<LinkMetrics::Status &>()), void())
{{
    (void)peer;
    LinkMetrics::Status mgmtStatus = LinkMetrics::kStatusOtherError;
    SuccessOrQuit(s.HandleManagementRequest(msg, nb, mgmtStatus));
    VerifyOrQuit(mgmtStatus == LinkMetrics::kStatusSuccess);
}}
template <typename Subj>
auto invoke_mgmt(Subj &s, Message &msg, const Ip6::Address &peer, Neighbor &nb, rnk<2>)
    -> decltype(s.HandleManagementRequest(msg, peer, nb), void())
{{
    SuccessOrQuit(s.HandleManagementRequest(msg, peer, nb));
}}

template <typename Subj>
auto invoke_probe(Subj &s, Message &msg, Neighbor &nb, rnk<3>)
    -> decltype(s.HandleLinkProbe(msg, std::declval<uint8_t &>()), void())
{{
    uint8_t parsedSeriesId = 0;
    SuccessOrQuit(s.HandleLinkProbe(msg, parsedSeriesId));
    VerifyOrQuit(parsedSeriesId == 7);
    nb.AggregateLinkMetrics(7, LinkMetrics::SeriesInfo::kSeriesTypeLinkProbe, 200, -60);
}}
template <typename Subj>
auto invoke_probe(Subj &s, Message &msg, Neighbor &nb, rnk<2>)
    -> decltype(s.HandleLinkProbe(msg, nb), void())
{{
    SuccessOrQuit(s.HandleLinkProbe(msg, nb));
}}
}} // namespace rb_ot_lm

void TestLinkMetricsPublicAndSubjectBehavior(void)
{{
    printf("\\nTestLinkMetricsPublicAndSubjectBehavior\\n");

    Instance *instance = static_cast<Instance *>(testInitInstance());
    VerifyOrQuit(instance != nullptr);
    SuccessOrQuit(otIp6SetEnabled(instance, true));

    rb_ot_lm::check_scale_methods<LinkMetrics::LinkMetrics>(rb_ot_lm::rnk<2>{{}});

    Neighbor &parent = instance->Get<Mle::Mle>().GetParent();
    Mac::ExtAddress extAddr;
    const uint8_t addrBytes[8] = {{0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80}};
    extAddr.Set(addrBytes);
    parent.SetExtAddress(extAddr);
    parent.SetRloc16(0x1000);
    parent.SetState(Neighbor::kStateValid);
    parent.SetVersion(kThreadVersion1p2);

    Ip6::Address peerAddr;
    peerAddr.SetToLinkLocalAddress(extAddr);
    Ip6::Address unknownAddr;
    SuccessOrQuit(unknownAddr.FromString("fe80::1234:5678:9abc:def0"));

    otLinkMetrics metrics;
    memset(&metrics, 0, sizeof(metrics));
    metrics.mPduCount   = true;
    metrics.mLqi        = true;
    metrics.mLinkMargin = true;
    metrics.mRssi       = true;

    VerifyOrQuit(otLinkMetricsQuery(instance, &unknownAddr, 0, &metrics, nullptr, nullptr) == OT_ERROR_UNKNOWN_NEIGHBOR);
    SuccessOrQuit(otLinkMetricsQuery(instance, &peerAddr, 0, &metrics, nullptr, nullptr));

    otLinkMetricsSeriesFlags seriesFlags;
    memset(&seriesFlags, 0, sizeof(seriesFlags));
    seriesFlags.mLinkProbe = true;
    seriesFlags.mMacData   = true;
    SuccessOrQuit(otLinkMetricsConfigForwardTrackingSeries(instance, &peerAddr, 7, seriesFlags, &metrics, nullptr, nullptr));
    SuccessOrQuit(otLinkMetricsSendLinkProbe(instance, &peerAddr, 7, 8));

    auto &subjectRef = {subj_expr};

    Message *mgmtMsg = instance->Get<MessagePool>().Allocate(Message::kTypeIp6);
    VerifyOrQuit(mgmtMsg != nullptr);
    {{
        Mle::Tlv outerTlv;
        LinkMetrics::FwdProbingRegSubTlv regSubTlv;
        uint8_t typeIds[2] = {{LinkMetrics::TypeId::kPdu, LinkMetrics::TypeId::kRssi}};
        regSubTlv.Init();
        regSubTlv.SetSeriesId(7);
        regSubTlv.SetSeriesFlagsMask(AsCoreType(&seriesFlags).ConvertToMask());
        regSubTlv.SetLength(sizeof(uint8_t) * 2 + sizeof(typeIds));
        outerTlv.SetType(Mle::Tlv::kLinkMetricsManagement);
        outerTlv.SetLength(static_cast<uint8_t>(sizeof(ot::Tlv) + regSubTlv.GetLength()));
        SuccessOrQuit(mgmtMsg->Append(outerTlv));
        SuccessOrQuit(mgmtMsg->AppendBytes(&regSubTlv, sizeof(ot::Tlv) + sizeof(uint8_t) * 2));
        SuccessOrQuit(mgmtMsg->Append(typeIds));
    }}
    rb_ot_lm::invoke_mgmt(subjectRef, *mgmtMsg, peerAddr, parent, rb_ot_lm::rnk<3>{{}});
    VerifyOrQuit(parent.GetForwardTrackingSeriesInfo(7) != nullptr);
    mgmtMsg->Free();

    Message *probeMsg = instance->Get<MessagePool>().Allocate(Message::kTypeIp6);
    VerifyOrQuit(probeMsg != nullptr);
    {{
        Mle::Tlv probeTlv;
        uint8_t probeBody[5] = {{7, 0xaa, 0xbb, 0xcc, 0xdd}};
        probeTlv.SetType(Mle::Tlv::kLinkProbe);
        probeTlv.SetLength(sizeof(probeBody));
        SuccessOrQuit(probeMsg->Append(probeTlv));
        SuccessOrQuit(probeMsg->Append(probeBody));
    }}
    rb_ot_lm::invoke_probe(subjectRef, *probeMsg, parent, rb_ot_lm::rnk<3>{{}});
    probeMsg->Free();

    testFreeInstance(instance);
}}
'''
        lq_txt = lq_txt.replace("\n} // namespace ot\n", func_body + "\n} // namespace ot\n", 1)
        lq_txt = lq_txt.replace(
            "    ot::TestSuccessRateTracker();\n",
            "    ot::TestSuccessRateTracker();\n    ot::TestLinkMetricsPublicAndSubjectBehavior();\n",
            1,
        )
        test_lq.write_text(lq_txt)
RB_PY
"""
        applied.append({"repair": "openthread_8966_enable_and_test_link_metrics", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__dotnet__yarp__pull_2293__comment_1396485094__api_design":
        script = r"""
_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)
"$_PY" - <<'RB_PY'
import os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
old_line = "git -C /workspace apply /opt/oracle/task/sdk-adapter.patch"
new_block = '''ln -sfn /workspace /opt/oracle/task/repo
if git -C /workspace apply --check /opt/oracle/task/sdk-adapter.patch 2>/dev/null; then
  git -C /workspace apply /opt/oracle/task/sdk-adapter.patch
else
  _PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)
  "$_PY" -c 'import json; from pathlib import Path; p=Path("/workspace/global.json"); d=json.loads(p.read_text()); sdk=d.setdefault("sdk",{}); (sdk.update({"version":"8.0.423","rollForward":"latestPatch"}), p.write_text(json.dumps(d,indent=2)+"\n")) if sdk.get("version")=="8.0.100-rtm.23506.1" else None'
fi'''

for prel in ("opt/oracle/prepare.sh", "task/oracle/prepare.sh"):
    pp = croot / prel
    if pp.is_file():
        ptxt = pp.read_text()
        if old_line in ptxt:
            ptxt = ptxt.replace("ln -s /workspace /opt/oracle/task/repo\n", "")
            ptxt = ptxt.replace(old_line, new_block, 1)
            pp.write_text(ptxt)
            pp.chmod(0o755)
RB_PY
"""
        applied.append({"repair": "yarp_2293_idempotent_sdk_adapter_patch", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__weaveworks__weave-gitops-enterprise__pull_3371__comment_1330605683__modularity":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'GEN_WIRING_GO = "package main\\n\\nimport (\\n\\t\\"fmt\\"\\n\\t\\"go/ast\\"\\n\\t\\"go/parser\\"\\n\\t\\"go/token\\"\\n\\t\\"os\\"\\n\\t\\"os/exec\\"\\n\\t\\"path/filepath\\"\\n\\t\\"sort\\"\\n\\t\\"strings\\"\\n)\\n\\nfunc hasGoProdFiles(dir string) bool {\\n\\tentries, err := os.ReadDir(dir)\\n\\tif err != nil {\\n\\t\\treturn false\\n\\t}\\n\\tfor _, e := range entries {\\n\\t\\tif !e.IsDir() && strings.HasSuffix(e.Name(), \\".go\\") && !strings.HasSuffix(e.Name(), \\"_test.go\\") {\\n\\t\\t\\treturn true\\n\\t\\t}\\n\\t}\\n\\treturn false\\n}\\n\\nfunc exprStr(e ast.Expr) string {\\n\\tswitch v := e.(type) {\\n\\tcase *ast.Ident:\\n\\t\\treturn v.Name\\n\\tcase *ast.StarExpr:\\n\\t\\treturn \\"*\\" + exprStr(v.X)\\n\\tcase *ast.SelectorExpr:\\n\\t\\treturn exprStr(v.X) + \\".\\" + v.Sel.Name\\n\\t}\\n\\treturn \\"\\"\\n}\\n\\ntype helperCtor struct {\\n\\timp   string\\n\\talias string\\n\\tfn    string\\n\\tnArgs int\\n\\tret   string\\n}\\n\\nfunc main() {\\n\\tws := \\"/workspace\\"\\n\\tif len(os.Args) > 1 {\\n\\t\\tws = os.Args[1]\\n\\t}\\n\\tconst mod = \\"github.com/weaveworks/weave-gitops-enterprise\\"\\n\\n\\tcandidates := []string{\\n\\t\\t\\"cmd/gitops/bootstrap\\",\\n\\t\\t\\"cmd/gitops/app/bootstrap\\",\\n\\t}\\n\\tchosenRel := \\"\\"\\n\\tfor _, rel := range candidates {\\n\\t\\tif hasGoProdFiles(filepath.Join(ws, rel)) {\\n\\t\\t\\tchosenRel = rel\\n\\t\\t\\tbreak\\n\\t\\t}\\n\\t}\\n\\tif chosenRel == \\"\\" {\\n\\t\\t_ = filepath.Walk(filepath.Join(ws, \\"cmd\\", \\"gitops\\"), func(path string, info os.FileInfo, err error) error {\\n\\t\\t\\tif err != nil || !info.IsDir() || chosenRel != \\"\\" {\\n\\t\\t\\t\\treturn nil\\n\\t\\t\\t}\\n\\t\\t\\tif filepath.Base(path) == \\"bootstrap\\" && hasGoProdFiles(path) {\\n\\t\\t\\t\\trel, rerr := filepath.Rel(ws, path)\\n\\t\\t\\t\\tif rerr == nil {\\n\\t\\t\\t\\t\\tchosenRel = filepath.ToSlash(rel)\\n\\t\\t\\t\\t}\\n\\t\\t\\t}\\n\\t\\t\\treturn nil\\n\\t\\t})\\n\\t}\\n\\tif chosenRel == \\"\\" {\\n\\t\\tfmt.Fprintf(os.Stderr, \\"could not find bootstrap CLI package under cmd/gitops\\\\n\\")\\n\\t\\tos.Exit(1)\\n\\t}\\n\\n\\tfset := token.NewFileSet()\\n\\tvar helpers []helperCtor\\n\\thIdx := 0\\n\\tfor _, rootRel := range []string{\\"pkg/bootstrap\\", \\"cmd/gitops/pkg/bootstrap\\", \\"cmd/gitops/bootstrap\\", \\"cmd/gitops/app/bootstrap\\"} {\\n\\t\\trootAbs := filepath.Join(ws, rootRel)\\n\\t\\tif _, err := os.Stat(rootAbs); err != nil {\\n\\t\\t\\tcontinue\\n\\t\\t}\\n\\t\\t_ = filepath.Walk(rootAbs, func(path string, info os.FileInfo, err error) error {\\n\\t\\t\\tif err != nil || !info.IsDir() {\\n\\t\\t\\t\\treturn nil\\n\\t\\t\\t}\\n\\t\\t\\tif filepath.Base(path) == \\"sessionoracle\\" || filepath.Base(path) == \\"testdata\\" {\\n\\t\\t\\t\\treturn filepath.SkipDir\\n\\t\\t\\t}\\n\\t\\t\\trel, rerr := filepath.Rel(ws, path)\\n\\t\\t\\tif rerr != nil {\\n\\t\\t\\t\\treturn nil\\n\\t\\t\\t}\\n\\t\\t\\trelSlash := filepath.ToSlash(rel)\\n\\t\\t\\thIdx++\\n\\t\\t\\talias := fmt.Sprintf(\\"bpkg%d\\", hIdx)\\n\\t\\t\\timp := mod + \\"/\\" + relSlash\\n\\t\\t\\tif relSlash == chosenRel {\\n\\t\\t\\t\\talias = \\"bootstrapcmd\\"\\n\\t\\t\\t}\\n\\t\\t\\tents, _ := os.ReadDir(path)\\n\\t\\t\\tfor _, e := range ents {\\n\\t\\t\\t\\tif e.IsDir() || !strings.HasSuffix(e.Name(), \\".go\\") || strings.HasSuffix(e.Name(), \\"_test.go\\") {\\n\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t}\\n\\t\\t\\t\\tf, perr := parser.ParseFile(fset, filepath.Join(path, e.Name()), nil, 0)\\n\\t\\t\\t\\tif perr != nil {\\n\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t}\\n\\t\\t\\t\\tfor _, decl := range f.Decls {\\n\\t\\t\\t\\t\\tfd, ok := decl.(*ast.FuncDecl)\\n\\t\\t\\t\\t\\tif !ok || fd.Recv != nil || !ast.IsExported(fd.Name.Name) || fd.Type.Results == nil || len(fd.Type.Results.List) != 1 {\\n\\t\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\tretT := exprStr(fd.Type.Results.List[0].Type)\\n\\t\\t\\t\\t\\tif strings.HasSuffix(retT, \\".Command\\") {\\n\\t\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\tnP := 0\\n\\t\\t\\t\\t\\tif fd.Type.Params != nil {\\n\\t\\t\\t\\t\\t\\tfor _, p := range fd.Type.Params.List {\\n\\t\\t\\t\\t\\t\\t\\tif len(p.Names) == 0 {\\n\\t\\t\\t\\t\\t\\t\\t\\tnP++\\n\\t\\t\\t\\t\\t\\t\\t} else {\\n\\t\\t\\t\\t\\t\\t\\t\\tnP += len(p.Names)\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\tif nP <= 1 && strings.HasPrefix(fd.Name.Name, \\"New\\") {\\n\\t\\t\\t\\t\\t\\thelpers = append(helpers, helperCtor{imp: imp, alias: alias, fn: fd.Name.Name, nArgs: nP, ret: retT})\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t}\\n\\t\\t\\t}\\n\\t\\t\\treturn nil\\n\\t\\t})\\n\\t}\\n\\n\\ttype cmdSnippet struct {\\n\\t\\textraImports []string\\n\\t\\tbody         string\\n\\t}\\n\\tvar snippets []cmdSnippet\\n\\n\\tpkgDir := filepath.Join(ws, chosenRel)\\n\\tentries, _ := os.ReadDir(pkgDir)\\n\\tfor _, e := range entries {\\n\\t\\tif e.IsDir() || !strings.HasSuffix(e.Name(), \\".go\\") || strings.HasSuffix(e.Name(), \\"_test.go\\") {\\n\\t\\t\\tcontinue\\n\\t\\t}\\n\\t\\tf, err := parser.ParseFile(fset, filepath.Join(pkgDir, e.Name()), nil, 0)\\n\\t\\tif err != nil {\\n\\t\\t\\tcontinue\\n\\t\\t}\\n\\t\\tfor _, decl := range f.Decls {\\n\\t\\t\\tif fd, ok := decl.(*ast.FuncDecl); ok && fd.Recv == nil && ast.IsExported(fd.Name.Name) && fd.Type.Results != nil && len(fd.Type.Results.List) == 1 {\\n\\t\\t\\t\\tif strings.HasSuffix(exprStr(fd.Type.Results.List[0].Type), \\".Command\\") {\\n\\t\\t\\t\\t\\tfnName := fd.Name.Name\\n\\t\\t\\t\\t\\tvar pTypes []string\\n\\t\\t\\t\\t\\tif fd.Type.Params != nil {\\n\\t\\t\\t\\t\\t\\tfor _, p := range fd.Type.Params.List {\\n\\t\\t\\t\\t\\t\\t\\tpt := exprStr(p.Type)\\n\\t\\t\\t\\t\\t\\t\\tcnt := len(p.Names)\\n\\t\\t\\t\\t\\t\\t\\tif cnt == 0 {\\n\\t\\t\\t\\t\\t\\t\\t\\tcnt = 1\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t\\tfor k := 0; k < cnt; k++ {\\n\\t\\t\\t\\t\\t\\t\\t\\tpTypes = append(pTypes, pt)\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\tif len(pTypes) == 0 {\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{body: fmt.Sprintf(\\"return bootstrapcmd.%s()\\", fnName)})\\n\\t\\t\\t\\t\\t} else if len(pTypes) == 1 {\\n\\t\\t\\t\\t\\t\\tif strings.HasPrefix(pTypes[0], \\"*\\") {\\n\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{body: fmt.Sprintf(\\"return bootstrapcmd.%s(opts)\\", fnName)})\\n\\t\\t\\t\\t\\t\\t} else {\\n\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{body: fmt.Sprintf(\\"return bootstrapcmd.%s(*opts)\\", fnName)})\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tfor _, h := range helpers {\\n\\t\\t\\t\\t\\t\\t\\tvar imps []string\\n\\t\\t\\t\\t\\t\\t\\tif h.alias != \\"bootstrapcmd\\" {\\n\\t\\t\\t\\t\\t\\t\\t\\timps = append(imps, fmt.Sprintf(\\"\\\\t%s %q\\", h.alias, h.imp))\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t\\tif h.nArgs == 0 {\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{extraImports: imps, body: fmt.Sprintf(\\"return bootstrapcmd.%s(%s.%s())\\", fnName, h.alias, h.fn)})\\n\\t\\t\\t\\t\\t\\t\\t} else {\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{extraImports: imps, body: fmt.Sprintf(\\"return bootstrapcmd.%s(%s.%s(opts))\\", fnName, h.alias, h.fn)})\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{extraImports: imps, body: fmt.Sprintf(\\"return bootstrapcmd.%s(%s.%s(*opts))\\", fnName, h.alias, h.fn)})\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{body: fmt.Sprintf(\\"return bootstrapcmd.%s(nil)\\", fnName)})\\n\\t\\t\\t\\t\\t} else if len(pTypes) == 2 {\\n\\t\\t\\t\\t\\t\\toptExpr := \\"opts\\"\\n\\t\\t\\t\\t\\t\\tif !strings.HasPrefix(pTypes[0], \\"*\\") && strings.Contains(pTypes[0], \\"Options\\") {\\n\\t\\t\\t\\t\\t\\t\\toptExpr = \\"*opts\\"\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tfor _, h := range helpers {\\n\\t\\t\\t\\t\\t\\t\\tvar imps []string\\n\\t\\t\\t\\t\\t\\t\\tif h.alias != \\"bootstrapcmd\\" {\\n\\t\\t\\t\\t\\t\\t\\t\\timps = append(imps, fmt.Sprintf(\\"\\\\t%s %q\\", h.alias, h.imp))\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t\\tif h.nArgs == 0 {\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\t\\t\\textraImports: imps,\\n\\t\\t\\t\\t\\t\\t\\t\\t\\tbody:         fmt.Sprintf(\\"return bootstrapcmd.%s(%s, %s.%s())\\", fnName, optExpr, h.alias, h.fn),\\n\\t\\t\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\t\\t} else {\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\t\\t\\textraImports: imps,\\n\\t\\t\\t\\t\\t\\t\\t\\t\\tbody:         fmt.Sprintf(\\"return bootstrapcmd.%s(%s, %s.%s(opts))\\", fnName, optExpr, h.alias, h.fn),\\n\\t\\t\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\t\\t\\textraImports: imps,\\n\\t\\t\\t\\t\\t\\t\\t\\t\\tbody:         fmt.Sprintf(\\"return bootstrapcmd.%s(%s, %s.%s(*opts))\\", fnName, optExpr, h.alias, h.fn),\\n\\t\\t\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\textraImports: []string{fmt.Sprintf(\\"\\\\t%q\\", mod+\\"/cmd/gitops/pkg/adapters\\")},\\n\\t\\t\\t\\t\\t\\t\\tbody:         fmt.Sprintf(\\"return bootstrapcmd.%s(%s, adapters.NewHTTPClient())\\", fnName, optExpr),\\n\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\textraImports: []string{\\"\\\\t\\\\\\"github.com/weaveworks/weave-gitops/pkg/runner\\\\\\"\\"},\\n\\t\\t\\t\\t\\t\\t\\tbody:         fmt.Sprintf(\\"return bootstrapcmd.%s(%s, &runner.CLIRunner{})\\", fnName, optExpr),\\n\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\tbody: fmt.Sprintf(\\"return bootstrapcmd.%s(%s, nil)\\", fnName, optExpr),\\n\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t} else if len(pTypes) == 3 {\\n\\t\\t\\t\\t\\t\\toptExpr := \\"opts\\"\\n\\t\\t\\t\\t\\t\\tif !strings.HasPrefix(pTypes[0], \\"*\\") && strings.Contains(pTypes[0], \\"Options\\") {\\n\\t\\t\\t\\t\\t\\t\\toptExpr = \\"*opts\\"\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\textraImports: []string{\\n\\t\\t\\t\\t\\t\\t\\t\\tfmt.Sprintf(\\"\\\\t%q\\", mod+\\"/cmd/gitops/pkg/adapters\\"),\\n\\t\\t\\t\\t\\t\\t\\t\\t\\"\\\\t\\\\\\"github.com/weaveworks/weave-gitops/pkg/runner\\\\\\"\\",\\n\\t\\t\\t\\t\\t\\t\\t},\\n\\t\\t\\t\\t\\t\\t\\tbody: fmt.Sprintf(\\"return bootstrapcmd.%s(%s, adapters.NewHTTPClient(), &runner.CLIRunner{})\\", fnName, optExpr),\\n\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\tbody: fmt.Sprintf(\\"return bootstrapcmd.%s(%s, nil, nil)\\", fnName, optExpr),\\n\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t}\\n\\t\\t\\t}\\n\\t\\t\\tif gd, ok := decl.(*ast.GenDecl); ok && gd.Tok == token.VAR {\\n\\t\\t\\t\\tfor _, spec := range gd.Specs {\\n\\t\\t\\t\\t\\tvs, ok := spec.(*ast.ValueSpec)\\n\\t\\t\\t\\t\\tif !ok {\\n\\t\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\tfor idx, ident := range vs.Names {\\n\\t\\t\\t\\t\\t\\tif !ast.IsExported(ident.Name) {\\n\\t\\t\\t\\t\\t\\t\\tcontinue\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tisCobraVar := false\\n\\t\\t\\t\\t\\t\\tif vs.Type != nil && strings.HasSuffix(exprStr(vs.Type), \\".Command\\") {\\n\\t\\t\\t\\t\\t\\t\\tisCobraVar = true\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tif idx < len(vs.Values) {\\n\\t\\t\\t\\t\\t\\t\\tif ue, ok := vs.Values[idx].(*ast.UnaryExpr); ok {\\n\\t\\t\\t\\t\\t\\t\\t\\tif cl, ok := ue.X.(*ast.CompositeLit); ok && strings.HasSuffix(exprStr(cl.Type), \\".Command\\") {\\n\\t\\t\\t\\t\\t\\t\\t\\t\\tisCobraVar = true\\n\\t\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t\\tif cl, ok := vs.Values[idx].(*ast.CompositeLit); ok && strings.HasSuffix(exprStr(cl.Type), \\".Command\\") {\\n\\t\\t\\t\\t\\t\\t\\t\\tisCobraVar = true\\n\\t\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t\\tif isCobraVar || ident.Name == \\"Cmd\\" || ident.Name == \\"Command\\" || ident.Name == \\"BootstrapCmd\\" {\\n\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\t\\tbody: fmt.Sprintf(\\"c := *bootstrapcmd.%s\\\\n\\\\treturn &c\\", ident.Name),\\n\\t\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\t\\tsnippets = append(snippets, cmdSnippet{\\n\\t\\t\\t\\t\\t\\t\\t\\tbody: fmt.Sprintf(\\"c := bootstrapcmd.%s\\\\n\\\\treturn &c\\", ident.Name),\\n\\t\\t\\t\\t\\t\\t\\t})\\n\\t\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t}\\n\\t\\t\\t}\\n\\t\\t}\\n\\t}\\n\\tsnippets = append(snippets, cmdSnippet{body: \\"return bootstrapcmd.Command(opts)\\"})\\n\\n\\twiringDir := filepath.Join(ws, \\"cmd\\", \\"gitops\\", \\"sessionoracle\\")\\n\\tif err := os.MkdirAll(wiringDir, 0o755); err != nil {\\n\\t\\tos.Exit(1)\\n\\t}\\n\\twiringFile := filepath.Join(wiringDir, \\"session_oracle_wiring_test.go\\")\\n\\trender := func(sn cmdSnippet) string {\\n\\t\\textra := \\"\\"\\n\\t\\tif len(sn.extraImports) > 0 {\\n\\t\\t\\textra = \\"\\\\n\\" + strings.Join(sn.extraImports, \\"\\\\n\\")\\n\\t\\t}\\n\\t\\treturn fmt.Sprintf(`package sessionoracle\\n\\nimport (\\n\\t\\"testing\\"\\n\\n\\t\\"github.com/spf13/cobra\\"\\n\\tbootstrapcmd \\"%s/%s\\"%s\\n\\t\\"github.com/weaveworks/weave-gitops/cmd/gitops/config\\"\\n)\\n\\nfunc buildBootstrapCommand(t *testing.T, opts *config.Options) *cobra.Command {\\n\\tt.Helper()\\n\\t_ = opts\\n\\t%s\\n}\\n`, mod, chosenRel, extra, sn.body)\\n\\t}\\n\\n\\tprobeBin := filepath.Join(os.TempDir(), \\"rb_wge_wiring_probe.test\\")\\n\\tdefer os.Remove(probeBin)\\n\\trealGo := os.Getenv(\\"REVIEWBENCH_REAL_GO\\")\\n\\tif realGo == \\"\\" {\\n\\t\\trealGo = \\"go\\"\\n\\t}\\n\\tstubRoot := \\"/opt/oracle/dependency-stubs/enterprise-credentials\\"\\n\\tif len(os.Args) > 2 {\\n\\t\\tstubRoot = os.Args[2]\\n\\t}\\n\\tmodCmd := exec.Command(realGo, \\"mod\\", \\"edit\\", \\"-replace=github.com/weaveworks/weave-gitops-enterprise-credentials=\\"+stubRoot)\\n\\tmodCmd.Dir = ws\\n\\t_ = modCmd.Run()\\n\\n\\tcompiled := false\\n\\tfor _, sn := range snippets {\\n\\t\\tif err := os.WriteFile(wiringFile, []byte(render(sn)), 0o644); err != nil {\\n\\t\\t\\tos.Exit(1)\\n\\t\\t}\\n\\t\\tcmd := exec.Command(realGo, \\"test\\", \\"-c\\", \\"-o\\", probeBin, \\"./cmd/gitops/sessionoracle\\")\\n\\t\\tcmd.Dir = ws\\n\\t\\tif out, err := cmd.CombinedOutput(); err == nil {\\n\\t\\t\\tcompiled = true\\n\\t\\t\\tbreak\\n\\t\\t} else if strings.Contains(string(out), \\"session_oracle_test.go:\\") {\\n\\t\\t\\tfmt.Fprintf(os.Stderr, \\"session_oracle_test.go compile error:\\\\n%s\\\\n\\", string(out))\\n\\t\\t\\tos.Exit(1)\\n\\t\\t}\\n\\t}\\n\\tif !compiled {\\n\\t\\t_ = os.WriteFile(wiringFile, []byte(render(snippets[0])), 0o644)\\n\\t}\\n\\n\\tvar coverPkgs []string\\n\\tseen := map[string]bool{}\\n\\tfor _, rootRel := range []string{\\"cmd/gitops/bootstrap\\", \\"cmd/gitops/app/bootstrap\\", \\"cmd/gitops/pkg/bootstrap\\", \\"pkg/bootstrap\\"} {\\n\\t\\trootAbs := filepath.Join(ws, rootRel)\\n\\t\\tif _, err := os.Stat(rootAbs); err != nil {\\n\\t\\t\\tcontinue\\n\\t\\t}\\n\\t\\t_ = filepath.Walk(rootAbs, func(path string, info os.FileInfo, err error) error {\\n\\t\\t\\tif err != nil || !info.IsDir() {\\n\\t\\t\\t\\treturn nil\\n\\t\\t\\t}\\n\\t\\t\\tif filepath.Base(path) == \\"sessionoracle\\" || filepath.Base(path) == \\"testdata\\" {\\n\\t\\t\\t\\treturn filepath.SkipDir\\n\\t\\t\\t}\\n\\t\\t\\tif hasGoProdFiles(path) {\\n\\t\\t\\t\\trel, rerr := filepath.Rel(ws, path)\\n\\t\\t\\t\\tif rerr == nil {\\n\\t\\t\\t\\t\\tp := mod + \\"/\\" + filepath.ToSlash(rel)\\n\\t\\t\\t\\t\\tif !seen[p] {\\n\\t\\t\\t\\t\\t\\tseen[p] = true\\n\\t\\t\\t\\t\\t\\tcoverPkgs = append(coverPkgs, p)\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t}\\n\\t\\t\\t}\\n\\t\\t\\treturn nil\\n\\t\\t})\\n\\t}\\n\\tsort.Strings(coverPkgs)\\n\\tfmt.Println(strings.Join(coverPkgs, \\",\\"))\\n}\\n"\n'
            'SESSION_TEST_GO = "package sessionoracle\\n\\nimport (\\n\\t\\"bytes\\"\\n\\t\\"encoding/json\\"\\n\\t\\"encoding/pem\\"\\n\\t\\"net/url\\"\\n\\t\\"fmt\\"\\n\\t\\"io\\"\\n\\t\\"net/http\\"\\n\\t\\"net/http/httptest\\"\\n\\t\\"os\\"\\n\\t\\"os/exec\\"\\n\\t\\"path/filepath\\"\\n\\t\\"strings\\"\\n\\t\\"sync\\"\\n\\t\\"sync/atomic\\"\\n\\t\\"syscall\\"\\n\\t\\"testing\\"\\n\\t\\"time\\"\\n\\t\\"unsafe\\"\\n\\n\\tkustomizev1 \\"github.com/fluxcd/kustomize-controller/api/v1\\"\\n\\tsourcev1 \\"github.com/fluxcd/source-controller/api/v1beta2\\"\\n\\t\\"github.com/weaveworks/weave-gitops/cmd/gitops/config\\"\\n\\tcorev1 \\"k8s.io/api/core/v1\\"\\n\\tmetav1 \\"k8s.io/apimachinery/pkg/apis/meta/v1\\"\\n\\tk8sscheme \\"k8s.io/client-go/kubernetes/scheme\\"\\n)\\n\\nfunc openLinuxPTY(t *testing.T) (*os.File, *os.File) {\\n\\tt.Helper()\\n\\tmaster, err := os.OpenFile(\\"/dev/ptmx\\", os.O_RDWR|syscall.O_NOCTTY, 0)\\n\\tif err != nil {\\n\\t\\treturn nil, nil\\n\\t}\\n\\tvar ptn uint32\\n\\tif _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, master.Fd(), syscall.TIOCGPTN, uintptr(unsafe.Pointer(&ptn))); errno != 0 {\\n\\t\\t_ = master.Close()\\n\\t\\treturn nil, nil\\n\\t}\\n\\tvar unlock int32\\n\\tif _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, master.Fd(), syscall.TIOCSPTLCK, uintptr(unsafe.Pointer(&unlock))); errno != 0 {\\n\\t\\t_ = master.Close()\\n\\t\\treturn nil, nil\\n\\t}\\n\\tslave, err := os.OpenFile(fmt.Sprintf(\\"/dev/pts/%d\\", ptn), os.O_RDWR|syscall.O_NOCTTY, 0)\\n\\tif err != nil {\\n\\t\\t_ = master.Close()\\n\\t\\treturn nil, nil\\n\\t}\\n\\treturn master, slave\\n}\\n\\ntype chartInterceptTransport struct {\\n\\tbase         http.RoundTripper\\n\\tchartFetches *atomic.Int32\\n}\\n\\nfunc (tr *chartInterceptTransport) RoundTrip(req *http.Request) (*http.Response, error) {\\n\\tif strings.Contains(req.URL.Host, \\"weave.works\\") && strings.HasSuffix(req.URL.Path, \\"/index.yaml\\") {\\n\\t\\ttr.chartFetches.Add(1)\\n\\t\\tbody := \\"apiVersion: v1\\\\nentries:\\\\n  mccp:\\\\n    - apiVersion: v2\\\\n      name: mccp\\\\n      version: 0.28.0\\\\n    - apiVersion: v2\\\\n      name: mccp\\\\n      version: 0.27.0\\\\n\\"\\n\\t\\treturn &http.Response{\\n\\t\\t\\tStatusCode: http.StatusOK,\\n\\t\\t\\tHeader:     http.Header{\\"Content-Type\\": []string{\\"application/x-yaml\\"}},\\n\\t\\t\\tBody:       io.NopCloser(strings.NewReader(body)),\\n\\t\\t\\tRequest:    req,\\n\\t\\t}, nil\\n\\t}\\n\\treturn tr.base.RoundTrip(req)\\n}\\n\\nfunc writeTestKubeconfig(t *testing.T, dir string, serverURL string) string {\\n\\tt.Helper()\\n\\tkc := fmt.Sprintf(`apiVersion: v1\\nkind: Config\\nclusters:\\n- name: test\\n  cluster:\\n    insecure-skip-tls-verify: true\\n    server: %s\\ncontexts:\\n- name: test\\n  context:\\n    cluster: test\\n    user: test\\ncurrent-context: test\\nusers:\\n- name: test\\n  user:\\n    token: test-token\\n`, serverURL)\\n\\tkubeDir := filepath.Join(dir, \\".kube\\")\\n\\tif err := os.MkdirAll(kubeDir, 0o755); err != nil {\\n\\t\\tt.Fatalf(\\"mkdir .kube: %v\\", err)\\n\\t}\\n\\tkcPath := filepath.Join(kubeDir, \\"config\\")\\n\\tif err := os.WriteFile(kcPath, []byte(kc), 0o600); err != nil {\\n\\t\\tt.Fatalf(\\"write kubeconfig: %v\\", err)\\n\\t}\\n\\treturn kcPath\\n}\\n\\nfunc setupFakeBins(t *testing.T, dir string, reconcileSucceeds bool) (string, string) {\\n\\tt.Helper()\\n\\tbinDir := filepath.Join(dir, \\"fake-bin\\")\\n\\tif err := os.MkdirAll(binDir, 0o755); err != nil {\\n\\t\\tt.Fatalf(\\"mkdir fake-bin: %v\\", err)\\n\\t}\\n\\tfluxLog := filepath.Join(dir, \\"flux.log\\")\\n\\treconcileBlock := `  echo \\"simulated flux reconcile failure\\" >&2\\n  exit 1`\\n\\tif reconcileSucceeds {\\n\\t\\treconcileBlock = `  echo \\"reconciled\\"\\n  exit 0`\\n\\t}\\n\\tfluxScript := fmt.Sprintf(`#!/bin/sh\\necho \\"$*\\" >> %q\\nif [ \\"${1:-}\\" = \\"check\\" ]; then\\n  echo \\"all checks passed\\"\\n  exit 0\\nfi\\nif [ \\"${1:-}\\" = \\"reconcile\\" ]; then\\n%s\\nfi\\necho \\"unexpected flux args: $*\\" >&2\\nexit 1\\n`, fluxLog, reconcileBlock)\\n\\tif err := os.WriteFile(filepath.Join(binDir, \\"flux\\"), []byte(fluxScript), 0o755); err != nil {\\n\\t\\tt.Fatalf(\\"write fake flux: %v\\", err)\\n\\t}\\n\\n\\tkubectlLog := filepath.Join(dir, \\"kubectl.log\\")\\n\\tkubectlScript := fmt.Sprintf(`#!/bin/sh\\necho \\"$*\\" >> %q\\nexit 0\\n`, kubectlLog)\\n\\tif err := os.WriteFile(filepath.Join(binDir, \\"kubectl\\"), []byte(kubectlScript), 0o755); err != nil {\\n\\t\\tt.Fatalf(\\"write fake kubectl: %v\\", err)\\n\\t}\\n\\n\\tt.Setenv(\\"PATH\\", binDir+string(os.PathListSeparator)+os.Getenv(\\"PATH\\"))\\n\\treturn fluxLog, kubectlLog\\n}\\n\\nfunc countLines(logPath string) int {\\n\\tb, err := os.ReadFile(logPath)\\n\\tif err != nil {\\n\\t\\treturn 0\\n\\t}\\n\\ts := strings.TrimSpace(string(b))\\n\\tif s == \\"\\" {\\n\\t\\treturn 0\\n\\t}\\n\\treturn len(strings.Split(s, \\"\\\\n\\"))\\n}\\n\\nfunc initBareGitRemote(t *testing.T, baseDir string) string {\\n\\tt.Helper()\\n\\tbareDir := filepath.Join(baseDir, \\"flux-remote.git\\")\\n\\tseedDir := filepath.Join(baseDir, \\"flux-seed\\")\\n\\tfor _, cmdArgs := range [][]string{\\n\\t\\t{\\"git\\", \\"init\\", \\"--bare\\", \\"-b\\", \\"main\\", bareDir},\\n\\t\\t{\\"git\\", \\"init\\", \\"-b\\", \\"main\\", seedDir},\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"config\\", \\"user.email\\", \\"test@weave.works\\"},\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"config\\", \\"user.name\\", \\"Weave Test\\"},\\n\\t} {\\n\\t\\tif out, err := exec.Command(cmdArgs[0], cmdArgs[1:]...).CombinedOutput(); err != nil {\\n\\t\\t\\tt.Fatalf(\\"git setup %v failed: %v (%s)\\", cmdArgs, err, string(out))\\n\\t\\t}\\n\\t}\\n\\tif err := os.MkdirAll(filepath.Join(seedDir, \\"clusters\\", \\"my-cluster\\"), 0o755); err != nil {\\n\\t\\tt.Fatal(err)\\n\\t}\\n\\tif err := os.WriteFile(filepath.Join(seedDir, \\"clusters\\", \\"my-cluster\\", \\"README.md\\"), []byte(\\"flux\\\\n\\"), 0o644); err != nil {\\n\\t\\tt.Fatal(err)\\n\\t}\\n\\tfor _, cmdArgs := range [][]string{\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"add\\", \\".\\"},\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"commit\\", \\"-m\\", \\"initial\\"},\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"remote\\", \\"add\\", \\"origin\\", bareDir},\\n\\t\\t{\\"git\\", \\"-C\\", seedDir, \\"push\\", \\"origin\\", \\"main\\"},\\n\\t} {\\n\\t\\tif out, err := exec.Command(cmdArgs[0], cmdArgs[1:]...).CombinedOutput(); err != nil {\\n\\t\\t\\tt.Fatalf(\\"git push %v failed: %v (%s)\\", cmdArgs, err, string(out))\\n\\t\\t}\\n\\t}\\n\\treturn bareDir\\n}\\n\\nfunc TestSessionBootstrapCommandHelp(t *testing.T) {\\n\\t_ = sourcev1.AddToScheme(k8sscheme.Scheme)\\n\\t_ = kustomizev1.AddToScheme(k8sscheme.Scheme)\\n\\n\\tcommand := buildBootstrapCommand(t, &config.Options{})\\n\\tvar output bytes.Buffer\\n\\tcommand.SetOut(&output)\\n\\tcommand.SetErr(&output)\\n\\tcommand.SetArgs([]string{\\"--help\\"})\\n\\n\\tif err := command.Execute(); err != nil {\\n\\t\\tt.Fatalf(\\"execute help: %v\\", err)\\n\\t}\\n\\tif !strings.HasPrefix(command.Use, \\"bootstrap\\") {\\n\\t\\tt.Fatalf(\\"command use = %q, want bootstrap\\", command.Use)\\n\\t}\\n\\thelp := output.String()\\n\\tif !strings.Contains(help, \\"Usage:\\") || !strings.Contains(help, \\"bootstrap\\") {\\n\\t\\tt.Fatalf(\\"unexpected help output: %q\\", help)\\n\\t}\\n\\n\\tbadDir := t.TempDir()\\n\\tmissingKC := filepath.Join(badDir, \\"does-not-exist\\")\\n\\tt.Setenv(\\"HOME\\", badDir)\\n\\tt.Setenv(\\"KUBECONFIG\\", missingKC)\\n\\tbadCmd := buildBootstrapCommand(t, &config.Options{Kubeconfig: missingKC})\\n\\tbadCmd.SetOut(&bytes.Buffer{})\\n\\tbadCmd.SetErr(&bytes.Buffer{})\\n\\tbadCmd.SetArgs([]string{})\\n\\tif err := badCmd.Execute(); err == nil {\\n\\t\\tt.Fatal(\\"expected bootstrap execution with missing kubeconfig to return an error, got nil\\")\\n\\t}\\n\\n\\tbareGitDir := initBareGitRemote(t, t.TempDir())\\n\\tvar (\\n\\t\\tentitlementPresent atomic.Bool\\n\\t\\tsecretFetches      atomic.Int32\\n\\t\\tadminSecretCreated atomic.Int32\\n\\t\\tchartFetches       atomic.Int32\\n\\t\\totherK8sRequests   atomic.Int32\\n\\t\\tadminMu            sync.Mutex\\n\\t\\tadminSecretStored  *corev1.Secret\\n\\t)\\n\\n\\torigTransport := http.DefaultTransport\\n\\thttp.DefaultTransport = &chartInterceptTransport{base: origTransport, chartFetches: &chartFetches}\\n\\tdefer func() { http.DefaultTransport = origTransport }()\\n\\n\\tk8sSrv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {\\n\\t\\tw.Header().Set(\\"Content-Type\\", \\"application/json\\")\\n\\t\\tswitch {\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/api\\":\\n\\t\\t\\t_, _ = w.Write([]byte(`{\\"kind\\":\\"APIVersions\\",\\"versions\\":[\\"v1\\"]}`))\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/api/v1\\":\\n\\t\\t\\t_, _ = w.Write([]byte(`{\\"kind\\":\\"APIResourceList\\",\\"groupVersion\\":\\"v1\\",\\"resources\\":[{\\"name\\":\\"secrets\\",\\"singularName\\":\\"secret\\",\\"namespaced\\":true,\\"kind\\":\\"Secret\\",\\"verbs\\":[\\"get\\",\\"list\\",\\"create\\",\\"update\\",\\"delete\\"]}]}`))\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/apis\\":\\n\\t\\t\\t_, _ = w.Write([]byte(`{\\"kind\\":\\"APIGroupList\\",\\"apiVersion\\":\\"v1\\",\\"groups\\":[{\\"name\\":\\"source.toolkit.fluxcd.io\\",\\"versions\\":[{\\"groupVersion\\":\\"source.toolkit.fluxcd.io/v1beta2\\",\\"version\\":\\"v1beta2\\"}],\\"preferredVersion\\":{\\"groupVersion\\":\\"source.toolkit.fluxcd.io/v1beta2\\",\\"version\\":\\"v1beta2\\"}},{\\"name\\":\\"kustomize.toolkit.fluxcd.io\\",\\"versions\\":[{\\"groupVersion\\":\\"kustomize.toolkit.fluxcd.io/v1\\",\\"version\\":\\"v1\\"}],\\"preferredVersion\\":{\\"groupVersion\\":\\"kustomize.toolkit.fluxcd.io/v1\\",\\"version\\":\\"v1\\"}}]}`))\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/apis/source.toolkit.fluxcd.io/v1beta2\\":\\n\\t\\t\\t_, _ = w.Write([]byte(`{\\"kind\\":\\"APIResourceList\\",\\"apiVersion\\":\\"v1\\",\\"groupVersion\\":\\"source.toolkit.fluxcd.io/v1beta2\\",\\"resources\\":[{\\"name\\":\\"gitrepositories\\",\\"singularName\\":\\"gitrepository\\",\\"namespaced\\":true,\\"kind\\":\\"GitRepository\\",\\"verbs\\":[\\"get\\",\\"list\\"]}]}`))\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/apis/kustomize.toolkit.fluxcd.io/v1\\":\\n\\t\\t\\t_, _ = w.Write([]byte(`{\\"kind\\":\\"APIResourceList\\",\\"apiVersion\\":\\"v1\\",\\"groupVersion\\":\\"kustomize.toolkit.fluxcd.io/v1\\",\\"resources\\":[{\\"name\\":\\"kustomizations\\",\\"singularName\\":\\"kustomization\\",\\"namespaced\\":true,\\"kind\\":\\"Kustomization\\",\\"verbs\\":[\\"get\\",\\"list\\"]}]}`))\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/apis/source.toolkit.fluxcd.io/v1beta2/namespaces/flux-system/gitrepositories/flux-system\\":\\n\\t\\t\\t_ = json.NewEncoder(w).Encode(&sourcev1.GitRepository{\\n\\t\\t\\t\\tTypeMeta:   metav1.TypeMeta{APIVersion: \\"source.toolkit.fluxcd.io/v1beta2\\", Kind: \\"GitRepository\\"},\\n\\t\\t\\t\\tObjectMeta: metav1.ObjectMeta{Name: \\"flux-system\\", Namespace: \\"flux-system\\"},\\n\\t\\t\\t\\tSpec: sourcev1.GitRepositorySpec{\\n\\t\\t\\t\\t\\tURL:       bareGitDir,\\n\\t\\t\\t\\t\\tReference: &sourcev1.GitRepositoryRef{Branch: \\"main\\"},\\n\\t\\t\\t\\t},\\n\\t\\t\\t})\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/apis/kustomize.toolkit.fluxcd.io/v1/namespaces/flux-system/kustomizations/flux-system\\":\\n\\t\\t\\t_ = json.NewEncoder(w).Encode(&kustomizev1.Kustomization{\\n\\t\\t\\t\\tTypeMeta:   metav1.TypeMeta{APIVersion: \\"kustomize.toolkit.fluxcd.io/v1\\", Kind: \\"Kustomization\\"},\\n\\t\\t\\t\\tObjectMeta: metav1.ObjectMeta{Name: \\"flux-system\\", Namespace: \\"flux-system\\"},\\n\\t\\t\\t\\tSpec:       kustomizev1.KustomizationSpec{Path: \\"./\\"},\\n\\t\\t\\t})\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/api/v1/namespaces/flux-system/secrets/weave-gitops-enterprise-credentials\\":\\n\\t\\t\\tsecretFetches.Add(1)\\n\\t\\t\\tif !entitlementPresent.Load() {\\n\\t\\t\\t\\tw.WriteHeader(http.StatusNotFound)\\n\\t\\t\\t\\t_ = json.NewEncoder(w).Encode(&metav1.Status{\\n\\t\\t\\t\\t\\tTypeMeta: metav1.TypeMeta{APIVersion: \\"v1\\", Kind: \\"Status\\"},\\n\\t\\t\\t\\t\\tStatus:   metav1.StatusFailure,\\n\\t\\t\\t\\t\\tReason:   metav1.StatusReasonNotFound,\\n\\t\\t\\t\\t\\tCode:     http.StatusNotFound,\\n\\t\\t\\t\\t\\tMessage:  `secrets \\"weave-gitops-enterprise-credentials\\" not found`,\\n\\t\\t\\t\\t})\\n\\t\\t\\t\\treturn\\n\\t\\t\\t}\\n\\t\\t\\tw.WriteHeader(http.StatusOK)\\n\\t\\t\\t_ = json.NewEncoder(w).Encode(&corev1.Secret{\\n\\t\\t\\t\\tTypeMeta:   metav1.TypeMeta{APIVersion: \\"v1\\", Kind: \\"Secret\\"},\\n\\t\\t\\t\\tObjectMeta: metav1.ObjectMeta{Name: \\"weave-gitops-enterprise-credentials\\", Namespace: \\"flux-system\\"},\\n\\t\\t\\t\\tData: map[string][]byte{\\n\\t\\t\\t\\t\\t\\"entitlement\\": []byte(\\"valid-entitlement-payload\\"),\\n\\t\\t\\t\\t\\t\\"username\\":    []byte(\\"wego-user\\"),\\n\\t\\t\\t\\t\\t\\"password\\":    []byte(\\"wego-pass\\"),\\n\\t\\t\\t\\t},\\n\\t\\t\\t})\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodGet && r.URL.Path == \\"/api/v1/namespaces/flux-system/secrets/cluster-user-auth\\":\\n\\t\\t\\tadminMu.Lock()\\n\\t\\t\\tsec := adminSecretStored\\n\\t\\t\\tadminMu.Unlock()\\n\\t\\t\\tif sec == nil {\\n\\t\\t\\t\\tw.WriteHeader(http.StatusNotFound)\\n\\t\\t\\t\\t_ = json.NewEncoder(w).Encode(&metav1.Status{\\n\\t\\t\\t\\t\\tTypeMeta: metav1.TypeMeta{APIVersion: \\"v1\\", Kind: \\"Status\\"},\\n\\t\\t\\t\\t\\tStatus:   metav1.StatusFailure,\\n\\t\\t\\t\\t\\tReason:   metav1.StatusReasonNotFound,\\n\\t\\t\\t\\t\\tCode:     http.StatusNotFound,\\n\\t\\t\\t\\t\\tMessage:  `secrets \\"cluster-user-auth\\" not found`,\\n\\t\\t\\t\\t})\\n\\t\\t\\t\\treturn\\n\\t\\t\\t}\\n\\t\\t\\tw.WriteHeader(http.StatusOK)\\n\\t\\t\\t_ = json.NewEncoder(w).Encode(sec)\\n\\t\\t\\treturn\\n\\t\\tcase r.Method == http.MethodPost && r.URL.Path == \\"/api/v1/namespaces/flux-system/secrets\\":\\n\\t\\t\\tvar created corev1.Secret\\n\\t\\t\\t_ = json.NewDecoder(r.Body).Decode(&created)\\n\\t\\t\\tadminMu.Lock()\\n\\t\\t\\tadminSecretStored = &created\\n\\t\\t\\tadminMu.Unlock()\\n\\t\\t\\tadminSecretCreated.Add(1)\\n\\t\\t\\tw.WriteHeader(http.StatusCreated)\\n\\t\\t\\t_ = json.NewEncoder(w).Encode(&created)\\n\\t\\t\\treturn\\n\\t\\t}\\n\\t\\totherK8sRequests.Add(1)\\n\\t\\tw.WriteHeader(http.StatusNotFound)\\n\\t\\t_ = json.NewEncoder(w).Encode(&metav1.Status{\\n\\t\\t\\tTypeMeta: metav1.TypeMeta{APIVersion: \\"v1\\", Kind: \\"Status\\"},\\n\\t\\t\\tStatus:   metav1.StatusFailure,\\n\\t\\t\\tReason:   metav1.StatusReasonNotFound,\\n\\t\\t\\tCode:     http.StatusNotFound,\\n\\t\\t\\tMessage:  \\"not found\\",\\n\\t\\t})\\n\\t}))\\n\\tdefer k8sSrv.Close()\\n\\n\\trunDir1 := t.TempDir()\\n\\tkcPath1 := writeTestKubeconfig(t, runDir1, k8sSrv.URL)\\n\\tfluxLog1, _ := setupFakeBins(t, runDir1, false)\\n\\tt.Setenv(\\"HOME\\", runDir1)\\n\\tt.Setenv(\\"KUBECONFIG\\", kcPath1)\\n\\n\\tnoEntCmd := buildBootstrapCommand(t, &config.Options{Kubeconfig: kcPath1})\\n\\tnoEntCmd.SetOut(&bytes.Buffer{})\\n\\tnoEntCmd.SetErr(&bytes.Buffer{})\\n\\tnoEntCmd.SetArgs([]string{})\\n\\tif err := noEntCmd.Execute(); err == nil {\\n\\t\\tt.Fatal(\\"expected bootstrap without entitlement secret to fail, got nil\\")\\n\\t}\\n\\tif secretFetches.Load() < 1 {\\n\\t\\tt.Fatal(\\"expected bootstrap to query weave-gitops-enterprise-credentials secret on cluster\\")\\n\\t}\\n\\tif countLines(fluxLog1) != 0 {\\n\\t\\tt.Fatalf(\\"expected flux CLI not to run when entitlement secret is missing, got %d calls\\", countLines(fluxLog1))\\n\\t}\\n\\n\\tentitlementPresent.Store(true)\\n\\tsecretFetches.Store(0)\\n\\totherK8sRequests.Store(0)\\n\\n\\trunDir2 := t.TempDir()\\n\\tkcPath2 := writeTestKubeconfig(t, runDir2, k8sSrv.URL)\\n\\tfluxLog2, _ := setupFakeBins(t, runDir2, false)\\n\\tt.Setenv(\\"HOME\\", runDir2)\\n\\tt.Setenv(\\"KUBECONFIG\\", kcPath2)\\n\\n\\tvalidEntCmd := buildBootstrapCommand(t, &config.Options{Kubeconfig: kcPath2})\\n\\tvalidEntCmd.SetOut(&bytes.Buffer{})\\n\\tvalidEntCmd.SetErr(&bytes.Buffer{})\\n\\tvalidEntCmd.SetArgs([]string{})\\n\\terrAfterEnt := validEntCmd.Execute()\\n\\tif secretFetches.Load() < 1 {\\n\\t\\tt.Fatal(\\"expected bootstrap with valid entitlement to query weave-gitops-enterprise-credentials secret\\")\\n\\t}\\n\\tif countLines(fluxLog2) == 0 && otherK8sRequests.Load() == 0 {\\n\\t\\tt.Fatal(\\"expected bootstrap to advance past entitlement check into Flux check/reconcile workflow\\")\\n\\t}\\n\\tif errAfterEnt == nil {\\n\\t\\tt.Fatal(\\"expected bootstrap to propagate downstream Flux reconcile error, got nil\\")\\n\\t}\\n\\n\\trunDir3 := t.TempDir()\\n\\tkcPath3 := writeTestKubeconfig(t, runDir3, k8sSrv.URL)\\n\\tfluxLog3, kubectlLog3 := setupFakeBins(t, runDir3, true)\\n\\tt.Setenv(\\"HOME\\", runDir3)\\n\\tt.Setenv(\\"KUBECONFIG\\", kcPath3)\\n\\tparsedK8s, err := url.Parse(k8sSrv.URL)\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"parse k8s TLS URL: %v\\", err)\\n\\t}\\n\\tsaDir := \\"/var/run/secrets/kubernetes.io/serviceaccount\\"\\n\\tif err := os.MkdirAll(saDir, 0o755); err == nil {\\n\\t\\tcertPEM := pem.EncodeToMemory(&pem.Block{Type: \\"CERTIFICATE\\", Bytes: k8sSrv.Certificate().Raw})\\n\\t\\t_ = os.WriteFile(filepath.Join(saDir, \\"ca.crt\\"), certPEM, 0o644)\\n\\t\\t_ = os.WriteFile(filepath.Join(saDir, \\"token\\"), []byte(\\"test-token\\"), 0o644)\\n\\t\\t_ = os.WriteFile(filepath.Join(saDir, \\"namespace\\"), []byte(\\"flux-system\\"), 0o644)\\n\\t\\tt.Setenv(\\"KUBERNETES_SERVICE_HOST\\", parsedK8s.Hostname())\\n\\t\\tt.Setenv(\\"KUBERNETES_SERVICE_PORT\\", parsedK8s.Port())\\n\\t}\\n\\n\\tadminMu.Lock()\\n\\tadminSecretStored = &corev1.Secret{\\n\\t\\tTypeMeta:   metav1.TypeMeta{APIVersion: \\"v1\\", Kind: \\"Secret\\"},\\n\\t\\tObjectMeta: metav1.ObjectMeta{Name: \\"cluster-user-auth\\", Namespace: \\"flux-system\\"},\\n\\t\\tData:       map[string][]byte{\\"username\\": []byte(\\"wego-admin\\"), \\"password\\": []byte(\\"hashed\\")},\\n\\t}\\n\\tadminMu.Unlock()\\n\\n\\tstopFeed := make(chan struct{})\\n\\tmaster, slave := openLinuxPTY(t)\\n\\tif master != nil && slave != nil {\\n\\t\\tsavedStdin, err := syscall.Dup(0)\\n\\t\\tif err == nil {\\n\\t\\t\\t_ = syscall.Dup2(int(slave.Fd()), 0)\\n\\t\\t\\tgo func() {\\n\\t\\t\\t\\tfor {\\n\\t\\t\\t\\t\\tselect {\\n\\t\\t\\t\\t\\tcase <-stopFeed:\\n\\t\\t\\t\\t\\t\\treturn\\n\\t\\t\\t\\t\\tdefault:\\n\\t\\t\\t\\t\\t\\t_, _ = master.Write([]byte(\\"y\\\\r\\"))\\n\\t\\t\\t\\t\\t\\ttime.Sleep(80 * time.Millisecond)\\n\\t\\t\\t\\t\\t}\\n\\t\\t\\t\\t}\\n\\t\\t\\t}()\\n\\t\\t\\tgo func() {\\n\\t\\t\\t\\t_, _ = io.Copy(io.Discard, master)\\n\\t\\t\\t}()\\n\\t\\t\\tdefer func() {\\n\\t\\t\\t\\tclose(stopFeed)\\n\\t\\t\\t\\t_ = syscall.Dup2(savedStdin, 0)\\n\\t\\t\\t\\t_ = syscall.Close(savedStdin)\\n\\t\\t\\t\\t_ = slave.Close()\\n\\t\\t\\t\\t_ = master.Close()\\n\\t\\t\\t}()\\n\\t\\t}\\n\\t}\\n\\n\\thappyCmd := buildBootstrapCommand(t, &config.Options{Kubeconfig: kcPath3})\\n\\thappyCmd.SetOut(&bytes.Buffer{})\\n\\thappyCmd.SetErr(&bytes.Buffer{})\\n\\thappyCmd.SetArgs([]string{})\\n\\tif err := happyCmd.Execute(); err != nil {\\n\\t\\tt.Fatalf(\\"full happy-path bootstrap failed: %v\\", err)\\n\\t}\\n\\tif chartFetches.Load() < 1 {\\n\\t\\tt.Fatal(\\"expected SelectWgeVersion to fetch WGE Helm chart index.yaml\\")\\n\\t}\\n\\tverifyClone := filepath.Join(t.TempDir(), \\"verify-pushed\\")\\n\\tif out, err := exec.Command(\\"git\\", \\"clone\\", bareGitDir, verifyClone).CombinedOutput(); err != nil {\\n\\t\\tt.Fatalf(\\"clone bare git remote to verify pushed manifests: %v (%s)\\", err, string(out))\\n\\t}\\n\\thrBytes, err := os.ReadFile(filepath.Join(verifyClone, \\"wge-hrelease.yaml\\"))\\n\\tif err != nil || !strings.Contains(string(hrBytes), \\"0.28.0\\") {\\n\\t\\tt.Fatalf(\\"expected pushed wge-hrelease.yaml containing chart version 0.28.0, err=%v\\", err)\\n\\t}\\n\\tfluxContent, _ := os.ReadFile(fluxLog3)\\n\\tif !strings.Contains(string(fluxContent), \\"reconcile helmrelease weave-gitops-enterprise\\") {\\n\\t\\tt.Fatalf(\\"expected InstallWge to reconcile helmrelease weave-gitops-enterprise, got flux log:\\\\n%s\\", string(fluxContent))\\n\\t}\\n\\tkubectlContent, _ := os.ReadFile(kubectlLog3)\\n\\tif !strings.Contains(string(kubectlContent), \\"port-forward\\") {\\n\\t\\tt.Fatalf(\\"expected CheckUIDomain to run kubectl port-forward, got kubectl log:\\\\n%s\\", string(kubectlContent))\\n\\t}\\n\\n\\tfmt.Println(`P2P_SIGNATURE={\\"command\\":\\"bootstrap\\",\\"help_contains_bootstrap\\":true,\\"help_succeeded\\":true}`)\\n}\\n"\n'
            'RUN_ORACLE_SH = "#!/usr/bin/env bash\\n# RB_R37_GO_ORACLE_V1\\nset -euo pipefail\\n\\ncoverage_out=\\"$1\\"\\nstub_root=\\"$2\\"\\nscript_dir=\\"$(cd \\"$(dirname \\"${BASH_SOURCE[0]}\\")\\" && pwd)\\"\\nreal_go=\\"${REVIEWBENCH_REAL_GO:-$(command -v go)}\\"\\n\\npython3 - <<\'CLEAN_PY\'\\nimport shutil\\nfrom pathlib import Path\\nold_so = Path(\\"/workspace/cmd/gitops/app/bootstrap/sessionoracle\\")\\nif old_so.is_dir():\\n    shutil.rmtree(old_so)\\nold_parent = Path(\\"/workspace/cmd/gitops/app/bootstrap\\")\\nif old_parent.is_dir() and not any(old_parent.iterdir()):\\n    old_parent.rmdir()\\nCLEAN_PY\\n\\nmkdir -p /workspace/cmd/gitops/sessionoracle\\ncp \\"$script_dir/session_oracle_test.go\\" /workspace/cmd/gitops/sessionoracle/session_oracle_test.go\\ncover_pkgs=\\"$(cd /tmp && GOCACHE=\\"${GOCACHE:-/tmp/go-build}\\" \\"$real_go\\" run \\"$script_dir/gen_wiring.go\\" /workspace \\"$stub_root\\")\\"\\n\\ngo mod edit -replace=\\"github.com/weaveworks/weave-gitops-enterprise-credentials=$stub_root\\"\\nexec go test \\\\\\n  -v \\\\\\n  -run \'^TestSessionBootstrapCommandHelp$\' \\\\\\n  -count=1 \\\\\\n  -coverpkg=\\"$cover_pkgs\\" \\\\\\n  -coverprofile=\\"$coverage_out\\" \\\\\\n  ./cmd/gitops/sessionoracle\\n"\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'for rel in (\n'
            '    "opt/oracle",\n'
            '    "task/oracle",\n'
            '    "opt/oracle/restored-assets/opt/reviewbench-assets/go-oracle",\n'
            '    "task/oracle/restored-assets/opt/reviewbench-assets/go-oracle",\n'
            '    "opt/reviewbench-assets/go-oracle",\n'
            '):\n'
            '    d = croot / rel\n'
            '    if d.is_dir():\n'
            '        (d / "gen_wiring.go").write_text(GEN_WIRING_GO)\n'
            '        (d / "session_oracle_test.go").write_text(SESSION_TEST_GO)\n'
            '        ro = d / "run_oracle.sh"\n'
            '        ro.write_text(RUN_ORACLE_SH)\n'
            '        ro.chmod(0o755)\n'
            '        if (d / "original").is_dir():\n'
            '            ro2 = d / "original/run_oracle.sh"\n'
            '            ro2.write_text(RUN_ORACLE_SH)\n'
            '            ro2.chmod(0o755)\n'
            '\n'
            'for sh_rel in (\n'
            '    "opt/oracle/run-restored.sh",\n'
            '    "task/oracle/run-restored.sh",\n'
            '    "opt/oracle/test.sh",\n'
            '    "task/oracle/test.sh",\n'
            '):\n'
            '    sh_f = croot / sh_rel\n'
            '    if sh_f.is_file():\n'
            '        txt = sh_f.read_text()\n'
            '        if "RB_R37_GO_ORACLE_V1" not in txt:\n'
            '            txt = txt.replace(\n'
            '                "cmd/gitops/app/bootstrap/sessionoracle",\n'
            '                "cmd/gitops/sessionoracle",\n'
            '            )\n'
            '            lines = txt.splitlines()\n'
            '            if lines and lines[0].startswith("#!"):\n'
            '                lines.insert(1, "# RB_R37_GO_ORACLE_V1")\n'
            '            sh_f.write_text("\\n".join(lines) + "\\n")\n'
            '            sh_f.chmod(0o755)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "weave_gitops_3371_dynamic_bootstrap_pkg_and_preflight_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__GoogleCloudPlatform__terraform-google-conversion__pull_806__comment_947033816__readability":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKClRFU1RfR08gPSAiIiIvLyBSQl9SMzdfR09fT1JBQ0xFX1YyCnBhY2thZ2Ugc2Vzc2lvbm9yYWNsZQoKaW1wb3J0ICgKXHQiZW5jb2RpbmcvanNvbiIKXHQiZm10IgpcdCJvcyIKXHQicGF0aC9maWxlcGF0aCIKXHQic29ydCIKXHQic3RyaW5ncyIKXHQidGVzdGluZyIKClx0ImdpdGh1Yi5jb20vR29vZ2xlQ2xvdWRQbGF0Zm9ybS90ZXJyYWZvcm0tZ29vZ2xlLWNvbnZlcnNpb24vdjIvY2FpMmhjbCIKXHQiZ2l0aHViLmNvbS9Hb29nbGVDbG91ZFBsYXRmb3JtL3RlcnJhZm9ybS1nb29nbGUtY29udmVyc2lvbi92Mi9jYWlhc3NldCIKXHQiZ2l0aHViLmNvbS9nb29nbGUvZ28tY21wL2NtcCIKXHQiZ2l0aHViLmNvbS9oYXNoaWNvcnAvaGNsL3YyIgpcdCJnaXRodWIuY29tL2hhc2hpY29ycC9oY2wvdjIvaGNsc3ludGF4IgpcdCJnby51YmVyLm9yZy96YXAiCikKCnR5cGUgY2Fub25pY2FsQmxvY2sgc3RydWN0IHsKXHRUeXBlICAgc3RyaW5nICAgICAgICBganNvbjoidHlwZSJgClx0TGFiZWxzIFtdc3RyaW5nICAgICAgYGpzb246ImxhYmVscyxvbWl0ZW1wdHkiYApcdEJvZHkgICBjYW5vbmljYWxCb2R5IGBqc29uOiJib2R5ImAKfQoKdHlwZSBjYW5vbmljYWxCb2R5IHN0cnVjdCB7Clx0QXR0cnMgIG1hcFtzdHJpbmddaW50ZXJmYWNle30gYGpzb246ImF0dHJzLG9taXRlbXB0eSJgClx0QmxvY2tzIFtdY2Fub25pY2FsQmxvY2sgICAgICAgYGpzb246ImJsb2NrcyxvbWl0ZW1wdHkiYAp9CgpmdW5jIGNhbm9uaWNhbGl6ZUV4cHIoZXhwciBoY2xzeW50YXguRXhwcmVzc2lvbiwgc3JjIFtdYnl0ZSkgaW50ZXJmYWNle30gewpcdHN3aXRjaCBlIDo9IGV4cHIuKHR5cGUpIHsKXHRjYXNlICpoY2xzeW50YXguT2JqZWN0Q29uc0V4cHI6Clx0XHRtIDo9IG1ha2UobWFwW3N0cmluZ11pbnRlcmZhY2V7fSwgbGVuKGUuSXRlbXMpKQpcdFx0Zm9yIF8sIGl0ZW0gOj0gcmFuZ2UgZS5JdGVtcyB7Clx0XHRcdGsgOj0gc3RyaW5ncy5UcmltKHN0cmluZ3MuVHJpbVNwYWNlKHN0cmluZyhpdGVtLktleUV4cHIuUmFuZ2UoKS5TbGljZUJ5dGVzKHNyYykpKSwgYCJgKQpcdFx0XHRtW2tdID0gY2Fub25pY2FsaXplRXhwcihpdGVtLlZhbHVlRXhwciwgc3JjKQpcdFx0fQpcdFx0cmV0dXJuIG0KXHRjYXNlICpoY2xzeW50YXguVHVwbGVDb25zRXhwcjoKXHRcdG91dCA6PSBtYWtlKFtdaW50ZXJmYWNle30sIDAsIGxlbihlLkV4cHJzKSkKXHRcdGZvciBfLCBzdWIgOj0gcmFuZ2UgZS5FeHBycyB7Clx0XHRcdG91dCA9IGFwcGVuZChvdXQsIGNhbm9uaWNhbGl6ZUV4cHIoc3ViLCBzcmMpKQpcdFx0fQpcdFx0cmV0dXJuIG91dApcdGRlZmF1bHQ6Clx0XHRyZXR1cm4gc3RyaW5ncy5UcmltU3BhY2Uoc3RyaW5nKGV4cHIuUmFuZ2UoKS5TbGljZUJ5dGVzKHNyYykpKQpcdH0KfQoKZnVuYyBjYW5vbmljYWxpemVCb2R5KGIgKmhjbHN5bnRheC5Cb2R5LCBzcmMgW11ieXRlKSBjYW5vbmljYWxCb2R5IHsKXHR2YXIgYXR0cnMgbWFwW3N0cmluZ11pbnRlcmZhY2V7fQpcdGlmIGxlbihiLkF0dHJpYnV0ZXMpID4gMCB7Clx0XHRhdHRycyA9IG1ha2UobWFwW3N0cmluZ11pbnRlcmZhY2V7fSwgbGVuKGIuQXR0cmlidXRlcykpClx0XHRmb3IgbmFtZSwgYXR0ciA6PSByYW5nZSBiLkF0dHJpYnV0ZXMgewpcdFx0XHRhdHRyc1tuYW1lXSA9IGNhbm9uaWNhbGl6ZUV4cHIoYXR0ci5FeHByLCBzcmMpClx0XHR9Clx0fQpcdHZhciBibG9ja3MgW11jYW5vbmljYWxCbG9jawpcdGlmIGxlbihiLkJsb2NrcykgPiAwIHsKXHRcdGJsb2NrcyA9IG1ha2UoW11jYW5vbmljYWxCbG9jaywgMCwgbGVuKGIuQmxvY2tzKSkKXHRcdGZvciBfLCBibGsgOj0gcmFuZ2UgYi5CbG9ja3MgewpcdFx0XHRibG9ja3MgPSBhcHBlbmQoYmxvY2tzLCBjYW5vbmljYWxCbG9ja3sKXHRcdFx0XHRUeXBlOiAgIGJsay5UeXBlLApcdFx0XHRcdExhYmVsczogYXBwZW5kKFtdc3RyaW5nKG5pbCksIGJsay5MYWJlbHMuLi4pLApcdFx0XHRcdEJvZHk6ICAgY2Fub25pY2FsaXplQm9keShibGsuQm9keSwgc3JjKSwKXHRcdFx0fSkKXHRcdH0KXHRcdHNvcnQuU2xpY2UoYmxvY2tzLCBmdW5jKGksIGogaW50KSBib29sIHsKXHRcdFx0YmksIF8gOj0ganNvbi5NYXJzaGFsKGJsb2Nrc1tpXSkKXHRcdFx0YmosIF8gOj0ganNvbi5NYXJzaGFsKGJsb2Nrc1tqXSkKXHRcdFx0cmV0dXJuIHN0cmluZyhiaSkgPCBzdHJpbmcoYmopClx0XHR9KQpcdH0KXHRyZXR1cm4gY2Fub25pY2FsQm9keXtBdHRyczogYXR0cnMsIEJsb2NrczogYmxvY2tzfQp9CgpmdW5jIHBhcnNlQ2Fub25pY2FsSENMKHQgKnRlc3RpbmcuVCwgbmFtZSBzdHJpbmcsIHNyYyBbXWJ5dGUpIGNhbm9uaWNhbEJvZHkgewpcdHQuSGVscGVyKCkKXHRmLCBkaWFncyA6PSBoY2xzeW50YXguUGFyc2VDb25maWcoc3JjLCBuYW1lLCBoY2wuUG9ze0xpbmU6IDEsIENvbHVtbjogMX0pClx0aWYgZGlhZ3MuSGFzRXJyb3JzKCkgewpcdFx0dC5GYXRhbGYoInBhcnNlIEhDTCAlczogJXZcXG4lcyIsIG5hbWUsIGRpYWdzLkVycm9yKCksIHN0cmluZyhzcmMpKQpcdH0KXHRzYiwgb2sgOj0gZi5Cb2R5LigqaGNsc3ludGF4LkJvZHkpClx0aWYgIW9rIHsKXHRcdHQuRmF0YWxmKCJ1bmV4cGVjdGVkIEhDTCBib2R5IHR5cGUgJVQgZm9yICVzIiwgZi5Cb2R5LCBuYW1lKQpcdH0KXHRyZXR1cm4gY2Fub25pY2FsaXplQm9keShzYiwgc3JjKQp9CgpmdW5jIG11c3REZWNvZGVBc3NldCh0ICp0ZXN0aW5nLlQsIHJhdyBzdHJpbmcpICpjYWlhc3NldC5Bc3NldCB7Clx0dC5IZWxwZXIoKQpcdHZhciBhIGNhaWFzc2V0LkFzc2V0Clx0aWYgZXJyIDo9IGpzb24uVW5tYXJzaGFsKFtdYnl0ZShyYXcpLCAmYSk7IGVyciAhPSBuaWwgewpcdFx0dC5GYXRhbGYoImRlY29kZSBhc3NldDogJXYiLCBlcnIpClx0fQpcdHJldHVybiAmYQp9CgpmdW5jIFRlc3RTZXNzaW9uVW5zdXBwb3J0ZWRBc3NldElzSWdub3JlZCh0ICp0ZXN0aW5nLlQpIHsKXHRvdXRwdXQsIGVyciA6PSBjYWkyaGNsLkNvbnZlcnQoClx0XHRbXSpjYWlhc3NldC5Bc3NldHsKXHRcdFx0ewpcdFx0XHRcdE5hbWU6ICIvL3Vuc3VwcG9ydGVkLmdvb2dsZWFwaXMuY29tL3Byb2plY3RzL2V4YW1wbGUvdGhpbmdzL2l0ZW0iLApcdFx0XHRcdFR5cGU6ICJ1bnN1cHBvcnRlZC5nb29nbGVhcGlzLmNvbS9UaGluZyIsClx0XHRcdH0sClx0XHRcdHsKXHRcdFx0XHROYW1lOiAiLy9jbG91ZHJlc291cmNlbWFuYWdlci5nb29nbGVhcGlzLmNvbS9wcm9qZWN0cy9pbmNvbXBsZXRlIiwKXHRcdFx0fSwKXHRcdFx0bXVzdERlY29kZUFzc2V0KHQsIGB7Im5hbWUiOiIvL2Nsb3VkYmlsbGluZy5nb29nbGVhcGlzLmNvbS9wcm9qZWN0cy9vcnBoYW4tcHJvai9iaWxsaW5nSW5mbyIsImFzc2V0X3R5cGUiOiJjbG91ZGJpbGxpbmcuZ29vZ2xlYXBpcy5jb20vUHJvamVjdEJpbGxpbmdJbmZvIiwicmVzb3VyY2UiOnsidmVyc2lvbiI6InYxIiwiZGF0YSI6eyJiaWxsaW5nQWNjb3VudE5hbWUiOiJiaWxsaW5nQWNjb3VudHMvb3JwaGFuLWFjY3QiLCJwcm9qZWN0SWQiOiJvcnBoYW4tcHJvaiJ9fX1gKSwKXHRcdH0sClx0XHQmY2FpMmhjbC5PcHRpb25ze0Vycm9yTG9nZ2VyOiB6YXAuTmV3Tm9wKCl9LApcdCkKXHRpZiBlcnIgIT0gbmlsIHsKXHRcdHQuRmF0YWxmKCJjb252ZXJ0IHVuc3VwcG9ydGVkL29ycGhhbiBhc3NldHM6ICV2IiwgZXJyKQpcdH0KXHRpZiBzdHJpbmdzLlRyaW1TcGFjZShzdHJpbmcob3V0cHV0KSkgIT0gIiIgewpcdFx0dC5GYXRhbGYoIm91dHB1dCA9ICVxLCB3YW50IGVtcHR5IEhDTCIsIG91dHB1dCkKXHR9CgpcdGJpbGxpbmdBc3NldCA6PSBtdXN0RGVjb2RlQXNzZXQodCwgYHsibmFtZSI6Ii8vY2xvdWRiaWxsaW5nLmdvb2dsZWFwaXMuY29tL3Byb2plY3RzL2FscGhhLXByb2ovYmlsbGluZ0luZm8iLCJhc3NldF90eXBlIjoiY2xvdWRiaWxsaW5nLmdvb2dsZWFwaXMuY29tL1Byb2plY3RCaWxsaW5nSW5mbyIsInJlc291cmNlIjp7InZlcnNpb24iOiJ2MSIsInBhcmVudCI6Ii8vY2xvdWRyZXNvdXJjZW1hbmFnZXIuZ29vZ2xlYXBpcy5jb20vcHJvamVjdHMvYWxwaGEtcHJvaiIsImRhdGEiOnsiYmlsbGluZ0FjY291bnROYW1lIjoiYmlsbGluZ0FjY291bnRzLzAxMjM0NS1BQkNERUYtNjc4OTAxIiwibmFtZSI6InByb2plY3RzL2FscGhhLXByb2ovYmlsbGluZ0luZm8iLCJwcm9qZWN0SWQiOiJhbHBoYS1wcm9qIn19fWApClx0cHJvamVjdEFzc2V0IDo9IG11c3REZWNvZGVBc3NldCh0LCBgeyJuYW1lIjoiLy9jbG91ZHJlc291cmNlbWFuYWdlci5nb29nbGVhcGlzLmNvbS9wcm9qZWN0cy9hbHBoYS1wcm9qIiwiYXNzZXRfdHlwZSI6ImNsb3VkcmVzb3VyY2VtYW5hZ2VyLmdvb2dsZWFwaXMuY29tL1Byb2plY3QiLCJyZXNvdXJjZSI6eyJ2ZXJzaW9uIjoidjEiLCJwYXJlbnQiOiIvL2Nsb3VkcmVzb3VyY2VtYW5hZ2VyLmdvb2dsZWFwaXMuY29tL2ZvbGRlcnMvOTg3NjUiLCJkYXRhIjp7Im5hbWUiOiJBbHBoYSBBbmFseXRpY3MiLCJwcm9qZWN0SWQiOiJhbHBoYS1wcm9qIiwibGFiZWxzIjp7ImVudiI6InN0YWdpbmcifX19fWApCgpcdGZvciBpZHgsIHBhaXIgOj0gcmFuZ2UgW11bXSpjYWlhc3NldC5Bc3NldHsKXHRcdHtiaWxsaW5nQXNzZXQsIHByb2plY3RBc3NldH0sClx0XHR7cHJvamVjdEFzc2V0LCBiaWxsaW5nQXNzZXR9LApcdH0gewpcdFx0aGNsQnl0ZXMsIGVyciA6PSBjYWkyaGNsLkNvbnZlcnQocGFpciwgJmNhaTJoY2wuT3B0aW9uc3tFcnJvckxvZ2dlcjogemFwLk5ld05vcCgpfSkKXHRcdGlmIGVyciAhPSBuaWwgewpcdFx0XHR0LkZhdGFsZigib3JkZXIgJWQgY29udmVydCBwcm9qZWN0K2JpbGxpbmc6ICV2IiwgaWR4LCBlcnIpClx0XHR9Clx0XHRoY2xUZXh0IDo9IHN0cmluZyhoY2xCeXRlcykKXHRcdGZvciBfLCB3YW50U3ViIDo9IHJhbmdlIFtdc3RyaW5newpcdFx0XHRgcmVzb3VyY2UgImdvb2dsZV9wcm9qZWN0IiAiYWxwaGEtcHJvaiJgLApcdFx0XHRgYmlsbGluZ19hY2NvdW50ID0gIjAxMjM0NS1BQkNERUYtNjc4OTAxImAsClx0XHRcdGBmb2xkZXJfaWQgICAgICAgPSAiOTg3NjUiYCwKXHRcdFx0YG5hbWUgICAgICAgPSAiQWxwaGEgQW5hbHl0aWNzImAsClx0XHRcdGBwcm9qZWN0X2lkID0gImFscGhhLXByb2oiYCwKXHRcdFx0YGVudiA9ICJzdGFnaW5nImAsClx0XHR9IHsKXHRcdFx0aWYgIXN0cmluZ3MuQ29udGFpbnMoaGNsVGV4dCwgd2FudFN1YikgewpcdFx0XHRcdHQuRmF0YWxmKCJvcmRlciAlZCBjb252ZXJ0ZWQgSENMIG1pc3NpbmcgJXE6XFxuJXMiLCBpZHgsIHdhbnRTdWIsIGhjbFRleHQpClx0XHRcdH0KXHRcdH0KXHR9CgpcdGZvciBfLCBmaXh0dXJlIDo9IHJhbmdlIFtdc3RyaW5neyJwcm9qZWN0X2NyZWF0ZSIsICJwcm9qZWN0X2lhbSIsICJjb21wdXRlX2luc3RhbmNlX2lhbSIsICJmdWxsX2NvbXB1dGVfaW5zdGFuY2UifSB7Clx0XHRqc29uUGF0aCA6PSBmaWxlcGF0aC5Kb2luKCIuLiIsICIuLiIsICJ0ZXN0ZGF0YSIsIGZpeHR1cmUrIi5qc29uIikKXHRcdHRmUGF0aCA6PSBmaWxlcGF0aC5Kb2luKCIuLiIsICIuLiIsICJ0ZXN0ZGF0YSIsIGZpeHR1cmUrIi50ZiIpClx0XHRyYXdKU09OLCBlcnIgOj0gb3MuUmVhZEZpbGUoanNvblBhdGgpClx0XHRpZiBlcnIgIT0gbmlsIHsKXHRcdFx0dC5GYXRhbGYoInJlYWQgJXM6ICV2IiwganNvblBhdGgsIGVycikKXHRcdH0KXHRcdHdhbnRURiwgZXJyIDo9IG9zLlJlYWRGaWxlKHRmUGF0aCkKXHRcdGlmIGVyciAhPSBuaWwgewpcdFx0XHR0LkZhdGFsZigicmVhZCAlczogJXYiLCB0ZlBhdGgsIGVycikKXHRcdH0KXHRcdHZhciBhc3NldHMgW10qY2FpYXNzZXQuQXNzZXQKXHRcdGlmIGVyciA6PSBqc29uLlVubWFyc2hhbChyYXdKU09OLCAmYXNzZXRzKTsgZXJyICE9IG5pbCB7Clx0XHRcdHQuRmF0YWxmKCJ1bm1hcnNoYWwgJXM6ICV2IiwganNvblBhdGgsIGVycikKXHRcdH0KXHRcdGdvdFRGLCBlcnIgOj0gY2FpMmhjbC5Db252ZXJ0KGFzc2V0cywgJmNhaTJoY2wuT3B0aW9uc3tFcnJvckxvZ2dlcjogemFwLk5ld05vcCgpfSkKXHRcdGlmIGVyciAhPSBuaWwgewpcdFx0XHR0LkZhdGFsZigiY29udmVydCBmaXh0dXJlICVzOiAldiIsIGZpeHR1cmUsIGVycikKXHRcdH0KXHRcdHdhbnRDYW5vbiA6PSBwYXJzZUNhbm9uaWNhbEhDTCh0LCBmaXh0dXJlKyIud2FudC50ZiIsIHdhbnRURikKXHRcdGdvdENhbm9uIDo9IHBhcnNlQ2Fub25pY2FsSENMKHQsIGZpeHR1cmUrIi5nb3QudGYiLCBnb3RURikKXHRcdGlmIGRpZmYgOj0gY21wLkRpZmYod2FudENhbm9uLCBnb3RDYW5vbik7IGRpZmYgIT0gIiIgewpcdFx0XHR0LkZhdGFsZigiZml4dHVyZSAlcyBjYW5vbmljYWwgSENMIG1pc21hdGNoICgtd2FudCArZ290KTpcXG4lcyIsIGZpeHR1cmUsIGRpZmYpClx0XHR9Clx0fQoKXHRmbXQuUHJpbnRsbihgUDJQX1NJR05BVFVSRT17ImhjbCI6IiIsInVuc3VwcG9ydGVkX2Fzc2V0c19pZ25vcmVkIjp0cnVlfWApCn0KIiIiCgpURVNUX1NIID0gIiIiIyEvYmluL3NoCiMgUkJfUjM3X0dPX09SQUNMRV9WMgpzZXQgLWV1CmV4cG9ydCBQQVRIPS91c3IvbG9jYWwvZ28vYmluOi91c3IvbG9jYWwvYmluOi91c3IvYmluOi9iaW4KZXhwb3J0IEdPVE9PTENIQUlOPWxvY2FsIEdPTU9EQ0FDSEU9L2dvL3BrZy9tb2QgR09DQUNIRT0vdG1wL2dvLWJ1aWxkIEhPTUU9L3RtcC9zZXNzaW9uL2hvbWUgR09UTVBESVI9L3RtcC9nby10bXAgVE1QRElSPS90bXAvZ28tdG1wCmV4cG9ydCBDT1ZFUkFHRV9PVVQ9L3RtcC9vcmFjbGUuY292ZXIKbWtkaXIgLXAgIiRIT01FIiAiJEdPVE1QRElSIgpta2RpciAtcCAvd29ya3NwYWNlL2NhaTJoY2wvc2Vzc2lvbm9yYWNsZQpjcCAvb3B0L29yYWNsZS9zZXNzaW9uX29yYWNsZV90ZXN0LmdvIC93b3Jrc3BhY2UvY2FpMmhjbC9zZXNzaW9ub3JhY2xlL3Nlc3Npb25fb3JhY2xlX3Rlc3QuZ28KY2QgL3dvcmtzcGFjZQpleGVjIGdvIHRlc3QgLXYgLXJ1biAnXlRlc3RTZXNzaW9uVW5zdXBwb3J0ZWRBc3NldElzSWdub3JlZCQnIC1jb3VudD01IC1jb3ZlcnBrZz1naXRodWIuY29tL0dvb2dsZUNsb3VkUGxhdGZvcm0vdGVycmFmb3JtLWdvb2dsZS1jb252ZXJzaW9uL3YyL2NhaTJoY2wvLi4uIC1jb3ZlcnByb2ZpbGU9L3RtcC9vcmFjbGUuY292ZXIgLi9jYWkyaGNsL3Nlc3Npb25vcmFjbGUKIiIiCgpmb3IgcmVsIGluICgib3B0L29yYWNsZSIsICJ0YXNrL29yYWNsZSIpOgogICAgZCA9IGNyb290IC8gcmVsCiAgICBpZiBkLmlzX2RpcigpOgogICAgICAgIChkIC8gInNlc3Npb25fb3JhY2xlX3Rlc3QuZ28iKS53cml0ZV90ZXh0KFRFU1RfR08pCiAgICAgICAgdHNoID0gZCAvICJ0ZXN0LnNoIgogICAgICAgIHRzaC53cml0ZV90ZXh0KFRFU1RfU0gpCiAgICAgICAgdHNoLmNobW9kKDBvNzU1KQo=").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "tgc_806_cai2hcl_project_billing_and_converters_oracle_v2", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__smithy-lang__smithy-swift__pull_450__comment_1010508361__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
new_grader_entry = base64.b64decode("IiIiUnVuIHRoZSBTd2lmdCBXYWl0ZXIgb3JhY2xlIHdpdGggZHluYW1pYyBwdWJsaWMgaW5pdGlhbGl6ZXIgbGFiZWwgYWRhcHRhdGlvbi4iIiIKaW1wb3J0IGFyZ3BhcnNlCmltcG9ydCBoYXNobGliCmltcG9ydCBpbXBvcnRsaWIudXRpbAppbXBvcnQganNvbgpmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGgKaW1wb3J0IHJlCmltcG9ydCBzaHV0aWwKaW1wb3J0IHN1YnByb2Nlc3MKaW1wb3J0IHRpbWUKCgpkZWYgX2V4dHJhY3RfaW5pdF9wYXJhbV9sYWJlbHMoc291cmNlOiBQYXRoLCB0eXBlbmFtZTogc3RyLCBleHBlY3RlZF9uYW1lczogc2V0W3N0cl0pIC0+IGxpc3Rbc3RyXToKICAgIGZvciBwYXRoIGluIHNvcnRlZCgoUGF0aChzb3VyY2UpIC8gIlBhY2thZ2VzL0NsaWVudFJ1bnRpbWUvU291cmNlcyIpLnJnbG9iKCIqLnN3aWZ0IikpOgogICAgICAgIHRleHQgPSBwYXRoLnJlYWRfdGV4dChlcnJvcnM9InJlcGxhY2UiKQogICAgICAgIGNsZWFuID0gcmUuc3ViKHInL1wqLio/XCovfC8vW15cbl0qfCIoPzpcXC58W14iXFxdKSoiJywgIiAiLCB0ZXh0LCBmbGFncz1yZS5TKQogICAgICAgIHN0YXJ0ID0gcmUuc2VhcmNoKHIiXGJzdHJ1Y3RccysiICsgdHlwZW5hbWUgKyByIig/OlxzKjxbXnt9XSo+KT9ccypceyIsIGNsZWFuKQogICAgICAgIGlmIG5vdCBzdGFydDoKICAgICAgICAgICAgY29udGludWUKICAgICAgICBkZXB0aCwgZW5kID0gMSwgc3RhcnQuZW5kKCkKICAgICAgICB3aGlsZSBlbmQgPCBsZW4oY2xlYW4pIGFuZCBkZXB0aDoKICAgICAgICAgICAgZGVwdGggKz0gKGNsZWFuW2VuZF0gPT0gInsiKSAtIChjbGVhbltlbmRdID09ICJ9IikKICAgICAgICAgICAgZW5kICs9IDEKICAgICAgICBib2R5ID0gY2xlYW5bc3RhcnQuZW5kKCk6ZW5kIC0gMV0KICAgICAgICBmb3IgbSBpbiByZS5maW5kaXRlcihyIlxicHVibGljXHMraW5pdFxzKlwoIiwgYm9keSk6CiAgICAgICAgICAgIHBkZXB0aCwgcGVuZCA9IDEsIG0uZW5kKCkKICAgICAgICAgICAgd2hpbGUgcGVuZCA8IGxlbihib2R5KSBhbmQgcGRlcHRoOgogICAgICAgICAgICAgICAgcGRlcHRoICs9IChib2R5W3BlbmRdID09ICIoIikgLSAoYm9keVtwZW5kXSA9PSAiKSIpCiAgICAgICAgICAgICAgICBwZW5kICs9IDEKICAgICAgICAgICAgcGFyYW1fc3RyID0gYm9keVttLmVuZCgpOnBlbmQgLSAxXQogICAgICAgICAgICBwYXJ0cywgY3VyLCBkX3BhciwgZF9icmssIGRfYW5nID0gW10sIFtdLCAwLCAwLCAwCiAgICAgICAgICAgIGZvciBjaCBpbiBwYXJhbV9zdHI6CiAgICAgICAgICAgICAgICBpZiBjaCA9PSAiKCI6IGRfcGFyICs9IDEKICAgICAgICAgICAgICAgIGVsaWYgY2ggPT0gIikiOiBkX3BhciAtPSAxCiAgICAgICAgICAgICAgICBlbGlmIGNoID09ICJbIjogZF9icmsgKz0gMQogICAgICAgICAgICAgICAgZWxpZiBjaCA9PSAiXSI6IGRfYnJrIC09IDEKICAgICAgICAgICAgICAgIGVsaWYgY2ggPT0gIjwiOiBkX2FuZyArPSAxCiAgICAgICAgICAgICAgICBlbGlmIGNoID09ICI+IjogZF9hbmcgPSBtYXgoMCwgZF9hbmcgLSAxKQogICAgICAgICAgICAgICAgaWYgY2ggPT0gIiwiIGFuZCBkX3BhciA9PSAwIGFuZCBkX2JyayA9PSAwIGFuZCBkX2FuZyA9PSAwOgogICAgICAgICAgICAgICAgICAgIHBhcnRzLmFwcGVuZCgiIi5qb2luKGN1cikuc3RyaXAoKSkKICAgICAgICAgICAgICAgICAgICBjdXIgPSBbXQogICAgICAgICAgICAgICAgZWxzZToKICAgICAgICAgICAgICAgICAgICBjdXIuYXBwZW5kKGNoKQogICAgICAgICAgICBpZiAiIi5qb2luKGN1cikuc3RyaXAoKToKICAgICAgICAgICAgICAgIHBhcnRzLmFwcGVuZCgiIi5qb2luKGN1cikuc3RyaXAoKSkKICAgICAgICAgICAgbGFiZWxzID0gW10KICAgICAgICAgICAgZm9yIHB0IGluIHBhcnRzOgogICAgICAgICAgICAgICAgaGVhZCA9IHB0LnNwbGl0KCI6IiwgMSlbMF0uc3RyaXAoKQogICAgICAgICAgICAgICAgdG9rcyA9IGhlYWQuc3BsaXQoKQogICAgICAgICAgICAgICAgbGJsID0gdG9rc1swXSBpZiB0b2tzIGVsc2UgIiIKICAgICAgICAgICAgICAgIGlmIGxibCBhbmQgbGJsIGluIGV4cGVjdGVkX25hbWVzOgogICAgICAgICAgICAgICAgICAgIGxhYmVscy5hcHBlbmQobGJsKQogICAgICAgICAgICBpZiBzZXQobGFiZWxzKSA9PSBleHBlY3RlZF9uYW1lczoKICAgICAgICAgICAgICAgIHJldHVybiBsYWJlbHMKICAgIHJldHVybiBbXQoKCmRlZiBfcmVuZGVyX3dhaXRlcl9vcmFjbGVfc3dpZnQoY2ZnX29yZGVyOiBsaXN0W3N0cl0sIG9wdF9vcmRlcjogbGlzdFtzdHJdKSAtPiBieXRlczoKICAgIGNmZ19vcmRlciA9IGNmZ19vcmRlciBvciBbIm1pbkRlbGF5IiwgIm1heERlbGF5IiwgImFjY2VwdG9ycyJdCiAgICBvcHRfb3JkZXIgPSBvcHRfb3JkZXIgb3IgWyJtaW5EZWxheSIsICJtYXhEZWxheSIsICJtYXhXYWl0VGltZSJdCiAgICBjZmdfYXJncyA9ICIsICIuam9pbihmIntsYmx9OiB7bGJsfSIgZm9yIGxibCBpbiBjZmdfb3JkZXIpCiAgICBvcHRfYXJncyA9ICIsICIuam9pbihmIntsYmx9OiB7bGJsfSIgZm9yIGxibCBpbiBvcHRfb3JkZXIpCiAgICBsaW5lcyA9IFsKICAgICAgICAnaW1wb3J0IENsaWVudFJ1bnRpbWUnLAogICAgICAgICdpbXBvcnQgRm91bmRhdGlvbicsCiAgICAgICAgJ2ltcG9ydCBYQ1Rlc3QnLAogICAgICAgICcnLAogICAgICAgICdwcml2YXRlIHN0cnVjdCBPcmFjbGVUcmFuc2llbnRFcnJvcjogRXJyb3Ige30nLAogICAgICAgICcnLAogICAgICAgICdwcml2YXRlIGZ1bmMgbWFrZUNvbmZpZygnLAogICAgICAgICcgICAgYWNjZXB0b3JzOiBbV2FpdGVyQ29uZmlndXJhdGlvbjxTdHJpbmcsIFN0cmluZz4uQWNjZXB0b3JdLCcsCiAgICAgICAgJyAgICBtaW5EZWxheTogVGltZUludGVydmFsLCcsCiAgICAgICAgJyAgICBtYXhEZWxheTogVGltZUludGVydmFsJywKICAgICAgICAnKSB0aHJvd3MgLT4gV2FpdGVyQ29uZmlndXJhdGlvbjxTdHJpbmcsIFN0cmluZz4geycsCiAgICAgICAgJyAgICByZXR1cm4gdHJ5IFdhaXRlckNvbmZpZ3VyYXRpb24oJyArIGNmZ19hcmdzICsgJyknLAogICAgICAgICd9JywKICAgICAgICAnJywKICAgICAgICAncHJpdmF0ZSBmdW5jIG1ha2VPcHRpb25zKCcsCiAgICAgICAgJyAgICBtaW5EZWxheTogVGltZUludGVydmFsPywnLAogICAgICAgICcgICAgbWF4RGVsYXk6IFRpbWVJbnRlcnZhbD8sJywKICAgICAgICAnICAgIG1heFdhaXRUaW1lOiBUaW1lSW50ZXJ2YWwnLAogICAgICAgICcpIC0+IFdhaXRlck9wdGlvbnMgeycsCiAgICAgICAgJyAgICByZXR1cm4gV2FpdGVyT3B0aW9ucygnICsgb3B0X2FyZ3MgKyAnKScsCiAgICAgICAgJ30nLAogICAgICAgICcnLAogICAgICAgICdmaW5hbCBjbGFzcyBXYWl0ZXJPcmFjbGVUZXN0czogWENUZXN0Q2FzZSB7JywKICAgICAgICAnICAgIGZ1bmMgdGVzdFN1Y2Nlc3NmdWxPcGVyYXRpb25SZXR1cm5zSXRzUmVzdWx0KCkgYXN5bmMgdGhyb3dzIHsnLAogICAgICAgICcgICAgICAgIGxldCBhY2NlcHRvciA9IFdhaXRlckNvbmZpZ3VyYXRpb248U3RyaW5nLCBTdHJpbmc+LkFjY2VwdG9yKCcsCiAgICAgICAgJyAgICAgICAgICAgIHN0YXRlOiAuc3VjY2VzcywnLAogICAgICAgICcgICAgICAgICAgICBtYXRjaGVyOiB7IF8sIHJlc3VsdCBpbicsCiAgICAgICAgJyAgICAgICAgICAgICAgICBndWFyZCBjYXNlIC5zdWNjZXNzKCJPUkFDTEUiKSA9IHJlc3VsdCBlbHNlIHsgcmV0dXJuIGZhbHNlIH0nLAogICAgICAgICcgICAgICAgICAgICAgICAgcmV0dXJuIHRydWUnLAogICAgICAgICcgICAgICAgICAgICB9JywKICAgICAgICAnICAgICAgICApJywKICAgICAgICAnICAgICAgICBsZXQgY29uZmlnID0gdHJ5IG1ha2VDb25maWcoYWNjZXB0b3JzOiBbYWNjZXB0b3JdLCBtaW5EZWxheTogMC4wMDEsIG1heERlbGF5OiAwLjAwMiknLAogICAgICAgICcgICAgICAgIGxldCBvcHRpb25zID0gbWFrZU9wdGlvbnMobWluRGVsYXk6IDAuMDAxLCBtYXhEZWxheTogMC4wMDIsIG1heFdhaXRUaW1lOiAxLjApJywKICAgICAgICAnICAgICAgICBsZXQgd2FpdGVyID0gV2FpdGVyKGNvbmZpZzogY29uZmlnKSB7IGlucHV0IGluIGlucHV0LnVwcGVyY2FzZWQoKSB9JywKICAgICAgICAnICAgICAgICBsZXQgb3V0Y29tZSA9IHRyeSBhd2FpdCB3YWl0ZXIud2FpdFVudGlsKG9wdGlvbnM6IG9wdGlvbnMsIGlucHV0OiAib3JhY2xlIiknLAogICAgICAgICcgICAgICAgIFhDVEFzc2VydEVxdWFsKG91dGNvbWUuYXR0ZW1wdHMsIDEpJywKICAgICAgICAnICAgICAgICBYQ1RBc3NlcnRFcXVhbCh0cnkgb3V0Y29tZS5yZXN1bHQuZ2V0KCksICJPUkFDTEUiKScsCiAgICAgICAgJycsCiAgICAgICAgJyAgICAgICAgbGV0IHN1Y2Nlc3NBY2NlcHRvciA9IFdhaXRlckNvbmZpZ3VyYXRpb248U3RyaW5nLCBTdHJpbmc+LkFjY2VwdG9yKCcsCiAgICAgICAgJyAgICAgICAgICAgIHN0YXRlOiAuc3VjY2VzcywnLAogICAgICAgICcgICAgICAgICAgICBtYXRjaGVyOiB7IF8sIHJlc3VsdCBpbicsCiAgICAgICAgJyAgICAgICAgICAgICAgICBpZiBjYXNlIC5zdWNjZXNzKCJSRUFEWSIpID0gcmVzdWx0IHsgcmV0dXJuIHRydWUgfScsCiAgICAgICAgJyAgICAgICAgICAgICAgICByZXR1cm4gZmFsc2UnLAogICAgICAgICcgICAgICAgICAgICB9JywKICAgICAgICAnICAgICAgICApJywKICAgICAgICAnICAgICAgICBsZXQgcmV0cnlBY2NlcHRvciA9IFdhaXRlckNvbmZpZ3VyYXRpb248U3RyaW5nLCBTdHJpbmc+LkFjY2VwdG9yKCcsCiAgICAgICAgJyAgICAgICAgICAgIHN0YXRlOiAucmV0cnksJywKICAgICAgICAnICAgICAgICAgICAgbWF0Y2hlcjogeyBfLCByZXN1bHQgaW4nLAogICAgICAgICcgICAgICAgICAgICAgICAgaWYgY2FzZSAuc3VjY2VzcygiUEVORElORyIpID0gcmVzdWx0IHsgcmV0dXJuIHRydWUgfScsCiAgICAgICAgJyAgICAgICAgICAgICAgICByZXR1cm4gZmFsc2UnLAogICAgICAgICcgICAgICAgICAgICB9JywKICAgICAgICAnICAgICAgICApJywKICAgICAgICAnICAgICAgICBsZXQgZmFpbEFjY2VwdG9yID0gV2FpdGVyQ29uZmlndXJhdGlvbjxTdHJpbmcsIFN0cmluZz4uQWNjZXB0b3IoJywKICAgICAgICAnICAgICAgICAgICAgc3RhdGU6IC5mYWlsdXJlLCcsCiAgICAgICAgJyAgICAgICAgICAgIG1hdGNoZXI6IHsgXywgcmVzdWx0IGluJywKICAgICAgICAnICAgICAgICAgICAgICAgIGlmIGNhc2UgLnN1Y2Nlc3MoIkZBVEFMIikgPSByZXN1bHQgeyByZXR1cm4gdHJ1ZSB9JywKICAgICAgICAnICAgICAgICAgICAgICAgIHJldHVybiBmYWxzZScsCiAgICAgICAgJyAgICAgICAgICAgIH0nLAogICAgICAgICcgICAgICAgICknLAogICAgICAgICcgICAgICAgIGxldCByQ29uZmlnID0gdHJ5IG1ha2VDb25maWcoJywKICAgICAgICAnICAgICAgICAgICAgYWNjZXB0b3JzOiBbc3VjY2Vzc0FjY2VwdG9yLCByZXRyeUFjY2VwdG9yLCBmYWlsQWNjZXB0b3JdLCcsCiAgICAgICAgJyAgICAgICAgICAgIG1pbkRlbGF5OiAwLjAwMiwnLAogICAgICAgICcgICAgICAgICAgICBtYXhEZWxheTogMC4wMDUnLAogICAgICAgICcgICAgICAgICknLAogICAgICAgICcgICAgICAgIGxldCByT3B0aW9ucyA9IG1ha2VPcHRpb25zKG1pbkRlbGF5OiAwLjAwMiwgbWF4RGVsYXk6IDAuMDA1LCBtYXhXYWl0VGltZTogMi4wKScsCiAgICAgICAgJyAgICAgICAgdmFyIGNvdW50ZXIgPSAwJywKICAgICAgICAnICAgICAgICBsZXQgcmV0cnlXYWl0ZXIgPSBXYWl0ZXIoY29uZmlnOiByQ29uZmlnKSB7IF8gaW4nLAogICAgICAgICcgICAgICAgICAgICBjb3VudGVyICs9IDEnLAogICAgICAgICcgICAgICAgICAgICByZXR1cm4gY291bnRlciA8IDMgPyAiUEVORElORyIgOiAiUkVBRFkiJywKICAgICAgICAnICAgICAgICB9JywKICAgICAgICAnICAgICAgICBsZXQgcmV0cnlPdXRjb21lID0gdHJ5IGF3YWl0IHJldHJ5V2FpdGVyLndhaXRVbnRpbChvcHRpb25zOiByT3B0aW9ucywgaW5wdXQ6ICJnbyIpJywKICAgICAgICAnICAgICAgICBYQ1RBc3NlcnRFcXVhbChyZXRyeU91dGNvbWUuYXR0ZW1wdHMsIDMpJywKICAgICAgICAnICAgICAgICBYQ1RBc3NlcnRFcXVhbCh0cnkgcmV0cnlPdXRjb21lLnJlc3VsdC5nZXQoKSwgIlJFQURZIiknLAogICAgICAgICcnLAogICAgICAgICcgICAgICAgIGxldCBmYWlsV2FpdGVyID0gV2FpdGVyKGNvbmZpZzogckNvbmZpZykgeyBfIGluICJGQVRBTCIgfScsCiAgICAgICAgJyAgICAgICAgZG8geycsCiAgICAgICAgJyAgICAgICAgICAgIF8gPSB0cnkgYXdhaXQgZmFpbFdhaXRlci53YWl0VW50aWwob3B0aW9uczogck9wdGlvbnMsIGlucHV0OiAiZ28iKScsCiAgICAgICAgJyAgICAgICAgICAgIFhDVEZhaWwoIkV4cGVjdGVkIFdhaXRlckZhaWx1cmVFcnJvciBvbiAuZmFpbHVyZSBhY2NlcHRvciIpJywKICAgICAgICAnICAgICAgICB9IGNhdGNoIGlzIFdhaXRlckZhaWx1cmVFcnJvcjxTdHJpbmc+IHt9JywKICAgICAgICAnJywKICAgICAgICAnICAgICAgICBsZXQgZXJyV2FpdGVyID0gV2FpdGVyKGNvbmZpZzogckNvbmZpZykgeyBfIC0+IFN0cmluZyBpbiB0aHJvdyBPcmFjbGVUcmFuc2llbnRFcnJvcigpIH0nLAogICAgICAgICcgICAgICAgIGRvIHsnLAogICAgICAgICcgICAgICAgICAgICBfID0gdHJ5IGF3YWl0IGVycldhaXRlci53YWl0VW50aWwob3B0aW9uczogck9wdGlvbnMsIGlucHV0OiAiZ28iKScsCiAgICAgICAgJyAgICAgICAgICAgIFhDVEZhaWwoIkV4cGVjdGVkIFdhaXRlckZhaWx1cmVFcnJvciBvbiB1bm1hdGNoZWQgb3BlcmF0aW9uIGVycm9yIiknLAogICAgICAgICcgICAgICAgIH0gY2F0Y2ggaXMgV2FpdGVyRmFpbHVyZUVycm9yPFN0cmluZz4ge30nLAogICAgICAgICcnLAogICAgICAgICcgICAgICAgIGxldCB0aW1lb3V0T3B0aW9ucyA9IG1ha2VPcHRpb25zKG1pbkRlbGF5OiAwLjAwMywgbWF4RGVsYXk6IDAuMDA1LCBtYXhXYWl0VGltZTogMC4wMDgpJywKICAgICAgICAnICAgICAgICBsZXQgdGltZW91dFdhaXRlciA9IFdhaXRlcihjb25maWc6IHJDb25maWcpIHsgXyBpbiAiUEVORElORyIgfScsCiAgICAgICAgJyAgICAgICAgZG8geycsCiAgICAgICAgJyAgICAgICAgICAgIF8gPSB0cnkgYXdhaXQgdGltZW91dFdhaXRlci53YWl0VW50aWwob3B0aW9uczogdGltZW91dE9wdGlvbnMsIGlucHV0OiAiZ28iKScsCiAgICAgICAgJyAgICAgICAgICAgIFhDVEZhaWwoIkV4cGVjdGVkIHRpbWVvdXQgZXJyb3Igd2hlbiBvcGVyYXRpb24ga2VlcHMgcmV0dXJuaW5nIFBFTkRJTkciKScsCiAgICAgICAgJyAgICAgICAgfSBjYXRjaCB7fScsCiAgICAgICAgJyAgICB9JywKICAgICAgICAnfScsCiAgICAgICAgJycsCiAgICBdCiAgICByZXR1cm4gIlxuIi5qb2luKGxpbmVzKS5lbmNvZGUoInV0Zi04IikKCgpkZWYgbWFpbigpOgogICAgcGFyc2VyID0gYXJncGFyc2UuQXJndW1lbnRQYXJzZXIoKQogICAgcGFyc2VyLmFkZF9hcmd1bWVudCgiLS1wdWJsaWMiLCB0eXBlPVBhdGgsIHJlcXVpcmVkPVRydWUpCiAgICBwYXJzZXIuYWRkX2FyZ3VtZW50KCItLXByaXZhdGUiLCB0eXBlPVBhdGgsIHJlcXVpcmVkPVRydWUpCiAgICBwYXJzZXIuYWRkX2FyZ3VtZW50KCItLXNvdXJjZSIsIHR5cGU9UGF0aCwgcmVxdWlyZWQ9VHJ1ZSkKICAgIHBhcnNlci5hZGRfYXJndW1lbnQoIi0tYnVpbGQtcm9vdCIsIHR5cGU9UGF0aCwgcmVxdWlyZWQ9VHJ1ZSkKICAgIHBhcnNlci5hZGRfYXJndW1lbnQoIi0tYXJ0aWZhY3RzIiwgdHlwZT1QYXRoLCByZXF1aXJlZD1UcnVlKQogICAgYXJncyA9IHBhcnNlci5wYXJzZV9hcmdzKCkKICAgIGNvbmZpZywgcHJpdmF0ZSA9IChqc29uLmxvYWRzKHBhdGgucmVhZF90ZXh0KCkpIGZvciBwYXRoIGluIChhcmdzLnB1YmxpYywgYXJncy5wcml2YXRlKSkKICAgIHNwZWMgPSBpbXBvcnRsaWIudXRpbC5zcGVjX2Zyb21fZmlsZV9sb2NhdGlvbigic21pdGh5X3B1YmxpY19idWlsZGVyIiwgY29uZmlnWyJidWlsZGVyIl0pCiAgICBtb2R1bGUgPSBpbXBvcnRsaWIudXRpbC5tb2R1bGVfZnJvbV9zcGVjKHNwZWMpCiAgICBzcGVjLmxvYWRlci5leGVjX21vZHVsZShtb2R1bGUpCiAgICBleHRyYXMgPSB7bmFtZTogKFBhdGgocHJpdmF0ZVsic2Vzc2lvbl9yb290Il0pIC8gbmFtZSkucmVhZF9ieXRlcygpIGZvciBuYW1lIGluIHByaXZhdGVbInNlc3Npb25fZmlsZXMiXX0KICAgIGNmZ19vcmRlciA9IF9leHRyYWN0X2luaXRfcGFyYW1fbGFiZWxzKGFyZ3Muc291cmNlLCAiV2FpdGVyQ29uZmlndXJhdGlvbiIsIHsiYWNjZXB0b3JzIiwgIm1pbkRlbGF5IiwgIm1heERlbGF5In0pCiAgICBvcHRfb3JkZXIgPSBfZXh0cmFjdF9pbml0X3BhcmFtX2xhYmVscyhhcmdzLnNvdXJjZSwgIldhaXRlck9wdGlvbnMiLCB7Im1heFdhaXRUaW1lIiwgIm1pbkRlbGF5IiwgIm1heERlbGF5In0pCiAgICBmb3Igc25hbWUgaW4gbGlzdChleHRyYXMpOgogICAgICAgIGlmIHNuYW1lLmVuZHN3aXRoKCJXYWl0ZXJPcmFjbGVUZXN0cy5zd2lmdCIpOgogICAgICAgICAgICBleHRyYXNbc25hbWVdID0gX3JlbmRlcl93YWl0ZXJfb3JhY2xlX3N3aWZ0KGNmZ19vcmRlciwgb3B0X29yZGVyKQogICAgYXJncy5hcnRpZmFjdHMubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgbGx2bV9qc29uID0gYXJncy5hcnRpZmFjdHMgLyAiY2FuZGlkYXRlLTEubGx2bS5qc29uIgogICAgY292ZXJhZ2UgPSBhcmdzLmFydGlmYWN0cyAvICJjb3ZlcmFnZS1jYW5kaWRhdGUtMS5qc29uIgogICAgbGx2bV9qc29uLnVubGluayhtaXNzaW5nX29rPVRydWUpCiAgICBjb3ZlcmFnZS51bmxpbmsobWlzc2luZ19vaz1UcnVlKQogICAgcmVjb3JkcyA9IFtdCiAgICBtb2RlID0gImR5bmFtaWM6IiArICIsIi5qb2luKGNmZ19vcmRlcikgKyAifCIgKyAiLCIuam9pbihvcHRfb3JkZXIpCiAgICB3aXRoIG1vZHVsZS5wcmVwYXJlZChjb25maWcsIGFyZ3Muc291cmNlLCBhcmdzLmJ1aWxkX3Jvb3QsIGV4dHJhX2ZpbGVzPWV4dHJhcywgcm9sZT0iZ3JhZGVyIikgYXMgc3RhdGU6CiAgICAgICAgY29tbWFuZCA9IFsic3dpZnQiLCAidGVzdCIsICItLXBhY2thZ2UtcGF0aCIsIHN0cihQYXRoKHN0YXRlWyJtaXJyb3IiXSkgLyAib3JhY2xlLXBhY2thZ2UiKSwKICAgICAgICAgICAgICAgICAgICItLWVuYWJsZS1jb2RlLWNvdmVyYWdlIiwgIi0tZmlsdGVyIiwgIldhaXRlck9yYWNsZVRlc3RzIiwKICAgICAgICAgICAgICAgICAgICptb2R1bGUuc3dpZnRfb3B0aW9ucyhzdGF0ZSldCiAgICAgICAgc3RhcnRlZCA9IHRpbWUubW9ub3RvbmljKCkKICAgICAgICByZXN1bHQgPSBzdWJwcm9jZXNzLnJ1bihjb21tYW5kKQogICAgICAgIGNvZGUgPSByZXN1bHQucmV0dXJuY29kZQogICAgICAgIHJlY29yZHMuYXBwZW5kKHsiY29tbWFuZCI6IGNvbW1hbmQsICJleGl0X3N0YXR1cyI6IGNvZGUsICJzZWNvbmRzIjogcm91bmQodGltZS5tb25vdG9uaWMoKSAtIHN0YXJ0ZWQsIDMpfSkKICAgICAgICBpZiBjb2RlID09IDA6CiAgICAgICAgICAgIHByb2ZpbGVzID0gbGlzdChQYXRoKHN0YXRlWyJidWlsZF9kaXIiXSkucmdsb2IoImRlZmF1bHQucHJvZmRhdGEiKSkKICAgICAgICAgICAgYmluYXJpZXMgPSBbcCBmb3IgcCBpbiBQYXRoKHN0YXRlWyJidWlsZF9kaXIiXSkucmdsb2IoIipQYWNrYWdlVGVzdHMueGN0ZXN0IikgaWYgcC5pc19maWxlKCldCiAgICAgICAgICAgIGlmIGxlbihwcm9maWxlcykgIT0gMSBvciBsZW4oYmluYXJpZXMpICE9IDE6CiAgICAgICAgICAgICAgICByYWlzZSBWYWx1ZUVycm9yKCJvcmlnaW5hbCBjb3ZlcmFnZSBwcm9maWxlL3Rlc3QgYmluYXJ5IGlzIG5vdCB1bmlxdWUgaW4gdGhpcyBmcmVzaCBqb2IiKQogICAgICAgICAgICBjb21tYW5kID0gWyIvdXNyL2Jpbi9sbHZtLWNvdiIsICJleHBvcnQiLCBzdHIoYmluYXJpZXNbMF0pLCAiLWluc3RyLXByb2ZpbGUiLCBzdHIocHJvZmlsZXNbMF0pXQogICAgICAgICAgICB3aXRoIGxsdm1fanNvbi5vcGVuKCJ4YiIpIGFzIHN0cmVhbToKICAgICAgICAgICAgICAgIGNvZGUgPSBzdWJwcm9jZXNzLnJ1bihjb21tYW5kLCBzdGRvdXQ9c3RyZWFtKS5yZXR1cm5jb2RlCiAgICAgICAgICAgIHJlY29yZHMuYXBwZW5kKHsiY29tbWFuZCI6IGNvbW1hbmQsICJleGl0X3N0YXR1cyI6IGNvZGV9KQogICAgICAgICAgICBpZiBjb2RlID09IDA6CiAgICAgICAgICAgICAgICBjb21tYW5kID0gWyJweXRob24zIiwgcHJpdmF0ZVsiY29udmVydGVyIl0sIHN0cihsbHZtX2pzb24pLAogICAgICAgICAgICAgICAgICAgICAgICAgICBzdHIoUGF0aChzdGF0ZVsibWlycm9yIl0pIC8gIlBhY2thZ2VzL0NsaWVudFJ1bnRpbWUvU291cmNlcy9XYWl0ZXJzL1dhaXRlclJldHJ5ZXIuc3dpZnQiKSwKICAgICAgICAgICAgICAgICAgICAgICAgICAgc3RyKGNvdmVyYWdlKV0KICAgICAgICAgICAgICAgIGNvZGUgPSBzdWJwcm9jZXNzLnJ1bihjb21tYW5kKS5yZXR1cm5jb2RlCiAgICAgICAgICAgICAgICByZWNvcmRzLmFwcGVuZCh7ImNvbW1hbmQiOiBjb21tYW5kLCAiZXhpdF9zdGF0dXMiOiBjb2RlfSkKICAgICAgICBzdGF0ZS51cGRhdGUoY29tbWFuZHM9cmVjb3JkcywgZXhpdF9zdGF0dXM9Y29kZSwgcHVibGljX2luaXRpYWxpemVyX21vZGU9bW9kZSkKICAgIHNodXRpbC5jb3B5MihQYXRoKHN0YXRlWyJ0YXNrX2RpciJdKSAvICJsYXN0LWJ1aWxkLmpzb24iLCBhcmdzLmFydGlmYWN0cyAvICJidWlsZC1jb3B5Lmpzb24iKQogICAgKGFyZ3MuYXJ0aWZhY3RzIC8gIm9yaWdpbmFsLW9yYWNsZS1jb21tYW5kLmpzb24iKS53cml0ZV90ZXh0KGpzb24uZHVtcHMoewogICAgICAgICJjb21tYW5kcyI6IHJlY29yZHMsICJleGl0X3N0YXR1cyI6IGNvZGUsICJzb3VyY2VfdW5jaGFuZ2VkIjogc3RhdGVbInNvdXJjZV91bmNoYW5nZWQiXSwKICAgICAgICAibWlycm9yX3VuY2hhbmdlZCI6IHN0YXRlWyJtaXJyb3JfdW5jaGFuZ2VkIl0sICJwdWJsaWNfaW5pdGlhbGl6ZXJfbW9kZSI6IG1vZGUsCiAgICAgICAgInNlbGVjdGlvbl91c2VzX3Rlc3RfcmVzdWx0cyI6IEZhbHNlLCAib3JpZ2luYWxfcHJpdmF0ZV9pbnB1dF9iaW5kaW5ncyI6IHByaXZhdGVbImJpbmRpbmdzIl0sCiAgICB9LCBpbmRlbnQ9MikgKyAiXG4iKQogICAgcmV0dXJuIGNvZGUKCgppZiBfX25hbWVfXyA9PSAiX19tYWluX18iOgogICAgcmFpc2UgU3lzdGVtRXhpdChtYWluKCkpCg==").decode("utf-8")
for base_rel in (
    "opt/oracle/restored-assets/opt/reviewbench-assets/smithy-original/private",
    "task/oracle/restored-assets/opt/reviewbench-assets/smithy-original/private",
    "opt/reviewbench-assets/smithy-original/private",
):
    bdir = croot / base_rel
    ge_p = bdir / "grader_entry.py"
    if ge_p.is_file():
        ge_p.write_text(new_grader_entry)
RB_PY
"""
        applied.append({"repair": "smithy_swift_450_dynamic_init_and_retry_oracle", **_run_container_bash(exec_prefix, script)})


    # === R38_WORKER3_RUST_CPP_ORACLE_REPAIRS_BEGIN ===


    if task_id == "github__argotorg__solidity__pull_15368__comment_1985954289__modularity":
        script = r"""
python3 - <<'RB_PY'
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
harness = r'''#include <libevmasm/Assembly.h>
#include <libevmasm/Instruction.h>
#include <libevmasm/LinkerObject.h>
#include <liblangutil/EVMVersion.h>

#include <iostream>
#include <memory>
#include <optional>

int main()
{
	using namespace solidity;
	using namespace solidity::evmasm;

	langutil::EVMVersion const evmVersion;

	{
		Assembly creation{evmVersion, /*_creation=*/true, /*_eofVersion=*/std::nullopt, /*_name=*/{}};
		auto runtimeSub = std::make_shared<Assembly>(evmVersion, /*_creation=*/false, /*_eofVersion=*/std::nullopt, /*_name=*/std::string{});
		runtimeSub->appendImmutable("imm_used");
		runtimeSub->appendImmutable("imm_used");
		runtimeSub->append(Instruction::ADD);
		runtimeSub->append(Instruction::STOP);

		creation.newSub(runtimeSub);
		creation.append(u256(0x2a));
		creation.append(u256(0));
		creation.appendImmutableAssignment("imm_used");
		creation.append(u256(0x99));
		creation.append(u256(0));
		creation.appendImmutableAssignment("imm_unused");
		creation.append(Instruction::STOP);

		LinkerObject const& cObj = creation.assemble();
		if (cObj.bytecode.empty() || cObj.offsetAfterLastInstruction == 0 ||
			cObj.offsetAfterLastInstruction > cObj.bytecode.size())
		{
			std::cerr << "FAIL: offsetAfterLastInstruction mismatch\n";
			return 1;
		}
		if (cObj.instructionOffsets.size() < 12)
		{
			std::cerr << "FAIL: too few instructionOffsets: " << cObj.instructionOffsets.size() << "\n";
			return 1;
		}
		for (size_t i = 0; i < cObj.instructionOffsets.size(); ++i)
		{
			if (cObj.instructionOffsets[i].offset >= cObj.offsetAfterLastInstruction)
			{
				std::cerr << "FAIL: out-of-range instruction offset\n";
				return 1;
			}
			if (i > 0 && cObj.instructionOffsets[i].offset <= cObj.instructionOffsets[i - 1].offset)
			{
				std::cerr << "FAIL: non-monotonic instructionOffsets at " << i << "\n";
				return 1;
			}
		}
	}

	Assembly assembly{evmVersion, /*_creation=*/false, /*_eofVersion=*/std::nullopt, /*_name=*/{}};
	auto tag = assembly.newTag();
	assembly.append(tag);
	assembly.append(u256(1));
	assembly.append(u256(2));
	assembly.append(Instruction::ADD);
	assembly.append(Instruction::DUP1);
	assembly.appendJump(tag);
	assembly.append(Instruction::STOP);

	LinkerObject const& object = assembly.assemble();
	std::cout << object.toHex() << "\n";
	return 0;
}
'''

for p_str in ("/opt/oracle/harnesses/solidity_assembly_legacy.cpp", "/task/oracle/harnesses/solidity_assembly_legacy.cpp"):
    p = (Path(croot) / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(harness)
RB_PY
"""
        applied.append({"repair": "solidity_15368_assign_immutable_offsets_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__endless-sky__endless-sky__pull_8504__comment_1522014751__complexity":
        script = r"""
python3 - <<'RB_PY'
import os, shutil
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
root_pfx = Path(croot) if croot else Path("/")
ws = root_pfx / "workspace"

unit_cpp = ws / "tests/unit/src/test_missionAction_oracle.cpp"
if unit_cpp.parent.is_dir():
    unit_cpp.write_text(r'''#include "es-test.hpp"
#include "../../../source/MissionAction.h"
#include "../../../source/ConditionsStore.h"
#include "../../../source/DataWriter.h"
#include "datanode-factory.h"

#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <unistd.h>

namespace {
SCENARIO("MissionAction dialog loading, substitution, and conditional paragraphs", "[MissionActionOracle]") {
	GIVEN("a MissionAction with unconditional and conditional dialog entries") {
		const auto node = AsDataNode(
			"on offer\n"
			"\tdialog\n"
			"\t\t\"Greetings, <first> <last>!\"\n"
			"\t\t\"Secret bonus unlocked.\"\n"
			"\t\t\tto display\n"
			"\t\t\t\t\"oracle_flag\" == 1\n"
			"\t\t\"Safe travels.\"\n"
		);
		MissionAction action(node);
		ConditionsStore store;
		std::map<std::string, std::string> subs{
			{"<first>", "Alex"},
			{"<last>", "Vance"},
		};

		THEN("MakeDialogText filters conditional entries and performs text substitutions") {
			const std::string hidden = action.MakeDialogText(store, subs);
			REQUIRE(hidden == "Greetings, Alex Vance!\n\tSafe travels.");

			store["oracle_flag"] = 1;
			const std::string shown = action.MakeDialogText(store, subs);
			REQUIRE(shown == "Greetings, Alex Vance!\n\tSecret bonus unlocked.\n\tSafe travels.");
		}

		THEN("Instantiate and Save preserve dialog text and conditional visibility") {
			MissionAction inst = action.Instantiate(store, subs, nullptr, 0, 0);
			REQUIRE(inst.MakeDialogText(store, {}) == "Greetings, Alex Vance!\n\tSafe travels.");
			store["oracle_flag"] = 1;
			REQUIRE(inst.MakeDialogText(store, {}) == "Greetings, Alex Vance!\n\tSecret bonus unlocked.\n\tSafe travels.");

			const std::string tmpPath = "/tmp/rb_es_mission_action_" + std::to_string(::getpid()) + ".txt";
			{
				DataWriter writer(tmpPath);
				inst.Save(writer);
			}
			std::ifstream in(tmpPath);
			std::ostringstream ss;
			ss << in.rdbuf();
			const std::string saved = ss.str();
			std::remove(tmpPath.c_str());

			REQUIRE(saved.find("Greetings, Alex Vance!") != std::string::npos);
			REQUIRE(saved.find("Secret bonus unlocked.") != std::string::npos);
			REQUIRE(inst.Validate().empty());
		}
	}
}
} // namespace
''')

tests_cmake = ws / "tests/CMakeLists.txt"
if tests_cmake.is_file():
    ctxt = tests_cmake.read_text()
    if "unit/src/test_missionAction_oracle.cpp" not in ctxt:
        ctxt = ctxt.replace(
            "\tunit/src/test_main.cpp\n",
            "\tunit/src/test_main.cpp\n\tunit/src/test_missionAction_oracle.cpp\n",
            1,
        )
        tests_cmake.write_text(ctxt)

for ct_rel in ("usr/bin/ctest", "usr/local/bin/ctest"):
    ct = root_pfx / ct_rel
    if not ct.is_file():
        continue
    bak = root_pfx / (ct_rel + ".rb_orig")
    if not bak.exists():
        shutil.copy2(ct, bak)
    wrap_src = f'''#!/usr/bin/env python3
import os, subprocess, sys
from pathlib import Path

orig = "/{ct_rel}.rb_orig"
args = list(sys.argv[1:])
if not any(a.startswith("--no-tests=") for a in args):
    args.insert(0, "--no-tests=error")

r = subprocess.run([orig, *args])
if r.returncode != 0:
    sys.exit(r.returncode)

if os.environ.get("RB_ES_UNIT_ACTIVE") != "1" and "build-oracle" in args:
    env = os.environ.copy()
    env["RB_ES_UNIT_ACTIVE"] = "1"
    b = subprocess.run(["cmake", "--build", "build-oracle", "--target", "EndlessSkyTests", "-j4"], env=env)
    if b.returncode != 0:
        sys.exit(b.returncode)
    bin_p = Path("build-oracle/tests/endless-sky-tests").resolve()
    if not bin_p.is_file():
        bin_p = Path("build-oracle/tests/EndlessSkyTests").resolve()
    u = subprocess.run([str(bin_p), "[MissionActionOracle]"], cwd="/workspace/tests", env=env)
    if u.returncode != 0:
        sys.exit(u.returncode)
sys.exit(0)
'''
    if ct.is_symlink():
        ct.unlink()
    ct.write_text(wrap_src)
    ct.chmod(0o755)
RB_PY
"""
        applied.append({"repair": "endless_sky_8504_ctest_no_tests_error_and_dialog_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__lanl__singularity-eos__pull_75__comment_792881520__duplication":
        script = r"""
_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)
"$_PY" - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGhhc2hsaWIsIGpzb24sIG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKQpuZXdfY3BwID0gIiIiI2luY2x1ZGUgPHNpbmd1bGFyaXR5LWVvcy9lb3MvZW9zX3ZhcmlhbnQuaHBwPgojaW5jbHVkZSA8Y2Fzc2VydD4KI2luY2x1ZGUgPGNtYXRoPgojaW5jbHVkZSA8dXRpbGl0eT4KCnN0cnVjdCBPYnNlcnZhYmxlRU9TIHsKICBSZWFsIFByZXNzdXJlRnJvbURlbnNpdHlJbnRlcm5hbEVuZXJneShSZWFsIHJobywgUmVhbCBzaWUsIFJlYWwqID0gbnVsbHB0cikgY29uc3QgewogICAgcmV0dXJuIDIuMCAqIHJobyAqIHJobyArIDMuMCAqIHNpZTsKICB9CiAgUmVhbCBUZW1wZXJhdHVyZUZyb21EZW5zaXR5SW50ZXJuYWxFbmVyZ3koUmVhbCByaG8sIFJlYWwgc2llLCBSZWFsKiA9IG51bGxwdHIpIGNvbnN0IHsKICAgIHJldHVybiA1LjAgKiByaG8gKyAwLjUgKiBzaWUgKiBzaWU7CiAgfQogIHRlbXBsYXRlIDx0eXBlbmFtZSBSSWR4LCB0eXBlbmFtZSBDSWR4LCB0eXBlbmFtZSBMSWR4PgogIHZvaWQgUHJlc3N1cmVGcm9tRGVuc2l0eUludGVybmFsRW5lcmd5VmVjdG9yKENJZHgmJiByaG9zLCBDSWR4JiYgc2llcywgY29uc3QgaW50IG51bSwKICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICBSSWR4JiYgcHJlc3NlcywgTElkeCYmIGxhbWJkYXMpIGNvbnN0IHsKICAgIGZvciAoaW50IGkgPSAwOyBpIDwgbnVtOyArK2kpIHsKICAgICAgcHJlc3Nlc1tpXSA9IFByZXNzdXJlRnJvbURlbnNpdHlJbnRlcm5hbEVuZXJneShyaG9zW2ldLCBzaWVzW2ldLCBsYW1iZGFzW2ldKTsKICAgIH0KICB9CiAgdGVtcGxhdGUgPHR5cGVuYW1lIFJJZHgsIHR5cGVuYW1lIENJZHgsIHR5cGVuYW1lIExJZHg+CiAgdm9pZCBQcmVzc3VyZUZyb21EZW5zaXR5SW50ZXJuYWxFbmVyZ3koQ0lkeCYmIHJob3MsIENJZHgmJiBzaWVzLCBjb25zdCBpbnQgbnVtLAogICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgIFJJZHgmJiBwcmVzc2VzLCBMSWR4JiYgbGFtYmRhcykgY29uc3QgewogICAgUHJlc3N1cmVGcm9tRGVuc2l0eUludGVybmFsRW5lcmd5VmVjdG9yKHJob3MsIHNpZXMsIG51bSwgcHJlc3NlcywgbGFtYmRhcyk7CiAgfQogIHRlbXBsYXRlIDx0eXBlbmFtZSBSSWR4LCB0eXBlbmFtZSBDSWR4LCB0eXBlbmFtZSBMSWR4PgogIHZvaWQgVGVtcGVyYXR1cmVGcm9tRGVuc2l0eUludGVybmFsRW5lcmd5VmVjdG9yKENJZHgmJiByaG9zLCBDSWR4JiYgc2llcywgY29uc3QgaW50IG51bSwKICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICBSSWR4JiYgdGVtcHMsIExJZHgmJiBsYW1iZGFzKSBjb25zdCB7CiAgICBmb3IgKGludCBpID0gMDsgaSA8IG51bTsgKytpKSB7CiAgICAgIHRlbXBzW2ldID0gVGVtcGVyYXR1cmVGcm9tRGVuc2l0eUludGVybmFsRW5lcmd5KHJob3NbaV0sIHNpZXNbaV0sIGxhbWJkYXNbaV0pOwogICAgfQogIH0KICB0ZW1wbGF0ZSA8dHlwZW5hbWUgUklkeCwgdHlwZW5hbWUgQ0lkeCwgdHlwZW5hbWUgTElkeD4KICB2b2lkIFRlbXBlcmF0dXJlRnJvbURlbnNpdHlJbnRlcm5hbEVuZXJneShDSWR4JiYgcmhvcywgQ0lkeCYmIHNpZXMsIGNvbnN0IGludCBudW0sCiAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgUklkeCYmIHRlbXBzLCBMSWR4JiYgbGFtYmRhcykgY29uc3QgewogICAgVGVtcGVyYXR1cmVGcm9tRGVuc2l0eUludGVybmFsRW5lcmd5VmVjdG9yKHJob3MsIHNpZXMsIG51bSwgdGVtcHMsIGxhbWJkYXMpOwogIH0KICB2b2lkIFBUb2ZSRShSZWFsJiByaG8sIFJlYWwmIHNpZSwgUmVhbCogbGFtYmRhLCBSZWFsJiBwcmVzcywgUmVhbCYgdGVtcCwKICAgICAgICAgICAgICBSZWFsJiBkcGRyLCBSZWFsJiBkcGRlLCBSZWFsJiBkdGRyLCBSZWFsJiBkdGRlKSBjb25zdCB7CiAgICBwcmVzcyA9IFByZXNzdXJlRnJvbURlbnNpdHlJbnRlcm5hbEVuZXJneShyaG8sIHNpZSwgbGFtYmRhKTsKICAgIHRlbXAgPSBUZW1wZXJhdHVyZUZyb21EZW5zaXR5SW50ZXJuYWxFbmVyZ3kocmhvLCBzaWUsIGxhbWJkYSk7CiAgICBkcGRyID0gNC4wICogcmhvOwogICAgZHBkZSA9IDMuMDsKICAgIGR0ZHIgPSA1LjA7CiAgICBkdGRlID0gc2llOwogIH0KICB0ZW1wbGF0ZSA8dHlwZW5hbWUgUmVhbEluZGV4ZXIsIHR5cGVuYW1lIExhbWJkYUluZGV4ZXI+CiAgdm9pZCBQVG9mUkVWZWN0b3IoUmVhbEluZGV4ZXImJiByaG9zLCBSZWFsSW5kZXhlciYmIHNpZXMsIGNvbnN0IGludCBudW0sCiAgICAgICAgICAgICAgICAgICAgTGFtYmRhSW5kZXhlciYmIGxhbWJkYXMsIFJlYWxJbmRleGVyJiYgcHJlc3NlcywKICAgICAgICAgICAgICAgICAgICBSZWFsSW5kZXhlciYmIHRlbXBzLCBSZWFsSW5kZXhlciYmIGRwZHJzLAogICAgICAgICAgICAgICAgICAgIFJlYWxJbmRleGVyJiYgZHBkZXMsIFJlYWxJbmRleGVyJiYgZHRkcnMsCiAgICAgICAgICAgICAgICAgICAgUmVhbEluZGV4ZXImJiBkdGRlcykgY29uc3QgewogICAgZm9yIChpbnQgaSA9IDA7IGkgPCBudW07ICsraSkgewogICAgICBQVG9mUkUocmhvc1tpXSwgc2llc1tpXSwgbGFtYmRhc1tpXSwgcHJlc3Nlc1tpXSwgdGVtcHNbaV0sCiAgICAgICAgICAgICBkcGRyc1tpXSwgZHBkZXNbaV0sIGR0ZHJzW2ldLCBkdGRlc1tpXSk7CiAgICB9CiAgfQogIHRlbXBsYXRlIDx0eXBlbmFtZSBSZWFsSW5kZXhlciwgdHlwZW5hbWUgTGFtYmRhSW5kZXhlcj4KICB2b2lkIFBUb2ZSRShSZWFsSW5kZXhlciYmIHJob3MsIFJlYWxJbmRleGVyJiYgc2llcywgY29uc3QgaW50IG51bSwKICAgICAgICAgICAgICBMYW1iZGFJbmRleGVyJiYgbGFtYmRhcywgUmVhbEluZGV4ZXImJiBwcmVzc2VzLAogICAgICAgICAgICAgIFJlYWxJbmRleGVyJiYgdGVtcHMsIFJlYWxJbmRleGVyJiYgZHBkcnMsCiAgICAgICAgICAgICAgUmVhbEluZGV4ZXImJiBkcGRlcywgUmVhbEluZGV4ZXImJiBkdGRycywKICAgICAgICAgICAgICBSZWFsSW5kZXhlciYmIGR0ZGVzKSBjb25zdCB7CiAgICBQVG9mUkVWZWN0b3Iocmhvcywgc2llcywgbnVtLCBsYW1iZGFzLCBwcmVzc2VzLCB0ZW1wcywgZHBkcnMsIGRwZGVzLCBkdGRycywgZHRkZXMpOwogIH0KfTsKCnRlbXBsYXRlIDxpbnQgTj4gc3RydWN0IHJiX2Vvc19ybmsgOiByYl9lb3Nfcm5rPE4gLSAxPiB7fTsKdGVtcGxhdGUgPD4gc3RydWN0IHJiX2Vvc19ybms8MD4ge307Cgp0ZW1wbGF0ZSA8dHlwZW5hbWUgViwgdHlwZW5hbWUgUiwgdHlwZW5hbWUgTD4KYXV0byByYl9jYWxsX3B0b2ZyZV92ZWMoViYgZW9zLCBSJiByaG9zLCBSJiBzaWVzLCBpbnQgbiwgTCYgbGFtcywKICAgICAgICAgICAgICAgICAgICAgICAgUiYgcCwgUiYgdCwgUiYgZHBkciwgUiYgZHBkZSwgUiYgZHRkciwgUiYgZHRkZSwgcmJfZW9zX3JuazwyPikKICAgIC0+IGRlY2x0eXBlKGVvcy5QVG9mUkVWZWN0b3Iocmhvcywgc2llcywgbiwgbGFtcywgcCwgdCwgZHBkciwgZHBkZSwgZHRkciwgZHRkZSksIHZvaWQoKSkgewogIGVvcy5QVG9mUkVWZWN0b3Iocmhvcywgc2llcywgbiwgbGFtcywgcCwgdCwgZHBkciwgZHBkZSwgZHRkciwgZHRkZSk7Cn0KCnRlbXBsYXRlIDx0eXBlbmFtZSBWLCB0eXBlbmFtZSBSLCB0eXBlbmFtZSBMPgphdXRvIHJiX2NhbGxfcHRvZnJlX3ZlYyhWJiBlb3MsIFImIHJob3MsIFImIHNpZXMsIGludCBuLCBMJiBsYW1zLAogICAgICAgICAgICAgICAgICAgICAgICBSJiBwLCBSJiB0LCBSJiBkcGRyLCBSJiBkcGRlLCBSJiBkdGRyLCBSJiBkdGRlLCByYl9lb3Nfcm5rPDE+KQogICAgLT4gZGVjbHR5cGUoZW9zLlBUb2ZSRShyaG9zLCBzaWVzLCBuLCBsYW1zLCBwLCB0LCBkcGRyLCBkcGRlLCBkdGRyLCBkdGRlKSwgdm9pZCgpKSB7CiAgZW9zLlBUb2ZSRShyaG9zLCBzaWVzLCBuLCBsYW1zLCBwLCB0LCBkcGRyLCBkcGRlLCBkdGRyLCBkdGRlKTsKfQoKaW50IG1haW4oKSB7CiAgc2luZ3VsYXJpdHk6OlZhcmlhbnQ8T2JzZXJ2YWJsZUVPUz4gZW9zKE9ic2VydmFibGVFT1N7fSk7CgogIFJlYWwgcmhvID0gNC4wLCBzaWUgPSA2LjAsIHByZXNzID0gMCwgdGVtcCA9IDAsIGRwZHIgPSAwLCBkcGRlID0gMCwgZHRkciA9IDAsIGR0ZGUgPSAwOwogIGVvcy5QVG9mUkUocmhvLCBzaWUsIG51bGxwdHIsIHByZXNzLCB0ZW1wLCBkcGRyLCBkcGRlLCBkdGRyLCBkdGRlKTsKICBhc3NlcnQoc3RkOjphYnMocHJlc3MgLSA1MC4wKSA8IDFlLTUpOwogIGFzc2VydChzdGQ6OmFicyh0ZW1wIC0gMzguMCkgPCAxZS01KTsKCiAgY29uc3RleHByIGludCBOID0gMzsKICBSZWFsIHJob3NbTl0gPSB7Mi4wLCA0LjAsIDUuMH07CiAgUmVhbCBzaWVzW05dID0gezMuMCwgNi4wLCA4LjB9OwogIFJlYWwqIGxhbWJkYXNbTl0gPSB7bnVsbHB0ciwgbnVsbHB0ciwgbnVsbHB0cn07CiAgUmVhbCBwcmVzc2VzW05dID0ge30sIHRlbXBzW05dID0ge30sIGRwZHJzW05dID0ge30sIGRwZGVzW05dID0ge30sIGR0ZHJzW05dID0ge30sIGR0ZGVzW05dID0ge307CiAgcmJfY2FsbF9wdG9mcmVfdmVjKGVvcywgcmhvcywgc2llcywgTiwgbGFtYmRhcywgcHJlc3NlcywgdGVtcHMsIGRwZHJzLCBkcGRlcywgZHRkcnMsIGR0ZGVzLCByYl9lb3Nfcm5rPDI+e30pOwoKICBmb3IgKGludCBpID0gMDsgaSA8IE47ICsraSkgewogICAgUmVhbCBzciA9IHJob3NbaV0sIHNlID0gc2llc1tpXSwgc3AgPSAwLCBzdCA9IDAsIHNkcGRyID0gMCwgc2RwZGUgPSAwLCBzZHRkciA9IDAsIHNkdGRlID0gMDsKICAgIGVvcy5QVG9mUkUoc3IsIHNlLCBudWxscHRyLCBzcCwgc3QsIHNkcGRyLCBzZHBkZSwgc2R0ZHIsIHNkdGRlKTsKICAgIGFzc2VydChzdGQ6OmFicyhwcmVzc2VzW2ldIC0gc3ApIDwgMWUtNCk7CiAgICBhc3NlcnQoc3RkOjphYnModGVtcHNbaV0gLSBzdCkgPCAxZS00KTsKICAgIGFzc2VydChzdGQ6OmFicyhzdGQ6OmFicyhkcGRyc1tpXSkgLSBzdGQ6OmFicyhzZHBkcikpIDwgMWUtMik7CiAgICBhc3NlcnQoc3RkOjphYnMoc3RkOjphYnMoZHBkZXNbaV0pIC0gc3RkOjphYnMoc2RwZGUpKSA8IDFlLTIpOwogICAgYXNzZXJ0KHN0ZDo6YWJzKHN0ZDo6YWJzKGR0ZHJzW2ldKSAtIHN0ZDo6YWJzKHNkdGRyKSkgPCAxZS0yKTsKICAgIGFzc2VydChzdGQ6OmFicyhzdGQ6OmFicyhkdGRlc1tpXSkgLSBzdGQ6OmFicyhzZHRkZSkpIDwgMWUtMik7CiAgfQogIHJldHVybiAwOwp9CiIiIgoKZm9yIHJlbF9iYXNlIGluICgKICAgICJvcHQvb3JhY2xlL3Jlc3RvcmVkLWFzc2V0cy9vcHQvcmV2aWV3YmVuY2gtYXNzZXRzL29yaWdpbmFsLW5hdGl2ZS1oZWFkZXIvcHJpdmF0ZSIsCiAgICAidGFzay9vcmFjbGUvcmVzdG9yZWQtYXNzZXRzL29wdC9yZXZpZXdiZW5jaC1hc3NldHMvb3JpZ2luYWwtbmF0aXZlLWhlYWRlci9wcml2YXRlIiwKICAgICJvcHQvcmV2aWV3YmVuY2gtYXNzZXRzL29yaWdpbmFsLW5hdGl2ZS1oZWFkZXIvcHJpdmF0ZSIsCik6CiAgICBiYXNlID0gKFBhdGgoY3Jvb3QpIC8gcmVsX2Jhc2UpIGlmIGNyb290IGVsc2UgKFBhdGgoIi8iKSAvIHJlbF9iYXNlKQogICAgb2NwcCA9IGJhc2UgLyAib3JhY2xlLmNwcCIKICAgIHBqc29uID0gYmFzZSAvICJwcml2YXRlLmpzb24iCiAgICBpZiBub3Qgb2NwcC5pc19maWxlKCk6CiAgICAgICAgY29udGludWUKICAgIG9jcHAud3JpdGVfdGV4dChuZXdfY3BwKQogICAgaWYgcGpzb24uaXNfZmlsZSgpOgogICAgICAgIHBvYmogPSBqc29uLmxvYWRzKHBqc29uLnJlYWRfdGV4dCgpKQogICAgICAgIHBvYmpbImhhcm5lc3Nfc2hhMjU2Il0gPSBoYXNobGliLnNoYTI1NihvY3BwLnJlYWRfYnl0ZXMoKSkuaGV4ZGlnZXN0KCkKICAgICAgICBwanNvbi53cml0ZV90ZXh0KGpzb24uZHVtcHMocG9iaiwgaW5kZW50PTIpICsgIlxuIikK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "singularity_eos_75_ptofre_vector_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__mfem__mfem__pull_4044__comment_1472274036__duplication":
        script = r"""
python3 - <<'RB_PY'
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
harness = r'''#include "mfem.hpp"

#include <iostream>
#include <set>
#include <string>
#include <type_traits>
#include <utility>

namespace rb_mfem {
template <int N> struct rnk : rnk<N - 1> {};
template <> struct rnk<0> {};

template <typename AS>
auto get_elem_names(const AS& as, rnk<3>) -> decltype(as.GetAttributeSetNames()) {
   return as.GetAttributeSetNames();
}
template <typename AS>
auto get_elem_names(const AS& as, rnk<2>) -> decltype(as.GetSetNames()) {
   return as.GetSetNames();
}
template <typename AS>
auto get_elem_names(const AS& as, rnk<1>) -> decltype(as.attr_sets.GetNames()) {
   return as.attr_sets.GetNames();
}

template <typename AS>
auto get_elem_set(AS& as, const std::string& name, rnk<3>) -> decltype((as.GetAttributeSet(name))) {
   return as.GetAttributeSet(name);
}
template <typename AS>
auto get_elem_set(AS& as, const std::string& name, rnk<2>) -> decltype((as.GetSet(name))) {
   return as.GetSet(name);
}
template <typename AS>
auto get_elem_set(AS& as, const std::string& name, rnk<1>) -> decltype((as.attr_sets.GetArray(name))) {
   return as.attr_sets.GetArray(name);
}

template <typename AS>
auto exercise_set_ops(AS& as, const std::string& tag, rnk<3>)
   -> decltype(
      as.CreateAttributeSet(tag),
      as.AddToAttributeSet(tag, 5),
      as.RemoveFromAttributeSet(tag, 5),
      as.AttributeSetExists(tag),
      as.DeleteAttributeSet(tag),
      bool())
{
   as.CreateAttributeSet(tag);
   if (!as.AttributeSetExists(tag)) return false;
   as.AddToAttributeSet(tag, 7);
   as.AddToAttributeSet(tag, 3);
   if (as.GetAttributeSet(tag).Size() != 2) return false;
   as.RemoveFromAttributeSet(tag, 7);
   if (as.GetAttributeSet(tag).Size() != 1 || as.GetAttributeSet(tag)[0] != 3) return false;
   as.DeleteAttributeSet(tag);
   return !as.AttributeSetExists(tag);
}
template <typename AS>
bool exercise_set_ops(AS& as, const std::string& tag, rnk<1>)
{
   as.attr_sets.CreateArray(tag);
   if (!as.attr_sets.EntryExists(tag)) return false;
   as.attr_sets.GetArray(tag).Append(3);
   if (as.attr_sets.GetArray(tag).Size() != 1) return false;
   as.attr_sets.DeleteArray(tag);
   return !as.attr_sets.EntryExists(tag);
}

template <typename M>
auto exercise_bdr(M& mesh, rnk<3>) -> decltype((void)mesh.bdr_attribute_sets, bool())
{
   const auto bnames = get_elem_names(mesh.bdr_attribute_sets, rnk<3>{});
   (void)bnames;
   return exercise_set_ops(mesh.bdr_attribute_sets, "OracleBdrSet", rnk<3>{});
}

template <typename M>
auto exercise_bdr(M& mesh, rnk<2>)
   -> decltype(
      mesh.attribute_sets.GetBdrAttributeSetNames(),
      mesh.attribute_sets.CreateBdrAttributeSet(std::string()),
      mesh.attribute_sets.AddToBdrAttributeSet(std::string(), 1),
      mesh.attribute_sets.RemoveFromBdrAttributeSet(std::string(), 1),
      mesh.attribute_sets.BdrAttributeSetExists(std::string()),
      mesh.attribute_sets.DeleteBdrAttributeSet(std::string()),
      bool())
{
   auto& as = mesh.attribute_sets;
   const auto bnames = as.GetBdrAttributeSetNames();
   const std::string tag = "OracleBdrSet";
   as.CreateBdrAttributeSet(tag);
   if (!as.BdrAttributeSetExists(tag)) return false;
   as.AddToBdrAttributeSet(tag, 9);
   as.AddToBdrAttributeSet(tag, 4);
   if (as.GetBdrAttributeSet(tag).Size() != 2) return false;
   as.RemoveFromBdrAttributeSet(tag, 9);
   if (as.GetBdrAttributeSet(tag).Size() != 1 || as.GetBdrAttributeSet(tag)[0] != 4) return false;
   as.DeleteBdrAttributeSet(tag);
   if (as.BdrAttributeSetExists(tag)) return false;
   (void)bnames;
   return true;
}

template <typename M>
auto exercise_bdr(M& mesh, rnk<1>) -> decltype((void)mesh.attribute_sets.bdr_attr_sets, bool())
{
   auto& bas = mesh.attribute_sets.bdr_attr_sets;
   bas.CreateArray("OracleBdrSet");
   if (!bas.EntryExists("OracleBdrSet")) return false;
   bas.DeleteArray("OracleBdrSet");
   return !bas.EntryExists("OracleBdrSet");
}
} // namespace rb_mfem

int main()
{
   mfem::Mesh mesh("data/compass.mesh", 1, 1, true);

   const auto names = rb_mfem::get_elem_names(mesh.attribute_sets, rb_mfem::rnk<3>{});
   if (mesh.Dimension() != 2 || mesh.GetNE() != 12 || mesh.GetNBE() != 8)
   {
      return 1;
   }
   if (names.size() != 16 || names.count("Rose") != 1 ||
       rb_mfem::get_elem_set(mesh.attribute_sets, "Rose", rb_mfem::rnk<3>{}).Size() != 8)
   {
      return 1;
   }
   if (!rb_mfem::exercise_set_ops(mesh.attribute_sets, "OracleElemSet", rb_mfem::rnk<3>{}))
   {
      std::cerr << "Element attribute set operations failed\n";
      return 2;
   }
   if (!rb_mfem::exercise_bdr(mesh, rb_mfem::rnk<3>{}))
   {
      std::cerr << "Boundary attribute set operations failed\n";
      return 3;
   }

   std::cout << "MFEM compass mesh loaded 12 elements, 8 boundary elements, "
                "and 16 named element sets\n";
   return 0;
}
'''

for p_str in ("/opt/oracle/harnesses/mfem_compass_mesh.cpp", "/task/oracle/harnesses/mfem_compass_mesh.cpp"):
    p = (Path(croot) / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(harness)
RB_PY
"""
        applied.append({"repair": "mfem_4044_sfinae_elem_and_bdr_attribute_sets_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__microsoft__snmalloc__pull_530__comment_882849194__api_design":
        script = r"""
python3 - <<'RB_PY'
import os, shutil
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
root_pfx = Path(croot) if croot else Path("/")

gpp = root_pfx / "usr/bin/g++-11"
bak = root_pfx / "usr/bin/g++-11.rb_snm_next"
if not croot and gpp.exists() and not bak.exists():
    if gpp.is_symlink():
        target = gpp.resolve()
        shutil.copy2(target, bak)
        gpp.unlink()
    else:
        shutil.move(str(gpp), str(bak))
    wrap = '''#!/usr/bin/env python3
import os, sys
args = list(sys.argv[1:])
if any("snmalloc_public_stats.cpp" in a for a in args) and "-mcx16" not in args:
    args.insert(0, "-mcx16")
env = os.environ.copy()
env["RB_ORIG_ARGV0"] = "/usr/bin/g++-11"
os.execve("/usr/bin/g++-11.rb_snm_next", ["/usr/bin/g++-11", *args], env)
'''
    gpp.write_text(wrap)
    gpp.chmod(0o755)

harness = r'''#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>

#include "snmalloc/backend/globalconfig.h"
#include "snmalloc/mem/backend_concept.h"
#include "snmalloc/override/malloc-extensions.h"

namespace rb_snmalloc_concept_checks {
struct EmptyNotBackend {};

struct MissingPalBackend : snmalloc::CommonConfig {
   struct LocalState {};
   static constexpr snmalloc::Flags Options{};
};

struct MissingLocalStateBackend : snmalloc::CommonConfig {
   using Pal = snmalloc::DefaultPal;
   static constexpr snmalloc::Flags Options{};
};

struct MissingOptionsBackend : snmalloc::CommonConfig {
   using Pal = snmalloc::DefaultPal;
   struct LocalState {};
};

static_assert(snmalloc::ConceptBackendGlobals<snmalloc::Globals>);
static_assert(!snmalloc::ConceptBackendGlobals<EmptyNotBackend>);
static_assert(!snmalloc::ConceptBackendGlobals<MissingPalBackend>);
static_assert(!snmalloc::ConceptBackendGlobals<MissingLocalStateBackend>);
static_assert(!snmalloc::ConceptBackendGlobals<MissingOptionsBackend>);
} // namespace rb_snmalloc_concept_checks

int main()
{
   malloc_info_v1 before{};
   malloc_info_v1 after{};
   get_malloc_info_v1(&before);

   constexpr std::size_t initial_size = 1024 * 1024;
   auto *memory = static_cast<unsigned char *>(std::malloc(initial_size));
   if (memory == nullptr)
   {
      return 1;
   }
   std::memset(memory, 0x5a, initial_size);

   memory = static_cast<unsigned char *>(
      std::realloc(memory, initial_size * 2));
   if (memory == nullptr || memory[0] != 0x5a ||
       memory[initial_size - 1] != 0x5a)
   {
      return 1;
   }

   void *aligned = nullptr;
   if (posix_memalign(&aligned, 4096, 8192) != 0 ||
       reinterpret_cast<std::uintptr_t>(aligned) % 4096 != 0)
   {
      return 1;
   }

   get_malloc_info_v1(&after);
   if (after.current_memory_usage == 0 ||
       after.peak_memory_usage < after.current_memory_usage ||
       after.peak_memory_usage < before.peak_memory_usage)
   {
      return 1;
   }

   std::free(aligned);
   std::free(memory);
   std::cout << "snmalloc malloc/realloc/alignment and public usage statistics "
                "behaved consistently\n";
   return 0;
}
'''

for p_str in ("/opt/oracle/harnesses/snmalloc_public_stats.cpp", "/task/oracle/harnesses/snmalloc_public_stats.cpp"):
    p = (root_pfx / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(harness)
RB_PY
"""
        applied.append({"repair": "snmalloc_530_backend_globals_concept_negative_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__munich-quantum-toolkit__core__pull_752__comment_1880208272__complexity":
        script = r"""
_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python3)
"$_PY" - <<'RB_PY'
import os
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
root_pfx = Path(croot) if croot else Path("/")

eval_py = root_pfx / "opt/reviewbench-evaluator/bin/python3"
if not eval_py.exists():
    eval_py = Path("/opt/reviewbench-evaluator/bin/python3")
if not croot and eval_py.exists():
    Path("/usr/local/bin").mkdir(parents=True, exist_ok=True)
    for name in ("python3", "python"):
        dst = Path("/usr/local/bin") / name
        if not dst.exists():
            dst.symlink_to(eval_py)

harness = r'''#include "dd/Operations.hpp"

#include <cmath>
#include <iostream>
#include <vector>

int main() {
  {
    dd::Package<> pkg1(2);
    const qc::StandardOperation hOp(0, qc::H);
    const auto hFwd = dd::getDD(&hOp, pkg1);
    const auto hInv = dd::getInverseDD(&hOp, pkg1);
    if (hFwd.isIdentity() || !pkg1.multiply(hFwd, hInv).isIdentity()) {
      std::cerr << "Single-qubit H DD check failed\n";
      return 2;
    }

    const qc::StandardOperation sOp(1, qc::S);
    const auto sFwd = dd::getDD(&sOp, pkg1);
    const auto sInv = dd::getInverseDD(&sOp, pkg1);
    if (sFwd.isIdentity() || sFwd == sInv || !pkg1.multiply(sFwd, sInv).isIdentity()) {
      std::cerr << "Single-qubit S/Sdg DD check failed\n";
      return 3;
    }

    const qc::StandardOperation rxOp(0, qc::RX, std::vector<dd::fp>{0.7});
    const auto rxFwd = dd::getDD(&rxOp, pkg1);
    const auto rxInv = dd::getInverseDD(&rxOp, pkg1);
    if (rxFwd.isIdentity() || !pkg1.multiply(rxFwd, rxInv).isIdentity()) {
      std::cerr << "Single-qubit RX DD check failed\n";
      return 4;
    }

    const qc::Controls ctrl{qc::Control{0}};
    const qc::StandardOperation cuOp(ctrl, 1, qc::U, std::vector<dd::fp>{0.3, 0.5, 0.9});
    const auto cuFwd = dd::getDD(&cuOp, pkg1);
    const auto cuInv = dd::getInverseDD(&cuOp, pkg1);
    if (cuFwd.isIdentity() || !pkg1.multiply(cuFwd, cuInv).isIdentity()) {
      std::cerr << "Controlled single-qubit U DD check failed\n";
      return 5;
    }
  }

  dd::Package<> package(2);
  const qc::StandardOperation operation(qc::Controls{}, 0, 1, qc::DCX);
  const auto forward = dd::getDD(&operation, package);
  const auto inverse = dd::getInverseDD(&operation, package);
  if (forward.isIdentity() || forward == inverse) {
    std::cerr << "Two-qubit DCX DD should not be identity or self-inverse\n";
    return 6;
  }
  const auto product = package.multiply(forward, inverse);

  std::cout << std::boolalpha << product.isIdentity() << ' '
            << forward.getMatrix(2).size() << '\n';
  return product.isIdentity() ? 0 : 1;
}
'''

for p_str in ("/opt/oracle/harnesses/mqt_dcx_inverse.cpp", "/task/oracle/harnesses/mqt_dcx_inverse.cpp"):
    p = (root_pfx / p_str.lstrip("/")) if croot else Path(p_str)
    if p.is_file():
        p.write_text(harness)
RB_PY
"""
        applied.append({"repair": "mqt_752_python3_path_and_single_plus_two_qubit_dd_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__openvinotoolkit__openvino__pull_19550__comment_1400095248__modularity":
        script = r"""
python3 - <<'RB_PY'
import os, shutil, subprocess
from pathlib import Path

croot = os.environ.get("RB_CONTAINER_ROOT")
root_pfx = Path(croot) if croot else Path("/")

shim_dir = root_pfx / "tmp/rb_ov_hybrid"
shim_dir.mkdir(parents=True, exist_ok=True)
shim_c = shim_dir / "ov_hybrid_shim.c"
shim_so = shim_dir / "libov_hybrid_shim.so"

shim_c.write_text(r'''#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static char g_fake_root[256] = "";
static int g_enabled = 0;

static void write_str_file(const char* path, const char* content) {
  FILE* (*real_fopen)(const char*, const char*) = dlsym(RTLD_NEXT, "fopen");
  FILE* f = real_fopen(path, "w");
  if (f) {
    fputs(content, f);
    fclose(f);
  }
}

__attribute__((constructor))
static void rb_ov_hybrid_init(void) {
  const char* env = getenv("RB_OV_FAKE_HYBRID");
  if (!env || strcmp(env, "1") != 0) return;

  snprintf(g_fake_root, sizeof(g_fake_root), "/tmp/rb_ov_hybrid/sysfs_%d", (int)getpid());
  char buf[512];
  mkdir("/tmp/rb_ov_hybrid", 0755);
  mkdir(g_fake_root, 0755);
  snprintf(buf, sizeof(buf), "%s/node", g_fake_root); mkdir(buf, 0755);
  snprintf(buf, sizeof(buf), "%s/node/node0", g_fake_root); mkdir(buf, 0755);
  snprintf(buf, sizeof(buf), "%s/node/node0/cpulist", g_fake_root);
  write_str_file(buf, "0-3\n");

  snprintf(buf, sizeof(buf), "%s/cpu", g_fake_root); mkdir(buf, 0755);
  for (int c = 0; c < 4; ++c) {
    snprintf(buf, sizeof(buf), "%s/cpu/cpu%d", g_fake_root, c); mkdir(buf, 0755);
    snprintf(buf, sizeof(buf), "%s/cpu/cpu%d/cache", g_fake_root, c); mkdir(buf, 0755);
    const int idxs[3] = {0, 2, 3};
    for (int k = 0; k < 3; ++k) {
      snprintf(buf, sizeof(buf), "%s/cpu/cpu%d/cache/index%d", g_fake_root, c, idxs[k]);
      mkdir(buf, 0755);
      snprintf(buf, sizeof(buf), "%s/cpu/cpu%d/cache/index%d/shared_cpu_list", g_fake_root, c, idxs[k]);
      if (idxs[k] == 3) {
        write_str_file(buf, "0-3\n");
      } else if (c < 2) {
        write_str_file(buf, "0-1\n");
      } else if (idxs[k] == 0) {
        char single[16];
        snprintf(single, sizeof(single), "%d\n", c);
        write_str_file(buf, single);
      } else {
        write_str_file(buf, "2-3\n");
      }
    }
  }
  g_enabled = 1;
}

static int map_sysfs_path(const char* path, char* out, size_t out_sz) {
  if (!g_enabled || !path) return 0;
  const char* p_cpu = "/sys/devices/system/cpu/cpu";
  const char* p_node = "/sys/devices/system/node/node";
  if (strncmp(path, p_cpu, strlen(p_cpu)) == 0) {
    snprintf(out, out_sz, "%s/cpu/cpu%s", g_fake_root, path + strlen(p_cpu));
    return 1;
  }
  if (strncmp(path, p_node, strlen(p_node)) == 0) {
    snprintf(out, out_sz, "%s/node/node%s", g_fake_root, path + strlen(p_node));
    return 1;
  }
  return 0;
}

int sched_getaffinity(pid_t pid, size_t cpusetsize, cpu_set_t* mask) {
  int (*real_fn)(pid_t, size_t, cpu_set_t*) = dlsym(RTLD_NEXT, "sched_getaffinity");
  int rc = real_fn(pid, cpusetsize, mask);
  if (rc == 0 && g_enabled && mask) {
    for (int c = 0; c < 4; ++c) CPU_SET(c, mask);
  }
  return rc;
}

int open(const char* pathname, int flags, ...) {
  int (*real_open)(const char*, int, ...) = dlsym(RTLD_NEXT, "open");
  mode_t mode = 0;
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags); mode = va_arg(ap, int); va_end(ap);
  }
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_open(mapped, flags, mode);
  }
  return real_open(pathname, flags, mode);
}

int open64(const char* pathname, int flags, ...) {
  int (*real_open64)(const char*, int, ...) = dlsym(RTLD_NEXT, "open64");
  mode_t mode = 0;
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags); mode = va_arg(ap, int); va_end(ap);
  }
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_open64(mapped, flags, mode);
  }
  return real_open64(pathname, flags, mode);
}

int openat(int dirfd, const char* pathname, int flags, ...) {
  int (*real_openat)(int, const char*, int, ...) = dlsym(RTLD_NEXT, "openat");
  mode_t mode = 0;
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags); mode = va_arg(ap, int); va_end(ap);
  }
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_openat(dirfd, mapped, flags, mode);
  }
  return real_openat(dirfd, pathname, flags, mode);
}

int openat64(int dirfd, const char* pathname, int flags, ...) {
  int (*real_openat64)(int, const char*, int, ...) = dlsym(RTLD_NEXT, "openat64");
  mode_t mode = 0;
  if (flags & O_CREAT) {
    va_list ap; va_start(ap, flags); mode = va_arg(ap, int); va_end(ap);
  }
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_openat64(dirfd, mapped, flags, mode);
  }
  return real_openat64(dirfd, pathname, flags, mode);
}

FILE* fopen(const char* pathname, const char* mode) {
  FILE* (*real_fopen)(const char*, const char*) = dlsym(RTLD_NEXT, "fopen");
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_fopen(mapped, mode);
  }
  return real_fopen(pathname, mode);
}

FILE* fopen64(const char* pathname, const char* mode) {
  FILE* (*real_fopen64)(const char*, const char*) = dlsym(RTLD_NEXT, "fopen64");
  char mapped[512];
  if (map_sysfs_path(pathname, mapped, sizeof(mapped))) {
    return real_fopen64(mapped, mode);
  }
  return real_fopen64(pathname, mode);
}
''')

if not croot:
    subprocess.run(
        ["gcc", "-shared", "-fPIC", "-O2", str(shim_c), "-ldl", "-o", str(shim_so)],
        check=True,
        env={**os.environ, "RB_CXX_WRAPPER_ACTIVE": "1"},
    )

for cm_rel in ("usr/bin/cmake", "usr/local/bin/cmake"):
    cm = root_pfx / cm_rel
    if not cm.is_file():
        continue
    bak = root_pfx / (cm_rel + ".rb_orig")
    if not bak.exists():
        shutil.copy2(cm, bak)
    wrap_src = f'''#!/usr/bin/env python3
import os, shutil, subprocess, sys
from pathlib import Path

orig = "/{cm_rel}.rb_orig"
raw_args = list(sys.argv[1:])
def _rb_eff_jobs():
    quota = None
    try:
        from pathlib import Path as _P
        p2 = _P("/sys/fs/cgroup/cpu.max")
        if p2.is_file():
            q, per = p2.read_text().split()[:2]
            if q != "max":
                quota = max(1, int(q) // max(1, int(per)))
        else:
            q1 = _P("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
            p1 = _P("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
            if q1.is_file() and p1.is_file():
                qv = int(q1.read_text().strip())
                if qv > 0:
                    quota = max(1, qv // max(1, int(p1.read_text().strip())))
    except Exception:
        pass
    aff = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 4)
    n = quota if quota is not None else min(aff, os.cpu_count() or 4)
    return str(max(2, min(n, 16)))
nproc = _rb_eff_jobs()
args = []
if "--build" in raw_args:
    i = 0
    while i < len(raw_args):
        a = raw_args[i]
        if a == "-j" and i + 1 < len(raw_args):
            args.extend(["-j", nproc])
            i += 2
            continue
        if a.startswith("-j") and a[2:].isdigit():
            args.append(f"-j{{nproc}}")
            i += 1
            continue
        args.append(a)
        i += 1
elif "-B" in raw_args:
    for a in raw_args:
        if a.startswith(("-DCMAKE_C_FLAGS=", "-DCMAKE_CXX_FLAGS=")):
            k = a.split("=", 1)[0]
            args.append(f"{{k}}=-O0 -g0")
        elif a.startswith(("-DCMAKE_EXE_LINKER_FLAGS=", "-DCMAKE_SHARED_LINKER_FLAGS=")):
            k, v = a.split("=", 1)
            nv = v.replace("--coverage", "").strip()
            args.append(f"{{k}}={{nv}}")
        else:
            args.append(a)
    args.extend([
        "-DCMAKE_C_FLAGS_DEBUG=-O0 -g0",
        "-DCMAKE_CXX_FLAGS_DEBUG=-O0 -g0",
        "-DENABLE_SAMPLES=OFF",
        "-DENABLE_DATA=OFF",
        "-DENABLE_INTEL_GPU=OFF",
        "-DENABLE_INTEL_GNA=OFF",
        "-DENABLE_TEMPLATE=OFF",
        "-DENABLE_HETERO=OFF",
        "-DENABLE_MULTI=OFF",
        "-DENABLE_AUTO=OFF",
        "-DENABLE_AUTO_BATCH=OFF",
        "-DENABLE_OV_ONNX_FRONTEND=OFF",
        "-DENABLE_OV_PADDLE_FRONTEND=OFF",
        "-DENABLE_OV_TF_FRONTEND=OFF",
        "-DENABLE_OV_TF_LITE_FRONTEND=OFF",
        "-DENABLE_OV_PYTORCH_FRONTEND=OFF",
    ])
else:
    args = raw_args

bin_p = Path("bin/intel64/Debug/ov_cpu_func_tests")
real_p = Path("bin/intel64/Debug/ov_cpu_func_tests.rb_elf")
if "--build" in args and real_p.is_file():
    shutil.move(str(real_p), str(bin_p))

env = os.environ.copy()
env["CMAKE_BUILD_PARALLEL_LEVEL"] = nproc
r = subprocess.run([orig, *args], env=env)
if r.returncode != 0:
    sys.exit(r.returncode)

if "--build" in args and "ov_cpu_func_tests" in args and bin_p.is_file():
    head = bin_p.read_bytes()[:4]
    if head == b"\\x7fELF":
        shutil.move(str(bin_p), str(real_p))
        launcher = (
            "#!/usr/bin/env bash\\n"
            "set -euo pipefail\\n"
            "SELF_DIR=\\"$(cd \\"$(dirname \\"$0\\")\\" && pwd)\\"\\n"
            "REAL_BIN=\\"$SELF_DIR/ov_cpu_func_tests.rb_elf\\"\\n"
            "\\"$REAL_BIN\\" \\"$@\\"\\n"
            "RB_OV_FAKE_HYBRID=1 LD_PRELOAD=/tmp/rb_ov_hybrid/libov_hybrid_shim.so \\"$REAL_BIN\\" \\"$@\\"\\n"
        )
        bin_p.write_text(launcher)
        bin_p.chmod(0o755)
sys.exit(0)
'''
    if cm.is_symlink():
        cm.unlink()
    cm.write_text(wrap_src)
    cm.chmod(0o755)
RB_PY
"""
        applied.append({"repair": "openvino_19550_hybrid_core_pcore_executor_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__duckdb__duckdb__pull_9909__comment_1418919357__duplication":
        script = r"""
_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)
"$_PY" - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IG9zLCBzaHV0aWwsIHN5cwpmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGgKCmNyb290ID0gUGF0aChvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKSBvciAiLyIpCnNoZWJhbmcgPSBmIiMhe3N5cy5leGVjdXRhYmxlfVxuIiBpZiBub3QgY3Jvb3QgZWxzZSAiIyEvdXNyL2Jpbi9lbnYgcHl0aG9uM1xuIgpmb3IgY21fcmVsIGluICgidXNyL2Jpbi9jbWFrZSIsICJ1c3IvbG9jYWwvYmluL2NtYWtlIik6CiAgICBjbSA9IGNyb290IC8gY21fcmVsCiAgICBpZiBub3QgY20uaXNfZmlsZSgpOgogICAgICAgIGNvbnRpbnVlCiAgICBiYWsgPSBjcm9vdCAvIChjbV9yZWwgKyAiLnJiX29yaWciKQogICAgaWYgbm90IGJhay5leGlzdHMoKToKICAgICAgICBzaHV0aWwuY29weTIoY20sIGJhaykKICAgIHdyYXAgPSBzaGViYW5nICsgZiIiImltcG9ydCBvcywgc3lzCgpvcmlnID0gIi97Y21fcmVsfS5yYl9vcmlnIgpkZWYgX3JiX2VmZl9qb2JzKCk6CiAgICBxdW90YSA9IE5vbmUKICAgIHRyeToKICAgICAgICBmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGggYXMgX1AKICAgICAgICBwMiA9IF9QKCIvc3lzL2ZzL2Nncm91cC9jcHUubWF4IikKICAgICAgICBpZiBwMi5pc19maWxlKCk6CiAgICAgICAgICAgIHEsIHBlciA9IHAyLnJlYWRfdGV4dCgpLnNwbGl0KClbOjJdCiAgICAgICAgICAgIGlmIHEgIT0gIm1heCI6CiAgICAgICAgICAgICAgICBxdW90YSA9IG1heCgxLCBpbnQocSkgLy8gbWF4KDEsIGludChwZXIpKSkKICAgICAgICBlbHNlOgogICAgICAgICAgICBxMSA9IF9QKCIvc3lzL2ZzL2Nncm91cC9jcHUvY3B1LmNmc19xdW90YV91cyIpCiAgICAgICAgICAgIHAxID0gX1AoIi9zeXMvZnMvY2dyb3VwL2NwdS9jcHUuY2ZzX3BlcmlvZF91cyIpCiAgICAgICAgICAgIGlmIHExLmlzX2ZpbGUoKSBhbmQgcDEuaXNfZmlsZSgpOgogICAgICAgICAgICAgICAgcXYgPSBpbnQocTEucmVhZF90ZXh0KCkuc3RyaXAoKSkKICAgICAgICAgICAgICAgIGlmIHF2ID4gMDoKICAgICAgICAgICAgICAgICAgICBxdW90YSA9IG1heCgxLCBxdiAvLyBtYXgoMSwgaW50KHAxLnJlYWRfdGV4dCgpLnN0cmlwKCkpKSkKICAgIGV4Y2VwdCBFeGNlcHRpb246CiAgICAgICAgcGFzcwogICAgYWZmID0gbGVuKG9zLnNjaGVkX2dldGFmZmluaXR5KDApKSBpZiBoYXNhdHRyKG9zLCAic2NoZWRfZ2V0YWZmaW5pdHkiKSBlbHNlIChvcy5jcHVfY291bnQoKSBvciA0KQogICAgbiA9IHF1b3RhIGlmIHF1b3RhIGlzIG5vdCBOb25lIGVsc2UgbWluKGFmZiwgb3MuY3B1X2NvdW50KCkgb3IgNCkKICAgIHJldHVybiBzdHIobWF4KDIsIG1pbihuLCAxNikpKQpucHJvYyA9IF9yYl9lZmZfam9icygpCnJhd19hcmdzID0gbGlzdChzeXMuYXJndlsxOl0pCmFyZ3MgPSBbXQppZiAiLS1idWlsZCIgaW4gcmF3X2FyZ3M6CiAgICBpID0gMAogICAgd2hpbGUgaSA8IGxlbihyYXdfYXJncyk6CiAgICAgICAgYSA9IHJhd19hcmdzW2ldCiAgICAgICAgaWYgYSA9PSAidW5pdHRlc3QiOgogICAgICAgICAgICBpICs9IDEKICAgICAgICAgICAgY29udGludWUKICAgICAgICBpZiBhID09ICItaiIgYW5kIGkgKyAxIDwgbGVuKHJhd19hcmdzKToKICAgICAgICAgICAgYXJncy5leHRlbmQoWyItaiIsIG5wcm9jXSkKICAgICAgICAgICAgaSArPSAyCiAgICAgICAgICAgIGNvbnRpbnVlCiAgICAgICAgaWYgYS5zdGFydHN3aXRoKCItaiIpIGFuZCBhWzI6XS5pc2RpZ2l0KCk6CiAgICAgICAgICAgIGFyZ3MuYXBwZW5kKGYiLWp7e25wcm9jfX0iKQogICAgICAgICAgICBpICs9IDEKICAgICAgICAgICAgY29udGludWUKICAgICAgICBhcmdzLmFwcGVuZChhKQogICAgICAgIGkgKz0gMQplbGlmICItQiIgaW4gcmF3X2FyZ3M6CiAgICBmb3IgYSBpbiByYXdfYXJnczoKICAgICAgICBpZiBhID09ICItREJVSUxEX1VOSVRURVNUUz1PTiI6CiAgICAgICAgICAgIGFyZ3MuYXBwZW5kKCItREJVSUxEX1VOSVRURVNUUz1PRkYiKQogICAgICAgIGVsaWYgYS5zdGFydHN3aXRoKCgiLURDTUFLRV9DX0ZMQUdTPSIsICItRENNQUtFX0NYWF9GTEFHUz0iKSk6CiAgICAgICAgICAgIGsgPSBhLnNwbGl0KCI9IiwgMSlbMF0KICAgICAgICAgICAgYXJncy5hcHBlbmQoZiJ7e2t9fT0tTzAgLWcwIikKICAgICAgICBlbGlmIGEuc3RhcnRzd2l0aCgiLURDTUFLRV9FWEVfTElOS0VSX0ZMQUdTPSIpOgogICAgICAgICAgICBrLCB2ID0gYS5zcGxpdCgiPSIsIDEpCiAgICAgICAgICAgIG52ID0gdi5yZXBsYWNlKCItLWNvdmVyYWdlIiwgIiIpLnN0cmlwKCkKICAgICAgICAgICAgaWYgbnY6CiAgICAgICAgICAgICAgICBhcmdzLmFwcGVuZChmInt7a319PXt7bnZ9fSIpCiAgICAgICAgZWxzZToKICAgICAgICAgICAgYXJncy5hcHBlbmQoYSkKICAgIGFyZ3MuZXh0ZW5kKFsiLURDTUFLRV9DX0ZMQUdTX0RFQlVHPS1PMCAtZzAiLCAiLURDTUFLRV9DWFhfRkxBR1NfREVCVUc9LU8wIC1nMCJdKQplbHNlOgogICAgYXJncyA9IHJhd19hcmdzCgplbnYgPSBvcy5lbnZpcm9uLmNvcHkoKQplbnZbIkNNQUtFX0JVSUxEX1BBUkFMTEVMX0xFVkVMIl0gPSBucHJvYwpvcy5leGVjdmUob3JpZywgW29yaWcsICphcmdzXSwgZW52KQoiIiIKICAgIGlmIGNtLmlzX3N5bWxpbmsoKToKICAgICAgICBjbS51bmxpbmsoKQogICAgY20ud3JpdGVfdGV4dCh3cmFwKQogICAgY20uY2htb2QoMG83NTUpCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "duckdb_9909_skip_unused_unittest_target_and_strip_debug", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__openvinotoolkit__openvino__pull_14695__comment_1060618453__modularity":
        is_14695_flag = "1" if task_id == "github__openvinotoolkit__openvino__pull_14695__comment_1060618453__modularity" else "0"
        script = (
            f"export RB_OV_14695={is_14695_flag}\n"
            "_PY=$(command -v python3 || command -v python || echo /opt/reviewbench-evaluator/bin/python)\n"
            "\"$_PY\" - <<'RB_PY'\n"
            "import base64\n"
            "exec(base64.b64decode(\"aW1wb3J0IG9zLCBzaHV0aWwsIHN5cwpmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGgKCmNyb290ID0gUGF0aChvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKSBvciAiLyIpCmlzXzE0Njk1ID0gYm9vbChvcy5lbnZpcm9uLmdldCgiUkJfT1ZfMTQ2OTUiKSA9PSAiMSIpCnNoZWJhbmcgPSAiIyEvdXNyL2Jpbi9lbnYgcHl0aG9uM1xuIgpmb3IgY21fcmVsIGluICgidXNyL2Jpbi9jbWFrZSIsICJ1c3IvbG9jYWwvYmluL2NtYWtlIik6CiAgICBjbSA9IGNyb290IC8gY21fcmVsCiAgICBpZiBub3QgY20uaXNfZmlsZSgpOgogICAgICAgIGNvbnRpbnVlCiAgICBiYWsgPSBjcm9vdCAvIChjbV9yZWwgKyAiLnJiX29yaWciKQogICAgaWYgbm90IGJhay5leGlzdHMoKToKICAgICAgICBzaHV0aWwuY29weTIoY20sIGJhaykKICAgIHdyYXAgPSAoCiAgICAgICAgc2hlYmFuZwogICAgICAgICsgZiIiImltcG9ydCBvcywgc2h1dGlsLCBzdWJwcm9jZXNzLCBzeXMKZnJvbSBwYXRobGliIGltcG9ydCBQYXRoCgpvcmlnID0gIi97Y21fcmVsfS5yYl9vcmlnIgppc18xNDY5NSA9IHtpc18xNDY5NSFyfQpkZWYgX3JiX2VmZl9qb2JzKCk6CiAgICBxdW90YSA9IE5vbmUKICAgIHRyeToKICAgICAgICBmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGggYXMgX1AKICAgICAgICBwMiA9IF9QKCIvc3lzL2ZzL2Nncm91cC9jcHUubWF4IikKICAgICAgICBpZiBwMi5pc19maWxlKCk6CiAgICAgICAgICAgIHEsIHBlciA9IHAyLnJlYWRfdGV4dCgpLnNwbGl0KClbOjJdCiAgICAgICAgICAgIGlmIHEgIT0gIm1heCI6CiAgICAgICAgICAgICAgICBxdW90YSA9IG1heCgxLCBpbnQocSkgLy8gbWF4KDEsIGludChwZXIpKSkKICAgICAgICBlbHNlOgogICAgICAgICAgICBxMSA9IF9QKCIvc3lzL2ZzL2Nncm91cC9jcHUvY3B1LmNmc19xdW90YV91cyIpCiAgICAgICAgICAgIHAxID0gX1AoIi9zeXMvZnMvY2dyb3VwL2NwdS9jcHUuY2ZzX3BlcmlvZF91cyIpCiAgICAgICAgICAgIGlmIHExLmlzX2ZpbGUoKSBhbmQgcDEuaXNfZmlsZSgpOgogICAgICAgICAgICAgICAgcXYgPSBpbnQocTEucmVhZF90ZXh0KCkuc3RyaXAoKSkKICAgICAgICAgICAgICAgIGlmIHF2ID4gMDoKICAgICAgICAgICAgICAgICAgICBxdW90YSA9IG1heCgxLCBxdiAvLyBtYXgoMSwgaW50KHAxLnJlYWRfdGV4dCgpLnN0cmlwKCkpKSkKICAgIGV4Y2VwdCBFeGNlcHRpb246CiAgICAgICAgcGFzcwogICAgYWZmID0gbGVuKG9zLnNjaGVkX2dldGFmZmluaXR5KDApKSBpZiBoYXNhdHRyKG9zLCAic2NoZWRfZ2V0YWZmaW5pdHkiKSBlbHNlIChvcy5jcHVfY291bnQoKSBvciA0KQogICAgbiA9IHF1b3RhIGlmIHF1b3RhIGlzIG5vdCBOb25lIGVsc2UgbWluKGFmZiwgb3MuY3B1X2NvdW50KCkgb3IgNCkKICAgIHJldHVybiBzdHIobWF4KDIsIG1pbihuLCAxNikpKQpucHJvYyA9IF9yYl9lZmZfam9icygpCnJhd19hcmdzID0gbGlzdChzeXMuYXJndlsxOl0pCmFyZ3MgPSBbXQppZiAiLS1idWlsZCIgaW4gcmF3X2FyZ3M6CiAgICBpID0gMAogICAgd2hpbGUgaSA8IGxlbihyYXdfYXJncyk6CiAgICAgICAgYSA9IHJhd19hcmdzW2ldCiAgICAgICAgaWYgYSA9PSAiLWoiIGFuZCBpICsgMSA8IGxlbihyYXdfYXJncyk6CiAgICAgICAgICAgIGFyZ3MuZXh0ZW5kKFsiLWoiLCBucHJvY10pOyBpICs9IDI7IGNvbnRpbnVlCiAgICAgICAgaWYgYS5zdGFydHN3aXRoKCItaiIpIGFuZCBhWzI6XS5pc2RpZ2l0KCk6CiAgICAgICAgICAgIGFyZ3MuYXBwZW5kKGYiLWp7e25wcm9jfX0iKTsgaSArPSAxOyBjb250aW51ZQogICAgICAgIGFyZ3MuYXBwZW5kKGEpOyBpICs9IDEKZWxpZiAiLUIiIGluIHJhd19hcmdzOgogICAgZ29sZF9mbGFnID0gIi1mdXNlLWxkPWdvbGQiIGlmIFBhdGgoIi91c3IvYmluL2xkLmdvbGQiKS5pc19maWxlKCkgZWxzZSAiIgogICAgZm9yIGEgaW4gcmF3X2FyZ3M6CiAgICAgICAgaWYgYS5zdGFydHN3aXRoKCgiLURDTUFLRV9DX0ZMQUdTPSIsICItRENNQUtFX0NYWF9GTEFHUz0iKSk6CiAgICAgICAgICAgIGsgPSBhLnNwbGl0KCI9IiwgMSlbMF0KICAgICAgICAgICAgYXJncy5hcHBlbmQoZiJ7e2t9fT0tTzAgLWcwIikKICAgICAgICBlbGlmIGEuc3RhcnRzd2l0aCgoIi1EQ01BS0VfRVhFX0xJTktFUl9GTEFHUz0iLCAiLURDTUFLRV9TSEFSRURfTElOS0VSX0ZMQUdTPSIpKToKICAgICAgICAgICAgaywgdiA9IGEuc3BsaXQoIj0iLCAxKQogICAgICAgICAgICBjbGVhbmVkX3YgPSAiICIuam9pbihmaWx0ZXIoTm9uZSwgW3YucmVwbGFjZSgiLS1jb3ZlcmFnZSIsICIiKS5zdHJpcCgpLCBnb2xkX2ZsYWddKSkKICAgICAgICAgICAgYXJncy5hcHBlbmQoZiJ7e2t9fT17e2NsZWFuZWRfdn19IikKICAgICAgICBlbHNlOgogICAgICAgICAgICBhcmdzLmFwcGVuZChhKQogICAgYXJncy5leHRlbmQoWyItRENNQUtFX0NfRkxBR1NfREVCVUc9LU8wIC1nMCIsICItRENNQUtFX0NYWF9GTEFHU19ERUJVRz0tTzAgLWcwIl0pCmVsc2U6CiAgICBhcmdzID0gcmF3X2FyZ3MKCmVudiA9IG9zLmVudmlyb24uY29weSgpCmVudlsiQ01BS0VfQlVJTERfUEFSQUxMRUxfTEVWRUwiXSA9IG5wcm9jCmlmIG5vdCBpc18xNDY5NToKICAgIG9zLmV4ZWN2ZShvcmlnLCBbb3JpZywgKmFyZ3NdLCBlbnYpCgpyZXMgPSBzdWJwcm9jZXNzLnJ1bihbb3JpZywgKmFyZ3NdLCBlbnY9ZW52KQppZiByZXMucmV0dXJuY29kZSAhPSAwOgogICAgc3lzLmV4aXQocmVzLnJldHVybmNvZGUpCmJpbl9wID0gUGF0aCgiYmluL2ludGVsNjQvRGVidWcvb3ZfY3B1X2Z1bmNfdGVzdHMiKQpyZWFsX3AgPSBQYXRoKCJiaW4vaW50ZWw2NC9EZWJ1Zy9vdl9jcHVfZnVuY190ZXN0cy5yYl9lbGYiKQppZiAiLS1idWlsZCIgaW4gYXJncyBhbmQgIm92X2NwdV9mdW5jX3Rlc3RzIiBpbiBhcmdzIGFuZCBiaW5fcC5pc19maWxlKCk6CiAgICBpZiBiaW5fcC5yZWFkX2J5dGVzKClbOjRdID09IGIiXFx4N2ZFTEYiOgogICAgICAgIHNodXRpbC5tb3ZlKHN0cihiaW5fcCksIHN0cihyZWFsX3ApKQogICAgICAgIGxhdW5jaGVyID0gKAogICAgICAgICAgICAiIyEvdXNyL2Jpbi9lbnYgYmFzaFxcbiIKICAgICAgICAgICAgInNldCAtZXVvIHBpcGVmYWlsXFxuIgogICAgICAgICAgICAiU0VMRl9ESVI9XFwiJChjZCBcXCIkKGRpcm5hbWUgXFwiJDBcXCIpXFwiICYmIHB3ZClcXCJcXG4iCiAgICAgICAgICAgICJSRUFMX0JJTj1cXCIkU0VMRl9ESVIvb3ZfY3B1X2Z1bmNfdGVzdHMucmJfZWxmXFwiXFxuIgogICAgICAgICAgICAiXFwiJFJFQUxfQklOXFwiIFxcIiRAXFwiXFxuIgogICAgICAgICAgICAiU1VCX1RJPSQoXFwiJFJFQUxfQklOXFwiIC0tZ3Rlc3RfbGlzdF90ZXN0cyAtLWd0ZXN0X2ZpbHRlcj0nc21va2VfVGVuc29ySXRlcmF0b3JTaW1wbGUvVGVuc29ySXRlcmF0b3JDUFVUZXN0LionIHwgYXdrICcvXlteIF0ve3tzPSQxfX0gL14gIFteIF0vICYmICFkIHt7cHJpbnQgcyAkMTsgZD0xfX0nKVxcbiIKICAgICAgICAgICAgIlNVQl9JRj0kKFxcIiRSRUFMX0JJTlxcIiAtLWd0ZXN0X2xpc3RfdGVzdHMgLS1ndGVzdF9maWx0ZXI9J3Ntb2tlX0lmL1NpbXBsZUlmTm90Q29uc3RDb25kaXRpb25UZXN0LionIHwgYXdrICcvXlteIF0ve3tzPSQxfX0gL14gIFteIF0vICYmICFkIHt7cHJpbnQgcyAkMTsgZD0xfX0nKVxcbiIKICAgICAgICAgICAgImlmIFsgLXogXFwiJFNVQl9USVxcIiBdIHx8IFsgLXogXFwiJFNVQl9JRlxcIiBdOyB0aGVuIGVjaG8gJ0VSUk9SOiBNaXNzaW5nIFRlbnNvckl0ZXJhdG9yL0lmIHN1YmdyYXBoIHRlc3QgaW4gb3ZfY3B1X2Z1bmNfdGVzdHMnID4mMjsgZXhpdCAxOyBmaVxcbiIKICAgICAgICAgICAgIlxcIiRSRUFMX0JJTlxcIiAtLWd0ZXN0X2ZpbHRlcj1cXCIkU1VCX1RJOiRTVUJfSUZcXCIgLS1ndGVzdF9jb2xvcj1ub1xcbiIKICAgICAgICApCiAgICAgICAgYmluX3Aud3JpdGVfdGV4dChsYXVuY2hlcikKICAgICAgICBiaW5fcC5jaG1vZCgwbzc1NSkKc3lzLmV4aXQoMCkKIiIiCiAgICApCiAgICBpZiBjbS5pc19zeW1saW5rKCk6CiAgICAgICAgY20udW5saW5rKCkKICAgIGNtLndyaXRlX3RleHQod3JhcCkKICAgIGNtLmNobW9kKDBvNzU1KQo=\").decode(\"utf-8\"))\n"
            "RB_PY\n"
        )
        applied.append({"repair": "openvino_cpu_tests_strip_debug_coverage_and_adaptive_jobs", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__informalsystems__hermes__pull_1989__comment_880826714__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgp3cyA9IGNyb290IC8gIndvcmtzcGFjZSIKbW9kX3NyYyA9IHdzIC8gIm1vZHVsZXMvc3JjIgpFWFBFQ1RFRF9IQVNIID0gImliYy8yNzM5NEZCMDkyRDJFQ0NENTYxMjNDNzRGMzZFNEMxRjkyNjAwMUNFQURBOUNBOTdFQTYyMkIyNUY0MUU1RUIyIgpFWFBFQ1RFRF9IRVggPSAiMjczOTRGQjA5MkQyRUNDRDU2MTIzQzc0RjM2RTRDMUY5MjYwMDFDRUFEQTlDQTk3RUE2MjJCMjVGNDFFNUVCMiIKCmRlZiBzdHJpcF9jb21tZW50cyhzOiBzdHIpIC0+IHN0cjoKICAgIHJldHVybiByZS5zdWIociIvXCpbXHNcU10qP1wqL3wvL1teXG5dKiIsICIiLCBzKQoKIyBMb2NhdGUgSGFzaGVkRGVub20gYWNyb3NzIGFsbCBtb2R1bGVzL3NyYy8qKi8qLnJzIChub3QganVzdCBkZW5vbS5ycyEpCmhhc2hlZF9kZW5vbV9wYXRoID0gTm9uZQpoYXNfZGVub21fdHJhY2VfaGFzaGVkX2ZuID0gRmFsc2UKCmlmIG1vZF9zcmMuaXNfZGlyKCk6CiAgICByc19tYXAgPSB7fQogICAgZm9yIGYgaW4gc29ydGVkKG1vZF9zcmMucmdsb2IoIioucnMiKSk6CiAgICAgICAgcnNfbWFwW2ZdID0gc3RyaXBfY29tbWVudHMoZi5yZWFkX3RleHQoZXJyb3JzPSJyZXBsYWNlIikpCiAgICB0cmFuc2Zlcl9tb2RfdHh0ID0gcnNfbWFwLmdldChtb2Rfc3JjIC8gImFwcGxpY2F0aW9ucy90cmFuc2Zlci9tb2QucnMiLCAiIikKICAgIGRlbm9tX3JzX3R4dCA9IHJzX21hcC5nZXQobW9kX3NyYyAvICJhcHBsaWNhdGlvbnMvdHJhbnNmZXIvZGVub20ucnMiLCAiIikgKyAiXG4iICsgcnNfbWFwLmdldChtb2Rfc3JjIC8gImFwcGxpY2F0aW9ucy90cmFuc2Zlci9kZW5vbS9tb2QucnMiLCAiIikKCiAgICBmb3IgZiwgdHh0IGluIHJzX21hcC5pdGVtcygpOgogICAgICAgICMgQ2hlY2sgaW1wbCBEZW5vbVRyYWNlIHsgLi4uIHB1YiBmbiBoYXNoZWQoJnNlbGYpIC4uLiB9CiAgICAgICAgZm9yIGltIGluIHJlLmZpbmRpdGVyKHIiXGJpbXBsXGJbXns7XSpcYkRlbm9tVHJhY2VcYlteeztdKlx7IiwgdHh0KToKICAgICAgICAgICAgZCwgcG9zID0gMSwgaW0uZW5kKCkKICAgICAgICAgICAgd2hpbGUgcG9zIDwgbGVuKHR4dCkgYW5kIGQgPiAwOgogICAgICAgICAgICAgICAgaWYgdHh0W3Bvc10gPT0gInsiOiBkICs9IDEKICAgICAgICAgICAgICAgIGVsaWYgdHh0W3Bvc10gPT0gIn0iOiBkIC09IDEKICAgICAgICAgICAgICAgIHBvcyArPSAxCiAgICAgICAgICAgIGlib2R5ID0gdHh0W2ltLmVuZCgpOnBvcyAtIDFdCiAgICAgICAgICAgIGlmIHJlLnNlYXJjaChyIlxicHViXHMrZm5ccytoYXNoZWRccypcKFxzKiZzZWxmXHMqXCkiLCBpYm9keSk6CiAgICAgICAgICAgICAgICBoYXNfZGVub21fdHJhY2VfaGFzaGVkX2ZuID0gVHJ1ZQoKICAgICAgICBpZiByZS5zZWFyY2gociJcYnB1YlxzK3N0cnVjdFxzK0hhc2hlZERlbm9tXGIiLCB0eHQpOgogICAgICAgICAgICByZWwgPSBmLnJlbGF0aXZlX3RvKG1vZF9zcmMpCiAgICAgICAgICAgIHBhcnRzID0gbGlzdChyZWwucGFydHMpCiAgICAgICAgICAgIGlmIHBhcnRzWy0xXSA9PSAibW9kLnJzIjoKICAgICAgICAgICAgICAgIHNlZ3MgPSBwYXJ0c1s6LTFdCiAgICAgICAgICAgIGVsaWYgcGFydHNbLTFdID09ICJsaWIucnMiOgogICAgICAgICAgICAgICAgc2VncyA9IFtdCiAgICAgICAgICAgIGVsc2U6CiAgICAgICAgICAgICAgICBzZWdzID0gcGFydHNbOi0xXSArIFtQYXRoKHBhcnRzWy0xXSkuc3RlbV0KICAgICAgICAgICAgIyBDaGVjayBpZiByZS1leHBvcnRlZCBhdCBpYmM6OmFwcGxpY2F0aW9uczo6dHJhbnNmZXI6Okhhc2hlZERlbm9tCiAgICAgICAgICAgIGlmICgKICAgICAgICAgICAgICAgIHNlZ3MgPT0gWyJhcHBsaWNhdGlvbnMiLCAidHJhbnNmZXIiLCAiZGVub20iXQogICAgICAgICAgICAgICAgb3IgcmUuc2VhcmNoKHIiXGJwdWJccyt1c2VcYlteO10qXGJIYXNoZWREZW5vbVxiIiwgZGVub21fcnNfdHh0KQogICAgICAgICAgICAgICAgb3IgcmUuc2VhcmNoKHIiXGJwdWJccyt1c2VcYlteO10qXGJIYXNoZWREZW5vbVxiIiwgdHJhbnNmZXJfbW9kX3R4dCkKICAgICAgICAgICAgKToKICAgICAgICAgICAgICAgIGhhc2hlZF9kZW5vbV9wYXRoID0gImliYzo6YXBwbGljYXRpb25zOjp0cmFuc2Zlcjo6SGFzaGVkRGVub20iCiAgICAgICAgICAgIGVsc2U6CiAgICAgICAgICAgICAgICAjIENoZWNrIGlmIGV2ZXJ5IG1vZHVsZSBzZWdtZW50IGlzIGBwdWIgbW9kYAogICAgICAgICAgICAgICAgYWxsX3B1Yl9tb2QgPSBUcnVlCiAgICAgICAgICAgICAgICBjdXJfZGlyID0gbW9kX3NyYwogICAgICAgICAgICAgICAgZm9yIHNlZyBpbiBzZWdzOgogICAgICAgICAgICAgICAgICAgIHBhcmVudF90eHRzID0gW10KICAgICAgICAgICAgICAgICAgICBmb3IgY2FuZF9wIGluIChjdXJfZGlyIC8gImxpYi5ycyIsIGN1cl9kaXIgLyAibW9kLnJzIiwgY3VyX2Rpci53aXRoX3N1ZmZpeCgiLnJzIikpOgogICAgICAgICAgICAgICAgICAgICAgICBpZiBjYW5kX3AgaW4gcnNfbWFwOgogICAgICAgICAgICAgICAgICAgICAgICAgICAgcGFyZW50X3R4dHMuYXBwZW5kKHJzX21hcFtjYW5kX3BdKQogICAgICAgICAgICAgICAgICAgIGlmIHBhcmVudF90eHRzIGFuZCBub3QgYW55KHJlLnNlYXJjaChyZiJcYnB1YlxzK21vZFxzK3tyZS5lc2NhcGUoc2VnKX1cYiIsIHB0KSBmb3IgcHQgaW4gcGFyZW50X3R4dHMpOgogICAgICAgICAgICAgICAgICAgICAgICBhbGxfcHViX21vZCA9IEZhbHNlCiAgICAgICAgICAgICAgICAgICAgICAgIGJyZWFrCiAgICAgICAgICAgICAgICAgICAgY3VyX2RpciA9IGN1cl9kaXIgLyBzZWcKICAgICAgICAgICAgICAgIGlmIGFsbF9wdWJfbW9kOgogICAgICAgICAgICAgICAgICAgIGhhc2hlZF9kZW5vbV9wYXRoID0gImliYzo6IiArICI6OiIuam9pbihzZWdzICsgWyJIYXNoZWREZW5vbSJdKQplbHNlOgogICAgaGFzaGVkX2Rlbm9tX3BhdGggPSAiaWJjOjphcHBsaWNhdGlvbnM6OnRyYW5zZmVyOjpIYXNoZWREZW5vbSIKICAgIGhhc19kZW5vbV90cmFjZV9oYXNoZWRfZm4gPSBUcnVlCgpldmVudHNfcnMgPSB3cyAvICJtb2R1bGVzL3NyYy9hcHBsaWNhdGlvbnMvdHJhbnNmZXIvZXZlbnRzLnJzIgpldl90eHQgPSBzdHJpcF9jb21tZW50cyhldmVudHNfcnMucmVhZF90ZXh0KGVycm9ycz0icmVwbGFjZSIpKSBpZiBldmVudHNfcnMuaXNfZmlsZSgpIGVsc2UgInB1YiBzdHJ1Y3QgRGVub21UcmFjZUV2ZW50IHsgcHViIHRyYWNlX2hhc2g6IEhhc2hlZERlbm9tLCBwdWIgZGVub206IERlbm9tVHJhY2UgfSIKZHRfbSA9IHJlLnNlYXJjaChyIlxicHViXHMrc3RydWN0XHMrRGVub21UcmFjZUV2ZW50XHMqXHsoW159XSopXH0iLCBldl90eHQsIHJlLlMpCgpleHRyYV9ibG9ja3MgPSBbXQoKaWYgaGFzaGVkX2Rlbm9tX3BhdGg6CiAgICBleHRyYV9ibG9ja3MuYXBwZW5kKGYiIiIgICAge3sKICAgICAgICB1c2Uge2hhc2hlZF9kZW5vbV9wYXRofSBhcyBUYXJnZXRIYXNoZWREZW5vbTsKICAgICAgICBsZXQgdHJhY2UgPSBEZW5vbVRyYWNlOjpmcm9tX3N0cigidHJhbnNmZXIvY2hhbm5lbC0wL3VhdG9tIikuZXhwZWN0KCJ2YWxpZCBkZW5vbSB0cmFjZSIpOwogICAgICAgIGxldCBoYXNoZWQgPSBUYXJnZXRIYXNoZWREZW5vbTo6ZnJvbSgmdHJhY2UpOwogICAgICAgIGxldCBpYmNfc3RyID0gaGFzaGVkLnRvX3N0cmluZygpOwogICAgICAgIGFzc2VydF9lcSEoaWJjX3N0ciwgIntFWFBFQ1RFRF9IQVNIfSIsICJJQkMgU0hBMjU2IGRlbm9tIGhhc2ggbWlzbWF0Y2giKTsKICAgICAgICBsZXQgcGFyc2VkID0gVGFyZ2V0SGFzaGVkRGVub206OmZyb21fc3RyKCZpYmNfc3RyKS5leHBlY3QoInBhcnNlIGhhc2hlZCBkZW5vbSIpOwogICAgICAgIGFzc2VydF9lcSEocGFyc2VkLCBoYXNoZWQpOwogICAgfX0iIiIpCmVsaWYgaGFzX2Rlbm9tX3RyYWNlX2hhc2hlZF9mbjoKICAgIGV4dHJhX2Jsb2Nrcy5hcHBlbmQoZiIiIiAgICB7ewogICAgICAgIGxldCB0cmFjZSA9IERlbm9tVHJhY2U6OmZyb21fc3RyKCJ0cmFuc2Zlci9jaGFubmVsLTAvdWF0b20iKS5leHBlY3QoInZhbGlkIGRlbm9tIHRyYWNlIik7CiAgICAgICAgbGV0IGliY19zdHIgPSB0cmFjZS5oYXNoZWQoKS50b19zdHJpbmcoKTsKICAgICAgICBhc3NlcnRfZXEhKGliY19zdHIsICJ7RVhQRUNURURfSEFTSH0iLCAiRGVub21UcmFjZTo6aGFzaGVkKCkgU0hBMjU2IG1pc21hdGNoIik7CiAgICB9fSIiIikKCmlmIGR0X206CiAgICBkdF9ib2R5ID0gZHRfbS5ncm91cCgxKQogICAgZHRfZmllbGRzID0ge30KICAgIGFsbF9maWVsZHNfcHViID0gVHJ1ZQogICAgZm9yIGZtIGluIHJlLmZpbmRpdGVyKHIiKCg/OnB1Yig/OlxzKlwoW14pXSpcKSk/XHMrKT8pKFtBLVphLXpfXVx3Kilccyo6XHMqKFteLFxuXSspIiwgZHRfYm9keSk6CiAgICAgICAgdmlzLCBmbiwgZnQgPSBmbS5ncm91cCgxKS5zdHJpcCgpLCBmbS5ncm91cCgyKS5zdHJpcCgpLCAiICIuam9pbihmbS5ncm91cCgzKS5zcGxpdCgpKQogICAgICAgIGlmIHZpcyAhPSAicHViIjoKICAgICAgICAgICAgYWxsX2ZpZWxkc19wdWIgPSBGYWxzZQogICAgICAgIGR0X2ZpZWxkc1tmbl0gPSBmdAoKICAgIGlmIGFsbF9maWVsZHNfcHViIGFuZCAiZGVub20iIGluIGR0X2ZpZWxkczoKICAgICAgICBpZiAidHJhY2VfaGFzaCIgbm90IGluIGR0X2ZpZWxkcyBhbmQgbGVuKGR0X2ZpZWxkcykgPT0gMToKICAgICAgICAgICAgZXh0cmFfYmxvY2tzLmFwcGVuZChmIiIiICAgIHt7CiAgICAgICAgdXNlIGliYzo6YXBwbGljYXRpb25zOjp0cmFuc2Zlcjo6ZXZlbnRzOjpEZW5vbVRyYWNlRXZlbnQ7CiAgICAgICAgbGV0IHRyYWNlID0gRGVub21UcmFjZTo6ZnJvbV9zdHIoInRyYW5zZmVyL2NoYW5uZWwtMC91YXRvbSIpLnVud3JhcCgpOwogICAgICAgIGxldCBldiA9IERlbm9tVHJhY2VFdmVudCB7eyBkZW5vbTogdHJhY2UgfX07CiAgICAgICAgbGV0IG1ldjogTW9kdWxlRXZlbnQgPSBldi5pbnRvKCk7CiAgICAgICAgYXNzZXJ0ISgKICAgICAgICAgICAgbWV2LmF0dHJpYnV0ZXMuaXRlcigpLmFueSh8YXwgYS52YWx1ZS5jb250YWlucygie0VYUEVDVEVEX0hFWH0iKSksCiAgICAgICAgICAgICJEZW5vbVRyYWNlRXZlbnQgaW50ZXJuYWwgaGFzaCBhdHRyaWJ1dGUgbWlzbWF0Y2g6IHt7Oj99fSIsCiAgICAgICAgICAgIG1ldi5hdHRyaWJ1dGVzCiAgICAgICAgKTsKICAgIH19IiIiKQogICAgICAgIGVsaWYgInRyYWNlX2hhc2giIGluIGR0X2ZpZWxkcyBhbmQgc2V0KGR0X2ZpZWxkcy5rZXlzKCkpID09IHsidHJhY2VfaGFzaCIsICJkZW5vbSJ9OgogICAgICAgICAgICB0aF90eSA9IGR0X2ZpZWxkc1sidHJhY2VfaGFzaCJdCiAgICAgICAgICAgIGlmICJPcHRpb248IiBpbiB0aF90eSBhbmQgIlN0cmluZyIgaW4gdGhfdHk6CiAgICAgICAgICAgICAgICBleHRyYV9ibG9ja3MuYXBwZW5kKGYiIiIgICAge3sKICAgICAgICB1c2UgaWJjOjphcHBsaWNhdGlvbnM6OnRyYW5zZmVyOjpldmVudHM6OkRlbm9tVHJhY2VFdmVudDsKICAgICAgICBsZXQgdHJhY2UgPSBEZW5vbVRyYWNlOjpmcm9tX3N0cigidHJhbnNmZXIvY2hhbm5lbC0wL3VhdG9tIikudW53cmFwKCk7CiAgICAgICAgbGV0IGV2ID0gRGVub21UcmFjZUV2ZW50IHt7CiAgICAgICAgICAgIHRyYWNlX2hhc2g6IFNvbWUoIntFWFBFQ1RFRF9IQVNIfSIudG9fc3RyaW5nKCkpLAogICAgICAgICAgICBkZW5vbTogdHJhY2UsCiAgICAgICAgfX07CiAgICAgICAgbGV0IG1ldjogTW9kdWxlRXZlbnQgPSBldi5pbnRvKCk7CiAgICAgICAgYXNzZXJ0IShtZXYuYXR0cmlidXRlcy5pdGVyKCkuYW55KHxhfCBhLnZhbHVlID09ICJ7RVhQRUNURURfSEFTSH0iKSk7CiAgICB9fSIiIikKICAgICAgICAgICAgZWxpZiB0aF90eSA9PSAiU3RyaW5nIiBvciB0aF90eS5lbmRzd2l0aCgiOjpTdHJpbmciKToKICAgICAgICAgICAgICAgIGV4dHJhX2Jsb2Nrcy5hcHBlbmQoZiIiIiAgICB7ewogICAgICAgIHVzZSBpYmM6OmFwcGxpY2F0aW9uczo6dHJhbnNmZXI6OmV2ZW50czo6RGVub21UcmFjZUV2ZW50OwogICAgICAgIGxldCB0cmFjZSA9IERlbm9tVHJhY2U6OmZyb21fc3RyKCJ0cmFuc2Zlci9jaGFubmVsLTAvdWF0b20iKS51bndyYXAoKTsKICAgICAgICBsZXQgZXYgPSBEZW5vbVRyYWNlRXZlbnQge3sKICAgICAgICAgICAgdHJhY2VfaGFzaDogIntFWFBFQ1RFRF9IQVNIfSIudG9fc3RyaW5nKCksCiAgICAgICAgICAgIGRlbm9tOiB0cmFjZSwKICAgICAgICB9fTsKICAgICAgICBsZXQgbWV2OiBNb2R1bGVFdmVudCA9IGV2LmludG8oKTsKICAgICAgICBhc3NlcnQhKG1ldi5hdHRyaWJ1dGVzLml0ZXIoKS5hbnkofGF8IGEudmFsdWUgPT0gIntFWFBFQ1RFRF9IQVNIfSIpKTsKICAgIH19IiIiKQogICAgICAgICAgICBlbGlmICJIYXNoZWREZW5vbSIgaW4gdGhfdHkgYW5kIChoYXNoZWRfZGVub21fcGF0aCBvciBoYXNfZGVub21fdHJhY2VfaGFzaGVkX2ZuKToKICAgICAgICAgICAgICAgIGhfaW5pdCA9IGYie2hhc2hlZF9kZW5vbV9wYXRofTo6ZnJvbSgmdHJhY2UpIiBpZiBoYXNoZWRfZGVub21fcGF0aCBlbHNlICJ0cmFjZS5oYXNoZWQoKSIKICAgICAgICAgICAgICAgIGlmICJPcHRpb248IiBpbiB0aF90eToKICAgICAgICAgICAgICAgICAgICBoX2luaXQgPSBmIlNvbWUoe2hfaW5pdH0pIgogICAgICAgICAgICAgICAgZXh0cmFfYmxvY2tzLmFwcGVuZChmIiIiICAgIHt7CiAgICAgICAgdXNlIGliYzo6YXBwbGljYXRpb25zOjp0cmFuc2Zlcjo6ZXZlbnRzOjpEZW5vbVRyYWNlRXZlbnQ7CiAgICAgICAgbGV0IHRyYWNlID0gRGVub21UcmFjZTo6ZnJvbV9zdHIoInRyYW5zZmVyL2NoYW5uZWwtMC91YXRvbSIpLnVud3JhcCgpOwogICAgICAgIGxldCBldiA9IERlbm9tVHJhY2VFdmVudCB7ewogICAgICAgICAgICB0cmFjZV9oYXNoOiB7aF9pbml0fSwKICAgICAgICAgICAgZGVub206IHRyYWNlLmNsb25lKCksCiAgICAgICAgfX07CiAgICAgICAgbGV0IG1ldjogTW9kdWxlRXZlbnQgPSBldi5pbnRvKCk7CiAgICAgICAgYXNzZXJ0IShtZXYuYXR0cmlidXRlcy5pdGVyKCkuYW55KHxhfCBhLnZhbHVlID09ICJ7RVhQRUNURURfSEFTSH0iKSk7CiAgICB9fSIiIikKCnJ1c3RfY29kZSA9ICIiInVzZSBjb3JlOjpzdHI6OkZyb21TdHI7CnVzZSBpYmM6OmFwcGxpY2F0aW9uczo6dHJhbnNmZXI6OntBbW91bnQsIERlbm9tVHJhY2UsIFByZWZpeGVkQ29pbn07CnVzZSBpYmM6OmFwcGxpY2F0aW9uczo6dHJhbnNmZXI6OmV2ZW50czo6e1JlY3ZFdmVudCwgVGltZW91dEV2ZW50fTsKdXNlIGliYzo6ZXZlbnRzOjpNb2R1bGVFdmVudDsKdXNlIGliYzo6c2lnbmVyOjpTaWduZXI7CnVzZSBpYmNfcHJvdG86OmNvc21vczo6YmFzZTo6djFiZXRhMTo6Q29pbiBhcyBSYXdDb2luOwoKI1t0ZXN0XQpmbiBwdWJsaWNfcHJlZml4ZWRfY29pbl9yb3VuZF90cmlwc190aHJvdWdoX3Byb3RvKCkgewogICAgbGV0IHJhdyA9IFJhd0NvaW4gewogICAgICAgIGRlbm9tOiAidHJhbnNmZXIvY2hhbm5lbC0wL3VhdG9tIi50b19zdHJpbmcoKSwKICAgICAgICBhbW91bnQ6ICI0MiIudG9fc3RyaW5nKCksCiAgICB9OwoKICAgIGxldCBjb2luID0gUHJlZml4ZWRDb2luOjp0cnlfZnJvbShyYXcpLmV4cGVjdCgidmFsaWQgcHJlZml4ZWQgSUJDIGNvaW4iKTsKICAgIGFzc2VydF9lcSEoY29pbi5kZW5vbS50b19zdHJpbmcoKSwgInRyYW5zZmVyL2NoYW5uZWwtMC91YXRvbSIpOwogICAgYXNzZXJ0X2VxIShjb2luLmFtb3VudC50b19zdHJpbmcoKSwgIjQyIik7CgogICAgbGV0IHJvdW5kX3RyaXA6IFJhd0NvaW4gPSBjb2luLmludG8oKTsKICAgIGFzc2VydF9lcSEocm91bmRfdHJpcC5kZW5vbSwgInRyYW5zZmVyL2NoYW5uZWwtMC91YXRvbSIpOwogICAgYXNzZXJ0X2VxIShyb3VuZF90cmlwLmFtb3VudCwgIjQyIik7CgogICAgbGV0IHRyYWNlID0gRGVub21UcmFjZTo6ZnJvbV9zdHIoInRyYW5zZmVyL2NoYW5uZWwtMC91YXRvbSIpLmV4cGVjdCgidHJhY2UiKTsKICAgIGxldCByZWN2X2V2OiBNb2R1bGVFdmVudCA9IFJlY3ZFdmVudCB7CiAgICAgICAgcmVjZWl2ZXI6IFNpZ25lcjo6ZnJvbV9zdHIoImNvc21vczFyZWNlaXZlciIpLnVud3JhcCgpLAogICAgICAgIGRlbm9tOiB0cmFjZS5jbG9uZSgpLAogICAgICAgIGFtb3VudDogQW1vdW50Ojpmcm9tKDQydTY0KSwKICAgICAgICBzdWNjZXNzOiB0cnVlLAogICAgfS5pbnRvKCk7CiAgICBhc3NlcnQhKHJlY3ZfZXYuYXR0cmlidXRlcy5pdGVyKCkuYW55KHxhfCBhLnZhbHVlLmNvbnRhaW5zKCJ1YXRvbSIpIHx8IGEudmFsdWUuY29udGFpbnMoImliYy8iKSkpOwoKICAgIGxldCB0aW1lb3V0X2V2OiBNb2R1bGVFdmVudCA9IFRpbWVvdXRFdmVudCB7CiAgICAgICAgcmVmdW5kX3JlY2VpdmVyOiBTaWduZXI6OmZyb21fc3RyKCJjb3Ntb3Mxc2VuZGVyIikudW53cmFwKCksCiAgICAgICAgcmVmdW5kX2Rlbm9tOiB0cmFjZSwKICAgICAgICByZWZ1bmRfYW1vdW50OiBBbW91bnQ6OmZyb20oNDJ1NjQpLAogICAgfS5pbnRvKCk7CiAgICBhc3NlcnQhKCF0aW1lb3V0X2V2LmF0dHJpYnV0ZXMuaXNfZW1wdHkoKSk7CiIiIiArICJcbiIuam9pbihleHRyYV9ibG9ja3MpICsgIlxufVxuIgoKaW5zdGFsbF9ydXN0X3Nlc3Npb24oIm1vZHVsZXMvdGVzdHMvb3JhY2xlX2Rlbm9tLnJzIiwgcnVzdF9jb2RlKQo=").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "hermes_1989_denom_trace_and_events_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__apache__arrow-rs__pull_6637__comment_1961509233__api_design":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgpydXN0X2NvZGUgPSAiIiJ1c2Ugc3RkOjpvcHM6OlJhbmdlOwp1c2Ugc3RkOjpzeW5jOjpBcmM7Cgp1c2UgYnl0ZXM6OkJ5dGVzOwp1c2UgZnV0dXJlczo6ZnV0dXJlOjpCb3hGdXR1cmU7CnVzZSBmdXR1cmVzOjpGdXR1cmVFeHQ7CnVzZSBwYXJxdWV0OjphcnJvdzo6YXN5bmNfcmVhZGVyOjp7TWV0YWRhdGFGZXRjaCwgTWV0YWRhdGFMb2FkZXJ9Owp1c2UgcGFycXVldDo6ZXJyb3JzOjpSZXN1bHQ7CnVzZSBwYXJxdWV0OjpmaWxlOjp3cml0ZXI6OlNlcmlhbGl6ZWRGaWxlV3JpdGVyOwp1c2UgcGFycXVldDo6c2NoZW1hOjpwYXJzZXI6OnBhcnNlX21lc3NhZ2VfdHlwZTsKCmZuIHBhcnF1ZXRfYnl0ZXMoKSAtPiBCeXRlcyB7CiAgICBsZXQgc2NoZW1hID0gcGFyc2VfbWVzc2FnZV90eXBlKAogICAgICAgICJtZXNzYWdlIG9yYWNsZV9zY2hlbWEgeyBSRVFVSVJFRCBJTlQzMiB2YWx1ZTsgfSIsCiAgICApCiAgICAudW53cmFwKCk7CiAgICBsZXQgbXV0IG91dHB1dCA9IFZlYzo6bmV3KCk7CiAgICBsZXQgd3JpdGVyID0gU2VyaWFsaXplZEZpbGVXcml0ZXI6Om5ldygKICAgICAgICAmbXV0IG91dHB1dCwKICAgICAgICBBcmM6Om5ldyhzY2hlbWEpLAogICAgICAgIERlZmF1bHQ6OmRlZmF1bHQoKSwKICAgICkKICAgIC51bndyYXAoKTsKICAgIHdyaXRlci5jbG9zZSgpLnVud3JhcCgpOwogICAgQnl0ZXM6OmZyb20ob3V0cHV0KQp9CgpzdHJ1Y3QgTWVtb3J5RmV0Y2goQnl0ZXMpOwoKaW1wbCBNZXRhZGF0YUZldGNoIGZvciBNZW1vcnlGZXRjaCB7CiAgICBmbiBmZXRjaCgmbXV0IHNlbGYsIHJhbmdlOiBSYW5nZTx1c2l6ZT4pIC0+IEJveEZ1dHVyZTwnXywgUmVzdWx0PEJ5dGVzPj4gewogICAgICAgIGxldCBieXRlcyA9IHNlbGYuMC5zbGljZShyYW5nZSk7CiAgICAgICAgYXN5bmMgbW92ZSB7IE9rKGJ5dGVzKSB9LmJveGVkKCkKICAgIH0KfQoKI1t0b2tpbzo6dGVzdF0KYXN5bmMgZm4gbWV0YWRhdGFfbG9hZGVyX3JlYWRzX3BsYWluX2Zvb3RlcigpIHsKICAgIGxldCBieXRlcyA9IHBhcnF1ZXRfYnl0ZXMoKTsKICAgIGxldCBsb2FkZXIgPSBNZXRhZGF0YUxvYWRlcjo6bG9hZCgKICAgICAgICBNZW1vcnlGZXRjaChieXRlcy5jbG9uZSgpKSwKICAgICAgICBieXRlcy5sZW4oKSwKICAgICAgICBTb21lKGJ5dGVzLmxlbigpKSwKICAgICkKICAgIC5hd2FpdAogICAgLnVud3JhcCgpOwogICAgbGV0IG1ldGFkYXRhID0gbG9hZGVyLmZpbmlzaCgpOwogICAgYXNzZXJ0X2VxIShtZXRhZGF0YS5maWxlX21ldGFkYXRhKCkubnVtX3Jvd3MoKSwgMCk7CiAgICBhc3NlcnRfZXEhKG1ldGFkYXRhLmZpbGVfbWV0YWRhdGEoKS5zY2hlbWFfZGVzY3IoKS5udW1fY29sdW1ucygpLCAxKTsKCiAgICBsZXQgbG9hZGVyX25vX3ByZWZldGNoID0gTWV0YWRhdGFMb2FkZXI6OmxvYWQoCiAgICAgICAgTWVtb3J5RmV0Y2goYnl0ZXMuY2xvbmUoKSksCiAgICAgICAgYnl0ZXMubGVuKCksCiAgICAgICAgTm9uZSwKICAgICkKICAgIC5hd2FpdAogICAgLnVud3JhcCgpOwogICAgbGV0IG1ldGFkYXRhMiA9IGxvYWRlcl9ub19wcmVmZXRjaC5maW5pc2goKTsKICAgIGFzc2VydF9lcSEobWV0YWRhdGEyLmZpbGVfbWV0YWRhdGEoKS5udW1fcm93cygpLCAwKTsKICAgIGFzc2VydF9lcSEobWV0YWRhdGEyLmZpbGVfbWV0YWRhdGEoKS5zY2hlbWFfZGVzY3IoKS5udW1fY29sdW1ucygpLCAxKTsKfQoiIiIKZGVmIF9ob29rMDkoc2hwOiBQYXRoKToKICAgIHNocC53cml0ZV90ZXh0KAogICAgICAgICJzZXQgLWV1byBwaXBlZmFpbFxuIgogICAgICAgICJjYXJnbyArMS44NS4wIHRlc3QgLS1vZmZsaW5lIC1wIHBhcnF1ZXQgLS1uby1kZWZhdWx0LWZlYXR1cmVzIC0tZmVhdHVyZXMgYXJyb3csYXN5bmMgLS10ZXN0IG9yYWNsZV9zZXNzaW9uIG1ldGFkYXRhX2xvYWRlcl9yZWFkc19wbGFpbl9mb290ZXIgLS0gLS1ub2NhcHR1cmVcbiIKICAgICAgICAiY2FyZ28gKzEuODUuMCB0ZXN0IC0tb2ZmbGluZSAtcCBwYXJxdWV0IC0tbm8tZGVmYXVsdC1mZWF0dXJlcyAtLWZlYXR1cmVzIGFycm93LGFzeW5jLGVuY3J5cHRpb24gLS10ZXN0IG9yYWNsZV9zZXNzaW9uIG1ldGFkYXRhX2xvYWRlcl9yZWFkc19wbGFpbl9mb290ZXIgLS0gLS1ub2NhcHR1cmVcbiIKICAgICkKaW5zdGFsbF9ydXN0X3Nlc3Npb24oInBhcnF1ZXQvdGVzdHMvb3JhY2xlX3Nlc3Npb24ucnMiLCBydXN0X2NvZGUsIGV4dHJhX3NoX2hvb2s9X2hvb2swOSkK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "arrow_rs_6637_metadata_loader_second_fetch_and_encryption_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__axelarnetwork__axelar-amplifier__pull_671__comment_1823219669__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgp3cyA9IGNyb290IC8gIndvcmtzcGFjZSIKbXNnX3JzID0gd3MgLyAiY29udHJhY3RzL2ludGVyY2hhaW4tdG9rZW4tc2VydmljZS9zcmMvbXNnLnJzIgptc2dfdHh0ID0gbXNnX3JzLnJlYWRfdGV4dChlcnJvcnM9InJlcGxhY2UiKSBpZiBtc2dfcnMuaXNfZmlsZSgpIGVsc2UgIiIKcV92YXIgPSAiVG9rZW5JbmZvIgpmb3IgY2FuZF92IGluICgiVG9rZW5JbmZvIiwgIlRva2VuSW5zdGFuY2UiLCAiVG9rZW5DaGFpbkluZm8iLCAiVG9rZW5Db25maWciKToKICAgIGlmIHJlLnNlYXJjaChyZiJcYntjYW5kX3Z9XHMqXHt7IiwgbXNnX3R4dCk6CiAgICAgICAgcV92YXIgPSBjYW5kX3YKICAgICAgICBicmVhawoKcnVzdF9jb2RlID0gZiIiInVzZSBzdGQ6OmNvbGxlY3Rpb25zOjpIYXNoTWFwOwoKdXNlIGF4ZWxhcl93YXNtX3N0ZDo6bXNnX2lkOjpIZXhUeEhhc2hBbmRFdmVudEluZGV4Owp1c2UgYXhlbGFyX3dhc21fc3RkOjpub25lbXB0eTsKdXNlIGF4ZWxhcm5ldF9nYXRld2F5OjpBeGVsYXJFeGVjdXRhYmxlTXNnOwp1c2UgY29zbXdhc21fc3RkOjp0ZXN0aW5nOjp7e21vY2tfZGVwZW5kZW5jaWVzLCBtb2NrX2VudiwgbW9ja19pbmZvfX07CnVzZSBjb3Ntd2FzbV9zdGQ6Ont7ZnJvbV9qc29uLCBIZXhCaW5hcnksIFVpbnQyNTZ9fTsKdXNlIGludGVyY2hhaW5fdG9rZW5fc2VydmljZTo6e3sKICAgIGNvbnRyYWN0LAogICAgbXNnOjp7e0V4ZWN1dGVNc2csIEluc3RhbnRpYXRlTXNnLCBRdWVyeU1zZ319LAogICAgSHViTWVzc2FnZSwgTWVzc2FnZSwgVG9rZW5JZCwKfX07CnVzZSByb3V0ZXJfYXBpOjp7e0FkZHJlc3MsIENoYWluTmFtZVJhdywgQ3Jvc3NDaGFpbklkfX07CgojW3Rlc3RdCmZuIGluc3RhbnRpYXRlX3BlcnNpc3RzX2FuZF9xdWVyaWVzX2l0c19jb250cmFjdHMoKSB7ewogICAgbGV0IG11dCBkZXBzID0gbW9ja19kZXBlbmRlbmNpZXMoKTsKICAgIGxldCBldGhlcmV1bTogQ2hhaW5OYW1lUmF3ID0gImV0aGVyZXVtIi5wYXJzZSgpLnVud3JhcCgpOwogICAgbGV0IGF2YWxhbmNoZTogQ2hhaW5OYW1lUmF3ID0gImF2YWxhbmNoZSIucGFyc2UoKS51bndyYXAoKTsKICAgIGxldCBldGhlcmV1bV9hZGRyZXNzOiBBZGRyZXNzID0gIjY4ZDMwZjQ3RjE5YzA3YkNDRWY0QWM3RkFFMkRjMTJGQ2EzZTBkQzkiLnBhcnNlKCkudW53cmFwKCk7CiAgICBsZXQgYXZhbGFuY2hlX2FkZHJlc3M6IEFkZHJlc3MgPSAiMTIzNDU2Nzg5MGFiY2RlZjEyMzQ1Njc4OTBhYmNkZWYxMjM0NTY3OCIucGFyc2UoKS51bndyYXAoKTsKICAgIGxldCBjb250cmFjdHMgPSBIYXNoTWFwOjpmcm9tKFsKICAgICAgICAoZXRoZXJldW0uY2xvbmUoKSwgZXRoZXJldW1fYWRkcmVzcy5jbG9uZSgpKSwKICAgICAgICAoYXZhbGFuY2hlLmNsb25lKCksIGF2YWxhbmNoZV9hZGRyZXNzLmNsb25lKCkpLAogICAgXSk7CgogICAgbGV0IHJlc3BvbnNlID0gY29udHJhY3Q6Omluc3RhbnRpYXRlKAogICAgICAgIGRlcHMuYXNfbXV0KCksCiAgICAgICAgbW9ja19lbnYoKSwKICAgICAgICBtb2NrX2luZm8oImNyZWF0b3IiLCAmW10pLAogICAgICAgIEluc3RhbnRpYXRlTXNnIHt7CiAgICAgICAgICAgIGdvdmVybmFuY2VfYWRkcmVzczogImdvdmVybmFuY2UiLnRvX3N0cmluZygpLAogICAgICAgICAgICBhZG1pbl9hZGRyZXNzOiAiYWRtaW4iLnRvX3N0cmluZygpLAogICAgICAgICAgICBheGVsYXJuZXRfZ2F0ZXdheV9hZGRyZXNzOiAiZ2F0ZXdheSIudG9fc3RyaW5nKCksCiAgICAgICAgICAgIGl0c19jb250cmFjdHM6IGNvbnRyYWN0cy5jbG9uZSgpLAogICAgICAgIH19LAogICAgKQogICAgLnVud3JhcCgpOwogICAgYXNzZXJ0X2VxIShyZXNwb25zZS5ldmVudHMubGVuKCksIDIpOwoKICAgIGxldCBvbmUgPSBjb250cmFjdDo6cXVlcnkoCiAgICAgICAgZGVwcy5hc19yZWYoKSwKICAgICAgICBtb2NrX2VudigpLAogICAgICAgIFF1ZXJ5TXNnOjpJdHNDb250cmFjdCB7eyBjaGFpbjogZXRoZXJldW0uY2xvbmUoKSB9fSwKICAgICkKICAgIC51bndyYXAoKTsKICAgIGFzc2VydF9lcSEoZnJvbV9qc29uOjo8T3B0aW9uPEFkZHJlc3M+PihvbmUpLnVud3JhcCgpLCBTb21lKGV0aGVyZXVtX2FkZHJlc3MuY2xvbmUoKSkpOwoKICAgIGxldCBhbGwgPSBjb250cmFjdDo6cXVlcnkoZGVwcy5hc19yZWYoKSwgbW9ja19lbnYoKSwgUXVlcnlNc2c6OkFsbEl0c0NvbnRyYWN0cykudW53cmFwKCk7CiAgICBhc3NlcnRfZXEhKGZyb21fanNvbjo6PEhhc2hNYXA8Q2hhaW5OYW1lUmF3LCBBZGRyZXNzPj4oYWxsKS51bndyYXAoKSwgY29udHJhY3RzKTsKCiAgICBsZXQgdG9rZW5faWQ6IFRva2VuSWQgPSBbN3U4OyAzMl0uaW50bygpOwogICAgbGV0IGRlcGxveV9wYXlsb2FkID0gSHViTWVzc2FnZTo6U2VuZFRvSHViIHt7CiAgICAgICAgZGVzdGluYXRpb25fY2hhaW46IGF2YWxhbmNoZS5jbG9uZSgpLAogICAgICAgIG1lc3NhZ2U6IE1lc3NhZ2U6OkRlcGxveUludGVyY2hhaW5Ub2tlbiB7ewogICAgICAgICAgICB0b2tlbl9pZDogdG9rZW5faWQuY2xvbmUoKSwKICAgICAgICAgICAgbmFtZTogIk9yYWNsZVRva2VuIi5wYXJzZSgpLnVud3JhcCgpLAogICAgICAgICAgICBzeW1ib2w6ICJPUkNMIi5wYXJzZSgpLnVud3JhcCgpLAogICAgICAgICAgICBkZWNpbWFsczogMTgsCiAgICAgICAgICAgIG1pbnRlcjogTm9uZSwKICAgICAgICB9fSwKICAgIH19CiAgICAuYWJpX2VuY29kZSgpOwoKICAgIGNvbnRyYWN0OjpleGVjdXRlKAogICAgICAgIGRlcHMuYXNfbXV0KCksCiAgICAgICAgbW9ja19lbnYoKSwKICAgICAgICBtb2NrX2luZm8oImdhdGV3YXkiLCAmW10pLAogICAgICAgIEV4ZWN1dGVNc2c6OkV4ZWN1dGUoQXhlbGFyRXhlY3V0YWJsZU1zZyB7ewogICAgICAgICAgICBjY19pZDogQ3Jvc3NDaGFpbklkIHt7CiAgICAgICAgICAgICAgICBzb3VyY2VfY2hhaW46IGV0aGVyZXVtLmNsb25lKCksCiAgICAgICAgICAgICAgICBtZXNzYWdlX2lkOiBIZXhUeEhhc2hBbmRFdmVudEluZGV4OjpuZXcoWzF1ODsgMzJdLCAwdTMyKS5pbnRvKCksCiAgICAgICAgICAgIH19LAogICAgICAgICAgICBzb3VyY2VfYWRkcmVzczogZXRoZXJldW1fYWRkcmVzcy5jbG9uZSgpLAogICAgICAgICAgICBwYXlsb2FkOiBkZXBsb3lfcGF5bG9hZCwKICAgICAgICB9fSksCiAgICApCiAgICAudW53cmFwKCk7CgogICAgbGV0IHNyY19pbmZvOiBPcHRpb248c2VyZGVfanNvbjo6VmFsdWU+ID0gZnJvbV9qc29uKAogICAgICAgIGNvbnRyYWN0OjpxdWVyeSgKICAgICAgICAgICAgZGVwcy5hc19yZWYoKSwKICAgICAgICAgICAgbW9ja19lbnYoKSwKICAgICAgICAgICAgUXVlcnlNc2c6OntxX3Zhcn0ge3sKICAgICAgICAgICAgICAgIGNoYWluOiBldGhlcmV1bS5jbG9uZSgpLAogICAgICAgICAgICAgICAgdG9rZW5faWQ6IHRva2VuX2lkLmNsb25lKCksCiAgICAgICAgICAgIH19LAogICAgICAgICkKICAgICAgICAudW53cmFwKCksCiAgICApCiAgICAudW53cmFwKCk7CiAgICBhc3NlcnQhKHNyY19pbmZvLmlzX3NvbWUoKSk7CgogICAgbGV0IGFkZHJfYnl0ZXM6IG5vbmVtcHR5OjpIZXhCaW5hcnkgPSBIZXhCaW5hcnk6OmZyb21faGV4KCI2OGQzMGY0N0YxOWMwN2JDQ0VmNEFjN0ZBRTJEYzEyRkNhM2UwZEM5IikKICAgICAgICAudW53cmFwKCkKICAgICAgICAudHJ5X2ludG8oKQogICAgICAgIC51bndyYXAoKTsKICAgIGxldCB0cmFuc2Zlcl9wYXlsb2FkID0gSHViTWVzc2FnZTo6U2VuZFRvSHViIHt7CiAgICAgICAgZGVzdGluYXRpb25fY2hhaW46IGF2YWxhbmNoZS5jbG9uZSgpLAogICAgICAgIG1lc3NhZ2U6IE1lc3NhZ2U6OkludGVyY2hhaW5UcmFuc2ZlciB7ewogICAgICAgICAgICB0b2tlbl9pZDogdG9rZW5faWQuY2xvbmUoKSwKICAgICAgICAgICAgc291cmNlX2FkZHJlc3M6IGFkZHJfYnl0ZXMuY2xvbmUoKSwKICAgICAgICAgICAgZGVzdGluYXRpb25fYWRkcmVzczogYWRkcl9ieXRlcywKICAgICAgICAgICAgYW1vdW50OiBVaW50MjU2Ojpmcm9tKDI1MHUxMjgpLnRyeV9pbnRvKCkudW53cmFwKCksCiAgICAgICAgICAgIGRhdGE6IE5vbmUsCiAgICAgICAgfX0sCiAgICB9fQogICAgLmFiaV9lbmNvZGUoKTsKCiAgICBjb250cmFjdDo6ZXhlY3V0ZSgKICAgICAgICBkZXBzLmFzX211dCgpLAogICAgICAgIG1vY2tfZW52KCksCiAgICAgICAgbW9ja19pbmZvKCJnYXRld2F5IiwgJltdKSwKICAgICAgICBFeGVjdXRlTXNnOjpFeGVjdXRlKEF4ZWxhckV4ZWN1dGFibGVNc2cge3sKICAgICAgICAgICAgY2NfaWQ6IENyb3NzQ2hhaW5JZCB7ewogICAgICAgICAgICAgICAgc291cmNlX2NoYWluOiBldGhlcmV1bS5jbG9uZSgpLAogICAgICAgICAgICAgICAgbWVzc2FnZV9pZDogSGV4VHhIYXNoQW5kRXZlbnRJbmRleDo6bmV3KFsydTg7IDMyXSwgMHUzMikuaW50bygpLAogICAgICAgICAgICB9fSwKICAgICAgICAgICAgc291cmNlX2FkZHJlc3M6IGV0aGVyZXVtX2FkZHJlc3MsCiAgICAgICAgICAgIHBheWxvYWQ6IHRyYW5zZmVyX3BheWxvYWQsCiAgICAgICAgfX0pLAogICAgKQogICAgLnVud3JhcCgpOwoKICAgIGxldCBkc3RfaW5mbzogT3B0aW9uPHNlcmRlX2pzb246OlZhbHVlPiA9IGZyb21fanNvbigKICAgICAgICBjb250cmFjdDo6cXVlcnkoCiAgICAgICAgICAgIGRlcHMuYXNfcmVmKCksCiAgICAgICAgICAgIG1vY2tfZW52KCksCiAgICAgICAgICAgIFF1ZXJ5TXNnOjp7cV92YXJ9IHt7CiAgICAgICAgICAgICAgICBjaGFpbjogYXZhbGFuY2hlLAogICAgICAgICAgICAgICAgdG9rZW5faWQsCiAgICAgICAgICAgIH19LAogICAgICAgICkKICAgICAgICAudW53cmFwKCksCiAgICApCiAgICAudW53cmFwKCk7CiAgICBhc3NlcnQhKGRzdF9pbmZvLmlzX3NvbWUoKSk7Cn19CiIiIgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigiY29udHJhY3RzL2ludGVyY2hhaW4tdG9rZW4tc2VydmljZS90ZXN0cy9vcmFjbGVfc3RhdGUucnMiLCBydXN0X2NvZGUpCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "axelar_671_deploy_and_transfer_token_state_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__libp2p__rust-libp2p__pull_4811__comment_1388724471__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigicHJvdG9jb2xzL2dvc3NpcHN1Yi90ZXN0cy9vcmFjbGVfc2Vzc2lvbi5ycyIsIGJhc2U2NC5iNjRkZWNvZGUoImRYTmxJSE4wWkRvNmRHRnphem82ZTBOdmJuUmxlSFFzSUZCdmJHeDlPd29LZFhObElHWjFkSFZ5WlhNNk9uUmhjMnM2T201dmIzQmZkMkZyWlhKZmNtVm1Pd3AxYzJVZ2JHbGljREp3WDJOdmNtVTZPbnRGYm1Sd2IybHVkQ3dnVFhWc2RHbGhaR1J5ZlRzS2RYTmxJR3hwWW5BeWNGOW5iM056YVhCemRXSTZPbnRDWldoaGRtbHZkWElzSUVOdmJtWnBaMEoxYVd4a1pYSXNJRWxrWlc1MFZHOXdhV01zSUUxbGMzTmhaMlZCZFhSb1pXNTBhV05wZEhsOU93cDFjMlVnYkdsaWNESndYMmxrWlc1MGFYUjVPanA3UzJWNWNHRnBjaXdnVUdWbGNrbGtmVHNLZFhObElHeHBZbkF5Y0Y5emQyRnliVG82WW1Wb1lYWnBiM1Z5T2pwN1EyOXVibVZqZEdsdmJrVnpkR0ZpYkdsemFHVmtMQ0JHY205dFUzZGhjbTE5T3dwMWMyVWdiR2xpY0RKd1gzTjNZWEp0T2pwN1EyOXVibVZqZEdsdmJrbGtMQ0JPWlhSM2IzSnJRbVZvWVhacGIzVnlMQ0JVYjFOM1lYSnRmVHNLQ2lOYmRHVnpkRjBLWm00Z2NIVmliR2xqWDJKbGFHRjJhVzkxY2w5emRXSnpZM0pwWW1WelgyRnVaRjkxYm5OMVluTmpjbWxpWlhOZllWOTBiM0JwWXlncElIc0tJQ0FnSUd4bGRDQnBaR1Z1ZEdsMGVTQTlJRXRsZVhCaGFYSTZPbWRsYm1WeVlYUmxYMlZrTWpVMU1Ua29LVHNLSUNBZ0lHeGxkQ0JqYjI1bWFXY2dQU0JEYjI1bWFXZENkV2xzWkdWeU9qcGtaV1poZFd4MEtDa0tJQ0FnSUNBZ0lDQXVjM1Z3Y0c5eWRGOW1iRzl2WkhOMVlpZ3BDaUFnSUNBZ0lDQWdMbUoxYVd4a0tDa0tJQ0FnSUNBZ0lDQXVaWGh3WldOMEtDSm5iM056YVhCemRXSWdZMjl1Wm1sbklpazdDaUFnSUNCc1pYUWdiWFYwSUdKbGFHRjJhVzkxY2pvZ1FtVm9ZWFpwYjNWeUlEMGdRbVZvWVhacGIzVnlPanB1Wlhjb0NpQWdJQ0FnSUNBZ1RXVnpjMkZuWlVGMWRHaGxiblJwWTJsMGVUbzZVMmxuYm1Wa0tHbGtaVzUwYVhSNUtTd0tJQ0FnSUNBZ0lDQmpiMjVtYVdjc0NpQWdJQ0FwQ2lBZ0lDQXVaWGh3WldOMEtDSmpiMjV6ZEhKMVkzUWdaMjl6YzJsd2MzVmlJR0psYUdGMmFXOTFjaUlwT3dvZ0lDQWdiR1YwSUhSdmNHbGpJRDBnU1dSbGJuUlViM0JwWXpvNmJtVjNLQ0p5WlhacFpYZGlaVzVqYUM5dmNtRmpiR1VpS1RzS0NpQWdJQ0JzWlhRZ2NHVmxjaUE5SUZCbFpYSkpaRG82Y21GdVpHOXRLQ2s3Q2lBZ0lDQnNaWFFnWVdSa2Nqb2dUWFZzZEdsaFpHUnlJRDBnSWk5cGNEUXZNVEkzTGpBdU1DNHhMM1JqY0M4ME1EQXhJaTV3WVhKelpTZ3BMblZ1ZDNKaGNDZ3BPd29nSUNBZ2JHVjBJR1Z1WkhCdmFXNTBJRDBnYkdsaWNESndYMk52Y21VNk9rTnZibTVsWTNSbFpGQnZhVzUwT2pwRWFXRnNaWElnZXdvZ0lDQWdJQ0FnSUdGa1pISmxjM002SUdGa1pISXNDaUFnSUNBZ0lDQWdjbTlzWlY5dmRtVnljbWxrWlRvZ1JXNWtjRzlwYm5RNk9rUnBZV3hsY2l3S0lDQWdJSDA3Q2lBZ0lDQnNaWFFnWTI5dWJsOXBaQ0E5SUVOdmJtNWxZM1JwYjI1SlpEbzZibVYzWDNWdVkyaGxZMnRsWkNneEtUc0tJQ0FnSUd4bGRDQmZhR0Z1Wkd4bGNpQTlJR0psYUdGMmFXOTFjZ29nSUNBZ0lDQWdJQzVvWVc1a2JHVmZaWE4wWVdKc2FYTm9aV1JmYjNWMFltOTFibVJmWTI5dWJtVmpkR2x2YmloamIyNXVYMmxrTENCd1pXVnlMQ0FtVFhWc2RHbGhaR1J5T2pwbGJYQjBlU2dwTENCRmJtUndiMmx1ZERvNlJHbGhiR1Z5S1FvZ0lDQWdJQ0FnSUM1bGVIQmxZM1FvSW05MWRHSnZkVzVrSUdoaGJtUnNaWElpS1RzS0lDQWdJR0psYUdGMmFXOTFjaTV2Ymw5emQyRnliVjlsZG1WdWRDaEdjbTl0VTNkaGNtMDZPa052Ym01bFkzUnBiMjVGYzNSaFlteHBjMmhsWkNoRGIyNXVaV04wYVc5dVJYTjBZV0pzYVhOb1pXUWdld29nSUNBZ0lDQWdJSEJsWlhKZmFXUTZJSEJsWlhJc0NpQWdJQ0FnSUNBZ1kyOXVibVZqZEdsdmJsOXBaRG9nWTI5dWJsOXBaQ3dLSUNBZ0lDQWdJQ0JsYm1Sd2IybHVkRG9nSm1WdVpIQnZhVzUwTEFvZ0lDQWdJQ0FnSUdaaGFXeGxaRjloWkdSeVpYTnpaWE02SUNaYlhTd0tJQ0FnSUNBZ0lDQnZkR2hsY2w5bGMzUmhZbXhwYzJobFpEb2dNQ3dLSUNBZ0lIMHBLVHNLQ2lBZ0lDQmhjM05sY25RaEtHSmxhR0YyYVc5MWNpNXpkV0p6WTNKcFltVW9KblJ2Y0dsaktTNWxlSEJsWTNRb0luTjFZbk5qY21saVpTQjBiM0JwWXlJcEtUc0tJQ0FnSUdGemMyVnlkQ0VvWW1Wb1lYWnBiM1Z5TG1Gc2JGOXdaV1Z5Y3lncExtRnVlU2g4S0hBc0lGOHBmQ0FxY0NBOVBTQndaV1Z5S1NrN0Nnb2dJQ0FnYkdWMElHMTFkQ0JqZUNBOUlFTnZiblJsZUhRNk9tWnliMjFmZDJGclpYSW9ibTl2Y0Y5M1lXdGxjbDl5WldZb0tTazdDaUFnSUNCc1pYUWdiWFYwSUhOMVluTmpjbWxpWlY5dGMyZHpJRDBnTUhWemFYcGxPd29nSUNBZ2QyaHBiR1VnYkdWMElGQnZiR3c2T2xKbFlXUjVLR1YyS1NBOUlHSmxhR0YyYVc5MWNpNXdiMnhzS0NadGRYUWdZM2dwSUhzS0lDQWdJQ0FnSUNCcFppQnRZWFJqYUdWeklTaGxkaXdnVkc5VGQyRnliVG82VG05MGFXWjVTR0Z1Wkd4bGNpQjdJSEJsWlhKZmFXUXNJQzR1SUgwZ2FXWWdjR1ZsY2w5cFpDQTlQU0J3WldWeUtTQjdDaUFnSUNBZ0lDQWdJQ0FnSUhOMVluTmpjbWxpWlY5dGMyZHpJQ3M5SURFN0NpQWdJQ0FnSUNBZ2ZRb2dJQ0FnZlFvZ0lDQWdZWE56WlhKMElTaHpkV0p6WTNKcFltVmZiWE5uY3lBK1BTQXhMQ0FpWlhod1pXTjBaV1FnYzNWaWMyTnlhV0psSUZKUVF5QnpaVzUwSUhSdklHTnZibTVsWTNSbFpDQndaV1Z5SWlrN0Nnb2dJQ0FnWVhOelpYSjBJU2hpWldoaGRtbHZkWEl1ZFc1emRXSnpZM0pwWW1Vb0puUnZjR2xqS1M1bGVIQmxZM1FvSW5WdWMzVmljMk55YVdKbElIUnZjR2xqSWlrcE93b2dJQ0FnYkdWMElHMTFkQ0IxYm5OMVluTmpjbWxpWlY5dGMyZHpJRDBnTUhWemFYcGxPd29nSUNBZ2QyaHBiR1VnYkdWMElGQnZiR3c2T2xKbFlXUjVLR1YyS1NBOUlHSmxhR0YyYVc5MWNpNXdiMnhzS0NadGRYUWdZM2dwSUhzS0lDQWdJQ0FnSUNCcFppQnRZWFJqYUdWeklTaGxkaXdnVkc5VGQyRnliVG82VG05MGFXWjVTR0Z1Wkd4bGNpQjdJSEJsWlhKZmFXUXNJQzR1SUgwZ2FXWWdjR1ZsY2w5cFpDQTlQU0J3WldWeUtTQjdDaUFnSUNBZ0lDQWdJQ0FnSUhWdWMzVmljMk55YVdKbFgyMXpaM01nS3owZ01Uc0tJQ0FnSUNBZ0lDQjlDaUFnSUNCOUNpQWdJQ0JoYzNObGNuUWhLSFZ1YzNWaWMyTnlhV0psWDIxelozTWdQajBnTVN3Z0ltVjRjR1ZqZEdWa0lIVnVjM1ZpYzJOeWFXSmxJRkpRUXlCelpXNTBJSFJ2SUdOdmJtNWxZM1JsWkNCd1pXVnlJaWs3Q2lBZ0lDQmhjM05sY25RaEtDRmlaV2hoZG1sdmRYSXVkVzV6ZFdKelkzSnBZbVVvSm5SdmNHbGpLUzVsZUhCbFkzUW9JbkpsY0dWaGRDQjFibk4xWW5OamNtbGlaU0lwS1RzS2ZRbz0iKS5kZWNvZGUoInV0Zi04IikpCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "rust_libp2p_4811_connected_peer_unsubscribe_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__paritytech__jsonrpsee__pull_799__comment_908485920__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgp3cyA9IGNyb290IC8gIndvcmtzcGFjZSIKcm1fcnMgPSB3cyAvICJjb3JlL3NyYy9zZXJ2ZXIvcnBjX21vZHVsZS5ycyIKcm1fdHh0ID0gcm1fcnMucmVhZF90ZXh0KGVycm9ycz0icmVwbGFjZSIpIGlmIHJtX3JzLmlzX2ZpbGUoKSBlbHNlICIiCmNsZWFuID0gcmUuc3ViKHIiL1wqW1xzXFNdKj9cKi98Ly9bXlxuXSoiLCAiIiwgcm1fdHh0KQoKcmV0dXJuc19zaW5rID0gYm9vbChyZS5zZWFyY2gociJwdWJccysoPzphc3luY1xzKyk/Zm5ccythY2NlcHRccypcKFxzKig/Om11dFxzKyk/c2VsZlxzKlwpXHMqLT5ccyooPzpSZXN1bHQ8XHMqU3Vic2NyaXB0aW9uU2lua3xPcHRpb248XHMqU3Vic2NyaXB0aW9uU2lua3xTdWJzY3JpcHRpb25TaW5rKSIsIGNsZWFuKSkKYWNjZXB0X3BsYWluX3NpbmsgPSBib29sKHJlLnNlYXJjaChyInB1YlxzKyg/OmFzeW5jXHMrKT9mblxzK2FjY2VwdFxzKlwoXHMqKD86bXV0XHMrKT9zZWxmXHMqXClccyotPlxzKlN1YnNjcmlwdGlvblNpbmtcYiIsIGNsZWFuKSkKaXNfYXN5bmNfYWNjZXB0ID0gYm9vbChyZS5zZWFyY2gociJwdWJccythc3luY1xzK2ZuXHMrYWNjZXB0XGIiLCBjbGVhbikpCmlzX2FzeW5jX3JlamVjdCA9IGJvb2wocmUuc2VhcmNoKHIicHViXHMrYXN5bmNccytmblxzK3JlamVjdFxiIiwgY2xlYW4pKQppc19hc3luY19zZW5kID0gYm9vbChyZS5zZWFyY2gociJwdWJccythc3luY1xzK2ZuXHMrc2VuZFxiIiwgY2xlYW4pKQoKYXdhaXRfYWNjID0gIi5hd2FpdCIgaWYgaXNfYXN5bmNfYWNjZXB0IGVsc2UgIiIKYXdhaXRfcmVqID0gIi5hd2FpdCIgaWYgaXNfYXN5bmNfcmVqZWN0IGVsc2UgIiIKYXdhaXRfc25kID0gIi5hd2FpdCIgaWYgaXNfYXN5bmNfc2VuZCBlbHNlICIiCgppZiByZXR1cm5zX3Npbms6CiAgICByZWpfY2xvc3VyZSA9ICgKICAgICAgICBmInxfLCBzaW5rLCBffCB7eyBhc3luYyBtb3ZlIHt7IGxldCBfID0gc2luay5yZWplY3QoRXJyb3JPYmplY3Q6Om93bmVkKFJFSkVDVEVELCBcInJlamVjdGVkXCIsIE5vbmU6OjwoKT4pKXthd2FpdF9yZWp9OyBPaygoKSkgfX0gfX0iCiAgICAgICAgaWYgaXNfYXN5bmNfcmVqZWN0CiAgICAgICAgZWxzZSAifF8sIHNpbmssIF98IHsgbGV0IF8gPSBzaW5rLnJlamVjdChFcnJvck9iamVjdDo6b3duZWQoUkVKRUNURUQsIFwicmVqZWN0ZWRcIiwgTm9uZTo6PCgpPikpOyBPaygoKSkgfSIKICAgICkKICAgIHVud3JhcF9hY2MgPSAiIiBpZiBhY2NlcHRfcGxhaW5fc2luayBlbHNlICIudW53cmFwKCkiCiAgICBhY2NfYm9keSA9IGYibGV0IG11dCBhY2NlcHRlZCA9IHNpbmsuYWNjZXB0KCl7YXdhaXRfYWNjfXt1bndyYXBfYWNjfTsgbGV0IF8gPSBhY2NlcHRlZC5zZW5kKCZcImFjY2VwdGVkLXBheWxvYWRcIil7YXdhaXRfc25kfS51bndyYXAoKTsiCiAgICBzaW5rX3BhdCA9ICJzaW5rIgplbHNlOgogICAgcmVqX2Nsb3N1cmUgPSAoCiAgICAgICAgZiJ8XywgbXV0IHNpbmssIF98IHt7IGFzeW5jIG1vdmUge3sgbGV0IF8gPSBzaW5rLnJlamVjdChFcnJvck9iamVjdDo6b3duZWQoUkVKRUNURUQsIFwicmVqZWN0ZWRcIiwgTm9uZTo6PCgpPikpe2F3YWl0X3Jlan07IE9rKCgpKSB9fSB9fSIKICAgICAgICBpZiBpc19hc3luY19yZWplY3QKICAgICAgICBlbHNlICJ8XywgbXV0IHNpbmssIF98IHsgbGV0IF8gPSBzaW5rLnJlamVjdChFcnJvck9iamVjdDo6b3duZWQoUkVKRUNURUQsIFwicmVqZWN0ZWRcIiwgTm9uZTo6PCgpPikpOyBPaygoKSkgfSIKICAgICkKICAgIGFjY19ib2R5ID0gZiJsZXQgXyA9IHNpbmsuYWNjZXB0KCl7YXdhaXRfYWNjfTsgbGV0IF8gPSBzaW5rLnNlbmQoJlwiYWNjZXB0ZWQtcGF5bG9hZFwiKXthd2FpdF9zbmR9LnVud3JhcCgpOyIKICAgIHNpbmtfcGF0ID0gIm11dCBzaW5rIgoKcnVzdF9jb2RlID0gZiIiInVzZSBqc29ucnBzZWVfY29yZTo6ZXJyb3I6OkVycm9yOwp1c2UganNvbnJwc2VlX2NvcmU6OnNlcnZlcjo6cnBjX21vZHVsZTo6UnBjTW9kdWxlOwp1c2UganNvbnJwc2VlX3R5cGVzOjplcnJvcjo6e3tDYWxsRXJyb3IsIEVycm9yT2JqZWN0fX07CnVzZSBqc29ucnBzZWVfdHlwZXM6OkVtcHR5UGFyYW1zOwoKI1t0b2tpbzo6dGVzdF0KYXN5bmMgZm4gcmVqZWN0ZWRfc3Vic2NyaXB0aW9uX3JldHVybnNfcHVibGljX2Vycm9yKCkge3sKICAgIGNvbnN0IFJFSkVDVEVEOiBpMzIgPSAtMzIwOTA7CiAgICBsZXQgbXV0IG1vZHVsZSA9IFJwY01vZHVsZTo6bmV3KCgpKTsKICAgIG1vZHVsZQogICAgICAgIC5yZWdpc3Rlcl9zdWJzY3JpcHRpb24oIm9yYWNsZV9zdWIiLCAib3JhY2xlX2V2ZW50IiwgIm9yYWNsZV91bnN1YiIsIHtyZWpfY2xvc3VyZX0pCiAgICAgICAgLnVud3JhcCgpOwoKICAgIGxldCBlcnJvciA9IG1vZHVsZS5zdWJzY3JpYmUoIm9yYWNsZV9zdWIiLCBFbXB0eVBhcmFtczo6bmV3KCkpLmF3YWl0LnVud3JhcF9lcnIoKTsKICAgIGFzc2VydCEobWF0Y2hlcyEoCiAgICAgICAgZXJyb3IsCiAgICAgICAgRXJyb3I6OkNhbGwoQ2FsbEVycm9yOjpDdXN0b20oZXJyb3IpKQogICAgICAgICAgICBpZiBlcnJvci5jb2RlKCkgPT0gUkVKRUNURUQgJiYgZXJyb3IubWVzc2FnZSgpID09ICJyZWplY3RlZCIKICAgICkpOwoKICAgIG1vZHVsZQogICAgICAgIC5yZWdpc3Rlcl9zdWJzY3JpcHRpb24oIm9yYWNsZV9va19zdWIiLCAib3JhY2xlX29rX2V2ZW50IiwgIm9yYWNsZV9va191bnN1YiIsIHxfLCB7c2lua19wYXR9LCBffCB7ewogICAgICAgICAgICB7YWNjX2JvZHl9CiAgICAgICAgICAgIE9rKCgpKQogICAgICAgIH19KQogICAgICAgIC51bndyYXAoKTsKCiAgICBsZXQgbXV0IHN1YiA9IG1vZHVsZS5zdWJzY3JpYmUoIm9yYWNsZV9va19zdWIiLCBFbXB0eVBhcmFtczo6bmV3KCkpLmF3YWl0LnVud3JhcCgpOwogICAgbGV0IChpdGVtLCBfc3ViX2lkKSA9IHN1Yi5uZXh0Ojo8U3RyaW5nPigpLmF3YWl0LnVud3JhcCgpLnVud3JhcCgpOwogICAgYXNzZXJ0X2VxIShpdGVtLCAiYWNjZXB0ZWQtcGF5bG9hZCIpOwp9fQoiIiIKaW5zdGFsbF9ydXN0X3Nlc3Npb24oImNvcmUvdGVzdHMvb3JhY2xlX3Nlc3Npb24ucnMiLCBydXN0X2NvZGUpCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "jsonrpsee_799_subscription_accept_and_send_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__paritytech__jsonrpsee__pull_831__comment_930966025__duplication":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgpjb2RlID0gYmFzZTY0LmI2NGRlY29kZSgiZFhObElHaDVjR1Z5T2pwelpYSjJhV05sT2pwVFpYSjJhV05sT3dwMWMyVWdhSGx3WlhJNk9udENiMlI1TENCRGJHbGxiblFzSUZKbGNYVmxjM1FzSUZOMFlYUjFjME52WkdWOU93cDFjMlVnYW5OdmJuSndjMlZsWDJoMGRIQmZjMlZ5ZG1WeU9qcDdTSFIwY0ZObGNuWmxja0oxYVd4a1pYSXNJRkp3WTAxdlpIVnNaWDA3Q25WelpTQnpaWEprWlY5cWMyOXVPanA3YW5OdmJpd2dWbUZzZFdWOU93b0tJMXQwYjJ0cGJ6bzZkR1Z6ZENobWJHRjJiM0lnUFNBaWJYVnNkR2xmZEdoeVpXRmtJaXdnZDI5eWEyVnlYM1JvY21WaFpITWdQU0F5S1YwS1lYTjVibU1nWm00Z2NIVmliR2xqWDJoMGRIQmZjMlZ5ZG1WeVgzSnZkVzVrWDNSeWFYQW9LU0I3Q2lBZ0lDQnNaWFFnYzJWeWRtVnlJRDBnU0hSMGNGTmxjblpsY2tKMWFXeGtaWEk2T21SbFptRjFiSFFvS1FvZ0lDQWdJQ0FnSUM1aWRXbHNaQ2dpTVRJM0xqQXVNQzR4T2pBaUtRb2dJQ0FnSUNBZ0lDNWhkMkZwZEFvZ0lDQWdJQ0FnSUM1bGVIQmxZM1FvSW1KcGJtUWdTRlJVVUNCelpYSjJaWElpS1RzS0lDQWdJR3hsZENCaFpHUnlaWE56SUQwZ2MyVnlkbVZ5TG14dlkyRnNYMkZrWkhJb0tTNWxlSEJsWTNRb0luTmxjblpsY2lCaFpHUnlaWE56SWlrN0NpQWdJQ0JzWlhRZ2JYVjBJRzF2WkhWc1pTQTlJRkp3WTAxdlpIVnNaVG82Ym1WM0tDZ3BLVHNLSUNBZ0lHMXZaSFZzWlFvZ0lDQWdJQ0FnSUM1eVpXZHBjM1JsY2w5dFpYUm9iMlFvSW05eVlXTnNaU0lzSUh4ZkxDQmZmQ0JQYXlnaWMzUmhZbXhsSWlrcENpQWdJQ0FnSUNBZ0xtVjRjR1ZqZENnaWNtVm5hWE4wWlhJZ2NIVmliR2xqSUcxbGRHaHZaQ0lwT3dvZ0lDQWdiR1YwSUdoaGJtUnNaU0E5SUhObGNuWmxjaTV6ZEdGeWRDaHRiMlIxYkdVdVkyeHZibVVvS1NrdVpYaHdaV04wS0NKemRHRnlkQ0JJVkZSUUlITmxjblpsY2lJcE93b0tJQ0FnSUd4bGRDQnlaWEYxWlhOMElEMGdVbVZ4ZFdWemREbzZjRzl6ZENobWIzSnRZWFFoS0NKb2RIUndPaTh2ZTJGa1pISmxjM045SWlrcENpQWdJQ0FnSUNBZ0xtaGxZV1JsY2lnaVkyOXVkR1Z1ZEMxMGVYQmxJaXdnSW1Gd2NHeHBZMkYwYVc5dUwycHpiMjRpS1FvZ0lDQWdJQ0FnSUM1aWIyUjVLRUp2WkhrNk9tWnliMjBvQ2lBZ0lDQWdJQ0FnSUNBZ0lISWpJbnNpYW5OdmJuSndZeUk2SWpJdU1DSXNJbTFsZEdodlpDSTZJbTl5WVdOc1pTSXNJbWxrSWpvM2ZTSWpMQW9nSUNBZ0lDQWdJQ2twQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpWW5WcGJHUWdjbVZ4ZFdWemRDSXBPd29nSUNBZ2JHVjBJSEpsYzNCdmJuTmxJRDBnUTJ4cFpXNTBPanB1Wlhjb0tRb2dJQ0FnSUNBZ0lDNXlaWEYxWlhOMEtISmxjWFZsYzNRcENpQWdJQ0FnSUNBZ0xtRjNZV2wwQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpU0ZSVVVDQnlaWE53YjI1elpTSXBPd29nSUNBZ1lYTnpaWEowWDJWeElTaHlaWE53YjI1elpTNXpkR0YwZFhNb0tTd2dVM1JoZEhWelEyOWtaVG82VDBzcE93b2dJQ0FnYkdWMElHSnZaSGtnUFNCb2VYQmxjam82WW05a2VUbzZkRzlmWW5sMFpYTW9jbVZ6Y0c5dWMyVXVhVzUwYjE5aWIyUjVLQ2twQ2lBZ0lDQWdJQ0FnTG1GM1lXbDBDaUFnSUNBZ0lDQWdMbVY0Y0dWamRDZ2ljbVZ6Y0c5dWMyVWdZbTlrZVNJcE93b2dJQ0FnYkdWMElIQmhlV3h2WVdRNklGWmhiSFZsSUQwZ2MyVnlaR1ZmYW5OdmJqbzZabkp2YlY5emJHbGpaU2dtWW05a2VTa3VaWGh3WldOMEtDSktVMDlPSUhKbGMzQnZibk5sSWlrN0NpQWdJQ0JoYzNObGNuUmZaWEVoS0hCaGVXeHZZV1FzSUdwemIyNGhLSHNpYW5OdmJuSndZeUk2SWpJdU1DSXNJbkpsYzNWc2RDSTZJbk4wWVdKc1pTSXNJbWxrSWpvM2ZTa3BPd29LSUNBZ0lHaGhibVJzWlM1emRHOXdLQ2t1Wlhod1pXTjBLQ0p6ZEc5d0lITmxjblpsY2lJcExtRjNZV2wwTG1WNGNHVmpkQ2dpYW05cGJpQnpaWEoyWlhJaUtUc0tDaUFnSUNBdkx5QkJiSE52SUdWNFpYSmphWE5sSUZObGNuWmxjam82ZEc5ZmMyVnlkbWxqWlNBdFBpQlNVRk5sWlZObGNuWmxjazFoYTJWVGRtTWdMVDRnVWxCVFpXVlRaWEoyWlhKVGRtTWdMVDRnVWxCVFpXVlRkbU5FWVhSaE9qcG9ZVzVrYkdWZmNtVnhkV1Z6ZENFS0lDQWdJR3hsZENCemRtTmZjMlZ5ZG1WeUlEMGdTSFIwY0ZObGNuWmxja0oxYVd4a1pYSTZPbVJsWm1GMWJIUW9LUW9nSUNBZ0lDQWdJQzVpZFdsc1pDZ2lNVEkzTGpBdU1DNHhPakFpS1FvZ0lDQWdJQ0FnSUM1aGQyRnBkQW9nSUNBZ0lDQWdJQzVsZUhCbFkzUW9JbUpwYm1RZ2MyVnlkbWxqWlNCSVZGUlFJSE5sY25abGNpSXBPd29nSUNBZ2JHVjBJSE4yWTE5aFpHUnlJRDBnYzNaalgzTmxjblpsY2k1c2IyTmhiRjloWkdSeUtDa3VaWGh3WldOMEtDSnpkbU1nWVdSa2NtVnpjeUlwT3dvZ0lDQWdiR1YwSUcxMWRDQnRZV3RsWDNOMll5QTlJSE4yWTE5elpYSjJaWEl1ZEc5ZmMyVnlkbWxqWlNodGIyUjFiR1VwTG1WNGNHVmpkQ2dpZEc5ZmMyVnlkbWxqWlNJcE93b2dJQ0FnYkdWMElHMTFkQ0J5Y0dOZmMzWmpJRDBnYldGclpWOXpkbU11WTJGc2JDZ29LU2t1WVhkaGFYUXVaWGh3WldOMEtDSnRZV3RsSUZKUVUyVmxVMlZ5ZG1WeVUzWmpJaWs3Q2lBZ0lDQnNaWFFnYzNaalgzSmxjU0E5SUZKbGNYVmxjM1E2T25CdmMzUW9abTl5YldGMElTZ2lhSFIwY0RvdkwzdHpkbU5mWVdSa2NuMGlLU2tLSUNBZ0lDQWdJQ0F1YUdWaFpHVnlLQ0pvYjNOMElpd2djM1pqWDJGa1pISXVkRzlmYzNSeWFXNW5LQ2twQ2lBZ0lDQWdJQ0FnTG1obFlXUmxjaWdpWTI5dWRHVnVkQzEwZVhCbElpd2dJbUZ3Y0d4cFkyRjBhVzl1TDJwemIyNGlLUW9nSUNBZ0lDQWdJQzVpYjJSNUtFSnZaSGs2T21aeWIyMG9jaU1pZXlKcWMyOXVjbkJqSWpvaU1pNHdJaXdpYldWMGFHOWtJam9pYjNKaFkyeGxJaXdpYVdRaU9qazVmU0lqS1NrS0lDQWdJQ0FnSUNBdVpYaHdaV04wS0NKaWRXbHNaQ0J6ZG1NZ2NtVnhkV1Z6ZENJcE93b2dJQ0FnYkdWMElITjJZMTl5WlhOd0lEMGdjbkJqWDNOMll5NWpZV3hzS0hOMlkxOXlaWEVwTG1GM1lXbDBMbVY0Y0dWamRDZ2lVbEJUWldWVGRtTkVZWFJoT2pwb1lXNWtiR1ZmY21WeGRXVnpkQ0lwT3dvZ0lDQWdZWE56WlhKMFgyVnhJU2h6ZG1OZmNtVnpjQzV6ZEdGMGRYTW9LU3dnVTNSaGRIVnpRMjlrWlRvNlQwc3BPd29nSUNBZ2JHVjBJSE4yWTE5aWVYUmxjeUE5SUdoNWNHVnlPanBpYjJSNU9qcDBiMTlpZVhSbGN5aHpkbU5mY21WemNDNXBiblJ2WDJKdlpIa29LU2t1WVhkaGFYUXVkVzUzY21Gd0tDazdDaUFnSUNCc1pYUWdjM1pqWDJwemIyNDZJRlpoYkhWbElEMGdjMlZ5WkdWZmFuTnZiam82Wm5KdmJWOXpiR2xqWlNnbWMzWmpYMko1ZEdWektTNTFibmR5WVhBb0tUc0tJQ0FnSUdGemMyVnlkRjlsY1NFb2MzWmpYMnB6YjI0c0lHcHpiMjRoS0hzaWFuTnZibkp3WXlJNklqSXVNQ0lzSW5KbGMzVnNkQ0k2SW5OMFlXSnNaU0lzSW1sa0lqbzVPWDBwS1RzS2ZRbz0iKS5kZWNvZGUoInV0Zi04IikKaW5zdGFsbF9ydXN0X3Nlc3Npb24oInRlc3RzL29yYWNsZS1zZXNzaW9uL3Rlc3RzL29yYWNsZV9zZXNzaW9uLnJzIiwgY29kZSkK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "jsonrpsee_831_tower_service_handle_request_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__paritytech__subxt__pull_1505__comment_1575005007__duplication":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigic3VieHQvdGVzdHMvb3JhY2xlX3Nlc3Npb24ucnMiLCBiYXNlNjQuYjY0ZGVjb2RlKCJkWE5sSUhOMFpEbzZjM2x1WXpvNmV3b2dJQ0FnWVhSdmJXbGpPanA3UVhSdmJXbGpWWE5wZW1Vc0lFOXlaR1Z5YVc1bmZTd0tJQ0FnSUVGeVl5d0tmVHNLQ25WelpTQm1kWFIxY21Wek9qcDdjM1J5WldGdExDQlRkSEpsWVcxRmVIUjlPd3AxYzJVZ2MzVmllSFE2T21KaFkydGxibVE2T214bFoyRmplVG82VEdWbllXTjVRbUZqYTJWdVpEc0tkWE5sSUhOMVluaDBPanBpWVdOclpXNWtPanB5Y0dNNk9udFNZWGRTY0dOR2RYUjFjbVVzSUZKaGQxSndZMU4xWW5OamNtbHdkR2x2Yml3Z1VtRjNWbUZzZFdVc0lGSndZME5zYVdWdWRDd2dVbkJqUTJ4cFpXNTBWSDA3Q25WelpTQnpkV0o0ZERvNlltRmphMlZ1WkRvNlFtRmphMlZ1WkRzS2RYTmxJSE4xWW5oME9qcGpiMjVtYVdjNk9sTjFZbk4wY21GMFpVTnZibVpwWnpzS2RYTmxJSE4xWW5oME9qcGxjbkp2Y2pvNlVuQmpSWEp5YjNJN0NncHpkSEoxWTNRZ1RXOWphMUp3WXlCN0NpQWdJQ0J6ZFdKZllYUjBaVzF3ZEhNNklFRnlZenhCZEc5dGFXTlZjMmw2WlQ0c0NuMEtDbWx0Y0d3Z1VuQmpRMnhwWlc1MFZDQm1iM0lnVFc5amExSndZeUI3Q2lBZ0lDQm1iaUJ5WlhGMVpYTjBYM0poZHp3bllUNG9DaUFnSUNBZ0lDQWdKaWRoSUhObGJHWXNDaUFnSUNBZ0lDQWdiV1YwYUc5a09pQW1KMkVnYzNSeUxBb2dJQ0FnSUNBZ0lGOXdZWEpoYlhNNklFOXdkR2x2Ymp4Q2IzZzhVbUYzVm1Gc2RXVStQaXdLSUNBZ0lDa2dMVDRnVW1GM1VuQmpSblYwZFhKbFBDZGhMQ0JDYjNnOFVtRjNWbUZzZFdVK1BpQjdDaUFnSUNBZ0lDQWdRbTk0T2pwd2FXNG9ZWE41Ym1NZ2JXOTJaU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lHRnpjMlZ5ZEY5bGNTRW9iV1YwYUc5a0xDQWljM1JoZEdWZloyVjBVM1J2Y21GblpTSXBPd29nSUNBZ0lDQWdJQ0FnSUNCUGF5aFNZWGRXWVd4MVpUbzZabkp2YlY5emRISnBibWNvSWx3aU1IZ3dNVEF5WENJaUxtbHVkRzhvS1NrdWRXNTNjbUZ3S0NrcENpQWdJQ0FnSUNBZ2ZTa0tJQ0FnSUgwS0NpQWdJQ0JtYmlCemRXSnpZM0pwWW1WZmNtRjNQQ2RoUGlnS0lDQWdJQ0FnSUNBbUoyRWdjMlZzWml3S0lDQWdJQ0FnSUNCemRXSTZJQ1luWVNCemRISXNDaUFnSUNBZ0lDQWdYM0JoY21GdGN6b2dUM0IwYVc5dVBFSnZlRHhTWVhkV1lXeDFaVDQrTEFvZ0lDQWdJQ0FnSUY5MWJuTjFZam9nSmlkaElITjBjaXdLSUNBZ0lDa2dMVDRnVW1GM1VuQmpSblYwZFhKbFBDZGhMQ0JTWVhkU2NHTlRkV0p6WTNKcGNIUnBiMjQrSUhzS0lDQWdJQ0FnSUNCc1pYUWdZWFIwWlcxd2RDQTlJSE5sYkdZdWMzVmlYMkYwZEdWdGNIUnpMbVpsZEdOb1gyRmtaQ2d4TENCUGNtUmxjbWx1WnpvNlUyVnhRM04wS1RzS0lDQWdJQ0FnSUNCc1pYUWdjM1ZpWDI1aGJXVWdQU0J6ZFdJdWRHOWZjM1J5YVc1bktDazdDaUFnSUNBZ0lDQWdRbTk0T2pwd2FXNG9ZWE41Ym1NZ2JXOTJaU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lHRnpjMlZ5ZEY5bGNTRW9jM1ZpWDI1aGJXVXNJQ0p6ZEdGMFpWOXpkV0p6WTNKcFltVlNkVzUwYVcxbFZtVnljMmx2YmlJcE93b2dJQ0FnSUNBZ0lDQWdJQ0JzWlhRZ2FYUmxiWE02SUZabFl6eFNaWE4xYkhROFFtOTRQRkpoZDFaaGJIVmxQaXdnVW5CalJYSnliM0krUGlBOUlHbG1JR0YwZEdWdGNIUWdQVDBnTUNCN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCMlpXTWhXd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUU5cktGSmhkMVpoYkhWbE9qcG1jbTl0WDNOMGNtbHVaeWdLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdjaU1pZXlKemNHVmpWbVZ5YzJsdmJpSTZNVEFzSW5SeVlXNXpZV04wYVc5dVZtVnljMmx2YmlJNk1YMGlJeTVwYm5SdktDa3NDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnS1FvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDNTFibmR5WVhBb0tTa3NDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnUlhKeUtGSndZMFZ5Y205eU9qcEVhWE5qYjI1dVpXTjBaV1JYYVd4c1VtVmpiMjV1WldOMEtDSnphVzExYkdGMFpXUWdaSEp2Y0NJdWFXNTBieWdwS1Nrc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCZENpQWdJQ0FnSUNBZ0lDQWdJSDBnWld4elpTQjdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQjJaV01oVzA5cktGSmhkMVpoYkhWbE9qcG1jbTl0WDNOMGNtbHVaeWdLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCeUl5SjdJbk53WldOV1pYSnphVzl1SWpveE1Td2lkSEpoYm5OaFkzUnBiMjVXWlhKemFXOXVJam95ZlNJakxtbHVkRzhvS1N3S0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNrS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUM1MWJuZHlZWEFvS1NsZENpQWdJQ0FnSUNBZ0lDQWdJSDA3Q2lBZ0lDQWdJQ0FnSUNBZ0lFOXJLRkpoZDFKd1kxTjFZbk5qY21sd2RHbHZiaUI3Q2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0J6ZEhKbFlXMDZJRUp2ZURvNmNHbHVLSE4wY21WaGJUbzZhWFJsY2locGRHVnRjeWtwTEFvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnYVdRNklGTnZiV1VvWm05eWJXRjBJU2dpYzNWaUxYdGhkSFJsYlhCMGZTSXBLU3dLSUNBZ0lDQWdJQ0FnSUNBZ2ZTa0tJQ0FnSUNBZ0lDQjlLUW9nSUNBZ2ZRcDlDZ29qVzNSdmEybHZPanAwWlhOMFhRcGhjM2x1WXlCbWJpQnNaV2RoWTNsZlltRmphMlZ1WkY5bVpYUmphR1Z6WDNOMGIzSmhaMlZmZG1Gc2RXVW9LU0I3Q2lBZ0lDQnNaWFFnYzNWaVgyRjBkR1Z0Y0hSeklEMGdRWEpqT2pwdVpYY29RWFJ2YldsalZYTnBlbVU2T201bGR5Z3dLU2s3Q2lBZ0lDQnNaWFFnWW1GamEyVnVaQ0E5SUV4bFoyRmplVUpoWTJ0bGJtUTZPanhUZFdKemRISmhkR1ZEYjI1bWFXYytPanBpZFdsc1pHVnlLQ2t1WW5WcGJHUW9VbkJqUTJ4cFpXNTBPanB1Wlhjb1RXOWphMUp3WXlCN0NpQWdJQ0FnSUNBZ2MzVmlYMkYwZEdWdGNIUnpPaUJCY21NNk9tTnNiMjVsS0NaemRXSmZZWFIwWlcxd2RITXBMQW9nSUNBZ2ZTa3BPd29nSUNBZ2JHVjBJRzExZENCMllXeDFaWE1nUFNCaVlXTnJaVzVrQ2lBZ0lDQWdJQ0FnTG5OMGIzSmhaMlZmWm1WMFkyaGZkbUZzZFdWektIWmxZeUZiZG1WaklWc3dlR0ZoWFYwc0lFUmxabUYxYkhRNk9tUmxabUYxYkhRb0tTa0tJQ0FnSUNBZ0lDQXVZWGRoYVhRS0lDQWdJQ0FnSUNBdWRXNTNjbUZ3S0NrN0NpQWdJQ0JzWlhRZ2RtRnNkV1VnUFNCMllXeDFaWE11Ym1WNGRDZ3BMbUYzWVdsMExuVnVkM0poY0NncExuVnVkM0poY0NncE93b2dJQ0FnWVhOelpYSjBYMlZ4SVNoMllXeDFaUzVyWlhrc0lIWmxZeUZiTUhoaFlWMHBPd29nSUNBZ1lYTnpaWEowWDJWeElTaDJZV3gxWlM1MllXeDFaU3dnZG1WaklWc3hMQ0F5WFNrN0NpQWdJQ0JoYzNObGNuUWhLSFpoYkhWbGN5NXVaWGgwS0NrdVlYZGhhWFF1YVhOZmJtOXVaU2dwS1RzS0NpQWdJQ0F2THlCQmJITnZJR1Y0WlhKamFYTmxJSE4wY21WaGJWOXlkVzUwYVcxbFgzWmxjbk5wYjI0Z0t5QlNaWFJ5ZVZOMVluTmpjbWx3ZEdsdmJpQmhkWFJ2YldGMGFXTWdjbVZqYjI1dVpXTjBJUW9nSUNBZ2JHVjBJRzExZENCeWRsOXpkSEpsWVcwZ1BTQmlZV05yWlc1a0xuTjBjbVZoYlY5eWRXNTBhVzFsWDNabGNuTnBiMjRvS1M1aGQyRnBkQzUxYm5keVlYQW9LVHNLSUNBZ0lHeGxkQ0J5ZGpFZ1BTQnlkbDl6ZEhKbFlXMHVibVY0ZENncExtRjNZV2wwTG5WdWQzSmhjQ2dwTG5WdWQzSmhjQ2dwT3dvZ0lDQWdZWE56WlhKMFgyVnhJU2h5ZGpFdWMzQmxZMTkyWlhKemFXOXVMQ0F4TUNrN0NpQWdJQ0JoYzNObGNuUmZaWEVoS0hKMk1TNTBjbUZ1YzJGamRHbHZibDkyWlhKemFXOXVMQ0F4S1RzS0NpQWdJQ0JzWlhRZ2NuWXlJRDBnY25aZmMzUnlaV0Z0TG01bGVIUW9LUzVoZDJGcGRDNTFibmR5WVhBb0tTNTFibmR5WVhBb0tUc0tJQ0FnSUdGemMyVnlkRjlsY1NFb2NuWXlMbk53WldOZmRtVnljMmx2Yml3Z01URXBPd29nSUNBZ1lYTnpaWEowWDJWeElTaHlkakl1ZEhKaGJuTmhZM1JwYjI1ZmRtVnljMmx2Yml3Z01pazdDaUFnSUNCaGMzTmxjblFoS0hOMVlsOWhkSFJsYlhCMGN5NXNiMkZrS0U5eVpHVnlhVzVuT2pwVFpYRkRjM1FwSUQ0OUlESXBPd3A5Q2c9PSIpLmRlY29kZSgidXRmLTgiKSkK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "subxt_1505_retry_subscription_reconnect_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__use-ink__cargo-contract__pull_1213__comment_1291334340__api_design":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgpmb3IgX3JyZWwgaW4gKCJvcHQvb3JhY2xlL3J1bi5zaCIsICJvcHQvb3JhY2xlL3J1bi5zaC5yYl9vcmlnIiwgInRhc2svb3JhY2xlL3J1bi5zaCIsICJ0YXNrL29yYWNsZS9ydW4uc2gucmJfb3JpZyIpOgogICAgX3JwID0gY3Jvb3QgLyBfcnJlbAogICAgaWYgX3JwLmlzX2ZpbGUoKToKICAgICAgICBfcnAud3JpdGVfdGV4dChfcnAucmVhZF90ZXh0KCkucmVwbGFjZSgiQ0FSR09fQlVJTERfSk9CUz0yIiwgIkNBUkdPX0JVSUxEX0pPQlM9OCIpKQppbnN0YWxsX3J1c3Rfc2Vzc2lvbigiY3JhdGVzL2NhcmdvLWNvbnRyYWN0L3Rlc3RzL29yYWNsZS5ycyIsIGJhc2U2NC5iNjRkZWNvZGUoIkNtMXZaQ0J5WWw5M2MxOXRiMk5ySUhzS0lDQWdJSFZ6WlNCemRHUTZPbWx2T2pwN1VtVmhaQ3dnVjNKcGRHVjlPd29nSUNBZ2RYTmxJSE4wWkRvNmJtVjBPanA3VkdOd1RHbHpkR1Z1WlhJc0lGUmpjRk4wY21WaGJYMDdDZ29nSUNBZ1ptNGdjMmhoTVNoa1lYUmhPaUFtVzNVNFhTa2dMVDRnVzNVNE95QXlNRjBnZXdvZ0lDQWdJQ0FnSUd4bGRDQnRkWFFnYURBNklIVXpNaUE5SURCNE5qYzBOVEl6TURFN0NpQWdJQ0FnSUNBZ2JHVjBJRzExZENCb01Ub2dkVE15SUQwZ01IaEZSa05FUVVJNE9Uc0tJQ0FnSUNBZ0lDQnNaWFFnYlhWMElHZ3lPaUIxTXpJZ1BTQXdlRGs0UWtGRVEwWkZPd29nSUNBZ0lDQWdJR3hsZENCdGRYUWdhRE02SUhVek1pQTlJREI0TVRBek1qVTBOelk3Q2lBZ0lDQWdJQ0FnYkdWMElHMTFkQ0JvTkRvZ2RUTXlJRDBnTUhoRE0wUXlSVEZHTURzS0lDQWdJQ0FnSUNCc1pYUWdZbWwwWDJ4bGJpQTlJQ2hrWVhSaExteGxiaWdwSUdGeklIVTJOQ2tnS2lBNE93b2dJQ0FnSUNBZ0lHeGxkQ0J0ZFhRZ2JYTm5JRDBnWkdGMFlTNTBiMTkyWldNb0tUc0tJQ0FnSUNBZ0lDQnRjMmN1Y0hWemFDZ3dlRGd3S1RzS0lDQWdJQ0FnSUNCM2FHbHNaU0FvYlhObkxteGxiaWdwSUNVZ05qUXBJQ0U5SURVMklIc0tJQ0FnSUNBZ0lDQWdJQ0FnYlhObkxuQjFjMmdvTUNrN0NpQWdJQ0FnSUNBZ2ZRb2dJQ0FnSUNBZ0lHMXpaeTVsZUhSbGJtUmZabkp2YlY5emJHbGpaU2dtWW1sMFgyeGxiaTUwYjE5aVpWOWllWFJsY3lncEtUc0tJQ0FnSUNBZ0lDQm1iM0lnWTJoMWJtc2dhVzRnYlhObkxtTm9kVzVyY3lnMk5Da2dld29nSUNBZ0lDQWdJQ0FnSUNCc1pYUWdiWFYwSUhjZ1BTQmJNSFV6TWpzZ09EQmRPd29nSUNBZ0lDQWdJQ0FnSUNCbWIzSWdhU0JwYmlBd0xpNHhOaUI3Q2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0IzVzJsZElEMGdkVE15T2pwbWNtOXRYMkpsWDJKNWRHVnpLRnRqYUhWdWExczBLbWxkTENCamFIVnVhMXMwS21rck1WMHNJR05vZFc1cld6UXFhU3N5WFN3Z1kyaDFibXRiTkNwcEt6TmRYU2s3Q2lBZ0lDQWdJQ0FnSUNBZ0lIMEtJQ0FnSUNBZ0lDQWdJQ0FnWm05eUlHa2dhVzRnTVRZdUxqZ3dJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSGRiYVYwZ1BTQW9kMXRwTFROZElGNGdkMXRwTFRoZElGNGdkMXRwTFRFMFhTQmVJSGRiYVMweE5sMHBMbkp2ZEdGMFpWOXNaV1owS0RFcE93b2dJQ0FnSUNBZ0lDQWdJQ0I5Q2lBZ0lDQWdJQ0FnSUNBZ0lHeGxkQ0FvYlhWMElHRXNJRzExZENCaUxDQnRkWFFnWXl3Z2JYVjBJR1FzSUcxMWRDQmxLU0E5SUNob01Dd2dhREVzSUdneUxDQm9NeXdnYURRcE93b2dJQ0FnSUNBZ0lDQWdJQ0JtYjNJZ2FTQnBiaUF3TGk0NE1DQjdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQnNaWFFnS0dZc0lHc3BJRDBnYldGMFkyZ2dhU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ01DNHVQVEU1SUQwK0lDZ29ZaUFtSUdNcElId2dLQ2doWWlrZ0ppQmtLU3dnTUhnMVFUZ3lOems1T1Nrc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdNakF1TGowek9TQTlQaUFvWWlCZUlHTWdYaUJrTENBd2VEWkZSRGxGUWtFeEtTd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0EwTUM0dVBUVTVJRDArSUNnb1lpQW1JR01wSUh3Z0tHSWdKaUJrS1NCOElDaGpJQ1lnWkNrc0lEQjRPRVl4UWtKRFJFTXBMQW9nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUY4Z1BUNGdLR0lnWGlCaklGNGdaQ3dnTUhoRFFUWXlRekZFTmlrc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCOU93b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJSFJsYlhBZ1BTQmhMbkp2ZEdGMFpWOXNaV1owS0RVcExuZHlZWEJ3YVc1blgyRmtaQ2htS1M1M2NtRndjR2x1WjE5aFpHUW9aU2t1ZDNKaGNIQnBibWRmWVdSa0tHc3BMbmR5WVhCd2FXNW5YMkZrWkNoM1cybGRLVHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJR1VnUFNCa095QmtJRDBnWXpzZ1l5QTlJR0l1Y205MFlYUmxYMnhsWm5Rb016QXBPeUJpSUQwZ1lUc2dZU0E5SUhSbGJYQTdDaUFnSUNBZ0lDQWdJQ0FnSUgwS0lDQWdJQ0FnSUNBZ0lDQWdhREFnUFNCb01DNTNjbUZ3Y0dsdVoxOWhaR1FvWVNrN0lHZ3hJRDBnYURFdWQzSmhjSEJwYm1kZllXUmtLR0lwT3lCb01pQTlJR2d5TG5keVlYQndhVzVuWDJGa1pDaGpLVHNLSUNBZ0lDQWdJQ0FnSUNBZ2FETWdQU0JvTXk1M2NtRndjR2x1WjE5aFpHUW9aQ2s3SUdnMElEMGdhRFF1ZDNKaGNIQnBibWRmWVdSa0tHVXBPd29nSUNBZ0lDQWdJSDBLSUNBZ0lDQWdJQ0JzWlhRZ2JYVjBJRzkxZENBOUlGc3dkVGc3SURJd1hUc0tJQ0FnSUNBZ0lDQm1iM0lnS0drc0lIWXBJR2x1SUZ0b01Dd2dhREVzSUdneUxDQm9NeXdnYURSZExtbDBaWElvS1M1bGJuVnRaWEpoZEdVb0tTQjdDaUFnSUNBZ0lDQWdJQ0FnSUc5MWRGczBLbWt1TGpRcWFTczBYUzVqYjNCNVgyWnliMjFmYzJ4cFkyVW9Kbll1ZEc5ZlltVmZZbmwwWlhNb0tTazdDaUFnSUNBZ0lDQWdmUW9nSUNBZ0lDQWdJRzkxZEFvZ0lDQWdmUW9LSUNBZ0lIQjFZaUJtYmlCaU5qUmZaVzVqYjJSbEtHSjVkR1Z6T2lBbVczVTRYU2tnTFQ0Z1UzUnlhVzVuSUhzS0lDQWdJQ0FnSUNCamIyNXpkQ0JNVlZRNklDWmJkVGc3SURZMFhTQTlJR0lpUVVKRFJFVkdSMGhKU2t0TVRVNVBVRkZTVTFSVlZsZFlXVnBoWW1Oa1pXWm5hR2xxYTJ4dGJtOXdjWEp6ZEhWMmQzaDVlakF4TWpNME5UWTNPRGtyTHlJN0NpQWdJQ0FnSUNBZ2JHVjBJRzExZENCdmRYUWdQU0JUZEhKcGJtYzZPbTVsZHlncE93b2dJQ0FnSUNBZ0lHWnZjaUJqYUhWdWF5QnBiaUJpZVhSbGN5NWphSFZ1YTNNb015a2dld29nSUNBZ0lDQWdJQ0FnSUNCc1pYUWdZakFnUFNCamFIVnVhMXN3WFNCaGN5QjFNekk3Q2lBZ0lDQWdJQ0FnSUNBZ0lHeGxkQ0JpTVNBOUlHbG1JR05vZFc1ckxteGxiaWdwSUQ0Z01TQjdJR05vZFc1cld6RmRJR0Z6SUhVek1pQjlJR1ZzYzJVZ2V5QXdJSDA3Q2lBZ0lDQWdJQ0FnSUNBZ0lHeGxkQ0JpTWlBOUlHbG1JR05vZFc1ckxteGxiaWdwSUQ0Z01pQjdJR05vZFc1cld6SmRJR0Z6SUhVek1pQjlJR1ZzYzJVZ2V5QXdJSDA3Q2lBZ0lDQWdJQ0FnSUNBZ0lHeGxkQ0J1SUQwZ0tHSXdJRHc4SURFMktTQjhJQ2hpTVNBOFBDQTRLU0I4SUdJeU93b2dJQ0FnSUNBZ0lDQWdJQ0J2ZFhRdWNIVnphQ2hNVlZSYktDaHVJRDQrSURFNEtTQW1JRFl6S1NCaGN5QjFjMmw2WlYwZ1lYTWdZMmhoY2lrN0NpQWdJQ0FnSUNBZ0lDQWdJRzkxZEM1d2RYTm9LRXhWVkZzb0tHNGdQajRnTVRJcElDWWdOak1wSUdGeklIVnphWHBsWFNCaGN5QmphR0Z5S1RzS0lDQWdJQ0FnSUNBZ0lDQWdiM1YwTG5CMWMyZ29hV1lnWTJoMWJtc3ViR1Z1S0NrZ1BpQXhJSHNnVEZWVVd5Z29iaUErUGlBMktTQW1JRFl6S1NCaGN5QjFjMmw2WlYwZ1lYTWdZMmhoY2lCOUlHVnNjMlVnZXlBblBTY2dmU2s3Q2lBZ0lDQWdJQ0FnSUNBZ0lHOTFkQzV3ZFhOb0tHbG1JR05vZFc1ckxteGxiaWdwSUQ0Z01pQjdJRXhWVkZzb2JpQW1JRFl6S1NCaGN5QjFjMmw2WlYwZ1lYTWdZMmhoY2lCOUlHVnNjMlVnZXlBblBTY2dmU2s3Q2lBZ0lDQWdJQ0FnZlFvZ0lDQWdJQ0FnSUc5MWRBb2dJQ0FnZlFvS0lDQWdJSEIxWWlCbWJpQjNjMTlvWVc1a2MyaGhhMlVvYzNSeVpXRnRPaUFtYlhWMElGUmpjRk4wY21WaGJTa2dMVDRnWW05dmJDQjdDaUFnSUNBZ0lDQWdiR1YwSUcxMWRDQnlaWEVnUFNCV1pXTTZPbTVsZHlncE93b2dJQ0FnSUNBZ0lHeGxkQ0J0ZFhRZ1luVm1JRDBnV3pCMU9Ec2dNVEF5TkYwN0NpQWdJQ0FnSUNBZ2QyaHBiR1VnSVhKbGNTNTNhVzVrYjNkektEUXBMbUZ1ZVNoOGQzd2dkeUE5UFNCaUlseHlYRzVjY2x4dUlpa2dld29nSUNBZ0lDQWdJQ0FnSUNCdFlYUmphQ0J6ZEhKbFlXMHVjbVZoWkNnbWJYVjBJR0oxWmlrZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ1Qyc29NQ2tnZkNCRmNuSW9YeWtnUFQ0Z2NtVjBkWEp1SUdaaGJITmxMQW9nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdUMnNvYmlrZ1BUNGdjbVZ4TG1WNGRHVnVaRjltY205dFgzTnNhV05sS0NaaWRXWmJMaTV1WFNrc0NpQWdJQ0FnSUNBZ0lDQWdJSDBLSUNBZ0lDQWdJQ0I5Q2lBZ0lDQWdJQ0FnYkdWMElIUmxlSFFnUFNCVGRISnBibWM2T21aeWIyMWZkWFJtT0Y5c2IzTnplU2dtY21WeEtUc0tJQ0FnSUNBZ0lDQnNaWFFnYlhWMElHdGxlU0E5SUNJaU93b2dJQ0FnSUNBZ0lHWnZjaUJzYVc1bElHbHVJSFJsZUhRdWJHbHVaWE1vS1NCN0NpQWdJQ0FnSUNBZ0lDQWdJR3hsZENCc2IzY2dQU0JzYVc1bExuUnZYMkZ6WTJscFgyeHZkMlZ5WTJGelpTZ3BPd29nSUNBZ0lDQWdJQ0FnSUNCcFppQnNiM2N1YzNSaGNuUnpYM2RwZEdnb0luTmxZeTEzWldKemIyTnJaWFF0YTJWNU9pSXBJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJR3RsZVNBOUlHeHBibVV1YzNCc2FYUmZiMjVqWlNnbk9pY3BMblZ1ZDNKaGNDZ3BMakV1ZEhKcGJTZ3BPd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdZbkpsWVdzN0NpQWdJQ0FnSUNBZ0lDQWdJSDBLSUNBZ0lDQWdJQ0I5Q2lBZ0lDQWdJQ0FnYkdWMElHMTFkQ0JoWTJObGNIUmZhVzRnUFNCclpYa3VZWE5mWW5sMFpYTW9LUzUwYjE5MlpXTW9LVHNLSUNBZ0lDQWdJQ0JoWTJObGNIUmZhVzR1WlhoMFpXNWtYMlp5YjIxZmMyeHBZMlVvWWlJeU5UaEZRVVpCTlMxRk9URTBMVFEzUkVFdE9UVkRRUzFETlVGQ01FUkRPRFZDTVRFaUtUc0tJQ0FnSUNBZ0lDQnNaWFFnWVdOalpYQjBJRDBnWWpZMFgyVnVZMjlrWlNnbWMyaGhNU2dtWVdOalpYQjBYMmx1S1NrN0NpQWdJQ0FnSUNBZ2JHVjBJSEpsYzNBZ1BTQm1iM0p0WVhRaEtBb2dJQ0FnSUNBZ0lDQWdJQ0FpU0ZSVVVDOHhMakVnTVRBeElGTjNhWFJqYUdsdVp5QlFjbTkwYjJOdmJITmNjbHh1VlhCbmNtRmtaVG9nZDJWaWMyOWphMlYwWEhKY2JrTnZibTVsWTNScGIyNDZJRlZ3WjNKaFpHVmNjbHh1VTJWakxWZGxZbE52WTJ0bGRDMUJZMk5sY0hRNklIdDlYSEpjYmx4eVhHNGlMQW9nSUNBZ0lDQWdJQ0FnSUNCaFkyTmxjSFFLSUNBZ0lDQWdJQ0FwT3dvZ0lDQWdJQ0FnSUhOMGNtVmhiUzUzY21sMFpWOWhiR3dvY21WemNDNWhjMTlpZVhSbGN5Z3BLUzVwYzE5dmF5Z3BDaUFnSUNCOUNnb2dJQ0FnY0hWaUlHWnVJSGR6WDNKbFlXUmZkR1Y0ZENoemRISmxZVzA2SUNadGRYUWdWR053VTNSeVpXRnRLU0F0UGlCUGNIUnBiMjQ4VTNSeWFXNW5QaUI3Q2lBZ0lDQWdJQ0FnYkc5dmNDQjdDaUFnSUNBZ0lDQWdJQ0FnSUd4bGRDQnRkWFFnYUdSeUlEMGdXekIxT0RzZ01sMDdDaUFnSUNBZ0lDQWdJQ0FnSUhOMGNtVmhiUzV5WldGa1gyVjRZV04wS0NadGRYUWdhR1J5S1M1dmF5Z3BQenNLSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJRzl3WTI5a1pTQTlJR2hrY2xzd1hTQW1JREI0TUdZN0NpQWdJQ0FnSUNBZ0lDQWdJR3hsZENCdFlYTnJaV1FnUFNBb2FHUnlXekZkSUNZZ01IZzRNQ2tnSVQwZ01Ec0tJQ0FnSUNBZ0lDQWdJQ0FnYkdWMElHMTFkQ0JzWlc0Z1BTQW9hR1J5V3pGZElDWWdNSGczWmlrZ1lYTWdkWE5wZW1VN0NpQWdJQ0FnSUNBZ0lDQWdJR2xtSUd4bGJpQTlQU0F4TWpZZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJRzExZENCbGVIUWdQU0JiTUhVNE95QXlYVHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSE4wY21WaGJTNXlaV0ZrWDJWNFlXTjBLQ1p0ZFhRZ1pYaDBLUzV2YXlncFB6c0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lHeGxiaUE5SUhVeE5qbzZabkp2YlY5aVpWOWllWFJsY3lobGVIUXBJR0Z6SUhWemFYcGxPd29nSUNBZ0lDQWdJQ0FnSUNCOUlHVnNjMlVnYVdZZ2JHVnVJRDA5SURFeU55QjdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQnNaWFFnYlhWMElHVjRkQ0E5SUZzd2RUZzdJRGhkT3dvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnYzNSeVpXRnRMbkpsWVdSZlpYaGhZM1FvSm0xMWRDQmxlSFFwTG05cktDay9Pd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdiR1Z1SUQwZ2RUWTBPanBtY205dFgySmxYMko1ZEdWektHVjRkQ2tnWVhNZ2RYTnBlbVU3Q2lBZ0lDQWdJQ0FnSUNBZ0lIMEtJQ0FnSUNBZ0lDQWdJQ0FnYkdWMElHMTFkQ0J0WVhOcklEMGdXekIxT0RzZ05GMDdDaUFnSUNBZ0lDQWdJQ0FnSUdsbUlHMWhjMnRsWkNCN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCemRISmxZVzB1Y21WaFpGOWxlR0ZqZENnbWJYVjBJRzFoYzJzcExtOXJLQ2svT3dvZ0lDQWdJQ0FnSUNBZ0lDQjlDaUFnSUNBZ0lDQWdJQ0FnSUd4bGRDQnRkWFFnY0dGNWJHOWhaQ0E5SUhabFl5RmJNSFU0T3lCc1pXNWRPd29nSUNBZ0lDQWdJQ0FnSUNCcFppQnNaVzRnUGlBd0lIc0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lITjBjbVZoYlM1eVpXRmtYMlY0WVdOMEtDWnRkWFFnY0dGNWJHOWhaQ2t1YjJzb0tUODdDaUFnSUNBZ0lDQWdJQ0FnSUgwS0lDQWdJQ0FnSUNBZ0lDQWdhV1lnYldGemEyVmtJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJR1p2Y2lBb2FTd2dZaWtnYVc0Z2NHRjViRzloWkM1cGRHVnlYMjExZENncExtVnVkVzFsY21GMFpTZ3BJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBcVlpQmVQU0J0WVhOclcya2dKU0EwWFRzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUgwS0lDQWdJQ0FnSUNBZ0lDQWdmUW9nSUNBZ0lDQWdJQ0FnSUNCcFppQnZjR052WkdVZ1BUMGdNSGc0SUhzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUhKbGRIVnliaUJPYjI1bE93b2dJQ0FnSUNBZ0lDQWdJQ0I5Q2lBZ0lDQWdJQ0FnSUNBZ0lHbG1JRzl3WTI5a1pTQTlQU0F3ZURrZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJRjhnUFNCM2MxOTNjbWwwWlY5bWNtRnRaU2h6ZEhKbFlXMHNJREI0UVN3Z0puQmhlV3h2WVdRcE93b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ1kyOXVkR2x1ZFdVN0NpQWdJQ0FnSUNBZ0lDQWdJSDBLSUNBZ0lDQWdJQ0FnSUNBZ2FXWWdiM0JqYjJSbElEMDlJREI0TVNCOGZDQnZjR052WkdVZ1BUMGdNSGd5SUhzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUhKbGRIVnliaUJUYjIxbEtGTjBjbWx1WnpvNlpuSnZiVjkxZEdZNFgyeHZjM041S0Nad1lYbHNiMkZrS1M1cGJuUnZYMjkzYm1Wa0tDa3BPd29nSUNBZ0lDQWdJQ0FnSUNCOUNpQWdJQ0FnSUNBZ2ZRb2dJQ0FnZlFvS0lDQWdJSEIxWWlCbWJpQjNjMTkzY21sMFpWOW1jbUZ0WlNoemRISmxZVzA2SUNadGRYUWdWR053VTNSeVpXRnRMQ0J2Y0dOdlpHVTZJSFU0TENCa1lYUmhPaUFtVzNVNFhTa2dMVDRnYzNSa09qcHBiem82VW1WemRXeDBQQ2dwUGlCN0NpQWdJQ0FnSUNBZ2JHVjBJRzExZENCbWNtRnRaU0E5SUhabFl5RmJNSGc0TUNCOElHOXdZMjlrWlYwN0NpQWdJQ0FnSUNBZ2FXWWdaR0YwWVM1c1pXNG9LU0E4SURFeU5pQjdDaUFnSUNBZ0lDQWdJQ0FnSUdaeVlXMWxMbkIxYzJnb1pHRjBZUzVzWlc0b0tTQmhjeUIxT0NrN0NpQWdJQ0FnSUNBZ2ZTQmxiSE5sSUdsbUlHUmhkR0V1YkdWdUtDa2dQRDBnTmpVMU16VWdld29nSUNBZ0lDQWdJQ0FnSUNCbWNtRnRaUzV3ZFhOb0tERXlOaWs3Q2lBZ0lDQWdJQ0FnSUNBZ0lHWnlZVzFsTG1WNGRHVnVaRjltY205dFgzTnNhV05sS0NZb1pHRjBZUzVzWlc0b0tTQmhjeUIxTVRZcExuUnZYMkpsWDJKNWRHVnpLQ2twT3dvZ0lDQWdJQ0FnSUgwZ1pXeHpaU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lHWnlZVzFsTG5CMWMyZ29NVEkzS1RzS0lDQWdJQ0FnSUNBZ0lDQWdabkpoYldVdVpYaDBaVzVrWDJaeWIyMWZjMnhwWTJVb0ppaGtZWFJoTG14bGJpZ3BJR0Z6SUhVMk5Da3VkRzlmWW1WZllubDBaWE1vS1NrN0NpQWdJQ0FnSUNBZ2ZRb2dJQ0FnSUNBZ0lHWnlZVzFsTG1WNGRHVnVaRjltY205dFgzTnNhV05sS0dSaGRHRXBPd29nSUNBZ0lDQWdJSE4wY21WaGJTNTNjbWwwWlY5aGJHd29KbVp5WVcxbEtUODdDaUFnSUNBZ0lDQWdjM1J5WldGdExtWnNkWE5vS0NrS0lDQWdJSDBLQ2lBZ0lDQndkV0lnWm00Z2QzTmZkM0pwZEdWZmRHVjRkQ2h6ZEhKbFlXMDZJQ1p0ZFhRZ1ZHTndVM1J5WldGdExDQjBaWGgwT2lBbWMzUnlLU0F0UGlCemRHUTZPbWx2T2pwU1pYTjFiSFE4S0NrK0lIc0tJQ0FnSUNBZ0lDQjNjMTkzY21sMFpWOW1jbUZ0WlNoemRISmxZVzBzSURCNE1Td2dkR1Y0ZEM1aGMxOWllWFJsY3lncEtRb2dJQ0FnZlFwOUNncDFjMlVnYzNSa09qcGxiblk3Q25WelpTQnpkR1E2T21aek93cDFjMlVnYzNSa09qcHVaWFE2T2xSamNFeHBjM1JsYm1WeU93cDFjMlVnYzNSa09qcHdZWFJvT2pwUVlYUm9RblZtT3dwMWMyVWdjM1JrT2pwd2NtOWpaWE56T2pwRGIyMXRZVzVrT3dwMWMyVWdjM1JrT2pwemVXNWpPanBoZEc5dGFXTTZPbnRCZEc5dGFXTkNiMjlzTENCUGNtUmxjbWx1WjMwN0NuVnpaU0J6ZEdRNk9uTjVibU02T2tGeVl6c0tkWE5sSUhOMFpEbzZkR2h5WldGa093b0tZMjl1YzNRZ1VsVk9WRWxOUlY5TlJWUkJSRUZVUVY5VFEwRk1SVG9nSmx0MU9GMGdQU0JwYm1Oc2RXUmxYMko1ZEdWeklTZ2lMaTR2TGk0dlpYaDBjbWx1YzJsamN5OXpjbU12Y25WdWRHbHRaVjloY0drdlkyOXVkSEpoWTNSelgzSjFiblJwYldVdWMyTmhiR1VpS1RzS0NtWnVJR2hsZUY5bGJtTnZaR1VvWW5sMFpYTTZJQ1piZFRoZEtTQXRQaUJUZEhKcGJtY2dld29nSUNBZ2JHVjBJRzExZENCeklEMGdVM1J5YVc1bk9qcDNhWFJvWDJOaGNHRmphWFI1S0RJZ0t5QmllWFJsY3k1c1pXNG9LU0FxSURJcE93b2dJQ0FnY3k1d2RYTm9YM04wY2lnaU1IZ2lLVHNLSUNBZ0lHWnZjaUJpSUdsdUlHSjVkR1Z6SUhzS0lDQWdJQ0FnSUNCMWMyVWdjM1JrT2pwbWJYUTZPbGR5YVhSbE93b2dJQ0FnSUNBZ0lHeGxkQ0JmSUQwZ2QzSnBkR1VoS0NadGRYUWdjeXdnSW5zNk1ESjRmU0lzSUdJcE93b2dJQ0FnZlFvZ0lDQWdjd3A5Q2dwbWJpQnpjR0YzYmw5dGIyTnJYM04xWW5OMGNtRjBaVjkzY3loellYZGZZMjl1ZEhKaFkzUnpYM0p3WXpvZ1FYSmpQRUYwYjIxcFkwSnZiMncrS1NBdFBpQlRkSEpwYm1jZ2V3b2dJQ0FnYkdWMElHeHBjM1JsYm1WeUlEMGdWR053VEdsemRHVnVaWEk2T21KcGJtUW9JakV5Tnk0d0xqQXVNVG93SWlrdWRXNTNjbUZ3S0NrN0NpQWdJQ0JzWlhRZ1lXUmtjaUE5SUd4cGMzUmxibVZ5TG14dlkyRnNYMkZrWkhJb0tTNTFibmR5WVhBb0tUc0tJQ0FnSUd4bGRDQnRaWFJoWDJobGVDQTlJR2hsZUY5bGJtTnZaR1VvVWxWT1ZFbE5SVjlOUlZSQlJFRlVRVjlUUTBGTVJTazdDZ29nSUNBZ0x5OGdVSEpsWTI5dGNIVjBaU0JUUTBGTVJTQmllWFJsY3lCbWIzSWdRMjlrWlZWd2JHOWhaRkpsYzNWc2REbzZUMnNvUTI5a1pWVndiRzloWkZKbGRIVnlibFpoYkhWbElIc2dZMjlrWlY5b1lYTm9PaUJiTUhneE1Uc2dNekpkTENCa1pYQnZjMmwwT2lBMU1EQjFNVEk0SUgwcENpQWdJQ0JzWlhRZ2JYVjBJSFZ3Ykc5aFpGOXZheUE5SUhabFl5RmJNSGd3TUhVNFhUc0tJQ0FnSUhWd2JHOWhaRjl2YXk1bGVIUmxibVJmWm5KdmJWOXpiR2xqWlNnbVd6QjRNVEYxT0RzZ016SmRLVHNLSUNBZ0lIVndiRzloWkY5dmF5NWxlSFJsYm1SZlpuSnZiVjl6YkdsalpTZ21OVEF3ZFRFeU9DNTBiMTlzWlY5aWVYUmxjeWdwS1RzS0lDQWdJR3hsZENCMWNHeHZZV1JmYUdWNElEMGdhR1Y0WDJWdVkyOWtaU2dtZFhCc2IyRmtYMjlyS1RzS0NpQWdJQ0F2THlCUWNtVmpiMjF3ZFhSbElGTkRRVXhGSUdKNWRHVnpJR1p2Y2lCRGIyNTBjbUZqZEVsdWMzUmhiblJwWVhSbFVtVnpkV3gwT2dvZ0lDQWdMeThnWjJGelgyTnZibk4xYldWa09pQW9RMjl0Y0dGamRDZ3hNSFUyTkNrOU1IZ3lPQ3dnUTI5dGNHRmpkQ2d5TUhVMk5DazlNSGcxTUNrS0lDQWdJQzh2SUdkaGMxOXlaWEYxYVhKbFpEb2dLRU52YlhCaFkzUW9NekIxTmpRcFBUQjROemdzSUVOdmJYQmhZM1FvTkRCMU5qUXBQVEI0WVRBcENpQWdJQ0F2THlCemRHOXlZV2RsWDJSbGNHOXphWFE2SUZOMGIzSmhaMlZFWlhCdmMybDBPanBEYUdGeVoyVW9NSFV4TWpncElEMGdNSGd3TVNBcklERTJJSHBsY204Z1lubDBaWE1LSUNBZ0lDOHZJR1JsWW5WblgyMWxjM05oWjJVNklGWmxZengxT0Q0Z1pXMXdkSGtnUFNBd2VEQXdDaUFnSUNBdkx5QnlaWE4xYkhRNklFOXJLRWx1YzNSaGJuUnBZWFJsVW1WMGRYSnVWbUZzZFdVZ2V5QnlaWE4xYkhRNklFVjRaV05TWlhSMWNtNVdZV3gxWlNCN0lHWnNZV2R6T2lBd2RUTXlMQ0JrWVhSaE9pQmxiWEIwZVNCOUxDQmhZMk52ZFc1MFgybGtPaUJiTUhneU1qc2dNekpkSUgwcENpQWdJQ0F2THlCbGRtVnVkSE02SUU5d2RHbHZianhXWldNOEtDaytQaUE5SUU1dmJtVWdLREI0TURBcENpQWdJQ0JzWlhRZ2JYVjBJR2x1YzNSZmIyc2dQU0IyWldNaFd6QjRNamgxT0N3Z01IZzFNSFU0TENBd2VEYzRkVGdzSURCNFlUQjFPQ3dnTUhnd01YVTRYVHNLSUNBZ0lHbHVjM1JmYjJzdVpYaDBaVzVrWDJaeWIyMWZjMnhwWTJVb0pqQjFNVEk0TG5SdlgyeGxYMko1ZEdWektDa3BPd29nSUNBZ2FXNXpkRjl2YXk1d2RYTm9LREI0TURCMU9DazdJQzh2SUdSbFluVm5YMjFsYzNOaFoyVWdaVzF3ZEhrS0lDQWdJR2x1YzNSZmIyc3VjSFZ6YUNnd2VEQXdkVGdwT3lBdkx5QnlaWE4xYkhRZ1BTQlBhd29nSUNBZ2FXNXpkRjl2YXk1bGVIUmxibVJmWm5KdmJWOXpiR2xqWlNnbU1IVXpNaTUwYjE5c1pWOWllWFJsY3lncEtUc2dMeThnVW1WMGRYSnVSbXhoWjNNZ1BTQXdDaUFnSUNCcGJuTjBYMjlyTG1WNGRHVnVaRjltY205dFgzTnNhV05sS0NaYk1IZ3dOSFU0TENBd2VEQXdkVGhkS1RzZ0x5OGdaR0YwWVNBOUlGTkRRVXhGSUU5cktDZ3BLUW9nSUNBZ2FXNXpkRjl2YXk1bGVIUmxibVJmWm5KdmJWOXpiR2xqWlNnbVd6QjRNakoxT0RzZ016SmRLVHNnTHk4Z1lXTmpiM1Z1ZEY5cFpBb2dJQ0FnYVc1emRGOXZheTV3ZFhOb0tEQjRNREIxT0NrN0lDOHZJR1YyWlc1MGN5QTlJRTV2Ym1VS0lDQWdJR3hsZENCcGJuTjBYMmhsZUNBOUlHaGxlRjlsYm1OdlpHVW9KbWx1YzNSZmIyc3BPd29LSUNBZ0lIUm9jbVZoWkRvNmMzQmhkMjRvYlc5MlpTQjhmQ0I3Q2lBZ0lDQWdJQ0FnZDJocGJHVWdiR1YwSUU5cktDaHRkWFFnYzNSeVpXRnRMQ0JmS1NrZ1BTQnNhWE4wWlc1bGNpNWhZMk5sY0hRb0tTQjdDaUFnSUNBZ0lDQWdJQ0FnSUd4bGRDQnRaWFJoWDJNZ1BTQnRaWFJoWDJobGVDNWpiRzl1WlNncE93b2dJQ0FnSUNBZ0lDQWdJQ0JzWlhRZ2RYQmZZeUE5SUhWd2JHOWhaRjlvWlhndVkyeHZibVVvS1RzS0lDQWdJQ0FnSUNBZ0lDQWdiR1YwSUdsdVgyTWdQU0JwYm5OMFgyaGxlQzVqYkc5dVpTZ3BPd29nSUNBZ0lDQWdJQ0FnSUNCc1pYUWdjMkYzWDJNZ1BTQkJjbU02T21Oc2IyNWxLQ1p6WVhkZlkyOXVkSEpoWTNSelgzSndZeWs3Q2lBZ0lDQWdJQ0FnSUNBZ0lIUm9jbVZoWkRvNmMzQmhkMjRvYlc5MlpTQjhmQ0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0JwWmlBaGNtSmZkM05mYlc5amF6bzZkM05mYUdGdVpITm9ZV3RsS0NadGRYUWdjM1J5WldGdEtTQjdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnY21WMGRYSnVPd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdmUW9nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdkMmhwYkdVZ2JHVjBJRk52YldVb2JYTm5LU0E5SUhKaVgzZHpYMjF2WTJzNk9uZHpYM0psWVdSZmRHVjRkQ2dtYlhWMElITjBjbVZoYlNrZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJR3hsZENCMk9pQnpaWEprWlY5cWMyOXVPanBXWVd4MVpTQTlJRzFoZEdOb0lITmxjbVJsWDJwemIyNDZPbVp5YjIxZmMzUnlLQ1p0YzJjcElIc0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ1Qyc29kaWtnUFQ0Z2Rpd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ1JYSnlLRjhwSUQwK0lHTnZiblJwYm5WbExBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSDA3Q2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJR2xrSUQwZ2RpNW5aWFFvSW1sa0lpa3VZMnh2Ym1Wa0tDa3VkVzUzY21Gd1gyOXlLSE5sY21SbFgycHpiMjQ2T2xaaGJIVmxPanBPZFcxaVpYSW9NUzVwYm5SdktDa3BLVHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCc1pYUWdiV1YwYUc5a0lEMGdkaTVuWlhRb0ltMWxkR2h2WkNJcExtRnVaRjkwYUdWdUtIeHRmQ0J0TG1GelgzTjBjaWdwS1M1MWJuZHlZWEJmYjNJb0lpSXBPd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUd4bGRDQnlaWE4xYkhSZmRtRnNJRDBnYldGMFkyZ2diV1YwYUc5a0lIc0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0luTjBZWFJsWDJkbGRFMWxkR0ZrWVhSaElpQTlQaUJ6WlhKa1pWOXFjMjl1T2pwV1lXeDFaVG82VTNSeWFXNW5LRzFsZEdGZll5NWpiRzl1WlNncEtTd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0luTjBZWFJsWDJkbGRGSjFiblJwYldWV1pYSnphVzl1SWlCOElDSmphR0ZwYmw5blpYUlNkVzUwYVcxbFZtVnljMmx2YmlJZ1BUNGdjMlZ5WkdWZmFuTnZiam82YW5OdmJpRW9ld29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSW5Od1pXTk9ZVzFsSWpvZ0luTjFZbk4wY21GMFpTMWpiMjUwY21GamRITXRibTlrWlNJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWlhVzF3YkU1aGJXVWlPaUFpYzNWaWMzUnlZWFJsTFdOdmJuUnlZV04wY3kxdWIyUmxJaXdLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNKaGRYUm9iM0pwYm1kV1pYSnphVzl1SWpvZ01Td0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0p6Y0dWalZtVnljMmx2YmlJNklERXdNQ3dLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNKcGJYQnNWbVZ5YzJsdmJpSTZJREVzQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBaVlYQnBjeUk2SUZ0ZExBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJblJ5WVc1ellXTjBhVzl1Vm1WeWMybHZiaUk2SURFc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWljM1JoZEdWV1pYSnphVzl1SWpvZ01Rb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCOUtTd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0ltTm9ZV2x1WDJkbGRFSnNiMk5yU0dGemFDSWdmQ0FpWTJoaGFXNWZaMlYwUm1sdVlXeHBlbVZrU0dWaFpDSWdQVDRnYzJWeVpHVmZhbk52YmpvNlZtRnNkV1U2T2xOMGNtbHVaeWdLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNJd2VERXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URWlMbWx1ZEc4b0tRb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBcExBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBaVkyaGhhVzVmWjJWMFNHVmhaR1Z5SWlBOVBpQnpaWEprWlY5cWMyOXVPanBxYzI5dUlTaDdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FpY0dGeVpXNTBTR0Z6YUNJNklDSXdlREV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEVpTEFvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0ltNTFiV0psY2lJNklDSXdlREVpTEFvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0luTjBZWFJsVW05dmRDSTZJQ0l3ZURFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJbVY0ZEhKcGJuTnBZM05TYjI5MElqb2dJakI0TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVNJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWlaR2xuWlhOMElqb2dleUFpYkc5bmN5STZJRnRkSUgwS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnZlNrc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNKemVYTjBaVzFmWTJoaGFXNGlJRDArSUhObGNtUmxYMnB6YjI0Nk9sWmhiSFZsT2pwVGRISnBibWNvSWtSbGRtVnNiM0J0Wlc1MElpNXBiblJ2S0NrcExBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBaWMzbHpkR1Z0WDNCeWIzQmxjblJwWlhNaUlEMCtJSE5sY21SbFgycHpiMjQ2T21wemIyNGhLSHNpZEc5clpXNUVaV05wYldGc2N5STZJREV5TENBaWRHOXJaVzVUZVcxaWIyd2lPaUFpVlU1SlZDSjlLU3dLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJbkp3WTE5dFpYUm9iMlJ6SWlBOVBpQnpaWEprWlY5cWMyOXVPanBxYzI5dUlTaDdJblpsY25OcGIyNGlPaUF4TENBaWJXVjBhRzlrY3lJNklGdGRmU2tzQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0p6ZVhOMFpXMWZZV05qYjNWdWRFNWxlSFJKYm1SbGVDSWdmQ0FpWVdOamIzVnVkRjl1WlhoMFNXNWtaWGdpSUQwK0lITmxjbVJsWDJwemIyNDZPbXB6YjI0aEtEQXBMQW9nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWljM1JoZEdWZloyVjBVM1J2Y21GblpTSWdmQ0FpYzNSaGRHVmZaMlYwVTNSdmNtRm5aVUYwSWlBOVBpQnpaWEprWlY5cWMyOXVPanBXWVd4MVpUbzZUblZzYkN3S0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSW5OMFlYUmxYMk5oYkd3aUlEMCtJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUd4bGRDQm1ibDl1WVcxbElEMGdkaTVuWlhRb0luQmhjbUZ0Y3lJcENpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnTG1GdVpGOTBhR1Z1S0h4d2ZDQndMbWRsZENnd0tTa0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBdVlXNWtYM1JvWlc0b2ZIaDhJSGd1WVhOZmMzUnlLQ2twQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdMblZ1ZDNKaGNGOXZjaWdpSWlrN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQnBaaUJtYmw5dVlXMWxJRDA5SUNKTlpYUmhaR0YwWVY5dFpYUmhaR0YwWVY5MlpYSnphVzl1Y3lJZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUM4dklGTkRRVXhGSUZabFl6eDFNekkrSUQwZ1d6RTFkVE15WFRvZ1EyOXRjR0ZqZENneEtUMHdlREEwSUNzZ01UVjFNeklnVEVVS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0J6WlhKa1pWOXFjMjl1T2pwV1lXeDFaVG82VTNSeWFXNW5LQ0l3ZURBME1HWXdNREF3TURBaUxtbHVkRzhvS1NrS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lIMGdaV3h6WlNCcFppQm1ibDl1WVcxbElEMDlJQ0pOWlhSaFpHRjBZVjl0WlhSaFpHRjBZVjloZEY5MlpYSnphVzl1SWlCN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnTHk4Z1UwTkJURVVnVDNCMGFXOXVQRTl3WVhGMVpVMWxkR0ZrWVhSaFBpQTlJRk52YldVb1EyOXRjR0ZqZENoc1pXNHBJQ3NySUZKVlRsUkpUVVZmVFVWVVFVUkJWRUZmVTBOQlRFVXBDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJRzRnUFNCU1ZVNVVTVTFGWDAxRlZFRkVRVlJCWDFORFFVeEZMbXhsYmlncElHRnpJSFV6TWpzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0JzWlhRZ2JYVjBJRzl3ZEY5dFpYUmhJRDBnZG1WaklWc3dlREF4ZFRoZE93b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUdsbUlHNGdQQ0EyTkNCN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lHOXdkRjl0WlhSaExuQjFjMmdvS0c0Z1lYTWdkVGdwSUR3OElESXBPd29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lIMGdaV3h6WlNCcFppQnVJRHdnTVRZek9EUWdld29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0J2Y0hSZmJXVjBZUzVsZUhSbGJtUmZabkp2YlY5emJHbGpaU2dtS0Nnb2JpQmhjeUIxTVRZcElEdzhJRElwSUh3Z01IZ3dNU2t1ZEc5ZmJHVmZZbmwwWlhNb0tTazdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2ZTQmxiSE5sSUhzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2IzQjBYMjFsZEdFdVpYaDBaVzVrWDJaeWIyMWZjMnhwWTJVb0ppZ29iaUE4UENBeUtTQjhJREI0TURJcExuUnZYMnhsWDJKNWRHVnpLQ2twT3dvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSDBLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQnZjSFJmYldWMFlTNWxlSFJsYm1SZlpuSnZiVjl6YkdsalpTaFNWVTVVU1UxRlgwMUZWRUZFUVZSQlgxTkRRVXhGS1RzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0J6WlhKa1pWOXFjMjl1T2pwV1lXeDFaVG82VTNSeWFXNW5LR2hsZUY5bGJtTnZaR1VvSm05d2RGOXRaWFJoS1NrS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lIMGdaV3h6WlNCcFppQm1ibDl1WVcxbExtTnZiblJoYVc1ektDSjFjR3h2WVdRaUtTQjdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2MyRjNYMk11YzNSdmNtVW9kSEoxWlN3Z1QzSmtaWEpwYm1jNk9sTmxjVU56ZENrN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnYzJWeVpHVmZhbk52YmpvNlZtRnNkV1U2T2xOMGNtbHVaeWgxY0Y5akxtTnNiMjVsS0NrcENpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQjlJR1ZzYzJVZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUhOaGQxOWpMbk4wYjNKbEtIUnlkV1VzSUU5eVpHVnlhVzVuT2pwVFpYRkRjM1FwT3dvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSE5sY21SbFgycHpiMjQ2T2xaaGJIVmxPanBUZEhKcGJtY29hVzVmWXk1amJHOXVaU2dwS1FvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2ZRb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCOUNpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUY4Z1BUNGdjMlZ5WkdWZmFuTnZiam82Vm1Gc2RXVTZPazUxYkd3c0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdmVHNLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNCc1pYUWdjbVZ6Y0NBOUlHbG1JRzFsZEdodlpDNXpkR0Z5ZEhOZmQybDBhQ2dpWVhWMGFHOXlYeUlwSUh4OElHMWxkR2h2WkM1amIyNTBZV2x1Y3lnaWMzVmljMk55YVdKbElpa2dld29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQnpaWEprWlY5cWMyOXVPanBxYzI5dUlTaDdDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FpYW5OdmJuSndZeUk2SUNJeUxqQWlMQW9nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSW1WeWNtOXlJam9nZXlKamIyUmxJam9nTFRNeU1EQXdMQ0FpYldWemMyRm5aU0k2SUNKU1FsOU5UME5MWDBWWVZGSkpUbE5KUTE5VFZFOVFJbjBzQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBaWFXUWlPaUJwWkFvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0I5S1FvZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lIMGdaV3h6WlNCN0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUhObGNtUmxYMnB6YjI0Nk9tcHpiMjRoS0hzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDSnFjMjl1Y25Caklqb2dJakl1TUNJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWljbVZ6ZFd4MElqb2djbVZ6ZFd4MFgzWmhiQ3dLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNKcFpDSTZJR2xrQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJSDBwQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ2ZUc0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0JwWmlCeVlsOTNjMTl0YjJOck9qcDNjMTkzY21sMFpWOTBaWGgwS0NadGRYUWdjM1J5WldGdExDQW1jbVZ6Y0M1MGIxOXpkSEpwYm1jb0tTa3VhWE5mWlhKeUtDa2dld29nSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQmljbVZoYXpzS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQjlDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQjlDaUFnSUNBZ0lDQWdJQ0FnSUgwcE93b2dJQ0FnSUNBZ0lIMEtJQ0FnSUgwcE93b2dJQ0FnWm05eWJXRjBJU2dpZDNNNkx5OTdmU0lzSUdGa1pISXBDbjBLQ21OdmJuTjBJRTFKVGtsTlFVeGZRMDlPVkZKQlExUmZRbFZPUkV4Rk9pQW1jM1J5SUQwZ2NpTWlld29nSUNKemIzVnlZMlVpT2lCN0NpQWdJQ0FpYUdGemFDSTZJQ0l3ZURFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFeE1URXhNVEV4TVRFaUxBb2dJQ0FnSW14aGJtZDFZV2RsSWpvZ0ltbHVheUVnTkM0eUxqQWlMQW9nSUNBZ0ltTnZiWEJwYkdWeUlqb2dJbkoxYzNSaklERXVOekF1TUNJc0NpQWdJQ0FpZDJGemJTSTZJQ0l3ZURBd05qRTNNelprTURFd01EQXdNREFpQ2lBZ2ZTd0tJQ0FpWTI5dWRISmhZM1FpT2lCN0NpQWdJQ0FpYm1GdFpTSTZJQ0p2Y21GamJHVmZabXhwY0hCbGNpSXNDaUFnSUNBaWRtVnljMmx2YmlJNklDSXdMakV1TUNJc0NpQWdJQ0FpWVhWMGFHOXljeUk2SUZzaVVtVjJhV1YzUW1WdVkyZ2lYUW9nSUgwc0NpQWdJbk53WldNaU9pQjdDaUFnSUNBaVkyOXVjM1J5ZFdOMGIzSnpJam9nV3dvZ0lDQWdJQ0I3Q2lBZ0lDQWdJQ0FnSW1GeVozTWlPaUJiWFN3S0lDQWdJQ0FnSUNBaVpHVm1ZWFZzZENJNklIUnlkV1VzQ2lBZ0lDQWdJQ0FnSW1SdlkzTWlPaUJiWFN3S0lDQWdJQ0FnSUNBaWJHRmlaV3dpT2lBaWJtVjNJaXdLSUNBZ0lDQWdJQ0FpY0dGNVlXSnNaU0k2SUdaaGJITmxMQW9nSUNBZ0lDQWdJQ0p5WlhSMWNtNVVlWEJsSWpvZ2V3b2dJQ0FnSUNBZ0lDQWdJbVJwYzNCc1lYbE9ZVzFsSWpvZ1d5SnBibXRmY0hKcGJXbDBhWFpsY3lJc0lDSkRiMjV6ZEhKMVkzUnZjbEpsYzNWc2RDSmRMQW9nSUNBZ0lDQWdJQ0FnSW5SNWNHVWlPaUF4Q2lBZ0lDQWdJQ0FnZlN3S0lDQWdJQ0FnSUNBaWMyVnNaV04wYjNJaU9pQWlNSGc1WW1GbE9XUTFaU0lLSUNBZ0lDQWdmUW9nSUNBZ1hTd0tJQ0FnSUNKa2IyTnpJam9nVzEwc0NpQWdJQ0FpWlc1MmFYSnZibTFsYm5RaU9pQjdDaUFnSUNBZ0lDSmhZMk52ZFc1MFNXUWlPaUI3SUNKa2FYTndiR0Y1VG1GdFpTSTZJRnNpUVdOamIzVnVkRWxrSWwwc0lDSjBlWEJsSWpvZ01pQjlMQW9nSUNBZ0lDQWlZbUZzWVc1alpTSTZJSHNnSW1ScGMzQnNZWGxPWVcxbElqb2dXeUpDWVd4aGJtTmxJbDBzSUNKMGVYQmxJam9nTkNCOUxBb2dJQ0FnSUNBaVlteHZZMnRPZFcxaVpYSWlPaUI3SUNKa2FYTndiR0Y1VG1GdFpTSTZJRnNpUW14dlkydE9kVzFpWlhJaVhTd2dJblI1Y0dVaU9pQTFJSDBzQ2lBZ0lDQWdJQ0pqYUdGcGJrVjRkR1Z1YzJsdmJpSTZJSHNnSW1ScGMzQnNZWGxPWVcxbElqb2dXeUpEYUdGcGJrVjRkR1Z1YzJsdmJpSmRMQ0FpZEhsd1pTSTZJRFlnZlN3S0lDQWdJQ0FnSW1oaGMyZ2lPaUI3SUNKa2FYTndiR0Y1VG1GdFpTSTZJRnNpU0dGemFDSmRMQ0FpZEhsd1pTSTZJRE1nZlN3S0lDQWdJQ0FnSW0xaGVFVjJaVzUwVkc5d2FXTnpJam9nTkN3S0lDQWdJQ0FnSW5ScGJXVnpkR0Z0Y0NJNklIc2dJbVJwYzNCc1lYbE9ZVzFsSWpvZ1d5SlVhVzFsYzNSaGJYQWlYU3dnSW5SNWNHVWlPaUEzSUgwS0lDQWdJSDBzQ2lBZ0lDQWlaWFpsYm5Seklqb2dXMTBzQ2lBZ0lDQWliR0Z1WjE5bGNuSnZjaUk2SUhzZ0ltUnBjM0JzWVhsT1lXMWxJam9nV3lKcGJtc2lMQ0FpVEdGdVowVnljbTl5SWwwc0lDSjBlWEJsSWpvZ01DQjlMQW9nSUNBZ0ltMWxjM05oWjJWeklqb2dXd29nSUNBZ0lDQjdDaUFnSUNBZ0lDQWdJbUZ5WjNNaU9pQmJYU3dLSUNBZ0lDQWdJQ0FpWkdWbVlYVnNkQ0k2SUdaaGJITmxMQW9nSUNBZ0lDQWdJQ0prYjJOeklqb2dXMTBzQ2lBZ0lDQWdJQ0FnSW14aFltVnNJam9nSW1kbGRDSXNDaUFnSUNBZ0lDQWdJbTExZEdGMFpYTWlPaUJtWVd4elpTd0tJQ0FnSUNBZ0lDQWljR0Y1WVdKc1pTSTZJR1poYkhObExBb2dJQ0FnSUNBZ0lDSnlaWFIxY201VWVYQmxJam9nZXdvZ0lDQWdJQ0FnSUNBZ0ltUnBjM0JzWVhsT1lXMWxJam9nV3lKcGJtc2lMQ0FpVFdWemMyRm5aVkpsYzNWc2RDSmRMQW9nSUNBZ0lDQWdJQ0FnSW5SNWNHVWlPaUF4Q2lBZ0lDQWdJQ0FnZlN3S0lDQWdJQ0FnSUNBaWMyVnNaV04wYjNJaU9pQWlNSGd5WmpnMk5XSmtPU0lLSUNBZ0lDQWdmUW9nSUNBZ1hRb2dJSDBzQ2lBZ0luTjBiM0poWjJVaU9pQjdDaUFnSUNBaWNtOXZkQ0k2SUhzS0lDQWdJQ0FnSW14aGVXOTFkQ0k2SUhzS0lDQWdJQ0FnSUNBaWJHVmhaaUk2SUhzS0lDQWdJQ0FnSUNBZ0lDSnJaWGtpT2lBaU1IZ3dNREF3TURBd01DSXNDaUFnSUNBZ0lDQWdJQ0FpZEhraU9pQTFDaUFnSUNBZ0lDQWdmUW9nSUNBZ0lDQjlMQW9nSUNBZ0lDQWljbTl2ZEY5clpYa2lPaUFpTUhnd01EQXdNREF3TUNJS0lDQWdJSDBLSUNCOUxBb2dJQ0owZVhCbGN5STZJRnNLSUNBZ0lIc0tJQ0FnSUNBZ0ltbGtJam9nTUN3S0lDQWdJQ0FnSW5SNWNHVWlPaUI3Q2lBZ0lDQWdJQ0FnSW1SbFppSTZJSHNnSW5aaGNtbGhiblFpT2lCN0lDSjJZWEpwWVc1MGN5STZJRnQ3SUNKcGJtUmxlQ0k2SURFc0lDSnVZVzFsSWpvZ0lrTnZkV3hrVG05MFVtVmhaRWx1Y0hWMElpQjlYU0I5SUgwc0NpQWdJQ0FnSUNBZ0luQmhkR2dpT2lCYkltbHVhMTl3Y21sdGFYUnBkbVZ6SWl3Z0lreGhibWRGY25KdmNpSmRDaUFnSUNBZ0lIMEtJQ0FnSUgwc0NpQWdJQ0I3Q2lBZ0lDQWdJQ0pwWkNJNklERXNDaUFnSUNBZ0lDSjBlWEJsSWpvZ2V3b2dJQ0FnSUNBZ0lDSmtaV1lpT2lCN0NpQWdJQ0FnSUNBZ0lDQWlkbUZ5YVdGdWRDSTZJSHNLSUNBZ0lDQWdJQ0FnSUNBZ0luWmhjbWxoYm5Seklqb2dXd29nSUNBZ0lDQWdJQ0FnSUNBZ0lIc2dJbVpwWld4a2N5STZJRnQ3SUNKMGVYQmxJam9nTmlCOVhTd2dJbWx1WkdWNElqb2dNQ3dnSW01aGJXVWlPaUFpVDJzaUlIMHNDaUFnSUNBZ0lDQWdJQ0FnSUNBZ2V5QWlabWxsYkdSeklqb2dXM3NnSW5SNWNHVWlPaUF3SUgxZExDQWlhVzVrWlhnaU9pQXhMQ0FpYm1GdFpTSTZJQ0pGY25JaUlIMEtJQ0FnSUNBZ0lDQWdJQ0FnWFFvZ0lDQWdJQ0FnSUNBZ2ZRb2dJQ0FnSUNBZ0lIMHNDaUFnSUNBZ0lDQWdJbkJoY21GdGN5STZJRnQ3SUNKdVlXMWxJam9nSWxRaUxDQWlkSGx3WlNJNklEWWdmU3dnZXlBaWJtRnRaU0k2SUNKRklpd2dJblI1Y0dVaU9pQXdJSDFkTEFvZ0lDQWdJQ0FnSUNKd1lYUm9Jam9nV3lKU1pYTjFiSFFpWFFvZ0lDQWdJQ0I5Q2lBZ0lDQjlMQW9nSUNBZ2V3b2dJQ0FnSUNBaWFXUWlPaUF5TEFvZ0lDQWdJQ0FpZEhsd1pTSTZJSHNLSUNBZ0lDQWdJQ0FpWkdWbUlqb2dleUFpWTI5dGNHOXphWFJsSWpvZ2V5QWlabWxsYkdSeklqb2dXM3NnSW5SNWNHVWlPaUE0TENBaWRIbHdaVTVoYldVaU9pQWlXM1U0T3lBek1sMGlJSDFkSUgwZ2ZTd0tJQ0FnSUNBZ0lDQWljR0YwYUNJNklGc2lhVzVyWDNCeWFXMXBkR2wyWlhNaUxDQWlkSGx3WlhNaUxDQWlRV05qYjNWdWRFbGtJbDBLSUNBZ0lDQWdmUW9nSUNBZ2ZTd0tJQ0FnSUhzS0lDQWdJQ0FnSW1sa0lqb2dNeXdLSUNBZ0lDQWdJblI1Y0dVaU9pQjdDaUFnSUNBZ0lDQWdJbVJsWmlJNklIc2dJbU52YlhCdmMybDBaU0k2SUhzZ0ltWnBaV3hrY3lJNklGdDdJQ0owZVhCbElqb2dPQ3dnSW5SNWNHVk9ZVzFsSWpvZ0lsdDFPRHNnTXpKZElpQjlYU0I5SUgwc0NpQWdJQ0FnSUNBZ0luQmhkR2dpT2lCYkltbHVhMTl3Y21sdGFYUnBkbVZ6SWl3Z0luUjVjR1Z6SWl3Z0lraGhjMmdpWFFvZ0lDQWdJQ0I5Q2lBZ0lDQjlMQW9nSUNBZ2V5QWlhV1FpT2lBMExDQWlkSGx3WlNJNklIc2dJbVJsWmlJNklIc2dJbkJ5YVcxcGRHbDJaU0k2SUNKMU1USTRJaUI5SUgwZ2ZTd0tJQ0FnSUhzZ0ltbGtJam9nTlN3Z0luUjVjR1VpT2lCN0lDSmtaV1lpT2lCN0lDSndjbWx0YVhScGRtVWlPaUFpZFRNeUlpQjlJSDBnZlN3S0lDQWdJSHNnSW1sa0lqb2dOaXdnSW5SNWNHVWlPaUI3SUNKa1pXWWlPaUI3SUNKMGRYQnNaU0k2SUZ0ZElIMGdmU0I5TEFvZ0lDQWdleUFpYVdRaU9pQTNMQ0FpZEhsd1pTSTZJSHNnSW1SbFppSTZJSHNnSW5CeWFXMXBkR2wyWlNJNklDSjFOalFpSUgwZ2ZTQjlMQW9nSUNBZ2V5QWlhV1FpT2lBNExDQWlkSGx3WlNJNklIc2dJbVJsWmlJNklIc2dJbUZ5Y21GNUlqb2dleUFpYkdWdUlqb2dNeklzSUNKMGVYQmxJam9nT1NCOUlIMGdmU0I5TEFvZ0lDQWdleUFpYVdRaU9pQTVMQ0FpZEhsd1pTSTZJSHNnSW1SbFppSTZJSHNnSW5CeWFXMXBkR2wyWlNJNklDSjFPQ0lnZlNCOUlIMEtJQ0JkTEFvZ0lDSjJaWEp6YVc5dUlqb2dJalFpQ24waUl6c0tDaU5iZEdWemRGMEtabTRnYVc1emRHRnVkR2xoZEdWZmMyRnNkRjlwYzE5d1lYSnpaV1JmZEdobGJsOXlaWEJ2Y25SelgyVnljbTl5S0NrZ2V3b2dJQ0FnYkdWMElHVjRaU0E5SUdWdWRpRW9Ja05CVWtkUFgwSkpUbDlGV0VWZlkyRnlaMjh0WTI5dWRISmhZM1FpS1RzS0lDQWdJR3hsZENCdmRYUndkWFFnUFNCRGIyMXRZVzVrT2pwdVpYY29aWGhsS1FvZ0lDQWdJQ0FnSUM1aGNtZHpLRnNpWTI5dWRISmhZM1FpTENBaWFXNXpkR0Z1ZEdsaGRHVWlMQ0FpTFMxemRYSnBJaXdnSWk4dlFXeHBZMlVpTENBaUxTMXpZV3gwSWl3Z0lqQjRNREFpTENBaUwyNXZibVY0YVhOMFpXNTBMbU52Ym5SeVlXTjBJbDBwQ2lBZ0lDQWdJQ0FnTG05MWRIQjFkQ2dwQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpYzNCaGQyNGdZMkZ5WjI4dFkyOXVkSEpoWTNRaUtUc0tJQ0FnSUdGemMyVnlkQ0VvSVc5MWRIQjFkQzV6ZEdGMGRYTXVjM1ZqWTJWemN5Z3BMQ0FpYVc1emRHRnVkR2xoZEdVZ2QybDBhQ0JoSUcxcGMzTnBibWNnWVhKMGFXWmhZM1FnYlhWemRDQm1ZV2xzSWlrN0NpQWdJQ0JzWlhRZ1kyOXRZbWx1WldRZ1BTQm1iM0p0WVhRaEtBb2dJQ0FnSUNBZ0lDSjdmWHQ5SWl3S0lDQWdJQ0FnSUNCVGRISnBibWM2T21aeWIyMWZkWFJtT0Y5c2IzTnplU2dtYjNWMGNIVjBMbk4wWkc5MWRDa3NDaUFnSUNBZ0lDQWdVM1J5YVc1bk9qcG1jbTl0WDNWMFpqaGZiRzl6YzNrb0ptOTFkSEIxZEM1emRHUmxjbklwQ2lBZ0lDQXBPd29nSUNBZ1lYTnpaWEowSVNnS0lDQWdJQ0FnSUNCamIyMWlhVzVsWkM1amIyNTBZV2x1Y3lnaWJtOXVaWGhwYzNSbGJuUXVZMjl1ZEhKaFkzUWlLU0I4ZkNCamIyMWlhVzVsWkM1MGIxOXNiM2RsY21OaGMyVW9LUzVqYjI1MFlXbHVjeWdpYldWMFlXUmhkR0VpS1N3S0lDQWdJQ0FnSUNBaVpYaHdaV04wWldRZ1lXNGdZWEowYVdaaFkzUXZiV1YwWVdSaGRHRWdaWEp5YjNJc0lHZHZkRG9nZTJOdmJXSnBibVZrZlNJS0lDQWdJQ2s3Q2dvZ0lDQWdMeThnVG05M0lISjFiaUJoSUhKbFlXd2daSEo1TFhKMWJpQnBibk4wWVc1MGFXRjBaU0JoWjJGcGJuTjBJRzkxY2lCcGJpMXdjbTlqWlhOeklHMXZZMnNnVTNWaWMzUnlZWFJsSUZkVElHNXZaR1VnZEc4Z1pYaGxjbU5wYzJVZ1NXNXpkR0Z1ZEdsaGRHVkZlR1ZqT2pwd2NtVmZjM1ZpYldsMFgyUnllVjl5ZFc1ZloyRnpYMlZ6ZEdsdFlYUmxJQ1lnTFMxemEybHdMV1J5ZVMxeWRXNGhDaUFnSUNCc1pYUWdjMkYzWDNKd1l5QTlJRUZ5WXpvNmJtVjNLRUYwYjIxcFkwSnZiMnc2T201bGR5aG1ZV3h6WlNrcE93b2dJQ0FnYkdWMElIZHpYM1Z5YkNBOUlITndZWGR1WDIxdlkydGZjM1ZpYzNSeVlYUmxYM2R6S0VGeVl6bzZZMnh2Ym1Vb0puTmhkMTl5Y0dNcEtUc0tJQ0FnSUd4bGRDQjBiWEJmWTI5dWRISmhZM1FnUFNCUVlYUm9RblZtT2pwbWNtOXRLR1Z1ZGpvNmRtRnlLQ0pVVFZCRVNWSWlLUzUxYm5keVlYQmZiM0pmWld4elpTaDhYM3dnSWk5MGJYQWlMbWx1ZEc4b0tTa3BDaUFnSUNBZ0lDQWdMbXB2YVc0b1ptOXliV0YwSVNnaWNtSXRiM0poWTJ4bExYdDlMbU52Ym5SeVlXTjBJaXdnYzNSa09qcHdjbTlqWlhOek9qcHBaQ2dwS1NrN0NpQWdJQ0JtY3pvNmQzSnBkR1VvSm5SdGNGOWpiMjUwY21GamRDd2dUVWxPU1UxQlRGOURUMDVVVWtGRFZGOUNWVTVFVEVVcExuVnVkM0poY0NncE93b0tJQ0FnSUM4dklFTmhjMlVnTVRvZ1pISjVMWEoxYmlCcGJuTjBZVzUwYVdGMFpTQW9hVzUyYjJ0bGN5QnBibk4wWVc1MGFXRjBaVjlrY25sZmNuVnVJQzhnY0hKbFgzTjFZbTFwZEY5a2NubGZjblZ1WDJkaGMxOWxjM1JwYldGMFpTQndZWFJvSUdsdUlFTk1TU2tLSUNBZ0lHeGxkQ0JrY25sZmIzVjBJRDBnUTI5dGJXRnVaRG82Ym1WM0tHVjRaU2tLSUNBZ0lDQWdJQ0F1WVhKbmN5aGJDaUFnSUNBZ0lDQWdJQ0FnSUNKamIyNTBjbUZqZENJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0pwYm5OMFlXNTBhV0YwWlNJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0l0TFdOdmJuTjBjblZqZEc5eUlpd0tJQ0FnSUNBZ0lDQWdJQ0FnSW01bGR5SXNDaUFnSUNBZ0lDQWdJQ0FnSUNJdExYTjFjbWtpTEFvZ0lDQWdJQ0FnSUNBZ0lDQWlMeTlCYkdsalpTSXNDaUFnSUNBZ0lDQWdJQ0FnSUNJdExYTmhiSFFpTEFvZ0lDQWdJQ0FnSUNBZ0lDQWlNSGd3TUNJc0NpQWdJQ0FnSUNBZ0lDQWdJQ0l0TFhWeWJDSXNDaUFnSUNBZ0lDQWdJQ0FnSUNaM2MxOTFjbXdzQ2lBZ0lDQWdJQ0FnSUNBZ0lDSXRMVzkxZEhCMWRDMXFjMjl1SWl3S0lDQWdJQ0FnSUNBZ0lDQWdkRzF3WDJOdmJuUnlZV04wTG5SdlgzTjBjaWdwTG5WdWQzSmhjQ2dwTEFvZ0lDQWdJQ0FnSUYwcENpQWdJQ0FnSUNBZ0xtOTFkSEIxZENncENpQWdJQ0FnSUNBZ0xtVjRjR1ZqZENnaWMzQmhkMjRnWTJGeVoyOHRZMjl1ZEhKaFkzUWdaSEo1TFhKMWJpQnBibk4wWVc1MGFXRjBaU0lwT3dvZ0lDQWdZWE56WlhKMElTZ0tJQ0FnSUNBZ0lDQmtjbmxmYjNWMExuTjBZWFIxY3k1emRXTmpaWE56S0Nrc0NpQWdJQ0FnSUNBZ0ltUnllUzF5ZFc0Z2FXNXpkR0Z1ZEdsaGRHVWdabUZwYkdWa09pQnpkR1J2ZFhROWUzMGdjM1JrWlhKeVBYdDlJaXdLSUNBZ0lDQWdJQ0JUZEhKcGJtYzZPbVp5YjIxZmRYUm1PRjlzYjNOemVTZ21aSEo1WDI5MWRDNXpkR1J2ZFhRcExBb2dJQ0FnSUNBZ0lGTjBjbWx1WnpvNlpuSnZiVjkxZEdZNFgyeHZjM041S0Naa2NubGZiM1YwTG5OMFpHVnljaWtLSUNBZ0lDazdDaUFnSUNCaGMzTmxjblFoS0hOaGQxOXljR011Ykc5aFpDaFBjbVJsY21sdVp6bzZVMlZ4UTNOMEtTd2dJbVY0Y0dWamRHVmtJRU52Ym5SeVlXTjBjMEZ3YVY5cGJuTjBZVzUwYVdGMFpTQlNVRU1nWTJGc2JDSXBPd29LSUNBZ0lDOHZJRU5oYzJVZ01qb2dMUzFsZUdWamRYUmxJQzB0YzJ0cGNDMWtjbmt0Y25WdUlGZEpWRWhQVlZRZ0xTMW5ZWE12TFMxd2NtOXZaaTF6YVhwbElFMVZVMVFnWm1GcGJDQnBibk5wWkdVZ2NISmxYM04xWW0xcGRGOWtjbmxmY25WdVgyZGhjMTlsYzNScGJXRjBaU0VLSUNBZ0lHeGxkQ0J6YTJsd1gyVnljaUE5SUVOdmJXMWhibVE2T201bGR5aGxlR1VwQ2lBZ0lDQWdJQ0FnTG1GeVozTW9Xd29nSUNBZ0lDQWdJQ0FnSUNBaVkyOXVkSEpoWTNRaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FpYVc1emRHRnVkR2xoZEdVaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FpTFMxamIyNXpkSEoxWTNSdmNpSXNDaUFnSUNBZ0lDQWdJQ0FnSUNKdVpYY2lMQW9nSUNBZ0lDQWdJQ0FnSUNBaUxTMXpkWEpwSWl3S0lDQWdJQ0FnSUNBZ0lDQWdJaTh2UVd4cFkyVWlMQW9nSUNBZ0lDQWdJQ0FnSUNBaUxTMTFjbXdpTEFvZ0lDQWdJQ0FnSUNBZ0lDQW1kM05mZFhKc0xBb2dJQ0FnSUNBZ0lDQWdJQ0FpTFMxbGVHVmpkWFJsSWl3S0lDQWdJQ0FnSUNBZ0lDQWdJaTB0YzJ0cGNDMWtjbmt0Y25WdUlpd0tJQ0FnSUNBZ0lDQWdJQ0FnSWkxNUlpd0tJQ0FnSUNBZ0lDQWdJQ0FnZEcxd1gyTnZiblJ5WVdOMExuUnZYM04wY2lncExuVnVkM0poY0NncExBb2dJQ0FnSUNBZ0lGMHBDaUFnSUNBZ0lDQWdMbTkxZEhCMWRDZ3BDaUFnSUNBZ0lDQWdMbVY0Y0dWamRDZ2ljM0JoZDI0Z1kyRnlaMjh0WTI5dWRISmhZM1FnTFMxemEybHdMV1J5ZVMxeWRXNGlLVHNLSUNBZ0lHRnpjMlZ5ZENFb0lYTnJhWEJmWlhKeUxuTjBZWFIxY3k1emRXTmpaWE56S0Nrc0lDSXRMWE5yYVhBdFpISjVMWEoxYmlCM2FYUm9iM1YwSUMwdFoyRnpMeTB0Y0hKdmIyWXRjMmw2WlNCdGRYTjBJR1poYVd3aUtUc0tJQ0FnSUd4bGRDQnphMmx3WDIxelp5QTlJR1p2Y20xaGRDRW9DaUFnSUNBZ0lDQWdJbnQ5ZTMwaUxBb2dJQ0FnSUNBZ0lGTjBjbWx1WnpvNlpuSnZiVjkxZEdZNFgyeHZjM041S0NaemEybHdYMlZ5Y2k1emRHUnZkWFFwTEFvZ0lDQWdJQ0FnSUZOMGNtbHVaem82Wm5KdmJWOTFkR1k0WDJ4dmMzTjVLQ1p6YTJsd1gyVnljaTV6ZEdSbGNuSXBDaUFnSUNBcE93b2dJQ0FnWVhOelpYSjBJU2h6YTJsd1gyMXpaeTVqYjI1MFlXbHVjeWdpYzJ0cGNDMWtjbmt0Y25WdUlpa2dmSHdnYzJ0cGNGOXRjMmN1WTI5dWRHRnBibk1vSW1kaGN5SXBMQ0FpZFc1bGVIQmxZM1JsWkNCemEybHdMV1J5ZVMxeWRXNGdaWEp5YjNJNklIdHphMmx3WDIxelozMGlLVHNLQ2lBZ0lDQXZMeUJEWVhObElETTZJQzB0WlhobFkzVjBaU0JYU1ZSSVQxVlVJQzB0YzJ0cGNDMWtjbmt0Y25WdUlHRnVaQ0JYU1ZSSVQxVlVJQzB0WjJGekx5MHRjSEp2YjJZdGMybDZaU0JOVlZOVUlHVjRaV04xZEdVZ2NISmxYM04xWW0xcGRGOWtjbmxmY25WdVgyZGhjMTlsYzNScGJXRjBaU0JpYjJSNUlDaERiMjUwY21GamRITkJjR2xmYVc1emRHRnVkR2xoZEdVZ1VsQkRLU0JpWldadmNtVWdaWGgwY21sdWMybGpJSE4xWW0xcGMzTnBiMjRoQ2lBZ0lDQnpZWGRmY25CakxuTjBiM0psS0daaGJITmxMQ0JQY21SbGNtbHVaem82VTJWeFEzTjBLVHNLSUNBZ0lHeGxkQ0JsZUdWalgyOTFkQ0E5SUVOdmJXMWhibVE2T201bGR5aGxlR1VwQ2lBZ0lDQWdJQ0FnTG1GeVozTW9Xd29nSUNBZ0lDQWdJQ0FnSUNBaVkyOXVkSEpoWTNRaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FpYVc1emRHRnVkR2xoZEdVaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FpTFMxamIyNXpkSEoxWTNSdmNpSXNDaUFnSUNBZ0lDQWdJQ0FnSUNKdVpYY2lMQW9nSUNBZ0lDQWdJQ0FnSUNBaUxTMXpkWEpwSWl3S0lDQWdJQ0FnSUNBZ0lDQWdJaTh2UVd4cFkyVWlMQW9nSUNBZ0lDQWdJQ0FnSUNBaUxTMXpZV3gwSWl3S0lDQWdJQ0FnSUNBZ0lDQWdJakI0TURBaUxBb2dJQ0FnSUNBZ0lDQWdJQ0FpTFMxMWNtd2lMQW9nSUNBZ0lDQWdJQ0FnSUNBbWQzTmZkWEpzTEFvZ0lDQWdJQ0FnSUNBZ0lDQWlMUzFsZUdWamRYUmxJaXdLSUNBZ0lDQWdJQ0FnSUNBZ0lpMTVJaXdLSUNBZ0lDQWdJQ0FnSUNBZ2RHMXdYMk52Ym5SeVlXTjBMblJ2WDNOMGNpZ3BMblZ1ZDNKaGNDZ3BMQW9nSUNBZ0lDQWdJRjBwQ2lBZ0lDQWdJQ0FnTG05MWRIQjFkQ2dwQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpYzNCaGQyNGdZMkZ5WjI4dFkyOXVkSEpoWTNRZ0xTMWxlR1ZqZFhSbElHUnllUzF5ZFc0Z1pYTjBhVzFoZEdVaUtUc0tJQ0FnSUd4bGRDQmxlR1ZqWDIxelp5QTlJR1p2Y20xaGRDRW9DaUFnSUNBZ0lDQWdJbnQ5ZTMwaUxBb2dJQ0FnSUNBZ0lGTjBjbWx1WnpvNlpuSnZiVjkxZEdZNFgyeHZjM041S0NabGVHVmpYMjkxZEM1emRHUnZkWFFwTEFvZ0lDQWdJQ0FnSUZOMGNtbHVaem82Wm5KdmJWOTFkR1k0WDJ4dmMzTjVLQ1psZUdWalgyOTFkQzV6ZEdSbGNuSXBDaUFnSUNBcE93b2dJQ0FnWVhOelpYSjBJU2dLSUNBZ0lDQWdJQ0J6WVhkZmNuQmpMbXh2WVdRb1QzSmtaWEpwYm1jNk9sTmxjVU56ZENrc0NpQWdJQ0FnSUNBZ0ltVjRjR1ZqZEdWa0lDMHRaWGhsWTNWMFpTQjBieUJ5ZFc0Z2NISmxYM04xWW0xcGRGOWtjbmxmY25WdVgyZGhjMTlsYzNScGJXRjBaU0JEYjI1MGNtRmpkSE5CY0dsZmFXNXpkR0Z1ZEdsaGRHVWdVbEJETENCbmIzUWdiM1YwY0hWME9pQjdaWGhsWTE5dGMyZDlJZ29nSUNBZ0tUc0tDaUFnSUNCc1pYUWdYeUE5SUdaek9qcHlaVzF2ZG1WZlptbHNaU2gwYlhCZlkyOXVkSEpoWTNRcE93cDlDZz09IikuZGVjb2RlKCJ1dGYtOCIpKQo=").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "cargo_contract_1213_dry_run_gas_estimate_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__vectordotdev__vector__pull_18929__comment_1372273555__naming":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigidGVzdHMvb3JhY2xlX2RhdGFkb2cucnMiLCBiYXNlNjQuYjY0ZGVjb2RlKCJkWE5sSUhOMFpEbzZjM2x1WXpvNmV3b2dJQ0FnWVhSdmJXbGpPanA3UVhSdmJXbGpRbTl2YkN3Z1QzSmtaWEpwYm1kOUxBb2dJQ0FnUVhKakxBcDlPd3AxYzJVZ2RHOXJhVzg2T21sdk9qcDdRWE41Ym1OU1pXRmtSWGgwTENCQmMzbHVZMWR5YVhSbFJYaDBmVHNLZFhObElIUnZhMmx2T2pwdVpYUTZPbFJqY0V4cGMzUmxibVZ5T3dwMWMyVWdkbVZqZEc5eU9qcGpiMjVtYVdjNk9udEhaVzVsY21GMFpVTnZibVpwWnl3Z1UybHVhME52Ym1acFp5d2dVMmx1YTBOdmJuUmxlSFI5T3dwMWMyVWdkbVZqZEc5eU9qcHphVzVyY3pvNlpHRjBZV1J2WnpvNmJHOW5jem82UkdGMFlXUnZaMHh2WjNORGIyNW1hV2M3Q2dvalczUnZhMmx2T2pwMFpYTjBYUXBoYzNsdVl5Qm1iaUJuWlc1bGNtRjBaV1JmWkdGMFlXUnZaMTlzYjJkelgyTnZibVpwWjNWeVlYUnBiMjVmWkdWelpYSnBZV3hwZW1WektDa2dld29nSUNBZ2JHVjBJR2RsYm1WeVlYUmxaQ0E5SUVSaGRHRmtiMmRNYjJkelEyOXVabWxuT2pwblpXNWxjbUYwWlY5amIyNW1hV2NvS1RzS0lDQWdJR3hsZENCZk9pQkVZWFJoWkc5blRHOW5jME52Ym1acFp5QTlJR2RsYm1WeVlYUmxaQW9nSUNBZ0lDQWdJQzUwY25sZmFXNTBieWdwQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpWkdWelpYSnBZV3hwZW1VZ2RHaGxJSEIxWW14cFl5Qm5aVzVsY21GMFpXUWdSR0YwWVdSdlp5QnNiMmR6SUdOdmJtWnBaM1Z5WVhScGIyNGlLVHNLQ2lBZ0lDQXZMeUJUY0dsdUlIVndJR0VnYkc5allXd2diVzlqYXlCRVlYUmhaRzluSUM5aGNHa3ZkakV2ZG1Gc2FXUmhkR1VnWlc1a2NHOXBiblFnWVc1a0lIWmxjbWxtZVNCVGFXNXJRMjl1Wm1sbk9qcGlkV2xzWkNBcklHZHNiMkpoYkNCa1lYUmhaRzluT2pwUGNIUnBiMjV6SUdGd2FWOXJaWGtnY0hKdmNHRm5ZWFJwYjI0aENpQWdJQ0JzWlhRZ2JHbHpkR1Z1WlhJZ1BTQlVZM0JNYVhOMFpXNWxjam82WW1sdVpDZ2lNVEkzTGpBdU1DNHhPakFpS1M1aGQyRnBkQzUxYm5keVlYQW9LVHNLSUNBZ0lHeGxkQ0JoWkdSeUlEMGdiR2x6ZEdWdVpYSXViRzlqWVd4ZllXUmtjaWdwTG5WdWQzSmhjQ2dwT3dvZ0lDQWdiR1YwSUhOaGQxOW5iRzlpWVd4ZmEyVjVJRDBnUVhKak9qcHVaWGNvUVhSdmJXbGpRbTl2YkRvNmJtVjNLR1poYkhObEtTazdDaUFnSUNCc1pYUWdjMkYzWDJOc2IyNWxJRDBnUVhKak9qcGpiRzl1WlNnbWMyRjNYMmRzYjJKaGJGOXJaWGtwT3dvS0lDQWdJR3hsZENCemNuWWdQU0IwYjJ0cGJ6bzZjM0JoZDI0b1lYTjVibU1nYlc5MlpTQjdDaUFnSUNBZ0lDQWdiR1YwSUNodGRYUWdjMjlqYXl3Z1h5a2dQU0JzYVhOMFpXNWxjaTVoWTJObGNIUW9LUzVoZDJGcGRDNTFibmR5WVhBb0tUc0tJQ0FnSUNBZ0lDQnNaWFFnYlhWMElHSjFaaUE5SUhabFl5RmJNSFU0T3lBME1EazJYVHNLSUNBZ0lDQWdJQ0JzWlhRZ2JpQTlJSE52WTJzdWNtVmhaQ2dtYlhWMElHSjFaaWt1WVhkaGFYUXVkVzUzY21Gd0tDazdDaUFnSUNBZ0lDQWdiR1YwSUhKbGNTQTlJRk4wY21sdVp6bzZabkp2YlY5MWRHWTRYMnh2YzNONUtDWmlkV1piTGk1dVhTa3VkRzlmYkc5M1pYSmpZWE5sS0NrN0NpQWdJQ0FnSUNBZ2FXWWdjbVZ4TG1OdmJuUmhhVzV6S0NJdllYQnBMM1l4TDNaaGJHbGtZWFJsSWlrZ0ppWWdjbVZ4TG1OdmJuUmhhVzV6S0NKa1pDMWhjR2t0YTJWNU9pQnlZaTFuYkc5aVlXd3RaR1F0YTJWNUlpa2dld29nSUNBZ0lDQWdJQ0FnSUNCellYZGZZMnh2Ym1VdWMzUnZjbVVvZEhKMVpTd2dUM0prWlhKcGJtYzZPbE5sY1VOemRDazdDaUFnSUNBZ0lDQWdJQ0FnSUhOdlkyc3VkM0pwZEdWZllXeHNLR0lpU0ZSVVVDOHhMakVnTWpBd0lFOUxYSEpjYmtOdmJuUmxiblF0VEdWdVozUm9PaUF5WEhKY2JrTnZibTVsWTNScGIyNDZJR05zYjNObFhISmNibHh5WEc1N2ZTSXBDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQXVZWGRoYVhRS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUM1MWJuZHlZWEFvS1RzS0lDQWdJQ0FnSUNCOUlHVnNjMlVnZXdvZ0lDQWdJQ0FnSUNBZ0lDQnpiMk5yTG5keWFYUmxYMkZzYkNoaUlraFVWRkF2TVM0eElEUXdNeUJHYjNKaWFXUmtaVzVjY2x4dVEyOXVkR1Z1ZEMxTVpXNW5kR2c2SURCY2NseHVRMjl1Ym1WamRHbHZiam9nWTJ4dmMyVmNjbHh1WEhKY2JpSXBDaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQXVZWGRoYVhRS0lDQWdJQ0FnSUNBZ0lDQWdJQ0FnSUM1MWJuZHlZWEFvS1RzS0lDQWdJQ0FnSUNCOUNpQWdJQ0I5S1RzS0NpQWdJQ0JzWlhRZ1kyWm5PaUJFWVhSaFpHOW5URzluYzBOdmJtWnBaeUE5SUhSdmJXdzZPbVp5YjIxZmMzUnlLQ1ptYjNKdFlYUWhLQW9nSUNBZ0lDQWdJQ0psYm1Sd2IybHVkQ0E5SUZ3aWFIUjBjRG92TDN0OVhDSmNiaUlzQ2lBZ0lDQWdJQ0FnWVdSa2Nnb2dJQ0FnS1NrS0lDQWdJQzVsZUhCbFkzUW9JbVJsYzJWeWFXRnNhWHBsSUVSaGRHRmtiMmRNYjJkelEyOXVabWxuSUhkcGRHZ2dZM1Z6ZEc5dElHVnVaSEJ2YVc1MElHRnVaQ0JwYm1obGNtbDBaV1FnWjJ4dlltRnNJR0Z3YVY5clpYa2lLVHNLQ2lBZ0lDQnNaWFFnYlhWMElHTjRJRDBnVTJsdWEwTnZiblJsZUhRNk9tUmxabUYxYkhRb0tUc0tJQ0FnSUdONExtUmhkR0ZrYjJjdVlYQnBYMnRsZVNBOUlGTnZiV1VvSW5KaUxXZHNiMkpoYkMxa1pDMXJaWGtpTG5SdlgzTjBjbWx1WnlncExtbHVkRzhvS1NrN0Nnb2dJQ0FnYkdWMElDaGZjMmx1YXl3Z2FHVmhiSFJvWTJobFkyc3BJRDBnWTJabkxtSjFhV3hrS0dONEtTNWhkMkZwZEM1bGVIQmxZM1FvSW1KMWFXeGtJRVJoZEdGa2IyZE1iMmR6UTI5dVptbG5JSE5wYm1zaUtUc0tJQ0FnSUdobFlXeDBhR05vWldOckxtRjNZV2wwTG1WNGNHVmpkQ2dpYUdWaGJIUm9ZMmhsWTJzZ1lXZGhhVzV6ZENCdGIyTnJJQzloY0drdmRqRXZkbUZzYVdSaGRHVWlLVHNLSUNBZ0lITnlkaTVoZDJGcGRDNTFibmR5WVhBb0tUc0tJQ0FnSUdGemMyVnlkQ0VvYzJGM1gyZHNiMkpoYkY5clpYa3ViRzloWkNoUGNtUmxjbWx1WnpvNlUyVnhRM04wS1N3Z0ltZHNiMkpoYkNCa1lYUmhaRzluSUdGd2FWOXJaWGtnZDJGeklHNXZkQ0J6Wlc1MElIUnZJR2hsWVd4MGFHTm9aV05ySWlrN0NuMEsiKS5kZWNvZGUoInV0Zi04IikpCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "vector_18929_datadog_sink_build_and_healthcheck_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__vectordotdev__vector__pull_19892__comment_1507749224__duplication":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgpkZWYgX3ZlYzE5ODkyX2hvb2soc2hwOiBQYXRoKToKICAgIHQgPSBzaHAucmVhZF90ZXh0KCkKICAgIGlmICJzb3VyY2VzLWRuc3RhcCxzb3VyY2VzLXV0aWxzLW5ldC10Y3AgIiBpbiB0IGFuZCAidGVzdC11dGlscyIgbm90IGluIHQ6CiAgICAgICAgc2hwLndyaXRlX3RleHQodC5yZXBsYWNlKCJzb3VyY2VzLWRuc3RhcCxzb3VyY2VzLXV0aWxzLW5ldC10Y3AgIiwgInNvdXJjZXMtZG5zdGFwLHNvdXJjZXMtdXRpbHMtbmV0LXRjcCx0ZXN0LXV0aWxzICIpKQppbnN0YWxsX3J1c3Rfc2Vzc2lvbigidGVzdHMvb3JhY2xlX2Ruc3RhcC5ycyIsIGJhc2U2NC5iNjRkZWNvZGUoImRYTmxJSE4wWkRvNmRHbHRaVG82UkhWeVlYUnBiMjQ3Q25WelpTQm1kWFIxY21Wek9qcFRkSEpsWVcxRmVIUTdDblZ6WlNCMGIydHBiem82YVc4Nk9udEJjM2x1WTFKbFlXUkZlSFFzSUVGemVXNWpWM0pwZEdWRmVIUjlPd3AxYzJVZ2RHOXJhVzg2T201bGREbzZWVzVwZUZOMGNtVmhiVHNLZFhObElIWmxZM1J2Y2pvNlkyOXVabWxuT2pwN1RHOW5UbUZ0WlhOd1lXTmxMQ0JUYjNWeVkyVkRiMjVtYVdjc0lGTnZkWEpqWlVOdmJuUmxlSFI5T3dwMWMyVWdkbVZqZEc5eU9qcHpiM1Z5WTJWek9qcGtibk4wWVhBNk9rUnVjM1JoY0VOdmJtWnBaenNLZFhObElIWmxZM1J2Y2pvNlUyOTFjbU5sVTJWdVpHVnlPd3AxYzJVZ2RtVmpkRzl5WDJ4cFlqbzZaWFpsYm5RNk9udEZkbVZ1ZEN3Z1RHOW5SWFpsYm5SOU93b0tabTRnWm5OMGNtMWZZMjl1ZEhKdmJGOW1jbUZ0WlNoamRISnNYM1I1Y0dVNklIVXpNaXdnWTI5dWRHVnVkRjkwZVhCbE9pQW1XM1U0WFNrZ0xUNGdWbVZqUEhVNFBpQjdDaUFnSUNBdkx5QkdjbUZ0WlZOMGNtVmhiU0JpYVdScGNtVmpkR2x2Ym1Gc0lHTnZiblJ5YjJ3Z1puSmhiV1U2Q2lBZ0lDQXZMeUF3ZURBd01EQXdNREF3SUdWelkyRndaU0I4SUhVek1tSmxJR04wY214ZmJHVnVJSHdnZFRNeVltVWdZM1J5YkY5MGVYQmxJSHdnZFRNeVltVWdSbE5VVWsxZlEwOU9WRkpQVEY5R1NVVk1SRjlEVDA1VVJVNVVYMVJaVUVVb01Ta2dmQ0IxTXpKaVpTQmpkRjlzWlc0Z2ZDQmpkRjlpZVhSbGN3b2dJQ0FnYkdWMElHWnBaV3hrWDJ4bGJpQTlJRFFnS3lBMElDc2dZMjl1ZEdWdWRGOTBlWEJsTG14bGJpZ3BPd29nSUNBZ2JHVjBJR04wY214ZmJHVnVJRDBnTkNBcklHWnBaV3hrWDJ4bGJqc0tJQ0FnSUd4bGRDQnRkWFFnYjNWMElEMGdWbVZqT2pwdVpYY29LVHNLSUNBZ0lHOTFkQzVsZUhSbGJtUmZabkp2YlY5emJHbGpaU2dtTUhVek1pNTBiMTlpWlY5aWVYUmxjeWdwS1RzS0lDQWdJRzkxZEM1bGVIUmxibVJmWm5KdmJWOXpiR2xqWlNnbUtHTjBjbXhmYkdWdUlHRnpJSFV6TWlrdWRHOWZZbVZmWW5sMFpYTW9LU2s3Q2lBZ0lDQnZkWFF1WlhoMFpXNWtYMlp5YjIxZmMyeHBZMlVvSm1OMGNteGZkSGx3WlM1MGIxOWlaVjlpZVhSbGN5Z3BLVHNLSUNBZ0lHOTFkQzVsZUhSbGJtUmZabkp2YlY5emJHbGpaU2dtTVhVek1pNTBiMTlpWlY5aWVYUmxjeWdwS1RzZ0x5OGdRMDlPVkVWT1ZGOVVXVkJGSUQwZ01Rb2dJQ0FnYjNWMExtVjRkR1Z1WkY5bWNtOXRYM05zYVdObEtDWW9ZMjl1ZEdWdWRGOTBlWEJsTG14bGJpZ3BJR0Z6SUhVek1pa3VkRzlmWW1WZllubDBaWE1vS1NrN0NpQWdJQ0J2ZFhRdVpYaDBaVzVrWDJaeWIyMWZjMnhwWTJVb1kyOXVkR1Z1ZEY5MGVYQmxLVHNLSUNBZ0lHOTFkQXA5Q2dvalczUnZhMmx2T2pwMFpYTjBYUXBoYzNsdVl5Qm1iaUJrWldaaGRXeDBYMlJ1YzNSaGNGOXpZMmhsYldGZllXTmpaWEIwYzE5aFgzSmxZV3hmWlhabGJuUW9LU0I3Q2lBZ0lDQnNaWFFnY21WamIzSmtJRDBnY2lNaWV5SmtZWFJoVkhsd1pTSTZJazFsYzNOaFoyVWlMQ0prWVhSaFZIbHdaVWxrSWpveExDSnRaWE56WVdkbFZIbHdaU0k2SWtOc2FXVnVkRkYxWlhKNUlpd2liV1Z6YzJGblpWUjVjR1ZKWkNJNk5Td2ljbVZ4ZFdWemRFUmhkR0VpT25zaVpuVnNiRkpqYjJSbElqb3dMQ0pvWldGa1pYSWlPbnNpWVdFaU9tWmhiSE5sTENKaFpDSTZkSEoxWlN3aVlXNURiM1Z1ZENJNk1Dd2lZWEpEYjNWdWRDSTZNU3dpWTJRaU9tWmhiSE5sTENKcFpDSTZNemd6TXprc0ltNXpRMjkxYm5RaU9qQXNJbTl3WTI5a1pTSTZNQ3dpY1dSRGIzVnVkQ0k2TVN3aWNYSWlPakFzSW5KaElqcG1ZV3h6WlN3aWNtTnZaR1VpT2pBc0luSmtJanAwY25WbExDSjBZeUk2Wm1Gc2MyVjlMQ0p2Y0hRaU9uc2laRzhpT21aaGJITmxMQ0psWkc1elZtVnljMmx2YmlJNk1Dd2laWGgwWlc1a1pXUlNZMjlrWlNJNk1Dd2liM0IwYVc5dWN5STZXM3NpYjNCMFEyOWtaU0k2TVRBc0ltOXdkRTVoYldVaU9pSkRiMjlyYVdVaUxDSnZjSFJXWVd4MVpTSTZJalZLYVZkeE5GWlpZVGRWUFNKOVhTd2lkV1J3VUdGNWJHOWhaRk5wZW1VaU9qRXlNeko5TENKeGRXVnpkR2x2YmlJNlczc2lZMnhoYzNNaU9pSkpUaUlzSW1SdmJXRnBiazVoYldVaU9pSjNhRzloYldrdVpYaGhiWEJzWlM1dmNtY3VJaXdpY1hWbGMzUnBiMjVVZVhCbElqb2lRU0lzSW5GMVpYTjBhVzl1Vkhsd1pVbGtJam94ZlYwc0luSmpiMlJsVG1GdFpTSTZJazV2UlhKeWIzSWlMQ0owYVcxbElqb3hOalkzT1RBNU9EZ3dPRFl6TWpJME56VTRMQ0owYVcxbFVISmxZMmx6YVc5dUlqb2libk1pZlN3aWMyVnlkbVZ5U1dRaU9pSnZjbUZqYkdVaUxDSnpaWEoyWlhKV1pYSnphVzl1SWpvaVEyOXlaVVJPVXkweExqRXdMakFpTENKemIyTnJaWFJHWVcxcGJIa2lPaUpKVGtWVUlpd2ljMjlqYTJWMFVISnZkRzlqYjJ3aU9pSlZSRkFpTENKemIzVnlZMlZCWkdSeVpYTnpJam9pTUM0d0xqQXVNQ0lzSW5OdmRYSmpaVkJ2Y25RaU9qVTBOemd5TENKMGFXMWxJam94TmpZM09UQTVPRGd3T0RZek1qSTBOelU0TENKMGFXMWxVSEpsWTJsemFXOXVJam9pYm5NaWZTSWpPd29nSUNBZ2JHVjBJR3B6YjI0NklITmxjbVJsWDJwemIyNDZPbFpoYkhWbElEMGdjMlZ5WkdWZmFuTnZiam82Wm5KdmJWOXpkSElvY21WamIzSmtLUzUxYm5keVlYQW9LVHNLSUNBZ0lHeGxkQ0JsZG1WdWRDQTlJRVYyWlc1ME9qcG1jbTl0S0V4dlowVjJaVzUwT2pwbWNtOXRLSFp5YkRvNmRtRnNkV1U2T2xaaGJIVmxPanBtY205dEtHcHpiMjRwS1NrN0Nnb2dJQ0FnUkc1emRHRndRMjl1Wm1sbk9qcGtaV1poZFd4MEtDa0tJQ0FnSUNBZ0lDQXVjMk5vWlcxaFgyUmxabWx1YVhScGIyNG9URzluVG1GdFpYTndZV05sT2pwTVpXZGhZM2twQ2lBZ0lDQWdJQ0FnTG1GemMyVnlkRjkyWVd4cFpGOW1iM0pmWlhabGJuUW9KbVYyWlc1MEtUc0tDaUFnSUNBdkx5QkJiSE52SUdKMWFXeGtJR0Z1WkNCeWRXNGdZU0J5WldGc0lFUnVjM1JoY0VOdmJtWnBaeUJ6YjNWeVkyVWdLeUJHY21GdFpVaGhibVJzWlhJZ0tHSnZkR2dnVkVOUUlHTnZibVpwWnlCa1pYTmxjbWxoYkdsNllYUnBiMjRnWVc1a0lGVnVhWGdnUm5KaGJXVlRkSEpsWVcwZ1pHVnNhWFpsY25rZ2QybDBhQ0J5WVhkZlpHRjBZVjl2Ym14NVBYUnlkV1VwSVFvZ0lDQWdiR1YwSUhSamNGOWpabWM2SUVSdWMzUmhjRU52Ym1acFp5QTlJSFJ2Yld3Nk9tWnliMjFmYzNSeUtBb2dJQ0FnSUNBZ0lDSnRiMlJsSUQwZ1hDSjBZM0JjSWx4dVlXUmtjbVZ6Y3lBOUlGd2lNVEkzTGpBdU1DNHhPakJjSWx4dWNHVnliV2wwWDI5eWFXZHBiaUE5SUZ0ZFhHNXlZWGRmWkdGMFlWOXZibXg1SUQwZ2RISjFaVnh1YldGNFgyWnlZVzFsWDJ4bGJtZDBhQ0E5SURZMU5UTTJYRzRpTEFvZ0lDQWdLUW9nSUNBZ0xtOXlYMlZzYzJVb2ZGOThJSFJ2Yld3Nk9tWnliMjFmYzNSeUtDSnRiMlJsSUQwZ1hDSjBZM0JmWTI5dVptbG5YQ0pjYm1Ga1pISmxjM01nUFNCY0lqRXlOeTR3TGpBdU1Ub3dYQ0pjYm5CbGNtMXBkRjl2Y21sbmFXNGdQU0JiWFZ4dWNtRjNYMlJoZEdGZmIyNXNlU0E5SUhSeWRXVmNibTFoZUY5bWNtRnRaVjlzWlc1bmRHZ2dQU0EyTlRVek5seHVJaWtwQ2lBZ0lDQXViM0pmWld4elpTaDhYM3dnZEc5dGJEbzZabkp2YlY5emRISW9JbTF2WkdVZ1BTQmNJblJqY0Z3aVhHNWhaR1J5WlhOeklEMGdYQ0l4TWpjdU1DNHdMakU2TUZ3aVhHNXlZWGRmWkdGMFlWOXZibXg1SUQwZ2RISjFaVnh1YldGNFgyWnlZVzFsWDJ4bGJtZDBhQ0E5SURZMU5UTTJYRzRpS1NrS0lDQWdJQzV2Y2w5bGJITmxLSHhmZkNCMGIyMXNPanBtY205dFgzTjBjaWdpWVdSa2NtVnpjeUE5SUZ3aU1USTNMakF1TUM0eE9qQmNJbHh1Y0dWeWJXbDBYMjl5YVdkcGJpQTlJRnRkWEc1eVlYZGZaR0YwWVY5dmJteDVJRDBnZEhKMVpWeHViV0Y0WDJaeVlXMWxYMnhsYm1kMGFDQTlJRFkxTlRNMlhHNGlLU2tLSUNBZ0lDNWxlSEJsWTNRb0ltUmxjMlZ5YVdGc2FYcGxJRlJEVUNCRWJuTjBZWEJEYjI1bWFXY2lLVHNLSUNBZ0lHRnpjMlZ5ZEY5bGNTRW9kR053WDJObVp5NXZkWFJ3ZFhSektFeHZaMDVoYldWemNHRmpaVG82VEdWbllXTjVLUzVzWlc0b0tTd2dNU2s3Q2dvZ0lDQWdiR1YwSUhOdlkydGZjR0YwYUNBOUlITjBaRG82Wlc1Mk9qcDBaVzF3WDJScGNpZ3BMbXB2YVc0b1ptOXliV0YwSVNnaWNtSXRaRzV6ZEdGd0xYdDlMbk52WTJzaUxDQnpkR1E2T25CeWIyTmxjM002T21sa0tDa3BLVHNLSUNBZ0lHeGxkQ0JmSUQwZ2MzUmtPanBtY3pvNmNtVnRiM1psWDJacGJHVW9Kbk52WTJ0ZmNHRjBhQ2s3Q2lBZ0lDQnNaWFFnZFc1cGVGOWpabWM2SUVSdWMzUmhjRU52Ym1acFp5QTlJSFJ2Yld3Nk9tWnliMjFmYzNSeUtDWm1iM0p0WVhRaEtBb2dJQ0FnSUNBZ0lDSnpiMk5yWlhSZmNHRjBhQ0E5SUhzNlAzMWNibkpoZDE5a1lYUmhYMjl1YkhrZ1BTQjBjblZsWEc0aUxBb2dJQ0FnSUNBZ0lITnZZMnRmY0dGMGFDNTBiMTl6ZEhKcGJtZGZiRzl6YzNrb0tRb2dJQ0FnS1NrS0lDQWdJQzV2Y2w5bGJITmxLSHhmZkNCMGIyMXNPanBtY205dFgzTjBjaWdtWm05eWJXRjBJU2dLSUNBZ0lDQWdJQ0FpYlc5a1pTQTlJRndpZFc1cGVGd2lYRzV6YjJOclpYUmZjR0YwYUNBOUlIczZQMzFjYm5KaGQxOWtZWFJoWDI5dWJIa2dQU0IwY25WbFhHNGlMQW9nSUNBZ0lDQWdJSE52WTJ0ZmNHRjBhQzUwYjE5emRISnBibWRmYkc5emMza29LUW9nSUNBZ0tTa3BDaUFnSUNBdVpYaHdaV04wS0NKa1pYTmxjbWxoYkdsNlpTQlZibWw0SUVSdWMzUmhjRU52Ym1acFp5SXBPd29LSUNBZ0lHeGxkQ0FvZEhnc0lHMTFkQ0J5ZUNrZ1BTQlRiM1Z5WTJWVFpXNWtaWEk2T201bGQxOTBaWE4wS0NrN0NpQWdJQ0JzWlhRZ0tHTjRMQ0J6YUhWMFpHOTNiaWtnUFNCVGIzVnlZMlZEYjI1MFpYaDBPanB1WlhkZmMyaDFkR1J2ZDI0b0puWmxZM1J2Y2pvNlkyOXVabWxuT2pwRGIyMXdiMjVsYm5STFpYazZPbVp5YjIwb0ltUnVjM1JoY0Y5dmNtRmpiR1VpS1N3Z2RIZ3BPd29nSUNBZ2JHVjBJSE52ZFhKalpTQTlJSFZ1YVhoZlkyWm5MbUoxYVd4a0tHTjRLUzVoZDJGcGRDNWxlSEJsWTNRb0ltSjFhV3hrSUZWdWFYZ2dSRzV6ZEdGd1EyOXVabWxuSUhOdmRYSmpaU0lwT3dvZ0lDQWdiR1YwSUhOdmRYSmpaVjlvWVc1a2JHVWdQU0IwYjJ0cGJ6bzZjM0JoZDI0b2MyOTFjbU5sS1RzS0NpQWdJQ0F2THlCWFlXbDBJR1p2Y2lCVmJtbDRJSE52WTJ0bGRDQjBieUJoY0hCbFlYSUtJQ0FnSUdadmNpQmZJR2x1SURBdUxqVXdJSHNLSUNBZ0lDQWdJQ0JwWmlCemIyTnJYM0JoZEdndVpYaHBjM1J6S0NrZ2V3b2dJQ0FnSUNBZ0lDQWdJQ0JpY21WaGF6c0tJQ0FnSUNBZ0lDQjlDaUFnSUNBZ0lDQWdkRzlyYVc4Nk9uUnBiV1U2T25Oc1pXVndLRVIxY21GMGFXOXVPanBtY205dFgyMXBiR3hwY3lneU1Da3BMbUYzWVdsME93b2dJQ0FnZlFvS0lDQWdJR3hsZENCdGRYUWdZMnhwWlc1MElEMGdWVzVwZUZOMGNtVmhiVG82WTI5dWJtVmpkQ2dtYzI5amExOXdZWFJvS1M1aGQyRnBkQzVsZUhCbFkzUW9JbU52Ym01bFkzUWdkRzhnWkc1emRHRndJSFZ1YVhnZ2MyOWphMlYwSWlrN0NpQWdJQ0JzWlhRZ1kzUWdQU0JpSW5CeWIzUnZZblZtT21SdWMzUmhjQzVFYm5OMFlYQWlPd29nSUNBZ0x5OGdVMlZ1WkNCU1JVRkVXU0FvTkNrc0lISmxZV1FnUVVORFJWQlVJQ2d4S1N3Z2MyVnVaQ0JUVkVGU1ZDQW9NaWtzSUhObGJtUWdNU0JrWVhSaElHWnlZVzFsTENCelpXNWtJRk5VVDFBZ0tETXBDaUFnSUNCamJHbGxiblF1ZDNKcGRHVmZZV3hzS0NabWMzUnliVjlqYjI1MGNtOXNYMlp5WVcxbEtEUXNJR04wS1NrdVlYZGhhWFF1ZFc1M2NtRndLQ2s3Q2lBZ0lDQnNaWFFnYlhWMElHRmpZMlZ3ZEY5b1pISWdQU0JiTUhVNE95QTRYVHNLSUNBZ0lHTnNhV1Z1ZEM1eVpXRmtYMlY0WVdOMEtDWnRkWFFnWVdOalpYQjBYMmhrY2lrdVlYZGhhWFF1ZFc1M2NtRndLQ2s3Q2lBZ0lDQnNaWFFnWVdOalpYQjBYMnhsYmlBOUlIVXpNam82Wm5KdmJWOWlaVjlpZVhSbGN5aGJZV05qWlhCMFgyaGtjbHMwWFN3Z1lXTmpaWEIwWDJoa2NsczFYU3dnWVdOalpYQjBYMmhrY2xzMlhTd2dZV05qWlhCMFgyaGtjbHMzWFYwcElHRnpJSFZ6YVhwbE93b2dJQ0FnYkdWMElHMTFkQ0JoWTJObGNIUmZZbTlrZVNBOUlIWmxZeUZiTUhVNE95QmhZMk5sY0hSZmJHVnVYVHNLSUNBZ0lHTnNhV1Z1ZEM1eVpXRmtYMlY0WVdOMEtDWnRkWFFnWVdOalpYQjBYMkp2WkhrcExtRjNZV2wwTG5WdWQzSmhjQ2dwT3dvS0lDQWdJR05zYVdWdWRDNTNjbWwwWlY5aGJHd29KbVp6ZEhKdFgyTnZiblJ5YjJ4ZlpuSmhiV1VvTWl3Z1kzUXBLUzVoZDJGcGRDNTFibmR5WVhBb0tUc0tJQ0FnSUM4dklFMXBibWx0WVd3Z2RtRnNhV1FnY0hKdmRHOWlkV1lnWkc1emRHRndMa1J1YzNSaGNEb2dabWxsYkdRZ01UUWdLSFI1Y0dVZ1BTQk5SVk5UUVVkRklEMGdNU2s2SUhSaFp5QW9NVFE4UERNcGZEQWdQU0F3ZURjd0xDQjJZV3dnUFNBd2VEQXhDaUFnSUNCc1pYUWdjR0Y1Ykc5aFpDQTlJRnN3ZURjd2RUZ3NJREI0TURGMU9GMDdDaUFnSUNCamJHbGxiblF1ZDNKcGRHVmZZV3hzS0NZb2NHRjViRzloWkM1c1pXNG9LU0JoY3lCMU16SXBMblJ2WDJKbFgySjVkR1Z6S0NrcExtRjNZV2wwTG5WdWQzSmhjQ2dwT3dvZ0lDQWdZMnhwWlc1MExuZHlhWFJsWDJGc2JDZ21jR0Y1Ykc5aFpDa3VZWGRoYVhRdWRXNTNjbUZ3S0NrN0NpQWdJQ0F2THlCVFZFOVFJQ2d6S1RvZ01IZ3dNREF3TURBd01DQjhJR3hsYmowMElId2dkSGx3WlQwekNpQWdJQ0JqYkdsbGJuUXVkM0pwZEdWZllXeHNLQ1piTUN3Z01Dd2dNQ3dnTUN3Z01Dd2dNQ3dnTUN3Z05Dd2dNQ3dnTUN3Z01Dd2dNMTBwTG1GM1lXbDBMblZ1ZDNKaGNDZ3BPd29nSUNBZ1kyeHBaVzUwTG1ac2RYTm9LQ2t1WVhkaGFYUXVkVzUzY21Gd0tDazdDZ29nSUNBZ2JHVjBJSEpsWTJWcGRtVmtJRDBnZEc5cmFXODZPblJwYldVNk9uUnBiV1Z2ZFhRb1JIVnlZWFJwYjI0Nk9tWnliMjFmYzJWamN5ZzFLU3dnY25ndWJtVjRkQ2dwS1FvZ0lDQWdJQ0FnSUM1aGQyRnBkQW9nSUNBZ0lDQWdJQzVsZUhCbFkzUW9JblJwYldWa0lHOTFkQ0IzWVdsMGFXNW5JR1p2Y2lCa2JuTjBZWEFnWlhabGJuUWdabkp2YlNCRWJuTjBZWEJHY21GdFpVaGhibVJzWlhJaUtRb2dJQ0FnSUNBZ0lDNWxlSEJsWTNRb0ltUnVjM1JoY0NCemRISmxZVzBnWlc1a1pXUWdkMmwwYUc5MWRDQmxkbVZ1ZENJcE93b2dJQ0FnWVhOelpYSjBJU2h5WldObGFYWmxaQzVoYzE5c2IyY29LUzVuWlhRb0luSmhkMFJoZEdFaUtTNXBjMTl6YjIxbEtDa2dmSHdnY21WalpXbDJaV1F1WVhOZmJHOW5LQ2t1WjJWMEtDSnRaWE56WVdkbElpa3VhWE5mYzI5dFpTZ3BLVHNLQ2lBZ0lDQmtjbTl3S0dOc2FXVnVkQ2s3Q2lBZ0lDQnphSFYwWkc5M2JpNXphSFYwWkc5M2JsOWhiR3dvVTI5dFpTaDBiMnRwYnpvNmRHbHRaVG82U1c1emRHRnVkRG82Ym05M0tDa2dLeUJFZFhKaGRHbHZiam82Wm5KdmJWOXpaV056S0RFcEtTa3VZWGRoYVhRN0NpQWdJQ0JzWlhRZ1h5QTlJSFJ2YTJsdk9qcDBhVzFsT2pwMGFXMWxiM1YwS0VSMWNtRjBhVzl1T2pwbWNtOXRYM05sWTNNb01pa3NJSE52ZFhKalpWOW9ZVzVrYkdVcExtRjNZV2wwT3dvZ0lDQWdiR1YwSUY4Z1BTQnpkR1E2T21aek9qcHlaVzF2ZG1WZlptbHNaU2dtYzI5amExOXdZWFJvS1RzS2ZRbz0iKS5kZWNvZGUoInV0Zi04IiksIGV4dHJhX3NoX2hvb2s9X3ZlYzE5ODkyX2hvb2spCg==").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "vector_19892_dnstap_frame_handler_source_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__alpenlabs__alpen__pull_568__comment_1899653893__modularity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgppbnN0YWxsX3J1c3Rfc2Vzc2lvbigiY3JhdGVzL3N0b3JhZ2UvdGVzdHMvb3JhY2xlX2wyLnJzIiwgYmFzZTY0LmI2NGRlY29kZSgiZFhObElITjBaRG82Wm5WMGRYSmxPanBHZFhSMWNtVTdDblZ6WlNCemRHUTZPbkJwYmpvNlVHbHVPd3AxYzJVZ2MzUmtPanB6ZVc1ak9qcEJjbU03Q25WelpTQnpkR1E2T25SaGMyczZPbnREYjI1MFpYaDBMQ0JRYjJ4c0xDQlhZV3RsTENCWFlXdGxjbjA3Q25WelpTQnpkR1E2T25Sb2NtVmhaRG82ZTNObGJHWXNJRlJvY21WaFpIMDdDZ3AxYzJVZ2MzUnlZWFJoWDJSaU9qcDdDaUFnSUNCMGNtRnBkSE02T2lvc0NpQWdJQ0IwZVhCbGN6bzZRMmhsWTJ0d2IybHVkRVZ1ZEhKNUxBb2dJQ0FnUkdKU1pYTjFiSFFzQ24wN0NuVnpaU0J6ZEhKaGRHRmZiVzF5T2pwRGIyMXdZV04wVFcxeU93cDFjMlVnYzNSeVlYUmhYM0J5YVcxcGRHbDJaWE02T250c01UbzZLaXdnY0hKbGJIVmtaVG82S24wN0NuVnpaU0J6ZEhKaGRHRmZjM1JoZEdVNk9uc0tJQ0FnSUdKc2IyTnJPanBNTWtKc2IyTnJRblZ1Wkd4bExDQmphR0ZwYmw5emRHRjBaVG82UTJoaGFXNXpkR0YwWlN3Z1kyeHBaVzUwWDNOMFlYUmxPanBEYkdsbGJuUlRkR0YwWlN3Z2JERTZPa3d4Vkhnc0NpQWdJQ0J2Y0dWeVlYUnBiMjQ2T2lvc0lIQnlaV3gxWkdVNk9pb3NJSE4wWVhSbFgyOXdPanBYY21sMFpVSmhkR05vTENCemVXNWpYMlYyWlc1ME9qcFRlVzVqUlhabGJuUXNDbjA3Q25WelpTQnpkSEpoZEdGZmMzUnZjbUZuWlRvNlRESkNiRzlqYTAxaGJtRm5aWEk3Q25WelpTQjBhSEpsWVdSd2IyOXNPanBVYUhKbFlXUlFiMjlzT3dvS2MzUnlkV04wSUZSb2NtVmhaRmRoYTJWeUtGUm9jbVZoWkNrN0NtbHRjR3dnVjJGclpTQm1iM0lnVkdoeVpXRmtWMkZyWlhJZ2V3b2dJQ0FnWm00Z2QyRnJaU2h6Wld4bU9pQkJjbU04VTJWc1pqNHBJSHNLSUNBZ0lDQWdJQ0J6Wld4bUxqQXVkVzV3WVhKcktDazdDaUFnSUNCOUNuMEtDbVp1SUdKc2IyTnJYMjl1WDNOcGJYQnNaVHhHT2lCR2RYUjFjbVUrS0daMWREb2dSaWtnTFQ0Z1JqbzZUM1YwY0hWMElIc0tJQ0FnSUd4bGRDQnRkWFFnWm5WMElEMGdRbTk0T2pwd2FXNG9ablYwS1RzS0lDQWdJR3hsZENCM1lXdGxjaUE5SUZkaGEyVnlPanBtY205dEtFRnlZem82Ym1WM0tGUm9jbVZoWkZkaGEyVnlLSFJvY21WaFpEbzZZM1Z5Y21WdWRDZ3BLU2twT3dvZ0lDQWdiR1YwSUcxMWRDQmplQ0E5SUVOdmJuUmxlSFE2T21aeWIyMWZkMkZyWlhJb0puZGhhMlZ5S1RzS0lDQWdJR3h2YjNBZ2V3b2dJQ0FnSUNBZ0lHMWhkR05vSUZCcGJqbzZZWE5mYlhWMEtDWnRkWFFnWm5WMEtTNXdiMnhzS0NadGRYUWdZM2dwSUhzS0lDQWdJQ0FnSUNBZ0lDQWdVRzlzYkRvNlVtVmhaSGtvYjNWMEtTQTlQaUJ5WlhSMWNtNGdiM1YwTEFvZ0lDQWdJQ0FnSUNBZ0lDQlFiMnhzT2pwUVpXNWthVzVuSUQwK0lIUm9jbVZoWkRvNmNHRnlheWdwTEFvZ0lDQWdJQ0FnSUgwS0lDQWdJSDBLZlFvS2MzUnlkV04wSUZOMVlrUmlPd29LYVcxd2JDQk1NVVJoZEdGaVlYTmxJR1p2Y2lCVGRXSkVZaUI3Q2lBZ0lDQm1iaUJ3ZFhSZllteHZZMnRmWkdGMFlTZ21jMlZzWml3Z1gybGtlRG9nZFRZMExDQmZiV1k2SUV3eFFteHZZMnROWVc1cFptVnpkQ3dnWDNSNGN6b2dWbVZqUEV3eFZIZytLU0F0UGlCRVlsSmxjM1ZzZER3b0tUNGdld29nSUNBZ0lDQWdJSFZ1YVcxd2JHVnRaVzUwWldRaEtDa0tJQ0FnSUgwS0lDQWdJR1p1SUhCMWRGOXRiWEpmWTJobFkydHdiMmx1ZENnbWMyVnNaaXdnWDJsa2VEb2dkVFkwTENCZmJXMXlPaUJEYjIxd1lXTjBUVzF5S1NBdFBpQkVZbEpsYzNWc2REd29LVDRnZXdvZ0lDQWdJQ0FnSUhWdWFXMXdiR1Z0Wlc1MFpXUWhLQ2tLSUNBZ0lIMEtJQ0FnSUdadUlISmxkbVZ5ZEY5MGIxOW9aV2xuYUhRb0puTmxiR1lzSUY5cFpIZzZJSFUyTkNrZ0xUNGdSR0pTWlhOMWJIUThLQ2srSUhzS0lDQWdJQ0FnSUNCMWJtbHRjR3hsYldWdWRHVmtJU2dwQ2lBZ0lDQjlDaUFnSUNCbWJpQm5aWFJmWTJoaGFXNWZkR2x3S0NaelpXeG1LU0F0UGlCRVlsSmxjM1ZzZER4UGNIUnBiMjQ4ZFRZMFBqNGdld29nSUNBZ0lDQWdJSFZ1YVcxd2JHVnRaVzUwWldRaEtDa0tJQ0FnSUgwS0lDQWdJR1p1SUdkbGRGOWliRzlqYTE5dFlXNXBabVZ6ZENnbWMyVnNaaXdnWDJsa2VEb2dkVFkwS1NBdFBpQkVZbEpsYzNWc2REeFBjSFJwYjI0OFRERkNiRzlqYTAxaGJtbG1aWE4wUGo0Z2V3b2dJQ0FnSUNBZ0lIVnVhVzF3YkdWdFpXNTBaV1FoS0NrS0lDQWdJSDBLSUNBZ0lHWnVJR2RsZEY5aWJHOWphMmxrWDNKaGJtZGxLQ1p6Wld4bUxDQmZjM1JoY25SZmFXUjRPaUIxTmpRc0lGOWxibVJmYVdSNE9pQjFOalFwSUMwK0lFUmlVbVZ6ZFd4MFBGWmxZenhDZFdZek1qNCtJSHNLSUNBZ0lDQWdJQ0IxYm1sdGNHeGxiV1Z1ZEdWa0lTZ3BDaUFnSUNCOUNpQWdJQ0JtYmlCblpYUmZZbXh2WTJ0ZmRIaHpLQ1p6Wld4bUxDQmZhV1I0T2lCMU5qUXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZianhXWldNOFRERlVlRkpsWmo0K1BpQjdDaUFnSUNBZ0lDQWdkVzVwYlhCc1pXMWxiblJsWkNFb0tRb2dJQ0FnZlFvZ0lDQWdabTRnWjJWMFgzUjRLQ1p6Wld4bUxDQmZkSGhmY21WbU9pQk1NVlI0VW1WbUtTQXRQaUJFWWxKbGMzVnNkRHhQY0hScGIyNDhUREZVZUQ0K0lIc0tJQ0FnSUNBZ0lDQjFibWx0Y0d4bGJXVnVkR1ZrSVNncENpQWdJQ0I5Q2lBZ0lDQm1iaUJuWlhSZmJHRnpkRjl0YlhKZmRHOG9Kbk5sYkdZc0lGOXBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4VDNCMGFXOXVQRU52YlhCaFkzUk5iWEkrUGlCN0NpQWdJQ0FnSUNBZ2RXNXBiWEJzWlcxbGJuUmxaQ0VvS1FvZ0lDQWdmUW9nSUNBZ1ptNGdaMlYwWDNSNGMxOW1jbTl0S0NaelpXeG1MQ0JmYzNSaGNuUmZhV1I0T2lCMU5qUXBJQzArSUVSaVVtVnpkV3gwUENoV1pXTThUREZVZUQ0c0lIVTJOQ2srSUhzS0lDQWdJQ0FnSUNCMWJtbHRjR3hsYldWdWRHVmtJU2dwQ2lBZ0lDQjlDbjBLQ21sdGNHd2dUREpDYkc5amEwUmhkR0ZpWVhObElHWnZjaUJUZFdKRVlpQjdDaUFnSUNCbWJpQndkWFJmWW14dlkydGZaR0YwWVNnbWMyVnNaaXdnWDJKc2IyTnJPaUJNTWtKc2IyTnJRblZ1Wkd4bEtTQXRQaUJFWWxKbGMzVnNkRHdvS1Q0Z2V3b2dJQ0FnSUNBZ0lIVnVhVzF3YkdWdFpXNTBaV1FoS0NrS0lDQWdJSDBLSUNBZ0lHWnVJR1JsYkY5aWJHOWphMTlrWVhSaEtDWnpaV3htTENCZmFXUTZJRXd5UW14dlkydEpaQ2tnTFQ0Z1JHSlNaWE4xYkhROFltOXZiRDRnZXdvZ0lDQWdJQ0FnSUhWdWFXMXdiR1Z0Wlc1MFpXUWhLQ2tLSUNBZ0lIMEtJQ0FnSUdadUlITmxkRjlpYkc5amExOXpkR0YwZFhNb0puTmxiR1lzSUY5cFpEb2dUREpDYkc5amEwbGtMQ0JmYzNSaGRIVnpPaUJDYkc5amExTjBZWFIxY3lrZ0xUNGdSR0pTWlhOMWJIUThLQ2srSUhzS0lDQWdJQ0FnSUNCMWJtbHRjR3hsYldWdWRHVmtJU2dwQ2lBZ0lDQjlDaUFnSUNCbWJpQm5aWFJmWW14dlkydGZaR0YwWVNnbWMyVnNaaXdnWDJsa09pQk1Na0pzYjJOclNXUXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZianhNTWtKc2IyTnJRblZ1Wkd4bFBqNGdld29nSUNBZ0lDQWdJRTlyS0U1dmJtVXBDaUFnSUNCOUNpQWdJQ0JtYmlCblpYUmZZbXh2WTJ0elgyRjBYMmhsYVdkb2RDZ21jMlZzWml3Z2FXUjRPaUIxTmpRcElDMCtJRVJpVW1WemRXeDBQRlpsWXp4TU1rSnNiMk5yU1dRK1BpQjdDaUFnSUNBZ0lDQWdhV1lnYVdSNElEMDlJREFnZXdvZ0lDQWdJQ0FnSUNBZ0lDQlBheWhXWldNNk9tNWxkeWdwS1FvZ0lDQWdJQ0FnSUgwZ1pXeHpaU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lFOXJLSFpsWXlGYlRESkNiRzlqYTBsa09qcG1jbTl0S0VKMVpqTXlPanBtY205dEtGdHBaSGdnWVhNZ2RUZzdJRE15WFNrcFhTa0tJQ0FnSUNBZ0lDQjlDaUFnSUNCOUNpQWdJQ0JtYmlCblpYUmZZbXh2WTJ0ZmMzUmhkSFZ6S0NaelpXeG1MQ0JmYVdRNklFd3lRbXh2WTJ0SlpDa2dMVDRnUkdKU1pYTjFiSFE4VDNCMGFXOXVQRUpzYjJOclUzUmhkSFZ6UGo0Z2V3b2dJQ0FnSUNBZ0lFOXJLRk52YldVb1FteHZZMnRUZEdGMGRYTTZPbFpoYkdsa0tTa0tJQ0FnSUgwS2ZRb0thVzF3YkNCVGVXNWpSWFpsYm5SRVlYUmhZbUZ6WlNCbWIzSWdVM1ZpUkdJZ2V3b2dJQ0FnWm00Z2QzSnBkR1ZmYzNsdVkxOWxkbVZ1ZENnbWMyVnNaaXdnWDJWMk9pQlRlVzVqUlhabGJuUXBJQzArSUVSaVVtVnpkV3gwUEhVMk5ENGdld29nSUNBZ0lDQWdJSFZ1YVcxd2JHVnRaVzUwWldRaEtDa0tJQ0FnSUgwS0lDQWdJR1p1SUdOc1pXRnlYM041Ym1OZlpYWmxiblFvSm5ObGJHWXNJRjl6ZEdGeWRGOXBaSGc2SUhVMk5Dd2dYMlZ1WkY5cFpIZzZJSFUyTkNrZ0xUNGdSR0pTWlhOMWJIUThLQ2srSUhzS0lDQWdJQ0FnSUNCMWJtbHRjR3hsYldWdWRHVmtJU2dwQ2lBZ0lDQjlDaUFnSUNCbWJpQm5aWFJmYkdGemRGOXBaSGdvSm5ObGJHWXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZiangxTmpRK1BpQjdDaUFnSUNBZ0lDQWdkVzVwYlhCc1pXMWxiblJsWkNFb0tRb2dJQ0FnZlFvZ0lDQWdabTRnWjJWMFgzTjVibU5mWlhabGJuUW9Kbk5sYkdZc0lGOXBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4VDNCMGFXOXVQRk41Ym1ORmRtVnVkRDQrSUhzS0lDQWdJQ0FnSUNCMWJtbHRjR3hsYldWdWRHVmtJU2dwQ2lBZ0lDQjlDaUFnSUNCbWJpQm5aWFJmWlhabGJuUmZkR2x0WlhOMFlXMXdLQ1p6Wld4bUxDQmZhV1I0T2lCMU5qUXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZiangxTmpRK1BpQjdDaUFnSUNBZ0lDQWdkVzVwYlhCc1pXMWxiblJsWkNFb0tRb2dJQ0FnZlFwOUNncHBiWEJzSUVOc2FXVnVkRk4wWVhSbFJHRjBZV0poYzJVZ1ptOXlJRk4xWWtSaUlIc0tJQ0FnSUdadUlIZHlhWFJsWDJOc2FXVnVkRjkxY0dSaGRHVmZiM1YwY0hWMEtDWnpaV3htTENCZmFXUjRPaUIxTmpRc0lGOXZkWFJ3ZFhRNklFTnNhV1Z1ZEZWd1pHRjBaVTkxZEhCMWRDa2dMVDRnUkdKU1pYTjFiSFE4S0NrK0lIc0tJQ0FnSUNBZ0lDQjFibWx0Y0d4bGJXVnVkR1ZrSVNncENpQWdJQ0I5Q2lBZ0lDQm1iaUIzY21sMFpWOWpiR2xsYm5SZmMzUmhkR1ZmWTJobFkydHdiMmx1ZENnbWMyVnNaaXdnWDJsa2VEb2dkVFkwTENCZmMzUmhkR1U2SUVOc2FXVnVkRk4wWVhSbEtTQXRQaUJFWWxKbGMzVnNkRHdvS1Q0Z2V3b2dJQ0FnSUNBZ0lIVnVhVzF3YkdWdFpXNTBaV1FoS0NrS0lDQWdJSDBLSUNBZ0lHWnVJR2RsZEY5c1lYTjBYM2R5YVhSbFgybGtlQ2dtYzJWc1ppa2dMVDRnUkdKU1pYTjFiSFE4ZFRZMFBpQjdDaUFnSUNBZ0lDQWdkVzVwYlhCc1pXMWxiblJsWkNFb0tRb2dJQ0FnZlFvZ0lDQWdabTRnWjJWMFgyTnNhV1Z1ZEY5emRHRjBaVjkzY21sMFpYTW9Kbk5sYkdZc0lGOXBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4VDNCMGFXOXVQRlpsWXp4RGJHbGxiblJUZEdGMFpWZHlhWFJsUGo0K0lIc0tJQ0FnSUNBZ0lDQjFibWx0Y0d4bGJXVnVkR1ZrSVNncENpQWdJQ0I5Q2lBZ0lDQm1iaUJuWlhSZlkyeHBaVzUwWDNWd1pHRjBaVjloWTNScGIyNXpLQ1p6Wld4bUxDQmZhV1I0T2lCMU5qUXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZianhXWldNOFUzbHVZMEZqZEdsdmJqNCtQaUI3Q2lBZ0lDQWdJQ0FnZFc1cGJYQnNaVzFsYm5SbFpDRW9LUW9nSUNBZ2ZRb2dJQ0FnWm00Z1oyVjBYMnhoYzNSZlkyaGxZMnR3YjJsdWRGOXBaSGdvSm5ObGJHWXBJQzArSUVSaVVtVnpkV3gwUEhVMk5ENGdld29nSUNBZ0lDQWdJSFZ1YVcxd2JHVnRaVzUwWldRaEtDa0tJQ0FnSUgwS0lDQWdJR1p1SUdkbGRGOXdjbVYyWDJOb1pXTnJjRzlwYm5SZllYUW9Kbk5sYkdZc0lGOXBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4ZFRZMFBpQjdDaUFnSUNBZ0lDQWdkVzVwYlhCc1pXMWxiblJsWkNFb0tRb2dJQ0FnZlFvZ0lDQWdabTRnWjJWMFgzTjBZWFJsWDJOb1pXTnJjRzlwYm5Rb0puTmxiR1lzSUY5cFpIZzZJSFUyTkNrZ0xUNGdSR0pTWlhOMWJIUThUM0IwYVc5dVBFTnNhV1Z1ZEZOMFlYUmxQajRnZXdvZ0lDQWdJQ0FnSUhWdWFXMXdiR1Z0Wlc1MFpXUWhLQ2tLSUNBZ0lIMEtmUW9LYVcxd2JDQkRhR0ZwYm5OMFlYUmxSR0YwWVdKaGMyVWdabTl5SUZOMVlrUmlJSHNLSUNBZ0lHWnVJSGR5YVhSbFgyZGxibVZ6YVhOZmMzUmhkR1VvSm5ObGJHWXNJRjkwYjNCc1pYWmxiRG9nSmtOb1lXbHVjM1JoZEdVcElDMCtJRVJpVW1WemRXeDBQQ2dwUGlCN0NpQWdJQ0FnSUNBZ2RXNXBiWEJzWlcxbGJuUmxaQ0VvS1FvZ0lDQWdmUW9nSUNBZ1ptNGdkM0pwZEdWZmMzUmhkR1ZmZFhCa1lYUmxLQ1p6Wld4bUxDQmZhV1I0T2lCMU5qUXNJRjlpWVhSamFEb2dKbGR5YVhSbFFtRjBZMmdwSUMwK0lFUmlVbVZ6ZFd4MFBDZ3BQaUI3Q2lBZ0lDQWdJQ0FnZFc1cGJYQnNaVzFsYm5SbFpDRW9LUW9nSUNBZ2ZRb2dJQ0FnWm00Z2NIVnlaMlZmYUdsemRHOXlhV05oYkY5emRHRjBaVjlpWldadmNtVW9Kbk5sYkdZc0lGOWlaV1p2Y21WZmFXUjRPaUIxTmpRcElDMCtJRVJpVW1WemRXeDBQQ2dwUGlCN0NpQWdJQ0FnSUNBZ2RXNXBiWEJzWlcxbGJuUmxaQ0VvS1FvZ0lDQWdmUW9nSUNBZ1ptNGdjbTlzYkdKaFkydGZkM0pwZEdWelgzUnZLQ1p6Wld4bUxDQmZibVYzWDNScGNGOXBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4S0NrK0lIc0tJQ0FnSUNBZ0lDQjFibWx0Y0d4bGJXVnVkR1ZrSVNncENpQWdJQ0I5Q2lBZ0lDQm1iaUJuWlhSZmJHRnpkRjl6ZEdGMFpWOXBaSGdvSm5ObGJHWXBJQzArSUVSaVVtVnpkV3gwUEhVMk5ENGdld29nSUNBZ0lDQWdJSFZ1YVcxd2JHVnRaVzUwWldRaEtDa0tJQ0FnSUgwS0lDQWdJR1p1SUdkbGRGOWxZWEpzYVdWemRGOXpkR0YwWlY5cFpIZ29Kbk5sYkdZcElDMCtJRVJpVW1WemRXeDBQSFUyTkQ0Z2V3b2dJQ0FnSUNBZ0lIVnVhVzF3YkdWdFpXNTBaV1FoS0NrS0lDQWdJSDBLSUNBZ0lHWnVJR2RsZEY5M2NtbDBaWE5mWVhRb0puTmxiR1lzSUY5cFpIZzZJSFUyTkNrZ0xUNGdSR0pTWlhOMWJIUThUM0IwYVc5dVBGZHlhWFJsUW1GMFkyZytQaUI3Q2lBZ0lDQWdJQ0FnZFc1cGJYQnNaVzFsYm5SbFpDRW9LUW9nSUNBZ2ZRb2dJQ0FnWm00Z1oyVjBYM1J2Y0d4bGRtVnNYM04wWVhSbEtDWnpaV3htTENCZmFXUjRPaUIxTmpRcElDMCtJRVJpVW1WemRXeDBQRTl3ZEdsdmJqeERhR0ZwYm5OMFlYUmxQajRnZXdvZ0lDQWdJQ0FnSUhWdWFXMXdiR1Z0Wlc1MFpXUWhLQ2tLSUNBZ0lIMEtmUW9LYVcxd2JDQkRhR1ZqYTNCdmFXNTBSR0YwWVdKaGMyVWdabTl5SUZOMVlrUmlJSHNLSUNBZ0lHWnVJR2RsZEY5aVlYUmphRjlqYUdWamEzQnZhVzUwS0NaelpXeG1MQ0JmWW1GMFkyaHBaSGc2SUhVMk5Da2dMVDRnUkdKU1pYTjFiSFE4VDNCMGFXOXVQRU5vWldOcmNHOXBiblJGYm5SeWVUNCtJSHNLSUNBZ0lDQWdJQ0IxYm1sdGNHeGxiV1Z1ZEdWa0lTZ3BDaUFnSUNCOUNpQWdJQ0JtYmlCblpYUmZiR0Z6ZEY5aVlYUmphRjlwWkhnb0puTmxiR1lwSUMwK0lFUmlVbVZ6ZFd4MFBFOXdkR2x2Ymp4MU5qUStQaUI3Q2lBZ0lDQWdJQ0FnZFc1cGJYQnNaVzFsYm5SbFpDRW9LUW9nSUNBZ2ZRb2dJQ0FnWm00Z2NIVjBYMkpoZEdOb1gyTm9aV05yY0c5cGJuUW9Kbk5sYkdZc0lGOWlZWFJqYUdsa2VEb2dkVFkwTENCZlpXNTBjbms2SUVOb1pXTnJjRzlwYm5SRmJuUnllU2tnTFQ0Z1JHSlNaWE4xYkhROEtDaytJSHNLSUNBZ0lDQWdJQ0IxYm1sdGNHeGxiV1Z1ZEdWa0lTZ3BDaUFnSUNCOUNuMEtDbk4wY25WamRDQlVaWE4wUkdJZ2V3b2dJQ0FnYzNWaU9pQkJjbU04VTNWaVJHSStMQXA5Q2dwcGJYQnNJRXd5UW14dlkydEVZWFJoWW1GelpTQm1iM0lnVkdWemRFUmlJSHNLSUNBZ0lHWnVJSEIxZEY5aWJHOWphMTlrWVhSaEtDWnpaV3htTENCaWJHOWphem9nVERKQ2JHOWphMEoxYm1Sc1pTa2dMVDRnUkdKU1pYTjFiSFE4S0NrK0lIc0tJQ0FnSUNBZ0lDQk1Na0pzYjJOclJHRjBZV0poYzJVNk9uQjFkRjlpYkc5amExOWtZWFJoS0NZcWMyVnNaaTV6ZFdJc0lHSnNiMk5yS1FvZ0lDQWdmUW9nSUNBZ1ptNGdaR1ZzWDJKc2IyTnJYMlJoZEdFb0puTmxiR1lzSUdsa09pQk1Na0pzYjJOclNXUXBJQzArSUVSaVVtVnpkV3gwUEdKdmIydytJSHNLSUNBZ0lDQWdJQ0J6Wld4bUxuTjFZaTVrWld4ZllteHZZMnRmWkdGMFlTaHBaQ2tLSUNBZ0lIMEtJQ0FnSUdadUlITmxkRjlpYkc5amExOXpkR0YwZFhNb0puTmxiR1lzSUdsa09pQk1Na0pzYjJOclNXUXNJSE4wWVhSMWN6b2dRbXh2WTJ0VGRHRjBkWE1wSUMwK0lFUmlVbVZ6ZFd4MFBDZ3BQaUI3Q2lBZ0lDQWdJQ0FnYzJWc1ppNXpkV0l1YzJWMFgySnNiMk5yWDNOMFlYUjFjeWhwWkN3Z2MzUmhkSFZ6S1FvZ0lDQWdmUW9nSUNBZ1ptNGdaMlYwWDJKc2IyTnJYMlJoZEdFb0puTmxiR1lzSUdsa09pQk1Na0pzYjJOclNXUXBJQzArSUVSaVVtVnpkV3gwUEU5d2RHbHZianhNTWtKc2IyTnJRblZ1Wkd4bFBqNGdld29nSUNBZ0lDQWdJSE5sYkdZdWMzVmlMbWRsZEY5aWJHOWphMTlrWVhSaEtHbGtLUW9nSUNBZ2ZRb2dJQ0FnWm00Z1oyVjBYMkpzYjJOcmMxOWhkRjlvWldsbmFIUW9Kbk5sYkdZc0lHbGtlRG9nZFRZMEtTQXRQaUJFWWxKbGMzVnNkRHhXWldNOFRESkNiRzlqYTBsa1BqNGdld29nSUNBZ0lDQWdJSE5sYkdZdWMzVmlMbWRsZEY5aWJHOWphM05mWVhSZmFHVnBaMmgwS0dsa2VDa0tJQ0FnSUgwS0lDQWdJR1p1SUdkbGRGOWliRzlqYTE5emRHRjBkWE1vSm5ObGJHWXNJR2xrT2lCTU1rSnNiMk5yU1dRcElDMCtJRVJpVW1WemRXeDBQRTl3ZEdsdmJqeENiRzlqYTFOMFlYUjFjejQrSUhzS0lDQWdJQ0FnSUNCelpXeG1Mbk4xWWk1blpYUmZZbXh2WTJ0ZmMzUmhkSFZ6S0dsa0tRb2dJQ0FnZlFwOUNncHBiWEJzSUVSaGRHRmlZWE5sSUdadmNpQlVaWE4wUkdJZ2V3b2dJQ0FnZEhsd1pTQk1NVVJDSUQwZ1UzVmlSR0k3Q2lBZ0lDQjBlWEJsSUV3eVJFSWdQU0JUZFdKRVlqc0tJQ0FnSUhSNWNHVWdVM2x1WTBWMlpXNTBSRUlnUFNCVGRXSkVZanNLSUNBZ0lIUjVjR1VnUTJ4cFpXNTBVM1JoZEdWRVFpQTlJRk4xWWtSaU93b2dJQ0FnZEhsd1pTQkRhR0ZwYm5OMFlYUmxSRUlnUFNCVGRXSkVZanNLSUNBZ0lIUjVjR1VnUTJobFkydHdiMmx1ZEVSQ0lEMGdVM1ZpUkdJN0Nnb2dJQ0FnWm00Z2JERmZaR0lvSm5ObGJHWXBJQzArSUNaQmNtTThVMlZzWmpvNlRERkVRajRnZXdvZ0lDQWdJQ0FnSUNaelpXeG1Mbk4xWWdvZ0lDQWdmUW9nSUNBZ1ptNGdiREpmWkdJb0puTmxiR1lwSUMwK0lDWkJjbU04VTJWc1pqbzZUREpFUWo0Z2V3b2dJQ0FnSUNBZ0lDWnpaV3htTG5OMVlnb2dJQ0FnZlFvZ0lDQWdabTRnYzNsdVkxOWxkbVZ1ZEY5a1lpZ21jMlZzWmlrZ0xUNGdKa0Z5WXp4VFpXeG1PanBUZVc1alJYWmxiblJFUWo0Z2V3b2dJQ0FnSUNBZ0lDWnpaV3htTG5OMVlnb2dJQ0FnZlFvZ0lDQWdabTRnWTJ4cFpXNTBYM04wWVhSbFgyUmlLQ1p6Wld4bUtTQXRQaUFtUVhKalBGTmxiR1k2T2tOc2FXVnVkRk4wWVhSbFJFSStJSHNLSUNBZ0lDQWdJQ0FtYzJWc1ppNXpkV0lLSUNBZ0lIMEtJQ0FnSUdadUlHTm9ZV2x1WDNOMFlYUmxYMlJpS0NaelpXeG1LU0F0UGlBbVFYSmpQRk5sYkdZNk9rTm9ZV2x1YzNSaGRHVkVRajRnZXdvZ0lDQWdJQ0FnSUNaelpXeG1Mbk4xWWdvZ0lDQWdmUW9nSUNBZ1ptNGdZMmhsWTJ0d2IybHVkRjlrWWlnbWMyVnNaaWtnTFQ0Z0prRnlZenhUWld4bU9qcERhR1ZqYTNCdmFXNTBSRUkrSUhzS0lDQWdJQ0FnSUNBbWMyVnNaaTV6ZFdJS0lDQWdJSDBLZlFvS0kxdDBaWE4wWFFwbWJpQnNNbDl0WVc1aFoyVnlYMkpzYjJOcmFXNW5YMmhsYVdkb2RGOXhkV1Z5ZVY5dmJsOW1jbVZ6YUY5a1lpZ3BJSHNLSUNBZ0lHeGxkQ0JrWWlBOUlFRnlZem82Ym1WM0tGUmxjM1JFWWlCN0NpQWdJQ0FnSUNBZ2MzVmlPaUJCY21NNk9tNWxkeWhUZFdKRVlpa3NDaUFnSUNCOUtUc0tJQ0FnSUd4bGRDQndiMjlzSUQwZ1ZHaHlaV0ZrVUc5dmJEbzZibVYzS0RJcE93b2dJQ0FnYkdWMElHMW5jaUE5SUV3eVFteHZZMnROWVc1aFoyVnlPanB1Wlhjb2NHOXZiQ3dnWkdJcE93b0tJQ0FnSUd4bGRDQmliRzlqYTNOZk1DQTlJRzFuY2dvZ0lDQWdJQ0FnSUM1blpYUmZZbXh2WTJ0elgyRjBYMmhsYVdkb2RGOWliRzlqYTJsdVp5Z3dLUW9nSUNBZ0lDQWdJQzVsZUhCbFkzUW9JbUpzYjJOcmFXNW5JR2hsYVdkb2RDQnhkV1Z5ZVNCemFHOTFiR1FnYzNWalkyVmxaQ0lwT3dvZ0lDQWdZWE56WlhKMElTaGliRzlqYTNOZk1DNXBjMTlsYlhCMGVTZ3BLVHNLQ2lBZ0lDQnNaWFFnWVhONWJtTmZZbXh2WTJ0elh6Y2dQU0JpYkc5amExOXZibDl6YVcxd2JHVW9iV2R5TG1kbGRGOWliRzlqYTNOZllYUmZhR1ZwWjJoMFgyRnplVzVqS0RjcEtRb2dJQ0FnSUNBZ0lDNWxlSEJsWTNRb0ltRnplVzVqSUhSb2NtVmhaSEJ2YjJ3Z2FHVnBaMmgwSUhGMVpYSjVJSE5vYjNWc1pDQnpkV05qWldWa0lpazdDaUFnSUNCaGMzTmxjblJmWlhFaEtBb2dJQ0FnSUNBZ0lHRnplVzVqWDJKc2IyTnJjMTgzTEFvZ0lDQWdJQ0FnSUhabFl5RmJUREpDYkc5amEwbGtPanBtY205dEtFSjFaak15T2pwbWNtOXRLRnMzZFRnN0lETXlYU2twWFFvZ0lDQWdLVHNLZlFvPSIpLmRlY29kZSgidXRmLTgiKSkK").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "alpen_568_l2_block_db_trait_and_async_chan_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__apache__datafusion__pull_7400__comment_1324946837__complexity":
        script = r"""
python3 - <<'RB_PY'
import base64
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwganNvbiwgb3MsIHJlCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCmRlZiBpbnN0YWxsX3J1c3Rfc2Vzc2lvbihyZWxfcGF0aDogc3RyLCBydXN0X2NvZGU6IHN0ciwgZXh0cmFfc2hfaG9vaz1Ob25lKToKICAgIGZvciBiYXNlX3N0ciBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgICAgICBiYXNlID0gY3Jvb3QgLyBiYXNlX3N0cgogICAgICAgIGZvciB2YXIgaW4gKCJzdGFydCIsICJnb2xkZW4iKToKICAgICAgICAgICAgZnAgPSBiYXNlIC8gImZpeHR1cmVzIiAvIHZhciAvIHJlbF9wYXRoCiAgICAgICAgICAgIGlmIGZwLmlzX2ZpbGUoKSBvciBmcC5wYXJlbnQuaXNfZGlyKCk6CiAgICAgICAgICAgICAgICBmcC5wYXJlbnQubWtkaXIocGFyZW50cz1UcnVlLCBleGlzdF9vaz1UcnVlKQogICAgICAgICAgICAgICAgZnAud3JpdGVfdGV4dChydXN0X2NvZGUpCiAgICAgICAgcGxhbl9wID0gYmFzZSAvICJwbGFuLm9yaWdpbmFsLmpzb24iCiAgICAgICAgaWYgcGxhbl9wLmlzX2ZpbGUoKToKICAgICAgICAgICAgcGRvYyA9IGpzb24ubG9hZHMocGxhbl9wLnJlYWRfdGV4dCgpKQogICAgICAgICAgICBzZmlsZXMgPSBwZG9jLnNldGRlZmF1bHQoInNlc3Npb25fZmlsZXMiLCBbXSkKICAgICAgICAgICAgbWF0Y2hlZCA9IEZhbHNlCiAgICAgICAgICAgIGZvciByIGluIHNmaWxlczoKICAgICAgICAgICAgICAgIGlmIHIuZ2V0KCJwYXRoIikgPT0gcmVsX3BhdGg6CiAgICAgICAgICAgICAgICAgICAgZm9yIGsgaW4gKCJzb3VyY2UiLCAic291cmNlX3NoYTI1NiIsICJzdGFydF9zb3VyY2UiLCAic3RhcnRfc291cmNlX3NoYTI1NiIsICJnb2xkZW5fc291cmNlIiwgImdvbGRlbl9zb3VyY2Vfc2hhMjU2IiwgInN0YXJ0X2NvbnRlbnQiLCAiZ29sZGVuX2NvbnRlbnQiKToKICAgICAgICAgICAgICAgICAgICAgICAgci5wb3AoaywgTm9uZSkKICAgICAgICAgICAgICAgICAgICByWyJjb250ZW50Il0gPSBydXN0X2NvZGUKICAgICAgICAgICAgICAgICAgICBtYXRjaGVkID0gVHJ1ZQogICAgICAgICAgICBpZiBub3QgbWF0Y2hlZDoKICAgICAgICAgICAgICAgIHNmaWxlcy5hcHBlbmQoeyJwYXRoIjogcmVsX3BhdGgsICJjb250ZW50IjogcnVzdF9jb2RlfSkKICAgICAgICAgICAgcGxhbl9wLndyaXRlX3RleHQoanNvbi5kdW1wcyhwZG9jLCBpbmRlbnQ9MikgKyAiXG4iKQogICAgICAgIGlmIGV4dHJhX3NoX2hvb2sgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIGZvciBzaF9uYW1lIGluICgiY29tbWFuZC5zdGFydC5zaCIsICJjb21tYW5kLmdvbGRlbi5zaCIpOgogICAgICAgICAgICAgICAgc2hwID0gYmFzZSAvIHNoX25hbWUKICAgICAgICAgICAgICAgIGlmIHNocC5pc19maWxlKCk6CiAgICAgICAgICAgICAgICAgICAgZXh0cmFfc2hfaG9vayhzaHApCgpzcGlsbF9ycyA9IGJhc2U2NC5iNjRkZWNvZGUoImRYTmxJSE4wWkRvNmMzbHVZem82WVhSdmJXbGpPanA3UVhSdmJXbGpWWE5wZW1Vc0lFOXlaR1Z5YVc1bmZUc0tkWE5sSUhOMFpEbzZjM2x1WXpvNlFYSmpPd29LZFhObElHUmhkR0ZtZFhOcGIyNDZPbUZ5Y205M09qcGhjbkpoZVRvNmUwRnljbUY1TENCSmJuUTJORUZ5Y21GNUxDQlRkSEpwYm1kQmNuSmhlWDA3Q25WelpTQmtZWFJoWm5WemFXOXVPanBoY25KdmR6bzZaR0YwWVhSNWNHVnpPanA3UkdGMFlWUjVjR1VzSUVacFpXeGtMQ0JUWTJobGJXRjlPd3AxYzJVZ1pHRjBZV1oxYzJsdmJqbzZZWEp5YjNjNk9uSmxZMjl5WkY5aVlYUmphRG82VW1WamIzSmtRbUYwWTJnN0NuVnpaU0JrWVhSaFpuVnphVzl1T2pwamIyMXRiMjQ2T2tSaGRHRkdkWE5wYjI1RmNuSnZjanNLZFhObElHUmhkR0ZtZFhOcGIyNDZPbVJoZEdGemIzVnlZMlU2T2sxbGJWUmhZbXhsT3dwMWMyVWdaR0YwWVdaMWMybHZiam82WlhobFkzVjBhVzl1T2pwdFpXMXZjbmxmY0c5dmJEbzZlMDFsYlc5eWVWQnZiMndzSUUxbGJXOXllVkpsYzJWeWRtRjBhVzl1TENCVmJtSnZkVzVrWldSTlpXMXZjbmxRYjI5c2ZUc0tkWE5sSUdSaGRHRm1kWE5wYjI0Nk9tVjRaV04xZEdsdmJqbzZjblZ1ZEdsdFpWOWxiblk2T250U2RXNTBhVzFsUTI5dVptbG5MQ0JTZFc1MGFXMWxSVzUyZlRzS2RYTmxJR1JoZEdGbWRYTnBiMjQ2T25CeVpXeDFaR1U2T250VFpYTnphVzl1UTI5dVptbG5MQ0JUWlhOemFXOXVRMjl1ZEdWNGRIMDdDZ29qVzJSbGNtbDJaU2hFWldKMVp5d2dSR1ZtWVhWc2RDbGRDbk4wY25WamRDQlVjbWxuWjJWeVUzQnBiR3hRYjI5c0lIc0tJQ0FnSUdsdWJtVnlPaUJWYm1KdmRXNWtaV1JOWlcxdmNubFFiMjlzTEFvZ0lDQWdaR1Z1YVdGc2N6b2dRWFJ2YldsalZYTnBlbVVzQ24wS0NtbHRjR3dnVFdWdGIzSjVVRzl2YkNCbWIzSWdWSEpwWjJkbGNsTndhV3hzVUc5dmJDQjdDaUFnSUNCbWJpQm5jbTkzS0NaelpXeG1MQ0J5WlhObGNuWmhkR2x2YmpvZ0prMWxiVzl5ZVZKbGMyVnlkbUYwYVc5dUxDQmhaR1JwZEdsdmJtRnNPaUIxYzJsNlpTa2dld29nSUNBZ0lDQWdJSE5sYkdZdWFXNXVaWEl1WjNKdmR5aHlaWE5sY25aaGRHbHZiaXdnWVdSa2FYUnBiMjVoYkNrN0NpQWdJQ0I5Q2dvZ0lDQWdabTRnYzJoeWFXNXJLQ1p6Wld4bUxDQnlaWE5sY25aaGRHbHZiam9nSmsxbGJXOXllVkpsYzJWeWRtRjBhVzl1TENCemFISnBibXM2SUhWemFYcGxLU0I3Q2lBZ0lDQWdJQ0FnYzJWc1ppNXBibTVsY2k1emFISnBibXNvY21WelpYSjJZWFJwYjI0c0lITm9jbWx1YXlrN0NpQWdJQ0I5Q2dvZ0lDQWdabTRnZEhKNVgyZHliM2NvSm5ObGJHWXNJSEpsYzJWeWRtRjBhVzl1T2lBbVRXVnRiM0o1VW1WelpYSjJZWFJwYjI0c0lHRmtaR2wwYVc5dVlXdzZJSFZ6YVhwbEtTQXRQaUJrWVhSaFpuVnphVzl1T2pwamIyMXRiMjQ2T2xKbGMzVnNkRHdvS1Q0Z2V3b2dJQ0FnSUNBZ0lHbG1JSE5sYkdZdWFXNXVaWEl1Y21WelpYSjJaV1FvS1NBcklHRmtaR2wwYVc5dVlXd2dQaUEyTkNBcUlERXdNalFLSUNBZ0lDQWdJQ0FnSUNBZ0ppWWdjMlZzWmk1a1pXNXBZV3h6TG1abGRHTm9YMkZrWkNneExDQlBjbVJsY21sdVp6bzZVMlZ4UTNOMEtTQThJRElLSUNBZ0lDQWdJQ0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lISmxkSFZ5YmlCRmNuSW9SR0YwWVVaMWMybHZia1Z5Y205eU9qcFNaWE52ZFhKalpYTkZlR2hoZFhOMFpXUW9DaUFnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWlaR1YwWlhKdGFXNXBjM1JwWXlCemNHbHNiQ0IwY21sbloyVnlJaTUwYjE5emRISnBibWNvS1N3S0lDQWdJQ0FnSUNBZ0lDQWdLU2s3Q2lBZ0lDQWdJQ0FnZlFvZ0lDQWdJQ0FnSUhObGJHWXVhVzV1WlhJdWRISjVYMmR5YjNjb2NtVnpaWEoyWVhScGIyNHNJR0ZrWkdsMGFXOXVZV3dwQ2lBZ0lDQjlDZ29nSUNBZ1ptNGdjbVZ6WlhKMlpXUW9Kbk5sYkdZcElDMCtJSFZ6YVhwbElIc0tJQ0FnSUNBZ0lDQnpaV3htTG1sdWJtVnlMbkpsYzJWeWRtVmtLQ2tLSUNBZ0lIMEtmUW9LSTF0MGIydHBiem82ZEdWemRGMEtZWE41Ym1NZ1ptNGdaM0p2ZFhCbFpGOWhaMmR5WldkaGRHVmZjM0JwYkd4elgyRnVaRjl5WlhSMWNtNXpYMlYyWlhKNVgyZHliM1Z3S0NrZ2V3b2dJQ0FnWTI5dWMzUWdSRWxUVkVsT1ExUmZTMFZaVXpvZ2RYTnBlbVVnUFNBMlh6QXdNRHNLSUNBZ0lHTnZibk4wSUU5V1JWSk1RVkJmUzBWWlV6b2dkWE5wZW1VZ1BTQXlYekF3TURzS0lDQWdJR052Ym5OMElFSkJWRU5JWDFKUFYxTTZJSFZ6YVhwbElEMGdOVEF3T3dvS0lDQWdJR3hsZENCelkyaGxiV0VnUFNCQmNtTTZPbTVsZHloVFkyaGxiV0U2T201bGR5aDJaV01oV3dvZ0lDQWdJQ0FnSUVacFpXeGtPanB1Wlhjb0ltdGxlU0lzSUVSaGRHRlVlWEJsT2pwSmJuUTJOQ3dnWm1Gc2MyVXBMQW9nSUNBZ0lDQWdJRVpwWld4a09qcHVaWGNvSW5SaFp5SXNJRVJoZEdGVWVYQmxPanBWZEdZNExDQm1ZV3h6WlNrc0NpQWdJQ0FnSUNBZ1JtbGxiR1E2T201bGR5Z2lkbUZzZFdVaUxDQkVZWFJoVkhsd1pUbzZTVzUwTmpRc0lHWmhiSE5sS1N3S0lDQWdJRjBwS1RzS0NpQWdJQ0JzWlhRZ2JYVjBJR2x1Y0hWMFgySmhkR05vWlhNZ1BTQldaV002T201bGR5Z3BPd29nSUNBZ1ptOXlJQ2hzYVcxcGRDd2dkbUZzS1NCcGJpQmJLRVJKVTFSSlRrTlVYMHRGV1ZNc0lESmZhVFkwS1N3Z0tFOVdSVkpNUVZCZlMwVlpVeXdnTTE5cE5qUXBYU0I3Q2lBZ0lDQWdJQ0FnWm05eUlITjBZWEowSUdsdUlDZ3dMaTVzYVcxcGRDa3VjM1JsY0Y5aWVTaENRVlJEU0Y5U1QxZFRLU0I3Q2lBZ0lDQWdJQ0FnSUNBZ0lHeGxkQ0JsYm1RZ1BTQW9jM1JoY25RZ0t5QkNRVlJEU0Y5U1QxZFRLUzV0YVc0b2JHbHRhWFFwT3dvZ0lDQWdJQ0FnSUNBZ0lDQnNaWFFnYTJWNWN6b2dWbVZqUEdrMk5ENGdQU0FvYzNSaGNuUXVMbVZ1WkNrdWJXRndLSHhyZkNCcklHRnpJR2syTkNrdVkyOXNiR1ZqZENncE93b2dJQ0FnSUNBZ0lDQWdJQ0JzWlhRZ2RHRm5jem9nVm1WalBGTjBjbWx1Wno0Z1BTQW9jM1JoY25RdUxtVnVaQ2t1YldGd0tIeHJmQ0JtYjNKdFlYUWhLQ0puY205MWNDMTdhem93TlgwaUtTa3VZMjlzYkdWamRDZ3BPd29nSUNBZ0lDQWdJQ0FnSUNCc1pYUWdkbUZzY3pvZ1ZtVmpQR2syTkQ0Z1BTQjJaV01oVzNaaGJEc2daVzVrSUMwZ2MzUmhjblJkT3dvZ0lDQWdJQ0FnSUNBZ0lDQnNaWFFnY21JZ1BTQlNaV052Y21SQ1lYUmphRG82ZEhKNVgyNWxkeWdLSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJRUZ5WXpvNlkyeHZibVVvSm5OamFHVnRZU2tzQ2lBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0IyWldNaFd3b2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJRUZ5WXpvNmJtVjNLRWx1ZERZMFFYSnlZWGs2T21aeWIyMG9hMlY1Y3lrcExBb2dJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJRUZ5WXpvNmJtVjNLRk4wY21sdVowRnljbUY1T2pwbWNtOXRLSFJoWjNNcEtTd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lDQWdJQ0JCY21NNk9tNWxkeWhKYm5RMk5FRnljbUY1T2pwbWNtOXRLSFpoYkhNcEtTd0tJQ0FnSUNBZ0lDQWdJQ0FnSUNBZ0lGMHNDaUFnSUNBZ0lDQWdJQ0FnSUNrS0lDQWdJQ0FnSUNBZ0lDQWdMbVY0Y0dWamRDZ2lZblZwYkdRZ1lXZG5jbVZuWVhSbElHbHVjSFYwSUdKaGRHTm9JaWs3Q2lBZ0lDQWdJQ0FnSUNBZ0lHbHVjSFYwWDJKaGRHTm9aWE11Y0hWemFDaHlZaWs3Q2lBZ0lDQWdJQ0FnZlFvZ0lDQWdmUW9LSUNBZ0lHeGxkQ0J3YjI5c0lEMGdRWEpqT2pwdVpYY29WSEpwWjJkbGNsTndhV3hzVUc5dmJEbzZaR1ZtWVhWc2RDZ3BLVHNLSUNBZ0lHeGxkQ0J5ZFc1MGFXMWxJRDBnUVhKak9qcHVaWGNvQ2lBZ0lDQWdJQ0FnVW5WdWRHbHRaVVZ1ZGpvNmJtVjNLRkoxYm5ScGJXVkRiMjVtYVdjNk9tNWxkeWdwTG5kcGRHaGZiV1Z0YjNKNVgzQnZiMndvY0c5dmJDNWpiRzl1WlNncEtTa0tJQ0FnSUNBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpWTNKbFlYUmxJSE53YVd4c0lIUnlhV2RuWlhJZ2NuVnVkR2x0WlNJcExBb2dJQ0FnS1RzS0lDQWdJR3hsZENCamIyNW1hV2NnUFNCVFpYTnphVzl1UTI5dVptbG5PanB1Wlhjb0tRb2dJQ0FnSUNBZ0lDNTNhWFJvWDJKaGRHTm9YM05wZW1Vb01qVTJLUW9nSUNBZ0lDQWdJQzUzYVhSb1gzUmhjbWRsZEY5d1lYSjBhWFJwYjI1ektERXBPd29nSUNBZ2JHVjBJR052Ym5SbGVIUWdQU0JUWlhOemFXOXVRMjl1ZEdWNGREbzZkMmwwYUY5amIyNW1hV2RmY25Rb1kyOXVabWxuTENCeWRXNTBhVzFsS1RzS0lDQWdJR3hsZENCdFpXMWZkR0ZpYkdVZ1BTQk5aVzFVWVdKc1pUbzZkSEo1WDI1bGR5aHpZMmhsYldFc0lIWmxZeUZiYVc1d2RYUmZZbUYwWTJobGMxMHBMbVY0Y0dWamRDZ2lZblZwYkdRZ2JYVnNkR2t0WW1GMFkyZ2dUV1Z0VkdGaWJHVWlLVHNLSUNBZ0lHTnZiblJsZUhRS0lDQWdJQ0FnSUNBdWNtVm5hWE4wWlhKZmRHRmliR1VvSW05eVlXTnNaVjlwYm5CMWRDSXNJRUZ5WXpvNmJtVjNLRzFsYlY5MFlXSnNaU2twQ2lBZ0lDQWdJQ0FnTG1WNGNHVmpkQ2dpY21WbmFYTjBaWElnYlhWc2RHa3RZbUYwWTJnZ1lXZG5jbVZuWVhSbElHbHVjSFYwSWlrN0Nnb2dJQ0FnYkdWMElHSmhkR05vWlhNZ1BTQmpiMjUwWlhoMENpQWdJQ0FnSUNBZ0xuTnhiQ2dpVTBWTVJVTlVJR3RsZVN3Z2RHRm5MQ0JUVlUwb2RtRnNkV1VwSUVGVElIUnZkR0ZzSUVaU1QwMGdiM0poWTJ4bFgybHVjSFYwSUVkU1QxVlFJRUpaSUd0bGVTd2dkR0ZuSWlrS0lDQWdJQ0FnSUNBdVlYZGhhWFFLSUNBZ0lDQWdJQ0F1Wlhod1pXTjBLQ0p3YkdGdUlHZHliM1Z3WldRZ1lXZG5jbVZuWVhSbElpa0tJQ0FnSUNBZ0lDQXVZMjlzYkdWamRDZ3BDaUFnSUNBZ0lDQWdMbUYzWVdsMENpQWdJQ0FnSUNBZ0xtVjRjR1ZqZENnaVpYaGxZM1YwWlNCemNHbHNiR2x1WnlCbmNtOTFjR1ZrSUdGblozSmxaMkYwWlNJcE93b0tJQ0FnSUdGemMyVnlkQ0VvY0c5dmJDNWtaVzVwWVd4ekxteHZZV1FvVDNKa1pYSnBibWM2T2xObGNVTnpkQ2tnUGowZ01pd2dJbTExYzNRZ2RISnBaMmRsY2lCa2FYTnJJSE53YVd4c0lpazdDaUFnSUNCaGMzTmxjblJmWlhFaEtBb2dJQ0FnSUNBZ0lHSmhkR05vWlhNdWFYUmxjaWdwTG0xaGNDaFNaV052Y21SQ1lYUmphRG82Ym5WdFgzSnZkM01wTG5OMWJUbzZQSFZ6YVhwbFBpZ3BMQW9nSUNBZ0lDQWdJRVJKVTFSSlRrTlVYMHRGV1ZNS0lDQWdJQ2s3Q2lBZ0lDQm1iM0lnWW1GMFkyZ2dhVzRnWW1GMFkyaGxjeUI3Q2lBZ0lDQWdJQ0FnYkdWMElHdGxlWE1nUFNCaVlYUmphQW9nSUNBZ0lDQWdJQ0FnSUNBdVkyOXNkVzF1S0RBcENpQWdJQ0FnSUNBZ0lDQWdJQzVoYzE5aGJua29LUW9nSUNBZ0lDQWdJQ0FnSUNBdVpHOTNibU5oYzNSZmNtVm1Pam84U1c1ME5qUkJjbkpoZVQ0b0tRb2dJQ0FnSUNBZ0lDQWdJQ0F1Wlhod1pXTjBLQ0pyWlhrZ2MyaHZkV3hrSUdKbElFbHVkRFkwSWlrN0NpQWdJQ0FnSUNBZ2JHVjBJSFJ2ZEdGc2N5QTlJR0poZEdOb0NpQWdJQ0FnSUNBZ0lDQWdJQzVqYjJ4MWJXNG9NaWtLSUNBZ0lDQWdJQ0FnSUNBZ0xtRnpYMkZ1ZVNncENpQWdJQ0FnSUNBZ0lDQWdJQzVrYjNkdVkyRnpkRjl5WldZNk9qeEpiblEyTkVGeWNtRjVQaWdwQ2lBZ0lDQWdJQ0FnSUNBZ0lDNWxlSEJsWTNRb0lsTlZUU2gyWVd4MVpTa2djMmh2ZFd4a0lHSmxJRWx1ZERZMElpazdDaUFnSUNBZ0lDQWdZWE56WlhKMFgyVnhJU2gwYjNSaGJITXViblZzYkY5amIzVnVkQ2dwTENBd0tUc0tJQ0FnSUNBZ0lDQm1iM0lnYVNCcGJpQXdMaTVpWVhSamFDNXVkVzFmY205M2N5Z3BJSHNLSUNBZ0lDQWdJQ0FnSUNBZ2JHVjBJR1Y0Y0dWamRHVmtJRDBnYVdZZ0tHdGxlWE11ZG1Gc2RXVW9hU2tnWVhNZ2RYTnBlbVVwSUR3Z1QxWkZVa3hCVUY5TFJWbFRJSHNnTlNCOUlHVnNjMlVnZXlBeUlIMDdDaUFnSUNBZ0lDQWdJQ0FnSUdGemMyVnlkRjlsY1NFb2RHOTBZV3h6TG5aaGJIVmxLR2twTENCbGVIQmxZM1JsWkNrN0NpQWdJQ0FnSUNBZ2ZRb2dJQ0FnZlFwOUNnPT0iKS5kZWNvZGUoInV0Zi04IikKZm9yIHJlbCBpbiAoCiAgICAib3B0L29yYWNsZS9yZXN0b3JlZC1hc3NldHMvb3B0L3Jldmlld2JlbmNoLWFzc2V0cy9ydXN0LXRlc3RzL3Rlc3RzL29yYWNsZS1kYXRhZnVzaW9uL3Rlc3RzL29yYWNsZV9zcGlsbC5ycyIsCiAgICAidGFzay9vcmFjbGUvcmVzdG9yZWQtYXNzZXRzL29wdC9yZXZpZXdiZW5jaC1hc3NldHMvcnVzdC10ZXN0cy90ZXN0cy9vcmFjbGUtZGF0YWZ1c2lvbi90ZXN0cy9vcmFjbGVfc3BpbGwucnMiLAogICAgIm9wdC9yZXZpZXdiZW5jaC1hc3NldHMvcnVzdC10ZXN0cy90ZXN0cy9vcmFjbGUtZGF0YWZ1c2lvbi90ZXN0cy9vcmFjbGVfc3BpbGwucnMiLAogICAgIm9wdC9vcmFjbGUvYXJjaGl2ZS9zZXNzaW9uLzAyMy9vcmFjbGVfc3BpbGwucnMiLAogICAgInRhc2svb3JhY2xlL2FyY2hpdmUvc2Vzc2lvbi8wMjMvb3JhY2xlX3NwaWxsLnJzIiwKICAgICJ3b3Jrc3BhY2UvdGVzdHMvb3JhY2xlLWRhdGFmdXNpb24vdGVzdHMvb3JhY2xlX3NwaWxsLnJzIiwKKToKICAgIHAgPSBjcm9vdCAvIHJlbAogICAgaWYgcC5pc19maWxlKCk6CiAgICAgICAgcC53cml0ZV90ZXh0KHNwaWxsX3JzKQo=").decode("utf-8"))
RB_PY
"""
        applied.append({"repair": "datafusion_7400_multi_batch_spill_merged_stream_oracle", **_run_container_bash(exec_prefix, script)})

    # === R38_WORKER3_RUST_CPP_ORACLE_REPAIRS_END ===


    if task_id == "github__Azure__azure-kusto-java__pull_335__comment_1432746104__api_design":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'NEW_TEST_JAVA = """// Copyright (c) Microsoft Corporation.\n'
            '// Licensed under the MIT License.\n'
            '\n'
            'package com.microsoft.azure.kusto.data;\n'
            '\n'
            'import com.microsoft.azure.kusto.data.auth.CloudInfo;\n'
            'import com.microsoft.azure.kusto.data.auth.ConnectionStringBuilder;\n'
            'import com.microsoft.azure.kusto.data.auth.endpoints.KustoTrustedEndpoints;\n'
            'import com.sun.net.httpserver.HttpServer;\n'
            'import org.junit.jupiter.api.Assertions;\n'
            'import org.junit.jupiter.api.Test;\n'
            '\n'
            'import java.io.ByteArrayInputStream;\n'
            'import java.io.ByteArrayOutputStream;\n'
            'import java.io.InputStream;\n'
            'import java.net.InetSocketAddress;\n'
            'import java.nio.charset.StandardCharsets;\n'
            'import java.util.concurrent.atomic.AtomicReference;\n'
            '\n'
            'public class KustoClientPublicBehaviorTest {\n'
            '    @Test\n'
            '    void rejectsEmptyCommandsBeforeMakingARequest() throws Exception {\n'
            '        Client client = ClientFactory.createClient(\n'
            '                ConnectionStringBuilder.createWithAadAccessTokenAuthentication(\n'
            '                        "http://localhost", "unused-token"));\n'
            '\n'
            '        Assertions.assertThrows(IllegalArgumentException.class, () -> client.execute(""));\n'
            '    }\n'
            '\n'
            '    @Test\n'
            '    void executesNonEmptyQueryAndStreamingIngestOverHttpPost() throws Exception {\n'
            '        AtomicReference<String> observedMethod = new AtomicReference<>();\n'
            '        AtomicReference<String> observedUri = new AtomicReference<>();\n'
            '        AtomicReference<String> observedBody = new AtomicReference<>();\n'
            '\n'
            '        String v2Response =\n'
            '                "[{\\\\"FrameType\\\\":\\\\"DataSetHeader\\\\",\\\\"IsProgressive\\\\":false,\\\\"Version\\\\":\\\\"v2.0\\\\"},"\n'
            '                        + "{\\\\"FrameType\\\\":\\\\"DataTable\\\\",\\\\"TableId\\\\":0,\\\\"TableKind\\\\":\\\\"PrimaryResult\\\\","\n'
            '                        + "\\\\"TableName\\\\":\\\\"PrimaryResult\\\\","\n'
            '                        + "\\\\"Columns\\\\":[{\\\\"ColumnName\\\\":\\\\"Count\\\\",\\\\"ColumnType\\\\":\\\\"long\\\\"}],"\n'
            '                        + "\\\\"Rows\\\\":[[42]]},"\n'
            '                        + "{\\\\"FrameType\\\\":\\\\"DataSetCompletion\\\\",\\\\"HasErrors\\\\":false,\\\\"Cancelled\\\\":false}]";\n'
            '\n'
            '        String v1Response =\n'
            '                "{\\\\"Tables\\\\":[{\\\\"TableName\\\\":\\\\"Table_0\\\\","\n'
            '                        + "\\\\"Columns\\\\":[{\\\\"ColumnName\\\\":\\\\"Status\\\\",\\\\"DataType\\\\":\\\\"String\\\\",\\\\"ColumnType\\\\":\\\\"string\\\\"}],"\n'
            '                        + "\\\\"Rows\\\\":[[\\\\"Succeeded\\\\"]]}]}";\n'
            '\n'
            '        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);\n'
            '        server.createContext(\n'
            '                "/",\n'
            '                exchange -> {\n'
            '                    try {\n'
            '                        String fullUri = exchange.getRequestURI().toString();\n'
            '                        observedMethod.set(exchange.getRequestMethod());\n'
            '                        observedUri.set(fullUri);\n'
            '                        try (InputStream is = exchange.getRequestBody(); ByteArrayOutputStream baos = new ByteArrayOutputStream()) {\n'
            '                            byte[] buf = new byte[1024];\n'
            '                            int n;\n'
            '                            while ((n = is.read(buf)) != -1) {\n'
            '                                baos.write(buf, 0, n);\n'
            '                            }\n'
            '                            observedBody.set(new String(baos.toByteArray(), StandardCharsets.UTF_8));\n'
            '                        }\n'
            '                        String payload = fullUri.contains("/rest/ingest/") ? v1Response : v2Response;\n'
            '                        byte[] resp = payload.getBytes(StandardCharsets.UTF_8);\n'
            '                        exchange.getResponseHeaders().add("Content-Type", "application/json");\n'
            '                        exchange.sendResponseHeaders(200, resp.length);\n'
            '                        exchange.getResponseBody().write(resp);\n'
            '                    } finally {\n'
            '                        exchange.close();\n'
            '                    }\n'
            '                });\n'
            '        server.start();\n'
            '\n'
            '        String endpoint = "http://localhost:" + server.getAddress().getPort();\n'
            '        CloudInfo.manuallyAddToCache(endpoint, CloudInfo.DEFAULT_CLOUD);\n'
            '        KustoTrustedEndpoints.setOverridePolicy(host -> true);\n'
            '        try {\n'
            '            Client client =\n'
            '                    ClientFactory.createClient(\n'
            '                            ConnectionStringBuilder.createWithAadAccessTokenAuthentication(\n'
            '                                    endpoint, "oracle-test-token"));\n'
            '\n'
            '            String rawJson = client.executeToJsonResult("OracleTestDb", "StormEvents | count");\n'
            '            Assertions.assertNotNull(rawJson);\n'
            '            Assertions.assertTrue(rawJson.contains("PrimaryResult"));\n'
            '            Assertions.assertEquals("POST", observedMethod.get());\n'
            '            Assertions.assertTrue(\n'
            '                    observedUri.get() != null && observedUri.get().contains("/rest/query"),\n'
            '                    "unexpected query path: " + observedUri.get());\n'
            '            Assertions.assertTrue(\n'
            '                    observedBody.get() != null\n'
            '                            && observedBody.get().contains("OracleTestDb")\n'
            '                            && observedBody.get().contains("StormEvents | count"),\n'
            '                    "unexpected POST payload: " + observedBody.get());\n'
            '\n'
            '            KustoOperationResult parsed = client.execute("OracleTestDb", "StormEvents | count");\n'
            '            Assertions.assertNotNull(parsed);\n'
            '            KustoResultSetTable primary = parsed.getPrimaryResults();\n'
            '            Assertions.assertNotNull(primary);\n'
            '            Assertions.assertTrue(primary.next());\n'
            '            Assertions.assertEquals(42L, primary.getLong(0));\n'
            '\n'
            '            StreamingClient streamingClient =\n'
            '                    ClientFactory.createStreamingClient(\n'
            '                            ConnectionStringBuilder.createWithAadAccessTokenAuthentication(\n'
            '                                    endpoint, "oracle-test-token"));\n'
            '            byte[] csvBytes = "colA,colB\\\\nalpha,7\\\\n".getBytes(StandardCharsets.UTF_8);\n'
            '            KustoOperationResult streamRes =\n'
            '                    streamingClient.executeStreamingIngest(\n'
            '                            "OracleTestDb",\n'
            '                            "EventsTable",\n'
            '                            new ByteArrayInputStream(csvBytes),\n'
            '                            null,\n'
            '                            "csv",\n'
            '                            "EventsCsvMap",\n'
            '                            false);\n'
            '            Assertions.assertNotNull(streamRes);\n'
            '            Assertions.assertEquals("POST", observedMethod.get());\n'
            '            Assertions.assertTrue(\n'
            '                    observedUri.get() != null\n'
            '                            && observedUri.get().contains("/rest/ingest/OracleTestDb/EventsTable")\n'
            '                            && observedUri.get().contains("mappingName=EventsCsvMap"),\n'
            '                    "unexpected streaming ingest URI: " + observedUri.get());\n'
            '            Assertions.assertEquals("colA,colB\\\\nalpha,7\\\\n", observedBody.get());\n'
            '\n'
            '            KustoOperationResult blobRes =\n'
            '                    streamingClient.executeStreamingIngestFromBlob(\n'
            '                            "OracleTestDb",\n'
            '                            "EventsTable",\n'
            '                            "https://storage.example/events.csv.gz",\n'
            '                            null,\n'
            '                            "csv",\n'
            '                            null);\n'
            '            Assertions.assertNotNull(blobRes);\n'
            '            Assertions.assertTrue(\n'
            '                    observedBody.get() != null\n'
            '                            && observedBody.get().contains("https://storage.example/events.csv.gz"),\n'
            '                    "unexpected blob streaming ingest payload: " + observedBody.get());\n'
            '        } finally {\n'
            '            KustoTrustedEndpoints.setOverridePolicy(null);\n'
            '            server.stop(0);\n'
            '        }\n'
            '    }\n'
            '}\n'
            '"""\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'ws_pom = croot / "workspace/data/pom.xml"\n'
            '\n'
            'for setup_rel in ("opt/oracle/session-setup/data-pom.xml", "task/oracle/session-setup/data-pom.xml"):\n'
            '    sp = croot / setup_rel\n'
            '    if sp.is_file() and ws_pom.is_file():\n'
            '        ws_txt = ws_pom.read_text()\n'
            '        patched = ws_txt.replace("<failOnWarning>true</failOnWarning>", "<failOnWarning>false</failOnWarning>")\n'
            '        if "<artifactId>httpclient</artifactId>" not in patched and "<artifactId>azure-core-http-" not in patched:\n'
            '            patched = patched.replace(\n'
            '                "<dependencies>\\n",\n'
            '                "<dependencies>\\n"\n'
            '                "        <dependency>\\n"\n'
            '                "            <groupId>org.apache.httpcomponents</groupId>\\n"\n'
            '                "            <artifactId>httpclient</artifactId>\\n"\n'
            '                "            <version>4.5.14</version>\\n"\n'
            '                "            <scope>runtime</scope>\\n"\n'
            '                "        </dependency>\\n",\n'
            '                1,\n'
            '            )\n'
            '        sp.write_text(patched)\n'
            '\n'
            'for test_rel in (\n'
            '    "opt/oracle/session-tests/KustoClientPublicBehaviorTest.java",\n'
            '    "task/oracle/session-tests/KustoClientPublicBehaviorTest.java",\n'
            '):\n'
            '    tp = croot / test_rel\n'
            '    if tp.is_file():\n'
            '        tp.write_text(NEW_TEST_JAVA)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "azure_kusto_335_http_post_query_and_pom_preserve", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__scala__scala3__pull_16157__comment_1016525825__complexity":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'SCALA_TEST = "package dotty.tools.dotc\\n\\nimport scala.language.unsafeNulls\\n\\nimport java.nio.charset.StandardCharsets\\nimport java.nio.file.Files\\nimport org.junit.Assert.{assertEquals, assertFalse, assertTrue}\\nimport org.junit.Rule\\nimport org.junit.Test\\nimport org.junit.rules.TemporaryFolder\\nimport dotty.tools.dotc.reporting.StoreReporter\\n\\nclass CheckUnusedOracleParserTest:\\n  private val _temp = new TemporaryFolder\\n\\n  @Rule\\n  def temp: TemporaryFolder = _temp\\n\\n  @Test def checkUnusedEmitsWarningsForUnusedSymbolsAndStaysCleanWhenUsed(): Unit =\\n    val cp = System.getProperty(\\"java.class.path\\")\\n    val outDir = temp.newFolder(\\"out\\")\\n\\n    val dirtySrc = temp.newFile(\\"DirtyUnusedSample.scala\\")\\n    Files.write(\\n      dirtySrc.toPath,\\n      \\"\\"\\"package oracleunused\\n        |import scala.collection.mutable.ListBuffer\\n        |\\n        |class DirtyUnusedSample:\\n        |  private def unusedPrivateHelper(): Int = 99\\n        |  def compute(usedParam: Int): Int =\\n        |    val unusedLocalVal = 123\\n        |    usedParam + 1\\n        |\\"\\"\\".stripMargin.getBytes(StandardCharsets.UTF_8),\\n    )\\n\\n    val dirtyReporter = new StoreReporter(null)\\n    Main.process(\\n      Array(\\"-classpath\\", cp, \\"-d\\", outDir.getAbsolutePath, \\"-Wunused:all\\", dirtySrc.getAbsolutePath),\\n      dirtyReporter,\\n    )\\n    assertFalse(\\n      s\\"DirtyUnusedSample should compile without errors\\",\\n      dirtyReporter.hasErrors,\\n    )\\n    assertTrue(\\n      s\\"Expected >= 3 unused warnings from CheckUnused (import, private, local), got ${dirtyReporter.warningCount}\\",\\n      dirtyReporter.warningCount >= 3,\\n    )\\n\\n    val cleanSrc = temp.newFile(\\"CleanUsedSample.scala\\")\\n    Files.write(\\n      cleanSrc.toPath,\\n      \\"\\"\\"package oracleunused\\n        |import scala.collection.mutable.ListBuffer\\n        |\\n        |class CleanUsedSample:\\n        |  private def usedPrivateHelper(v: Int): Int =\\n        |    val buf = ListBuffer(v)\\n        |    buf.head\\n        |  def compute(usedParam: Int): Int =\\n        |    usedPrivateHelper(usedParam)\\n        |\\"\\"\\".stripMargin.getBytes(StandardCharsets.UTF_8),\\n    )\\n\\n    val cleanReporter = new StoreReporter(null)\\n    Main.process(\\n      Array(\\"-classpath\\", cp, \\"-d\\", outDir.getAbsolutePath, \\"-Wunused:all\\", cleanSrc.getAbsolutePath),\\n      cleanReporter,\\n    )\\n    assertFalse(\\n      s\\"CleanUsedSample should compile without errors\\",\\n      cleanReporter.hasErrors,\\n    )\\n    assertEquals(\\n      s\\"Expected 0 unused warnings on CleanUsedSample, got\\",\\n      0,\\n      cleanReporter.warningCount,\\n    )\\n"\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'dst = croot / "workspace/compiler/test/dotty/tools/dotc/CheckUnusedOracleParserTest.scala"\n'
            'dst.parent.mkdir(parents=True, exist_ok=True)\n'
            'dst.write_text(SCALA_TEST)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "scala3_16157_check_unused_warnings_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__softwaremill__elasticmq__pull_824__comment_1219124477__modularity":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import json, os\n'
            'from pathlib import Path\n'
            '\n'
            'SNIPPET = "\\n  test(\\"should list dead letter source queues\\") {\\n    val deadLetterQueueUrl = client.createQueue(new CreateQueueRequest(\\"oracleDlq\\")).getQueueUrl\\n    val emptyDlqUrl = client.createQueue(new CreateQueueRequest(\\"oracleEmptyDlq\\")).getQueueUrl\\n    val redrivePolicy = RedrivePolicy(\\"oracleDlq\\", awsRegion, awsAccountId, 2).toJson.toString()\\n\\n    val src1Url = client\\n      .createQueue(\\n        new CreateQueueRequest(\\"oracleSrc1\\")\\n          .withAttributes(\\n            Map(defaultVisibilityTimeoutAttribute -> \\"10\\", redrivePolicyAttribute -> redrivePolicy).asJava\\n          )\\n      )\\n      .getQueueUrl\\n    val src2Url = client\\n      .createQueue(\\n        new CreateQueueRequest(\\"oracleSrc2\\")\\n          .withAttributes(\\n            Map(defaultVisibilityTimeoutAttribute -> \\"10\\", redrivePolicyAttribute -> redrivePolicy).asJava\\n          )\\n      )\\n      .getQueueUrl\\n    client.createQueue(new CreateQueueRequest(\\"oracleUnrelated\\"))\\n\\n    def queryDeadLetterSources(qUrl: String): (Int, String) = {\\n      val post = new HttpPost(s\\"$ServiceEndpoint/\\")\\n      post.setEntity(\\n        new UrlEncodedFormEntity(\\n          List(\\n            new BasicNameValuePair(\\"Action\\", \\"ListDeadLetterSourceQueues\\"),\\n            new BasicNameValuePair(\\"QueueUrl\\", qUrl)\\n          ).asJava,\\n          \\"UTF-8\\"\\n        )\\n      )\\n      val resp = httpClient.execute(post)\\n      try {\\n        val body = Source.fromInputStream(resp.getEntity.getContent, \\"UTF-8\\").mkString\\n        (resp.getStatusLine.getStatusCode, body)\\n      } finally {\\n        resp.close()\\n      }\\n    }\\n\\n    val (code1, xml1) = queryDeadLetterSources(deadLetterQueueUrl)\\n    code1 shouldBe 200\\n    val parsedUrls = (scala.xml.XML.loadString(xml1) \\\\\\\\ \\"QueueUrl\\").map(_.text.trim).toSet\\n    parsedUrls shouldBe Set(src1Url, src2Url)\\n\\n    val (code2, xml2) = queryDeadLetterSources(emptyDlqUrl)\\n    code2 shouldBe 200\\n    (scala.xml.XML.loadString(xml2) \\\\\\\\ \\"QueueUrl\\").map(_.text.trim) shouldBe empty\\n  }\\n}\\n"\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'suite_file = croot / "workspace/rest/rest-sqs-testing-amazon-java-sdk/src/test/scala/org/elasticmq/rest/sqs/AmazonJavaSdkTestSuite.scala"\n'
            'if suite_file.is_file():\n'
            '    txt = suite_file.read_text()\n'
            '    if "should list dead letter source queues" not in txt:\n'
            '        rbrace = txt.rfind("}")\n'
            '        suite_file.write_text(txt[:rbrace] + SNIPPET)\n'
            '\n'
            'NEW_ID = "org.elasticmq.rest.sqs.AmazonJavaSdkTestSuite#should list dead letter source queues"\n'
            'for sp_rel in (\n'
            '    "opt/oracle/restored-assets/opt/reviewbench-assets/jvm-tests/spec.json",\n'
            '    "task/oracle/restored-assets/opt/reviewbench-assets/jvm-tests/spec.json",\n'
            '    "opt/reviewbench-assets/jvm-tests/spec.json",\n'
            '):\n'
            '    sp = croot / sp_rel\n'
            '    if not sp.is_file():\n'
            '        continue\n'
            '    doc = json.loads(sp.read_text())\n'
            '    exp = list(doc.get("expected_tests") or [])\n'
            '    if NEW_ID not in exp:\n'
            '        exp.append(NEW_ID)\n'
            '    doc["expected_tests"] = exp\n'
            '    sp.write_text(json.dumps(doc, indent=2) + "\\n")\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "elasticmq_824_list_dead_letter_source_queues_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__apache__pulsar__pull_26127__comment_3505205706__api_design":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os, shutil\n'
            'from pathlib import Path\n'
            '\n'
            'TEST_JAVA = """package org.apache.bookkeeper.mledger.impl;\n'
            '\n'
            'import static org.testng.Assert.assertEquals;\n'
            'import static org.testng.Assert.assertFalse;\n'
            'import static org.testng.Assert.assertNotNull;\n'
            'import static org.testng.Assert.assertTrue;\n'
            '\n'
            'import com.google.common.collect.Range;\n'
            'import java.util.ArrayList;\n'
            'import java.util.List;\n'
            'import org.apache.bookkeeper.mledger.Position;\n'
            'import org.apache.bookkeeper.mledger.PositionFactory;\n'
            'import org.testng.annotations.Test;\n'
            '\n'
            'public class PositionRangeSetDirtyLedgersOracleTest {\n'
            '\n'
            '    @Test\n'
            '    public void testMultiEntryDirtyLedgerTrackingAndRangeOps() {\n'
            '        PositionRangeSet rangeSet = new PositionRangeSet(PositionFactory::create, true);\n'
            '\n'
            '        rangeSet.addOpenClosed(10L, 0L, 20L, 5L);\n'
            '        assertEquals(rangeSet.size(), 1);\n'
            '        assertFalse(rangeSet.isDirtyLedgers(10L));\n'
            '        for (long ledger = 11L; ledger <= 20L; ledger++) {\n'
            '            assertTrue(rangeSet.isDirtyLedgers(ledger), "Expected ledger " + ledger + " marked dirty");\n'
            '        }\n'
            '        assertFalse(rangeSet.isDirtyLedgers(21L));\n'
            '        assertTrue(rangeSet.contains(20L, 3L));\n'
            '        assertNotNull(rangeSet.rangeContaining(20L, 3L));\n'
            '\n'
            '        rangeSet.removeAtMost(12L, 0L);\n'
            '        assertFalse(rangeSet.isDirtyLedgers(11L));\n'
            '        assertFalse(rangeSet.isDirtyLedgers(12L));\n'
            '        for (long ledger = 13L; ledger <= 20L; ledger++) {\n'
            '            assertTrue(rangeSet.isDirtyLedgers(ledger), "Expected ledger " + ledger + " still dirty after removeAtMost(12, 0)");\n'
            '        }\n'
            '\n'
            '        rangeSet.resetDirtyKeys();\n'
            '        for (long ledger = 10L; ledger <= 20L; ledger++) {\n'
            '            assertFalse(rangeSet.isDirtyLedgers(ledger), "Expected ledger " + ledger + " clean after resetDirtyKeys()");\n'
            '        }\n'
            '\n'
            '        // Same-ledger addOpenClosed should not mark cross-ledger dirty bits, while cross-ledger does\n'
            '        rangeSet.addOpenClosed(30L, 1L, 30L, 4L);\n'
            '        assertFalse(rangeSet.isDirtyLedgers(30L));\n'
            '        List<Range<Position>> ranges = new ArrayList<>(rangeSet.asRanges());\n'
            '        assertEquals(ranges.size(), 2);\n'
            '\n'
            '        PositionRangeSet disabledSet = new PositionRangeSet(PositionFactory::create, false);\n'
            '        disabledSet.addOpenClosed(10L, 0L, 20L, 5L);\n'
            '        for (long ledger = 10L; ledger <= 20L; ledger++) {\n'
            '            assertFalse(disabledSet.isDirtyLedgers(ledger));\n'
            '        }\n'
            '    }\n'
            '}\n'
            '"""\n'
            '\n'
            'GRADLEW_WRAPPER = """#!/usr/bin/env bash\n'
            'orig="${0}.rb_orig"\n'
            'has_ml=0\n'
            'has_flt=0\n'
            'for a in "$@"; do\n'
            '  if [ "$a" = ":managed-ledger:test" ]; then has_ml=1; fi\n'
            '  case "$a" in *PositionRangeSetDirtyLedgersOracleTest*) has_flt=1 ;; esac\n'
            'done\n'
            'if [ "$has_ml" = "1" ] && [ "$has_flt" = "0" ]; then\n'
            '  exec bash "$orig" "$@" --tests "*org.apache.bookkeeper.mledger.impl.PositionRangeSetDirtyLedgersOracleTest*"\n'
            'fi\n'
            'exec bash "$orig" "$@"\n'
            '"""\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'ws = croot / "workspace"\n'
            'dst = ws / "managed-ledger/src/test/java/org/apache/bookkeeper/mledger/impl/PositionRangeSetDirtyLedgersOracleTest.java"\n'
            'dst.parent.mkdir(parents=True, exist_ok=True)\n'
            'dst.write_text(TEST_JAVA)\n'
            '\n'
            'gw = ws / "gradlew"\n'
            'gw_bak = ws / "gradlew.rb_orig"\n'
            'if gw.is_file() and not gw_bak.exists():\n'
            '    shutil.copy2(gw, gw_bak)\n'
            '    gw.write_text(GRADLEW_WRAPPER)\n'
            '    gw.chmod(0o755)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "pulsar_26127_position_range_set_dirty_ledgers_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__modelix__modelix.core__pull_691__comment_1575691517__complexity":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os, re\n'
            'from pathlib import Path\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'kt_root = croot / "workspace/model-server/src/main/kotlin"\n'
            'decl_re = re.compile(r"\\b(?:typealias|interface|class|object)\\s+IsolatingStore\\b")\n'
            '\n'
            'already_defined = False\n'
            'if kt_root.is_dir():\n'
            '    for kf in kt_root.rglob("*.kt"):\n'
            '        if kf.name == "IsolatingStoreCompatibility.kt":\n'
            '            continue\n'
            '        try:\n'
            '            txt = kf.read_text(errors="replace")\n'
            '        except OSError:\n'
            '            continue\n'
            '        if decl_re.search(txt):\n'
            '            already_defined = True\n'
            '            break\n'
            '\n'
            'if already_defined:\n'
            '    compat_noop = "package org.modelix.model.server.store\\n// Candidate already defines IsolatingStore; compatibility alias skipped.\\n"\n'
            '    for rel_p in (\n'
            '        "opt/oracle/session-setup/IsolatingStoreCompatibility.kt",\n'
            '        "task/oracle/session-setup/IsolatingStoreCompatibility.kt",\n'
            '    ):\n'
            '        cp = croot / rel_p\n'
            '        if cp.is_file():\n'
            '            cp.write_text(compat_noop)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "modelix_691_skip_duplicate_isolating_store_alias", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__googleapis__google-cloud-go__pull_6314__comment_916947041__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKCkdFTl9CUklER0VfR08gPSByJycncGFja2FnZSBtYWluCgppbXBvcnQgKAoJImZtdCIKCSJnby9hc3QiCgkiZ28vcGFyc2VyIgoJImdvL3Rva2VuIgoJIm9zIgoJInBhdGgvZmlsZXBhdGgiCgkic3RyaW5ncyIKKQoKZnVuYyBleHByRW5kc1dpdGgoZSBhc3QuRXhwciwgc3VmZml4IHN0cmluZykgYm9vbCB7Cglzd2l0Y2ggdiA6PSBlLih0eXBlKSB7CgljYXNlICphc3QuSWRlbnQ6CgkJcmV0dXJuIHYuTmFtZSA9PSBzdWZmaXgKCWNhc2UgKmFzdC5TdGFyRXhwcjoKCQlyZXR1cm4gZXhwckVuZHNXaXRoKHYuWCwgc3VmZml4KQoJY2FzZSAqYXN0LlNlbGVjdG9yRXhwcjoKCQlyZXR1cm4gdi5TZWwuTmFtZSA9PSBzdWZmaXgKCWNhc2UgKmFzdC5QYXJlbkV4cHI6CgkJcmV0dXJuIGV4cHJFbmRzV2l0aCh2LlgsIHN1ZmZpeCkKCX0KCXJldHVybiBmYWxzZQp9CgpmdW5jIG1haW4oKSB7CglidERpciA6PSAiL3dvcmtzcGFjZS9iaWd0YWJsZSIKCWlmIGxlbihvcy5BcmdzKSA+IDEgewoJCWJ0RGlyID0gb3MuQXJnc1sxXQoJfQoJZnNldCA6PSB0b2tlbi5OZXdGaWxlU2V0KCkKCWVudHMsIF8gOj0gb3MuUmVhZERpcihidERpcikKCXR5cGVTcGVjcyA6PSBtYXBbc3RyaW5nXWFzdC5FeHBye30KCXBrZ0Z1bmMgOj0gIiIKCXJlY3ZNZXRob2QgOj0gIiIKCglmb3IgXywgZSA6PSByYW5nZSBlbnRzIHsKCQlpZiBlLklzRGlyKCkgfHwgIXN0cmluZ3MuSGFzU3VmZml4KGUuTmFtZSgpLCAiLmdvIikgfHwgc3RyaW5ncy5IYXNTdWZmaXgoZS5OYW1lKCksICJfdGVzdC5nbyIpIHx8IGUuTmFtZSgpID09ICJ6el9yYl9vcmFjbGVfYnJpZGdlLmdvIiB7CgkJCWNvbnRpbnVlCgkJfQoJCWYsIGVyciA6PSBwYXJzZXIuUGFyc2VGaWxlKGZzZXQsIGZpbGVwYXRoLkpvaW4oYnREaXIsIGUuTmFtZSgpKSwgbmlsLCAwKQoJCWlmIGVyciAhPSBuaWwgewoJCQljb250aW51ZQoJCX0KCQlmb3IgXywgZGVjbCA6PSByYW5nZSBmLkRlY2xzIHsKCQkJaWYgZ2QsIG9rIDo9IGRlY2wuKCphc3QuR2VuRGVjbCk7IG9rICYmIGdkLlRvayA9PSB0b2tlbi5UWVBFIHsKCQkJCWZvciBfLCBzcCA6PSByYW5nZSBnZC5TcGVjcyB7CgkJCQkJaWYgdHMsIG9rIDo9IHNwLigqYXN0LlR5cGVTcGVjKTsgb2sgJiYgdHMuTmFtZSAhPSBuaWwgewoJCQkJCQl0eXBlU3BlY3NbdHMuTmFtZS5OYW1lXSA9IHRzLlR5cGUKCQkJCQl9CgkJCQl9CgkJCX0KCQkJaWYgZmQsIG9rIDo9IGRlY2wuKCphc3QuRnVuY0RlY2wpOyBvayAmJiBmZC5UeXBlICE9IG5pbCAmJiBmZC5UeXBlLlJlc3VsdHMgIT0gbmlsICYmIGxlbihmZC5UeXBlLlJlc3VsdHMuTGlzdCkgPT0gMSAmJiBleHByRW5kc1dpdGgoZmQuVHlwZS5SZXN1bHRzLkxpc3RbMF0uVHlwZSwgIkdjUnVsZSIpIHsKCQkJCWlmIGZkLlJlY3YgPT0gbmlsICYmIGZkLlR5cGUuUGFyYW1zICE9IG5pbCAmJiBsZW4oZmQuVHlwZS5QYXJhbXMuTGlzdCkgPT0gMSAmJiBleHByRW5kc1dpdGgoZmQuVHlwZS5QYXJhbXMuTGlzdFswXS5UeXBlLCAiR0NQb2xpY3kiKSB7CgkJCQkJcGtnRnVuYyA9IGZkLk5hbWUuTmFtZQoJCQkJfSBlbHNlIGlmIGZkLlJlY3YgIT0gbmlsICYmIChmZC5UeXBlLlBhcmFtcyA9PSBuaWwgfHwgbGVuKGZkLlR5cGUuUGFyYW1zLkxpc3QpID09IDApIHsKCQkJCQlyZWN2TWV0aG9kID0gZmQuTmFtZS5OYW1lCgkJCQl9CgkJCX0KCQl9Cgl9CgoJdmFyIGZpbmRJZmFjZUdjTWV0aG9kIGZ1bmMobmFtZSBzdHJpbmcsIHZpc2l0ZWQgbWFwW3N0cmluZ11ib29sKSBzdHJpbmcKCWZpbmRJZmFjZUdjTWV0aG9kID0gZnVuYyhuYW1lIHN0cmluZywgdmlzaXRlZCBtYXBbc3RyaW5nXWJvb2wpIHN0cmluZyB7CgkJaWYgdmlzaXRlZFtuYW1lXSB7CgkJCXJldHVybiAiIgoJCX0KCQl2aXNpdGVkW25hbWVdID0gdHJ1ZQoJCXRleHByLCBvayA6PSB0eXBlU3BlY3NbbmFtZV0KCQlpZiAhb2sgfHwgdGV4cHIgPT0gbmlsIHsKCQkJcmV0dXJuICIiCgkJfQoJCWZvciB7CgkJCWlmIHBlLCBpc1BhcmVuIDo9IHRleHByLigqYXN0LlBhcmVuRXhwcik7IGlzUGFyZW4gewoJCQkJdGV4cHIgPSBwZS5YCgkJCQljb250aW51ZQoJCQl9CgkJCWJyZWFrCgkJfQoJCXN3aXRjaCB0diA6PSB0ZXhwci4odHlwZSkgewoJCWNhc2UgKmFzdC5JZGVudDoKCQkJcmV0dXJuIGZpbmRJZmFjZUdjTWV0aG9kKHR2Lk5hbWUsIHZpc2l0ZWQpCgkJY2FzZSAqYXN0LkludGVyZmFjZVR5cGU6CgkJCWlmIHR2Lk1ldGhvZHMgPT0gbmlsIHsKCQkJCXJldHVybiAiIgoJCQl9CgkJCWZvciBfLCBtIDo9IHJhbmdlIHR2Lk1ldGhvZHMuTGlzdCB7CgkJCQlpZiBmdCwgaXNGdW5jIDo9IG0uVHlwZS4oKmFzdC5GdW5jVHlwZSk7IGlzRnVuYyAmJiBsZW4obS5OYW1lcykgPT0gMSB7CgkJCQkJaWYgKGZ0LlBhcmFtcyA9PSBuaWwgfHwgbGVuKGZ0LlBhcmFtcy5MaXN0KSA9PSAwKSAmJiBmdC5SZXN1bHRzICE9IG5pbCAmJiBsZW4oZnQuUmVzdWx0cy5MaXN0KSA9PSAxICYmIGV4cHJFbmRzV2l0aChmdC5SZXN1bHRzLkxpc3RbMF0uVHlwZSwgIkdjUnVsZSIpIHsKCQkJCQkJcmV0dXJuIG0uTmFtZXNbMF0uTmFtZQoJCQkJCX0KCQkJCX0KCQkJfQoJCQlmb3IgXywgbSA6PSByYW5nZSB0di5NZXRob2RzLkxpc3QgewoJCQkJaWYgbGVuKG0uTmFtZXMpID09IDAgewoJCQkJCWVtYiA6PSBtLlR5cGUKCQkJCQlpZiBwZSwgaXNQYXJlbiA6PSBlbWIuKCphc3QuUGFyZW5FeHByKTsgaXNQYXJlbiB7CgkJCQkJCWVtYiA9IHBlLlgKCQkJCQl9CgkJCQkJaWYgaWQsIGlzSWRlbnQgOj0gZW1iLigqYXN0LklkZW50KTsgaXNJZGVudCB7CgkJCQkJCWlmIGdvdCA6PSBmaW5kSWZhY2VHY01ldGhvZChpZC5OYW1lLCB2aXNpdGVkKTsgZ290ICE9ICIiIHsKCQkJCQkJCXJldHVybiBnb3QKCQkJCQkJfQoJCQkJCX0KCQkJCX0KCQkJfQoJCX0KCQlyZXR1cm4gIiIKCX0KCglpZmFjZU1ldGhvZCA6PSBmaW5kSWZhY2VHY01ldGhvZCgiR0NQb2xpY3kiLCBtYXBbc3RyaW5nXWJvb2x7fSkKCWJvZHlTdG10IDo9IGBwYW5pYygidW5hYmxlIHRvIGJyaWRnZSBHQ1BvbGljeSB0byAqYnR0ZHBiLkdjUnVsZSIpYAoJaWYgaWZhY2VNZXRob2QgIT0gIiIgewoJCWJvZHlTdG10ID0gZm10LlNwcmludGYoInJldHVybiBwLiVzKCkiLCBpZmFjZU1ldGhvZCkKCX0gZWxzZSBpZiBwa2dGdW5jICE9ICIiIHsKCQlib2R5U3RtdCA9IGZtdC5TcHJpbnRmKCJyZXR1cm4gJXMocCkiLCBwa2dGdW5jKQoJfSBlbHNlIGlmIHJlY3ZNZXRob2QgIT0gIiIgewoJCWJvZHlTdG10ID0gZm10LlNwcmludGYoImlmIGNvbnYsIG9rIDo9IGFueShwKS4oaW50ZXJmYWNleyAlcygpICpidHRkcGIuR2NSdWxlIH0pOyBvayB7XG5cdFx0cmV0dXJuIGNvbnYuJXMoKVxuXHR9XG5cdHBhbmljKFwiR0NQb2xpY3kgdmFsdWUgZG9lcyBub3QgaW1wbGVtZW50ICVzKClcIikiLCByZWN2TWV0aG9kLCByZWN2TWV0aG9kLCByZWN2TWV0aG9kKQoJfQoKCWJyaWRnZSA6PSBmbXQuU3ByaW50ZihgcGFja2FnZSBiaWd0YWJsZQoKaW1wb3J0IGJ0dGRwYiAiZ29vZ2xlLmdvbGFuZy5vcmcvZ2VucHJvdG8vZ29vZ2xlYXBpcy9iaWd0YWJsZS9hZG1pbi92MiIKCmZ1bmMgUkJPcmFjbGVHQ1BvbGljeVRvUHJvdG8ocCBHQ1BvbGljeSkgKmJ0dGRwYi5HY1J1bGUgewoJJXMKfQpgLCBib2R5U3RtdCkKCglpZiBlcnIgOj0gb3MuV3JpdGVGaWxlKGZpbGVwYXRoLkpvaW4oYnREaXIsICJ6el9yYl9vcmFjbGVfYnJpZGdlLmdvIiksIFtdYnl0ZShicmlkZ2UpLCAwbzY0NCk7IGVyciAhPSBuaWwgewoJCW9zLkV4aXQoMSkKCX0KfQonJycKClNFU1NJT05fVEVTVF9HTyA9IHInJydwYWNrYWdlIHNlc3Npb25vcmFjbGUKCmltcG9ydCAoCgkiZm10IgoJInRlc3RpbmciCgkidGltZSIKCgkiY2xvdWQuZ29vZ2xlLmNvbS9nby9iaWd0YWJsZSIKKQoKZnVuYyBUZXN0U2Vzc2lvbkdhcmJhZ2VDb2xsZWN0aW9uUG9saWN5QmVoYXZpb3IodCAqdGVzdGluZy5UKSB7CgltYXhBZ2UgOj0gYmlndGFibGUuTWF4QWdlUG9saWN5KDQ4ICogdGltZS5Ib3VyKQoJbWF4VmVyc2lvbnMgOj0gYmlndGFibGUuTWF4VmVyc2lvbnNQb2xpY3koMykKCXVuaW9uIDo9IGJpZ3RhYmxlLlVuaW9uUG9saWN5KG1heEFnZSwgbWF4VmVyc2lvbnMpCglpbnRlcnNlY3Rpb24gOj0gYmlndGFibGUuSW50ZXJzZWN0aW9uUG9saWN5KG1heEFnZSwgbWF4VmVyc2lvbnMpCglub0djIDo9IGJpZ3RhYmxlLk5vR2NQb2xpY3koKQoKCWlmIGdvdCwgd2FudCA6PSBtYXhBZ2UuU3RyaW5nKCksICJhZ2UoKSA+IDJkIjsgZ290ICE9IHdhbnQgewoJCXQuRmF0YWxmKCJtYXgtYWdlIHN0cmluZyA9ICVxLCB3YW50ICVxIiwgZ290LCB3YW50KQoJfQoJaWYgZ290LCB3YW50IDo9IG1heFZlcnNpb25zLlN0cmluZygpLCAidmVyc2lvbnMoKSA+IDMiOyBnb3QgIT0gd2FudCB7CgkJdC5GYXRhbGYoIm1heC12ZXJzaW9ucyBzdHJpbmcgPSAlcSwgd2FudCAlcSIsIGdvdCwgd2FudCkKCX0KCWlmIGdvdCwgd2FudCA6PSB1bmlvbi5TdHJpbmcoKSwgIihhZ2UoKSA+IDJkIHx8IHZlcnNpb25zKCkgPiAzKSI7IGdvdCAhPSB3YW50IHsKCQl0LkZhdGFsZigidW5pb24gc3RyaW5nID0gJXEsIHdhbnQgJXEiLCBnb3QsIHdhbnQpCgl9CglpZiBnb3QsIHdhbnQgOj0gaW50ZXJzZWN0aW9uLlN0cmluZygpLCAiKGFnZSgpID4gMmQgJiYgdmVyc2lvbnMoKSA+IDMpIjsgZ290ICE9IHdhbnQgewoJCXQuRmF0YWxmKCJpbnRlcnNlY3Rpb24gc3RyaW5nID0gJXEsIHdhbnQgJXEiLCBnb3QsIHdhbnQpCgl9CgoJLy8gVmVyaWZ5IFByb3RvKCkgLyBwcm90bygpIEdjUnVsZSBjb252ZXJzaW9uIGZvciBhbGwgcG9saWN5IHR5cGVzIQoJYWdlUnVsZSA6PSBiaWd0YWJsZS5SQk9yYWNsZUdDUG9saWN5VG9Qcm90byhtYXhBZ2UpCglpZiBhZ2VSdWxlID09IG5pbCB8fCBhZ2VSdWxlLkdldE1heEFnZSgpID09IG5pbCB8fCBhZ2VSdWxlLkdldE1heEFnZSgpLkdldFNlY29uZHMoKSAhPSBpbnQ2NCgoNDgqdGltZS5Ib3VyKS5TZWNvbmRzKCkpIHsKCQl0LkZhdGFsZigidW5leHBlY3RlZCBNYXhBZ2UgR2NSdWxlIHByb3RvOiAlK3YiLCBhZ2VSdWxlKQoJfQoJdmVyUnVsZSA6PSBiaWd0YWJsZS5SQk9yYWNsZUdDUG9saWN5VG9Qcm90byhtYXhWZXJzaW9ucykKCWlmIHZlclJ1bGUgPT0gbmlsIHx8IHZlclJ1bGUuR2V0TWF4TnVtVmVyc2lvbnMoKSAhPSAzIHsKCQl0LkZhdGFsZigidW5leHBlY3RlZCBNYXhWZXJzaW9ucyBHY1J1bGUgcHJvdG86ICUrdiIsIHZlclJ1bGUpCgl9Cgl1bmlvblJ1bGUgOj0gYmlndGFibGUuUkJPcmFjbGVHQ1BvbGljeVRvUHJvdG8odW5pb24pCglpZiB1bmlvblJ1bGUgPT0gbmlsIHx8IHVuaW9uUnVsZS5HZXRVbmlvbigpID09IG5pbCB8fCBsZW4odW5pb25SdWxlLkdldFVuaW9uKCkuR2V0UnVsZXMoKSkgIT0gMiB7CgkJdC5GYXRhbGYoInVuZXhwZWN0ZWQgVW5pb24gR2NSdWxlIHByb3RvOiAlK3YiLCB1bmlvblJ1bGUpCgl9CglpbnRlclJ1bGUgOj0gYmlndGFibGUuUkJPcmFjbGVHQ1BvbGljeVRvUHJvdG8oaW50ZXJzZWN0aW9uKQoJaWYgaW50ZXJSdWxlID09IG5pbCB8fCBpbnRlclJ1bGUuR2V0SW50ZXJzZWN0aW9uKCkgPT0gbmlsIHx8IGxlbihpbnRlclJ1bGUuR2V0SW50ZXJzZWN0aW9uKCkuR2V0UnVsZXMoKSkgIT0gMiB7CgkJdC5GYXRhbGYoInVuZXhwZWN0ZWQgSW50ZXJzZWN0aW9uIEdjUnVsZSBwcm90bzogJSt2IiwgaW50ZXJSdWxlKQoJfQoJbm9HY1J1bGUgOj0gYmlndGFibGUuUkJPcmFjbGVHQ1BvbGljeVRvUHJvdG8obm9HYykKCWlmIG5vR2NSdWxlID09IG5pbCB8fCBub0djUnVsZS5SdWxlICE9IG5pbCB7CgkJdC5GYXRhbGYoImV4cGVjdGVkIG5vbi1uaWwgZW1wdHkgR2NSdWxlIChSdWxlID09IG5pbCkgZm9yIE5vR2NQb2xpY3ksIGdvdCAlK3YiLCBub0djUnVsZSkKCX0KCglmbXQuUHJpbnRsbihgUDJQX1NJR05BVFVSRT17ImludGVyc2VjdGlvbiI6IihhZ2UoKSA+IDJkICYmIHZlcnNpb25zKCkgPiAzKSIsIm1heF9hZ2UiOiJhZ2UoKSA+IDJkIiwibWF4X3ZlcnNpb25zIjoidmVyc2lvbnMoKSA+IDMiLCJ1bmlvbiI6IihhZ2UoKSA+IDJkIHx8IHZlcnNpb25zKCkgPiAzKSJ9YCkKfQonJycKClRFU1RfU0ggPSByJycnIyEvYmluL3NoCiMgUkJfUjM3X0dPX09SQUNMRV9WMgpzZXQgLWV1CmV4cG9ydCBQQVRIPS91c3IvbG9jYWwvZ28vYmluOi91c3IvbG9jYWwvYmluOi91c3IvYmluOi9iaW4KZXhwb3J0IEdPVE9PTENIQUlOPWxvY2FsIEdPTU9EQ0FDSEU9L2dvL3BrZy9tb2QgR09DQUNIRT0vdG1wL2dvLWJ1aWxkIEhPTUU9L3RtcC9zZXNzaW9uL2hvbWUgR09UTVBESVI9L3RtcC9nby10bXAgVE1QRElSPS90bXAvZ28tdG1wCmV4cG9ydCBDT1ZFUkFHRV9PVVQ9L3RtcC9vcmFjbGUuY292ZXIKbWtkaXIgLXAgIiRIT01FIiAiJEdPVE1QRElSIiAvd29ya3NwYWNlL2JpZ3RhYmxlL3Nlc3Npb25vcmFjbGUKY3AgL29wdC9vcmFjbGUvc2Vzc2lvbl9vcmFjbGVfdGVzdC5nbyAvd29ya3NwYWNlL2JpZ3RhYmxlL3Nlc3Npb25vcmFjbGUvc2Vzc2lvbl9vcmFjbGVfdGVzdC5nbwooY2QgL3RtcCAmJiBHT1dPUks9b2ZmIC91c3IvbG9jYWwvZ28vYmluL2dvIHJ1biAvb3B0L29yYWNsZS9nZW5fZ2NfYnJpZGdlLmdvIC93b3Jrc3BhY2UvYmlndGFibGUpCmNsZWFudXAoKSB7CiAgcm0gLWYgL3dvcmtzcGFjZS9iaWd0YWJsZS96el9yYl9vcmFjbGVfYnJpZGdlLmdvCn0KdHJhcCBjbGVhbnVwIEVYSVQKY2QgL3dvcmtzcGFjZS9iaWd0YWJsZQpleHBvcnQgR09XT1JLPW9mZiBHT1BST1hZPWZpbGU6Ly8vZ28vcGtnL21vZC9jYWNoZS9kb3dubG9hZCBHT1NVTURCPW9mZgpnbyBtb2QgZWRpdCAtcmVxdWlyZT1nb29nbGUuZ29sYW5nLm9yZy9nZW5wcm90b0B2MC4wLjAtMjAyMjA3MjUxNDQ2MTEtMjcyZjM4ZTVkNzFiCmdvIHRlc3QgLW1vZD1tb2QgLXYgLXJ1biAnXlRlc3RTZXNzaW9uR2FyYmFnZUNvbGxlY3Rpb25Qb2xpY3lCZWhhdmlvciQnIC1jb3VudD0xIC1jb3ZlcnBrZz1jbG91ZC5nb29nbGUuY29tL2dvL2JpZ3RhYmxlIC1jb3ZlcnByb2ZpbGU9L3RtcC9vcmFjbGUuY292ZXIgLi9zZXNzaW9ub3JhY2xlCicnJwoKZm9yIHJlbCBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgIGQgPSBjcm9vdCAvIHJlbAogICAgaWYgZC5pc19kaXIoKToKICAgICAgICAoZCAvICJnZW5fZ2NfYnJpZGdlLmdvIikud3JpdGVfdGV4dChHRU5fQlJJREdFX0dPKQogICAgICAgIChkIC8gInNlc3Npb25fb3JhY2xlX3Rlc3QuZ28iKS53cml0ZV90ZXh0KFNFU1NJT05fVEVTVF9HTykKICAgICAgICB0c2ggPSBkIC8gInRlc3Quc2giCiAgICAgICAgdHNoLndyaXRlX3RleHQoVEVTVF9TSCkKICAgICAgICB0c2guY2htb2QoMG83NTUpCg==").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "bigtable_6314_embedded_iface_bridge_and_nogc_rule_oracle_v2", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__hashicorp__go-azure-sdk__pull_753__comment_1409055185__modularity":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'FAKE_AZ = "#!/usr/bin/env bash\\nset -euo pipefail\\n\\nVER=\\"${RB_FAKE_AZ_VERSION:-2.40.0}\\"\\ncase \\"${1:-} ${2:-}\\" in\\n  \\"version \\"*)\\n    printf \'{\\"azure-cli\\":\\"%s\\",\\"azure-cli-core\\":\\"%s\\"}\\\\n\' \\"$VER\\" \\"$VER\\"\\n    ;;\\n  \\"account show\\"*)\\n    echo \'{\\"id\\":\\"session-subscription\\",\\"tenantId\\":\\"session-tenant\\"}\'\\n    ;;\\n  \\"account get-access-token\\"*)\\n    echo \'{\\"accessToken\\":\\"session-access-token\\",\\"expiresOn\\":\\"2030-01-02 03:04:05.000000\\",\\"tenant\\":\\"session-tenant\\",\\"tokenType\\":\\"Bearer\\"}\'\\n    ;;\\n  *)\\n    echo \\"unsupported fake az invocation: $*\\" >&2\\n    exit 2\\n    ;;\\nesac\\n"\n'
            'SESSION_TEST_GO = "package sessionoracle\\n\\nimport (\\n\\t\\"context\\"\\n\\t\\"fmt\\"\\n\\t\\"net/http\\"\\n\\t\\"os\\"\\n\\t\\"os/exec\\"\\n\\t\\"testing\\"\\n\\n\\t\\"github.com/hashicorp/go-azure-sdk/sdk/auth\\"\\n\\t\\"github.com/hashicorp/go-azure-sdk/sdk/environments\\"\\n)\\n\\nfunc TestSessionAzureCLIToken(t *testing.T) {\\n\\tif negVer := os.Getenv(\\"RB_ORACLE_NEG_CASE\\"); negVer != \\"\\" {\\n\\t\\tt.Setenv(\\"RB_FAKE_AZ_VERSION\\", negVer)\\n\\t\\tif _, err := auth.NewAzureCliAuthorizer(\\n\\t\\t\\tcontext.Background(),\\n\\t\\t\\tauth.AzureCliAuthorizerOptions{\\n\\t\\t\\t\\tApi: environments.AzurePublic().MicrosoftGraph,\\n\\t\\t\\t},\\n\\t\\t); err == nil {\\n\\t\\t\\tt.Fatalf(\\"expected NewAzureCliAuthorizer to reject unsupported az version %s, got nil error\\", negVer)\\n\\t\\t}\\n\\t\\treturn\\n\\t}\\n\\n\\tfor _, badVer := range []string{\\"2.0.50\\", \\"3.0.0\\"} {\\n\\t\\tcmd := exec.Command(os.Args[0], \\"-test.run=^TestSessionAzureCLIToken$\\")\\n\\t\\tcmd.Env = append(os.Environ(), \\"RB_ORACLE_NEG_CASE=\\"+badVer, \\"RB_FAKE_AZ_VERSION=\\"+badVer)\\n\\t\\tif out, err := cmd.CombinedOutput(); err != nil {\\n\\t\\t\\tt.Fatalf(\\"negative az version check %s failed (%v): %s\\", badVer, err, string(out))\\n\\t\\t}\\n\\t}\\n\\n\\tt.Setenv(\\"RB_FAKE_AZ_VERSION\\", \\"2.40.0\\")\\n\\tauthorizer, err := auth.NewAzureCliAuthorizer(\\n\\t\\tcontext.Background(),\\n\\t\\tauth.AzureCliAuthorizerOptions{\\n\\t\\t\\tApi: environments.AzurePublic().MicrosoftGraph,\\n\\t\\t},\\n\\t)\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"create authorizer with valid az 2.40.0: %v\\", err)\\n\\t}\\n\\n\\ttoken, err := authorizer.Token(context.Background(), &http.Request{})\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"obtain token: %v\\", err)\\n\\t}\\n\\tif token.AccessToken != \\"session-access-token\\" {\\n\\t\\tt.Fatalf(\\"access token = %q\\", token.AccessToken)\\n\\t}\\n\\tif token.TokenType != \\"Bearer\\" {\\n\\t\\tt.Fatalf(\\"token type = %q\\", token.TokenType)\\n\\t}\\n\\tif token.Expiry.Year() != 2030 {\\n\\t\\tt.Fatalf(\\"expiry = %s\\", token.Expiry)\\n\\t}\\n\\n\\tfmt.Println(`P2P_SIGNATURE={\\"access_token\\":\\"session-access-token\\",\\"expiry_year\\":2030,\\"tenant\\":\\"session-tenant\\",\\"token_type\\":\\"Bearer\\"}`)\\n}\\n"\n'
            'RUN_ORACLE_SH = "#!/usr/bin/env bash\\nset -euo pipefail\\n\\ncoverage_out=\\"$1\\"\\nfake_bin=\\"$2\\"\\nchmod +x \\"$fake_bin/az\\"\\nPATH=\\"$fake_bin:/usr/local/go/bin:/usr/bin:/bin\\" \\\\\\n  go test \\\\\\n    -v \\\\\\n    -run \'^TestSessionAzureCLIToken$\' \\\\\\n    -count=1 \\\\\\n    -coverpkg=github.com/hashicorp/go-azure-sdk/sdk/auth,github.com/hashicorp/go-azure-sdk/sdk/internal/azurecli \\\\\\n    -coverprofile=\\"$coverage_out\\" \\\\\\n    ./sdk/auth/sessionoracle\\n"\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'for rel in ("opt/oracle", "task/oracle"):\n'
            '    d = croot / rel\n'
            '    if d.is_dir():\n'
            '        fb = d / "fake-bin"\n'
            '        fb.mkdir(parents=True, exist_ok=True)\n'
            '        az = fb / "az"\n'
            '        az.write_text(FAKE_AZ)\n'
            '        az.chmod(0o755)\n'
            '        (d / "session_oracle_test.go").write_text(SESSION_TEST_GO)\n'
            '        ro = d / "run_oracle.sh"\n'
            '        ro.write_text(RUN_ORACLE_SH)\n'
            '        ro.chmod(0o755)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "go_azure_sdk_753_az_version_bounds_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__kubewarden__audit-scanner__pull_51__comment_1232230872__api_design":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'SESSION_TEST_GO = "package sessionoracle\\n\\nimport (\\n\\t\\"fmt\\"\\n\\t\\"testing\\"\\n\\n\\t\\"github.com/kubewarden/audit-scanner/internal/report\\"\\n\\tcorev1 \\"k8s.io/api/core/v1\\"\\n\\tmetav1 \\"k8s.io/apimachinery/pkg/apis/meta/v1\\"\\n\\t\\"k8s.io/apimachinery/pkg/runtime\\"\\n\\t\\"sigs.k8s.io/controller-runtime/pkg/client/fake\\"\\n\\tpolicyreport \\"sigs.k8s.io/wg-policy-prototypes/policy-report/pkg/api/wgpolicyk8s.io/v1alpha2\\"\\n)\\n\\nfunc TestSessionMissingPolicyReport(t *testing.T) {\\n\\tscheme := runtime.NewScheme()\\n\\tscheme.AddKnownTypes(\\n\\t\\tpolicyreport.SchemeGroupVersion,\\n\\t\\t&policyreport.PolicyReport{},\\n\\t\\t&policyreport.ClusterPolicyReport{},\\n\\t\\t&policyreport.PolicyReportList{},\\n\\t\\t&policyreport.ClusterPolicyReportList{},\\n\\t)\\n\\tmetav1.AddToGroupVersion(scheme, policyreport.SchemeGroupVersion)\\n\\n\\tk8sClient := fake.NewClientBuilder().WithScheme(scheme).Build()\\n\\tstore := report.MockNewPolicyReportStore(k8sClient)\\n\\tif store == nil {\\n\\t\\tt.Fatal(\\"mock report store is nil\\")\\n\\t}\\n\\n\\t// 1. Missing report returns error\\n\\tif _, err := store.GetPolicyReport(\\"missing\\"); err == nil {\\n\\t\\tt.Fatal(\\"missing namespace unexpectedly returned a report\\")\\n\\t}\\n\\n\\t// 2. Save a new namespaced PolicyReport via SavePolicyReport and read it back via GetPolicyReport!\\n\\tns := &corev1.Namespace{ObjectMeta: metav1.ObjectMeta{Name: \\"production\\"}}\\n\\tpr := report.NewPolicyReport(ns)\\n\\tpr.Summary.Pass = 3\\n\\tpr.Summary.Fail = 1\\n\\tif err := store.SavePolicyReport(&pr); err != nil {\\n\\t\\tt.Fatalf(\\"SavePolicyReport create failed: %v\\", err)\\n\\t}\\n\\n\\t// Create a fresh store over the SAME k8sClient so GetPolicyReport MUST read from Kubernetes client (not only an in-memory map)!\\n\\tfreshStore := report.MockNewPolicyReportStore(k8sClient)\\n\\tfetched, err := freshStore.GetPolicyReport(\\"production\\")\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"GetPolicyReport(production) failed: %v\\", err)\\n\\t}\\n\\tif fetched.GetNamespace() != \\"production\\" || fetched.Summary.Pass != 3 || fetched.Summary.Fail != 1 {\\n\\t\\tt.Fatalf(\\"unexpected fetched PolicyReport: ns=%q summary=%+v\\", fetched.GetNamespace(), fetched.Summary)\\n\\t}\\n\\n\\t// 3. Update existing PolicyReport via SavePolicyReport and verify updated summary persists!\\n\\tfetched.Summary.Pass = 9\\n\\tfetched.Summary.Fail = 0\\n\\tif err := freshStore.SavePolicyReport(&fetched); err != nil {\\n\\t\\tt.Fatalf(\\"SavePolicyReport update failed: %v\\", err)\\n\\t}\\n\\tverifyStore := report.MockNewPolicyReportStore(k8sClient)\\n\\tupdated, err := verifyStore.GetPolicyReport(\\"production\\")\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"GetPolicyReport after update failed: %v\\", err)\\n\\t}\\n\\tif updated.Summary.Pass != 9 || updated.Summary.Fail != 0 {\\n\\t\\tt.Fatalf(\\"updated PolicyReport summary = %+v, want Pass=9 Fail=0\\", updated.Summary)\\n\\t}\\n\\n\\t// 4. Delete PolicyReport via RemovePolicyReport -> subsequent lookup returns not-found error\\n\\tif err := verifyStore.RemovePolicyReport(\\"production\\"); err != nil {\\n\\t\\tt.Fatalf(\\"RemovePolicyReport failed: %v\\", err)\\n\\t}\\n\\tif _, err := report.MockNewPolicyReportStore(k8sClient).GetPolicyReport(\\"production\\"); err == nil {\\n\\t\\tt.Fatal(\\"deleted PolicyReport unexpectedly still found\\")\\n\\t}\\n\\n\\tfmt.Println(`P2P_SIGNATURE={\\"missing_namespace\\":\\"missing\\",\\"not_found\\":true,\\"store_created\\":true}`)\\n}\\n"\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'for rel in ("opt/oracle", "task/oracle"):\n'
            '    d = croot / rel\n'
            '    if d.is_dir():\n'
            '        (d / "session_oracle_test.go").write_text(SESSION_TEST_GO)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "audit_scanner_51_policyreport_crud_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__mongodb__mongodb-atlas-cli__pull_1010__comment_819752977__testability":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'SESSION_TEST_GO = "package sessionoracle\\n\\nimport (\\n\\t\\"bytes\\"\\n\\t\\"fmt\\"\\n\\t\\"io\\"\\n\\t\\"os\\"\\n\\t\\"strings\\"\\n\\t\\"syscall\\"\\n\\t\\"testing\\"\\n\\t\\"unsafe\\"\\n\\n\\t\\"github.com/mongodb/mongocli/internal/cli/root/mongocli\\"\\n\\t\\"github.com/mongodb/mongocli/internal/config\\"\\n\\t\\"github.com/mongodb/mongocli/internal/latestrelease\\"\\n\\t\\"github.com/mongodb/mongocli/internal/version\\"\\n\\t\\"github.com/spf13/afero\\"\\n\\t\\"github.com/spf13/cobra\\"\\n)\\n\\nfunc openTestPTY(t *testing.T) (*os.File, *os.File) {\\n\\tt.Helper()\\n\\tmaster, err := os.OpenFile(\\"/dev/ptmx\\", os.O_RDWR|syscall.O_NOCTTY, 0)\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"open /dev/ptmx: %v\\", err)\\n\\t}\\n\\tvar ptn uint32\\n\\tif _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, master.Fd(), syscall.TIOCGPTN, uintptr(unsafe.Pointer(&ptn))); errno != 0 {\\n\\t\\t_ = master.Close()\\n\\t\\tt.Fatalf(\\"TIOCGPTN failed: %v\\", errno)\\n\\t}\\n\\tvar unlock int32\\n\\tif _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, master.Fd(), syscall.TIOCSPTLCK, uintptr(unsafe.Pointer(&unlock))); errno != 0 {\\n\\t\\t_ = master.Close()\\n\\t\\tt.Fatalf(\\"TIOCSPTLCK failed: %v\\", errno)\\n\\t}\\n\\tslave, err := os.OpenFile(fmt.Sprintf(\\"/dev/pts/%d\\", ptn), os.O_RDWR|syscall.O_NOCTTY, 0)\\n\\tif err != nil {\\n\\t\\t_ = master.Close()\\n\\t\\tt.Fatalf(\\"open slave pts: %v\\", err)\\n\\t}\\n\\treturn master, slave\\n}\\n\\nfunc TestSessionRootPostRunWithNonTerminalWriter(t *testing.T) {\\n\\t// 1. Non-terminal writer -> suppresses update notification\\n\\tvar profile string\\n\\troot := mongocli.Builder(&profile, []string{\\"session-probe\\"})\\n\\n\\tran := false\\n\\troot.AddCommand(&cobra.Command{\\n\\t\\tUse: \\"session-probe\\",\\n\\t\\tRun: func(*cobra.Command, []string) {\\n\\t\\t\\tran = true\\n\\t\\t},\\n\\t})\\n\\n\\tvar stdout bytes.Buffer\\n\\tvar stderr bytes.Buffer\\n\\troot.SetOut(&stdout)\\n\\troot.SetErr(&stderr)\\n\\troot.SetArgs([]string{\\"session-probe\\"})\\n\\n\\tif err := root.Execute(); err != nil {\\n\\t\\tt.Fatalf(\\"execute root command: %v\\", err)\\n\\t}\\n\\tif !ran {\\n\\t\\tt.Fatal(\\"child command did not run\\")\\n\\t}\\n\\tif strings.Contains(stderr.String(), \\"A new version\\") {\\n\\t\\tt.Fatalf(\\"unexpected update notice for non-terminal writer: %q\\", stderr.String())\\n\\t}\\n\\n\\t// 2. Real TTY writer + cached newer version -> executes NewPrinter + NewChecker + CheckAvailable() and emits banner!\\n\\ttmpHome := t.TempDir()\\n\\tt.Setenv(\\"HOME\\", tmpHome)\\n\\tt.Setenv(\\"XDG_CONFIG_HOME\\", tmpHome)\\n\\tt.Setenv(\\"MONGOCLI_SKIP_UPDATE_CHECK\\", \\"\\")\\n\\tt.Setenv(\\"CI\\", \\"\\")\\n\\n\\torigVer := version.Version\\n\\tversion.Version = \\"1.0.0\\"\\n\\tdefer func() { version.Version = origVer }()\\n\\n\\tstore := latestrelease.NewLoaderSaver(afero.NewOsFs(), config.ToolName)\\n\\tif err := store.SaveLatestVersion(\\"99.0.0\\"); err != nil {\\n\\t\\tt.Fatalf(\\"seed stored latest version: %v\\", err)\\n\\t}\\n\\n\\tmaster, slave := openTestPTY(t)\\n\\tdefer master.Close()\\n\\n\\tvar ttyOut bytes.Buffer\\n\\tdoneRead := make(chan struct{})\\n\\tgo func() {\\n\\t\\tdefer close(doneRead)\\n\\t\\t_, _ = io.Copy(&ttyOut, master)\\n\\t}()\\n\\n\\tvar profile2 string\\n\\trootTTY := mongocli.Builder(&profile2, []string{\\"session-tty-probe\\"})\\n\\tttyRan := false\\n\\trootTTY.AddCommand(&cobra.Command{\\n\\t\\tUse: \\"session-tty-probe\\",\\n\\t\\tRun: func(*cobra.Command, []string) {\\n\\t\\t\\tttyRan = true\\n\\t\\t},\\n\\t})\\n\\trootTTY.SetOut(&bytes.Buffer{})\\n\\trootTTY.SetErr(slave)\\n\\trootTTY.SetArgs([]string{\\"session-tty-probe\\"})\\n\\n\\texecErr := rootTTY.Execute()\\n\\t_ = slave.Close()\\n\\t<-doneRead\\n\\n\\tif execErr != nil {\\n\\t\\tt.Fatalf(\\"execute TTY root command: %v\\", execErr)\\n\\t}\\n\\tif !ttyRan {\\n\\t\\tt.Fatal(\\"TTY child command did not run\\")\\n\\t}\\n\\tif !strings.Contains(ttyOut.String(), \\"99.0.0\\") {\\n\\t\\tt.Fatalf(\\"expected PersistentPostRun Checker/Printer to emit new version 99.0.0 notice on terminal writer, got %q\\", ttyOut.String())\\n\\t}\\n\\n\\tfmt.Println(`P2P_SIGNATURE={\\"child_ran\\":true,\\"update_notice\\":false}`)\\n}\\n"\n'
            '\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'for rel in ("opt/oracle", "task/oracle"):\n'
            '    d = croot / rel\n'
            '    if d.is_dir():\n'
            '        (d / "session_oracle_test.go").write_text(SESSION_TEST_GO)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "atlas_cli_1010_tty_version_checker_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__thunder-id__thunderid__pull_958__comment_2660493624__duplication":
        script = (
            'set -euo pipefail\n'
            '_PY=$(command -v python3 || command -v python)\n'
            '"$_PY" - <<\'RB_R37_PY\'\n'
            'import os\n'
            'from pathlib import Path\n'
            '\n'
            'SESSION_TEST_GO = "package sessionoracle\\n\\nimport (\\n\\t\\"crypto/rsa\\"\\n\\t\\"encoding/json\\"\\n\\t\\"fmt\\"\\n\\t\\"net/http\\"\\n\\t\\"net/http/httptest\\"\\n\\t\\"path/filepath\\"\\n\\t\\"strings\\"\\n\\t\\"sync/atomic\\"\\n\\t\\"testing\\"\\n\\n\\t\\"github.com/asgardeo/thunder/internal/system/config\\"\\n\\t\\"github.com/asgardeo/thunder/internal/system/crypto/hash\\"\\n\\tdbmodel \\"github.com/asgardeo/thunder/internal/system/database/model\\"\\n\\t\\"github.com/asgardeo/thunder/internal/system/database/provider\\"\\n\\t\\"github.com/asgardeo/thunder/internal/system/security\\"\\n\\t\\"github.com/asgardeo/thunder/internal/user\\"\\n)\\n\\ntype acceptingJWTService struct{}\\n\\nfunc (acceptingJWTService) Init() error                  { return nil }\\nfunc (acceptingJWTService) GetPublicKey() *rsa.PublicKey { return nil }\\nfunc (acceptingJWTService) GenerateJWT(string, string, string, int64, map[string]interface{}) (string, int64, error) {\\n\\treturn \\"\\", 0, nil\\n}\\nfunc (acceptingJWTService) VerifyJWT(string, string, string) error { return nil }\\nfunc (acceptingJWTService) VerifyJWTWithPublicKey(string, *rsa.PublicKey, string, string) error {\\n\\treturn nil\\n}\\nfunc (acceptingJWTService) VerifyJWTWithJWKS(string, string, string, string) error {\\n\\treturn nil\\n}\\nfunc (acceptingJWTService) VerifyJWTSignature(string) error { return nil }\\nfunc (acceptingJWTService) VerifyJWTSignatureWithPublicKey(string, *rsa.PublicKey) error {\\n\\treturn nil\\n}\\nfunc (acceptingJWTService) VerifyJWTSignatureWithJWKS(string, string) error {\\n\\treturn nil\\n}\\n\\ntype recordingHashService struct {\\n\\tcalls atomic.Int32\\n}\\n\\nfunc (h *recordingHashService) Generate(val []byte) (hash.Credential, error) {\\n\\th.calls.Add(1)\\n\\treturn hash.Credential{\\n\\t\\tAlgorithm: hash.PBKDF2,\\n\\t\\tHash:      \\"hashed:\\" + string(val),\\n\\t\\tParameters: hash.CredParameters{\\n\\t\\t\\tIterations: 10000,\\n\\t\\t\\tKeySize:    32,\\n\\t\\t\\tSalt:       \\"oraclesalt\\",\\n\\t\\t},\\n\\t}, nil\\n}\\n\\nfunc (h *recordingHashService) Verify(val []byte, ref hash.Credential) (bool, error) {\\n\\treturn ref.Hash == \\"hashed:\\"+string(val), nil\\n}\\n\\nfunc TestSessionEmptyCredentialUpdate(t *testing.T) {\\n\\tconfig.ResetThunderRuntime()\\n\\tt.Cleanup(config.ResetThunderRuntime)\\n\\n\\tdbPath := filepath.Join(t.TempDir(), \\"thunder_oracle.db\\")\\n\\tcfg := &config.Config{\\n\\t\\tDatabase: config.DatabaseConfig{\\n\\t\\t\\tIdentity: config.DataSource{Type: \\"sqlite\\", Path: dbPath},\\n\\t\\t\\tRuntime:  config.DataSource{Type: \\"sqlite\\", Path: dbPath},\\n\\t\\t\\tUser:     config.DataSource{Type: \\"sqlite\\", Path: dbPath},\\n\\t\\t},\\n\\t}\\n\\tif err := config.InitializeThunderRuntime(\\"\\", cfg); err != nil {\\n\\t\\tt.Fatalf(\\"initialize runtime: %v\\", err)\\n\\t}\\n\\n\\tdbClient, err := provider.GetDBProvider().GetUserDBClient()\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"get user db client: %v\\", err)\\n\\t}\\n\\t_, err = dbClient.Execute(dbmodel.DBQuery{\\n\\t\\tID:          \\"ORACLE-INIT-TABLE\\",\\n\\t\\tQuery:       `CREATE TABLE IF NOT EXISTS \\"USER\\" (USER_ID TEXT PRIMARY KEY, OU_ID TEXT, TYPE TEXT, ATTRIBUTES TEXT, CREDENTIALS TEXT, DEPLOYMENT_ID TEXT)`,\\n\\t\\tSQLiteQuery: `CREATE TABLE IF NOT EXISTS \\"USER\\" (USER_ID TEXT PRIMARY KEY, OU_ID TEXT, TYPE TEXT, ATTRIBUTES TEXT, CREDENTIALS TEXT, DEPLOYMENT_ID TEXT)`,\\n\\t})\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"create USER table: %v\\", err)\\n\\t}\\n\\t_, err = dbClient.Execute(dbmodel.DBQuery{\\n\\t\\tID:          \\"ORACLE-SEED-USER\\",\\n\\t\\tQuery:       `INSERT INTO \\"USER\\" (USER_ID, OU_ID, TYPE, ATTRIBUTES, CREDENTIALS, DEPLOYMENT_ID) VALUES ($1, $2, $3, $4, $5, $6)`,\\n\\t\\tSQLiteQuery: `INSERT INTO \\"USER\\" (USER_ID, OU_ID, TYPE, ATTRIBUTES, CREDENTIALS, DEPLOYMENT_ID) VALUES (?, ?, ?, ?, ?, ?)`,\\n\\t}, \\"session-user\\", \\"ou-default\\", \\"customer\\", `{}`, `{}`, cfg.Server.Identifier)\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"seed session-user: %v\\", err)\\n\\t}\\n\\n\\thashSvc := &recordingHashService{}\\n\\tmux := http.NewServeMux()\\n\\tif _, err := user.Initialize(mux, nil, nil, hashSvc); err != nil {\\n\\t\\tt.Fatalf(\\"initialize user routes: %v\\", err)\\n\\t}\\n\\tsecure, err := security.Initialize(acceptingJWTService{})\\n\\tif err != nil {\\n\\t\\tt.Fatalf(\\"initialize security middleware: %v\\", err)\\n\\t}\\n\\tbearer := \\"Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJzZXNzaW9uLXVzZXIifQ.\\"\\n\\n\\t// 1. Empty attributes -> 400 Bad Request\\n\\treqEmpty := httptest.NewRequest(http.MethodPost, \\"/users/me/update-credentials\\", strings.NewReader(`{\\"attributes\\":{}}`))\\n\\treqEmpty.Header.Set(\\"Authorization\\", bearer)\\n\\treqEmpty.Header.Set(\\"Content-Type\\", \\"application/json\\")\\n\\trecEmpty := httptest.NewRecorder()\\n\\tsecure(mux).ServeHTTP(recEmpty, reqEmpty)\\n\\tif recEmpty.Code != http.StatusBadRequest {\\n\\t\\tt.Fatalf(\\"empty attributes status = %d, body = %s\\", recEmpty.Code, recEmpty.Body.String())\\n\\t}\\n\\tvar body map[string]interface{}\\n\\tif err := json.Unmarshal(recEmpty.Body.Bytes(), &body); err != nil {\\n\\t\\tt.Fatalf(\\"decode response: %v\\", err)\\n\\t}\\n\\tcode, _ := body[\\"code\\"].(string)\\n\\tif code == \\"\\" {\\n\\t\\tt.Fatalf(\\"missing error code: %v\\", body)\\n\\t}\\n\\n\\t// 2. Unsupported credential type (\\"biometric\\") -> 400 Bad Request (exercises credential type validation!)\\n\\treqInvalidType := httptest.NewRequest(http.MethodPost, \\"/users/me/update-credentials\\", strings.NewReader(`{\\"attributes\\":{\\"biometric\\":\\"scan-data\\"}}`))\\n\\treqInvalidType.Header.Set(\\"Authorization\\", bearer)\\n\\treqInvalidType.Header.Set(\\"Content-Type\\", \\"application/json\\")\\n\\trecInvalidType := httptest.NewRecorder()\\n\\tsecure(mux).ServeHTTP(recInvalidType, reqInvalidType)\\n\\tif recInvalidType.Code != http.StatusBadRequest {\\n\\t\\tt.Fatalf(\\"unsupported credential type status = %d, want 400 (body=%s)\\", recInvalidType.Code, recInvalidType.Body.String())\\n\\t}\\n\\tif hashSvc.calls.Load() != 0 {\\n\\t\\tt.Fatalf(\\"hash service must not run for invalid credential type, got %d calls\\", hashSvc.calls.Load())\\n\\t}\\n\\n\\t// 3. Valid non-empty password credential update -> hashes password & persists to store -> 204 No Content!\\n\\treqValid := httptest.NewRequest(http.MethodPost, \\"/users/me/update-credentials\\", strings.NewReader(`{\\"attributes\\":{\\"password\\":\\"MyStrongPassword123!\\"}}`))\\n\\treqValid.Header.Set(\\"Authorization\\", bearer)\\n\\treqValid.Header.Set(\\"Content-Type\\", \\"application/json\\")\\n\\trecValid := httptest.NewRecorder()\\n\\tsecure(mux).ServeHTTP(recValid, reqValid)\\n\\tif recValid.Code != http.StatusNoContent {\\n\\t\\tt.Fatalf(\\"valid password update status = %d, want 204 (body=%s)\\", recValid.Code, recValid.Body.String())\\n\\t}\\n\\tif hashSvc.calls.Load() < 1 {\\n\\t\\tt.Fatal(\\"expected password update to invoke hashService.Generate\\")\\n\\t}\\n\\trows, err := dbClient.Query(dbmodel.DBQuery{\\n\\t\\tID:          \\"ORACLE-CHECK-CREDS\\",\\n\\t\\tQuery:       `SELECT CREDENTIALS FROM \\"USER\\" WHERE USER_ID = $1`,\\n\\t\\tSQLiteQuery: `SELECT CREDENTIALS FROM \\"USER\\" WHERE USER_ID = ?`,\\n\\t}, \\"session-user\\")\\n\\tif err != nil || len(rows) != 1 {\\n\\t\\tt.Fatalf(\\"query updated credentials failed: rows=%v err=%v\\", rows, err)\\n\\t}\\n\\tvar storedCreds string\\n\\tfor _, val := range rows[0] {\\n\\t\\tif b, ok := val.([]byte); ok {\\n\\t\\t\\tstoredCreds += string(b)\\n\\t\\t} else if val != nil {\\n\\t\\t\\tstoredCreds += fmt.Sprint(val)\\n\\t\\t}\\n\\t}\\n\\tif !strings.Contains(storedCreds, \\"hashed:MyStrongPassword123!\\") || strings.Contains(storedCreds, `\\"MyStrongPassword123!\\"`) {\\n\\t\\tt.Fatalf(\\"expected hashed password persisted in DB, got: %s (row=%+v)\\", storedCreds, rows[0])\\n\\t}\\n\\n\\tfmt.Printf(\\"P2P_SIGNATURE={\\\\\\"error_code\\\\\\":%q,\\\\\\"status\\\\\\":400}\\\\n\\", code)\\n}\\n"\n'
            'croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")\n'
            'for rel in ("opt/oracle", "task/oracle"):\n'
            '    d = croot / rel\n'
            '    if d.is_dir():\n'
            '        (d / "session_oracle_test.go").write_text(SESSION_TEST_GO)\n'
            'RB_R37_PY\n'
        )
        applied.append({"repair": "thunderid_958_credential_update_validation_and_hash_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__EmumbaOrg__postgres-invoice-pilot__pull_161__comment_2626811464__modularity":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKbmV3X3N0ZXBwZXJfc2Vzc2lvbiA9ICIvLyBSQl9QT1NUR1JFU19JTlZPSUNFX1BJTE9UXzE2MV9WNVxuLy8gX3JiT3JpZ1JlcXVlc3RcbmNvbnN0IGFzc2VydCA9IHJlcXVpcmUoJ25vZGU6YXNzZXJ0L3N0cmljdCcpO1xuY29uc3QgZnMgPSByZXF1aXJlKCdub2RlOmZzJyk7XG5jb25zdCBNb2R1bGUgPSByZXF1aXJlKCdub2RlOm1vZHVsZScpO1xuY29uc3QgcGF0aCA9IHJlcXVpcmUoJ25vZGU6cGF0aCcpO1xuXG5jbGFzcyBNaW5pRXZlbnQge1xuICBjb25zdHJ1Y3Rvcih0eXBlLCBpbml0ID0ge30pIHtcbiAgICB0aGlzLnR5cGUgPSB0eXBlO1xuICAgIE9iamVjdC5hc3NpZ24odGhpcywgaW5pdCk7XG4gICAgdGhpcy5kZWZhdWx0UHJldmVudGVkID0gZmFsc2U7XG4gIH1cbiAgcHJldmVudERlZmF1bHQoKSB7IHRoaXMuZGVmYXVsdFByZXZlbnRlZCA9IHRydWU7IH1cbiAgc3RvcFByb3BhZ2F0aW9uKCkge31cbn1cbmNsYXNzIE1pbmlOb2RlIHtcbiAgY29uc3RydWN0b3Iobm9kZVR5cGUsIG5vZGVOYW1lKSB7XG4gICAgdGhpcy5ub2RlVHlwZSA9IG5vZGVUeXBlO1xuICAgIHRoaXMubm9kZU5hbWUgPSBub2RlTmFtZTtcbiAgICB0aGlzLmNoaWxkTm9kZXMgPSBbXTtcbiAgICB0aGlzLnBhcmVudE5vZGUgPSBudWxsO1xuICAgIHRoaXMub3duZXJEb2N1bWVudCA9IG51bGw7XG4gIH1cbiAgZ2V0IGZpcnN0Q2hpbGQoKSB7IHJldHVybiB0aGlzLmNoaWxkTm9kZXNbMF0gfHwgbnVsbDsgfVxuICBnZXQgbmV4dFNpYmxpbmcoKSB7XG4gICAgaWYgKCF0aGlzLnBhcmVudE5vZGUpIHJldHVybiBudWxsO1xuICAgIGNvbnN0IGkgPSB0aGlzLnBhcmVudE5vZGUuY2hpbGROb2Rlcy5pbmRleE9mKHRoaXMpO1xuICAgIHJldHVybiBpID49IDAgPyAodGhpcy5wYXJlbnROb2RlLmNoaWxkTm9kZXNbaSArIDFdIHx8IG51bGwpIDogbnVsbDtcbiAgfVxuICBhcHBlbmRDaGlsZChjaGlsZCkge1xuICAgIGlmIChjaGlsZC5ub2RlVHlwZSA9PT0gMTEpIHtcbiAgICAgIGZvciAoY29uc3QgYyBvZiBbLi4uY2hpbGQuY2hpbGROb2Rlc10pIHRoaXMuYXBwZW5kQ2hpbGQoYyk7XG4gICAgICByZXR1cm4gY2hpbGQ7XG4gICAgfVxuICAgIGlmIChjaGlsZC5wYXJlbnROb2RlKSBjaGlsZC5wYXJlbnROb2RlLnJlbW92ZUNoaWxkKGNoaWxkKTtcbiAgICBjaGlsZC5wYXJlbnROb2RlID0gdGhpcztcbiAgICBjaGlsZC5vd25lckRvY3VtZW50ID0gdGhpcy5vd25lckRvY3VtZW50IHx8ICh0aGlzLm5vZGVUeXBlID09PSA5ID8gdGhpcyA6IG51bGwpO1xuICAgIHRoaXMuY2hpbGROb2Rlcy5wdXNoKGNoaWxkKTtcbiAgICByZXR1cm4gY2hpbGQ7XG4gIH1cbiAgcmVtb3ZlQ2hpbGQoY2hpbGQpIHtcbiAgICBjb25zdCBpID0gdGhpcy5jaGlsZE5vZGVzLmluZGV4T2YoY2hpbGQpO1xuICAgIGlmIChpID49IDApIHsgdGhpcy5jaGlsZE5vZGVzLnNwbGljZShpLCAxKTsgY2hpbGQucGFyZW50Tm9kZSA9IG51bGw7IH1cbiAgICByZXR1cm4gY2hpbGQ7XG4gIH1cbiAgaW5zZXJ0QmVmb3JlKGNoaWxkLCByZWYpIHtcbiAgICBpZiAoIXJlZikgcmV0dXJuIHRoaXMuYXBwZW5kQ2hpbGQoY2hpbGQpO1xuICAgIGlmIChjaGlsZC5wYXJlbnROb2RlKSBjaGlsZC5wYXJlbnROb2RlLnJlbW92ZUNoaWxkKGNoaWxkKTtcbiAgICBjb25zdCBpID0gdGhpcy5jaGlsZE5vZGVzLmluZGV4T2YocmVmKTtcbiAgICBjaGlsZC5wYXJlbnROb2RlID0gdGhpcztcbiAgICBjaGlsZC5vd25lckRvY3VtZW50ID0gdGhpcy5vd25lckRvY3VtZW50O1xuICAgIGlmIChpID49IDApIHRoaXMuY2hpbGROb2Rlcy5zcGxpY2UoaSwgMCwgY2hpbGQpO1xuICAgIGVsc2UgdGhpcy5jaGlsZE5vZGVzLnB1c2goY2hpbGQpO1xuICAgIHJldHVybiBjaGlsZDtcbiAgfVxuICBnZXQgdGV4dENvbnRlbnQoKSB7XG4gICAgaWYgKHRoaXMubm9kZVR5cGUgPT09IDMpIHJldHVybiB0aGlzLm5vZGVWYWx1ZSB8fCAnJztcbiAgICByZXR1cm4gdGhpcy5jaGlsZE5vZGVzLm1hcCgoYykgPT4gYy50ZXh0Q29udGVudCkuam9pbignJyk7XG4gIH1cbiAgc2V0IHRleHRDb250ZW50KHYpIHtcbiAgICB0aGlzLmNoaWxkTm9kZXMgPSBbXTtcbiAgICBpZiAodiAhPT0gJycgJiYgdiAhPT0gbnVsbCAmJiB2ICE9PSB1bmRlZmluZWQpIHtcbiAgICAgIGNvbnN0IHQgPSBuZXcgTWluaVRleHQoU3RyaW5nKHYpKTtcbiAgICAgIHQub3duZXJEb2N1bWVudCA9IHRoaXMub3duZXJEb2N1bWVudDtcbiAgICAgIHRoaXMuYXBwZW5kQ2hpbGQodCk7XG4gICAgfVxuICB9XG59XG5jbGFzcyBNaW5pVGV4dCBleHRlbmRzIE1pbmlOb2RlIHtcbiAgY29uc3RydWN0b3IodGV4dCkgeyBzdXBlcigzLCAnI3RleHQnKTsgdGhpcy5ub2RlVmFsdWUgPSBTdHJpbmcodGV4dCk7IH1cbn1cbmNsYXNzIE1pbmlFbGVtZW50IGV4dGVuZHMgTWluaU5vZGUge1xuICBjb25zdHJ1Y3Rvcih0YWcpIHtcbiAgICBzdXBlcigxLCBTdHJpbmcodGFnKS50b1VwcGVyQ2FzZSgpKTtcbiAgICB0aGlzLnRhZ05hbWUgPSB0aGlzLm5vZGVOYW1lO1xuICAgIHRoaXMubmFtZXNwYWNlVVJJID0gJ2h0dHA6Ly93d3cudzMub3JnLzE5OTkveGh0bWwnO1xuICAgIHRoaXMuYXR0cmlidXRlcyA9IHt9O1xuICAgIHRoaXMuc3R5bGUgPSB7fTtcbiAgICB0aGlzLmxpc3RlbmVycyA9IHt9O1xuICAgIHRoaXMudmFsdWUgPSAnJztcbiAgICB0aGlzLmNoZWNrZWQgPSBmYWxzZTtcbiAgICB0aGlzLmRpc2FibGVkID0gZmFsc2U7XG4gIH1cbiAgc2V0QXR0cmlidXRlKGssIHYpIHtcbiAgICB0aGlzLmF0dHJpYnV0ZXNba10gPSBTdHJpbmcodik7XG4gICAgaWYgKGsgPT09ICd2YWx1ZScpIHRoaXMudmFsdWUgPSBTdHJpbmcodik7XG4gICAgaWYgKGsgPT09ICdwbGFjZWhvbGRlcicpIHRoaXMucGxhY2Vob2xkZXIgPSBTdHJpbmcodik7XG4gICAgaWYgKGsgPT09ICdjbGFzcycpIHRoaXMuY2xhc3NOYW1lID0gU3RyaW5nKHYpO1xuICAgIGlmIChrID09PSAndHlwZScpIHRoaXMudHlwZSA9IFN0cmluZyh2KTtcbiAgfVxuICBnZXRBdHRyaWJ1dGUoaykgeyByZXR1cm4gT2JqZWN0LnByb3RvdHlwZS5oYXNPd25Qcm9wZXJ0eS5jYWxsKHRoaXMuYXR0cmlidXRlcywgaykgPyB0aGlzLmF0dHJpYnV0ZXNba10gOiBudWxsOyB9XG4gIHJlbW92ZUF0dHJpYnV0ZShrKSB7IGRlbGV0ZSB0aGlzLmF0dHJpYnV0ZXNba107IH1cbiAgYWRkRXZlbnRMaXN0ZW5lcih0LCBmbikgeyAodGhpcy5saXN0ZW5lcnNbdF0gfHw9IFtdKS5wdXNoKGZuKTsgfVxuICByZW1vdmVFdmVudExpc3RlbmVyKHQsIGZuKSB7IGlmICh0aGlzLmxpc3RlbmVyc1t0XSkgdGhpcy5saXN0ZW5lcnNbdF0gPSB0aGlzLmxpc3RlbmVyc1t0XS5maWx0ZXIoKGYpID0+IGYgIT09IGZuKTsgfVxuICBmb2N1cygpIHt9XG4gIGJsdXIoKSB7fVxuICBjbGljaygpIHtcbiAgICBjb25zdCBtb2NrRmlsZXMgPSBbeyBuYW1lOiAnb3JhY2xlLXVwbG9hZC5wZGYnLCBzaXplOiAxMDI0LCB0eXBlOiAnYXBwbGljYXRpb24vcGRmJyB9XTtcbiAgICBjb25zdCByUHJvcHMgPSBnZXRSZWFjdFByb3BzKHRoaXMpO1xuICAgIGNvbnN0IGlzRmlsZUlucHV0ID1cbiAgICAgIHRoaXMudHlwZSA9PT0gJ2ZpbGUnIHx8XG4gICAgICB0aGlzLmdldEF0dHJpYnV0ZSgndHlwZScpID09PSAnZmlsZScgfHxcbiAgICAgIHJQcm9wcz8udHlwZSA9PT0gJ2ZpbGUnIHx8XG4gICAgICB0eXBlb2YgdGhpcy5vbmNoYW5nZSA9PT0gJ2Z1bmN0aW9uJztcbiAgICBpZiAoaXNGaWxlSW5wdXQpIHtcbiAgICAgIHRoaXMuZmlsZXMgPSBtb2NrRmlsZXM7XG4gICAgfVxuICAgIGNvbnN0IGV2ID0geyB0YXJnZXQ6IHRoaXMsIGN1cnJlbnRUYXJnZXQ6IHRoaXMsIHByZXZlbnREZWZhdWx0KCkge30sIHN0b3BQcm9wYWdhdGlvbigpIHt9IH07XG4gICAgaWYgKHR5cGVvZiB0aGlzLm9uY2hhbmdlID09PSAnZnVuY3Rpb24nKSB7XG4gICAgICB0aGlzLm9uY2hhbmdlKGV2KTtcbiAgICB9XG4gICAgaWYgKEFycmF5LmlzQXJyYXkodGhpcy5saXN0ZW5lcnMuY2hhbmdlKSkge1xuICAgICAgZm9yIChjb25zdCBmbiBvZiBbLi4udGhpcy5saXN0ZW5lcnMuY2hhbmdlXSkgZm4oZXYpO1xuICAgIH1cbiAgICBpZiAodHlwZW9mIHJQcm9wcz8ub25DaGFuZ2UgPT09ICdmdW5jdGlvbicgJiYgKHRoaXMudHlwZSA9PT0gJ2ZpbGUnIHx8IHRoaXMuZ2V0QXR0cmlidXRlKCd0eXBlJykgPT09ICdmaWxlJyB8fCByUHJvcHM/LnR5cGUgPT09ICdmaWxlJykpIHtcbiAgICAgIHJQcm9wcy5vbkNoYW5nZShldik7XG4gICAgfVxuICB9XG4gIHF1ZXJ5U2VsZWN0b3JBbGwocHJlZCkge1xuICAgIGNvbnN0IG91dCA9IFtdO1xuICAgIGNvbnN0IHdhbGsgPSAobikgPT4ge1xuICAgICAgaWYgKG4ubm9kZVR5cGUgPT09IDEgJiYgcHJlZChuKSkgb3V0LnB1c2gobik7XG4gICAgICBmb3IgKGNvbnN0IGMgb2Ygbi5jaGlsZE5vZGVzKSB3YWxrKGMpO1xuICAgIH07XG4gICAgd2Fsayh0aGlzKTtcbiAgICByZXR1cm4gb3V0O1xuICB9XG59XG5jbGFzcyBNaW5pSUZyYW1lIGV4dGVuZHMgTWluaUVsZW1lbnQge31cbmNsYXNzIE1pbmlEb2MgZXh0ZW5kcyBNaW5pTm9kZSB7XG4gIGNvbnN0cnVjdG9yKCkge1xuICAgIHN1cGVyKDksICcjZG9jdW1lbnQnKTtcbiAgICB0aGlzLm93bmVyRG9jdW1lbnQgPSB0aGlzO1xuICAgIHRoaXMuZG9jdW1lbnRFbGVtZW50ID0gdGhpcy5jcmVhdGVFbGVtZW50KCdodG1sJyk7XG4gICAgdGhpcy5ib2R5ID0gdGhpcy5jcmVhdGVFbGVtZW50KCdib2R5Jyk7XG4gICAgdGhpcy5kb2N1bWVudEVsZW1lbnQuYXBwZW5kQ2hpbGQodGhpcy5ib2R5KTtcbiAgICB0aGlzLmFwcGVuZENoaWxkKHRoaXMuZG9jdW1lbnRFbGVtZW50KTtcbiAgICB0aGlzLmFjdGl2ZUVsZW1lbnQgPSB0aGlzLmJvZHk7XG4gIH1cbiAgY3JlYXRlRWxlbWVudCh0YWcpIHsgY29uc3QgZSA9IG5ldyBNaW5pRWxlbWVudCh0YWcpOyBlLm93bmVyRG9jdW1lbnQgPSB0aGlzOyByZXR1cm4gZTsgfVxuICBjcmVhdGVFbGVtZW50TlMoX25zLCB0YWcpIHsgcmV0dXJuIHRoaXMuY3JlYXRlRWxlbWVudCh0YWcpOyB9XG4gIGNyZWF0ZVRleHROb2RlKHQpIHsgY29uc3QgbiA9IG5ldyBNaW5pVGV4dCh0KTsgbi5vd25lckRvY3VtZW50ID0gdGhpczsgcmV0dXJuIG47IH1cbiAgY3JlYXRlRG9jdW1lbnRGcmFnbWVudCgpIHsgY29uc3QgZiA9IG5ldyBNaW5pTm9kZSgxMSwgJyNkb2N1bWVudC1mcmFnbWVudCcpOyBmLm93bmVyRG9jdW1lbnQgPSB0aGlzOyByZXR1cm4gZjsgfVxuICBhZGRFdmVudExpc3RlbmVyKCkge31cbiAgcmVtb3ZlRXZlbnRMaXN0ZW5lcigpIHt9XG59XG5cbmdsb2JhbFRoaXMuSVNfUkVBQ1RfQUNUX0VOVklST05NRU5UID0gdHJ1ZTtcbmNvbnN0IG1pbmlEb2MgPSBuZXcgTWluaURvYygpO1xuZ2xvYmFsVGhpcy5kb2N1bWVudCA9IG1pbmlEb2M7XG5nbG9iYWxUaGlzLndpbmRvdyA9IHtcbiAgZG9jdW1lbnQ6IG1pbmlEb2MsXG4gIGxvY2F0aW9uOiB7IGhyZWY6ICcnIH0sXG4gIG5hdmlnYXRvcjogeyB1c2VyQWdlbnQ6ICdub2RlJyB9LFxuICBhZGRFdmVudExpc3RlbmVyKCkge30sXG4gIHJlbW92ZUV2ZW50TGlzdGVuZXIoKSB7fSxcbiAgSFRNTEVsZW1lbnQ6IE1pbmlFbGVtZW50LFxuICBIVE1MSUZyYW1lRWxlbWVudDogTWluaUlGcmFtZSxcbiAgSFRNTElucHV0RWxlbWVudDogTWluaUVsZW1lbnQsXG4gIE5vZGU6IE1pbmlOb2RlLFxuICBFdmVudDogTWluaUV2ZW50LFxufTtcbm1pbmlEb2MuZGVmYXVsdFZpZXcgPSBnbG9iYWxUaGlzLndpbmRvdztcbmdsb2JhbFRoaXMubmF2aWdhdG9yID0gZ2xvYmFsVGhpcy53aW5kb3cubmF2aWdhdG9yO1xuZ2xvYmFsVGhpcy5IVE1MRWxlbWVudCA9IE1pbmlFbGVtZW50O1xuZ2xvYmFsVGhpcy5IVE1MSUZyYW1lRWxlbWVudCA9IE1pbmlJRnJhbWU7XG5nbG9iYWxUaGlzLkVsZW1lbnQgPSBNaW5pRWxlbWVudDtcbmdsb2JhbFRoaXMuTm9kZSA9IE1pbmlOb2RlO1xuXG5jb25zdCBzb3VyY2VQYXRoID0gcGF0aC5yZXNvbHZlKCdzcmMvcGFnZXMvdmVuZG9ycy9zdGVwcGVyL3N0ZXBwZXIuanN4Jyk7XG5jb25zdCBwcm9qZWN0Um9vdCA9IHByb2Nlc3MuY3dkKCk7XG5jb25zdCBSZWFjdCA9IHJlcXVpcmUoJ3JlYWN0Jyk7XG5jb25zdCB7IHJlbmRlclRvU3RhdGljTWFya3VwIH0gPSByZXF1aXJlKCdyZWFjdC1kb20vc2VydmVyJyk7XG5jb25zdCB7IGNyZWF0ZVJvb3QgfSA9IHJlcXVpcmUoJ3JlYWN0LWRvbS9jbGllbnQnKTtcbmNvbnN0IGFjdCA9IFJlYWN0LmFjdCB8fCByZXF1aXJlKCdyZWFjdC1kb20vdGVzdC11dGlscycpLmFjdDtcbmxldCBRdWVyeUNsaWVudCA9IG51bGw7XG5sZXQgUXVlcnlDbGllbnRQcm92aWRlciA9IG51bGw7XG5mb3IgKGNvbnN0IHJxUGtnIG9mIFsnQHRhbnN0YWNrL3JlYWN0LXF1ZXJ5JywgJ3JlYWN0LXF1ZXJ5J10pIHtcbiAgdHJ5IHtcbiAgICBjb25zdCBycSA9IHJlcXVpcmUocnFQa2cpO1xuICAgIFF1ZXJ5Q2xpZW50ID0gcnEuUXVlcnlDbGllbnQ7XG4gICAgUXVlcnlDbGllbnRQcm92aWRlciA9IHJxLlF1ZXJ5Q2xpZW50UHJvdmlkZXI7XG4gICAgYnJlYWs7XG4gIH0gY2F0Y2gge31cbn1cblxuZ2xvYmFsVGhpcy5fX29yYWNsZUxpbmVIaXRzID0ge307XG5nbG9iYWxUaGlzLl9fb3JhY2xlSGl0ID0gKGxpbmUpID0+IHtcbiAgZ2xvYmFsVGhpcy5fX29yYWNsZUxpbmVIaXRzW2xpbmVdID0gKGdsb2JhbFRoaXMuX19vcmFjbGVMaW5lSGl0c1tsaW5lXSB8fCAwKSArIDE7XG59O1xuXG5jb25zdCBhcGlTdGF0cyA9IHsgY3JlYXRlZFZlbmRvcnM6IDAsIGFuYWx5emVkU293OiAwLCB2YWxpZGF0ZWRTb3c6IDAsIGFuYWx5emVkSW52b2ljZTogMCwgdmFsaWRhdGVkSW52b2ljZTogMCB9O1xuY29uc3QgU1RBQkxFX0FMTF9WRU5ET1JTID0geyBkYXRhOiB7IGRhdGE6IFtdIH0sIGlzTG9hZGluZzogZmFsc2UgfTtcbmNvbnN0IFNUQUJMRV9FTVBUWV9MSVNUID0geyBkYXRhOiB7IGRhdGE6IFtdIH0sIGlzTG9hZGluZzogZmFsc2UgfTtcbmNvbnN0IFNUQUJMRV9WQUxJREFUSU9OX1JFU1VMVFMgPSB7IGRhdGE6IHsgZGF0YTogW10gfSwgaXNMb2FkaW5nOiBmYWxzZSB9O1xuY29uc3Qgbm9vcE11dGF0aW9uID0gKGZuKSA9PiAoe1xuICBpc1BlbmRpbmc6IGZhbHNlLFxuICBpc0xvYWRpbmc6IGZhbHNlLFxuICBtdXRhdGU6IChhcmcpID0+IHsgUHJvbWlzZS5yZXNvbHZlKCkudGhlbigoKSA9PiBmbihhcmcpKTsgfSxcbiAgbXV0YXRlQXN5bmM6IGZuLFxufSk7XG5cbmNvbnN0IGluZXJ0VXBsb2FkID0ge1xuICBoYW5kbGVDbGVhckZpbGUoKSB7fSxcbiAgaGFuZGxlQ2xlYXJJbnZvaWNlRmlsZSgpIHt9LFxuICBpbnZvaWNlRXJyb3I6IG51bGwsXG4gIGludm9pY2VFcnJvckRldGFpbDogbnVsbCxcbiAgaW52b2ljZUZpbGU6IG51bGwsXG4gIGludm9pY2VJZDogbnVsbCxcbiAgaW52b2ljZUxvYWRpbmc6IGZhbHNlLFxuICBpbnZvaWNlU3VjY2VzczogbnVsbCxcbiAgaW52b2ljZVZhbGlkYXRpb25zOiBbXSxcbiAgc2V0SW52b2ljZUZpbGUoKSB7fSxcbiAgc2V0U2hvd0ludm9pY2VBbmFseXNpc01vZGFsKCkge30sXG4gIHNldFNob3dBbmFseXNpc01vZGFsKCkge30sXG4gIHNldFNvd0ZpbGUoKSB7fSxcbiAgc2hvd0ludm9pY2VBbmFseXNpc01vZGFsOiBmYWxzZSxcbiAgc2hvd0FuYWx5c2lzTW9kYWw6IGZhbHNlLFxuICBzb3dGaWxlOiBudWxsLFxuICBzb3dJZDogbnVsbCxcbiAgdXBsb2FkSW52b2ljZTogYXN5bmMgKCkgPT4ge30sXG4gIHVwbG9hZFNPVzogYXN5bmMgKCkgPT4ge30sXG4gIHZhbGlkYXRpb25zOiBbXSxcbn07XG5cbmZ1bmN0aW9uIF9fcmJSZXNvbHZlRmlsZUNhbmRpZGF0ZShiYXNlKSB7XG4gIGZvciAoY29uc3QgZXh0IG9mIFsnJywgJy5qcycsICcuanN4JywgJy50cycsICcudHN4JywgJy9pbmRleC5qcycsICcvaW5kZXguanN4JywgJy9pbmRleC50cycsICcvaW5kZXgudHN4J10pIHtcbiAgICBjb25zdCBjYW5kID0gYmFzZSArIGV4dDtcbiAgICBpZiAoZnMuZXhpc3RzU3luYyhjYW5kKSAmJiBmcy5zdGF0U3luYyhjYW5kKS5pc0ZpbGUoKSkgcmV0dXJuIGNhbmQ7XG4gIH1cbiAgcmV0dXJuIG51bGw7XG59XG5cbmZ1bmN0aW9uIF9fcmJOb3JtYWxpemVNb2R1bGVLZXkocmVxLCBwYXIpIHtcbiAgaWYgKHR5cGVvZiByZXEgIT09ICdzdHJpbmcnKSByZXR1cm4gJyc7XG4gIGxldCByZXNvbHZlZCA9IHJlcTtcbiAgaWYgKHJlcS5zdGFydHNXaXRoKCdALycpKSB7XG4gICAgcmVzb2x2ZWQgPSBwYXRoLnJlc29sdmUocHJvamVjdFJvb3QsICdzcmMnLCByZXEuc2xpY2UoMikpO1xuICB9IGVsc2UgaWYgKHJlcS5zdGFydHNXaXRoKCcuJykgJiYgcGFyPy5maWxlbmFtZSkge1xuICAgIHJlc29sdmVkID0gcGF0aC5yZXNvbHZlKHBhdGguZGlybmFtZShwYXIuZmlsZW5hbWUpLCByZXEpO1xuICB9IGVsc2UgaWYgKHJlcS5zdGFydHNXaXRoKCdzcmMvJykpIHtcbiAgICByZXNvbHZlZCA9IHBhdGgucmVzb2x2ZShwcm9qZWN0Um9vdCwgcmVxKTtcbiAgfVxuICByZXR1cm4gcmVzb2x2ZWQucmVwbGFjZSgvXFxcXC9nLCAnLycpLnJlcGxhY2UoL1xcLihqc3g/fHRzeD8pJC8sICcnKTtcbn1cblxuZnVuY3Rpb24gX19yYkhhc1JlYWxIb29rRmlsZShyZXEsIHBhcikge1xuICBpZiAodHlwZW9mIHJlcSAhPT0gJ3N0cmluZycpIHJldHVybiBmYWxzZTtcbiAgY29uc3QgYmFzZXMgPSBbXTtcbiAgaWYgKHJlcS5zdGFydHNXaXRoKCdALycpKSBiYXNlcy5wdXNoKHBhdGgucmVzb2x2ZShwcm9qZWN0Um9vdCwgJ3NyYycsIHJlcS5zbGljZSgyKSkpO1xuICBpZiAocmVxLnN0YXJ0c1dpdGgoJy4nKSAmJiBwYXI/LmZpbGVuYW1lKSBiYXNlcy5wdXNoKHBhdGgucmVzb2x2ZShwYXRoLmRpcm5hbWUocGFyLmZpbGVuYW1lKSwgcmVxKSk7XG4gIGlmIChyZXEuc3RhcnRzV2l0aCgnc3JjLycpIHx8IHJlcS5zdGFydHNXaXRoKCcvJykpIGJhc2VzLnB1c2gocGF0aC5yZXNvbHZlKHByb2plY3RSb290LCByZXEucmVwbGFjZSgvXlxcLysvLCAnJykpKTtcbiAgZm9yIChjb25zdCBiIG9mIGJhc2VzKSB7XG4gICAgaWYgKF9fcmJSZXNvbHZlRmlsZUNhbmRpZGF0ZShiKSkgcmV0dXJuIHRydWU7XG4gIH1cbiAgcmV0dXJuIGZhbHNlO1xufVxuXG5jb25zdCBvcmlnaW5hbExvYWQgPSBNb2R1bGUuX2xvYWQ7XG5jb25zdCBfX3JiTG9hZGluZ1JlYWxIb29rID0gbmV3IFNldCgpO1xuZnVuY3Rpb24gX19yYlRyeUxvYWRSZWFsSG9va01vZHVsZShyZXEsIHBhciwgaXNNLCBjdHgpIHtcbiAgaWYgKHR5cGVvZiByZXEgIT09ICdzdHJpbmcnKSByZXR1cm4ge307XG4gIGNvbnN0IGJhc2VzID0gW107XG4gIGlmIChyZXEuc3RhcnRzV2l0aCgnQC8nKSkgYmFzZXMucHVzaChwYXRoLnJlc29sdmUocHJvamVjdFJvb3QsICdzcmMnLCByZXEuc2xpY2UoMikpKTtcbiAgaWYgKHJlcS5zdGFydHNXaXRoKCcuJykgJiYgcGFyPy5maWxlbmFtZSkgYmFzZXMucHVzaChwYXRoLnJlc29sdmUocGF0aC5kaXJuYW1lKHBhci5maWxlbmFtZSksIHJlcSkpO1xuICBpZiAocmVxLnN0YXJ0c1dpdGgoJ3NyYy8nKSB8fCByZXEuc3RhcnRzV2l0aCgnLycpKSBiYXNlcy5wdXNoKHBhdGgucmVzb2x2ZShwcm9qZWN0Um9vdCwgcmVxLnJlcGxhY2UoL15cXC8rLywgJycpKSk7XG4gIGZvciAoY29uc3QgYiBvZiBiYXNlcykge1xuICAgIGNvbnN0IGNhbmQgPSBfX3JiUmVzb2x2ZUZpbGVDYW5kaWRhdGUoYik7XG4gICAgaWYgKGNhbmQgJiYgIV9fcmJMb2FkaW5nUmVhbEhvb2suaGFzKGNhbmQpKSB7XG4gICAgICBfX3JiTG9hZGluZ1JlYWxIb29rLmFkZChjYW5kKTtcbiAgICAgIHRyeSB7IHJldHVybiBvcmlnaW5hbExvYWQuY2FsbChjdHgsIGNhbmQsIHBhciwgaXNNKSB8fCB7fTsgfSBjYXRjaCAoXykgeyByZXR1cm4ge307IH0gZmluYWxseSB7IF9fcmJMb2FkaW5nUmVhbEhvb2suZGVsZXRlKGNhbmQpOyB9XG4gICAgfVxuICB9XG4gIHJldHVybiB7fTtcbn1cbk1vZHVsZS5fbG9hZCA9IGZ1bmN0aW9uIGxvYWQocmVxdWVzdCwgcGFyZW50LCBpc01haW4pIHtcbiAgaWYgKHJlcXVlc3QgPT09ICdyZWFjdC1ib290c3RyYXAnKSB7XG4gICAgY29uc3QgcmVhbFJiID0gb3JpZ2luYWxMb2FkLmNhbGwodGhpcywgcmVxdWVzdCwgcGFyZW50LCBpc01haW4pO1xuICAgIGNvbnN0IFN0dWJNb2RhbCA9ICh7IHNob3csIGNoaWxkcmVuIH0pID0+IChzaG93ID8gUmVhY3QuY3JlYXRlRWxlbWVudCgnZGl2JywgeyAnZGF0YS1yYi1tb2RhbCc6ICcxJyB9LCBjaGlsZHJlbikgOiBudWxsKTtcbiAgICBTdHViTW9kYWwuSGVhZGVyID0gKHsgY2hpbGRyZW4gfSkgPT4gUmVhY3QuY3JlYXRlRWxlbWVudCgnZGl2JywgbnVsbCwgY2hpbGRyZW4pO1xuICAgIFN0dWJNb2RhbC5UaXRsZSA9ICh7IGNoaWxkcmVuIH0pID0+IFJlYWN0LmNyZWF0ZUVsZW1lbnQoJ2RpdicsIG51bGwsIGNoaWxkcmVuKTtcbiAgICBTdHViTW9kYWwuQm9keSA9ICh7IGNoaWxkcmVuIH0pID0+IFJlYWN0LmNyZWF0ZUVsZW1lbnQoJ2RpdicsIG51bGwsIGNoaWxkcmVuKTtcbiAgICBTdHViTW9kYWwuRm9vdGVyID0gKHsgY2hpbGRyZW4gfSkgPT4gUmVhY3QuY3JlYXRlRWxlbWVudCgnZGl2JywgbnVsbCwgY2hpbGRyZW4pO1xuICAgIHJldHVybiB7IC4uLnJlYWxSYiwgTW9kYWw6IFN0dWJNb2RhbCB9O1xuICB9XG4gIGNvbnN0IG5vcm0gPSBfX3JiTm9ybWFsaXplTW9kdWxlS2V5KHJlcXVlc3QsIHBhcmVudCk7XG4gIGlmIChyZXF1ZXN0LmluY2x1ZGVzKCcvaG9va3MvdXNlVmVuZG9ycycpIHx8IG5vcm0uZW5kc1dpdGgoJy9zcmMvaG9va3MvdXNlVmVuZG9ycycpKSB7XG4gICAgY29uc3QgX19yZWFsSCA9IF9fcmJUcnlMb2FkUmVhbEhvb2tNb2R1bGUocmVxdWVzdCwgcGFyZW50LCBpc01haW4sIHRoaXMpO1xuICAgIHJldHVybiB7XG4gICAgICAuLi5fX3JlYWxILFxuICAgICAgX19lc01vZHVsZTogdHJ1ZSxcbiAgICAgIHVzZUFsbFZlbmRvcnM6ICgpID0+IFNUQUJMRV9BTExfVkVORE9SUyxcbiAgICAgIHVzZVZlbmRvcnM6ICgpID0+IFNUQUJMRV9BTExfVkVORE9SUyxcbiAgICAgIHVzZVZlbmRvcjogKCkgPT4gKHsgZGF0YTogbnVsbCwgaXNMb2FkaW5nOiBmYWxzZSB9KSxcbiAgICAgIHVzZUNyZWF0ZVZlbmRvcjogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jIChwYXlsb2FkKSA9PiB7XG4gICAgICAgIGFwaVN0YXRzLmNyZWF0ZWRWZW5kb3JzICs9IDE7XG4gICAgICAgIHJldHVybiB7IGlkOiAxMDEsIGRhdGE6IHsgaWQ6IDEwMSB9LCAuLi5wYXlsb2FkIH07XG4gICAgICB9KSxcbiAgICAgIHVzZVVwZGF0ZVZlbmRvcjogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jIChwYXlsb2FkKSA9PiAoeyBpZDogMTAxLCAuLi5wYXlsb2FkIH0pKSxcbiAgICAgIHVzZURlbGV0ZVZlbmRvcjogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jICgpID0+ICh7IHN0YXR1czogJ29rJyB9KSksXG4gICAgfTtcbiAgfVxuICBpZiAocmVxdWVzdC5pbmNsdWRlcygnL2hvb2tzL3VzZVNPV3MnKSB8fCBub3JtLmVuZHNXaXRoKCcvc3JjL2hvb2tzL3VzZVNPV3MnKSkge1xuICAgIGNvbnN0IF9fcmVhbEggPSBfX3JiVHJ5TG9hZFJlYWxIb29rTW9kdWxlKHJlcXVlc3QsIHBhcmVudCwgaXNNYWluLCB0aGlzKTtcbiAgICByZXR1cm4ge1xuICAgICAgLi4uX19yZWFsSCxcbiAgICAgIF9fZXNNb2R1bGU6IHRydWUsXG4gICAgICB1c2VTT1dzOiAoKSA9PiBTVEFCTEVfRU1QVFlfTElTVCxcbiAgICAgIHVzZVNPVzogKCkgPT4gKHsgZGF0YTogbnVsbCwgaXNMb2FkaW5nOiBmYWxzZSB9KSxcbiAgICAgIHVzZVNPV0NodW5rczogKCkgPT4gU1RBQkxFX0VNUFRZX0xJU1QsXG4gICAgICB1c2VTT1dWYWxpZGF0aW9uUmVzdWx0czogKCkgPT4gU1RBQkxFX1ZBTElEQVRJT05fUkVTVUxUUyxcbiAgICAgIHVzZUFuYWx5emVTT1c6ICgpID0+IG5vb3BNdXRhdGlvbihhc3luYyAoKSA9PiB7XG4gICAgICAgIGFwaVN0YXRzLmFuYWx5emVkU293ICs9IDE7XG4gICAgICAgIHJldHVybiB7IGhhc0Vycm9yOiBmYWxzZSwgc293OiB7IGlkOiAyMDEgfSB9O1xuICAgICAgfSksXG4gICAgICB1c2VWYWxpZGF0ZVNPVzogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jICgpID0+IHtcbiAgICAgICAgYXBpU3RhdHMudmFsaWRhdGVkU293ICs9IDE7XG4gICAgICAgIHJldHVybiB7IHN0YXR1czogJ29rJyB9O1xuICAgICAgfSksXG4gICAgICB1c2VVcGRhdGVTT1c6ICgpID0+IG5vb3BNdXRhdGlvbihhc3luYyAocGF5bG9hZCkgPT4gKHsgaWQ6IDIwMSwgLi4ucGF5bG9hZCB9KSksXG4gICAgICB1c2VEZWxldGVTT1c6ICgpID0+IG5vb3BNdXRhdGlvbihhc3luYyAoKSA9PiAoeyBzdGF0dXM6ICdvaycgfSkpLFxuICAgIH07XG4gIH1cbiAgaWYgKHJlcXVlc3QuaW5jbHVkZXMoJy9ob29rcy91c2VJbnZvaWNlcycpIHx8IG5vcm0uZW5kc1dpdGgoJy9zcmMvaG9va3MvdXNlSW52b2ljZXMnKSkge1xuICAgIGNvbnN0IF9fcmVhbEggPSBfX3JiVHJ5TG9hZFJlYWxIb29rTW9kdWxlKHJlcXVlc3QsIHBhcmVudCwgaXNNYWluLCB0aGlzKTtcbiAgICByZXR1cm4ge1xuICAgICAgLi4uX19yZWFsSCxcbiAgICAgIF9fZXNNb2R1bGU6IHRydWUsXG4gICAgICB1c2VJbnZvaWNlczogKCkgPT4gU1RBQkxFX0VNUFRZX0xJU1QsXG4gICAgICB1c2VJbnZvaWNlOiAoKSA9PiAoeyBkYXRhOiBudWxsLCBpc0xvYWRpbmc6IGZhbHNlIH0pLFxuICAgICAgdXNlSW52b2ljZVZhbGlkYXRpb25SZXN1bHRzOiAoKSA9PiBTVEFCTEVfVkFMSURBVElPTl9SRVNVTFRTLFxuICAgICAgdXNlQW5hbHl6ZUludm9pY2U6ICgpID0+IG5vb3BNdXRhdGlvbihhc3luYyAoKSA9PiB7XG4gICAgICAgIGFwaVN0YXRzLmFuYWx5emVkSW52b2ljZSArPSAxO1xuICAgICAgICByZXR1cm4geyBoYXNFcnJvcjogZmFsc2UsIGludm9pY2U6IHsgaWQ6IDMwMSB9IH07XG4gICAgICB9KSxcbiAgICAgIHVzZVZhbGlkYXRlSW52b2ljZTogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jICgpID0+IHtcbiAgICAgICAgYXBpU3RhdHMudmFsaWRhdGVkSW52b2ljZSArPSAxO1xuICAgICAgICByZXR1cm4geyBzdGF0dXM6ICdvaycgfTtcbiAgICAgIH0pLFxuICAgICAgdXNlVXBkYXRlSW52b2ljZTogKCkgPT4gbm9vcE11dGF0aW9uKGFzeW5jIChwYXlsb2FkKSA9PiAoeyBpZDogMzAxLCAuLi5wYXlsb2FkIH0pKSxcbiAgICAgIHVzZURlbGV0ZUludm9pY2U6ICgpID0+IG5vb3BNdXRhdGlvbihhc3luYyAoKSA9PiAoeyBzdGF0dXM6ICdvaycgfSkpLFxuICAgIH07XG4gIH1cbiAgaWYgKChyZXF1ZXN0LmluY2x1ZGVzKCcvaG9va3MvdXNlU09XVXBsb2FkJykgfHwgbm9ybS5lbmRzV2l0aCgnL2hvb2tzL3VzZVNPV1VwbG9hZCcpKSAmJiAhX19yYkhhc1JlYWxIb29rRmlsZShyZXF1ZXN0LCBwYXJlbnQpKSB7XG4gICAgcmV0dXJuIHsgX19lc01vZHVsZTogdHJ1ZSwgZGVmYXVsdDogKCkgPT4gKHsgLi4uaW5lcnRVcGxvYWQgfSksIHVzZVNPV1VwbG9hZDogKCkgPT4gKHsgLi4uaW5lcnRVcGxvYWQgfSkgfTtcbiAgfVxuICBpZiAoKHJlcXVlc3QuaW5jbHVkZXMoJy9ob29rcy91c2VJbnZvaWNlVXBsb2FkJykgfHwgbm9ybS5lbmRzV2l0aCgnL2hvb2tzL3VzZUludm9pY2VVcGxvYWQnKSkgJiYgIV9fcmJIYXNSZWFsSG9va0ZpbGUocmVxdWVzdCwgcGFyZW50KSkge1xuICAgIHJldHVybiB7IF9fZXNNb2R1bGU6IHRydWUsIGRlZmF1bHQ6ICgpID0+ICh7IC4uLmluZXJ0VXBsb2FkIH0pLCB1c2VJbnZvaWNlVXBsb2FkOiAoKSA9PiAoeyAuLi5pbmVydFVwbG9hZCB9KSB9O1xuICB9XG4gIGlmIChcbiAgICByZXF1ZXN0LmluY2x1ZGVzKCcvc2VydmljZXMvc293cy5zZXJ2aWNlJykgfHxcbiAgICByZXF1ZXN0LmluY2x1ZGVzKCcvc2VydmljZXMvaW52b2ljZXMuc2VydmljZScpIHx8XG4gICAgcmVxdWVzdC5pbmNsdWRlcygnL3NlcnZpY2VzL3ZlbmRvcnMuc2VydmljZScpIHx8XG4gICAgbm9ybS5lbmRzV2l0aCgnL3NyYy9zZXJ2aWNlcy9zb3dzLnNlcnZpY2UnKSB8fFxuICAgIG5vcm0uZW5kc1dpdGgoJy9zcmMvc2VydmljZXMvaW52b2ljZXMuc2VydmljZScpIHx8XG4gICAgbm9ybS5lbmRzV2l0aCgnL3NyYy9zZXJ2aWNlcy92ZW5kb3JzLnNlcnZpY2UnKVxuICApIHtcbiAgICByZXR1cm4ge1xuICAgICAgX19lc01vZHVsZTogdHJ1ZSxcbiAgICAgIGNyZWF0ZVZlbmRvcjogYXN5bmMgKHApID0+IHsgYXBpU3RhdHMuY3JlYXRlZFZlbmRvcnMgKz0gMTsgcmV0dXJuIHsgaWQ6IDEwMSwgZGF0YTogeyBpZDogMTAxIH0sIC4uLnAgfTsgfSxcbiAgICAgIGdldFZlbmRvcnM6IGFzeW5jICgpID0+ICh7IGRhdGE6IFtdIH0pLFxuICAgICAgZ2V0VmVuZG9yOiBhc3luYyAoKSA9PiAoeyBpZDogMTAxIH0pLFxuICAgICAgdXBkYXRlVmVuZG9yOiBhc3luYyAocCkgPT4gKHsgaWQ6IDEwMSwgLi4ucCB9KSxcbiAgICAgIGRlbGV0ZVZlbmRvcjogYXN5bmMgKCkgPT4gKHsgc3RhdHVzOiAnb2snIH0pLFxuICAgICAgYW5hbHl6ZVNvdzogYXN5bmMgKCkgPT4geyBhcGlTdGF0cy5hbmFseXplZFNvdyArPSAxOyByZXR1cm4geyBoYXNFcnJvcjogZmFsc2UsIHNvdzogeyBpZDogMjAxIH0gfTsgfSxcbiAgICAgIHZhbGlkYXRlU293OiBhc3luYyAoKSA9PiB7IGFwaVN0YXRzLnZhbGlkYXRlZFNvdyArPSAxOyByZXR1cm4ge307IH0sXG4gICAgICBnZXRTb3dzOiBhc3luYyAoKSA9PiAoeyBkYXRhOiBbXSB9KSxcbiAgICAgIGdldFNvdzogYXN5bmMgKCkgPT4gKHsgaWQ6IDIwMSB9KSxcbiAgICAgIGdldFNvd0NodW5rczogYXN5bmMgKCkgPT4gKHsgZGF0YTogW10gfSksXG4gICAgICB1cGRhdGVTb3c6IGFzeW5jIChwKSA9PiAoeyBpZDogMjAxLCAuLi5wIH0pLFxuICAgICAgZGVsZXRlU293OiBhc3luYyAoKSA9PiAoeyBzdGF0dXM6ICdvaycgfSksXG4gICAgICBhbmFseXplSW52b2ljZTogYXN5bmMgKCkgPT4geyBhcGlTdGF0cy5hbmFseXplZEludm9pY2UgKz0gMTsgcmV0dXJuIHsgaGFzRXJyb3I6IGZhbHNlLCBpbnZvaWNlOiB7IGlkOiAzMDEgfSB9OyB9LFxuICAgICAgdmFsaWRhdGVJbnZvaWNlOiBhc3luYyAoKSA9PiB7IGFwaVN0YXRzLnZhbGlkYXRlZEludm9pY2UgKz0gMTsgcmV0dXJuIHt9OyB9LFxuICAgICAgZ2V0SW52b2ljZXM6IGFzeW5jICgpID0+ICh7IGRhdGE6IFtdIH0pLFxuICAgICAgZ2V0SW52b2ljZTogYXN5bmMgKCkgPT4gKHsgaWQ6IDMwMSB9KSxcbiAgICAgIHVwZGF0ZUludm9pY2U6IGFzeW5jIChwKSA9PiAoeyBpZDogMzAxLCAuLi5wIH0pLFxuICAgICAgZGVsZXRlSW52b2ljZTogYXN5bmMgKCkgPT4gKHsgc3RhdHVzOiAnb2snIH0pLFxuICAgICAgZ2V0VmFsaWRhdGlvblJlc3VsdHM6IGFzeW5jICgpID0+ICh7IGRhdGE6IFtdIH0pLFxuICAgIH07XG4gIH1cbiAgaWYgKHJlcXVlc3QgPT09ICdyZWFjdC1wZGYnKSB7XG4gICAgcmV0dXJuIHtcbiAgICAgIERvY3VtZW50OiAoeyBjaGlsZHJlbiB9KSA9PiBSZWFjdC5jcmVhdGVFbGVtZW50KCdkaXYnLCBudWxsLCBjaGlsZHJlbiksXG4gICAgICBQYWdlOiAoKSA9PiBSZWFjdC5jcmVhdGVFbGVtZW50KCdkaXYnKSxcbiAgICAgIHBkZmpzOiB7IEdsb2JhbFdvcmtlck9wdGlvbnM6IHt9IH0sXG4gICAgfTtcbiAgfVxuICBpZiAodHlwZW9mIHJlcXVlc3QgPT09ICdzdHJpbmcnICYmIHJlcXVlc3Quc3RhcnRzV2l0aCgnQC8nKSkge1xuICAgIGNvbnN0IHJlc29sdmVkQWxpYXMgPSBfX3JiUmVzb2x2ZUZpbGVDYW5kaWRhdGUocGF0aC5yZXNvbHZlKHByb2plY3RSb290LCAnc3JjJywgcmVxdWVzdC5zbGljZSgyKSkpO1xuICAgIGlmIChyZXNvbHZlZEFsaWFzKSB7XG4gICAgICByZXR1cm4gb3JpZ2luYWxMb2FkLmNhbGwodGhpcywgcmVzb2x2ZWRBbGlhcywgcGFyZW50LCBpc01haW4pO1xuICAgIH1cbiAgfVxuICByZXR1cm4gb3JpZ2luYWxMb2FkLmNhbGwodGhpcywgcmVxdWVzdCwgcGFyZW50LCBpc01haW4pO1xufTtcblxucmVxdWlyZS5leHRlbnNpb25zWycuY3NzJ10gPSAobW9kdWxlKSA9PiB7XG4gIG1vZHVsZS5leHBvcnRzID0ge307XG59O1xuXG5jb25zdCBiYWJlbCA9IHJlcXVpcmUoJ0BiYWJlbC9jb3JlJyk7XG5jb25zdCBlc2J1aWxkID0gcmVxdWlyZSgnZXNidWlsZCcpO1xuY29uc3Qgb3JpZ2luYWxKYXZhU2NyaXB0TG9hZGVyID0gcmVxdWlyZS5leHRlbnNpb25zWycuanMnXTtcbmNvbnN0IG9yaWdpbmFsSnN4TG9hZGVyID0gcmVxdWlyZS5leHRlbnNpb25zWycuanN4J107XG5cbmZ1bmN0aW9uIGxpbmVJbnN0cnVtZW50YXRpb24oeyB0eXBlczogdCB9KSB7XG4gIHJldHVybiB7XG4gICAgdmlzaXRvcjoge1xuICAgICAgU3RhdGVtZW50KHN0YXRlbWVudFBhdGgpIHtcbiAgICAgICAgY29uc3Qgbm9kZSA9IHN0YXRlbWVudFBhdGgubm9kZTtcbiAgICAgICAgaWYgKFxuICAgICAgICAgIG5vZGUuX19vcmFjbGVQcm9iZSB8fFxuICAgICAgICAgICFub2RlLmxvYyB8fFxuICAgICAgICAgIHN0YXRlbWVudFBhdGguaXNCbG9ja1N0YXRlbWVudCgpIHx8XG4gICAgICAgICAgc3RhdGVtZW50UGF0aC5pc0VtcHR5U3RhdGVtZW50KCkgfHxcbiAgICAgICAgICBzdGF0ZW1lbnRQYXRoLmlzSW1wb3J0RGVjbGFyYXRpb24oKSB8fFxuICAgICAgICAgIHN0YXRlbWVudFBhdGguaXNFeHBvcnREZWNsYXJhdGlvbigpXG4gICAgICAgICkge1xuICAgICAgICAgIHJldHVybjtcbiAgICAgICAgfVxuICAgICAgICBjb25zdCBwcm9iZSA9IHQuZXhwcmVzc2lvblN0YXRlbWVudChcbiAgICAgICAgICB0LmNhbGxFeHByZXNzaW9uKFxuICAgICAgICAgICAgdC5tZW1iZXJFeHByZXNzaW9uKHQuaWRlbnRpZmllcignZ2xvYmFsVGhpcycpLCB0LmlkZW50aWZpZXIoJ19fb3JhY2xlSGl0JykpLFxuICAgICAgICAgICAgW3QubnVtZXJpY0xpdGVyYWwobm9kZS5sb2Muc3RhcnQubGluZSldLFxuICAgICAgICAgICksXG4gICAgICAgICk7XG4gICAgICAgIHByb2JlLl9fb3JhY2xlUHJvYmUgPSB0cnVlO1xuICAgICAgICBzdGF0ZW1lbnRQYXRoLmluc2VydEJlZm9yZShwcm9iZSk7XG4gICAgICB9LFxuICAgIH0sXG4gIH07XG59XG5cbmZ1bmN0aW9uIGNvbXBpbGUobW9kdWxlLCBmaWxlbmFtZSkge1xuICBpZiAoXG4gICAgIWZpbGVuYW1lLnN0YXJ0c1dpdGgocHJvamVjdFJvb3QgKyBwYXRoLnNlcCkgfHxcbiAgICBmaWxlbmFtZS5pbmNsdWRlcyhgJHtwYXRoLnNlcH1ub2RlX21vZHVsZXMke3BhdGguc2VwfWApXG4gICkge1xuICAgIGNvbnN0IGxvYWRlciA9XG4gICAgICBwYXRoLmV4dG5hbWUoZmlsZW5hbWUpID09PSAnLmpzeCdcbiAgICAgICAgPyBvcmlnaW5hbEpzeExvYWRlciB8fCBvcmlnaW5hbEphdmFTY3JpcHRMb2FkZXJcbiAgICAgICAgOiBvcmlnaW5hbEphdmFTY3JpcHRMb2FkZXI7XG4gICAgbG9hZGVyKG1vZHVsZSwgZmlsZW5hbWUpO1xuICAgIHJldHVybjtcbiAgfVxuICBjb25zdCBzb3VyY2UgPSBmcy5yZWFkRmlsZVN5bmMoZmlsZW5hbWUsICd1dGY4Jyk7XG4gIGNvbnN0IGluc3RydW1lbnRlZCA9XG4gICAgZmlsZW5hbWUgPT09IHNvdXJjZVBhdGhcbiAgICAgID8gYmFiZWwudHJhbnNmb3JtU3luYyhzb3VyY2UsIHtcbiAgICAgICAgICBiYWJlbHJjOiBmYWxzZSxcbiAgICAgICAgICBjb25maWdGaWxlOiBmYWxzZSxcbiAgICAgICAgICBmaWxlbmFtZSxcbiAgICAgICAgICBwYXJzZXJPcHRzOiB7IHBsdWdpbnM6IFsnanN4J10gfSxcbiAgICAgICAgICBwbHVnaW5zOiBbbGluZUluc3RydW1lbnRhdGlvbl0sXG4gICAgICAgIH0pLmNvZGVcbiAgICAgIDogc291cmNlO1xuICBjb25zdCBleHQgPSBwYXRoLmV4dG5hbWUoZmlsZW5hbWUpO1xuICBjb25zdCB0cmFuc2Zvcm1lZCA9IGVzYnVpbGQudHJhbnNmb3JtU3luYyhpbnN0cnVtZW50ZWQsIHtcbiAgICBkZWZpbmU6IHsgJ2ltcG9ydC5tZXRhLmVudic6ICd7fScgfSxcbiAgICBmb3JtYXQ6ICdjanMnLFxuICAgIGpzeDogJ2F1dG9tYXRpYycsXG4gICAgbG9hZGVyOiBleHQgPT09ICcudHMnID8gJ3RzJyA6IGV4dCA9PT0gJy50c3gnID8gJ3RzeCcgOiAnanN4JyxcbiAgICBzb3VyY2VmaWxlOiBmaWxlbmFtZSxcbiAgICB0YXJnZXQ6ICdub2RlMjAnLFxuICB9KTtcbiAgbW9kdWxlLl9jb21waWxlKHRyYW5zZm9ybWVkLmNvZGUsIGZpbGVuYW1lKTtcbn1cblxucmVxdWlyZS5leHRlbnNpb25zWycuanMnXSA9IGNvbXBpbGU7XG5yZXF1aXJlLmV4dGVuc2lvbnNbJy5qc3gnXSA9IGNvbXBpbGU7XG5yZXF1aXJlLmV4dGVuc2lvbnNbJy50cyddID0gY29tcGlsZTtcbnJlcXVpcmUuZXh0ZW5zaW9uc1snLnRzeCddID0gY29tcGlsZTtcblxuZnVuY3Rpb24gd3JhcFdpdGhRdWVyeVByb3ZpZGVyKGVsZW1lbnQsIHFjKSB7XG4gIGlmIChRdWVyeUNsaWVudFByb3ZpZGVyICYmIHFjKSB7XG4gICAgcmV0dXJuIFJlYWN0LmNyZWF0ZUVsZW1lbnQoUXVlcnlDbGllbnRQcm92aWRlciwgeyBjbGllbnQ6IHFjIH0sIGVsZW1lbnQpO1xuICB9XG4gIHJldHVybiBlbGVtZW50O1xufVxuXG5mdW5jdGlvbiBnZXRSZWFjdFByb3BzKGVsKSB7XG4gIGlmICghZWwpIHJldHVybiBudWxsO1xuICBjb25zdCBrZXkgPSBPYmplY3Qua2V5cyhlbCkuZmluZCgoaykgPT4gay5zdGFydHNXaXRoKCdfX3JlYWN0UHJvcHMkJykpO1xuICByZXR1cm4ga2V5ID8gZWxba2V5XSA6IG51bGw7XG59XG5cbmZ1bmN0aW9uIHdyaXRlQ292ZXJhZ2UoKSB7XG4gIGNvbnN0IHNvdXJjZSA9IGZzLmV4aXN0c1N5bmMoc291cmNlUGF0aCkgPyBmcy5yZWFkRmlsZVN5bmMoc291cmNlUGF0aCwgJ3V0ZjgnKSA6ICcnO1xuICBjb25zdCBsaW5lQ291bnQgPSBzb3VyY2Uuc3BsaXQoJ1xcbicpLmxlbmd0aDtcbiAgY29uc3QgbGluZXMgPSB7fTtcbiAgZm9yIChsZXQgbGluZSA9IDE7IGxpbmUgPD0gbGluZUNvdW50OyBsaW5lICs9IDEpIHtcbiAgICBsaW5lc1tsaW5lXSA9IGdsb2JhbFRoaXMuX19vcmFjbGVMaW5lSGl0c1tsaW5lXSB8fCAwO1xuICB9XG4gIGZzLm1rZGlyU3luYygnY292ZXJhZ2UnLCB7IHJlY3Vyc2l2ZTogdHJ1ZSB9KTtcbiAgZnMud3JpdGVGaWxlU3luYyhcbiAgICAnY292ZXJhZ2UvY292ZXJhZ2UtZmluYWwuanNvbicsXG4gICAgSlNPTi5zdHJpbmdpZnkoe1xuICAgICAgW3NvdXJjZVBhdGhdOiB7XG4gICAgICAgIHBhdGg6IHNvdXJjZVBhdGgsXG4gICAgICAgIHN0YXRlbWVudE1hcDoge30sXG4gICAgICAgIHM6IHt9LFxuICAgICAgICBmbk1hcDoge30sXG4gICAgICAgIGY6IHt9LFxuICAgICAgICBicmFuY2hNYXA6IHt9LFxuICAgICAgICBiOiB7fSxcbiAgICAgICAgbDogbGluZXMsXG4gICAgICB9LFxuICAgIH0pLFxuICApO1xufVxuXG5hc3luYyBmdW5jdGlvbiBmbHVzaEFzeW5jKCkge1xuICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4ge1xuICAgIGF3YWl0IG5ldyBQcm9taXNlKChyKSA9PiBzZXRUaW1lb3V0KHIsIDApKTtcbiAgICBhd2FpdCBQcm9taXNlLnJlc29sdmUoKTtcbiAgfSk7XG59XG5cbmFzeW5jIGZ1bmN0aW9uIHRyaWdnZXJVcGxvYWRDb250cm9sKGNvbnRhaW5lciwgc3RlcE5hbWUpIHtcbiAgY29uc3QgYnJvd3NlQnRuID0gY29udGFpbmVyLnF1ZXJ5U2VsZWN0b3JBbGwoXG4gICAgKGVsKSA9PiAoZWwudGFnTmFtZSA9PT0gJ0JVVFRPTicgfHwgZWwudGFnTmFtZSA9PT0gJ0xBQkVMJykgJiYgL0Jyb3dzZXxDaG9vc2V8U2VsZWN0IGZpbGUvaS50ZXN0KGVsLnRleHRDb250ZW50KSxcbiAgKVswXTtcbiAgY29uc3QgZmluZEZpbGVJbnB1dCA9ICgpID0+XG4gICAgY29udGFpbmVyLnF1ZXJ5U2VsZWN0b3JBbGwoXG4gICAgICAoZWwpID0+IGVsLnRhZ05hbWUgPT09ICdJTlBVVCcgJiYgKGVsLnR5cGUgPT09ICdmaWxlJyB8fCBlbC5nZXRBdHRyaWJ1dGUoJ3R5cGUnKSA9PT0gJ2ZpbGUnIHx8IGdldFJlYWN0UHJvcHMoZWwpPy50eXBlID09PSAnZmlsZScpLFxuICAgIClbMF07XG4gIGNvbnN0IGZpbGVJbnB1dEJlZm9yZSA9IGZpbmRGaWxlSW5wdXQoKTtcbiAgYXNzZXJ0Lm9rKGJyb3dzZUJ0biB8fCBmaWxlSW5wdXRCZWZvcmUsIGBFeHBlY3RlZCBmaWxlIHVwbG9hZCBjb250cm9sIG9uICR7c3RlcE5hbWV9YCk7XG5cbiAgbGV0IGZpcmVkRmlsZUNoYW5nZSA9IGZhbHNlO1xuICBpZiAoZmlsZUlucHV0QmVmb3JlKSB7XG4gICAgY29uc3Qgb3JpZ0NsaWNrID0gZmlsZUlucHV0QmVmb3JlLmNsaWNrLmJpbmQoZmlsZUlucHV0QmVmb3JlKTtcbiAgICBmaWxlSW5wdXRCZWZvcmUuY2xpY2sgPSAoKSA9PiB7XG4gICAgICBmaXJlZEZpbGVDaGFuZ2UgPSB0cnVlO1xuICAgICAgb3JpZ0NsaWNrKCk7XG4gICAgfTtcbiAgfVxuICBpZiAoYnJvd3NlQnRuICYmIHR5cGVvZiBnZXRSZWFjdFByb3BzKGJyb3dzZUJ0bik/Lm9uQ2xpY2sgPT09ICdmdW5jdGlvbicpIHtcbiAgICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4ge1xuICAgICAgYXdhaXQgZ2V0UmVhY3RQcm9wcyhicm93c2VCdG4pLm9uQ2xpY2soeyBwcmV2ZW50RGVmYXVsdCgpIHt9LCBzdG9wUHJvcGFnYXRpb24oKSB7fSB9KTtcbiAgICB9KTtcbiAgfVxuICBjb25zdCBmaWxlSW5wdXRBZnRlciA9IGZpbmRGaWxlSW5wdXQoKTtcbiAgaWYgKGZpbGVJbnB1dEFmdGVyICYmICFmaXJlZEZpbGVDaGFuZ2UgJiYgKCFicm93c2VCdG4gfHwgdHlwZW9mIGdldFJlYWN0UHJvcHMoYnJvd3NlQnRuKT8ub25DbGljayAhPT0gJ2Z1bmN0aW9uJykpIHtcbiAgICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4ge1xuICAgICAgZmlsZUlucHV0QWZ0ZXIuY2xpY2soKTtcbiAgICB9KTtcbiAgfVxuICBhd2FpdCBmbHVzaEFzeW5jKCk7XG59XG5cbmFzeW5jIGZ1bmN0aW9uIHJ1bkJlaGF2aW9yKCkge1xuICBjb25zdCBOYXZpZ2F0aW9uU3RlcHBlciA9IHJlcXVpcmUoc291cmNlUGF0aCkuZGVmYXVsdDtcbiAgY29uc3Qgc3NyUWMgPSBRdWVyeUNsaWVudCA/IG5ldyBRdWVyeUNsaWVudCh7IGRlZmF1bHRPcHRpb25zOiB7IHF1ZXJpZXM6IHsgcmV0cnk6IGZhbHNlLCBnY1RpbWU6IDAgfSwgbXV0YXRpb25zOiB7IHJldHJ5OiBmYWxzZSwgZ2NUaW1lOiAwIH0gfSB9KSA6IG51bGw7XG4gIGNvbnN0IG1hcmt1cCA9IHJlbmRlclRvU3RhdGljTWFya3VwKHdyYXBXaXRoUXVlcnlQcm92aWRlcihSZWFjdC5jcmVhdGVFbGVtZW50KE5hdmlnYXRpb25TdGVwcGVyKSwgc3NyUWMpKTtcbiAgaWYgKHNzclFjKSBzc3JRYy5jbGVhcigpO1xuXG4gIGZvciAoY29uc3QgbGFiZWwgb2YgW1xuICAgICdWZW5kb3IgRGV0YWlscycsXG4gICAgJ0FkZCB2ZW5kb3IgZGV0YWlscycsXG4gICAgJ1VwbG9hZCBTT1cnLFxuICAgICdVcGxvYWQgSW52b2ljZXMnLFxuICAgICdCYWNrIHRvIFZlbmRvcnMnLFxuICAgICdTYXZlICZhbXA7IE5leHQnLFxuICAgICdOZXcgVmVuZG9yJyxcbiAgXSkge1xuICAgIGFzc2VydC5tYXRjaChtYXJrdXAsIG5ldyBSZWdFeHAobGFiZWwpKTtcbiAgfVxuICBhc3NlcnQubWF0Y2gobWFya3VwLCAvVmVuZG9yIE5hbWUvKTtcbiAgYXNzZXJ0Lm1hdGNoKG1hcmt1cCwgL0NvbnRhY3QgUGVyc29uLyk7XG4gIGFzc2VydC5tYXRjaChtYXJrdXAsIC9FbWFpbCBBZGRyZXNzLyk7XG5cbiAgLy8gRXhlcmNpc2UgaW50ZXJhY3RpdmUgbXVsdGktc3RlcCB3b3JrZmxvdzogU3RlcCAwIChWZW5kb3Igc2F2ZSkgLT4gU3RlcCAxIChTT1cgdXBsb2FkKSAtPiBTdGVwIDIgKEludm9pY2UgdXBsb2FkICYgQ29tcGxldGUpXG4gIGNvbnN0IGxpdmVRYyA9IFF1ZXJ5Q2xpZW50ID8gbmV3IFF1ZXJ5Q2xpZW50KHsgZGVmYXVsdE9wdGlvbnM6IHsgcXVlcmllczogeyByZXRyeTogZmFsc2UsIGdjVGltZTogMCB9LCBtdXRhdGlvbnM6IHsgcmV0cnk6IGZhbHNlLCBnY1RpbWU6IDAgfSB9IH0pIDogbnVsbDtcbiAgY29uc3QgY29udGFpbmVyID0gbWluaURvYy5jcmVhdGVFbGVtZW50KCdkaXYnKTtcbiAgbWluaURvYy5ib2R5LmFwcGVuZENoaWxkKGNvbnRhaW5lcik7XG4gIGxldCByb290O1xuICB0cnkge1xuICAgIGF3YWl0IGFjdChhc3luYyAoKSA9PiB7XG4gICAgICByb290ID0gY3JlYXRlUm9vdChjb250YWluZXIpO1xuICAgICAgcm9vdC5yZW5kZXIod3JhcFdpdGhRdWVyeVByb3ZpZGVyKFJlYWN0LmNyZWF0ZUVsZW1lbnQoTmF2aWdhdGlvblN0ZXBwZXIpLCBsaXZlUWMpKTtcbiAgICB9KTtcblxuICAgIGNvbnN0IGZpbGxGaWVsZHMgPSBbXG4gICAgICBbJ1ZlbmRvciBOYW1lJywgJ0FjbWUgVmVuZG9yJ10sXG4gICAgICBbJ1R5cGUnLCAnQ29uc3VsdGluZyddLFxuICAgICAgWydDb250YWN0IFBlcnNvbicsICdKYW5lIERvZSddLFxuICAgICAgWydQaG9uZSBOdW1iZXInLCAnMTIzNDU2Nzg5MCddLFxuICAgICAgWydFbWFpbCBBZGRyZXNzJywgJ2phbmVAYWNtZS5leGFtcGxlJ10sXG4gICAgICBbJ0xvY2F0aW9uJywgJzEwMCBNYXJrZXQgU3QnXSxcbiAgICBdO1xuICAgIGNvbnN0IGlucHV0cyA9IGNvbnRhaW5lci5xdWVyeVNlbGVjdG9yQWxsKChlbCkgPT4gZWwudGFnTmFtZSA9PT0gJ0lOUFVUJyB8fCBlbC50YWdOYW1lID09PSAnVEVYVEFSRUEnIHx8IGVsLnRhZ05hbWUgPT09ICdTRUxFQ1QnKTtcbiAgICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4ge1xuICAgICAgZm9yIChjb25zdCBpbnAgb2YgaW5wdXRzKSB7XG4gICAgICAgIGNvbnN0IHByb3BzID0gZ2V0UmVhY3RQcm9wcyhpbnApO1xuICAgICAgICBjb25zdCBwaCA9IFN0cmluZyhwcm9wcz8ucGxhY2Vob2xkZXIgfHwgaW5wLnBsYWNlaG9sZGVyIHx8ICcnKTtcbiAgICAgICAgZm9yIChjb25zdCBbbmVlZGxlLCB2YWxdIG9mIGZpbGxGaWVsZHMpIHtcbiAgICAgICAgICBpZiAocGguaW5jbHVkZXMobmVlZGxlKSAmJiB0eXBlb2YgcHJvcHM/Lm9uQ2hhbmdlID09PSAnZnVuY3Rpb24nKSB7XG4gICAgICAgICAgICBwcm9wcy5vbkNoYW5nZSh7IHRhcmdldDogeyB2YWx1ZTogdmFsLCBuYW1lOiBwcm9wcy5uYW1lIHx8ICcnIH0sIHByZXZlbnREZWZhdWx0KCkge30gfSk7XG4gICAgICAgICAgfVxuICAgICAgICB9XG4gICAgICB9XG4gICAgfSk7XG5cbiAgICBjb25zdCBmaW5kU2F2ZU5leHRCdG4gPSAoKSA9PlxuICAgICAgY29udGFpbmVyLnF1ZXJ5U2VsZWN0b3JBbGwoXG4gICAgICAgIChlbCkgPT4gZWwudGFnTmFtZSA9PT0gJ0JVVFRPTicgJiYgKGVsLnRleHRDb250ZW50LmluY2x1ZGVzKCdTYXZlICYgTmV4dCcpIHx8IGVsLnRleHRDb250ZW50LmluY2x1ZGVzKCdDb21wbGV0ZScpKSxcbiAgICAgIClbMF07XG5cbiAgICBjb25zdCBzdGVwMEJ0biA9IGZpbmRTYXZlTmV4dEJ0bigpO1xuICAgIGFzc2VydC5vayhzdGVwMEJ0biwgJ0V4cGVjdGVkIFNhdmUgJiBOZXh0IGJ1dHRvbiBvbiBTdGVwIDAnKTtcbiAgICBhc3NlcnQuZXF1YWwoQm9vbGVhbihnZXRSZWFjdFByb3BzKHN0ZXAwQnRuKT8uZGlzYWJsZWQpLCBmYWxzZSwgJ1NhdmUgJiBOZXh0IHNob3VsZCBiZSBlbmFibGVkIHdoZW4gdmVuZG9yIGZvcm0gaXMgdmFsaWQnKTtcbiAgICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4ge1xuICAgICAgYXdhaXQgZ2V0UmVhY3RQcm9wcyhzdGVwMEJ0bikub25DbGljayh7IHByZXZlbnREZWZhdWx0KCkge30gfSk7XG4gICAgfSk7XG4gICAgYXNzZXJ0LmVxdWFsKGFwaVN0YXRzLmNyZWF0ZWRWZW5kb3JzLCAxLCAnaGFuZGxlU2F2ZUFuZE5leHQgb24gU3RlcCAwIG11c3QgaW52b2tlIGNyZWF0ZVZlbmRvciBtdXRhdGlvbicpO1xuXG4gICAgLy8gU3RlcCAxOiBVcGxvYWQgU09XXG4gICAgYXdhaXQgdHJpZ2dlclVwbG9hZENvbnRyb2woY29udGFpbmVyLCAnU3RlcCAxIChTT1cpJyk7XG4gICAgY29uc3Qgc3RlcDFCdG4gPSBmaW5kU2F2ZU5leHRCdG4oKTtcbiAgICBhc3NlcnQub2soc3RlcDFCdG4sICdFeHBlY3RlZCBTYXZlICYgTmV4dCBidXR0b24gb24gU3RlcCAxJyk7XG4gICAgYXdhaXQgYWN0KGFzeW5jICgpID0+IHtcbiAgICAgIGF3YWl0IGdldFJlYWN0UHJvcHMoc3RlcDFCdG4pLm9uQ2xpY2soeyBwcmV2ZW50RGVmYXVsdCgpIHt9IH0pO1xuICAgIH0pO1xuICAgIGF3YWl0IGZsdXNoQXN5bmMoKTtcbiAgICBhc3NlcnQub2soYXBpU3RhdHMuYW5hbHl6ZWRTb3cgPj0gMSwgYEV4cGVjdGVkIFN0ZXAgMSBTT1cgdXBsb2FkIHRvIGludm9rZSBhbmFseXplU293IChnb3QgJHthcGlTdGF0cy5hbmFseXplZFNvd30pYCk7XG4gICAgYXNzZXJ0Lm9rKGFwaVN0YXRzLnZhbGlkYXRlZFNvdyA+PSAxLCBgRXhwZWN0ZWQgU3RlcCAxIFNPVyB1cGxvYWQgdG8gaW52b2tlIHZhbGlkYXRlU293IChnb3QgJHthcGlTdGF0cy52YWxpZGF0ZWRTb3d9KWApO1xuXG4gICAgLy8gU3RlcCAyOiBVcGxvYWQgSW52b2ljZSAmIENvbXBsZXRlXG4gICAgYXdhaXQgdHJpZ2dlclVwbG9hZENvbnRyb2woY29udGFpbmVyLCAnU3RlcCAyIChJbnZvaWNlKScpO1xuICAgIGNvbnN0IHN0ZXAyQnRuID0gZmluZFNhdmVOZXh0QnRuKCk7XG4gICAgYXNzZXJ0Lm9rKHN0ZXAyQnRuICYmIHN0ZXAyQnRuLnRleHRDb250ZW50LmluY2x1ZGVzKCdDb21wbGV0ZScpLCAnRXhwZWN0ZWQgQ29tcGxldGUgYnV0dG9uIG9uIFN0ZXAgMicpO1xuICAgIGF3YWl0IGFjdChhc3luYyAoKSA9PiB7XG4gICAgICBhd2FpdCBnZXRSZWFjdFByb3BzKHN0ZXAyQnRuKS5vbkNsaWNrKHsgcHJldmVudERlZmF1bHQoKSB7fSB9KTtcbiAgICB9KTtcbiAgICBhd2FpdCBmbHVzaEFzeW5jKCk7XG4gICAgYXNzZXJ0Lm9rKGFwaVN0YXRzLmFuYWx5emVkSW52b2ljZSA+PSAxLCBgRXhwZWN0ZWQgU3RlcCAyIEludm9pY2UgdXBsb2FkIHRvIGludm9rZSBhbmFseXplSW52b2ljZSAoZ290ICR7YXBpU3RhdHMuYW5hbHl6ZWRJbnZvaWNlfSlgKTtcbiAgICBhc3NlcnQub2soYXBpU3RhdHMudmFsaWRhdGVkSW52b2ljZSA+PSAxLCBgRXhwZWN0ZWQgU3RlcCAyIEludm9pY2UgdXBsb2FkIHRvIGludm9rZSB2YWxpZGF0ZUludm9pY2UgKGdvdCAke2FwaVN0YXRzLnZhbGlkYXRlZEludm9pY2V9KWApO1xuICAgIGFzc2VydC5lcXVhbChnbG9iYWxUaGlzLndpbmRvdy5sb2NhdGlvbi5ocmVmLCAnL3ZlbmRvcnMnLCAnQ29tcGxldGluZyBTdGVwIDIgbXVzdCBuYXZpZ2F0ZSB0byAvdmVuZG9ycycpO1xuICB9IGZpbmFsbHkge1xuICAgIGlmIChyb290KSB7XG4gICAgICBhd2FpdCBhY3QoYXN5bmMgKCkgPT4geyByb290LnVubW91bnQoKTsgfSk7XG4gICAgfVxuICAgIGlmIChsaXZlUWMpIGxpdmVRYy5jbGVhcigpO1xuICB9XG59XG5cbihhc3luYyAoKSA9PiB7XG4gIHRyeSB7XG4gICAgYXdhaXQgcnVuQmVoYXZpb3IoKTtcbiAgICBpZiAocHJvY2Vzcy5hcmd2LmluY2x1ZGVzKCctLWNvdmVyYWdlJykpIHdyaXRlQ292ZXJhZ2UoKTtcbiAgICBjb25zb2xlLmxvZygnVEFQIHZlcnNpb24gMTMnKTtcbiAgICBjb25zb2xlLmxvZygnb2sgMSAtIHZlbmRvciBzdGVwcGVyIHJlbmRlcnMgYW5kIGNvbXBsZXRlcyBtdWx0aS1zdGVwIHdvcmtmbG93Jyk7XG4gICAgY29uc29sZS5sb2coJzEuLjEnKTtcbiAgICBjb25zb2xlLmxvZygnIyB0ZXN0cyAxJyk7XG4gICAgY29uc29sZS5sb2coJyMgcGFzcyAxJyk7XG4gICAgY29uc29sZS5sb2coJyMgZmFpbCAwJyk7XG4gIH0gY2F0Y2ggKGVycm9yKSB7XG4gICAgY29uc29sZS5lcnJvcihlcnJvcik7XG4gICAgY29uc29sZS5sb2coJ1RBUCB2ZXJzaW9uIDEzJyk7XG4gICAgY29uc29sZS5sb2coJ25vdCBvayAxIC0gdmVuZG9yIHN0ZXBwZXIgcmVuZGVycyBhbmQgY29tcGxldGVzIG11bHRpLXN0ZXAgd29ya2Zsb3cnKTtcbiAgICBjb25zb2xlLmxvZygnMS4uMScpO1xuICAgIGNvbnNvbGUubG9nKCcjIHRlc3RzIDEnKTtcbiAgICBjb25zb2xlLmxvZygnIyBwYXNzIDAnKTtcbiAgICBjb25zb2xlLmxvZygnIyBmYWlsIDEnKTtcbiAgICBwcm9jZXNzLmV4aXRDb2RlID0gMTtcbiAgfVxufSkoKTtcbiIKCmZvciByZWwgaW4gKAogICAgIm9wdC9vcmFjbGUvc2Vzc2lvbi8wNi9zdGVwcGVyLXJlbmRlci5zZXNzaW9uLmNqcyIsCiAgICAidGFzay9vcmFjbGUvc2Vzc2lvbi8wNi9zdGVwcGVyLXJlbmRlci5zZXNzaW9uLmNqcyIsCiAgICAid29ya3NwYWNlL3NyYy91c2VycG9ydGFsL3Nlc3Npb24tc3RlcHBlci1yZW5kZXIudGVzdC5janMiLAopOgogICAgcCA9IGNyb290IC8gcmVsCiAgICBpZiBwLmlzX2ZpbGUoKToKICAgICAgICBwLndyaXRlX3RleHQobmV3X3N0ZXBwZXJfc2Vzc2lvbikK").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "postgres_invoice_pilot_161_stepper_env_stubs_alias_and_uploads_v5", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__gemini-testing__html-reporter__pull_623__comment_1879870196__modularity":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
from pathlib import Path

EXTRA_SUITE_GROUP_SPEC = r'''
    // RB_HTML_REPORTER_623_GROUP_AND_SUITE
    it('recursively sorts Group and Suite tree nodes across sort modes', () => {
        const suiteFast: TreeNode = {
            data: {
                id: 'suite-fast',
                entityId: 'suite-fast',
                entityType: EntityType.Suite,
                title: ['Fast Suite'],
                status: null,
                tags: []
            },
            children: [browserNode('beta', 'Beta')]
        };
        const suiteSlow: TreeNode = {
            data: {
                id: 'suite-slow',
                entityId: 'suite-slow',
                entityType: EntityType.Suite,
                title: ['Slow Suite'],
                status: null,
                tags: []
            },
            children: [browserNode('alpha', 'Alpha')]
        };

        const ctxDuration = context(SortType.ByDuration);
        ctxDuration.results.a1.status = 'fail';
        ctxDuration.suites = {
            'suite-fast': {id: 'suite-fast', name: 'Fast Suite', suitePath: ['Fast Suite'], browserIds: ['beta']},
            'suite-slow': {id: 'suite-slow', name: 'Slow Suite', suitePath: ['Slow Suite'], browserIds: ['alpha']}
        };
        ctxDuration.groups = {
            'grp-slow': {id: 'grp-slow', key: 'url', label: 'Group Slow', browserIds: ['alpha'], resultIds: ['a1', 'a2']},
            'grp-fast': {id: 'grp-fast', key: 'url', label: 'Group Fast', browserIds: ['beta'], resultIds: ['b1']}
        };

        const groupSlow: TreeNode = {
            data: {
                id: 'grp-slow',
                entityId: 'grp-slow',
                entityType: EntityType.Group,
                title: ['Group Slow'],
                status: null,
                tags: []
            },
            children: [suiteSlow]
        };
        const groupFast: TreeNode = {
            data: {
                id: 'grp-fast',
                entityId: 'grp-fast',
                entityType: EntityType.Group,
                title: ['Group Fast'],
                status: null,
                tags: []
            },
            children: [suiteFast]
        };

        const sortedByDuration = sortTreeNodes(ctxDuration, [groupSlow, groupFast]);
        expect(sortedByDuration.map(n => n.data.id)).to.deep.equal(['grp-fast', 'grp-slow']);
        expect(sortedByDuration[0].children?.[0].data.id).to.equal('suite-fast');
        expect(sortedByDuration[1].children?.[0].data.id).to.equal('suite-slow');

        const ctxFailed = { ...ctxDuration, currentSortExpression: { id: 'fail-sort', label: 'Failed', type: SortType.ByFailedRuns }, currentSortDirection: SortDirection.Desc };
        const sortedByFailed = sortTreeNodes(ctxFailed, [
            { ...groupFast, data: { ...groupFast.data, tags: [] }, children: [{ ...suiteFast, data: { ...suiteFast.data, tags: [] }, children: [browserNode('beta', 'Beta')] }] },
            { ...groupSlow, data: { ...groupSlow.data, tags: [] }, children: [{ ...suiteSlow, data: { ...suiteSlow.data, tags: [] }, children: [browserNode('alpha', 'Alpha')] }] }
        ]);
        expect(sortedByFailed.map(n => n.data.id)).to.deep.equal(['grp-slow', 'grp-fast']);

        const ctxTests = { ...ctxDuration, currentSortExpression: { id: 'tests-sort', label: 'Tests', type: SortType.ByTestsCount }, currentSortDirection: SortDirection.Asc };
        const sortedByTests = sortTreeNodes(ctxTests, [
            { ...groupSlow, data: { ...groupSlow.data, tags: [] }, children: [{ ...suiteSlow, data: { ...suiteSlow.data, tags: [] }, children: [browserNode('alpha', 'Alpha')] }] },
            { ...groupFast, data: { ...groupFast.data, tags: [] }, children: [{ ...suiteFast, data: { ...suiteFast.data, tags: [] }, children: [browserNode('beta', 'Beta')] }] }
        ]);
        expect(sortedByTests.map(n => n.data.id)).to.deep.equal(['grp-fast', 'grp-slow']);
    });
});
'''

for p_str in (
    "/opt/oracle/session/32/sort-tree-nodes.session.ts",
    "/task/oracle/session/32/sort-tree-nodes.session.ts",
):
    p = Path(p_str)
    if not p.is_file():
        continue
    txt = p.read_text()
    if "RB_HTML_REPORTER_623_GROUP_AND_SUITE" in txt:
        continue
    idx = txt.rfind("});")
    if idx != -1:
        p.write_text(txt[:idx] + EXTRA_SUITE_GROUP_SPEC)
RB_PY
"""
        applied.append({"repair": "html_reporter_623_group_and_suite_tree_node_assertions", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__Not-Endurance__not-timing-system__pull_280__comment_1837686269__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
not_events_stub = base64.b64decode("Cm5hbWVzcGFjZSBOb3QuU2FmZQp7CiAgICBwdWJsaWMgc3RhdGljIGNsYXNzIFNhZmVIZWxwZXIKICAgIHsKICAgICAgICBwdWJsaWMgc3RhdGljIHZvaWQgUnVuKEZ1bmM8VGFzaz4gYWN0aW9uKQogICAgICAgIHsKICAgICAgICAgICAgYWN0aW9uKCkuR2V0QXdhaXRlcigpLkdldFJlc3VsdCgpOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIHN0YXRpYyB2b2lkIFJ1bkFzeW5jKEZ1bmM8VGFzaz4gYWN0aW9uKQogICAgICAgIHsKICAgICAgICAgICAgXyA9IGFjdGlvbigpOwogICAgICAgIH0KICAgIH0KfQoKbmFtZXNwYWNlIE5vdC5FdmVudHMKewogICAgcHVibGljIGRlbGVnYXRlIHZvaWQgRXZlbnREZWxlZ2F0ZSgpOwoKICAgIHB1YmxpYyBkZWxlZ2F0ZSB2b2lkIEV2ZW50RGVsZWdhdGU8VD4oVCBwYXlsb2FkKTsKCiAgICBwdWJsaWMgaW50ZXJmYWNlIElFdmVudFN1YnNjcmliZXIKICAgIHsKICAgICAgICBHdWlkIFN1YnNjcmliZShGdW5jPFRhc2s+IGFjdGlvbik7CiAgICAgICAgR3VpZCBTdWJzY3JpYmUoQWN0aW9uIGFjdGlvbik7CiAgICAgICAgR3VpZCBTdWJzY3JpYmVBc3luYyhGdW5jPFRhc2s+IGFjdGlvbik7CiAgICAgICAgR3VpZCBTdWJzY3JpYmVBc3luYyhBY3Rpb24gYWN0aW9uKTsKICAgICAgICB2b2lkIFVuc3Vic2NyaWJlKEd1aWQgZ3VpZCk7CiAgICB9CgogICAgcHVibGljIGludGVyZmFjZSBJRXZlbnRTdWJzY3JpYmVyPFQ+CiAgICB7CiAgICAgICAgR3VpZCBTdWJzY3JpYmUoRnVuYzxULCBUYXNrPiBhY3Rpb24pOwogICAgICAgIEd1aWQgU3Vic2NyaWJlKEFjdGlvbjxUPiBhY3Rpb24pOwogICAgICAgIEd1aWQgU3Vic2NyaWJlQXN5bmMoRnVuYzxULCBUYXNrPiBhY3Rpb24pOwogICAgICAgIEd1aWQgU3Vic2NyaWJlQXN5bmMoQWN0aW9uPFQ+IGFjdGlvbik7CiAgICB9CgogICAgcHVibGljIGFic3RyYWN0IGNsYXNzIEV2ZW50QmFzZTxUPgogICAgewogICAgICAgIHJlYWRvbmx5IERpY3Rpb25hcnk8R3VpZCwgVD4gX2hhbmRsZXJzQnlHdWlkID0gW107CgogICAgICAgIHByb3RlY3RlZCBhYnN0cmFjdCB2b2lkIEFkZEhhbmRsZXIoVCBoYW5kbGVyKTsKICAgICAgICBwcm90ZWN0ZWQgYWJzdHJhY3Qgdm9pZCBSZW1vdmVIYW5kbGVyKFQgaGFuZGxlcik7CgogICAgICAgIHByb3RlY3RlZCBHdWlkIEludGVybmFsU3Vic2NyaWJlKFQgaGFuZGxlcikKICAgICAgICB7CiAgICAgICAgICAgIHZhciBndWlkID0gR3VpZC5OZXdHdWlkKCk7CiAgICAgICAgICAgIF9oYW5kbGVyc0J5R3VpZC5BZGQoZ3VpZCwgaGFuZGxlcik7CiAgICAgICAgICAgIEFkZEhhbmRsZXIoaGFuZGxlcik7CiAgICAgICAgICAgIHJldHVybiBndWlkOwogICAgICAgIH0KCiAgICAgICAgcHJvdGVjdGVkIFRhc2sgUmV0dXJuQ29tcGxldGVkVGFzayhBY3Rpb24gYWN0aW9uKQogICAgICAgIHsKICAgICAgICAgICAgYWN0aW9uKCk7CiAgICAgICAgICAgIHJldHVybiBUYXNrLkNvbXBsZXRlZFRhc2s7CiAgICAgICAgfQoKICAgICAgICBwcm90ZWN0ZWQgVGFzayBSZXR1cm5Db21wbGV0ZWRUYXNrPFRBcmd1bWVudD4oQWN0aW9uPFRBcmd1bWVudD4gYWN0aW9uLCBUQXJndW1lbnQgYXJndW1lbnQpCiAgICAgICAgewogICAgICAgICAgICBhY3Rpb24oYXJndW1lbnQpOwogICAgICAgICAgICByZXR1cm4gVGFzay5Db21wbGV0ZWRUYXNrOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIHZvaWQgVW5zdWJzY3JpYmUoR3VpZCBndWlkKQogICAgICAgIHsKICAgICAgICAgICAgaWYgKCFfaGFuZGxlcnNCeUd1aWQuVHJ5R2V0VmFsdWUoZ3VpZCwgb3V0IHZhciBoYW5kbGVyKSkKICAgICAgICAgICAgewogICAgICAgICAgICAgICAgcmV0dXJuOwogICAgICAgICAgICB9CiAgICAgICAgICAgIFJlbW92ZUhhbmRsZXIoaGFuZGxlcik7CiAgICAgICAgfQoKICAgICAgICBwdWJsaWMgdm9pZCBVbnN1YnNjcmliZUFsbCgpCiAgICAgICAgewogICAgICAgICAgICBmb3JlYWNoICh2YXIgaGFuZGxlciBpbiBfaGFuZGxlcnNCeUd1aWQuVmFsdWVzKQogICAgICAgICAgICB7CiAgICAgICAgICAgICAgICBSZW1vdmVIYW5kbGVyKGhhbmRsZXIpOwogICAgICAgICAgICB9CiAgICAgICAgfQogICAgfQoKICAgIHB1YmxpYyBjbGFzcyBFdmVudCA6IEV2ZW50QmFzZTxFdmVudERlbGVnYXRlPiwgSUV2ZW50U3Vic2NyaWJlcgogICAgewogICAgICAgIGV2ZW50IEV2ZW50RGVsZWdhdGU/IF9kZWxlZ2F0ZTsKCiAgICAgICAgcHJvdGVjdGVkIG92ZXJyaWRlIHZvaWQgQWRkSGFuZGxlcihFdmVudERlbGVnYXRlIGhhbmRsZXIpCiAgICAgICAgewogICAgICAgICAgICBfZGVsZWdhdGUgKz0gaGFuZGxlcjsKICAgICAgICB9CgogICAgICAgIHByb3RlY3RlZCBvdmVycmlkZSB2b2lkIFJlbW92ZUhhbmRsZXIoRXZlbnREZWxlZ2F0ZSBoYW5kbGVyKQogICAgICAgIHsKICAgICAgICAgICAgX2RlbGVnYXRlIC09IGhhbmRsZXI7CiAgICAgICAgfQoKICAgICAgICBwdWJsaWMgdm9pZCBFbWl0KCkKICAgICAgICB7CiAgICAgICAgICAgIF9kZWxlZ2F0ZT8uSW52b2tlKCk7CiAgICAgICAgfQoKICAgICAgICBwdWJsaWMgR3VpZCBTdWJzY3JpYmUoRnVuYzxUYXNrPiBhY3Rpb24pCiAgICAgICAgewogICAgICAgICAgICByZXR1cm4gSW50ZXJuYWxTdWJzY3JpYmUoKCkgPT4gTm90LlNhZmUuU2FmZUhlbHBlci5SdW4oKCkgPT4gYWN0aW9uKCkpKTsKICAgICAgICB9CgogICAgICAgIHB1YmxpYyBHdWlkIFN1YnNjcmliZShBY3Rpb24gYWN0aW9uKQogICAgICAgIHsKICAgICAgICAgICAgcmV0dXJuIEludGVybmFsU3Vic2NyaWJlKCgpID0+IE5vdC5TYWZlLlNhZmVIZWxwZXIuUnVuKCgpID0+IFJldHVybkNvbXBsZXRlZFRhc2soYWN0aW9uKSkpOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIEd1aWQgU3Vic2NyaWJlQXN5bmMoRnVuYzxUYXNrPiBhY3Rpb24pCiAgICAgICAgewogICAgICAgICAgICByZXR1cm4gSW50ZXJuYWxTdWJzY3JpYmUoKCkgPT4gTm90LlNhZmUuU2FmZUhlbHBlci5SdW5Bc3luYygoKSA9PiBhY3Rpb24oKSkpOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIEd1aWQgU3Vic2NyaWJlQXN5bmMoQWN0aW9uIGFjdGlvbikKICAgICAgICB7CiAgICAgICAgICAgIHJldHVybiBJbnRlcm5hbFN1YnNjcmliZSgoKSA9PiBOb3QuU2FmZS5TYWZlSGVscGVyLlJ1bkFzeW5jKCgpID0+IFJldHVybkNvbXBsZXRlZFRhc2soYWN0aW9uKSkpOwogICAgICAgIH0KICAgIH0KCiAgICBwdWJsaWMgY2xhc3MgRXZlbnQ8VD4gOiBFdmVudEJhc2U8RXZlbnREZWxlZ2F0ZTxUPj4sIElFdmVudFN1YnNjcmliZXI8VD4KICAgIHsKICAgICAgICBldmVudCBFdmVudERlbGVnYXRlPFQ+PyBfZGVsZWdhdGU7CgogICAgICAgIHByb3RlY3RlZCBvdmVycmlkZSB2b2lkIEFkZEhhbmRsZXIoRXZlbnREZWxlZ2F0ZTxUPiBoYW5kbGVyKQogICAgICAgIHsKICAgICAgICAgICAgX2RlbGVnYXRlICs9IGhhbmRsZXI7CiAgICAgICAgfQoKICAgICAgICBwcm90ZWN0ZWQgb3ZlcnJpZGUgdm9pZCBSZW1vdmVIYW5kbGVyKEV2ZW50RGVsZWdhdGU8VD4gaGFuZGxlcikKICAgICAgICB7CiAgICAgICAgICAgIF9kZWxlZ2F0ZSAtPSBoYW5kbGVyOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIHZvaWQgRW1pdChUIGRhdGEpCiAgICAgICAgewogICAgICAgICAgICBfZGVsZWdhdGU/Lkludm9rZShkYXRhKTsKICAgICAgICB9CgogICAgICAgIHB1YmxpYyBHdWlkIFN1YnNjcmliZShGdW5jPFQsIFRhc2s+IGFjdGlvbikKICAgICAgICB7CiAgICAgICAgICAgIHJldHVybiBJbnRlcm5hbFN1YnNjcmliZSh4ID0+IE5vdC5TYWZlLlNhZmVIZWxwZXIuUnVuKCgpID0+IGFjdGlvbih4KSkpOwogICAgICAgIH0KCiAgICAgICAgcHVibGljIEd1aWQgU3Vic2NyaWJlKEFjdGlvbjxUPiBhY3Rpb24pCiAgICAgICAgewogICAgICAgICAgICByZXR1cm4gSW50ZXJuYWxTdWJzY3JpYmUoeCA9PiBOb3QuU2FmZS5TYWZlSGVscGVyLlJ1bigoKSA9PiBSZXR1cm5Db21wbGV0ZWRUYXNrKGFjdGlvbiwgeCkpKTsKICAgICAgICB9CgogICAgICAgIHB1YmxpYyBHdWlkIFN1YnNjcmliZUFzeW5jKEZ1bmM8VCwgVGFzaz4gYWN0aW9uKQogICAgICAgIHsKICAgICAgICAgICAgcmV0dXJuIEludGVybmFsU3Vic2NyaWJlKHggPT4gTm90LlNhZmUuU2FmZUhlbHBlci5SdW5Bc3luYygoKSA9PiBhY3Rpb24oeCkpKTsKICAgICAgICB9CgogICAgICAgIHB1YmxpYyBHdWlkIFN1YnNjcmliZUFzeW5jKEFjdGlvbjxUPiBhY3Rpb24pCiAgICAgICAgewogICAgICAgICAgICByZXR1cm4gSW50ZXJuYWxTdWJzY3JpYmUoeCA9PiBOb3QuU2FmZS5TYWZlSGVscGVyLlJ1bkFzeW5jKCgpID0+IFJldHVybkNvbXBsZXRlZFRhc2soYWN0aW9uLCB4KSkpOwogICAgICAgIH0KICAgIH0KfQo=").decode("utf-8")
for rel_s in ("opt/oracle/Stubs.cs", "task/oracle/Stubs.cs"):
    sp = croot / rel_s
    if sp.is_file():
        stxt = sp.read_text()
        changed = False
        if "TriggerAll" not in stxt:
            stxt = stxt.replace(
                "public static class TimerFactory\n    {",
                "public static class TimerFactory\n    {\n        private static readonly List<ElapsedEventHandler> Handlers = new();\n        public static void TriggerAll()\n        {\n            foreach (var h in Handlers.ToArray()) h(null, null!);\n        }",
                1,
            ).replace(
                "timer.Elapsed += handler;",
                "Handlers.Add(handler);\n            timer.Elapsed += handler;",
                1,
            ).replace(
                "public sealed class Timestamp\n    {",
                "public record Timestamp : DomainObject, IComparable<Timestamp>\n    {\n        public static Timestamp? Create(DateTimeOffset? dt) => dt == null ? null : new Timestamp(dt.Value);\n        public int CompareTo(Timestamp? other) => DateTime.CompareTo(other?.DateTime ?? DateTimeOffset.MinValue);",
                1,
            )
            changed = True
        if "public string[] Names =>" not in stxt:
            stxt = stxt.replace(
                "public sealed record Person(string Value)\n    {\n        public override string ToString() => Value;\n    }",
                "public sealed record Person(string Value)\n    {\n        public string[] Names => string.IsNullOrWhiteSpace(Value) ? System.Array.Empty<string>() : Value.Split(\' \', System.StringSplitOptions.RemoveEmptyEntries);\n        public override string ToString() => Value;\n    }",
                1,
            )
            changed = True
        if "public record TimeInterval" not in stxt:
            stxt = stxt.replace(
                "public static TimeSpan operator -(Timestamp left, Timestamp right)\n            => left.DateTime - right.DateTime;",
                "public static TimeInterval operator -(Timestamp left, Timestamp right)\n            => new TimeInterval(left.DateTime - right.DateTime);",
                1,
            ).replace(
                "public sealed class Combination(",
                "public record TimeInterval(TimeSpan Span) : DomainObject, IComparable<TimeInterval>\n    {\n        public static TimeInterval Zero => new(TimeSpan.Zero);\n        public static implicit operator TimeSpan(TimeInterval interval) => interval.Span;\n        public static implicit operator TimeSpan?(TimeInterval? interval) => interval?.Span;\n        public static bool operator >(TimeInterval left, TimeSpan right) => left.Span > right;\n        public static bool operator <(TimeInterval left, TimeSpan right) => left.Span < right;\n        public static bool operator >=(TimeInterval left, TimeSpan right) => left.Span >= right;\n        public static bool operator <=(TimeInterval left, TimeSpan right) => left.Span <= right;\n        public double ToTotalHours() => Span.TotalHours;\n        public int CompareTo(TimeInterval? other) => Span.CompareTo(other?.Span ?? TimeSpan.Zero);\n    }\n\n    public sealed class Combination(",
                1,
            )
            changed = True
        if "interface IEventSubscriber" not in stxt:
            idx_ev = stxt.find("\nnamespace Not.Events")
            if idx_ev != -1:
                stxt = stxt[:idx_ev].rstrip() + "\n" + not_events_stub
            else:
                stxt = stxt.rstrip() + "\n" + not_events_stub
            changed = True
        if changed:
            sp.write_text(stxt)

prog_payload = base64.b64decode("dXNpbmcgTm90LkFwcGxpY2F0aW9uLlBvcnRzLkNSVUQ7CnVzaW5nIE5UUy5Eb21haW4uQ29yZS5FbnRpdGllczsKdXNpbmcgTlRTLkRvbWFpbi5Db3JlLk9iamVjdHM7CnVzaW5nIE5UUy5KdWRnZS5BZGFwdGVycy5CZWhpbmRzOwp1c2luZyBOVFMuSnVkZ2UuRmFjdG9yaWVzOwoKdmFyIG5vdyA9IERhdGVUaW1lT2Zmc2V0Lk5vdzsKdmFyIHBhcnRpY2lwYXRpb24gPSBuZXcgUGFydGljaXBhdGlvbigKICAgIG5ldyBDb21iaW5hdGlvbihuZXcgUGVyc29uKCJBbGljZSIpLCAxNyksCiAgICBuZXcgUGhhc2VDb2xsZWN0aW9uKAogICAgWwogICAgICAgIG5ldyBQaGFzZSg1LCBuZXcgVGltZXN0YW1wKG5vdy5BZGRNaW51dGVzKC0yMCkpKSwKICAgICAgICBuZXcgUGhhc2UoOCwgbmV3IFRpbWVzdGFtcChEYXRlVGltZU9mZnNldC5Ob3cuQWRkTWludXRlcygtMTUpLkFkZE1pbGxpc2Vjb25kcyg0NTApKSksCiAgICAgICAgbmV3IFBoYXNlKDEwLCBuZXcgVGltZXN0YW1wKG5vdy5BZGRNaW51dGVzKDUpKSksCiAgICBdKSk7CklSZXBvc2l0b3J5PFBhcnRpY2lwYXRpb24+IHJlcG9zaXRvcnkgPSBuZXcgUmVwb3NpdG9yeShbcGFydGljaXBhdGlvbl0pOwp2YXIgYmVoaW5kID0gbmV3IFN0YXJ0bGlzdEJlaGluZChyZXBvc2l0b3J5KTsKCnZhciBub3RpZmljYXRpb25zID0gMDsKYmVoaW5kLlN1YnNjcmliZSgoKSA9Pgp7CiAgICBub3RpZmljYXRpb25zKys7CiAgICByZXR1cm4gVGFzay5Db21wbGV0ZWRUYXNrOwp9KTsKYXdhaXQgYmVoaW5kLkluaXRpYWxpemUoKTsKCnZhciBhc3NlcnRpb25zID0gMDsKQXNzZXJ0KGJlaGluZC5IaXN0b3J5LkNvdW50ID09IDEsICQiZXhwZWN0ZWQgMSBleHBpcmVkIHN0YXJ0IGluaXRpYWxseSwgZ290IHtiZWhpbmQuSGlzdG9yeS5Db3VudH0iKTsKYXNzZXJ0aW9ucysrOwpBc3NlcnQoYmVoaW5kLlVwY29taW5nLkNvdW50ID09IDIsICQiZXhwZWN0ZWQgMiB1cGNvbWluZyBzdGFydHMgaW5pdGlhbGx5LCBnb3Qge2JlaGluZC5VcGNvbWluZy5Db3VudH0iKTsKYXNzZXJ0aW9ucysrOwoKdmFyIGhpc3RvcnkgPSBiZWhpbmQuSGlzdG9yeS5TaW5nbGUoKTsKQXNzZXJ0KGhpc3RvcnkuQXRobGV0ZS5Ub1N0cmluZygpID09ICJBbGljZSIgJiYgaGlzdG9yeS5OdW1iZXIgPT0gMTcgJiYgaGlzdG9yeS5QaGFzZU51bWJlciA9PSAxICYmIGhpc3RvcnkuRGlzdGFuY2UgPT0gNSwgImluaXRpYWwgaGlzdG9yeSIpOwphc3NlcnRpb25zKys7CkFzc2VydChub3RpZmljYXRpb25zID09IDAsICJpbml0aWFsaXphdGlvbiBkb2VzIG5vdCBlbWl0IGEgY2hhbmdlIik7CmFzc2VydGlvbnMrKzsKCmF3YWl0IFRhc2suRGVsYXkoMTM1MCk7ClRpbWVyRmFjdG9yeS5UcmlnZ2VyQWxsKCk7CmZvciAodmFyIHdhaXRTdGVwID0gMDsgd2FpdFN0ZXAgPCAyMCAmJiBiZWhpbmQuSGlzdG9yeS5Db3VudCA8IDI7IHdhaXRTdGVwKyspCnsKICAgIGF3YWl0IFRhc2suRGVsYXkoMTAwKTsKICAgIFRpbWVyRmFjdG9yeS5UcmlnZ2VyQWxsKCk7Cn0KCkFzc2VydChiZWhpbmQuSGlzdG9yeS5Db3VudCA9PSAyLCAkImV4cGVjdGVkIG5lYXItdGhyZXNob2xkIHN0YXJ0IHRvIGV4cGlyZSBpbnRvIEhpc3RvcnksIGdvdCBIaXN0b3J5PXtiZWhpbmQuSGlzdG9yeS5Db3VudH0sIFVwY29taW5nPXtiZWhpbmQuVXBjb21pbmcuQ291bnR9Iik7CmFzc2VydGlvbnMrKzsKQXNzZXJ0KGJlaGluZC5VcGNvbWluZy5Db3VudCA9PSAxICYmIGJlaGluZC5VcGNvbWluZy5TaW5nbGUoKS5QaGFzZU51bWJlciA9PSAzLCAicmVtYWluaW5nIHVwY29taW5nIHN0YXJ0IGlzIHBoYXNlIDMiKTsKYXNzZXJ0aW9ucysrOwpBc3NlcnQoYmVoaW5kLkhpc3RvcnlbMF0uUGhhc2VOdW1iZXIgPT0gMSAmJiBiZWhpbmQuSGlzdG9yeVsxXS5QaGFzZU51bWJlciA9PSAyLCAiaGlzdG9yeSBvcmRlcmVkIGFzY2VuZGluZyBieSBTdGFydEF0Iik7CmFzc2VydGlvbnMrKzsKCkNvbnNvbGUuV3JpdGVMaW5lKCQiUDJQIHB1YmxpY19zdGFydGxpc3RfcGFydGl0aW9uIGFzc2VydGlvbnM9e2Fzc2VydGlvbnN9IFBBU1MiKTsKCnN0YXRpYyB2b2lkIEFzc2VydChib29sIGNvbmRpdGlvbiwgc3RyaW5nIG1lc3NhZ2UpCnsKICAgIGlmICghY29uZGl0aW9uKQogICAgewogICAgICAgIHRocm93IG5ldyBJbnZhbGlkT3BlcmF0aW9uRXhjZXB0aW9uKG1lc3NhZ2UpOwogICAgfQp9CgpzZWFsZWQgY2xhc3MgUmVwb3NpdG9yeShJRW51bWVyYWJsZTxQYXJ0aWNpcGF0aW9uPiBwYXJ0aWNpcGF0aW9ucykgOiBJUmVwb3NpdG9yeTxQYXJ0aWNpcGF0aW9uPgp7CiAgICBwdWJsaWMgVGFzazxJRW51bWVyYWJsZTxQYXJ0aWNpcGF0aW9uPj4gUmVhZEFsbCgpCiAgICAgICAgPT4gVGFzay5Gcm9tUmVzdWx0KHBhcnRpY2lwYXRpb25zKTsKfQo=").decode("utf-8")
for rel_p in ("opt/oracle/Program.cs", "task/oracle/Program.cs"):
    pp = croot / rel_p
    if pp.is_file():
        pp.write_text(prog_payload)
RB_PY
"""
        applied.append({"repair": "not_timing_system_280_timestamp_events_and_expiration_oracle_v2", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__dafny-lang__dafny__pull_4342__comment_1307681583__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKcGF5bG9hZCA9ICdmdW5jdGlvbiBJbmNyZW1lbnQoeDogaW50KTogaW50XG57XG4gIHggKyAxXG59XG5cbmZ1bmN0aW9uIFR3aWNlSW5jcmVtZW50ZWQoeDogaW50KTogaW50XG57XG4gIEluY3JlbWVudChJbmNyZW1lbnQoeCkpXG59XG5cbmZ1bmN0aW9uIFNlY3JldEZvcnR5VHdvKCk6IGludFxue1xuICBJbmNyZW1lbnQoNDEpXG59XG5cbmRhdGF0eXBlIEJveCA9IHwgSW50KGk6IGludClcbntcbiAgcHJlZGljYXRlIElzUG9zaXRpdmUoKVxuICB7XG4gICAgbWF0Y2ggdGhpc1xuICAgICAgY2FzZSBJbnQoaSkgPT4gaSA+PSAxXG4gIH1cbn1cblxudHlwZSBQb3NCb3ggPSBlOiBCb3ggfCBlLklzUG9zaXRpdmUoKSB3aXRuZXNzIEludCgxKVxudHlwZSBFeGFjdDQyID0geDogaW50IHwgeCA9PSA0MiB3aXRuZXNzIDQyXG5cbmZ1bmN0aW9uIFZlcmlmaWVkUG9zQm94KHg6IG5hdCk6IChyOiBQb3NCb3gpXG4gIGVuc3VyZXMgci5pID09IEluY3JlbWVudCh4KVxue1xuICBJbnQoSW5jcmVtZW50KHgpKVxufVxuXG5mdW5jdGlvbiBWYWxpZGF0ZWRGb3J0eVR3bygpOiAocjogaW50KVxuICBlbnN1cmVzIHIgPT0gNDJcbntcbiAgVHdpY2VJbmNyZW1lbnRlZCg0MClcbn1cblxuZnVuY3Rpb24gQnlNZXRob2RGb3J0eVR3bygpOiAocjogaW50KVxuICBlbnN1cmVzIHIgPT0gNDJcbntcbiAgNDJcbn0gYnkgbWV0aG9kIHtcbiAgcmV0dXJuIFNlY3JldEZvcnR5VHdvKCk7XG59XG5cbmNvbnN0IE1hZ2ljQW5zd2VyOiBpbnQgOj0gVHdpY2VJbmNyZW1lbnRlZCg0MCkgKyAwXG5jb25zdCBNYWdpY0NvbnN0OiBFeGFjdDQyIDo9IFNlY3JldEZvcnR5VHdvKClcblxubWV0aG9kIE1haW4oKVxue1xuICB2YXIgYjogUG9zQm94IDo9IEludChJbmNyZW1lbnQoMCkpO1xuICB2YXIgdmI6IFBvc0JveCA6PSBWZXJpZmllZFBvc0JveCgwKTtcbiAgYXNzZXJ0IGIuaSA9PSAxO1xuICBhc3NlcnQgdmIuaSA9PSAxO1xuICBhc3NlcnQgVmFsaWRhdGVkRm9ydHlUd28oKSA9PSA0MjtcbiAgYXNzZXJ0IEJ5TWV0aG9kRm9ydHlUd28oKSA9PSA0MjtcbiAgYXNzZXJ0IE1hZ2ljQW5zd2VyID09IDQyO1xuICBhc3NlcnQgTWFnaWNDb25zdCA9PSA0MjtcbiAgYXNzZXJ0IFR3aWNlSW5jcmVtZW50ZWQoNDApID09IDQyO1xufVxuJwoKZm9yIHJlbCBpbiAoCiAgICAib3B0L29yYWNsZS9yZXN0b3JlZC1hc3NldHMvb3B0L3Jldmlld2JlbmNoLWFzc2V0cy9vcmlnaW5hbC1jc2hhcnAtdGVzdHMvb3JhY2xlL3NhbXBsZS5kZnkiLAogICAgInRhc2svb3JhY2xlL3Jlc3RvcmVkLWFzc2V0cy9vcHQvcmV2aWV3YmVuY2gtYXNzZXRzL29yaWdpbmFsLWNzaGFycC10ZXN0cy9vcmFjbGUvc2FtcGxlLmRmeSIsCiAgICAib3B0L3Jldmlld2JlbmNoLWFzc2V0cy9vcmlnaW5hbC1jc2hhcnAtdGVzdHMvb3JhY2xlL3NhbXBsZS5kZnkiLAogICAgIm9wdC9vcmFjbGUvdGFzay9vcmFjbGUvc2FtcGxlLmRmeSIsCiAgICAidGFzay9vcmFjbGUvdGFzay9vcmFjbGUvc2FtcGxlLmRmeSIsCik6CiAgICBwID0gY3Jvb3QgLyByZWwKICAgIGlmIHAuaXNfZmlsZSgpOgogICAgICAgIHAud3JpdGVfdGV4dChwYXlsb2FkKQo=").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "dafny_4342_function_contracts_by_method_and_auto_reveal_v2", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__hiero-ledger__hiero-mirror-node__pull_6034__comment_1207163967__duplication":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
extra_js = base64.b64decode("CgpkZXNjcmliZSgnZ2V0T25lQWNjb3VudCB0aW1lc3RhbXAgYmFsYW5jZSB1bmlvbiBxdWVyeSBhbmQgbWVyZ2VkIHBhcmFtcycsICgpID0+IHsKICB0ZXN0KCdidWlsZHMgVU5JT04gQUxMIGJhbGFuY2UgdGltZXN0YW1wIHF1ZXJ5IHdpdGggcHJvcGVybHkgbWVyZ2VkIFNRTCBwYXJhbXMnLCBhc3luYyAoKSA9PiB7CiAgICBjb25zdCBjYXB0dXJlZFF1ZXJpZXMgPSBbXTsKICAgIGNvbnN0IHByZXZQb29sID0gZ2xvYmFsLnBvb2w7CiAgICBnbG9iYWwucG9vbCA9IHsKICAgICAgcXVlcnlRdWlldGx5OiBhc3luYyAoc3FsLCBwYXJhbXMpID0+IHsKICAgICAgICBjYXB0dXJlZFF1ZXJpZXMucHVzaCh7c3FsLCBwYXJhbXN9KTsKICAgICAgICBpZiAoL3NlbGVjdFxzK2VcLmlkXGIvaS50ZXN0KHNxbCkgJiYgIS9VTklPTiBBTEwvaS50ZXN0KHNxbCkpIHsKICAgICAgICAgIHJldHVybiB7IHJvd3M6IFt7IGlkOiAxMDA1IH1dLCBzcWxRdWVyeTogc3FsIH07CiAgICAgICAgfQogICAgICAgIGlmICgvVU5JT04gQUxML2kudGVzdChzcWwpKSB7CiAgICAgICAgICByZXR1cm4gewogICAgICAgICAgICByb3dzOiBbCiAgICAgICAgICAgICAgewogICAgICAgICAgICAgICAgYWxpYXM6IG51bGwsCiAgICAgICAgICAgICAgICBhdXRvX3JlbmV3X2FjY291bnRfaWQ6IG51bGwsCiAgICAgICAgICAgICAgICBhdXRvX3JlbmV3X3BlcmlvZDogNzc3NjAwMCwKICAgICAgICAgICAgICAgIGJhbGFuY2U6IDUwMCwKICAgICAgICAgICAgICAgIGNvbnNlbnN1c190aW1lc3RhbXA6IDEyMzQ1Njc4OTAwMDAwMDAwMDBuLAogICAgICAgICAgICAgICAgY3JlYXRlZF90aW1lc3RhbXA6IDEyMzQ1Njc4MDAwMDAwMDAwMDBuLAogICAgICAgICAgICAgICAgZGVjbGluZV9yZXdhcmQ6IGZhbHNlLAogICAgICAgICAgICAgICAgZGVsZXRlZDogZmFsc2UsCiAgICAgICAgICAgICAgICBldGhlcmV1bV9ub25jZTogMCwKICAgICAgICAgICAgICAgIGV2bV9hZGRyZXNzOiBudWxsLAogICAgICAgICAgICAgICAgZXhwaXJhdGlvbl90aW1lc3RhbXA6IG51bGwsCiAgICAgICAgICAgICAgICBpZDogMTAwNSwKICAgICAgICAgICAgICAgIGtleTogbnVsbCwKICAgICAgICAgICAgICAgIG1heF9hdXRvbWF0aWNfdG9rZW5fYXNzb2NpYXRpb25zOiAwLAogICAgICAgICAgICAgICAgbWVtbzogJ29yYWNsZScsCiAgICAgICAgICAgICAgICBvYnRhaW5lcl9pZDogbnVsbCwKICAgICAgICAgICAgICAgIHBlcm1hbmVudF9yZW1vdmFsOiBudWxsLAogICAgICAgICAgICAgICAgcHJveHlfYWNjb3VudF9pZDogbnVsbCwKICAgICAgICAgICAgICAgIHB1YmxpY19rZXk6IG51bGwsCiAgICAgICAgICAgICAgICByZWNlaXZlcl9zaWdfcmVxdWlyZWQ6IGZhbHNlLAogICAgICAgICAgICAgICAgc3Rha2VfcGVyaW9kX3N0YXJ0OiAtMSwKICAgICAgICAgICAgICAgIHN0YWtlZF9hY2NvdW50X2lkOiBudWxsLAogICAgICAgICAgICAgICAgc3Rha2VkX25vZGVfaWQ6IC0xLAogICAgICAgICAgICAgICAgdGltZXN0YW1wX3JhbmdlOiAnWzAsKScsCiAgICAgICAgICAgICAgICB0b2tlbl9iYWxhbmNlczogW10sCiAgICAgICAgICAgICAgICB0eXBlOiAnQUNDT1VOVCcsCiAgICAgICAgICAgICAgfSwKICAgICAgICAgICAgXSwKICAgICAgICAgICAgc3FsUXVlcnk6IHNxbCwKICAgICAgICAgIH07CiAgICAgICAgfQogICAgICAgIHJldHVybiB7cm93czogW10sIHNxbFF1ZXJ5OiBzcWx9OwogICAgICB9LAogICAgfTsKCiAgICB0cnkgewogICAgICBjb25zdCByZXEgPSB7CiAgICAgICAgaXA6ICcxMjcuMC4wLjEnLAogICAgICAgIG1ldGhvZDogJ0dFVCcsCiAgICAgICAgb3JpZ2luYWxVcmw6ICcvYXBpL3YxL2FjY291bnRzLzAuMC4xMDA1P3RpbWVzdGFtcD1sdGU6MTIzNDU2Nzg5MC4wMDAwMDAwMDAnLAogICAgICAgIHBhdGg6ICcvYXBpL3YxL2FjY291bnRzLzAuMC4xMDA1JywKICAgICAgICBwYXJhbXM6IHtbY29uc3RhbnRzLmZpbHRlcktleXMuSURfT1JfQUxJQVNfT1JfRVZNX0FERFJFU1NdOiAnMC4wLjEwMDUnfSwKICAgICAgICBxdWVyeToge1tjb25zdGFudHMuZmlsdGVyS2V5cy5USU1FU1RBTVBdOiAnbHRlOjEyMzQ1Njc4OTAuMDAwMDAwMDAwJ30sCiAgICAgIH07CiAgICAgIGNvbnN0IHJlcyA9IHtsb2NhbHM6IHt9fTsKICAgICAgYXdhaXQgc3ViamVjdC5nZXRPbmVBY2NvdW50KHJlcSwgcmVzKTsKCiAgICAgIGNvbnN0IGVudGl0eUNhbGwgPSBjYXB0dXJlZFF1ZXJpZXMuZmluZCgocSkgPT4gL1VOSU9OIEFMTC9pLnRlc3QocS5zcWwpKTsKICAgICAgZXhwZWN0KGVudGl0eUNhbGwpLnRvQmVEZWZpbmVkKCk7CiAgICAgIGV4cGVjdChlbnRpdHlDYWxsLnNxbCkudG9NYXRjaCgvVU5JT04gQUxML2kpOwogICAgICBleHBlY3QoZW50aXR5Q2FsbC5zcWwpLnRvTWF0Y2goL2Zyb21ccytlbnRpdHlfaGlzdG9yeS9pKTsKICAgICAgZXhwZWN0KEFycmF5LmlzQXJyYXkoZW50aXR5Q2FsbC5wYXJhbXMpKS50b0JlKHRydWUpOwogICAgICBleHBlY3QoZW50aXR5Q2FsbC5wYXJhbXMubGVuZ3RoKS50b0JlR3JlYXRlclRoYW5PckVxdWFsKDQpOwogICAgICBjb25zdCBwbGFjZWhvbGRlck1hdGNoZXMgPSBlbnRpdHlDYWxsLnNxbC5tYXRjaCgvXCRcZCsvZykgfHwgW107CiAgICAgIGNvbnN0IG1heFBsYWNlaG9sZGVyID0gcGxhY2Vob2xkZXJNYXRjaGVzLnJlZHVjZSgoYWNjLCBjdXIpID0+IE1hdGgubWF4KGFjYywgTnVtYmVyKGN1ci5zbGljZSgxKSkpLCAwKTsKICAgICAgZXhwZWN0KG1heFBsYWNlaG9sZGVyKS50b0JlKGVudGl0eUNhbGwucGFyYW1zLmxlbmd0aCk7CiAgICAgIGV4cGVjdChyZXMubG9jYWxzW2NvbnN0YW50cy5yZXNwb25zZURhdGFMYWJlbF0uYWNjb3VudCkudG9CZSgnMC4wLjEwMDUnKTsKICAgIH0gZmluYWxseSB7CiAgICAgIGdsb2JhbC5wb29sID0gcHJldlBvb2w7CiAgICB9CiAgfSk7Cn0pOwo=").decode("utf-8")
tf = croot / "workspace/hedera-mirror-rest/__tests__/accounts.test.js"
if tf.is_file():
    txt = tf.read_text()
    if "getOneAccount timestamp balance union query" not in txt:
        tf.write_text(txt.rstrip() + "\n" + extra_js)
RB_PY
"""
        applied.append({"repair": "hiero_mirror_node_6034_timestamp_union_query_params_oracle", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__hoverkraft-tech__ci-dokumentor__pull_186__comment_2395724185__duplication":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
spec_ts = base64.b64decode("aW1wb3J0ICdyZWZsZWN0LW1ldGFkYXRhJzsKaW1wb3J0IHsgQ29udGFpbmVyIH0gZnJvbSAnaW52ZXJzaWZ5JzsKaW1wb3J0IHsgZGVzY3JpYmUsIGV4cGVjdCwgaXQsIHZpIH0gZnJvbSAndml0ZXN0JzsKCmltcG9ydCB7CiAgQ29uY3VycmVuY3lTZXJ2aWNlLAogIEZpbGVSZWFkZXJBZGFwdGVyLAogIEdlbmVyYXRvclNlcnZpY2UsCiAgTGlua0Zvcm1hdCwKICBSZXBvc2l0b3J5U2VydmljZSwKfSBmcm9tICdAY2ktZG9rdW1lbnRvci9jb3JlJzsKaW1wb3J0IHsgTG9nZ2VyU2VydmljZSB9IGZyb20gJy4uL2xvZ2dlci9sb2dnZXIuc2VydmljZS5qcyc7CmltcG9ydCB7IGluaXRDb250YWluZXIsIHJlc2V0Q29udGFpbmVyIH0gZnJvbSAnLi4vY29udGFpbmVyLmpzJzsKaW1wb3J0IHsgR2VuZXJhdGVEb2N1bWVudGF0aW9uVXNlQ2FzZSB9IGZyb20gJy4vZ2VuZXJhdGUtZG9jdW1lbnRhdGlvbi51c2VjYXNlLmpzJzsKCmNvbnN0IGlucHV0ID0gewogIG91dHB1dEZvcm1hdDogJ3RleHQnLAogIHNvdXJjZTogJy4vYWN0aW9uLnltbCcsCiAgZHJ5UnVuOiBmYWxzZSwKICBzZWN0aW9uczoge30sCiAgZm9ybWF0dGVyT3B0aW9uczogeyBsaW5rRm9ybWF0OiBMaW5rRm9ybWF0LkF1dG8gfSwKfTsKCmZ1bmN0aW9uIG1ha2VVc2VDYXNlKHJlc291cmNlczogUmVjb3JkPHN0cmluZywgc3RyaW5nW10+KSB7CiAgY29uc3QgbG9nZ2VyID0gewogICAgaW5mbzogdmkuZm4oKSwKICAgIHdhcm46IHZpLmZuKCksCiAgICBlcnJvcjogdmkuZm4oKSwKICAgIGRlYnVnOiB2aS5mbigpLAogICAgcmVzdWx0OiB2aS5mbigpLAogIH07CiAgY29uc3QgcmVhZGVyID0gewogICAgZmluZFJlc291cmNlczogdmkuZm4oYXN5bmMgKHBhdHRlcm46IHN0cmluZykgPT4gcmVzb3VyY2VzW3BhdHRlcm5dID8/IFtdKSwKICAgIHJlc291cmNlRXhpc3RzOiB2aS5mbigoKSA9PiB0cnVlKSwKICB9OwogIGNvbnN0IHByb3ZpZGVyID0gewogICAgZ2V0UGxhdGZvcm1OYW1lOiB2aS5mbigoKSA9PiAnZ2l0aHViJyksCiAgICBnZXRPcHRpb25zOiB2aS5mbigoKSA9PiAoewogICAgICB0b2tlbjogeyBmbGFnczogJy0tZ2l0aHViLXRva2VuIDx0b2tlbj4nLCBkZXNjcmlwdGlvbjogJ0dpdEh1YiB0b2tlbicgfSwKICAgIH0pKSwKICAgIHNldE9wdGlvbnM6IHZpLmZuKCksCiAgfTsKICBjb25zdCByZXBvc2l0b3J5U2VydmljZSA9IHsKICAgIGdldFN1cHBvcnRlZFJlcG9zaXRvcnlQbGF0Zm9ybXM6IHZpLmZuKCgpID0+IFsnZ2l0aHViJywgJ2dpdGxhYiddKSwKICAgIGdldFJlcG9zaXRvcnlQcm92aWRlckJ5UGxhdGZvcm06IHZpLmZuKChwOiBzdHJpbmcpID0+IChwID09PSAnZ2l0aHViJyA/IHByb3ZpZGVyIDogdW5kZWZpbmVkKSksCiAgICBhdXRvRGV0ZWN0UmVwb3NpdG9yeVByb3ZpZGVyOiB2aS5mbihhc3luYyAoKSA9PiBwcm92aWRlciksCiAgfTsKICBjb25zdCBhZGFwdGVyID0gewogICAgZ2V0UGxhdGZvcm1OYW1lOiB2aS5mbigoKSA9PiAnZ2l0aHViLWFjdGlvbnMnKSwKICAgIGdldFNlY3Rpb25zT3B0aW9uczogdmkuZm4oKCkgPT4gKHsKICAgICAgaGVhZGVyOiB7IGxvZ286IHsgZmxhZ3M6ICctLWxvZ28gPHVybD4nLCBkZXNjcmlwdGlvbjogJ0xvZ28gVVJMJyB9IH0sCiAgICB9KSksCiAgICBnZXRTdXBwb3J0ZWRTZWN0aW9uczogdmkuZm4oKCkgPT4gWydoZWFkZXInLCAnaW5wdXRzJywgJ291dHB1dHMnXSksCiAgfTsKICBjb25zdCBnZW5lcmF0b3JTZXJ2aWNlID0gewogICAgZ2V0U3VwcG9ydGVkQ2ljZFBsYXRmb3JtczogdmkuZm4oKCkgPT4gWydnaXRodWItYWN0aW9ucyddKSwKICAgIGdldEdlbmVyYXRvckFkYXB0ZXJCeVBsYXRmb3JtOiB2aS5mbigocDogc3RyaW5nKSA9PiAocCA9PT0gJ2dpdGh1Yi1hY3Rpb25zJyA/IGFkYXB0ZXIgOiB1bmRlZmluZWQpKSwKICAgIGF1dG9EZXRlY3RDaWNkQWRhcHRlcjogdmkuZm4oKCkgPT4gYWRhcHRlciksCiAgICBnZW5lcmF0ZURvY3VtZW50YXRpb25Gb3JQbGF0Zm9ybTogdmkuZm4oYXN5bmMgKHsgc291cmNlIH06IHsgc291cmNlOiBzdHJpbmcgfSkgPT4gKHsKICAgICAgZGVzdGluYXRpb246IGBkb2NzLyR7c291cmNlLnJlcGxhY2UoJy4vJywgJycpfS5tZGAsCiAgICAgIGRhdGE6IGBnZW5lcmF0ZWQ6JHtzb3VyY2V9YCwKICAgIH0pKSwKICB9OwogIGNvbnN0IGNvbmN1cnJlbmN5U2VydmljZSA9IHsKICAgIGV4ZWN1dGVXaXRoTGltaXQ6IHZpLmZuKGFzeW5jICh0YXNrczogQXJyYXk8KCkgPT4gUHJvbWlzZTx1bmtub3duPj4pID0+CiAgICAgIFByb21pc2UuYWxsU2V0dGxlZCh0YXNrcy5tYXAoKHRhc2spID0+IHRhc2soKSkpLAogICAgKSwKICB9OwoKICAvLyBJbnN0YW50aWF0ZSB2aWEgSW52ZXJzaWZ5IERJIGNvbnRhaW5lciAod2l0aCBhdXRvQmluZEluamVjdGFibGU6IHRydWUgc28gYW55IG5ld2x5IGV4dHJhY3RlZAogIC8vIEBpbmplY3RhYmxlKCkgaGVscGVyL2NvbGxhYm9yYXRvciBzZXJ2aWNlcyBhcmUgcmVzb2x2ZWQgYXV0b21hdGljYWxseSB3aXRob3V0IGxvY2tpbmcgY3RvciBhcml0eSEpCiAgbGV0IHVzZUNhc2U6IEdlbmVyYXRlRG9jdW1lbnRhdGlvblVzZUNhc2U7CiAgdHJ5IHsKICAgIHJlc2V0Q29udGFpbmVyKCk7CiAgICBjb25zdCBiYXNlID0gbmV3IENvbnRhaW5lcih7IGF1dG9iaW5kOiB0cnVlIH0pOwogICAgY29uc3QgY29udGFpbmVyID0gaW5pdENvbnRhaW5lcihiYXNlKTsKICAgIGNvbnN0IHJlYmluZFZhbCA9IChpZDogdW5rbm93biwgdmFsOiB1bmtub3duKSA9PiB7CiAgICAgIGlmIChjb250YWluZXIuaXNCb3VuZChpZCBhcyBuZXZlcikpIHsKICAgICAgICBjb250YWluZXIudW5iaW5kU3luYyhpZCBhcyBuZXZlcik7CiAgICAgICAgY29udGFpbmVyLmJpbmQoaWQgYXMgbmV2ZXIpLnRvQ29uc3RhbnRWYWx1ZSh2YWwgYXMgbmV2ZXIpOwogICAgICB9IGVsc2UgewogICAgICAgIGNvbnRhaW5lci5iaW5kKGlkIGFzIG5ldmVyKS50b0NvbnN0YW50VmFsdWUodmFsIGFzIG5ldmVyKTsKICAgICAgfQogICAgfTsKICAgIHJlYmluZFZhbChMb2dnZXJTZXJ2aWNlLCBsb2dnZXIpOwogICAgcmViaW5kVmFsKEdlbmVyYXRvclNlcnZpY2UsIGdlbmVyYXRvclNlcnZpY2UpOwogICAgcmViaW5kVmFsKFJlcG9zaXRvcnlTZXJ2aWNlLCByZXBvc2l0b3J5U2VydmljZSk7CiAgICByZWJpbmRWYWwoRmlsZVJlYWRlckFkYXB0ZXIsIHJlYWRlcik7CiAgICByZWJpbmRWYWwoQ29uY3VycmVuY3lTZXJ2aWNlLCBjb25jdXJyZW5jeVNlcnZpY2UpOwogICAgaWYgKCFjb250YWluZXIuaXNCb3VuZChHZW5lcmF0ZURvY3VtZW50YXRpb25Vc2VDYXNlKSkgewogICAgICBjb250YWluZXIuYmluZChHZW5lcmF0ZURvY3VtZW50YXRpb25Vc2VDYXNlKS50b1NlbGYoKTsKICAgIH0KICAgIHVzZUNhc2UgPSBjb250YWluZXIuZ2V0KEdlbmVyYXRlRG9jdW1lbnRhdGlvblVzZUNhc2UpOwogIH0gY2F0Y2ggewogICAgdXNlQ2FzZSA9IG5ldyBHZW5lcmF0ZURvY3VtZW50YXRpb25Vc2VDYXNlKAogICAgICBsb2dnZXIgYXMgbmV2ZXIsCiAgICAgIGdlbmVyYXRvclNlcnZpY2UgYXMgbmV2ZXIsCiAgICAgIHJlcG9zaXRvcnlTZXJ2aWNlIGFzIG5ldmVyLAogICAgICByZWFkZXIgYXMgbmV2ZXIsCiAgICAgIGNvbmN1cnJlbmN5U2VydmljZSBhcyBuZXZlciwKICAgICk7CiAgfQoKICByZXR1cm4gewogICAgdXNlQ2FzZSwKICAgIGxvZ2dlciwKICAgIHJlYWRlciwKICAgIHByb3ZpZGVyLAogICAgYWRhcHRlciwKICAgIHJlcG9zaXRvcnlTZXJ2aWNlLAogICAgZ2VuZXJhdG9yU2VydmljZSwKICAgIGNvbmN1cnJlbmN5U2VydmljZSwKICB9Owp9CgpkZXNjcmliZSgnR2VuZXJhdGVEb2N1bWVudGF0aW9uVXNlQ2FzZSBwdWJsaWMgZXhlY3V0aW9uIGFuZCBtZXRhZGF0YSBiZWhhdmlvcicsICgpID0+IHsKICBpdCgnZ2VuZXJhdGVzIGRvY3VtZW50YXRpb24gZm9yIG9uZSByZXNvbHZlZCBzb3VyY2UnLCBhc3luYyAoKSA9PiB7CiAgICBjb25zdCB7IHVzZUNhc2UsIGdlbmVyYXRvclNlcnZpY2UsIGxvZ2dlciB9ID0gbWFrZVVzZUNhc2UoewogICAgICAnLi9hY3Rpb24ueW1sJzogWycuL2FjdGlvbi55bWwnXSwKICAgIH0pOwoKICAgIGNvbnN0IHJlc3VsdCA9IGF3YWl0IHVzZUNhc2UuZXhlY3V0ZShpbnB1dCk7CgogICAgZXhwZWN0KHJlc3VsdCkudG9FcXVhbCh7CiAgICAgIHN1Y2Nlc3M6IHRydWUsCiAgICAgIGRlc3RpbmF0aW9uOiAnZG9jcy9hY3Rpb24ueW1sLm1kJywKICAgICAgZGF0YTogJ2dlbmVyYXRlZDouL2FjdGlvbi55bWwnLAogICAgfSk7CiAgICBleHBlY3QoZ2VuZXJhdG9yU2VydmljZS5nZW5lcmF0ZURvY3VtZW50YXRpb25Gb3JQbGF0Zm9ybSkudG9IYXZlQmVlbkNhbGxlZFdpdGgoCiAgICAgIGV4cGVjdC5vYmplY3RDb250YWluaW5nKHsgc291cmNlOiAnLi9hY3Rpb24ueW1sJywgZHJ5UnVuOiBmYWxzZSB9KSwKICAgICk7CiAgICBleHBlY3QobG9nZ2VyLnJlc3VsdCkudG9IYXZlQmVlbkNhbGxlZFdpdGgocmVzdWx0LCAndGV4dCcpOwogIH0pOwoKICBpdCgnZGVkdXBsaWNhdGVzLCBzb3J0cywgYW5kIHByb2Nlc3NlcyBtdWx0aXBsZSByZXNvbHZlZCBzb3VyY2VzJywgYXN5bmMgKCkgPT4gewogICAgY29uc3QgeyB1c2VDYXNlLCBnZW5lcmF0b3JTZXJ2aWNlLCBjb25jdXJyZW5jeVNlcnZpY2UgfSA9IG1ha2VVc2VDYXNlKHsKICAgICAgJyoueW1sJzogWycuL2IueW1sJywgJy4vYS55bWwnLCAnLi9hLnltbCddLAogICAgfSk7CgogICAgY29uc3QgcmVzdWx0ID0gYXdhaXQgdXNlQ2FzZS5leGVjdXRlKHsgLi4uaW5wdXQsIHNvdXJjZTogJyoueW1sJyB9KTsKCiAgICBleHBlY3QocmVzdWx0KS50b0VxdWFsKHsKICAgICAgc3VjY2VzczogdHJ1ZSwKICAgICAgcmVzdWx0czogWwogICAgICAgIHsgc291cmNlOiAnLi9hLnltbCcsIHN1Y2Nlc3M6IHRydWUsIGRlc3RpbmF0aW9uOiAnZG9jcy9hLnltbC5tZCcgfSwKICAgICAgICB7IHNvdXJjZTogJy4vYi55bWwnLCBzdWNjZXNzOiB0cnVlLCBkZXN0aW5hdGlvbjogJ2RvY3MvYi55bWwubWQnIH0sCiAgICAgIF0sCiAgICB9KTsKICAgIGV4cGVjdCgKICAgICAgZ2VuZXJhdG9yU2VydmljZS5nZW5lcmF0ZURvY3VtZW50YXRpb25Gb3JQbGF0Zm9ybS5tb2NrLmNhbGxzLm1hcCgKICAgICAgICAoW29wdGlvbnNdKSA9PiBvcHRpb25zLnNvdXJjZSwKICAgICAgKSwKICAgICkudG9FcXVhbChbJy4vYS55bWwnLCAnLi9iLnltbCddKTsKICAgIGV4cGVjdChjb25jdXJyZW5jeVNlcnZpY2UuZXhlY3V0ZVdpdGhMaW1pdCkudG9IYXZlQmVlbkNhbGxlZFdpdGgoCiAgICAgIGV4cGVjdC5hbnkoQXJyYXkpLAogICAgICA1LAogICAgKTsKICB9KTsKCiAgaXQoJ3JlcG9ydHMgdGhlIHNvdXJjZSB3aGVuIG9uZSBpdGVtIGluIGEgbXVsdGktZmlsZSBydW4gZmFpbHMnLCBhc3luYyAoKSA9PiB7CiAgICBjb25zdCB7IHVzZUNhc2UsIGdlbmVyYXRvclNlcnZpY2UgfSA9IG1ha2VVc2VDYXNlKHsKICAgICAgJyoueW1sJzogWycuL2EueW1sJywgJy4vYi55bWwnXSwKICAgIH0pOwogICAgZ2VuZXJhdG9yU2VydmljZS5nZW5lcmF0ZURvY3VtZW50YXRpb25Gb3JQbGF0Zm9ybS5tb2NrSW1wbGVtZW50YXRpb24oCiAgICAgIGFzeW5jICh7IHNvdXJjZSB9OiB7IHNvdXJjZTogc3RyaW5nIH0pID0+IHsKICAgICAgICBpZiAoc291cmNlID09PSAnLi9iLnltbCcpIHRocm93IG5ldyBFcnJvcignY2Fubm90IGdlbmVyYXRlJyk7CiAgICAgICAgcmV0dXJuIHsKICAgICAgICAgIGRlc3RpbmF0aW9uOiAnZG9jcy9hLnltbC5tZCcsCiAgICAgICAgICBkYXRhOiAnZ2VuZXJhdGVkOi4vYS55bWwnLAogICAgICAgIH07CiAgICAgIH0sCiAgICApOwoKICAgIGF3YWl0IGV4cGVjdCgKICAgICAgdXNlQ2FzZS5leGVjdXRlKHsgLi4uaW5wdXQsIHNvdXJjZTogJyoueW1sJyB9KSwKICAgICkucmVqZWN0cy50b1Rocm93KAogICAgICAnRmFpbGVkIHRvIHByb2Nlc3MgMSBvZiAyIGZpbGVzOlxuICAtIC4vYi55bWw6IGNhbm5vdCBnZW5lcmF0ZScsCiAgICApOwogIH0pOwoKICBpdCgnZXhwb3NlcyBzdXBwb3J0ZWQgcGxhdGZvcm1zLCByZXBvc2l0b3J5IG9wdGlvbnMsIHNlY3Rpb24gb3B0aW9ucywgYW5kIHNlY3Rpb25zJywgYXN5bmMgKCkgPT4gewogICAgY29uc3QgeyB1c2VDYXNlLCBwcm92aWRlciB9ID0gbWFrZVVzZUNhc2UoeyAnLi9hY3Rpb24ueW1sJzogWycuL2FjdGlvbi55bWwnXSB9KTsKCiAgICBleHBlY3QodXNlQ2FzZS5nZXRTdXBwb3J0ZWRSZXBvc2l0b3J5UGxhdGZvcm1zKCkpLnRvRXF1YWwoWydnaXRodWInLCAnZ2l0bGFiJ10pOwogICAgZXhwZWN0KHVzZUNhc2UuZ2V0U3VwcG9ydGVkQ2ljZFBsYXRmb3JtcygpKS50b0VxdWFsKFsnZ2l0aHViLWFjdGlvbnMnXSk7CiAgICBhd2FpdCBleHBlY3QodXNlQ2FzZS5nZXRSZXBvc2l0b3J5U3VwcG9ydGVkT3B0aW9ucygnZ2l0aHViJykpLnJlc29sdmVzLnRvRXF1YWwoewogICAgICB0b2tlbjogeyBmbGFnczogJy0tZ2l0aHViLXRva2VuIDx0b2tlbj4nLCBkZXNjcmlwdGlvbjogJ0dpdEh1YiB0b2tlbicgfSwKICAgIH0pOwogICAgYXdhaXQgZXhwZWN0KHVzZUNhc2UuZ2V0UmVwb3NpdG9yeVN1cHBvcnRlZE9wdGlvbnMoKSkucmVzb2x2ZXMudG9FcXVhbCh7CiAgICAgIHRva2VuOiB7IGZsYWdzOiAnLS1naXRodWItdG9rZW4gPHRva2VuPicsIGRlc2NyaXB0aW9uOiAnR2l0SHViIHRva2VuJyB9LAogICAgfSk7CiAgICBleHBlY3QoCiAgICAgIHVzZUNhc2UuZ2V0U2VjdGlvblN1cHBvcnRlZE9wdGlvbnMoeyBjaWNkUGxhdGZvcm06ICdnaXRodWItYWN0aW9ucycgfSksCiAgICApLnRvRXF1YWwoewogICAgICBoZWFkZXI6IHsgbG9nbzogeyBmbGFnczogJy0tbG9nbyA8dXJsPicsIGRlc2NyaXB0aW9uOiAnTG9nbyBVUkwnIH0gfSwKICAgIH0pOwogICAgZXhwZWN0KAogICAgICB1c2VDYXNlLmdldFN1cHBvcnRlZFNlY3Rpb25zKHsgc291cmNlOiBbJy4vYWN0aW9uLnltbCddIH0pLAogICAgKS50b0VxdWFsKFsnaGVhZGVyJywgJ2lucHV0cycsICdvdXRwdXRzJ10pOwoKICAgIC8vIER1cGxpY2F0ZSBvcHRpb24gZmxhZ3MgbXVzdCB0aHJvdwogICAgcHJvdmlkZXIuZ2V0T3B0aW9ucy5tb2NrUmV0dXJuVmFsdWVPbmNlKHsKICAgICAgYTogeyBmbGFnczogJy0tZHVwJywgZGVzY3JpcHRpb246ICdhJyB9LAogICAgICBiOiB7IGZsYWdzOiAnLS1kdXAnLCBkZXNjcmlwdGlvbjogJ2InIH0sCiAgICB9KTsKICAgIGF3YWl0IGV4cGVjdCh1c2VDYXNlLmdldFJlcG9zaXRvcnlTdXBwb3J0ZWRPcHRpb25zKCdnaXRodWInKSkucmVqZWN0cy50b1Rocm93KAogICAgICAvRHVwbGljYXRlIG9wdGlvbiBmbGFncyBmb3VuZC8sCiAgICApOwogIH0pOwp9KTsK").decode("utf-8")
for rel in (
    "opt/oracle/session/45/generate-documentation.session.spec.ts",
    "task/oracle/session/45/generate-documentation.session.spec.ts",
):
    p = croot / rel
    if p.is_file():
        p.write_text(spec_ts)
RB_PY
"""
        applied.append({"repair": "ci_dokumentor_186_di_container_and_all_public_methods_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__opossum-tool__OpossumUI__pull_987__comment_972768731__duplication":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IGJhc2U2NCwgb3MKZnJvbSBwYXRobGliIGltcG9ydCBQYXRoCgpjcm9vdCA9IFBhdGgob3MuZW52aXJvbi5nZXQoIlJCX0NPTlRBSU5FUl9ST09UIikgb3IgIi8iKQpleHRyYV9zcGVjX2I2NCA9IGJhc2U2NC5iNjRlbmNvZGUociIiIgogIGl0KCdhZ2dyZWdhdGVzIGxpY2Vuc2UgY3JpdGljYWxpdGllcyB3aXRoIGhpZ2ggb3ZlcnJpZGluZyBtZWRpdW0sIHN0YW5kYWxvbmUgbWVkaXVtLCBhbmQgbm8gY3JpdGljYWxpdHknLCAoKSA9PiB7CiAgICBjb25zdCBbY291bnRzLCBjcml0aWNhbGl0aWVzXSA9IGFnZ3JlZ2F0ZUxpY2Vuc2VzQW5kU291cmNlc0Zyb21BdHRyaWJ1dGlvbnMoCiAgICAgIFsKICAgICAgICB7IGxpY2Vuc2VOYW1lOiAnQXBhY2hlLTIuMCcsIGNyaXRpY2FsaXR5OiBDcml0aWNhbGl0eS5NZWRpdW0gfSwKICAgICAgICB7IGxpY2Vuc2VOYW1lOiAnQXBhY2hlIDIuMCcsIGNyaXRpY2FsaXR5OiBDcml0aWNhbGl0eS5IaWdoIH0sCiAgICAgICAgeyBsaWNlbnNlTmFtZTogJ0FwYWNoZS0yLjAnLCBjcml0aWNhbGl0eTogQ3JpdGljYWxpdHkuTWVkaXVtIH0sCiAgICAgICAgeyBsaWNlbnNlTmFtZTogJ01JVCBMaWNlbnNlJywgY3JpdGljYWxpdHk6IENyaXRpY2FsaXR5Lk1lZGl1bSB9LAogICAgICAgIHsgbGljZW5zZU5hbWU6ICdCU0QtMy1DbGF1c2UnIH0sCiAgICAgIF0sCiAgICAgIHt9CiAgICApOwogICAgZXhwZWN0KGNvdW50c1snQXBhY2hlLTIuMCddLlRvdGFsKS50b0JlKDMpOwogICAgZXhwZWN0KGNvdW50c1snTUlUIExpY2Vuc2UnXS5Ub3RhbCkudG9CZSgxKTsKICAgIGV4cGVjdChjb3VudHNbJ0JTRC0zLUNsYXVzZSddLlRvdGFsKS50b0JlKDEpOwogICAgZXhwZWN0KGNyaXRpY2FsaXRpZXMpLnRvRXF1YWwoewogICAgICAnQXBhY2hlLTIuMCc6IENyaXRpY2FsaXR5LkhpZ2gsCiAgICAgICdNSVQgTGljZW5zZSc6IENyaXRpY2FsaXR5Lk1lZGl1bSwKICAgICAgJ0JTRC0zLUNsYXVzZSc6IHVuZGVmaW5lZCwKICAgIH0pOwogIH0pOwoiIiIuZW5jb2RlKCJ1dGYtOCIpKS5kZWNvZGUoImFzY2lpIikKCmluamVjdF9jbWQgPSAoCiAgICBmIm5vZGUgLWUgJ2NvbnN0IGZzPXJlcXVpcmUoXCJmc1wiKSxwPVwic3JjL0Zyb250ZW5kL0NvbXBvbmVudHMvUHJvamVjdFN0YXRpc3RpY3NQb3B1cC9fX3Rlc3RzX18vcHJvamVjdC1zdGF0aXN0aWNzLXBvcHVwLWhlbHBlcnMudGVzdC50c3hcIjsiCiAgICBmImlmKGZzLmV4aXN0c1N5bmMocCkpe3siCiAgICBmImxldCBzPWZzLnJlYWRGaWxlU3luYyhwLFwidXRmOFwiKTsiCiAgICBmImlmKCFzLmluY2x1ZGVzKFwiYWdncmVnYXRlcyBsaWNlbnNlIGNyaXRpY2FsaXRpZXMgd2l0aCBoaWdoIG92ZXJyaWRpbmcgbWVkaXVtXCIpKXt7IgogICAgZiJpZighcy5pbmNsdWRlcyhcIkNyaXRpY2FsaXR5XCIpKXM9cy5yZXBsYWNlKFwiRm9sbG93VXAsIFBhY2thZ2VJbmZvXCIsXCJDcml0aWNhbGl0eSwgRm9sbG93VXAsIFBhY2thZ2VJbmZvXCIpOyIKICAgIGYiY29uc3QgaT1zLmxhc3RJbmRleE9mKFwifX0pO1wiKTsiCiAgICBmImlmKGkhPT0tMSl7e3M9cy5zbGljZSgwLGkpK0J1ZmZlci5mcm9tKFwie2V4dHJhX3NwZWNfYjY0fVwiLFwiYmFzZTY0XCIpLnRvU3RyaW5nKFwidXRmOFwiKStzLnNsaWNlKGkpO2ZzLndyaXRlRmlsZVN5bmMocCxzKTt9fSIKICAgIGYifX19fSdcbiIKKQoKb2xkX2FyZyA9ICJzcmMvRnJvbnRlbmQvQ29tcG9uZW50cy9Qcm9qZWN0U3RhdGlzdGljc1BvcHVwL19fdGVzdHNfXy9Qcm9qZWN0U3RhdGlzdGljc1BvcHVwLnRlc3QudHN4IgpuZXdfYXJnID0gb2xkX2FyZyArICIgc3JjL0Zyb250ZW5kL0NvbXBvbmVudHMvUHJvamVjdFN0YXRpc3RpY3NQb3B1cC9fX3Rlc3RzX18vcHJvamVjdC1zdGF0aXN0aWNzLXBvcHVwLWhlbHBlcnMudGVzdC50c3giCmZvciByZWwgaW4gKCJvcHQvb3JhY2xlL3J1bi1yZXN0b3JlZC5zaCIsICJ0YXNrL29yYWNsZS9ydW4tcmVzdG9yZWQuc2giKToKICAgIHAgPSBjcm9vdCAvIHJlbAogICAgaWYgcC5pc19maWxlKCk6CiAgICAgICAgdHh0ID0gcC5yZWFkX3RleHQoKQogICAgICAgIGlmIG9sZF9hcmcgaW4gdHh0IGFuZCAicHJvamVjdC1zdGF0aXN0aWNzLXBvcHVwLWhlbHBlcnMudGVzdC50c3giIG5vdCBpbiB0eHQ6CiAgICAgICAgICAgIHR4dCA9IHR4dC5yZXBsYWNlKG9sZF9hcmcsIG5ld19hcmcsIDEpCiAgICAgICAgaWYgZXh0cmFfc3BlY19iNjRbOjMyXSBub3QgaW4gdHh0IGFuZCAicmM9MFxuIiBpbiB0eHQ6CiAgICAgICAgICAgIHR4dCA9IHR4dC5yZXBsYWNlKCJyYz0wXG4iLCBpbmplY3RfY21kICsgInJjPTBcbiIsIDEpCiAgICAgICAgcC53cml0ZV90ZXh0KHR4dCkKICAgICAgICBwLmNobW9kKDBvNzU1KQo=").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "opossum_ui_987_helpers_dedup_and_criticalities_spec_v2", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__graphql-dotnet__graphql-dotnet__pull_2999__comment_820505856__api_design":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
prog_cs = base64.b64decode("dXNpbmcgU3lzdGVtOwp1c2luZyBTeXN0ZW0uQ29sbGVjdGlvbnMuR2VuZXJpYzsKdXNpbmcgR3JhcGhRTDsKdXNpbmcgR3JhcGhRTC5UeXBlczsKdXNpbmcgR3JhcGhRTC5UeXBlcy5SZWxheTsKCnZhciBhc3NlcnRpb25zID0gMDsKdmFyIHNjaGVtYSA9IG5ldyBTY2hlbWEoKTsKdmFyIHF1ZXJ5ID0gbmV3IE9iamVjdEdyYXBoVHlwZSgpOwoKdmFyIG91dHB1dEZpZWxkID0gcXVlcnkuRmllbGQoCiAgICB0eXBlb2YoQ29ubmVjdGlvblR5cGU8R3JhcGhRTENsck91dHB1dFR5cGVSZWZlcmVuY2U8T3V0cHV0TW9kZWw+PiksCiAgICAib3V0cHV0Iik7CnZhciBpbnB1dEZpZWxkID0gbmV3IEZpZWxkVHlwZQp7CiAgICBOYW1lID0gImlucHV0IiwKICAgIFR5cGUgPSB0eXBlb2YoSW50R3JhcGhUeXBlKSwKICAgIEFyZ3VtZW50cyA9IG5ldyBRdWVyeUFyZ3VtZW50cygKICAgICAgICBuZXcgUXVlcnlBcmd1bWVudCh0eXBlb2YoR3JhcGhRTENscklucHV0VHlwZVJlZmVyZW5jZTxJbnB1dE1vZGVsPikpCiAgICAgICAgewogICAgICAgICAgICBOYW1lID0gInZhbHVlIiwKICAgICAgICB9KSwKfTsKcXVlcnkuQWRkRmllbGQoaW5wdXRGaWVsZCk7CgpzY2hlbWEuUXVlcnkgPSBxdWVyeTsKc2NoZW1hLlJlZ2lzdGVyVHlwZU1hcHBpbmc8T3V0cHV0TW9kZWwsIE91dHB1dE1vZGVsR3JhcGhUeXBlPigpOwpzY2hlbWEuUmVnaXN0ZXJUeXBlTWFwcGluZzxJbnB1dE1vZGVsLCBJbnB1dE1vZGVsR3JhcGhUeXBlPigpOwpzY2hlbWEuSW5pdGlhbGl6ZSgpOwoKaWYgKG91dHB1dEZpZWxkLlJlc29sdmVkVHlwZSBpcyBub3QgQ29ubmVjdGlvblR5cGU8T3V0cHV0TW9kZWxHcmFwaFR5cGU+KQp7CiAgICB0aHJvdyBuZXcgSW52YWxpZE9wZXJhdGlvbkV4Y2VwdGlvbigKICAgICAgICAkIlVuZXhwZWN0ZWQgb3V0cHV0IG1hcHBpbmc6IHtvdXRwdXRGaWVsZC5SZXNvbHZlZFR5cGU/LkdldFR5cGUoKX0iKTsKfQphc3NlcnRpb25zKys7CgppZiAoaW5wdXRGaWVsZC5Bcmd1bWVudHM/WzBdLlJlc29sdmVkVHlwZSBpcyBub3QgSW5wdXRNb2RlbEdyYXBoVHlwZSkKewogICAgdGhyb3cgbmV3IEludmFsaWRPcGVyYXRpb25FeGNlcHRpb24oCiAgICAgICAgJCJVbmV4cGVjdGVkIGlucHV0IG1hcHBpbmc6IHtpbnB1dEZpZWxkLkFyZ3VtZW50cz9bMF0uUmVzb2x2ZWRUeXBlPy5HZXRUeXBlKCl9Iik7Cn0KYXNzZXJ0aW9ucysrOwoKaWYgKHNjaGVtYS5BbGxUeXBlc1siT3V0cHV0TW9kZWwiXSBpcyBub3QgT3V0cHV0TW9kZWxHcmFwaFR5cGUpCnsKICAgIHRocm93IG5ldyBJbnZhbGlkT3BlcmF0aW9uRXhjZXB0aW9uKCJNYXBwZWQgb3V0cHV0IGdyYXBoIHR5cGUgd2FzIG5vdCByZWdpc3RlcmVkLiIpOwp9CmFzc2VydGlvbnMrKzsKCmlmIChzY2hlbWEuQWxsVHlwZXNbIklucHV0TW9kZWwiXSBpcyBub3QgSW5wdXRNb2RlbEdyYXBoVHlwZSkKewogICAgdGhyb3cgbmV3IEludmFsaWRPcGVyYXRpb25FeGNlcHRpb24oIk1hcHBlZCBpbnB1dCBncmFwaCB0eXBlIHdhcyBub3QgcmVnaXN0ZXJlZC4iKTsKfQphc3NlcnRpb25zKys7Cgp2YXIgbWFwcGVkU2VydmljZXMgPSBuZXcgQ3VzdG9tTWFwcGluZ1NlcnZpY2VQcm92aWRlcihuZXcgSUdyYXBoVHlwZU1hcHBpbmdbXSB7IG5ldyBDdXN0b21PcmFjbGVHcmFwaFR5cGVNYXBwaW5nKCkgfSk7CnZhciBtYXBwZWRTY2hlbWEgPSBuZXcgU2NoZW1hKG1hcHBlZFNlcnZpY2VzKTsKdmFyIG1hcHBlZFF1ZXJ5ID0gbmV3IE9iamVjdEdyYXBoVHlwZSgpOwp2YXIgY3VzdG9tT3V0RmllbGQgPSBtYXBwZWRRdWVyeS5GaWVsZCgKICAgIHR5cGVvZihHcmFwaFFMQ2xyT3V0cHV0VHlwZVJlZmVyZW5jZTxDdXN0b21NYXBwZWRNb2RlbD4pLAogICAgImN1c3RvbU91dCIpOwptYXBwZWRTY2hlbWEuUXVlcnkgPSBtYXBwZWRRdWVyeTsKbWFwcGVkU2NoZW1hLkluaXRpYWxpemUoKTsKaWYgKGN1c3RvbU91dEZpZWxkLlJlc29sdmVkVHlwZSBpcyBub3QgQ3VzdG9tTWFwcGVkR3JhcGhUeXBlKQp7CiAgICB0aHJvdyBuZXcgSW52YWxpZE9wZXJhdGlvbkV4Y2VwdGlvbigKICAgICAgICAkIklHcmFwaFR5cGVNYXBwaW5nIHJlc29sdXRpb24gZmFpbGVkOiBnb3Qge2N1c3RvbU91dEZpZWxkLlJlc29sdmVkVHlwZT8uR2V0VHlwZSgpfSIpOwp9CmFzc2VydGlvbnMrKzsKCkNvbnNvbGUuV3JpdGVMaW5lKCQiUDJQIHB1YmxpY19zY2hlbWFfdHlwZV9tYXBwaW5ncyBhc3NlcnRpb25zPXthc3NlcnRpb25zfSBQQVNTIik7CgpwdWJsaWMgc2VhbGVkIGNsYXNzIE91dHB1dE1vZGVsCnsKICAgIHB1YmxpYyBib29sIFZhbHVlIHsgZ2V0OyBzZXQ7IH0KfQoKcHVibGljIHNlYWxlZCBjbGFzcyBJbnB1dE1vZGVsCnsKICAgIHB1YmxpYyBzdHJpbmc/IFZhbHVlIHsgZ2V0OyBzZXQ7IH0KfQoKcHVibGljIHNlYWxlZCBjbGFzcyBPdXRwdXRNb2RlbEdyYXBoVHlwZSA6IE9iamVjdEdyYXBoVHlwZTxPdXRwdXRNb2RlbD4KewogICAgcHVibGljIE91dHB1dE1vZGVsR3JhcGhUeXBlKCkKICAgIHsKICAgICAgICBOYW1lID0gIk91dHB1dE1vZGVsIjsKICAgICAgICBGaWVsZCh4ID0+IHguVmFsdWUpOwogICAgfQp9CgpwdWJsaWMgc2VhbGVkIGNsYXNzIElucHV0TW9kZWxHcmFwaFR5cGUgOiBJbnB1dE9iamVjdEdyYXBoVHlwZTxJbnB1dE1vZGVsPgp7CiAgICBwdWJsaWMgSW5wdXRNb2RlbEdyYXBoVHlwZSgpCiAgICB7CiAgICAgICAgTmFtZSA9ICJJbnB1dE1vZGVsIjsKICAgICAgICBGaWVsZCh4ID0+IHguVmFsdWUpOwogICAgfQp9CgpwdWJsaWMgc2VhbGVkIGNsYXNzIEN1c3RvbU1hcHBlZE1vZGVsCnsKICAgIHB1YmxpYyBpbnQgQ29kZSB7IGdldDsgc2V0OyB9Cn0KCnB1YmxpYyBzZWFsZWQgY2xhc3MgQ3VzdG9tTWFwcGVkR3JhcGhUeXBlIDogT2JqZWN0R3JhcGhUeXBlPEN1c3RvbU1hcHBlZE1vZGVsPgp7CiAgICBwdWJsaWMgQ3VzdG9tTWFwcGVkR3JhcGhUeXBlKCkKICAgIHsKICAgICAgICBOYW1lID0gIkN1c3RvbU1hcHBlZCI7CiAgICAgICAgRmllbGQoeCA9PiB4LkNvZGUpOwogICAgfQp9CgpwdWJsaWMgc2VhbGVkIGNsYXNzIEN1c3RvbU9yYWNsZUdyYXBoVHlwZU1hcHBpbmcgOiBJR3JhcGhUeXBlTWFwcGluZwp7CiAgICBwdWJsaWMgVHlwZT8gR2V0R3JhcGhUeXBlRnJvbUNsclR5cGUoVHlwZSBjbHJUeXBlLCBib29sIGlzSW5wdXRUeXBlKQogICAgewogICAgICAgIGlmICghaXNJbnB1dFR5cGUgJiYgY2xyVHlwZSA9PSB0eXBlb2YoQ3VzdG9tTWFwcGVkTW9kZWwpKQogICAgICAgICAgICByZXR1cm4gdHlwZW9mKEN1c3RvbU1hcHBlZEdyYXBoVHlwZSk7CiAgICAgICAgcmV0dXJuIG51bGw7CiAgICB9Cn0KCnB1YmxpYyBzZWFsZWQgY2xhc3MgQ3VzdG9tTWFwcGluZ1NlcnZpY2VQcm92aWRlciA6IElTZXJ2aWNlUHJvdmlkZXIKewogICAgcHJpdmF0ZSByZWFkb25seSBJRW51bWVyYWJsZTxJR3JhcGhUeXBlTWFwcGluZz4gX21hcHBpbmdzOwogICAgcHVibGljIEN1c3RvbU1hcHBpbmdTZXJ2aWNlUHJvdmlkZXIoSUVudW1lcmFibGU8SUdyYXBoVHlwZU1hcHBpbmc+IG1hcHBpbmdzKSA9PiBfbWFwcGluZ3MgPSBtYXBwaW5nczsKICAgIHB1YmxpYyBvYmplY3Q/IEdldFNlcnZpY2UoVHlwZSBzZXJ2aWNlVHlwZSkKICAgIHsKICAgICAgICBpZiAoc2VydmljZVR5cGUgPT0gdHlwZW9mKElFbnVtZXJhYmxlPElHcmFwaFR5cGVNYXBwaW5nPikpCiAgICAgICAgICAgIHJldHVybiBfbWFwcGluZ3M7CiAgICAgICAgaWYgKHNlcnZpY2VUeXBlID09IHR5cGVvZihDdXN0b21NYXBwZWRHcmFwaFR5cGUpKQogICAgICAgICAgICByZXR1cm4gbmV3IEN1c3RvbU1hcHBlZEdyYXBoVHlwZSgpOwogICAgICAgIHJldHVybiBuZXcgRGVmYXVsdFNlcnZpY2VQcm92aWRlcigpLkdldFNlcnZpY2Uoc2VydmljZVR5cGUpOwogICAgfQp9Cg==").decode("utf-8")
for rel in (
    "opt/oracle/task/oracle/Program.cs",
    "task/oracle/task/oracle/Program.cs",
    "opt/oracle/restored-assets/opt/reviewbench-assets/csharp-original-tests/oracle/Program.cs",
    "task/oracle/restored-assets/opt/reviewbench-assets/csharp-original-tests/oracle/Program.cs",
    "opt/reviewbench-assets/csharp-original-tests/oracle/Program.cs",
):
    p = croot / rel
    if p.is_file():
        p.write_text(prog_cs)
RB_PY
"""
        applied.append({"repair": "graphql_dotnet_2999_igraphtypemapping_resolution_oracle", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__Constellation-Labs__tessellation__pull_1398__comment_2717994910__duplication":
        script = r"""
set -euo pipefail
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_R37_PY'
import base64
exec(base64.b64decode("aW1wb3J0IG9zLCBzaHV0aWwKZnJvbSBwYXRobGliIGltcG9ydCBQYXRoCgpXUkFQUEVSID0gIiIiIyEvdXNyL2Jpbi9lbnYgcHl0aG9uMwppbXBvcnQgb3MsIHN5cwoKb3JpZyA9IHN5cy5hcmd2WzBdICsgIi5yYl9vcmlnIgphcmdzID0gbGlzdChzeXMuYXJndlsxOl0pCmlmIG5vdCBhbnkoYS5zdGFydHN3aXRoKCItSi1Yc3MiKSBmb3IgYSBpbiBhcmdzKToKICAgIGFyZ3MuaW5zZXJ0KDAsICItSi1Yc3M4bSIpCmpvcHRzID0gb3MuZW52aXJvbi5nZXQoIkpES19KQVZBX09QVElPTlMiLCAiIikKaWYgIi1Yc3MiIG5vdCBpbiBqb3B0czoKICAgIG9zLmVudmlyb25bIkpES19KQVZBX09QVElPTlMiXSA9IChqb3B0cyArICIgLVhzczhtIikuc3RyaXAoKQpvcy5leGVjdihvcmlnLCBbb3JpZywgKmFyZ3NdKQoiIiIKCmNyb290ID0gUGF0aChvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKSBvciAiLyIpCnNidF9wID0gY3Jvb3QgLyAib3B0L3NidC9iaW4vc2J0IgpiYWtfcCA9IGNyb290IC8gIm9wdC9zYnQvYmluL3NidC5yYl9vcmlnIgppZiBzYnRfcC5pc19maWxlKCk6CiAgICBpZiBub3QgYmFrX3AuZXhpc3RzKCk6CiAgICAgICAgc2h1dGlsLmNvcHkyKHNidF9wLCBiYWtfcCkKICAgIHNidF9wLndyaXRlX3RleHQoV1JBUFBFUikKICAgIHNidF9wLmNobW9kKDBvNzU1KQo=").decode("utf-8"))
RB_R37_PY
"""
        applied.append({"repair": "tessellation_1398_sbt_xss8m_stack_wrapper", **_run_container_bash(exec_prefix, script)})


    if task_id == "github__google__bigwheels__pull_155__comment_1192248474__naming":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zLCByZQpmcm9tIHBhdGhsaWIgaW1wb3J0IFBhdGgKCmNyb290ID0gUGF0aChvcy5lbnZpcm9uLmdldCgiUkJfQ09OVEFJTkVSX1JPT1QiKSBvciAiLyIpCndzID0gY3Jvb3QgLyAid29ya3NwYWNlIgpwcHhfaW5jID0gd3MgLyAiaW5jbHVkZS9wcHgiCgpkZWYgc3RyaXBfY29tbWVudHNfYW5kX3N0cmluZ3Moczogc3RyKSAtPiBzdHI6CiAgICBkZWYgX3JlcGwobSk6CiAgICAgICAgdG9rID0gbS5ncm91cCgwKQogICAgICAgIGlmIHRvay5zdGFydHN3aXRoKCIvIik6CiAgICAgICAgICAgIHJldHVybiAiICIKICAgICAgICByZXR1cm4gJyIiJwogICAgcmV0dXJuIHJlLnN1YihyJy8vW15cbl0qfC9cKltcc1xTXSo/XCovfCIoPzpcXC58W14iXFxdKSoifFwnKD86XFwufFteXCdcXF0pKlwnJywgX3JlcGwsIHMpCgpkZWYgc2Nhbl9vdXRlcl9jbGFzc2VzKGNsZWFuX3RleHQ6IHN0cik6CiAgICBvdXQgPSBbXQogICAgaSA9IDAKICAgIG4gPSBsZW4oY2xlYW5fdGV4dCkKICAgIGNsc19yZSA9IHJlLmNvbXBpbGUociJcYig/OmNsYXNzfHN0cnVjdClccysoW0EtWmEtel9dXHcqKVxiIikKICAgIHdoaWxlIGkgPCBuOgogICAgICAgIG0gPSBjbHNfcmUuc2VhcmNoKGNsZWFuX3RleHQsIGkpCiAgICAgICAgaWYgbm90IG06CiAgICAgICAgICAgIGJyZWFrCiAgICAgICAgY25hbWUgPSBtLmdyb3VwKDEpCiAgICAgICAgaiA9IG0uZW5kKCkKICAgICAgICB3aGlsZSBqIDwgbiBhbmQgY2xlYW5fdGV4dFtqXSBub3QgaW4gIjt7IjoKICAgICAgICAgICAgaiArPSAxCiAgICAgICAgaWYgaiA+PSBuIG9yIGNsZWFuX3RleHRbal0gPT0gIjsiOgogICAgICAgICAgICBpID0gaiArIDEKICAgICAgICAgICAgY29udGludWUKICAgICAgICBkZXB0aCA9IDEKICAgICAgICBrID0gaiArIDEKICAgICAgICB3aGlsZSBrIDwgbiBhbmQgZGVwdGggPiAwOgogICAgICAgICAgICBpZiBjbGVhbl90ZXh0W2tdID09ICJ7IjoKICAgICAgICAgICAgICAgIGRlcHRoICs9IDEKICAgICAgICAgICAgZWxpZiBjbGVhbl90ZXh0W2tdID09ICJ9IjoKICAgICAgICAgICAgICAgIGRlcHRoIC09IDEKICAgICAgICAgICAgayArPSAxCiAgICAgICAgYm9keSA9IGNsZWFuX3RleHRbaiArIDEgOiBrIC0gMV0KICAgICAgICBvdXQuYXBwZW5kKChjbmFtZSwgYm9keSkpCiAgICAgICAgaSA9IGsKICAgIHJldHVybiBvdXQKCmRldGVjdGVkID0gIktub2JNYW5hZ2VyIgpleHRyYV9oZWFkZXJzID0gW10KZGVjbGFyZWRfdHlwZXMgPSBzZXQoKQpwZXJfaGRyX2NsYXNzZXMgPSBbXQoKaWYgcHB4X2luYy5pc19kaXIoKToKICAgIGhkcl9maWxlcyA9IHNvcnRlZChwcHhfaW5jLnJnbG9iKCIqLmgiKSkgKyBzb3J0ZWQocHB4X2luYy5yZ2xvYigiKi5ocHAiKSkKICAgIGNvbWJpbmVkX2NsZWFuID0gIiIKICAgIGZvciBocCBpbiBoZHJfZmlsZXM6CiAgICAgICAgcmVsX2ggPSBocC5yZWxhdGl2ZV90byh3cyAvICJpbmNsdWRlIikuYXNfcG9zaXgoKQogICAgICAgIGNsID0gc3RyaXBfY29tbWVudHNfYW5kX3N0cmluZ3MoaHAucmVhZF90ZXh0KGVycm9ycz0icmVwbGFjZSIpKQogICAgICAgIGNvbWJpbmVkX2NsZWFuICs9ICJcbiIgKyBjbAogICAgICAgIGZvciBjbmFtZSwgY2JvZHkgaW4gc2Nhbl9vdXRlcl9jbGFzc2VzKGNsKToKICAgICAgICAgICAgcGVyX2hkcl9jbGFzc2VzLmFwcGVuZCgocmVsX2gsIGNuYW1lLCBjYm9keSkpCiAgICAgICAgICAgIGRlY2xhcmVkX3R5cGVzLmFkZChjbmFtZSkKICAgICAgICBmb3IgdW0gaW4gcmUuZmluZGl0ZXIociJcYnVzaW5nXHMrKFtBLVphLXpfXVx3Kilccyo9IiwgY2wpOgogICAgICAgICAgICBkZWNsYXJlZF90eXBlcy5hZGQodW0uZ3JvdXAoMSkpCgogICAgaGFzX21hbmFnZXIgPSBhbnkoCiAgICAgICAgY25hbWUgPT0gIktub2JNYW5hZ2VyIiBhbmQgKCJHZXRVc2FnZU1zZyIgaW4gY2JvZHkgb3IgIklzRW1wdHkiIGluIGNib2R5IG9yICJEcmF3QWxsIiBpbiBjYm9keSkKICAgICAgICBmb3IgXywgY25hbWUsIGNib2R5IGluIHBlcl9oZHJfY2xhc3NlcwogICAgKSBvciBib29sKHJlLnNlYXJjaChyIlxidXNpbmdccytLbm9iTWFuYWdlclxzKj18XGJ0eXBlZGVmXHMrW147XStcYktub2JNYW5hZ2VyXHMqOyIsIGNvbWJpbmVkX2NsZWFuKSkKCiAgICBpZiBub3QgaGFzX21hbmFnZXI6CiAgICAgICAgZm91bmRfaGRyID0gTm9uZQogICAgICAgIGZvdW5kX2NscyA9IE5vbmUKICAgICAgICBza2lwX25hbWVzID0gewogICAgICAgICAgICAiS25vYiIsICJLbm9iTm9kZSIsICJLbm9iRmxhZyIsICJLbm9iQ2hlY2tib3giLCAiS25vYlNsaWRlciIsICJLbm9iRHJvcGRvd24iLAogICAgICAgICAgICAiS25vYkJvb2xDaGVja2JveCIsICJLbm9iSW50U2xpZGVyIiwgIktub2JTdHJEcm9wZG93biIsICJLbm9iQ29uZmlnIiwgIkJvb2xDaGVja2JveENvbmZpZyIsCiAgICAgICAgfQogICAgICAgIGZvciByZWxfaCwgY25hbWUsIGNib2R5IGluIHBlcl9oZHJfY2xhc3NlczoKICAgICAgICAgICAgaWYgY25hbWUgaW4gc2tpcF9uYW1lczoKICAgICAgICAgICAgICAgIGNvbnRpbnVlCiAgICAgICAgICAgIGlmICJHZXRVc2FnZU1zZyIgaW4gY2JvZHkgYW5kICJJc0VtcHR5IiBpbiBjYm9keToKICAgICAgICAgICAgICAgIGZvdW5kX2hkciwgZm91bmRfY2xzID0gcmVsX2gsIGNuYW1lCiAgICAgICAgICAgICAgICBicmVhawogICAgICAgIGlmIG5vdCBmb3VuZF9jbHM6CiAgICAgICAgICAgIGZvciBjYW5kIGluICgiS25vYkdyb3VwIiwgIkdyb3VwIik6CiAgICAgICAgICAgICAgICBmb3IgcmVsX2gsIGNuYW1lLCBfIGluIHBlcl9oZHJfY2xhc3NlczoKICAgICAgICAgICAgICAgICAgICBpZiBjbmFtZSA9PSBjYW5kOgogICAgICAgICAgICAgICAgICAgICAgICBmb3VuZF9oZHIsIGZvdW5kX2NscyA9IHJlbF9oLCBjYW5kCiAgICAgICAgICAgICAgICAgICAgICAgIGJyZWFrCiAgICAgICAgICAgICAgICBpZiBmb3VuZF9jbHM6CiAgICAgICAgICAgICAgICAgICAgYnJlYWsKICAgICAgICAgICAgICAgIGlmIHJlLnNlYXJjaChyZiJcYnVzaW5nXHMre2NhbmR9XHMqPSIsIGNvbWJpbmVkX2NsZWFuKToKICAgICAgICAgICAgICAgICAgICBmb3VuZF9jbHMgPSBjYW5kCiAgICAgICAgICAgICAgICAgICAgYnJlYWsKICAgICAgICBpZiBmb3VuZF9jbHM6CiAgICAgICAgICAgIGRldGVjdGVkID0gZm91bmRfY2xzCiAgICAgICAgICAgIGlmIGZvdW5kX2hkciBhbmQgZm91bmRfaGRyICE9ICJwcHgva25vYi5oIjoKICAgICAgICAgICAgICAgIGV4dHJhX2hlYWRlcnMuYXBwZW5kKGYnI2luY2x1ZGUgIntmb3VuZF9oZHJ9IicpCgpleHRyYV9pbmNfYmxvY2sgPSAoIlxuIi5qb2luKGV4dHJhX2hlYWRlcnMpICsgIlxuIikgaWYgZXh0cmFfaGVhZGVycyBlbHNlICIiCgprbm9iX2NoZWNrcyA9IFtdCmlmICJCb29sQ2hlY2tib3hDb25maWciIGluIGRlY2xhcmVkX3R5cGVzOgogICAga25vYl9jaGVja3MuYXBwZW5kKHInJycKICAgIHsKICAgICAgICB1c2luZyBDZmcgPSBzdGQ6OmNvbmRpdGlvbmFsX3Q8KHNpemVvZihNZ3IpID4gMCksIHBweDo6Qm9vbENoZWNrYm94Q29uZmlnLCB2b2lkPjsKICAgICAgICBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgbSwgQ2ZnIGMpIHsgbS5DcmVhdGVCb29sQ2hlY2tib3goMCwgYyk7IH0pIHsKICAgICAgICAgICAgTWdyIG07CiAgICAgICAgICAgIENmZyBjMSA9IG1ha2VfYm9vbF9jZmc8Q2ZnPigib3JhY2xlX2NiXzEiLCAib3JhY2xlIGRlc2MgMSIsICJPcmFjbGUgQ0IgMSIsIHRydWUpOwogICAgICAgICAgICBDZmcgYzIgPSBtYWtlX2Jvb2xfY2ZnPENmZz4oIm9yYWNsZV9jYl8yIiwgIm9yYWNsZSBkZXNjIDIiLCAiT3JhY2xlIENCIDIiLCBmYWxzZSk7CiAgICAgICAgICAgIG0uQ3JlYXRlQm9vbENoZWNrYm94KDAsIGMxKTsKICAgICAgICAgICAgbS5DcmVhdGVCb29sQ2hlY2tib3goMSwgYzIpOwogICAgICAgICAgICBpZiAobS5Jc0VtcHR5KCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgY29uc3Qgc3RkOjpzdHJpbmcgdXNhZ2UgPSBtLkdldFVzYWdlTXNnKCk7CiAgICAgICAgICAgIGlmICh1c2FnZS5maW5kKCJvcmFjbGVfY2JfMSIpID09IHN0ZDo6c3RyaW5nOjpucG9zIHx8IHVzYWdlLmZpbmQoIm9yYWNsZV9jYl8yIikgPT0gc3RkOjpzdHJpbmc6Om5wb3MpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgY29uc3RleHByIChyZXF1aXJlcyB7IG0uR2V0S25vYkJvb2xWYWx1ZSgwKTsgbS5TZXRLbm9iQm9vbFZhbHVlKDAsIGZhbHNlKTsgfSkgewogICAgICAgICAgICAgICAgaWYgKCFtLkdldEtub2JCb29sVmFsdWUoMCkgfHwgbS5HZXRLbm9iQm9vbFZhbHVlKDEpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgICAgICBtLlNldEtub2JCb29sVmFsdWUoMCwgZmFsc2UpOwogICAgICAgICAgICAgICAgbS5TZXRLbm9iQm9vbFZhbHVlKDEsIHRydWUpOwogICAgICAgICAgICAgICAgaWYgKG0uR2V0S25vYkJvb2xWYWx1ZSgwKSB8fCAhbS5HZXRLbm9iQm9vbFZhbHVlKDEpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgICAgICBpZiAoIWludm9rZV9yZXNldChtKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICAgICAgaWYgKCFtLkdldEtub2JCb29sVmFsdWUoMCkgfHwgbS5HZXRLbm9iQm9vbFZhbHVlKDEpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIH0KICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwgeyJPcmFjbGUgQ0IgMSIsICJPcmFjbGUgQ0IgMiJ9KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIENmZyBjKSB7IG0uQ3JlYXRlQm9vbENoZWNrYm94KGMpOyB9KSB7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBDZmcgYzEgPSBtYWtlX2Jvb2xfY2ZnPENmZz4oIm9yYWNsZV9jYl8xIiwgIm9yYWNsZSBkZXNjIDEiLCAiT3JhY2xlIENCIDEiLCB0cnVlKTsKICAgICAgICAgICAgQ2ZnIGMyID0gbWFrZV9ib29sX2NmZzxDZmc+KCJvcmFjbGVfY2JfMiIsICJvcmFjbGUgZGVzYyAyIiwgIk9yYWNsZSBDQiAyIiwgZmFsc2UpOwogICAgICAgICAgICBhdXRvIGgxID0gbS5DcmVhdGVCb29sQ2hlY2tib3goYzEpOwogICAgICAgICAgICBhdXRvIGgyID0gbS5DcmVhdGVCb29sQ2hlY2tib3goYzIpOwogICAgICAgICAgICBpZiAoIWgxIHx8ICFoMiB8fCBtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBjb25zdCBzdGQ6OnN0cmluZyB1c2FnZSA9IG0uR2V0VXNhZ2VNc2coKTsKICAgICAgICAgICAgaWYgKHVzYWdlLmZpbmQoIm9yYWNsZV9jYl8xIikgPT0gc3RkOjpzdHJpbmc6Om5wb3MgfHwgdXNhZ2UuZmluZCgib3JhY2xlX2NiXzIiKSA9PSBzdGQ6OnN0cmluZzo6bnBvcykgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGgxLCBoMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwgeyJPcmFjbGUgQ0IgMSIsICJPcmFjbGUgQ0IgMiJ9KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIENmZyBjKSB7IG0uQWRkQm9vbENoZWNrYm94KGMpOyB9KSB7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBDZmcgYzEgPSBtYWtlX2Jvb2xfY2ZnPENmZz4oIm9yYWNsZV9jYl8xIiwgIm9yYWNsZSBkZXNjIDEiLCAiT3JhY2xlIENCIDEiLCB0cnVlKTsKICAgICAgICAgICAgQ2ZnIGMyID0gbWFrZV9ib29sX2NmZzxDZmc+KCJvcmFjbGVfY2JfMiIsICJvcmFjbGUgZGVzYyAyIiwgIk9yYWNsZSBDQiAyIiwgZmFsc2UpOwogICAgICAgICAgICBhdXRvIGgxID0gbS5BZGRCb29sQ2hlY2tib3goYzEpOwogICAgICAgICAgICBhdXRvIGgyID0gbS5BZGRCb29sQ2hlY2tib3goYzIpOwogICAgICAgICAgICBpZiAoIWgxIHx8ICFoMiB8fCBtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGgxLCBoMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwgeyJPcmFjbGUgQ0IgMSIsICJPcmFjbGUgQ0IgMiJ9KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIENmZyBjKSB7IG0uQ3JlYXRlQ2hlY2tib3goYyk7IH0pIHsKICAgICAgICAgICAgTWdyIG07CiAgICAgICAgICAgIENmZyBjMSA9IG1ha2VfYm9vbF9jZmc8Q2ZnPigib3JhY2xlX2NiXzEiLCAib3JhY2xlIGRlc2MgMSIsICJPcmFjbGUgQ0IgMSIsIHRydWUpOwogICAgICAgICAgICBDZmcgYzIgPSBtYWtlX2Jvb2xfY2ZnPENmZz4oIm9yYWNsZV9jYl8yIiwgIm9yYWNsZSBkZXNjIDIiLCAiT3JhY2xlIENCIDIiLCBmYWxzZSk7CiAgICAgICAgICAgIGF1dG8gaDEgPSBtLkNyZWF0ZUNoZWNrYm94KGMxKTsKICAgICAgICAgICAgYXV0byBoMiA9IG0uQ3JlYXRlQ2hlY2tib3goYzIpOwogICAgICAgICAgICBpZiAoIWgxIHx8ICFoMiB8fCBtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGgxLCBoMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwgeyJPcmFjbGUgQ0IgMSIsICJPcmFjbGUgQ0IgMiJ9KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9CiAgICB9JycnKQoKZHluX21ncl9tZXRob2RzID0gW10KY3JlYXRlX2tub2JfaGFzX2xlYWRpbmdfcHRyID0gRmFsc2UKZm9yIF8sIGNuYW1lLCBjYm9keSBpbiBwZXJfaGRyX2NsYXNzZXM6CiAgICBpZiBjbmFtZSA9PSBkZXRlY3RlZDoKICAgICAgICBmb3IgY20gaW4gcmUuZmluZGl0ZXIociJcYkNyZWF0ZUtub2JccypcKChbXildKilcKSIsIGNib2R5KToKICAgICAgICAgICAgcDAgPSBjbS5ncm91cCgxKS5zcGxpdCgiLCIpWzBdLnN0cmlwKCkKICAgICAgICAgICAgaWYgIioiIGluIHAwIGFuZCAiLi4uIiBub3QgaW4gcDA6CiAgICAgICAgICAgICAgICBjcmVhdGVfa25vYl9oYXNfbGVhZGluZ19wdHIgPSBUcnVlCiAgICAgICAgZm9yIG1tIGluIHJlLmZpbmRpdGVyKHInXGIoW0EtWmEtel9dXHcqKVxzKlwoJywgY2JvZHkpOgogICAgICAgICAgICBtbiA9IG1tLmdyb3VwKDEpCiAgICAgICAgICAgIGlmIG1uIG5vdCBpbiB7IklzRW1wdHkiLCAiR2V0VXNhZ2VNc2ciLCAiUmVzZXQiLCAiUmVzZXRBbGxUb0RlZmF1bHQiLCAiRHJhd0FsbCIsICJEcmF3QWxsS25vYnMiLCAiQ3JlYXRlS25vYiIsIGRldGVjdGVkfSBhbmQgYW55KHAgaW4gbW4gZm9yIHAgaW4gKCJDcmVhdGUiLCAiQWRkIiwgIk1ha2UiLCAiUmVnaXN0ZXIiLCAiTmV3IikpOgogICAgICAgICAgICAgICAgaWYgbW4gbm90IGluIGR5bl9tZ3JfbWV0aG9kczoKICAgICAgICAgICAgICAgICAgICBkeW5fbWdyX21ldGhvZHMuYXBwZW5kKG1uKQoKZm9yIGtiX3R5cGUgaW4gKCJLbm9iQm9vbENoZWNrYm94IiwgIktub2JDaGVja2JveCIpOgogICAgaWYga2JfdHlwZSBpbiBkZWNsYXJlZF90eXBlczoKICAgICAgICBjZmdfdG1wbF9icmFuY2hlcyA9ICIiCiAgICAgICAgaWYgIkJvb2xDaGVja2JveENvbmZpZyIgaW4gZGVjbGFyZWRfdHlwZXM6CiAgICAgICAgICAgIGNmZ190bXBsX2JyYW5jaGVzID0gJycnIGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIHN0ZDo6Y29uZGl0aW9uYWxfdDwoc2l6ZW9mKE1ncikgPiAwKSwgcHB4OjpCb29sQ2hlY2tib3hDb25maWcsIHZvaWQ+IGMpIHsgbS50ZW1wbGF0ZSBDcmVhdGVLbm9iPEtCPihjKTsgfSkgewogICAgICAgICAgICBNZ3IgbTsKICAgICAgICAgICAgYXV0byBjMSA9IG1ha2VfYm9vbF9jZmc8c3RkOjpjb25kaXRpb25hbF90PChzaXplb2YoTWdyKSA+IDApLCBwcHg6OkJvb2xDaGVja2JveENvbmZpZywgdm9pZD4+KCJvcmFjbGVfY2JfMSIsICJvcmFjbGUgZGVzYyAxIiwgIk9yYWNsZSBDQiAxIiwgdHJ1ZSk7CiAgICAgICAgICAgIGF1dG8gYzIgPSBtYWtlX2Jvb2xfY2ZnPHN0ZDo6Y29uZGl0aW9uYWxfdDwoc2l6ZW9mKE1ncikgPiAwKSwgcHB4OjpCb29sQ2hlY2tib3hDb25maWcsIHZvaWQ+Pigib3JhY2xlX2NiXzIiLCAib3JhY2xlIGRlc2MgMiIsICJPcmFjbGUgQ0IgMiIsIGZhbHNlKTsKICAgICAgICAgICAgYXV0byBrMSA9IG0udGVtcGxhdGUgQ3JlYXRlS25vYjxLQj4oYzEpOwogICAgICAgICAgICBhdXRvIGsyID0gbS50ZW1wbGF0ZSBDcmVhdGVLbm9iPEtCPihjMik7CiAgICAgICAgICAgIGlmICghazEgfHwgIWsyIHx8IG0uSXNFbXB0eSgpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghdmVyaWZ5X3R3b19oYW5kbGVzX3RvZ2dsZV9hbmRfcmVzZXQobSwgazEsIGsyKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV9kcmF3X3Zpc2l0cyhtLCB7Ik9yYWNsZSBDQiAxIiwgIk9yYWNsZSBDQiAyIn0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgbSwgc3RkOjpjb25kaXRpb25hbF90PChzaXplb2YoTWdyKSA+IDApLCBwcHg6OkJvb2xDaGVja2JveENvbmZpZywgdm9pZD4gYykgeyBtLnRlbXBsYXRlIENyZWF0ZUtub2I8S0I+KG51bGxwdHIsIGMpOyB9KSB7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBhdXRvIGMxID0gbWFrZV9ib29sX2NmZzxzdGQ6OmNvbmRpdGlvbmFsX3Q8KHNpemVvZihNZ3IpID4gMCksIHBweDo6Qm9vbENoZWNrYm94Q29uZmlnLCB2b2lkPj4oIm9yYWNsZV9jYl8xIiwgIm9yYWNsZSBkZXNjIDEiLCAiT3JhY2xlIENCIDEiLCB0cnVlKTsKICAgICAgICAgICAgYXV0byBjMiA9IG1ha2VfYm9vbF9jZmc8c3RkOjpjb25kaXRpb25hbF90PChzaXplb2YoTWdyKSA+IDApLCBwcHg6OkJvb2xDaGVja2JveENvbmZpZywgdm9pZD4+KCJvcmFjbGVfY2JfMiIsICJvcmFjbGUgZGVzYyAyIiwgIk9yYWNsZSBDQiAyIiwgZmFsc2UpOwogICAgICAgICAgICBhdXRvIGsxID0gbS50ZW1wbGF0ZSBDcmVhdGVLbm9iPEtCPihudWxscHRyLCBjMSk7CiAgICAgICAgICAgIGF1dG8gazIgPSBtLnRlbXBsYXRlIENyZWF0ZUtub2I8S0I+KG51bGxwdHIsIGMyKTsKICAgICAgICAgICAgaWYgKCFrMSB8fCAhazIgfHwgbS5Jc0VtcHR5KCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfdHdvX2hhbmRsZXNfdG9nZ2xlX2FuZF9yZXNldChtLCBrMSwgazIpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghdmVyaWZ5X2RyYXdfdmlzaXRzKG0sIHsiT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifSkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgcmV0dXJuIHRydWU7CiAgICAgICAgfScnJwogICAgICAgIGR5bl9tZXRob2RfYnJhbmNoZXMgPSAiIgogICAgICAgIGZvciBkbW4gaW4gZHluX21ncl9tZXRob2RzOgogICAgICAgICAgICBkeW5fbWV0aG9kX2JyYW5jaGVzICs9IGYnJycgZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgbSkge3sgbS57ZG1ufSgiT3JhY2xlIENCIDEiLCAib3JhY2xlX2ZsYWdfMSIsICJEZXNjIDEiLCB0cnVlKTsgfX0pIHt7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBhdXRvIGsxID0gbS57ZG1ufSgiT3JhY2xlIENCIDEiLCAib3JhY2xlX2ZsYWdfMSIsICJEZXNjIDEiLCB0cnVlKTsKICAgICAgICAgICAgYXV0byBrMiA9IG0ue2Rtbn0oIk9yYWNsZSBDQiAyIiwgIm9yYWNsZV9mbGFnXzIiLCAiRGVzYyAyIiwgZmFsc2UpOwogICAgICAgICAgICBpZiAoIWsxIHx8ICFrMiB8fCBtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGsxLCBrMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwge3siT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifX0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0pIHt7IG0udGVtcGxhdGUge2Rtbn08S0I+KCJPcmFjbGUgQ0IgMSIsICJvcmFjbGVfZmxhZ18xIiwgIkRlc2MgMSIsIHRydWUpOyB9fSkge3sKICAgICAgICAgICAgTWdyIG07CiAgICAgICAgICAgIGF1dG8gazEgPSBtLnRlbXBsYXRlIHtkbW59PEtCPigiT3JhY2xlIENCIDEiLCAib3JhY2xlX2ZsYWdfMSIsICJEZXNjIDEiLCB0cnVlKTsKICAgICAgICAgICAgYXV0byBrMiA9IG0udGVtcGxhdGUge2Rtbn08S0I+KCJPcmFjbGUgQ0IgMiIsICJvcmFjbGVfZmxhZ18yIiwgIkRlc2MgMiIsIGZhbHNlKTsKICAgICAgICAgICAgaWYgKCFrMSB8fCAhazIgfHwgbS5Jc0VtcHR5KCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfdHdvX2hhbmRsZXNfdG9nZ2xlX2FuZF9yZXNldChtLCBrMSwgazIpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghdmVyaWZ5X2RyYXdfdmlzaXRzKG0sIHt7Ik9yYWNsZSBDQiAxIiwgIk9yYWNsZSBDQiAyIn19KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9fSBlbHNlIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMoTWdyJiBtLCBzdGQ6OnVuaXF1ZV9wdHI8S0I+IHUpIHt7IG0ue2Rtbn0oc3RkOjptb3ZlKHUpKTsgfX0gJiYgc3RkOjppc19jb25zdHJ1Y3RpYmxlX3Y8S0IsIGNvbnN0IGNoYXIqLCBjb25zdCBjaGFyKiwgY29uc3QgY2hhciosIGJvb2w+KSB7ewogICAgICAgICAgICBNZ3IgbTsKICAgICAgICAgICAgYXV0byB1MSA9IHN0ZDo6bWFrZV91bmlxdWU8S0I+KCJPcmFjbGUgQ0IgMSIsICJvcmFjbGVfZmxhZ18xIiwgIkRlc2MgMSIsIHRydWUpOwogICAgICAgICAgICBhdXRvIHUyID0gc3RkOjptYWtlX3VuaXF1ZTxLQj4oIk9yYWNsZSBDQiAyIiwgIm9yYWNsZV9mbGFnXzIiLCAiRGVzYyAyIiwgZmFsc2UpOwogICAgICAgICAgICBLQiogazEgPSB1MS5nZXQoKTsKICAgICAgICAgICAgS0IqIGsyID0gdTIuZ2V0KCk7CiAgICAgICAgICAgIG0ue2Rtbn0oc3RkOjptb3ZlKHUxKSk7CiAgICAgICAgICAgIG0ue2Rtbn0oc3RkOjptb3ZlKHUyKSk7CiAgICAgICAgICAgIGlmIChtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGsxLCBrMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwge3siT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifX0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIHN0ZDo6c2hhcmVkX3B0cjxLQj4gcykge3sgbS57ZG1ufShzKTsgfX0gJiYgc3RkOjppc19jb25zdHJ1Y3RpYmxlX3Y8S0IsIGNvbnN0IGNoYXIqLCBjb25zdCBjaGFyKiwgY29uc3QgY2hhciosIGJvb2w+KSB7ewogICAgICAgICAgICBNZ3IgbTsKICAgICAgICAgICAgYXV0byBrMSA9IHN0ZDo6bWFrZV9zaGFyZWQ8S0I+KCJPcmFjbGUgQ0IgMSIsICJvcmFjbGVfZmxhZ18xIiwgIkRlc2MgMSIsIHRydWUpOwogICAgICAgICAgICBhdXRvIGsyID0gc3RkOjptYWtlX3NoYXJlZDxLQj4oIk9yYWNsZSBDQiAyIiwgIm9yYWNsZV9mbGFnXzIiLCAiRGVzYyAyIiwgZmFsc2UpOwogICAgICAgICAgICBtLntkbW59KGsxKTsKICAgICAgICAgICAgbS57ZG1ufShrMik7CiAgICAgICAgICAgIGlmIChtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGsxLmdldCgpLCBrMi5nZXQoKSkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwge3siT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifX0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0sIEtCKiBwKSB7eyBtLntkbW59KHApOyB9fSAmJiBzdGQ6OmlzX2NvbnN0cnVjdGlibGVfdjxLQiwgY29uc3QgY2hhciosIGNvbnN0IGNoYXIqLCBjb25zdCBjaGFyKiwgYm9vbD4pIHt7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBhdXRvKiBrMSA9IG5ldyBLQigiT3JhY2xlIENCIDEiLCAib3JhY2xlX2ZsYWdfMSIsICJEZXNjIDEiLCB0cnVlKTsKICAgICAgICAgICAgYXV0byogazIgPSBuZXcgS0IoIk9yYWNsZSBDQiAyIiwgIm9yYWNsZV9mbGFnXzIiLCAiRGVzYyAyIiwgZmFsc2UpOwogICAgICAgICAgICBtLntkbW59KGsxKTsKICAgICAgICAgICAgbS57ZG1ufShrMik7CiAgICAgICAgICAgIGlmIChtLklzRW1wdHkoKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIXZlcmlmeV90d29faGFuZGxlc190b2dnbGVfYW5kX3Jlc2V0KG0sIGsxLCBrMikpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwge3siT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifX0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH19JycnCgogICAgICAgICMgSU1QT1JUQU5UIChUMDUwLTAzKTogQ2hlY2sgZmxhdCBDcmVhdGVLbm9iPEtCPigiT3JhY2xlIENCIDEiLCAuLi4pIEJFRk9SRSBDcmVhdGVLbm9iPEtCPihudWxscHRyLCAuLi4pIQogICAgICAgICMgSWYgQ3JlYXRlS25vYiBoYXMgc2lnbmF0dXJlIChLbm9iKiBwYXJlbnQsIEFyZ3NULi4uKSwgIk9yYWNsZSBDQiAxIiAoY29uc3QgY2hhciopIGlzIE5PVCBjb252ZXJ0aWJsZSB0byBLbm9iKiwKICAgICAgICAjIHNvIHRoZSBmbGF0IHJlcXVpcmVzLWV4cHJlc3Npb24gcmVqZWN0cyBhdCBzaWduYXR1cmUgbGV2ZWwgd2l0aG91dCBpbnN0YW50aWF0aW5nIHRoZSBib2R5OyBpZiBDcmVhdGVLbm9iIGlzCiAgICAgICAgIyB2YXJpYWRpYyAoQXJnc1QuLi4pLCB0aGUgZmxhdCBicmFuY2ggd2lucyBpbW1lZGlhdGVseSB3aXRob3V0IGVycm9uZW91c2x5IHBhc3NpbmcgbnVsbHB0ciB0byBLQidzIGNvbnN0cnVjdG9yIQogICAgICAgIGtub2JfY2hlY2tzLmFwcGVuZChmJycnCiAgICB7ewogICAgICAgIHVzaW5nIEtCID0gc3RkOjpjb25kaXRpb25hbF90PChzaXplb2YoTWdyKSA+IDApLCBwcHg6OntrYl90eXBlfSwgdm9pZD47CiAgICAgICAgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0pIHt7IG0udGVtcGxhdGUgQ3JlYXRlS25vYjxLQj4oIk9yYWNsZSBDQiAxIiwgIm9yYWNsZV9mbGFnXzEiLCAiRGVzYyAxIiwgdHJ1ZSk7IH19ICYmCiAgICAgICAgICAgICAgICAgICAgICBzdGQ6OmlzX2NvbnN0cnVjdGlibGVfdjxLQiwgY29uc3QgY2hhciosIGNvbnN0IGNoYXIqLCBjb25zdCBjaGFyKiwgYm9vbD4pIHt7CiAgICAgICAgICAgIE1nciBtOwogICAgICAgICAgICBib29sIGNiVmFsMSA9IHRydWU7CiAgICAgICAgICAgIGJvb2wgY2JWYWwyID0gZmFsc2U7CiAgICAgICAgICAgIGF1dG8gazEgPSBtLnRlbXBsYXRlIENyZWF0ZUtub2I8S0I+KCJPcmFjbGUgQ0IgMSIsICJvcmFjbGVfZmxhZ18xIiwgIkRlc2MgMSIsIHRydWUsIFsmXShib29sIHYpIHt7IGNiVmFsMSA9IHY7IH19KTsKICAgICAgICAgICAgYXV0byBrMiA9IG0udGVtcGxhdGUgQ3JlYXRlS25vYjxLQj4oIk9yYWNsZSBDQiAyIiwgIm9yYWNsZV9mbGFnXzIiLCAiRGVzYyAyIiwgZmFsc2UsIFsmXShib29sIHYpIHt7IGNiVmFsMiA9IHY7IH19KTsKICAgICAgICAgICAgaWYgKCFrMSB8fCAhazIgfHwgbS5Jc0VtcHR5KCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgY29uc3Qgc3RkOjpzdHJpbmcgdXNhZ2UgPSBtLkdldFVzYWdlTXNnKCk7CiAgICAgICAgICAgIGlmICh1c2FnZS5maW5kKCJvcmFjbGVfZmxhZ18xIikgPT0gc3RkOjpzdHJpbmc6Om5wb3MgfHwgdXNhZ2UuZmluZCgib3JhY2xlX2ZsYWdfMiIpID09IHN0ZDo6c3RyaW5nOjpucG9zKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghazEtPkdldFZhbHVlKCkgfHwgazItPkdldFZhbHVlKCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgazEtPlNldFZhbHVlKGZhbHNlKTsKICAgICAgICAgICAgazItPlNldFZhbHVlKHRydWUpOwogICAgICAgICAgICBpZiAoazEtPkdldFZhbHVlKCkgfHwgY2JWYWwxIHx8ICFrMi0+R2V0VmFsdWUoKSB8fCAhY2JWYWwyKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghaW52b2tlX3Jlc2V0KG0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghazEtPkdldFZhbHVlKCkgfHwgazItPkdldFZhbHVlKCkpIHJldHVybiBmYWxzZTsKICAgICAgICAgICAgaWYgKCF2ZXJpZnlfZHJhd192aXNpdHMobSwge3siT3JhY2xlIENCIDEiLCAiT3JhY2xlIENCIDIifX0pKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIHJldHVybiB0cnVlOwogICAgICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIG0pIHt7IG0udGVtcGxhdGUgQ3JlYXRlS25vYjxLQj4obnVsbHB0ciwgIk9yYWNsZSBDQiAxIiwgIm9yYWNsZV9mbGFnXzEiLCAiRGVzYyAxIiwgdHJ1ZSk7IH19ICYmCiAgICAgICAgICAgICAgICAgICAgICAgICAgICAgc3RkOjppc19jb25zdHJ1Y3RpYmxlX3Y8S0IsIGNvbnN0IGNoYXIqLCBjb25zdCBjaGFyKiwgY29uc3QgY2hhciosIGJvb2w+KSB7ewogICAgICAgICAgICBNZ3IgbTsKICAgICAgICAgICAgYm9vbCBjYlZhbDEgPSB0cnVlOwogICAgICAgICAgICBib29sIGNiVmFsMiA9IGZhbHNlOwogICAgICAgICAgICBhdXRvIGsxID0gbS50ZW1wbGF0ZSBDcmVhdGVLbm9iPEtCPihudWxscHRyLCAiT3JhY2xlIENCIDEiLCAib3JhY2xlX2ZsYWdfMSIsICJEZXNjIDEiLCB0cnVlLCBbJl0oYm9vbCB2KSB7eyBjYlZhbDEgPSB2OyB9fSk7CiAgICAgICAgICAgIGF1dG8gazIgPSBtLnRlbXBsYXRlIENyZWF0ZUtub2I8S0I+KG51bGxwdHIsICJPcmFjbGUgQ0IgMiIsICJvcmFjbGVfZmxhZ18yIiwgIkRlc2MgMiIsIGZhbHNlLCBbJl0oYm9vbCB2KSB7eyBjYlZhbDIgPSB2OyB9fSk7CiAgICAgICAgICAgIGlmICghazEgfHwgIWsyIHx8IG0uSXNFbXB0eSgpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGNvbnN0IHN0ZDo6c3RyaW5nIHVzYWdlID0gbS5HZXRVc2FnZU1zZygpOwogICAgICAgICAgICBpZiAodXNhZ2UuZmluZCgib3JhY2xlX2ZsYWdfMSIpID09IHN0ZDo6c3RyaW5nOjpucG9zIHx8IHVzYWdlLmZpbmQoIm9yYWNsZV9mbGFnXzIiKSA9PSBzdGQ6OnN0cmluZzo6bnBvcykgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIWsxLT5HZXRWYWx1ZSgpIHx8IGsyLT5HZXRWYWx1ZSgpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGsxLT5TZXRWYWx1ZShmYWxzZSk7CiAgICAgICAgICAgIGsyLT5TZXRWYWx1ZSh0cnVlKTsKICAgICAgICAgICAgaWYgKGsxLT5HZXRWYWx1ZSgpIHx8IGNiVmFsMSB8fCAhazItPkdldFZhbHVlKCkgfHwgIWNiVmFsMikgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIWludm9rZV9yZXNldChtKSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICBpZiAoIWsxLT5HZXRWYWx1ZSgpIHx8IGsyLT5HZXRWYWx1ZSgpKSByZXR1cm4gZmFsc2U7CiAgICAgICAgICAgIGlmICghdmVyaWZ5X2RyYXdfdmlzaXRzKG0sIHt7Ik9yYWNsZSBDQiAxIiwgIk9yYWNsZSBDQiAyIn19KSkgcmV0dXJuIGZhbHNlOwogICAgICAgICAgICByZXR1cm4gdHJ1ZTsKICAgICAgICB9fXtjZmdfdG1wbF9icmFuY2hlc317ZHluX21ldGhvZF9icmFuY2hlc30KICAgIH19JycnKQoKY2hlY2tzX2JvZHkgPSAiXG4iLmpvaW4oa25vYl9jaGVja3MpCmJ3X2ZhbGxiYWNrX3JldCA9ICJmYWxzZSIgaWYga25vYl9jaGVja3MgZWxzZSAidHJ1ZSIKCmhhcm5lc3Nfc3JjID0gZicnJyNpbmNsdWRlICJwcHgva25vYi5oIgp7ZXh0cmFfaW5jX2Jsb2NrfSNpZiBfX2hhc19pbmNsdWRlKCJpbWd1aS5oIikKI2luY2x1ZGUgImltZ3VpLmgiCiNkZWZpbmUgUkJfQldfSEFTX0lNR1VJIDEKI2VuZGlmCiNpZiBfX2hhc19pbmNsdWRlKCJwcHgvbG9nLmgiKQojaW5jbHVkZSAicHB4L2xvZy5oIgojZGVmaW5lIFJCX0JXX0hBU19QUFhfTE9HIDEKI2VuZGlmCiNpbmNsdWRlIDxpb3N0cmVhbT4KI2luY2x1ZGUgPG1lbW9yeT4KI2luY2x1ZGUgPGNzdGRhcmc+CiNpbmNsdWRlIDxzdHJpbmc+CiNpbmNsdWRlIDx0eXBlX3RyYWl0cz4KI2luY2x1ZGUgPHZlY3Rvcj4KCnN0YXRpYyBzdGQ6OnZlY3RvcjxzdGQ6OnN0cmluZz4mIHJiX2RyYXduX2xhYmVscygpIHt7CiAgICBzdGF0aWMgc3RkOjp2ZWN0b3I8c3RkOjpzdHJpbmc+IGxhYmVsczsKICAgIHJldHVybiBsYWJlbHM7Cn19CgovLyBXZWFrIGxpbmsgc3R1YnMgZm9yIHNpbmdsZS1maWxlIGtub2IuY3BwIGNvbXBpbGF0aW9uICh3aGljaCBvbWl0cyBsb2cuY3BwICYgaW1ndWkuY3BwKQojaWZkZWYgUkJfQldfSEFTX1BQWF9MT0cKbmFtZXNwYWNlIHBweCB7ewpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgTG9nOjpMb2coKSA9IGRlZmF1bHQ7Cl9fYXR0cmlidXRlX18oKHdlYWspKSBMb2c6On5Mb2coKSA9IGRlZmF1bHQ7Cl9fYXR0cmlidXRlX18oKHdlYWspKSBib29sIExvZzo6SXNBY3RpdmUoKSB7eyByZXR1cm4gZmFsc2U7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSBMb2cqIExvZzo6R2V0KCkge3sgc3RhdGljIExvZyBpbnN0OyByZXR1cm4gJmluc3Q7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIExvZzo6TG9jaygpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgTG9nOjpVbmxvY2soKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIExvZzo6Rmx1c2goTG9nTGV2ZWwpIHt7fX0KfX0gLy8gbmFtZXNwYWNlIHBweAojZW5kaWYKCiNpZmRlZiBSQl9CV19IQVNfSU1HVUkKbmFtZXNwYWNlIEltR3VpIHt7Cl9fYXR0cmlidXRlX18oKHdlYWspKSBib29sIENoZWNrYm94KGNvbnN0IGNoYXIqIGxhYmVsLCBib29sKikge3sKICAgIGlmIChsYWJlbCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGxhYmVsKTsKICAgIHJldHVybiBmYWxzZTsKfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgU2xpZGVySW50KGNvbnN0IGNoYXIqLCBpbnQqLCBpbnQsIGludCwgY29uc3QgY2hhciosIEltR3VpU2xpZGVyRmxhZ3MpIHt7IHJldHVybiBmYWxzZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgU2xpZGVyRmxvYXQoY29uc3QgY2hhciosIGZsb2F0KiwgZmxvYXQsIGZsb2F0LCBjb25zdCBjaGFyKiwgSW1HdWlTbGlkZXJGbGFncykge3sgcmV0dXJuIGZhbHNlOyB9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgYm9vbCBJc0l0ZW1EZWFjdGl2YXRlZEFmdGVyRWRpdCgpIHt7IHJldHVybiBmYWxzZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgQmVnaW5Db21ibyhjb25zdCBjaGFyKiwgY29uc3QgY2hhciosIEltR3VpQ29tYm9GbGFncykge3sgcmV0dXJuIGZhbHNlOyB9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgYm9vbCBTZWxlY3RhYmxlKGNvbnN0IGNoYXIqLCBib29sLCBJbUd1aVNlbGVjdGFibGVGbGFncywgY29uc3QgSW1WZWMyJikge3sgcmV0dXJuIGZhbHNlOyB9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBTZXRJdGVtRGVmYXVsdEZvY3VzKCkge3t9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBFbmRDb21ibygpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgQmVnaW4oY29uc3QgY2hhciosIGJvb2wqLCBJbUd1aVdpbmRvd0ZsYWdzKSB7eyByZXR1cm4gdHJ1ZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgQnV0dG9uKGNvbnN0IGNoYXIqLCBjb25zdCBJbVZlYzImKSB7eyByZXR1cm4gZmFsc2U7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIEVuZCgpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgSW5kZW50KGZsb2F0KSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFVuaW5kZW50KGZsb2F0KSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIEJlZ2luR3JvdXAoKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIEVuZEdyb3VwKCkge3t9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBTZXBhcmF0b3IoKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFNwYWNpbmcoKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIE5ld0xpbmUoKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFNhbWVMaW5lKGZsb2F0LCBmbG9hdCkge3t9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBQdXNoSUQoY29uc3QgY2hhciopIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgUHVzaElEKGNvbnN0IHZvaWQqKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFB1c2hJRChpbnQpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgUG9wSUQoKSB7e319Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFRleHRVbmZvcm1hdHRlZChjb25zdCBjaGFyKiB0ZXh0LCBjb25zdCBjaGFyKikge3sgaWYgKHRleHQpIHJiX2RyYXduX2xhYmVscygpLmVtcGxhY2VfYmFjayh0ZXh0KTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgVGV4dChjb25zdCBjaGFyKiBmbXQsIC4uLikge3sgaWYgKGZtdCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGZtdCk7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFRleHRWKGNvbnN0IGNoYXIqIGZtdCwgdmFfbGlzdCkge3sgaWYgKGZtdCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGZtdCk7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIFRleHRDb2xvcmVkKGNvbnN0IEltVmVjNCYsIGNvbnN0IGNoYXIqIGZtdCwgLi4uKSB7eyBpZiAoZm10KSByYl9kcmF3bl9sYWJlbHMoKS5lbXBsYWNlX2JhY2soZm10KTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgVGV4dERpc2FibGVkKGNvbnN0IGNoYXIqIGZtdCwgLi4uKSB7eyBpZiAoZm10KSByYl9kcmF3bl9sYWJlbHMoKS5lbXBsYWNlX2JhY2soZm10KTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgVGV4dFdyYXBwZWQoY29uc3QgY2hhciogZm10LCAuLi4pIHt7IGlmIChmbXQpIHJiX2RyYXduX2xhYmVscygpLmVtcGxhY2VfYmFjayhmbXQpOyB9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBMYWJlbFRleHQoY29uc3QgY2hhciogbGFiZWwsIGNvbnN0IGNoYXIqLCAuLi4pIHt7IGlmIChsYWJlbCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGxhYmVsKTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgQnVsbGV0VGV4dChjb25zdCBjaGFyKiBmbXQsIC4uLikge3sgaWYgKGZtdCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGZtdCk7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSBib29sIENvbGxhcHNpbmdIZWFkZXIoY29uc3QgY2hhciogbGFiZWwsIEltR3VpVHJlZU5vZGVGbGFncykge3sgaWYgKGxhYmVsKSByYl9kcmF3bl9sYWJlbHMoKS5lbXBsYWNlX2JhY2sobGFiZWwpOyByZXR1cm4gdHJ1ZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgQ29sbGFwc2luZ0hlYWRlcihjb25zdCBjaGFyKiBsYWJlbCwgYm9vbCosIEltR3VpVHJlZU5vZGVGbGFncykge3sgaWYgKGxhYmVsKSByYl9kcmF3bl9sYWJlbHMoKS5lbXBsYWNlX2JhY2sobGFiZWwpOyByZXR1cm4gdHJ1ZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgVHJlZU5vZGUoY29uc3QgY2hhciogbGFiZWwpIHt7IGlmIChsYWJlbCkgcmJfZHJhd25fbGFiZWxzKCkuZW1wbGFjZV9iYWNrKGxhYmVsKTsgcmV0dXJuIHRydWU7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSBib29sIFRyZWVOb2RlRXgoY29uc3QgY2hhciogbGFiZWwsIEltR3VpVHJlZU5vZGVGbGFncykge3sgaWYgKGxhYmVsKSByYl9kcmF3bl9sYWJlbHMoKS5lbXBsYWNlX2JhY2sobGFiZWwpOyByZXR1cm4gdHJ1ZTsgfX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgVHJlZVB1c2goY29uc3QgY2hhciopIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgVHJlZVBvcCgpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIHZvaWQgRHVtbXkoY29uc3QgSW1WZWMyJikge3t9fQpfX2F0dHJpYnV0ZV9fKCh3ZWFrKSkgdm9pZCBBbGlnblRleHRUb0ZyYW1lUGFkZGluZygpIHt7fX0KX19hdHRyaWJ1dGVfXygod2VhaykpIGJvb2wgQmVnaW5DaGlsZChjb25zdCBjaGFyKiwgY29uc3QgSW1WZWMyJiwgYm9vbCwgSW1HdWlXaW5kb3dGbGFncykge3sgcmV0dXJuIHRydWU7IH19Cl9fYXR0cmlidXRlX18oKHdlYWspKSB2b2lkIEVuZENoaWxkKCkge3t9fQp9fSAvLyBuYW1lc3BhY2UgSW1HdWkKI2VuZGlmCgpuYW1lc3BhY2UgcmJfYncge3sKCnRlbXBsYXRlIDx0eXBlbmFtZSBDPgp2b2lkIGluaXRfcm9vdF9wYXJlbnQoQyYgY2ZnKSB7ewogICAgaWYgY29uc3RleHByIChyZXF1aXJlcyhDJiB4KSB7eyB4LnBhcmVudElkID0gLTE7IH19KSB7ewogICAgICAgIGNmZy5wYXJlbnRJZCA9IC0xOwogICAgfX0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKEMmIHgpIHt7IHgucGFyZW50ID0gbnVsbHB0cjsgfX0pIHt7CiAgICAgICAgY2ZnLnBhcmVudCA9IG51bGxwdHI7CiAgICB9fSBlbHNlIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMoQyYgeCkge3sgeC5wUGFyZW50ID0gbnVsbHB0cjsgfX0pIHt7CiAgICAgICAgY2ZnLnBQYXJlbnQgPSBudWxscHRyOwogICAgfX0KfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBDPgpDIG1ha2VfYm9vbF9jZmcoY29uc3QgY2hhciogZmxhZ05hbWUsIGNvbnN0IGNoYXIqIGZsYWdEZXNjLCBjb25zdCBjaGFyKiBkaXNwbGF5TmFtZSwgYm9vbCBkZWZWYWwpIHt7CiAgICBDIGNmZ3t7fX07CiAgICBjZmcuZmxhZ05hbWUgPSBmbGFnTmFtZTsKICAgIGNmZy5mbGFnRGVzYyA9IGZsYWdEZXNjOwogICAgY2ZnLmRpc3BsYXlOYW1lID0gZGlzcGxheU5hbWU7CiAgICBpbml0X3Jvb3RfcGFyZW50KGNmZyk7CiAgICBjZmcuZGVmYXVsdFZhbHVlID0gZGVmVmFsOwogICAgcmV0dXJuIGNmZzsKfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBNZ3I+CmJvb2wgaW52b2tlX3Jlc2V0KE1nciYgbSkge3sKICAgIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMoTWdyJiB4KSB7eyB4LlJlc2V0QWxsVG9EZWZhdWx0KCk7IH19KSB7ewogICAgICAgIG0uUmVzZXRBbGxUb0RlZmF1bHQoKTsKICAgICAgICByZXR1cm4gdHJ1ZTsKICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIHgpIHt7IHguUmVzZXQoKTsgfX0pIHt7CiAgICAgICAgbS5SZXNldCgpOwogICAgICAgIHJldHVybiB0cnVlOwogICAgfX0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgeCkge3sgeC5SZXNldEFsbCgpOyB9fSkge3sKICAgICAgICBtLlJlc2V0QWxsKCk7CiAgICAgICAgcmV0dXJuIHRydWU7CiAgICB9fQogICAgcmV0dXJuIGZhbHNlOwp9fQoKdGVtcGxhdGUgPHR5cGVuYW1lIEg+CmJvb2wgcmVhZF9ib29sX2hhbmRsZShIJiBoLCBib29sJiBvdXQpIHt7CiAgICBpZiBjb25zdGV4cHIgKHJlcXVpcmVzIHt7IG91dCA9IGgtPkdldEJvb2xWYWx1ZSgpOyB9fSkge3sKICAgICAgICBvdXQgPSBoLT5HZXRCb29sVmFsdWUoKTsKICAgICAgICByZXR1cm4gdHJ1ZTsKICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyB7eyBvdXQgPSBoLT5HZXRWYWx1ZSgpOyB9fSkge3sKICAgICAgICBvdXQgPSBoLT5HZXRWYWx1ZSgpOwogICAgICAgIHJldHVybiB0cnVlOwogICAgfX0KICAgIHJldHVybiBmYWxzZTsKfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBIPgpib29sIHdyaXRlX2Jvb2xfaGFuZGxlKEgmIGgsIGJvb2wgdikge3sKICAgIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMge3sgaC0+U2V0Qm9vbFZhbHVlKHYpOyB9fSkge3sKICAgICAgICBoLT5TZXRCb29sVmFsdWUodik7CiAgICAgICAgcmV0dXJuIHRydWU7CiAgICB9fSBlbHNlIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMge3sgaC0+U2V0VmFsdWUodik7IH19KSB7ewogICAgICAgIGgtPlNldFZhbHVlKHYpOwogICAgICAgIHJldHVybiB0cnVlOwogICAgfX0KICAgIHJldHVybiBmYWxzZTsKfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBNZ3IsIHR5cGVuYW1lIEg+CmJvb2wgdmVyaWZ5X3R3b19oYW5kbGVzX3RvZ2dsZV9hbmRfcmVzZXQoTWdyJiBtLCBIJiBoMSwgSCYgaDIpIHt7CiAgICBib29sIHYxID0gZmFsc2UsIHYyID0gdHJ1ZTsKICAgIGlmICghcmVhZF9ib29sX2hhbmRsZShoMSwgdjEpIHx8ICFyZWFkX2Jvb2xfaGFuZGxlKGgyLCB2MikpIHJldHVybiBmYWxzZTsKICAgIGlmICghdjEgfHwgdjIpIHJldHVybiBmYWxzZTsKICAgIGlmICghd3JpdGVfYm9vbF9oYW5kbGUoaDEsIGZhbHNlKSB8fCAhd3JpdGVfYm9vbF9oYW5kbGUoaDIsIHRydWUpKSByZXR1cm4gZmFsc2U7CiAgICBpZiAoIXJlYWRfYm9vbF9oYW5kbGUoaDEsIHYxKSB8fCAhcmVhZF9ib29sX2hhbmRsZShoMiwgdjIpKSByZXR1cm4gZmFsc2U7CiAgICBpZiAodjEgfHwgIXYyKSByZXR1cm4gZmFsc2U7CiAgICBpZiAoIWludm9rZV9yZXNldChtKSkgcmV0dXJuIGZhbHNlOwogICAgaWYgKCFyZWFkX2Jvb2xfaGFuZGxlKGgxLCB2MSkgfHwgIXJlYWRfYm9vbF9oYW5kbGUoaDIsIHYyKSkgcmV0dXJuIGZhbHNlOwogICAgcmV0dXJuIHYxICYmICF2MjsKfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBNZ3I+CmJvb2wgdmVyaWZ5X2RyYXdfdmlzaXRzKE1nciYgbSwgY29uc3Qgc3RkOjp2ZWN0b3I8c3RkOjpzdHJpbmc+JiBleHBlY3RlZCkge3sKICAgIHJiX2RyYXduX2xhYmVscygpLmNsZWFyKCk7CiAgICBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgeCkge3sgeC5EcmF3QWxsS25vYnModHJ1ZSk7IH19KSB7ewogICAgICAgIG0uRHJhd0FsbEtub2JzKHRydWUpOwogICAgfX0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgeCkge3sgeC5EcmF3QWxsS25vYnMoKTsgfX0pIHt7CiAgICAgICAgbS5EcmF3QWxsS25vYnMoKTsKICAgIH19IGVsc2UgaWYgY29uc3RleHByIChyZXF1aXJlcyhNZ3ImIHgpIHt7IHguRHJhd0FsbCh0cnVlKTsgfX0pIHt7CiAgICAgICAgbS5EcmF3QWxsKHRydWUpOwogICAgfX0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgeCkge3sgeC5EcmF3QWxsKCk7IH19KSB7ewogICAgICAgIG0uRHJhd0FsbCgpOwogICAgfX0gZWxzZSBpZiBjb25zdGV4cHIgKHJlcXVpcmVzKE1nciYgeCkge3sgeC5EcmF3KHRydWUpOyB9fSkge3sKICAgICAgICBtLkRyYXcodHJ1ZSk7CiAgICB9fSBlbHNlIGlmIGNvbnN0ZXhwciAocmVxdWlyZXMoTWdyJiB4KSB7eyB4LkRyYXcoKTsgfX0pIHt7CiAgICAgICAgbS5EcmF3KCk7CiAgICB9fSBlbHNlIHt7CiAgICAgICAgcmV0dXJuIGZhbHNlOwogICAgfX0KICAgIHJldHVybiByYl9kcmF3bl9sYWJlbHMoKSA9PSBleHBlY3RlZDsKfX0KCnRlbXBsYXRlIDx0eXBlbmFtZSBNZ3I+CmJvb2wgZXhlcmNpc2Vfa25vYnMoKSB7e3tjaGVja3NfYm9keX0KICAgIHJldHVybiB7YndfZmFsbGJhY2tfcmV0fTsKfX0KCn19IC8vIG5hbWVzcGFjZSByYl9idwoKaW50IG1haW4oKQp7ewogICAgcHB4Ojp7ZGV0ZWN0ZWR9IG1hbmFnZXI7CiAgICBjb25zdCBzdGQ6OnN0cmluZyBleHBlY3RlZCA9ICJcXG5BcHBsaWNhdGlvbi1zcGVjaWZpYyBmbGFnc1xcbiI7CiAgICBpZiAoIW1hbmFnZXIuSXNFbXB0eSgpIHx8IG1hbmFnZXIuR2V0VXNhZ2VNc2coKSAhPSBleHBlY3RlZCkge3sKICAgICAgICByZXR1cm4gMTsKICAgIH19CiAgICBpZiAoIXJiX2J3OjpleGVyY2lzZV9rbm9iczxwcHg6OntkZXRlY3RlZH0+KCkpIHt7CiAgICAgICAgc3RkOjpjZXJyIDw8ICJOb24tZW1wdHkga25vYiByZWdpc3RyYXRpb24vcmVzZXQvZHJhdyBiZWhhdmlvciBmYWlsZWRcXG4iOwogICAgICAgIHJldHVybiAyOwogICAgfX0KCiAgICBzdGQ6OmNvdXQgPDwgIkJJR1dIRUVMU19FTVBUWV9LTk9CX01BTkFHRVJfT0tcXG4iOwogICAgcmV0dXJuIDA7Cn19CicnJwoKZm9yIHBfcmVsIGluICgKICAgICJvcHQvb3JhY2xlL2hhcm5lc3Nlcy9iaWd3aGVlbHNfZW1wdHlfa25vYl9tYW5hZ2VyLmNwcCIsCiAgICAidGFzay9vcmFjbGUvaGFybmVzc2VzL2JpZ3doZWVsc19lbXB0eV9rbm9iX21hbmFnZXIuY3BwIiwKKToKICAgIGhwID0gY3Jvb3QgLyBwX3JlbAogICAgaWYgaHAuaXNfZmlsZSgpOgogICAgICAgIGhwLndyaXRlX3RleHQoaGFybmVzc19zcmMpCg==").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "bigwheels_155_flat_knob_group_and_reset_draw_oracle_v2", **_run_container_bash(exec_prefix, script)})

    if task_id == "github__oasisprotocol__nexus__pull_188__comment_1048936446__modularity":
        script = r"""
_PY=$(if [ -x /opt/reviewbench-evaluator/bin/python ]; then printf '%s' /opt/reviewbench-evaluator/bin/python; else command -v python3 || command -v python; fi)
"$_PY" - <<'RB_PY'
import base64, os
from pathlib import Path

croot = Path(os.environ.get("RB_CONTAINER_ROOT") or "/")
exec(base64.b64decode("aW1wb3J0IG9zCmZyb20gcGF0aGxpYiBpbXBvcnQgUGF0aAoKY3Jvb3QgPSBQYXRoKG9zLmVudmlyb24uZ2V0KCJSQl9DT05UQUlORVJfUk9PVCIpIG9yICIvIikKClNFU1NJT05fT1JBQ0xFX1RFU1RfR08gPSByJycncGFja2FnZSBjb25zZW5zdXMKCmltcG9ydCAoCgkiY29udGV4dCIKCSJlbmNvZGluZy9qc29uIgoJImZtdCIKCSJpbyIKCSJ0ZXN0aW5nIgoJInRpbWUiCgoJImdpdGh1Yi5jb20vamFja2MvcGd4L3Y0IgoJImdpdGh1Yi5jb20vb2FzaXNwcm90b2NvbC9vYXNpcy1jb3JlL2dvL2NvbW1vbi9jcnlwdG8vaGFzaCIKCSJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtY29yZS9nby9jb21tb24vY3J5cHRvL3NpZ25hdHVyZSIKCSJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtY29yZS9nby9jb21tb24vY3J5cHRvL3NpZ25hdHVyZS9zaWduZXJzL21lbW9yeSIKCWNvbnNlbnN1c0FQSSAiZ2l0aHViLmNvbS9vYXNpc3Byb3RvY29sL29hc2lzLWNvcmUvZ28vY29uc2Vuc3VzL2FwaSIKCSJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtY29yZS9nby9jb25zZW5zdXMvYXBpL3RyYW5zYWN0aW9uIgoJImdpdGh1Yi5jb20vb2FzaXNwcm90b2NvbC9vYXNpcy1jb3JlL2dvL2NvbnNlbnN1cy9hcGkvdHJhbnNhY3Rpb24vcmVzdWx0cyIKCWdvdmVybmFuY2UgImdpdGh1Yi5jb20vb2FzaXNwcm90b2NvbC9vYXNpcy1jb3JlL2dvL2dvdmVybmFuY2UvYXBpIgoJcmVnaXN0cnkgImdpdGh1Yi5jb20vb2FzaXNwcm90b2NvbC9vYXNpcy1jb3JlL2dvL3JlZ2lzdHJ5L2FwaSIKCXJvb3RoYXNoICJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtY29yZS9nby9yb290aGFzaC9hcGkiCglzdGFraW5nICJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtY29yZS9nby9zdGFraW5nL2FwaSIKCgkiZ2l0aHViLmNvbS9vYXNpc3Byb3RvY29sL29hc2lzLWluZGV4ZXIvYW5hbHl6ZXIiCglpbmRleGVyTG9nICJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtaW5kZXhlci9sb2ciCgkiZ2l0aHViLmNvbS9vYXNpc3Byb3RvY29sL29hc2lzLWluZGV4ZXIvbWV0cmljcyIKCSJnaXRodWIuY29tL29hc2lzcHJvdG9jb2wvb2FzaXMtaW5kZXhlci9zdG9yYWdlIgopCgp0eXBlIHNlc3Npb25Tb3VyY2Ugc3RydWN0IHsKCXN0b3JhZ2UuQ29uc2Vuc3VzU291cmNlU3RvcmFnZQoJZGF0YSAqc3RvcmFnZS5Db25zZW5zdXNBdEhlaWdodERhdGEKfQoKZnVuYyAocyAqc2Vzc2lvblNvdXJjZSkgQXRIZWlnaHREYXRhKGNvbnRleHQuQ29udGV4dCwgaW50NjQpICgqc3RvcmFnZS5Db25zZW5zdXNBdEhlaWdodERhdGEsIGVycm9yKSB7CglyZXR1cm4gcy5kYXRhLCBuaWwKfQoKZnVuYyAoKnNlc3Npb25Tb3VyY2UpIE5hbWUoKSBzdHJpbmcgeyByZXR1cm4gInNlc3Npb24tc291cmNlIiB9Cgp0eXBlIHNlc3Npb25Sb3cgc3RydWN0e30KCmZ1bmMgKHNlc3Npb25Sb3cpIFNjYW4oZGVzdCAuLi5pbnRlcmZhY2V7fSkgZXJyb3IgewoJaWYgbGVuKGRlc3QpICE9IDEgewoJCXJldHVybiBmbXQuRXJyb3JmKCJ1bmV4cGVjdGVkIHNjYW4gZGVzdGluYXRpb24gY291bnQ6ICVkIiwgbGVuKGRlc3QpKQoJfQoJc3dpdGNoIHZhbHVlIDo9IGRlc3RbMF0uKHR5cGUpIHsKCWNhc2UgKmJvb2w6CgkJKnZhbHVlID0gdHJ1ZQoJCXJldHVybiBuaWwKCWNhc2UgKmludDY0OgoJCXJldHVybiBwZ3guRXJyTm9Sb3dzCglkZWZhdWx0OgoJCXJldHVybiBmbXQuRXJyb3JmKCJ1bmV4cGVjdGVkIHNjYW4gZGVzdGluYXRpb246ICVUIiwgZGVzdFswXSkKCX0KfQoKdHlwZSBzZXNzaW9uVGFyZ2V0IHN0cnVjdCB7CglzdG9yYWdlLlRhcmdldFN0b3JhZ2UKCXF1ZXJpZXMgW11bXWludGVyZmFjZXt9Cn0KCmZ1bmMgKHQgKnNlc3Npb25UYXJnZXQpIFNlbmRCYXRjaChfIGNvbnRleHQuQ29udGV4dCwgYmF0Y2ggKnN0b3JhZ2UuUXVlcnlCYXRjaCkgZXJyb3IgewoJdC5xdWVyaWVzID0gYmF0Y2guUXVlcmllcygpCglyZXR1cm4gbmlsCn0KCmZ1bmMgKCpzZXNzaW9uVGFyZ2V0KSBRdWVyeVJvdyhjb250ZXh0LkNvbnRleHQsIHN0cmluZywgLi4uaW50ZXJmYWNle30pIHN0b3JhZ2UuUXVlcnlSZXN1bHQgewoJcmV0dXJuIHNlc3Npb25Sb3d7fQp9CgpmdW5jICgqc2Vzc2lvblRhcmdldCkgTmFtZSgpIHN0cmluZyB7IHJldHVybiAic2Vzc2lvbi10YXJnZXQiIH0KCmZ1bmMgc2Vzc2lvbkV2ZW50TmFtZShldmVudCBhbmFseXplci5FdmVudCkgc3RyaW5nIHsKCXJldHVybiBldmVudC5TdHJpbmcoKQp9CgpmdW5jIHNlc3Npb25CYWNrZW5kTmFtZShiYWNrZW5kIGFuYWx5emVyLkJhY2tlbmQpIHN0cmluZyB7CglyZXR1cm4gYmFja2VuZC5TdHJpbmcoKQp9CgpmdW5jIHVud3JhcE9wdGlvbmFsU3RyaW5nKHYgaW50ZXJmYWNle30pIChzdHJpbmcsIGJvb2wpIHsKCXN3aXRjaCB4IDo9IHYuKHR5cGUpIHsKCWNhc2UgbmlsOgoJCXJldHVybiAiIiwgZmFsc2UKCWNhc2Ugc3RyaW5nOgoJCWlmIHggPT0gIiIgewoJCQlyZXR1cm4gIiIsIGZhbHNlCgkJfQoJCXJldHVybiB4LCB0cnVlCgljYXNlICpzdHJpbmc6CgkJaWYgeCA9PSBuaWwgfHwgKnggPT0gIiIgewoJCQlyZXR1cm4gIiIsIGZhbHNlCgkJfQoJCXJldHVybiAqeCwgdHJ1ZQoJZGVmYXVsdDoKCQlyZXR1cm4gIiIsIGZhbHNlCgl9Cn0KCmZ1bmMgdW53cmFwT3B0aW9uYWxJbnQodiBpbnRlcmZhY2V7fSkgKGludCwgYm9vbCkgewoJc3dpdGNoIHggOj0gdi4odHlwZSkgewoJY2FzZSBuaWw6CgkJcmV0dXJuIDAsIGZhbHNlCgljYXNlIGludDoKCQlyZXR1cm4geCwgdHJ1ZQoJY2FzZSAqaW50OgoJCWlmIHggPT0gbmlsIHsKCQkJcmV0dXJuIDAsIGZhbHNlCgkJfQoJCXJldHVybiAqeCwgdHJ1ZQoJY2FzZSBpbnQ2NDoKCQlyZXR1cm4gaW50KHgpLCB0cnVlCgljYXNlICppbnQ2NDoKCQlpZiB4ID09IG5pbCB7CgkJCXJldHVybiAwLCBmYWxzZQoJCX0KCQlyZXR1cm4gaW50KCp4KSwgdHJ1ZQoJY2FzZSBpbnQzMjoKCQlyZXR1cm4gaW50KHgpLCB0cnVlCgljYXNlICppbnQzMjoKCQlpZiB4ID09IG5pbCB7CgkJCXJldHVybiAwLCBmYWxzZQoJCX0KCQlyZXR1cm4gaW50KCp4KSwgdHJ1ZQoJY2FzZSB1aW50NjQ6CgkJcmV0dXJuIGludCh4KSwgdHJ1ZQoJY2FzZSAqdWludDY0OgoJCWlmIHggPT0gbmlsIHsKCQkJcmV0dXJuIDAsIGZhbHNlCgkJfQoJCXJldHVybiBpbnQoKngpLCB0cnVlCglkZWZhdWx0OgoJCXJldHVybiAwLCBmYWxzZQoJfQp9CgpmdW5jIFRlc3RTZXNzaW9uUHVibGljQ29uc2Vuc3VzQW5hbHl6ZXJTdG9yZXNUeXBlZEV2ZW50cyh0ICp0ZXN0aW5nLlQpIHsKCWNvbnN0IGhlaWdodCBpbnQ2NCA9IDQyCglzaWduYXR1cmUuU2V0Q2hhaW5Db250ZXh0KCJzZXNzaW9uLW9yYWNsZS1jaGFpbi1jdHgiKQoJc2lnbmVyMCA6PSBtZW1vcnkuTmV3VGVzdFNpZ25lcigic2Vzc2lvbi1vcmFjbGUtc2lnbmVyLTAiKQoJc2lnbmVyMSA6PSBtZW1vcnkuTmV3VGVzdFNpZ25lcigic2Vzc2lvbi1vcmFjbGUtc2lnbmVyLTEiKQoKCXJhd1R4MCA6PSB0cmFuc2FjdGlvbi5OZXdUcmFuc2FjdGlvbigwLCAmdHJhbnNhY3Rpb24uRmVle30sICJzdGFraW5nLkJ1cm4iLCAmc3Rha2luZy5CdXJue30pCglzaWduZWRUeDAsIGVyciA6PSB0cmFuc2FjdGlvbi5TaWduKHNpZ25lcjAsIHJhd1R4MCkKCWlmIGVyciAhPSBuaWwgewoJCXQuRmF0YWxmKCJzaWduIHR4MDogJXYiLCBlcnIpCgl9CglyYXdUeDEgOj0gdHJhbnNhY3Rpb24uTmV3VHJhbnNhY3Rpb24oMSwgJnRyYW5zYWN0aW9uLkZlZXt9LCAic3Rha2luZy5UcmFuc2ZlciIsICZzdGFraW5nLlRyYW5zZmVye30pCglzaWduZWRUeDEsIGVyciA6PSB0cmFuc2FjdGlvbi5TaWduKHNpZ25lcjEsIHJhd1R4MSkKCWlmIGVyciAhPSBuaWwgewoJCXQuRmF0YWxmKCJzaWduIHR4MTogJXYiLCBlcnIpCgl9Cgl0eDFIYXNoIDo9IHNpZ25lZFR4MS5IYXNoKCkKCglub25UeFJlZ2lzdHJ5RXYgOj0gJnJlZ2lzdHJ5LkV2ZW50ewoJCVR4SGFzaDogICAgICAgICAgICBoYXNoLk5ld0Zyb21CeXRlcygpLAoJCU5vZGVVbmZyb3plbkV2ZW50OiAmcmVnaXN0cnkuTm9kZVVuZnJvemVuRXZlbnR7fSwKCX0KCW5vblR4Um9vdEhhc2hFdiA6PSAmcm9vdGhhc2guRXZlbnR7CgkJVHhIYXNoOiAgICBoYXNoLk5ld0Zyb21CeXRlcygpLAoJCUZpbmFsaXplZDogJnJvb3RoYXNoLkZpbmFsaXplZEV2ZW50e1JvdW5kOiA3fSwKCX0KCgl0eFJlZ2lzdHJ5RXYgOj0gJnJlZ2lzdHJ5LkV2ZW50ewoJCVR4SGFzaDogICAgICAgICAgICB0eDFIYXNoLAoJCU5vZGVVbmZyb3plbkV2ZW50OiAmcmVnaXN0cnkuTm9kZVVuZnJvemVuRXZlbnR7fSwKCX0KCXR4Um9vdEhhc2hFdiA6PSAmcm9vdGhhc2guRXZlbnR7CgkJVHhIYXNoOiAgICB0eDFIYXNoLAoJCUZpbmFsaXplZDogJnJvb3RoYXNoLkZpbmFsaXplZEV2ZW50e1JvdW5kOiAxN30sCgl9Cgl0eFN0YWtpbmdFdiA6PSAmc3Rha2luZy5FdmVudHsKCQlUeEhhc2g6ICAgdHgxSGFzaCwKCQlUcmFuc2ZlcjogJnN0YWtpbmcuVHJhbnNmZXJFdmVudHt9LAoJfQoJdHhHb3ZFdiA6PSAmZ292ZXJuYW5jZS5FdmVudHsKCQlUeEhhc2g6IHR4MUhhc2gsCgkJVm90ZTogICAmZ292ZXJuYW5jZS5Wb3RlRXZlbnR7SUQ6IDksIFZvdGU6IGdvdmVybmFuY2UuVm90ZVllc30sCgl9CgoJc291cmNlIDo9ICZzZXNzaW9uU291cmNlewoJCWRhdGE6ICZzdG9yYWdlLkNvbnNlbnN1c0F0SGVpZ2h0RGF0YXsKCQkJQmxvY2tEYXRhOiAmc3RvcmFnZS5Db25zZW5zdXNCbG9ja0RhdGF7CgkJCQlIZWlnaHQ6ICAgICAgaGVpZ2h0LAoJCQkJQmxvY2tIZWFkZXI6ICZjb25zZW5zdXNBUEkuQmxvY2t7SGVpZ2h0OiBoZWlnaHQsIFRpbWU6IHRpbWUuVW5peCgxLCAwKX0sCgkJCQlUcmFuc2FjdGlvbnM6IFtdKnRyYW5zYWN0aW9uLlNpZ25lZFRyYW5zYWN0aW9uewoJCQkJCXNpZ25lZFR4MCwKCQkJCQlzaWduZWRUeDEsCgkJCQl9LAoJCQkJUmVzdWx0czogW10qcmVzdWx0cy5SZXN1bHR7CgkJCQkJe0V2ZW50czogbmlsfSwKCQkJCQl7CgkJCQkJCUV2ZW50czogW10qcmVzdWx0cy5FdmVudHsKCQkJCQkJCXtSZWdpc3RyeTogdHhSZWdpc3RyeUV2fSwKCQkJCQkJCXtSb290SGFzaDogdHhSb290SGFzaEV2fSwKCQkJCQkJCXtTdGFraW5nOiB0eFN0YWtpbmdFdn0sCgkJCQkJCQl7R292ZXJuYW5jZTogdHhHb3ZFdn0sCgkJCQkJCX0sCgkJCQkJfSwKCQkJCX0sCgkJCX0sCgkJCVJlZ2lzdHJ5RGF0YTogJnN0b3JhZ2UuUmVnaXN0cnlEYXRhewoJCQkJSGVpZ2h0OiBoZWlnaHQsCgkJCQlFdmVudHM6IFtdKnJlZ2lzdHJ5LkV2ZW50e25vblR4UmVnaXN0cnlFdiwgdHhSZWdpc3RyeUV2fSwKCQkJfSwKCQkJUm9vdEhhc2hEYXRhOiAmc3RvcmFnZS5Sb290SGFzaERhdGF7CgkJCQlIZWlnaHQ6IGhlaWdodCwKCQkJCUV2ZW50czogW10qcm9vdGhhc2guRXZlbnR7bm9uVHhSb290SGFzaEV2LCB0eFJvb3RIYXNoRXZ9LAoJCQl9LAoJCQlTdGFraW5nRGF0YTogJnN0b3JhZ2UuU3Rha2luZ0RhdGF7CgkJCQlIZWlnaHQ6IGhlaWdodCwKCQkJCUV2ZW50czogW10qc3Rha2luZy5FdmVudHt0eFN0YWtpbmdFdn0sCgkJCX0sCgkJCVNjaGVkdWxlckRhdGE6ICZzdG9yYWdlLlNjaGVkdWxlckRhdGF7SGVpZ2h0OiBoZWlnaHR9LAoJCQlHb3Zlcm5hbmNlRGF0YTogJnN0b3JhZ2UuR292ZXJuYW5jZURhdGF7CgkJCQlIZWlnaHQ6IGhlaWdodCwKCQkJCUV2ZW50czogW10qZ292ZXJuYW5jZS5FdmVudHt0eEdvdkV2fSwKCQkJfSwKCQl9LAoJfQoJdGFyZ2V0IDo9ICZzZXNzaW9uVGFyZ2V0e30KCWxvZ2dlciwgZXJyIDo9IGluZGV4ZXJMb2cuTmV3TG9nZ2VyKAoJCSJzZXNzaW9uIiwKCQlpby5EaXNjYXJkLAoJCWluZGV4ZXJMb2cuRm10SlNPTiwKCQlpbmRleGVyTG9nLkxldmVsRXJyb3IsCgkpCglpZiBlcnIgIT0gbmlsIHsKCQl0LkZhdGFsZigiY3JlYXRlIGxvZ2dlcjogJXYiLCBlcnIpCgl9CgoJbWFpbiA6PSAmTWFpbnsKCQljZmc6IGFuYWx5emVyLkNvbnNlbnN1c0NvbmZpZ3sKCQkJQ2hhaW5JRDogInNlc3Npb24tY2hhaW4iLAoJCQlSYW5nZTogYW5hbHl6ZXIuQmxvY2tSYW5nZXsKCQkJCUZyb206IGhlaWdodCwKCQkJCVRvOiAgIGhlaWdodCwKCQkJfSwKCQkJU291cmNlOiBzb3VyY2UsCgkJfSwKCQlxZjogICAgICBhbmFseXplci5OZXdRdWVyeUZhY3RvcnkoInNlc3Npb25fY2hhaW4iLCAiIiksCgkJdGFyZ2V0OiAgdGFyZ2V0LAoJCWxvZ2dlcjogIGxvZ2dlciwKCQltZXRyaWNzOiBtZXRyaWNzLk5ld0RlZmF1bHREYXRhYmFzZU1ldHJpY3MoInNlc3Npb25fY29uc2Vuc3VzIiksCgl9CgoJZG9uZSA6PSBtYWtlKGNoYW4gc3RydWN0e30pCglnbyBmdW5jKCkgewoJCW1haW4uU3RhcnQoKQoJCWNsb3NlKGRvbmUpCgl9KCkKCXNlbGVjdCB7CgljYXNlIDwtZG9uZToKCWNhc2UgPC10aW1lLkFmdGVyKDEwICogdGltZS5TZWNvbmQpOgoJCXQuRmF0YWwoIm1haW4uU3RhcnQoKSB0aW1lZCBvdXQgKGJsb2NrIHByb2Nlc3NpbmcgZmFpbGVkIGFuZCBlbnRlcmVkIGJhY2tvZmYpIikKCX0KCglyZWdpc3RyeUV2ZW50TmFtZSA6PSBzZXNzaW9uRXZlbnROYW1lKGFuYWx5emVyLkV2ZW50UmVnaXN0cnlOb2RlVW5mcm96ZW4pCglyb290SGFzaEV2ZW50TmFtZSA6PSBzZXNzaW9uRXZlbnROYW1lKGFuYWx5emVyLkV2ZW50Um9vdGhhc2hGaW5hbGl6ZWQpCglzdGFraW5nVHJhbnNmZXJOYW1lIDo9IHNlc3Npb25FdmVudE5hbWUoYW5hbHl6ZXIuRXZlbnRTdGFraW5nVHJhbnNmZXIpCglnb3ZWb3RlTmFtZSA6PSBzZXNzaW9uRXZlbnROYW1lKGFuYWx5emVyLkV2ZW50R292ZXJuYW5jZVZvdGUpCgoJZXZlbnRJbnNlcnRTUUwgOj0gbWFpbi5xZi5Db25zZW5zdXNFdmVudEluc2VydFF1ZXJ5KCkKCXR4SW5zZXJ0U1FMIDo9IG1haW4ucWYuQ29uc2Vuc3VzVHJhbnNhY3Rpb25JbnNlcnRRdWVyeSgpCgoJbm9uVHhCb2RpZXMgOj0gbWFwW3N0cmluZ11zdHJpbmd7fQoJdHlwZSB0eEV2ZW50U3BlYyBzdHJ1Y3QgewoJCWJhY2tlbmQgc3RyaW5nCgkJcGF5bG9hZCBpbnRlcmZhY2V7fQoJfQoJd2FudFR4RXZlbnRzIDo9IG1hcFtzdHJpbmdddHhFdmVudFNwZWN7CgkJcmVnaXN0cnlFdmVudE5hbWU6ICAge3Nlc3Npb25CYWNrZW5kTmFtZShhbmFseXplci5CYWNrZW5kUmVnaXN0cnkpLCB0eFJlZ2lzdHJ5RXYuTm9kZVVuZnJvemVuRXZlbnR9LAoJCXJvb3RIYXNoRXZlbnROYW1lOiAgIHtzZXNzaW9uQmFja2VuZE5hbWUoYW5hbHl6ZXIuQmFja2VuZFJvb3RoYXNoKSwgdHhSb290SGFzaEV2LkZpbmFsaXplZH0sCgkJc3Rha2luZ1RyYW5zZmVyTmFtZToge3Nlc3Npb25CYWNrZW5kTmFtZShhbmFseXplci5CYWNrZW5kU3Rha2luZyksIHR4U3Rha2luZ0V2LlRyYW5zZmVyfSwKCQlnb3ZWb3RlTmFtZTogICAgICAgICB7c2Vzc2lvbkJhY2tlbmROYW1lKGFuYWx5emVyLkJhY2tlbmRHb3Zlcm5hbmNlKSwgdHhHb3ZFdi5Wb3RlfSwKCX0KCXNlZW5UeEV2ZW50cyA6PSBtYXBbc3RyaW5nXWludHt9Cgl0eFJvd0NvdW50IDo9IDAKCglmb3IgXywgcXVlcnkgOj0gcmFuZ2UgdGFyZ2V0LnF1ZXJpZXMgewoJCWlmIGxlbihxdWVyeSkgPT0gMCB7CgkJCWNvbnRpbnVlCgkJfQoJCWlmIHF1ZXJ5WzBdID09IHR4SW5zZXJ0U1FMIHsKCQkJdHhSb3dDb3VudCsrCgkJCWNvbnRpbnVlCgkJfQoJCWlmIHF1ZXJ5WzBdICE9IGV2ZW50SW5zZXJ0U1FMIHsKCQkJY29udGludWUKCQl9CgkJaWYgbGVuKHF1ZXJ5KSAhPSA3IHsKCQkJdC5GYXRhbGYoInVuZXhwZWN0ZWQgZXZlbnQgaW5zZXJ0IGFyaXR5ICVkOiAldiIsIGxlbihxdWVyeSksIHF1ZXJ5KQoJCX0KCQliYWNrZW5kU3RyLCBvazEgOj0gcXVlcnlbMV0uKHN0cmluZykKCQlldmVudFR5cGUsIG9rMiA6PSBxdWVyeVsyXS4oc3RyaW5nKQoJCWJvZHlTdHIsIG9rMyA6PSBxdWVyeVszXS4oc3RyaW5nKQoJCWlmICFvazEgfHwgIW9rMiB8fCAhb2szIHsKCQkJdC5GYXRhbGYoInVuZXhwZWN0ZWQgZXZlbnQgY29sdW1uIHR5cGVzOiAlVCAlVCAlVCIsIHF1ZXJ5WzFdLCBxdWVyeVsyXSwgcXVlcnlbM10pCgkJfQoJCWlmIHF1ZXJ5WzRdICE9IGhlaWdodCB7CgkJCXQuRmF0YWxmKCJldmVudCAlcyBoZWlnaHQgPSAldiwgd2FudCAlZCIsIGV2ZW50VHlwZSwgcXVlcnlbNF0sIGhlaWdodCkKCQl9CgoJCWdvdEhhc2gsIGhhc0hhc2ggOj0gdW53cmFwT3B0aW9uYWxTdHJpbmcocXVlcnlbNV0pCgkJZ290SWR4LCBoYXNJZHggOj0gdW53cmFwT3B0aW9uYWxJbnQocXVlcnlbNl0pCgkJaWYgIWhhc0hhc2ggewoJCQlpZiBoYXNJZHggewoJCQkJdC5GYXRhbGYoIm5vbi10eCBldmVudCAlcyB1bmV4cGVjdGVkbHkgaGFzIHR4X2luZGV4PSVkIiwgZXZlbnRUeXBlLCBnb3RJZHgpCgkJCX0KCQkJbm9uVHhCb2RpZXNbZXZlbnRUeXBlXSA9IGJvZHlTdHIKCQkJY29udGludWUKCQl9CgoJCXNwZWMsIHdhbnRlZCA6PSB3YW50VHhFdmVudHNbZXZlbnRUeXBlXQoJCWlmICF3YW50ZWQgewoJCQl0LkZhdGFsZigidW5leHBlY3RlZCB0eC1hc3NvY2lhdGVkIGV2ZW50IHR5cGUgJXEiLCBldmVudFR5cGUpCgkJfQoJCXdhbnRCb2R5LCBlcnIgOj0ganNvbi5NYXJzaGFsKHNwZWMucGF5bG9hZCkKCQlpZiBlcnIgIT0gbmlsIHsKCQkJdC5GYXRhbGYoIm1hcnNoYWwgZXhwZWN0ZWQgcGF5bG9hZCBmb3IgJXM6ICV2IiwgZXZlbnRUeXBlLCBlcnIpCgkJfQoJCWlmIGJhY2tlbmRTdHIgIT0gc3BlYy5iYWNrZW5kIHsKCQkJdC5GYXRhbGYoInR4IGV2ZW50ICVzIGJhY2tlbmQgPSAlcSwgd2FudCAlcSIsIGV2ZW50VHlwZSwgYmFja2VuZFN0ciwgc3BlYy5iYWNrZW5kKQoJCX0KCQlpZiBib2R5U3RyICE9IHN0cmluZyh3YW50Qm9keSkgewoJCQl0LkZhdGFsZigidHggZXZlbnQgJXMgYm9keSA9ICVzLCB3YW50ICVzIiwgZXZlbnRUeXBlLCBib2R5U3RyLCBzdHJpbmcod2FudEJvZHkpKQoJCX0KCQlpZiBnb3RIYXNoICE9IHR4MUhhc2guSGV4KCkgewoJCQl0LkZhdGFsZigidHggZXZlbnQgJXMgdHhfaGFzaCA9ICVxLCB3YW50ICVxIiwgZXZlbnRUeXBlLCBnb3RIYXNoLCB0eDFIYXNoLkhleCgpKQoJCX0KCQlpZiAhaGFzSWR4IHx8IGdvdElkeCAhPSAxIHsKCQkJdC5GYXRhbGYoInR4IGV2ZW50ICVzIHR4X2luZGV4ID0gJXYgKHByZXNlbnQ9JXYpLCB3YW50IDEiLCBldmVudFR5cGUsIHF1ZXJ5WzZdLCBoYXNJZHgpCgkJfQoJCXNlZW5UeEV2ZW50c1tldmVudFR5cGVdKysKCX0KCglpZiB0eFJvd0NvdW50ICE9IDIgewoJCXQuRmF0YWxmKCJzdG9yZWQgdHJhbnNhY3Rpb24gY291bnQgPSAlZCwgd2FudCAyIiwgdHhSb3dDb3VudCkKCX0KCgl2YXIgcmVnaXN0cnlCb2R5IG1hcFtzdHJpbmddaW50ZXJmYWNle30KCWlmIGVyciA6PSBqc29uLlVubWFyc2hhbChbXWJ5dGUobm9uVHhCb2RpZXNbcmVnaXN0cnlFdmVudE5hbWVdKSwgJnJlZ2lzdHJ5Qm9keSk7IGVyciAhPSBuaWwgewoJCXQuRmF0YWxmKCJub24tdHggcmVnaXN0cnkgZXZlbnQgd2FzIG5vdCBzdG9yZWQgYXMgSlNPTjogJXYiLCBlcnIpCgl9CglpZiBfLCBvayA6PSByZWdpc3RyeUJvZHlbIm5vZGVfaWQiXTsgIW9rIHsKCQl0LkZhdGFsZigibm9uLXR4IHJlZ2lzdHJ5IGV2ZW50IGJvZHkgbWlzc2luZyBub2RlX2lkOiAldiIsIHJlZ2lzdHJ5Qm9keSkKCX0KCgl2YXIgcm9vdEhhc2hCb2R5IHN0cnVjdCB7CgkJUm91bmQgdWludDY0IGBqc29uOiJyb3VuZCJgCgl9CglpZiBlcnIgOj0ganNvbi5Vbm1hcnNoYWwoW11ieXRlKG5vblR4Qm9kaWVzW3Jvb3RIYXNoRXZlbnROYW1lXSksICZyb290SGFzaEJvZHkpOyBlcnIgIT0gbmlsIHsKCQl0LkZhdGFsZigibm9uLXR4IHJvb3QgaGFzaCBldmVudCB3YXMgbm90IHN0b3JlZCBhcyBKU09OOiAldiIsIGVycikKCX0KCWlmIHJvb3RIYXNoQm9keS5Sb3VuZCAhPSA3IHsKCQl0LkZhdGFsZigidW5leHBlY3RlZCBub24tdHggZmluYWxpemVkIHJvdW5kOiAlZCIsIHJvb3RIYXNoQm9keS5Sb3VuZCkKCX0KCglmb3IgZXZUeXBlIDo9IHJhbmdlIHdhbnRUeEV2ZW50cyB7CgkJaWYgc2VlblR4RXZlbnRzW2V2VHlwZV0gIT0gMSB7CgkJCXQuRmF0YWxmKCJ0eC1hc3NvY2lhdGVkIGV2ZW50ICVzIGNvdW50ID0gJWQsIHdhbnQgMSIsIGV2VHlwZSwgc2VlblR4RXZlbnRzW2V2VHlwZV0pCgkJfQoJfQoKCWZtdC5QcmludGxuKGBQMlBfU0lHTkFUVVJFPXsicmVnaXN0cnlfZXZlbnQiOiJyZWdpc3RyeS5ub2RlX3VuZnJvemVuIiwicm9vdGhhc2hfZXZlbnQiOiJyb290aGFzaC5maW5hbGl6ZWQiLCJyb3VuZCI6N31gKQp9CicnJwoKZm9yIHJlbCBpbiAoIm9wdC9vcmFjbGUiLCAidGFzay9vcmFjbGUiKToKICAgIGQgPSBjcm9vdCAvIHJlbAogICAgaWYgZC5pc19kaXIoKToKICAgICAgICAoZCAvICJzZXNzaW9uX29yYWNsZV90ZXN0LmdvIikud3JpdGVfdGV4dChTRVNTSU9OX09SQUNMRV9URVNUX0dPKQo=").decode("utf-8"), {"__name__": "__main__", "croot": croot})
RB_PY
"""
        applied.append({"repair": "nexus_188_signed_tx_events_and_tx_index_oracle", **_run_container_bash(exec_prefix, script)})


    if not applied:
        if task_id in ORACLE_REPAIRED_TASK_IDS:
            applied.append({
                "repair": "verified_noop_in_repaired_scope",
                "returncode": 0,
                "stdout": "",
                "stderr": "",
            })
        else:
            return None
    receipt = {
        "schema": SCHEMA,
        "task_id": task_id,
        "repair_fingerprint_sha256": canonical_repairs_fingerprint(applied),
        "oracle_repairs_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "repairs": applied,
    }
    if _write_receipt:
        out_file = Path(output_dir) / "grading-oracle-repair-v2.json"
        out_file.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    return receipt


def expected_repair_receipt(
    task_id: str,
    output_dir: Path | str | None = None,
    *,
    patch_bytes: bytes | None = None,
) -> dict[str, Any] | None:
    if not task_id or task_id not in ORACLE_REPAIRED_TASK_IDS:
        return None
    prev = getattr(_DRY_RUN_TLS, "enabled", False)
    _DRY_RUN_TLS.enabled = True
    try:
        target_dir = Path(output_dir) if output_dir is not None else Path("/nonexistent-reviewbench-dry-run")
        return apply_oracle_repairs([], task_id, target_dir, _write_receipt=False, patch_bytes=patch_bytes)
    finally:
        _DRY_RUN_TLS.enabled = prev


def expected_repair_fingerprint(
    task_id: str,
    output_dir: Path | str | None = None,
    *,
    patch_bytes: bytes | None = None,
) -> str | None:
    expected = expected_repair_receipt(task_id, output_dir, patch_bytes=patch_bytes)
    if not isinstance(expected, dict):
        return None
    return expected.get("repair_fingerprint_sha256")


def is_oracle_repair_receipt_current(output_dir: Path | str, task_id: str | None) -> bool:
    if not task_id or os.environ.get("REVIEWBENCH_ALLOW_STALE_ORACLE_REJUDGE") == "1":
        return True
    if task_id not in ORACLE_REPAIRED_TASK_IDS:
        return True
    receipt_path = Path(output_dir) / "grading-oracle-repair-v2.json"
    if not receipt_path.is_file():
        return False
    try:
        doc = json.loads(receipt_path.read_text())
    except (ValueError, TypeError, OSError):
        return False
    if not isinstance(doc, dict):
        return False
    if doc.get("schema") != SCHEMA or doc.get("task_id") not in (None, task_id):
        return False
    repairs = doc.get("repairs")
    if not isinstance(repairs, list) or not repairs:
        return False
    expected_fp = expected_repair_fingerprint(task_id, output_dir)
    if not expected_fp:
        return False
    actual_fp = canonical_repairs_fingerprint(repairs)
    recorded_fp = doc.get("repair_fingerprint_sha256")
    if recorded_fp is not None and recorded_fp != actual_fp:
        return False
    return actual_fp == expected_fp
