"""Repository connection, indexing, branch switching, file exploration, and dependency graph endpoints."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_repository
from app.core.security import decrypt_secret
from app.database.session import get_db
from app.indexing.vector_store import delete_repository_vectors
from app.ingestion.file_filter import sanitize_repo_path
from app.ingestion.github import (
    GitHubClient,
    GitHubIntegrationError,
    validate_branch_name,
    validate_github_url,
)
from app.ingestion.repository_loader import (
    persist_parsed_files_and_graph,
    run_repository_indexing_sync,
)
from app.models import DependencyEdge, RepoFile, Repository, User
from app.parsing.blast_radius import compute_blast_radius
from app.samples.sample_repo import SAMPLE_REPO_FILES
from app.schemas.repository import (
    BlastRadiusResponse,
    ConnectRepositoryRequest,
    DependencyEdgeOut,
    DependencyGraphResponse,
    DependencyNodeOut,
    IndexJobAcceptedResponse,
    RepoFileContentResponse,
    RepoFileListResponse,
    RepoFileSummary,
    RepositoryListResponse,
    RepositoryResponse,
    SwitchBranchRequest,
    SymbolSearchEntry,
    SymbolSearchResponse,
)

router = APIRouter(prefix="/repositories", tags=["Repositories"])


def _to_repo_response(repo: Repository) -> RepositoryResponse:
    arch = repo.architecture_json or {}
    return RepositoryResponse(
        id=repo.id,
        repo_url=repo.repo_url,
        name=repo.name,
        owner=repo.owner,
        branch=repo.branch,
        default_branch=repo.default_branch,
        available_branches=repo.available_branches_json or [repo.branch],
        commit_sha=repo.commit_sha,
        description=repo.description,
        source_type=repo.source_type,
        indexing_status=repo.indexing_status,
        index_error=repo.index_error,
        file_count=repo.file_count,
        skipped_file_count=repo.skipped_file_count,
        total_bytes=repo.total_bytes,
        ingestion_summary=arch.get("ingestion_summary"),
        code_summary=arch.get("code_summary"),
        last_indexed_at=repo.last_indexed_at,
        created_at=repo.created_at,
        updated_at=repo.updated_at,
    )


@router.post("/connect", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def connect_repository(
    payload: ConnectRepositoryRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Validate and connect a GitHub repository for the signed-in user."""
    try:
        parsed = validate_github_url(payload.repository_url)
        user_token = decrypt_secret(user.encrypted_github_token or "") or None
        client = GitHubClient(token=user_token)
        meta = await client.inspect_repository(
            parsed.owner, parsed.name, requested_branch=payload.branch
        )
    except GitHubIntegrationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.owner == meta.owner,
            Repository.name == meta.name,
            Repository.branch == meta.selected_branch,
        )
    )

    if existing is not None:
        existing.repo_url = meta.canonical_url
        existing.default_branch = meta.default_branch
        existing.available_branches_json = meta.branches
        existing.commit_sha = meta.commit_sha
        existing.description = meta.description
        db.add(existing)
        db.commit()
        db.refresh(existing)
        return _to_repo_response(existing)

    repo = Repository(
        user_id=user.id,
        repo_url=meta.canonical_url,
        name=meta.name,
        owner=meta.owner,
        branch=meta.selected_branch,
        default_branch=meta.default_branch,
        available_branches_json=meta.branches,
        commit_sha=meta.commit_sha,
        description=meta.description,
        source_type="github",
        indexing_status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return _to_repo_response(repo)


@router.post("/connect-sample", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
def connect_and_index_sample_repository(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Connect and immediately index the built-in Python/JS sample fixture repository for offline evaluation."""
    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == user.id,
            Repository.owner == "reposyn-sample",
            Repository.name == "inventory-service",
            Repository.branch == "main",
        )
    )
    if existing is None:
        existing = Repository(
            user_id=user.id,
            repo_url="https://github.com/reposyn-sample/inventory-service",
            name="inventory-service",
            owner="reposyn-sample",
            branch="main",
            default_branch="main",
            available_branches_json=["main"],
            commit_sha="sample-fixture-v1",
            description="Built-in deterministic Python + JavaScript sample fixture repository",
            source_type="sample_fixture",
            indexing_status="indexing",
        )
        db.add(existing)
        db.flush()

    persist_parsed_files_and_graph(
        db,
        existing,
        SAMPLE_REPO_FILES,
        commit_sha="sample-fixture-v1",
    )
    db.refresh(existing)
    return _to_repo_response(existing)


@router.get("", response_model=RepositoryListResponse)
def list_repositories(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryListResponse:
    """List repositories owned by the authenticated user."""
    total = db.scalar(
        select(func.count(Repository.id)).where(Repository.user_id == user.id)
    ) or 0
    rows = db.scalars(
        select(Repository)
        .where(Repository.user_id == user.id)
        .order_by(Repository.updated_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return RepositoryListResponse(
        total=int(total),
        skip=skip,
        limit=limit,
        items=[_to_repo_response(r) for r in rows],
    )


@router.get("/{repo_id}", response_model=RepositoryResponse)
def get_repository(repo: Repository = Depends(get_owned_repository)) -> RepositoryResponse:
    """Fetch details for an owned repository."""
    return _to_repo_response(repo)


@router.patch("/{repo_id}/branch", response_model=RepositoryResponse)
async def switch_repository_branch(
    payload: SwitchBranchRequest,
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Switch the active branch of a connected GitHub repository."""
    try:
        target_branch = validate_branch_name(payload.branch)
        user_token = decrypt_secret(user.encrypted_github_token or "") or None
        client = GitHubClient(token=user_token)
        meta = await client.inspect_repository(
            repo.owner, repo.name, requested_branch=target_branch
        )
    except GitHubIntegrationError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc

    repo.branch = meta.selected_branch
    repo.available_branches_json = meta.branches
    repo.commit_sha = meta.commit_sha
    repo.indexing_status = "pending"
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return _to_repo_response(repo)


@router.post(
    "/{repo_id}/index",
    response_model=IndexJobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_indexing(
    background_tasks: BackgroundTasks,
    repo: Repository = Depends(get_owned_repository),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndexJobAcceptedResponse:
    """Queue repository file fetching, parsing, dependency mapping, and indexing."""
    if repo.indexing_status == "indexing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INDEXING_IN_PROGRESS",
                "message": "This repository is already being indexed.",
            },
        )

    repo.indexing_status = "indexing"
    repo.index_error = None
    db.add(repo)
    db.commit()

    background_tasks.add_task(run_repository_indexing_sync, repo.id, user.id)
    return IndexJobAcceptedResponse(
        repository_id=repo.id,
        status="indexing",
        message="Repository indexing has started. Refresh or poll repository details to track progress.",
    )


@router.get("/{repo_id}/files", response_model=RepoFileListResponse)
def list_repository_files(
    search: str | None = Query(default=None, max_length=200),
    language: str | None = Query(default=None, max_length=40),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> RepoFileListResponse:
    """List indexed files for an owned repository."""
    stmt = select(RepoFile).where(RepoFile.repo_id == repo.id)
    if language:
        stmt = stmt.where(RepoFile.language == language.strip().lower())
    if search:
        term = f"%{search.strip()}%"
        stmt = stmt.where(RepoFile.file_path.ilike(term))
    rows = db.scalars(stmt.order_by(RepoFile.file_path.asc())).all()

    items = []
    for row in rows:
        symbols = row.symbols_json or {}
        summary = (
            {
                "functions": len(symbols.get("functions", [])),
                "classes": len(symbols.get("classes", [])),
                "imports": len(symbols.get("imports", [])),
                "warnings": len(symbols.get("warnings", [])),
            }
            if symbols
            else None
        )
        items.append(
            RepoFileSummary(
                id=row.id,
                file_path=row.file_path,
                language=row.language,
                size_bytes=row.size_bytes,
                line_count=row.line_count,
                content_hash=row.content_hash,
                symbols_summary=summary,
                indexed_at=row.indexed_at,
            )
        )
    return RepoFileListResponse(repository_id=repo.id, total=len(items), items=items)


@router.get("/{repo_id}/files/content", response_model=RepoFileContentResponse)
def get_repository_file_content(
    path: str = Query(min_length=1, max_length=1000),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> RepoFileContentResponse:
    """Retrieve indexed source content and parsed symbol metadata for a file."""
    try:
        clean_path = sanitize_repo_path(path)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_FILE_PATH", "message": str(exc)},
        ) from exc

    file_row = db.scalar(
        select(RepoFile).where(RepoFile.repo_id == repo.id, RepoFile.file_path == clean_path)
    )
    if file_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "Indexed file was not found."},
        )

    return RepoFileContentResponse(
        id=file_row.id,
        repository_id=repo.id,
        file_path=file_row.file_path,
        language=file_row.language,
        size_bytes=file_row.size_bytes,
        line_count=file_row.line_count,
        content_hash=file_row.content_hash,
        content=file_row.content_text,
        symbols=file_row.symbols_json,
    )


@router.get("/{repo_id}/dependencies", response_model=DependencyGraphResponse)
def get_repository_dependencies(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> DependencyGraphResponse:
    """Return file nodes, dependency edges, cycle info, and external dependencies."""
    files = db.scalars(
        select(RepoFile).where(RepoFile.repo_id == repo.id).order_by(RepoFile.file_path.asc())
    ).all()
    edges = db.scalars(
        select(DependencyEdge).where(DependencyEdge.repo_id == repo.id)
    ).all()

    in_deg: dict[str, int] = {f.file_path: 0 for f in files}
    out_deg: dict[str, int] = {f.file_path: 0 for f in files}

    edge_outs: list[DependencyEdgeOut] = []
    for edge in edges:
        if edge.relation != "external_package":
            if edge.source_file in out_deg:
                out_deg[edge.source_file] += 1
            if edge.target_file in in_deg:
                in_deg[edge.target_file] += 1
        edge_outs.append(
            DependencyEdgeOut(
                id=edge.id,
                source_file=edge.source_file,
                target_file=edge.target_file,
                relation=edge.relation,
                symbol_imported=edge.symbol_imported,
                is_cycle=edge.is_cycle,
            )
        )

    nodes = [
        DependencyNodeOut(
            id=f.file_path,
            language=f.language,
            in_degree=in_deg[f.file_path],
            out_degree=out_deg[f.file_path],
        )
        for f in files
    ]

    dep_summary = (repo.architecture_json or {}).get("dependency_summary") or {}
    return DependencyGraphResponse(
        repository_id=repo.id,
        nodes=nodes,
        edges=edge_outs,
        cycles=dep_summary.get("cycles", []),
        external_packages=dep_summary.get("external_packages", []),
        metrics={
            "internal_file_count": len(nodes),
            "internal_edge_count": sum(1 for e in edge_outs if e.relation != "external_package"),
            "external_package_count": len(dep_summary.get("external_packages", [])),
            "cycle_count": len(dep_summary.get("cycles", [])),
            "top_hubs": dep_summary.get("top_hubs", []),
        },
    )


@router.get("/{repo_id}/symbols", response_model=SymbolSearchResponse)
def search_repository_symbols(
    q: str | None = Query(default=None, max_length=120),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> SymbolSearchResponse:
    """Search extracted functions and classes across an indexed repository."""
    files = db.scalars(
        select(RepoFile).where(RepoFile.repo_id == repo.id).order_by(RepoFile.file_path.asc())
    ).all()
    query = q.strip().lower() if q else ""
    items: list[SymbolSearchEntry] = []

    for f in files:
        sym = f.symbols_json or {}
        for cls in sym.get("classes", []):
            name = cls.get("name", "")
            if not query or query in name.lower() or query in f.file_path.lower():
                items.append(
                    SymbolSearchEntry(
                        file_path=f.file_path,
                        language=f.language,
                        kind="class",
                        name=name,
                        line_start=int(cls.get("line_start", 1)),
                        line_end=int(cls.get("line_end", 1)),
                    )
                )
            for method in cls.get("methods", []):
                full_name = f"{name}.{method.get('name', '')}"
                if not query or query in full_name.lower() or query in f.file_path.lower():
                    items.append(
                        SymbolSearchEntry(
                            file_path=f.file_path,
                            language=f.language,
                            kind="method",
                            name=full_name,
                            line_start=int(method.get("line_start", 1)),
                            line_end=int(method.get("line_end", 1)),
                            complexity=method.get("complexity"),
                            args=method.get("args", []),
                        )
                    )
        for fn in sym.get("functions", []):
            name = fn.get("name", "")
            if not query or query in name.lower() or query in f.file_path.lower():
                items.append(
                    SymbolSearchEntry(
                        file_path=f.file_path,
                        language=f.language,
                        kind="function",
                        name=name,
                        line_start=int(fn.get("line_start", 1)),
                        line_end=int(fn.get("line_end", 1)),
                        complexity=fn.get("complexity"),
                        args=fn.get("args", []),
                    )
                )

    return SymbolSearchResponse(repository_id=repo.id, total=len(items), items=items[:300])


@router.get("/{repo_id}/blast-radius", response_model=BlastRadiusResponse)
def get_repository_blast_radius(
    file_path: str = Query(min_length=1, max_length=1000),
    symbol_name: str | None = Query(default=None, max_length=255),
    max_depth: int = Query(default=3, ge=1, le=5),
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> BlastRadiusResponse:
    """Compute direct and transitive file/function dependents for a target file or symbol."""
    clean_path = sanitize_repo_path(file_path)
    if clean_path is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_PATH", "message": "Invalid repository file path."},
        )
    files = db.scalars(select(RepoFile).where(RepoFile.repo_id == repo.id)).all()
    edges = db.scalars(select(DependencyEdge).where(DependencyEdge.repo_id == repo.id)).all()
    result = compute_blast_radius(
        repo_files=list(files),
        dependency_edges=list(edges),
        target_file=clean_path,
        symbol_name=symbol_name,
        max_depth=max_depth,
    )
    return BlastRadiusResponse(repository_id=repo.id, **result)


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repository(
    repo: Repository = Depends(get_owned_repository),
    db: Session = Depends(get_db),
) -> None:
    """Disconnect and delete an owned repository along with its indexed metadata and vectors."""
    delete_repository_vectors(repo.id)
    db.delete(repo)
    db.commit()
