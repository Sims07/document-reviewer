import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "document_reviewer"
LAYERS = {
    "domain": {"domain", "api"},
    "navigation": {"navigation"},
    "ports": {"domain", "ports", "api"},
    "application": {"ports", "local_file", "domain", "api"},
    "api": {"domain", "api", "ports"},
    "adapters": {"ports", "local_file", "domain", "api", "navigation"},
    "sqlite_store": {"domain", "ports", "sqlite_store"},
    "excel_exporter": {"domain", "ports", "excel_exporter"},
    "ui": {"application", "domain", "ports", "api", "design_system"},
    "local_file": {"ports"},
    "browser": {"navigation"},
    "credential_store": {"ports"},
    "login_form": {"navigation", "ports"},
    "source_login_ui": {"browser", "login_form", "ports"},
    "adr_tabs_ui": {"api", "ports", "source_access_ui", "design_system"},
    "confluence_ui": {
        "adr_tabs_ui",
        "api",
        "design_system",
        "navigation",
        "ports",
        "source_access_ui",
    },
    "source_ui": {
        "adr_tabs_ui",
        "api",
        "navigation",
        "design_system",
        "source_access_ui",
        "source_login_ui",
        "browser",
        "ports",
    },
    "source_access_ui": {"navigation", "design_system"},
    "document_ui": {"application", "domain", "ports", "local_file", "design_system", "api"},
    "pdf_ui": {"domain", "ports", "docx_ui", "api"},
    "docx_ui": {"ports"},
    "word_comments": {"domain", "ports"},
    "word_native_ui": {"design_system", "word_lifecycle", "history_ui"},
    "history_ui": {"design_system", "docx_history"},
    "docx_history": set(),
    "word_lifecycle": set(),
}
ROOT_LAYERS = {
    "__main__",
    "shell",
    "design_system",
    "operation_ui",
    "__init__",
    "review_layout",
    "workspace_preferences",
    "diagnostics",
    "desktop_shortcut",
}
ROOT_DEPENDENCIES = {
    "review_layout": {"workspace_preferences"},
    "workspace_preferences": set(),
    "operation_ui": set(),
}


def test_python_boundaries() -> None:
    modules = {}
    for file in PACKAGE.rglob("*.py"):
        parts = file.relative_to(PACKAGE).with_suffix("").parts
        module = ".".join((PACKAGE.name, *parts))
        modules[module] = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))

    graph: dict[str, set[str]] = {}
    for module, tree in modules.items():
        parts = module.split(".")
        layer = parts[-1]
        assert layer in (ROOT_LAYERS if len(parts) == 2 else LAYERS.keys() | {"__init__"})
        graph[module] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"__import__", "eval", "exec"}
            if isinstance(node, ast.Import):
                dependencies = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert all(alias.name != "*" for alias in node.names)
                target = node.module or ""
                parent = module.rsplit(".", 1)[0]
                dependency = (
                    resolve_name("." * node.level + target, parent) if node.level else target
                )
                dependencies = (
                    [dependency]
                    if target
                    else [f"{dependency}.{alias.name}" for alias in node.names]
                )
            else:
                continue
            for dependency in dependencies:
                if not dependency.startswith(PACKAGE.name + "."):
                    assert dependency != PACKAGE.name
                    if layer in {"domain", "ports", "navigation", "api"}:
                        assert dependency.split(".")[0] in {
                            "dataclasses",
                            "datetime",
                            "enum",
                            "collections",
                            "pathlib",
                            "typing",
                            "urllib",
                            "uuid",
                        }
                    continue
                assert dependency in modules, (module, dependency)
                graph[module].add(dependency)
                target_parts = dependency.split(".")
                if target_parts[-1] == "desktop_shortcut":
                    assert layer == "__main__"
                if layer in {"__main__", "shell"}:
                    continue
                if layer == "desktop_shortcut":
                    raise AssertionError("L’adaptateur Bureau ne dépend pas des contextes métier")
                if target_parts[-1] == "operation_ui":
                    assert layer == "ui"
                    continue
                if target_parts[-1] == "diagnostics":
                    assert layer in {"word_native_ui", "word_lifecycle", "operation_ui"} or parts[
                        1:
                    ] == [
                        "updates",
                        "ui",
                    ]
                    continue
                if layer in ROOT_DEPENDENCIES:
                    assert target_parts[-1] in ROOT_DEPENDENCIES[layer] | {"design_system"}
                    continue
                if target_parts[1] == "design_system":
                    continue
                if parts[1] != target_parts[1]:
                    assert target_parts[-1] == "api"
                else:
                    assert target_parts[-1] in LAYERS.get(layer, set()), (module, dependency)
    assert len(tuple(TopologicalSorter(graph).static_order())) == len(modules)
