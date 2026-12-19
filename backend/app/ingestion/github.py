"""GitHub URL validation and secure REST API client."""

from __future__ import annotations

import base64
import io
import re
import zipfile
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("github")

ALLOWED_GITHUB_HOSTS = {"github.com", "www.github.com"}
OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/\-]{1,150}$")


class GitHubIntegrationError(Exception):
    """Domain error with safe HTTP status code and user-friendly message."""

    def __init__(self, message: str, status_code: int = 400, code: str = "GITHUB_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


@dataclass(frozen=True)
class ParsedGitHubUrl:
    owner: str
    name: str
    canonical_url: str


def validate_github_url(repo_url: str) -> ParsedGitHubUrl:
    """Strictly validate a GitHub repository URL and prevent SSRF/malformed inputs."""
    cleaned = repo_url.strip()
    if not cleaned:
        raise GitHubIntegrationError(
            "Please enter a GitHub repository URL.", status_code=400, code="INVALID_REPO_URL"
        )

    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise GitHubIntegrationError(
            "Only HTTPS GitHub repository URLs (https://github.com/owner/repo) are supported.",
            status_code=400,
            code="INVALID_REPO_URL",
        )
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise GitHubIntegrationError(
            "Repository URL must not contain credentials, query strings, or fragments.",
            status_code=400,
            code="INVALID_REPO_URL",
        )
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_GITHUB_HOSTS:
        raise GitHubIntegrationError(
            "Only github.com repositories are supported.",
            status_code=400,
            code="UNSUPPORTED_GIT_HOST",
        )

    segments = [seg for seg in parsed.path.strip("/").split("/") if seg]
    if len(segments) < 2:
        raise GitHubIntegrationError(
            "Repository URL must follow https://github.com/<owner>/<repository>.",
            status_code=400,
            code="INVALID_REPO_URL",
        )

    owner, repo_name = segments[0], segments[1]
    repo_name = repo_name.removesuffix(".git")

    if not OWNER_REPO_RE.match(owner) or not OWNER_REPO_RE.match(repo_name):
        raise GitHubIntegrationError(
            "Repository owner or name contains invalid characters.",
            status_code=400,
            code="INVALID_REPO_URL",
        )

    return ParsedGitHubUrl(
        owner=owner,
        name=repo_name,
        canonical_url=f"https://github.com/{owner}/{repo_name}",
    )


def validate_branch_name(branch: str) -> str:
    """Validate a git branch name against traversal or injection characters."""
    cleaned = branch.strip()
    if (
        not cleaned or ".." in cleaned or cleaned.startswith(("-", "/")) or cleaned.endswith("/") or not BRANCH_RE.match(cleaned)
    ):
        raise GitHubIntegrationError(
            "Invalid branch name specified.", status_code=400, code="INVALID_BRANCH"
        )
    return cleaned


def parse_github_pr_url(pr_url: str) -> tuple[str, str, int]:
    """Validate a GitHub Pull Request URL and return (owner, name, pr_number)."""
    cleaned = pr_url.strip()
    if not cleaned:
        raise GitHubIntegrationError(
            "Please enter a GitHub Pull Request URL.", status_code=400, code="INVALID_PR_URL"
        )
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise GitHubIntegrationError(
            "Only HTTPS GitHub Pull Request URLs are supported.",
            status_code=400,
            code="INVALID_PR_URL",
        )
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise GitHubIntegrationError(
            "Pull Request URL must not contain credentials, query strings, or fragments.",
            status_code=400,
            code="INVALID_PR_URL",
        )
    if (parsed.hostname or "").lower() not in ALLOWED_GITHUB_HOSTS:
        raise GitHubIntegrationError(
            "Only github.com Pull Request URLs are supported.",
            status_code=400,
            code="UNSUPPORTED_GIT_HOST",
        )
    segments = [seg for seg in parsed.path.strip("/").split("/") if seg]
    if len(segments) < 4 or segments[2] != "pull" or not segments[3].isdigit():
        raise GitHubIntegrationError(
            "Pull Request URL must follow https://github.com/<owner>/<repo>/pull/<number>.",
            status_code=400,
            code="INVALID_PR_URL",
        )
    owner, repo_name, pr_num = segments[0], segments[1], int(segments[3])
    if not OWNER_REPO_RE.match(owner) or not OWNER_REPO_RE.match(repo_name) or pr_num <= 0:
        raise GitHubIntegrationError(
            "Invalid owner, repository, or pull request number.",
            status_code=400,
            code="INVALID_PR_URL",
        )
    return owner, repo_name, pr_num


@dataclass
class GitHubRepoMetadata:
    owner: str
    name: str
    canonical_url: str
    default_branch: str
    description: str | None
    private: bool
    branches: list[str]
    selected_branch: str
    commit_sha: str | None


@dataclass
class GitHubTreeEntry:
    path: str
    sha: str
    size: int


class GitHubClient:
    """Async GitHub REST API v3 client with rate-limit and error handling."""

    API_BASE = "https://api.github.com"

    def __init__(self, token: str | None = None) -> None:
        settings = get_settings()
        effective_token = (token or settings.github_token or "").strip()
        self._headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "REPOSYN/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if effective_token:
            self._headers["Authorization"] = f"Bearer {effective_token}"
        self._timeout = settings.github_timeout_seconds

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        url = f"{self.API_BASE}{path}"
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.request(method, url, headers=self._headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise GitHubIntegrationError(
                "GitHub took too long to respond. Please try again in a moment.",
                status_code=504,
                code="GITHUB_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("GitHub network failure on %s: %s", path, type(exc).__name__)
            raise GitHubIntegrationError(
                "Unable to reach GitHub right now. Check your network connection and try again.",
                status_code=502,
                code="GITHUB_NETWORK_ERROR",
            ) from exc

        if response.status_code == 404:
            raise GitHubIntegrationError(
                "Repository or branch was not found on GitHub (if it is private, add an authorized token in Settings).",
                status_code=404,
                code="GITHUB_NOT_FOUND",
            )
        if response.status_code == 401:
            raise GitHubIntegrationError(
                "GitHub rejected the configured access token. Please update or revoke it in Settings.",
                status_code=401,
                code="GITHUB_UNAUTHORIZED",
            )
        if response.status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                raise GitHubIntegrationError(
                    "GitHub API rate limit reached. Add a GitHub token in Settings or try again later.",
                    status_code=429,
                    code="GITHUB_RATE_LIMIT",
                )
            raise GitHubIntegrationError(
                "GitHub denied access to this repository.",
                status_code=403,
                code="GITHUB_FORBIDDEN",
            )
        if response.status_code >= 400:
            raise GitHubIntegrationError(
                f"GitHub API returned unexpected status {response.status_code}.",
                status_code=502,
                code="GITHUB_API_ERROR",
            )
        return response

    async def inspect_repository(
        self, owner: str, name: str, requested_branch: str | None = None
    ) -> GitHubRepoMetadata:
        repo_resp = await self._request("GET", f"/repos/{owner}/{name}")
        repo_json = repo_resp.json()
        default_branch = repo_json.get("default_branch") or "main"

        branches_resp = await self._request(
            "GET", f"/repos/{owner}/{name}/branches", params={"per_page": 50}
        )
        branches_data = branches_resp.json()
        branch_names = [b["name"] for b in branches_data if isinstance(b, dict) and "name" in b]
        if default_branch not in branch_names:
            branch_names.insert(0, default_branch)

        selected_branch = (
            validate_branch_name(requested_branch) if requested_branch else default_branch
        )

        # Verify selected branch exists and retrieve head commit SHA
        branch_resp = await self._request(
            "GET", f"/repos/{owner}/{name}/branches/{selected_branch}"
        )
        branch_json = branch_resp.json()
        commit_sha = (branch_json.get("commit") or {}).get("sha")

        return GitHubRepoMetadata(
            owner=repo_json.get("owner", {}).get("login", owner),
            name=repo_json.get("name", name),
            canonical_url=repo_json.get("html_url", f"https://github.com/{owner}/{name}"),
            default_branch=default_branch,
            description=repo_json.get("description"),
            private=bool(repo_json.get("private", False)),
            branches=branch_names,
            selected_branch=selected_branch,
            commit_sha=commit_sha,
        )

    async def fetch_tree(
        self, owner: str, name: str, branch_or_sha: str
    ) -> tuple[str, list[GitHubTreeEntry], bool]:
        branch_clean = validate_branch_name(branch_or_sha)
        try:
            branch_resp = await self._request(
                "GET", f"/repos/{owner}/{name}/branches/{branch_clean}"
            )
            commit_sha = (branch_resp.json().get("commit") or {}).get("sha") or branch_clean

            tree_resp = await self._request(
                "GET",
                f"/repos/{owner}/{name}/git/trees/{commit_sha}",
                params={"recursive": "1"},
            )
            tree_json = tree_resp.json()
            entries: list[GitHubTreeEntry] = []
            for item in tree_json.get("tree", []):
                if item.get("type") == "blob" and item.get("path"):
                    entries.append(
                        GitHubTreeEntry(
                            path=item["path"],
                            sha=item.get("sha", ""),
                            size=int(item.get("size") or 0),
                        )
                    )
            return commit_sha, entries, bool(tree_json.get("truncated", False))
        except GitHubIntegrationError as exc:
            if exc.code != "GITHUB_RATE_LIMIT":
                raise
            archive_files = await self.fetch_archive_files(owner, name, branch_clean)
            if not archive_files:
                raise
            entries = [
                GitHubTreeEntry(path=p, sha="", size=len(text.encode("utf-8")))
                for p, text in sorted(archive_files.items())
            ]
            return branch_clean, entries, False

    async def fetch_blob_text(self, owner: str, name: str, blob_sha: str) -> str | None:
        resp = await self._request("GET", f"/repos/{owner}/{name}/git/blobs/{blob_sha}")
        data = resp.json()
        encoding = data.get("encoding")
        content = data.get("content") or ""
        if encoding == "base64":
            raw_bytes = base64.b64decode(content.encode("ascii"), validate=False)
            if b"\x00" in raw_bytes:
                return None
            try:
                return raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                return None
        return content if "\x00" not in content else None

    async def fetch_archive_files(
        self,
        owner: str,
        name: str,
        ref: str,
        *,
        max_zip_bytes: int = 25_000_000,
    ) -> dict[str, str] | None:
        """Download repository archive in one HTTP request to avoid per-blob API rate limits."""
        ref_clean = validate_branch_name(ref)
        has_auth = "Authorization" in self._headers
        url = (
            f"{self.API_BASE}/repos/{owner}/{name}/zipball/{ref_clean}"
            if has_auth
            else f"https://codeload.github.com/{owner}/{name}/zip/{ref_clean}"
        )
        headers = dict(self._headers) if has_auth else {"User-Agent": "REPOSYN/1.0"}
        try:
            async with httpx.AsyncClient(
                timeout=max(self._timeout, 45.0),
                follow_redirects=True,
            ) as client:
                resp = await client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            logger.info("Archive fetch fallback unavailable for %s/%s: %s", owner, name, type(exc).__name__)
            return None

        if resp.status_code != 200 or len(resp.content) > max_zip_bytes:
            return None

        try:
            extracted: dict[str, str] = {}
            with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
                for info in zf.infolist()[:3000]:
                    if info.is_dir() or info.file_size > 500_000:
                        continue
                    parts = info.filename.split("/", 1)
                    if len(parts) < 2 or not parts[1]:
                        continue
                    rel_path = parts[1].replace("\\", "/").lstrip("/")
                    if not rel_path or ".." in rel_path.split("/"):
                        continue
                    raw_bytes = zf.read(info)
                    if b"\x00" in raw_bytes:
                        continue
                    try:
                        extracted[rel_path] = raw_bytes.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
            return extracted
        except (zipfile.BadZipFile, OSError, ValueError):
            return None

    async def fetch_file_content(
        self, owner: str, name: str, file_path: str, ref: str = "main"
    ) -> str | None:
        """Fetch a single file's UTF-8 content at ref (read-only)."""
        clean_path = file_path.replace("\\", "/").lstrip("/")
        if not clean_path or ".." in clean_path.split("/"):
            return None
        resp = await self._request(
            "GET",
            f"/repos/{owner}/{name}/contents/{clean_path}",
            params={"ref": ref},
        )
        data = resp.json()
        if not isinstance(data, dict) or data.get("type") != "file":
            return None
        encoding = data.get("encoding")
        content = data.get("content") or ""
        if encoding == "base64":
            raw_bytes = base64.b64decode(content.encode("ascii"), validate=False)
            if b"\x00" in raw_bytes:
                return None
            try:
                return raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                return None
        return content if "\x00" not in content else None

    async def fetch_pull_request_review_data(
        self, owner: str, name: str, pr_number: int, max_files: int = 25
    ) -> dict[str, Any]:
        """Fetch PR metadata, changed files, diffs, and head file contents (strictly read-only)."""
        pr_resp = await self._request("GET", f"/repos/{owner}/{name}/pulls/{pr_number}")
        pr_json = pr_resp.json()
        head_sha = ((pr_json.get("head") or {}).get("sha") or "").strip()
        base_ref = ((pr_json.get("base") or {}).get("ref") or "main").strip()
        head_ref = ((pr_json.get("head") or {}).get("ref") or "").strip()

        files_resp = await self._request(
            "GET",
            f"/repos/{owner}/{name}/pulls/{pr_number}/files",
            params={"per_page": min(max_files, 100)},
        )
        raw_files = files_resp.json()
        if not isinstance(raw_files, list):
            raw_files = []

        changed_files: list[dict[str, Any]] = []
        for entry in raw_files[:max_files]:
            if not isinstance(entry, dict):
                continue
            filename = str(entry.get("filename") or "").strip()
            if not filename:
                continue
            file_status = str(entry.get("status") or "modified")
            patch = str(entry.get("patch") or "")
            content_text: str | None = None
            if file_status != "removed" and head_sha:
                try:
                    content_text = await self.fetch_file_content(
                        owner, name, filename, ref=head_sha
                    )
                except GitHubIntegrationError:
                    content_text = None

            changed_files.append(
                {
                    "file_path": filename,
                    "status": file_status,
                    "additions": int(entry.get("additions") or 0),
                    "deletions": int(entry.get("deletions") or 0),
                    "changes": int(entry.get("changes") or 0),
                    "patch": patch,
                    "content_text": content_text,
                }
            )

        return {
            "owner": owner,
            "name": name,
            "pr_number": pr_number,
            "title": str(pr_json.get("title") or f"PR #{pr_number}"),
            "html_url": str(pr_json.get("html_url") or f"https://github.com/{owner}/{name}/pull/{pr_number}"),
            "state": str(pr_json.get("state") or "open"),
            "base_ref": base_ref,
            "head_ref": head_ref,
            "head_sha": head_sha,
            "changed_files": changed_files,
        }

    async def fetch_commit_timeline(
        self,
        owner: str,
        name: str,
        branch: str = "main",
        max_commits: int = 15,
        detail_commits: int = 8,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Fetch recent commits and per-file churn counts from GitHub (read-only)."""
        branch_clean = validate_branch_name(branch)
        resp = await self._request(
            "GET",
            f"/repos/{owner}/{name}/commits",
            params={"sha": branch_clean, "per_page": min(max_commits, 30)},
        )
        raw_commits = resp.json()
        if not isinstance(raw_commits, list):
            return [], []

        commits_out: list[dict[str, Any]] = []
        file_churn: dict[str, dict[str, Any]] = {}

        for idx, c in enumerate(raw_commits[:max_commits]):
            if not isinstance(c, dict):
                continue
            sha = str(c.get("sha") or "")
            commit_obj = c.get("commit") or {}
            author_obj = commit_obj.get("author") or {}
            message = str(commit_obj.get("message") or "").splitlines()[0][:180]
            date_str = str(author_obj.get("date") or "")
            author_name = str(author_obj.get("name") or (c.get("author") or {}).get("login") or "unknown")
            files_changed_count = 0

            if sha and idx < detail_commits:
                try:
                    detail_resp = await self._request("GET", f"/repos/{owner}/{name}/commits/{sha}")
                    detail_json = detail_resp.json()
                    files_list = detail_json.get("files") or []
                    files_changed_count = len(files_list)
                    for f in files_list:
                        if not isinstance(f, dict):
                            continue
                        fp = str(f.get("filename") or "").strip()
                        if not fp:
                            continue
                        entry = file_churn.setdefault(
                            fp,
                            {"file_path": fp, "commit_touches": 0, "total_changes": 0},
                        )
                        entry["commit_touches"] += 1
                        entry["total_changes"] += int(f.get("changes") or 0)
                except GitHubIntegrationError:
                    pass

            commits_out.append(
                {
                    "sha": sha[:12],
                    "message": message,
                    "author": author_name,
                    "committed_at": date_str,
                    "files_changed": files_changed_count,
                }
            )

        most_changed = sorted(
            file_churn.values(),
            key=lambda x: (x["commit_touches"], x["total_changes"]),
            reverse=True,
        )[:12]
        return commits_out, most_changed
