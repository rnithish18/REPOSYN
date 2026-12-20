"""Pydantic schemas for Collaboration Hub workspaces, RBAC, assignments, comments, and activity."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

WorkspaceRole = Literal["owner", "maintainer", "reviewer", "viewer"]
AssignmentStatus = Literal["open", "in_progress", "resolved", "wont_fix"]


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    repo_id: str | None = None


class AddWorkspaceMemberRequest(BaseModel):
    email: EmailStr
    role: WorkspaceRole = "reviewer"


class WorkspaceMemberOut(BaseModel):
    id: str
    user_id: str
    name: str
    email: str
    role: WorkspaceRole
    created_at: datetime


class WorkspaceOut(BaseModel):
    id: str
    name: str
    description: str
    owner_id: str
    repo_id: str | None = None
    my_role: WorkspaceRole
    member_count: int
    created_at: datetime


class WorkspaceDetailResponse(BaseModel):
    workspace: WorkspaceOut
    members: list[WorkspaceMemberOut]


class AssignFindingRequest(BaseModel):
    assignee_user_id: str
    status: AssignmentStatus = "open"


class UpdateAssignmentStatusRequest(BaseModel):
    status: AssignmentStatus


class FindingAssignmentOut(BaseModel):
    id: str
    workspace_id: str
    finding_id: str
    finding_title: str
    finding_severity: str
    file_path: str
    assignee_user_id: str
    assignee_name: str
    assigned_by_user_id: str
    status: AssignmentStatus
    created_at: datetime
    updated_at: datetime


class CreateCommentRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class FindingCommentOut(BaseModel):
    id: str
    workspace_id: str
    finding_id: str
    author_user_id: str
    author_name: str
    body: str
    created_at: datetime


class WorkspaceActivityOut(BaseModel):
    id: str
    workspace_id: str
    actor_user_id: str
    actor_name: str
    action: str
    target_type: str
    target_id: str
    detail: str
    created_at: datetime
