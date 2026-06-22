"""Unit tests for file_ranker.

All file trees here are synthetic in-memory dicts — no network or
filesystem access needed, so these run instantly and deterministically.
"""
from reporace.core.file_ranker import (
    build_import_graph,
    extract_js_imports,
    extract_python_imports,
    is_excluded_path,
    rank_files,
    resolve_js_import,
    resolve_python_import,
)


# ---------------------------------------------------------------------------
# Python import extraction / resolution
# ---------------------------------------------------------------------------

def test_extract_python_imports_basic():
    content = "import os\nimport app.core.utils\nfrom app.core import utils as u\n"
    imports = extract_python_imports(content)
    assert "os" in imports
    assert "app.core.utils" in imports
    assert "app.core" in imports


def test_extract_python_imports_relative():
    content = "from . import sibling\nfrom .. import parent_pkg\nfrom .utils import helper\n"
    imports = extract_python_imports(content)
    assert "." in imports
    assert ".." in imports
    assert ".utils" in imports


def test_resolve_python_import_absolute():
    all_paths = {"main.py", "app/core/utils.py", "app/__init__.py", "app/core/__init__.py"}
    target = resolve_python_import("main.py", "app.core.utils", all_paths)
    assert target == "app/core/utils.py"


def test_resolve_python_import_relative_same_package():
    all_paths = {"app/core/utils.py", "app/core/helper.py"}
    # "from .helper import x" inside app/core/utils.py
    target = resolve_python_import("app/core/utils.py", ".helper", all_paths)
    assert target == "app/core/helper.py"


def test_resolve_python_import_relative_parent_package():
    all_paths = {"app/core/utils.py", "app/shared.py"}
    # "from ..shared import x" inside app/core/utils.py
    target = resolve_python_import("app/core/utils.py", "..shared", all_paths)
    assert target == "app/shared.py"


def test_resolve_python_import_unresolvable_returns_none():
    all_paths = {"main.py"}
    assert resolve_python_import("main.py", "numpy", all_paths) is None


def test_main_py_is_not_corrupted():
    """Regression test for the original doc's bug:
    `p.replace('/', '.').rstrip('.py')` mangled filenames like 'main.py'.
    Here we just confirm 'main.py' resolves/round-trips correctly as a
    literal path and is never silently truncated.
    """
    all_paths = {"main.py", "lib/main.py"}
    target = resolve_python_import("other.py", "main", all_paths)
    assert target == "main.py"
    assert "ma" not in all_paths  # sanity: nothing got truncated into garbage


# ---------------------------------------------------------------------------
# JS import extraction / resolution
# ---------------------------------------------------------------------------

def test_extract_js_imports_variants():
    content = (
        "import x from './foo';\n"
        "import { a, b } from \"../bar\";\n"
        "const z = require('./baz');\n"
        "import react from 'react';\n"
    )
    imports = extract_js_imports(content)
    assert "./foo" in imports
    assert "../bar" in imports
    assert "./baz" in imports
    assert "react" in imports


def test_resolve_js_import_external_package_returns_none():
    all_paths = {"index.js"}
    assert resolve_js_import("index.js", "react", all_paths) is None


def test_resolve_js_import_relative_with_missing_extension():
    all_paths = {"index.js", "lib/helper.js"}
    target = resolve_js_import("index.js", "./lib/helper", all_paths)
    assert target == "lib/helper.js"


def test_resolve_js_import_relative_index_resolution():
    all_paths = {"index.js", "lib/helper/index.ts"}
    target = resolve_js_import("index.js", "./lib/helper", all_paths)
    assert target == "lib/helper/index.ts"


# ---------------------------------------------------------------------------
# Graph + ranking
# ---------------------------------------------------------------------------

def _python_project():
    return {
        "main.py": "from app.core.utils import helper\nhelper()\n",
        "app/__init__.py": "",
        "app/core/__init__.py": "",
        "app/core/utils.py": "def helper():\n    pass\n",
        "app/core/other_user.py": "from app.core.utils import helper\nhelper()\n",
        "app/core/unused.py": "def never_imported():\n    pass\n",
    }


def test_build_import_graph_python():
    graph = build_import_graph(_python_project())
    assert "app/core/utils.py" in graph["main.py"]
    assert "app/core/utils.py" in graph["app/core/other_user.py"]


def test_rank_files_centrality_python():
    ranked = rank_files(_python_project(), top_n=10)
    paths_in_order = [r.path for r in ranked]

    # main.py is a recognised entry point -> always first regardless of score
    assert paths_in_order[0] == "main.py"

    # utils.py is imported by two files -> should outrank unused.py (0 imports)
    scores = {r.path: r.import_score for r in ranked}
    assert scores["app/core/utils.py"] > scores["app/core/unused.py"]
    assert paths_in_order.index("app/core/utils.py") < paths_in_order.index("app/core/unused.py")


def test_rank_files_respects_top_n():
    big_tree = {f"file_{i}.py": "x = 1\n" for i in range(30)}
    ranked = rank_files(big_tree, top_n=5)
    assert len(ranked) == 5


def test_rank_files_excludes_node_modules_and_vendored_dirs():
    tree = {
        "index.js": "require('./lib/a')",
        "lib/a.js": "module.exports = 1;",
        "node_modules/some_pkg/index.js": "module.exports = 2;",
        "vendor/legacy.js": "var x = 1;",
    }
    ranked = rank_files(tree, top_n=10)
    paths = {r.path for r in ranked}
    assert "node_modules/some_pkg/index.js" not in paths
    assert "vendor/legacy.js" not in paths


def test_is_excluded_path():
    assert is_excluded_path("node_modules/foo/index.js")
    assert is_excluded_path("backend/.venv/lib/site.py")
    assert not is_excluded_path("app/core/utils.py")