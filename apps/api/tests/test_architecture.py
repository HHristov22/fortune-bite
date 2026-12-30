"""Exercise the dependency graph without importing adapters or connecting to services."""

import ast
import re
import subprocess
import sys
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {
    # Domain has an additional allowlist for imports outside the standard library.
    "domain": {"smtplib", "os", "subprocess"},
    "presentation": {
        "data",
        "sqlalchemy",
        "psycopg",
        "alembic",
        "boto3",
        "botocore",
        "smtplib",
    },
    "data": {"presentation", "fastapi", "starlette"},
    "config": {"domain", "presentation", "data"},
}
ENTRYPOINTS = {p.stem for p in ROOT.glob("*.py")}
SQL = re.compile(
    r"^\s*(?:SELECT\s+|INSERT INTO\s+|DELETE FROM\s+|UPDATE\s+\w+\s+SET\s+|WITH\s+\w+\s+AS\s*\()",
    re.I,
)


def imports(tree, package):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            module = resolve_name("." * node.level + (node.module or ""), package)
            yield module
            for alias in node.names:
                yield f"{module}.{alias.name}"


def sources(layer):
    for path in (ROOT / layer).rglob("*.py"):
        module = ".".join(path.relative_to(ROOT).with_suffix("").parts)
        yield module, ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_layer_dependencies(layer):
    files = dict(sources(layer))
    assert files
    for name, tree in files.items():
        for dep in imports(tree, name.rpartition(".")[0]):
            if layer == "domain":
                assert dep.split(".")[0] in sys.stdlib_module_names | {"domain"}, (
                    f"External domain dependency: {name} -> {dep}"
                )
            if layer == "data":
                assert not dep.startswith("domain.services"), f"{name} -> {dep}"
            assert dep.split(".")[0] not in FORBIDDEN[layer] | ENTRYPOINTS, (
                f"{name} -> {dep}"
            )
        if layer in {"domain", "presentation"}:
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    assert not SQL.match(node.value), f"SQL in {name}:{node.lineno}"
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    assert node.func.attr not in {
                        "execute",
                        "exec_driver_sql",
                        "scalar",
                        "scalars",
                    }, name


def test_domain_imports_without_site_packages():
    modules = sorted(name.removesuffix(".__init__") for name, _ in sources("domain"))
    # Isolated mode ignores PYTHONPATH. -S also excludes the virtual environment.
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            "import importlib, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "for name in sys.argv[2:]: importlib.import_module(name)",
            str(ROOT),
            *modules,
        ],
        check=True,
    )


def test_no_import_cycles():
    modules = {
        name.removesuffix(".__init__"): tree
        for layer in FORBIDDEN
        for name, tree in sources(layer)
    }
    graph = TopologicalSorter()
    for layer in FORBIDDEN:
        for name, tree in sources(layer):
            source = name.removesuffix(".__init__")
            edges = set(imports(tree, name.rpartition(".")[0])) & modules.keys()
            graph.add(source, *edges)
    assert len(tuple(graph.static_order())) == len(modules)


def test_repositories_do_not_control_the_callers_transaction():
    for name, tree in sources("data"):
        if not name.startswith("data.repositories."):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"begin", "commit", "rollback"}, name
