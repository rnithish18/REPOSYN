"""Grounded AI Architecture Generator from detected repository files, imports, and config."""

from __future__ import annotations

from typing import Any

from app.models import DependencyEdge, RepoFile, Repository


def _classify_layer(file_path: str) -> str | None:
    fp = file_path.replace("\\", "/").lower()
    if any(tok in fp for tok in ("apps/web/", "frontend/", "/pages/", "/components/", ".tsx", ".jsx", "vite.config")):
        return "frontend"
    if any(tok in fp for tok in ("alembic/", "/models/", "database/", "schema.sql", "migrations/")):
        return "database"
    if any(tok in fp for tok in ("/agents/", "/services/", "docker-compose", "dockerfile", "chroma", "redis", "vscode-extension")):
        return "services"
    if any(tok in fp for tok in ("backend/", "/api/", "main.py", "app.py", "server.py", "server.js")):
        return "backend"
    return None


def build_architecture_diagram(
    repo: Repository,
    files: list[RepoFile],
    edges: list[DependencyEdge],
) -> dict[str, Any]:
    """Build an architecture diagram strictly from detected files, imports, and config."""
    groups: dict[str, list[str]] = {
        "frontend": [],
        "backend": [],
        "database": [],
        "services": [],
    }
    all_imports: set[str] = set()
    config_text_blob = ""

    for rf in files:
        fp = rf.file_path
        layer = _classify_layer(fp)
        if layer:
            groups[layer].append(fp)
        symbols = rf.symbols_json or {}
        if isinstance(symbols, dict):
            for imp in symbols.get("imports") or []:
                if isinstance(imp, dict) and imp.get("module"):
                    all_imports.add(str(imp["module"]).lower())
                elif isinstance(imp, str):
                    all_imports.add(imp.lower())
        if any(cfg in fp.lower() for cfg in ("docker-compose", "package.json", "requirements", "alembic.ini", ".env.example")):
            config_text_blob += "\n" + (rf.content_text or "")[:4000].lower()

    nodes: list[dict[str, Any]] = []
    positions = {
        "frontend": (60, 120),
        "backend": (360, 120),
        "database": (680, 40),
        "services": (680, 220),
    }
    labels = {
        "frontend": "Frontend UI",
        "backend": "Backend API",
        "database": "Database & Models",
        "services": "Services & AI / Infra",
    }

    present_layers: set[str] = set()
    for layer_key in ("frontend", "backend", "database", "services"):
        matched_files = sorted(groups[layer_key])
        if not matched_files:
            continue
        present_layers.add(layer_key)
        x, y = positions[layer_key]
        nodes.append(
            {
                "id": layer_key,
                "label": labels[layer_key],
                "layer": layer_key,
                "file_count": len(matched_files),
                "sample_files": matched_files[:8],
                "x": x,
                "y": y,
            }
        )

    # Detect cross-layer edges from actual DependencyEdge records
    layer_edges: dict[tuple[str, str], dict[str, Any]] = {}
    for e in edges:
        src_layer = _classify_layer(e.source_file)
        tgt_layer = _classify_layer(e.target_file)
        if src_layer and tgt_layer and src_layer != tgt_layer and src_layer in present_layers and tgt_layer in present_layers:
            key = (src_layer, tgt_layer)
            entry = layer_edges.setdefault(
                key,
                {
                    "id": f"{src_layer}->{tgt_layer}",
                    "source": src_layer,
                    "target": tgt_layer,
                    "relation": e.relation or "import",
                    "uncertain": False,
                    "evidence": f"Import from {e.source_file} -> {e.target_file}",
                },
            )
            entry["uncertain"] = False

    # Config / import-grounded links (marked uncertain when inferred across HTTP/ORM boundaries)
    if "frontend" in present_layers and "backend" in present_layers and ("frontend", "backend") not in layer_edges:
        has_http_client = any(k in config_text_blob for k in ("axios", "fetch", "/api/v1", "vite"))
        if has_http_client:
            layer_edges[("frontend", "backend")] = {
                "id": "frontend->backend",
                "source": "frontend",
                "target": "backend",
                "relation": "REST API (inferred)",
                "uncertain": True,
                "evidence": "Inferred from frontend HTTP client / API path config; no direct static import.",
            }

    if "backend" in present_layers and "database" in present_layers and ("backend", "database") not in layer_edges:
        has_db_import = any(k in all_imports for k in ("sqlalchemy", "psycopg", "psycopg2", "sqlite3", "alembic")) or "database_url" in config_text_blob
        layer_edges[("backend", "database")] = {
            "id": "backend->database",
            "source": "backend",
            "target": "database",
            "relation": "ORM / SQL" if has_db_import else "Data layer (inferred)",
            "uncertain": not has_db_import,
            "evidence": (
                "Detected SQLAlchemy/database imports or DATABASE_URL config."
                if has_db_import
                else "Inferred from co-located backend and database model files."
            ),
        }

    if "backend" in present_layers and "services" in present_layers and ("backend", "services") not in layer_edges:
        has_svc_import = any(k in all_imports for k in ("langgraph", "chromadb", "groq", "redis", "httpx"))
        layer_edges[("backend", "services")] = {
            "id": "backend->services",
            "source": "backend",
            "target": "services",
            "relation": "Service orchestration" if has_svc_import else "Service call (inferred)",
            "uncertain": not has_svc_import,
            "evidence": (
                "Detected AI/vector/service imports (LangGraph/ChromaDB/HTTPX)."
                if has_svc_import
                else "Inferred from service files alongside backend."
            ),
        }

    return {
        "repository_id": repo.id,
        "repository": f"{repo.owner}/{repo.name}",
        "total_files_scanned": len(files),
        "nodes": nodes,
        "edges": list(layer_edges.values()),
    }
