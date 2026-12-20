"""Collaboration Hub API endpoints with strict workspace RBAC enforcement."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import (
    Finding,
    FindingAssignment,
    FindingComment,
    Repository,
    User,
    Workspace,
    WorkspaceActivity,
    WorkspaceMember,
)
from app.schemas.collaboration import (
    AddWorkspaceMemberRequest,
    AssignFindingRequest,
    CreateCommentRequest,
    CreateWorkspaceRequest,
    FindingAssignmentOut,
    FindingCommentOut,
    UpdateAssignmentStatusRequest,
    WorkspaceActivityOut,
    WorkspaceDetailResponse,
    WorkspaceMemberOut,
    WorkspaceOut,
)

router = APIRouter(prefix="/workspaces", tags=["Collaboration Hub"])

_MANAGE_MEMBER_ROLES = {"owner", "maintainer"}
_WRITE_TRIAGE_ROLES = {"owner", "maintainer", "reviewer"}


def _require_membership(
    workspace_id: str,
    user: User,
    db: Session,
    allowed_roles: set[str] | None = None,
) -> tuple[Workspace, WorkspaceMember]:
    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "WORKSPACE_NOT_FOUND", "message": "Workspace not found."},
        )
    member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if member is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "NOT_WORKSPACE_MEMBER", "message": "You are not a member of this workspace."},
        )
    if allowed_roles is not None and member.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "INSUFFICIENT_WORKSPACE_ROLE",
                "message": f"Role '{member.role}' does not have permission for this action.",
            },
        )
    return ws, member


def _record_activity(
    db: Session,
    *,
    workspace_id: str,
    actor_user_id: str,
    action: str,
    target_type: str,
    target_id: str,
    detail: str,
) -> None:
    db.add(
        WorkspaceActivity(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
        )
    )


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: CreateWorkspaceRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceOut:
    if payload.repo_id:
        repo = db.get(Repository, payload.repo_id)
        if repo is None or repo.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "REPO_ACCESS_DENIED", "message": "You do not own the linked repository."},
            )

    ws = Workspace(
        name=payload.name.strip(),
        description=payload.description.strip(),
        owner_id=user.id,
        repo_id=payload.repo_id,
    )
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner"))
    _record_activity(
        db,
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="workspace_created",
        target_type="workspace",
        target_id=ws.id,
        detail=f"Created workspace '{ws.name}'",
    )
    db.commit()
    db.refresh(ws)
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        description=ws.description,
        owner_id=ws.owner_id,
        repo_id=ws.repo_id,
        my_role="owner",
        member_count=1,
        created_at=ws.created_at,
    )


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceOut]:
    memberships = list(
        db.scalars(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id)).all()
    )
    out: list[WorkspaceOut] = []
    for m in memberships:
        ws = db.get(Workspace, m.workspace_id)
        if ws is None:
            continue
        cnt = len(
            db.scalars(
                select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id)
            ).all()
        )
        out.append(
            WorkspaceOut(
                id=ws.id,
                name=ws.name,
                description=ws.description,
                owner_id=ws.owner_id,
                repo_id=ws.repo_id,
                my_role=m.role,  # type: ignore[arg-type]
                member_count=cnt,
                created_at=ws.created_at,
            )
        )
    return out


@router.get("/{workspace_id}", response_model=WorkspaceDetailResponse)
def get_workspace_detail(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceDetailResponse:
    ws, me = _require_membership(workspace_id, user, db)
    members = list(
        db.scalars(
            select(WorkspaceMember).where(WorkspaceMember.workspace_id == ws.id)
        ).all()
    )
    member_outs: list[WorkspaceMemberOut] = []
    for m in members:
        u = db.get(User, m.user_id)
        if u is None:
            continue
        member_outs.append(
            WorkspaceMemberOut(
                id=m.id,
                user_id=u.id,
                name=u.name,
                email=u.email,
                role=m.role,  # type: ignore[arg-type]
                created_at=m.created_at,
            )
        )
    return WorkspaceDetailResponse(
        workspace=WorkspaceOut(
            id=ws.id,
            name=ws.name,
            description=ws.description,
            owner_id=ws.owner_id,
            repo_id=ws.repo_id,
            my_role=me.role,  # type: ignore[arg-type]
            member_count=len(member_outs),
            created_at=ws.created_at,
        ),
        members=member_outs,
    )


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberOut)
def add_or_update_member(
    workspace_id: str,
    payload: AddWorkspaceMemberRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceMemberOut:
    ws, actor = _require_membership(workspace_id, user, db, allowed_roles=_MANAGE_MEMBER_ROLES)
    target_user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "USER_NOT_FOUND", "message": "No registered user matches that email."},
        )
    if payload.role == "owner" and actor.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "OWNER_ONLY", "message": "Only workspace owners can grant owner role."},
        )

    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.user_id == target_user.id,
        )
    )
    if existing:
        if existing.role == "owner" and actor.role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "OWNER_PROTECTED", "message": "Only owners can modify an owner's role."},
            )
        existing.role = payload.role
        member = existing
    else:
        member = WorkspaceMember(
            workspace_id=ws.id, user_id=target_user.id, role=payload.role
        )
        db.add(member)

    _record_activity(
        db,
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="member_role_updated",
        target_type="user",
        target_id=target_user.id,
        detail=f"Set {target_user.email} role to {payload.role}",
    )
    db.commit()
    db.refresh(member)
    return WorkspaceMemberOut(
        id=member.id,
        user_id=target_user.id,
        name=target_user.name,
        email=target_user.email,
        role=member.role,  # type: ignore[arg-type]
        created_at=member.created_at,
    )


@router.get("/{workspace_id}/assignments", response_model=list[FindingAssignmentOut])
def list_workspace_assignments(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FindingAssignmentOut]:
    ws, _ = _require_membership(workspace_id, user, db)
    rows = list(
        db.scalars(
            select(FindingAssignment)
            .where(FindingAssignment.workspace_id == ws.id)
            .order_by(FindingAssignment.updated_at.desc())
        ).all()
    )
    out: list[FindingAssignmentOut] = []
    for a in rows:
        finding = db.get(Finding, a.finding_id)
        assignee = db.get(User, a.assignee_user_id)
        if finding is None or assignee is None:
            continue
        out.append(
            FindingAssignmentOut(
                id=a.id,
                workspace_id=a.workspace_id,
                finding_id=a.finding_id,
                finding_title=finding.title,
                finding_severity=finding.severity,
                file_path=finding.file_path,
                assignee_user_id=assignee.id,
                assignee_name=assignee.name,
                assigned_by_user_id=a.assigned_by_user_id,
                status=a.status,  # type: ignore[arg-type]
                created_at=a.created_at,
                updated_at=a.updated_at,
            )
        )
    return out


@router.post(
    "/{workspace_id}/findings/{finding_id}/assign",
    response_model=FindingAssignmentOut,
)
def assign_finding(
    workspace_id: str,
    finding_id: str,
    payload: AssignFindingRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingAssignmentOut:
    ws, _ = _require_membership(workspace_id, user, db, allowed_roles=_WRITE_TRIAGE_ROLES)
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found."},
        )
    if ws.repo_id and finding.repo_id != ws.repo_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "FINDING_REPO_MISMATCH", "message": "Finding does not belong to workspace repository."},
        )
    assignee_member = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.user_id == payload.assignee_user_id,
        )
    )
    assignee_user = db.get(User, payload.assignee_user_id)
    if assignee_member is None or assignee_user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "ASSIGNEE_NOT_MEMBER", "message": "Assignee must be a member of this workspace."},
        )

    existing = db.scalar(
        select(FindingAssignment).where(
            FindingAssignment.workspace_id == ws.id,
            FindingAssignment.finding_id == finding.id,
        )
    )
    if existing:
        existing.assignee_user_id = assignee_user.id
        existing.assigned_by_user_id = user.id
        existing.status = payload.status
        assignment = existing
    else:
        assignment = FindingAssignment(
            workspace_id=ws.id,
            finding_id=finding.id,
            assignee_user_id=assignee_user.id,
            assigned_by_user_id=user.id,
            status=payload.status,
        )
        db.add(assignment)

    _record_activity(
        db,
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="finding_assigned",
        target_type="finding",
        target_id=finding.id,
        detail=f"Assigned '{finding.title[:80]}' to {assignee_user.name} ({payload.status})",
    )
    db.commit()
    db.refresh(assignment)
    return FindingAssignmentOut(
        id=assignment.id,
        workspace_id=assignment.workspace_id,
        finding_id=assignment.finding_id,
        finding_title=finding.title,
        finding_severity=finding.severity,
        file_path=finding.file_path,
        assignee_user_id=assignee_user.id,
        assignee_name=assignee_user.name,
        assigned_by_user_id=assignment.assigned_by_user_id,
        status=assignment.status,  # type: ignore[arg-type]
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
    )


@router.patch(
    "/{workspace_id}/findings/{finding_id}/status",
    response_model=FindingAssignmentOut,
)
def update_assignment_status(
    workspace_id: str,
    finding_id: str,
    payload: UpdateAssignmentStatusRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingAssignmentOut:
    ws, _ = _require_membership(workspace_id, user, db, allowed_roles=_WRITE_TRIAGE_ROLES)
    assignment = db.scalar(
        select(FindingAssignment).where(
            FindingAssignment.workspace_id == ws.id,
            FindingAssignment.finding_id == finding_id,
        )
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "ASSIGNMENT_NOT_FOUND", "message": "Finding is not assigned in this workspace."},
        )
    finding = db.get(Finding, finding_id)
    assignee = db.get(User, assignment.assignee_user_id)
    if finding is None or assignee is None:
        raise HTTPException(status_code=404, detail={"code": "NOT_FOUND", "message": "Finding or assignee missing."})

    assignment.status = payload.status
    if payload.status == "resolved":
        finding.status = "resolved"
    _record_activity(
        db,
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="finding_status_updated",
        target_type="finding",
        target_id=finding.id,
        detail=f"Updated '{finding.title[:80]}' status to {payload.status}",
    )
    db.commit()
    db.refresh(assignment)
    return FindingAssignmentOut(
        id=assignment.id,
        workspace_id=assignment.workspace_id,
        finding_id=assignment.finding_id,
        finding_title=finding.title,
        finding_severity=finding.severity,
        file_path=finding.file_path,
        assignee_user_id=assignee.id,
        assignee_name=assignee.name,
        assigned_by_user_id=assignment.assigned_by_user_id,
        status=assignment.status,  # type: ignore[arg-type]
        created_at=assignment.created_at,
        updated_at=assignment.updated_at,
    )


@router.get(
    "/{workspace_id}/findings/{finding_id}/comments",
    response_model=list[FindingCommentOut],
)
def list_finding_comments(
    workspace_id: str,
    finding_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FindingCommentOut]:
    ws, _ = _require_membership(workspace_id, user, db)
    rows = list(
        db.scalars(
            select(FindingComment)
            .where(
                FindingComment.workspace_id == ws.id,
                FindingComment.finding_id == finding_id,
            )
            .order_by(FindingComment.created_at.asc())
        ).all()
    )
    out: list[FindingCommentOut] = []
    for c in rows:
        author = db.get(User, c.author_user_id)
        out.append(
            FindingCommentOut(
                id=c.id,
                workspace_id=c.workspace_id,
                finding_id=c.finding_id,
                author_user_id=c.author_user_id,
                author_name=author.name if author else "Unknown",
                body=c.body,
                created_at=c.created_at,
            )
        )
    return out


@router.post(
    "/{workspace_id}/findings/{finding_id}/comments",
    response_model=FindingCommentOut,
    status_code=status.HTTP_201_CREATED,
)
def add_finding_comment(
    workspace_id: str,
    finding_id: str,
    payload: CreateCommentRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FindingCommentOut:
    ws, _ = _require_membership(workspace_id, user, db, allowed_roles=_WRITE_TRIAGE_ROLES)
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FINDING_NOT_FOUND", "message": "Finding not found."},
        )
    comment = FindingComment(
        workspace_id=ws.id,
        finding_id=finding.id,
        author_user_id=user.id,
        body=payload.body.strip(),
    )
    db.add(comment)
    _record_activity(
        db,
        workspace_id=ws.id,
        actor_user_id=user.id,
        action="comment_added",
        target_type="finding",
        target_id=finding.id,
        detail=f"Commented on '{finding.title[:60]}'",
    )
    db.commit()
    db.refresh(comment)
    return FindingCommentOut(
        id=comment.id,
        workspace_id=comment.workspace_id,
        finding_id=comment.finding_id,
        author_user_id=comment.author_user_id,
        author_name=user.name,
        body=comment.body,
        created_at=comment.created_at,
    )


@router.get("/{workspace_id}/activities", response_model=list[WorkspaceActivityOut])
def list_workspace_activities(
    workspace_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceActivityOut]:
    ws, _ = _require_membership(workspace_id, user, db)
    rows = list(
        db.scalars(
            select(WorkspaceActivity)
            .where(WorkspaceActivity.workspace_id == ws.id)
            .order_by(WorkspaceActivity.created_at.desc())
            .limit(50)
        ).all()
    )
    out: list[WorkspaceActivityOut] = []
    for a in rows:
        actor = db.get(User, a.actor_user_id)
        out.append(
            WorkspaceActivityOut(
                id=a.id,
                workspace_id=a.workspace_id,
                actor_user_id=a.actor_user_id,
                actor_name=actor.name if actor else "Unknown",
                action=a.action,
                target_type=a.target_type,
                target_id=a.target_id,
                detail=a.detail,
                created_at=a.created_at,
            )
        )
    return out
