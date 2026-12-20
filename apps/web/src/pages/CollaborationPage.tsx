import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, MessageSquare, Plus, Shield, UserPlus, Users } from "lucide-react";
import {
  addFindingComment,
  addWorkspaceMember,
  assignFindingToMember,
  createWorkspace,
  extractApiError,
  fetchFindingComments,
  fetchJobFindings,
  fetchRepositories,
  fetchRepositoryJobs,
  fetchWorkspaceActivities,
  fetchWorkspaceAssignments,
  fetchWorkspaceDetail,
  fetchWorkspaces,
  updateAssignmentStatus,
} from "../services/api";
import { useAuthStore } from "../store/authStore";
import type { AssignmentStatus, WorkspaceRole } from "../types/api";

export const CollaborationPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedRepoId, activeJobId } = useAuthStore();
  const [selectedWsId, setSelectedWsId] = useState<string>("");
  const [wsName, setWsName] = useState("");
  const [wsDesc, setWsDesc] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<WorkspaceRole>("reviewer");
  const [assignFindingId, setAssignFindingId] = useState("");
  const [assigneeUserId, setAssigneeUserId] = useState("");
  const [activeFindingForComments, setActiveFindingForComments] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const workspacesQuery = useQuery({ queryKey: ["workspaces"], queryFn: fetchWorkspaces });
  const workspaces = workspacesQuery.data ?? [];

  useEffect(() => {
    if (!selectedWsId && workspaces.length > 0) {
      setSelectedWsId(workspaces[0].id);
    }
  }, [workspaces, selectedWsId]);

  const detailQuery = useQuery({
    queryKey: ["workspace-detail", selectedWsId],
    queryFn: () => fetchWorkspaceDetail(selectedWsId),
    enabled: Boolean(selectedWsId),
  });
  const assignmentsQuery = useQuery({
    queryKey: ["workspace-assignments", selectedWsId],
    queryFn: () => fetchWorkspaceAssignments(selectedWsId),
    enabled: Boolean(selectedWsId),
  });
  const activitiesQuery = useQuery({
    queryKey: ["workspace-activities", selectedWsId],
    queryFn: () => fetchWorkspaceActivities(selectedWsId),
    enabled: Boolean(selectedWsId),
  });

  const reposQuery = useQuery({ queryKey: ["repositories"], queryFn: fetchRepositories });
  const repos = reposQuery.data?.items ?? [];
  const activeRepoId = detailQuery.data?.workspace.repo_id || selectedRepoId || repos[0]?.id || "";
  const jobsQuery = useQuery({
    queryKey: ["repo-jobs", activeRepoId],
    queryFn: () => fetchRepositoryJobs(activeRepoId),
    enabled: Boolean(activeRepoId),
  });
  const effectiveJobId = activeJobId || jobsQuery.data?.items?.[0]?.id || "";
  const findingsQuery = useQuery({
    queryKey: ["collab-findings", effectiveJobId],
    queryFn: () => fetchJobFindings(effectiveJobId, { limit: 50 }),
    enabled: Boolean(effectiveJobId),
  });

  const commentsQuery = useQuery({
    queryKey: ["finding-comments", selectedWsId, activeFindingForComments],
    queryFn: () => fetchFindingComments(selectedWsId, activeFindingForComments),
    enabled: Boolean(selectedWsId && activeFindingForComments),
  });

  const createWsMutation = useMutation({
    mutationFn: () =>
      createWorkspace({
        name: wsName.trim(),
        description: wsDesc.trim(),
        repo_id: activeRepoId || null,
      }),
    onSuccess: (ws) => {
      setWsName("");
      setWsDesc("");
      setSelectedWsId(ws.id);
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["workspaces"] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const inviteMutation = useMutation({
    mutationFn: () => addWorkspaceMember(selectedWsId, inviteEmail.trim(), inviteRole),
    onSuccess: () => {
      setInviteEmail("");
      setErrorMsg(null);
      queryClient.invalidateQueries({ queryKey: ["workspace-detail", selectedWsId] });
      queryClient.invalidateQueries({ queryKey: ["workspace-activities", selectedWsId] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const assignMutation = useMutation({
    mutationFn: () => assignFindingToMember(selectedWsId, assignFindingId, assigneeUserId),
    onSuccess: () => {
      setErrorMsg(null);
      setActiveFindingForComments(assignFindingId);
      queryClient.invalidateQueries({ queryKey: ["workspace-assignments", selectedWsId] });
      queryClient.invalidateQueries({ queryKey: ["workspace-activities", selectedWsId] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const statusMutation = useMutation({
    mutationFn: ({ findingId, status }: { findingId: string; status: AssignmentStatus }) =>
      updateAssignmentStatus(selectedWsId, findingId, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspace-assignments", selectedWsId] });
      queryClient.invalidateQueries({ queryKey: ["workspace-activities", selectedWsId] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const commentMutation = useMutation({
    mutationFn: () => addFindingComment(selectedWsId, activeFindingForComments, commentBody.trim()),
    onSuccess: () => {
      setCommentBody("");
      queryClient.invalidateQueries({
        queryKey: ["finding-comments", selectedWsId, activeFindingForComments],
      });
      queryClient.invalidateQueries({ queryKey: ["workspace-activities", selectedWsId] });
    },
    onError: (err) => setErrorMsg(extractApiError(err)),
  });

  const detail = detailQuery.data;
  const members = detail?.members ?? [];
  const assignments = assignmentsQuery.data ?? [];
  const activities = activitiesQuery.data ?? [];
  const findings = findingsQuery.data?.items ?? [];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Users size={20} className="text-[#ff7a18]" />
          <div>
            <h1 className="font-display text-xl font-bold text-white">Collaboration Hub</h1>
            <p className="text-xs text-[#aab2b9]">
              Role-based workspaces (owner, maintainer, reviewer, viewer), finding assignments, comments, and activity history.
            </p>
          </div>
        </div>

        {workspaces.length > 0 && (
          <select
            value={selectedWsId}
            onChange={(e) => setSelectedWsId(e.target.value)}
            className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-xs text-white"
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} ({w.my_role})
              </option>
            ))}
          </select>
        )}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-400">
          {errorMsg}
        </div>
      )}

      {/* Create Workspace */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (wsName.trim()) createWsMutation.mutate();
        }}
        className="rounded-xl bg-[#0f1318] border border-[#222933] p-4 flex flex-wrap items-center gap-2.5 text-xs"
      >
        <input
          type="text"
          value={wsName}
          onChange={(e) => setWsName(e.target.value)}
          placeholder="New workspace name"
          className="px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white placeholder-[#6f7883] min-w-[200px]"
        />
        <input
          type="text"
          value={wsDesc}
          onChange={(e) => setWsDesc(e.target.value)}
          placeholder="Description (optional)"
          className="flex-1 px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white placeholder-[#6f7883] min-w-[220px]"
        />
        <button
          type="submit"
          disabled={!wsName.trim() || createWsMutation.isPending}
          className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] font-semibold inline-flex items-center gap-1.5"
        >
          <Plus size={14} />
          <span>Create Workspace</span>
        </button>
      </form>

      {detail && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Members & RBAC */}
          <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Shield size={15} className="text-[#c7ff35]" />
                <h2 className="font-semibold text-white">Members & Roles</h2>
              </div>
              <span className="font-mono-code text-[#c7ff35]">You: {detail.workspace.my_role}</span>
            </div>

            <div className="space-y-2">
              {members.map((m) => (
                <div
                  key={m.id}
                  className="p-2.5 rounded-lg bg-[#090b0d] border border-[#222933] flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="font-semibold text-white">{m.name}</div>
                    <div className="text-[#6f7883]">{m.email}</div>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-[#141a21] border border-[#222933] font-mono-code text-[#ff7a18]">
                    {m.role}
                  </span>
                </div>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (inviteEmail.trim()) inviteMutation.mutate();
              }}
              className="space-y-2 pt-2 border-t border-[#1b222c]"
            >
              <input
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="Member email"
                className="w-full px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
              />
              <div className="flex gap-2">
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as WorkspaceRole)}
                  className="flex-1 px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                >
                  <option value="maintainer">maintainer</option>
                  <option value="reviewer">reviewer</option>
                  <option value="viewer">viewer</option>
                </select>
                <button
                  type="submit"
                  disabled={!inviteEmail.trim() || inviteMutation.isPending}
                  className="px-3 py-2 rounded-lg bg-[#141a21] border border-[#222933] hover:border-[#c7ff35]/50 text-[#c7ff35] inline-flex items-center gap-1"
                >
                  <UserPlus size={13} />
                  <span>Add</span>
                </button>
              </div>
            </form>
          </div>

          {/* Assignable Findings & Comments */}
          <div className="lg:col-span-2 space-y-5">
            <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-4 text-xs">
              <h2 className="font-semibold text-white">Assign Findings & Track Status</h2>

              <div className="flex flex-wrap gap-2">
                <select
                  value={assignFindingId}
                  onChange={(e) => setAssignFindingId(e.target.value)}
                  className="flex-1 min-w-[200px] px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                >
                  <option value="">Select finding...</option>
                  {findings.map((f) => (
                    <option key={f.id} value={f.id}>
                      [{f.severity}] {f.file_path}:{f.line_start ?? 1} — {f.title}
                    </option>
                  ))}
                </select>
                <select
                  value={assigneeUserId}
                  onChange={(e) => setAssigneeUserId(e.target.value)}
                  className="w-48 px-3 py-2 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                >
                  <option value="">Assign to...</option>
                  {members.map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {m.name} ({m.role})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!assignFindingId || !assigneeUserId || assignMutation.isPending}
                  onClick={() => assignMutation.mutate()}
                  className="px-4 py-2 rounded-lg bg-[#ff7a18] hover:bg-[#ff8c38] disabled:opacity-50 text-[#090b0d] font-semibold"
                >
                  Assign
                </button>
              </div>

              {assignments.length === 0 ? (
                <p className="text-[#6f7883]">No findings assigned in this workspace yet.</p>
              ) : (
                <div className="space-y-2">
                  {assignments.map((a) => (
                    <div
                      key={a.id}
                      className="p-3 rounded-lg bg-[#090b0d] border border-[#222933] flex flex-wrap items-center justify-between gap-2"
                    >
                      <div>
                        <div className="font-semibold text-white">{a.finding_title}</div>
                        <div className="font-mono-code text-[#6f7883]">
                          {a.file_path} · Assignee: <span className="text-[#c7ff35]">{a.assignee_name}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <select
                          value={a.status}
                          onChange={(e) =>
                            statusMutation.mutate({
                              findingId: a.finding_id,
                              status: e.target.value as AssignmentStatus,
                            })
                          }
                          className="px-2 py-1 rounded bg-[#141a21] border border-[#222933] text-white font-mono-code"
                        >
                          <option value="open">open</option>
                          <option value="in_progress">in_progress</option>
                          <option value="resolved">resolved</option>
                          <option value="wont_fix">wont_fix</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => setActiveFindingForComments(a.finding_id)}
                          className="px-2.5 py-1 rounded bg-[#141a21] border border-[#222933] text-[#aab2b9] hover:text-white inline-flex items-center gap-1"
                        >
                          <MessageSquare size={12} />
                          <span>Comments</span>
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {activeFindingForComments && (
                <div className="pt-3 border-t border-[#1b222c] space-y-2.5">
                  <div className="font-semibold text-white">Discussion Thread</div>
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {(commentsQuery.data ?? []).map((c) => (
                      <div key={c.id} className="p-2 rounded bg-[#090b0d] border border-[#222933]">
                        <span className="font-semibold text-[#c7ff35]">{c.author_name}: </span>
                        <span className="text-[#f4f6f7]">{c.body}</span>
                      </div>
                    ))}
                  </div>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (commentBody.trim()) commentMutation.mutate();
                    }}
                    className="flex gap-2"
                  >
                    <input
                      type="text"
                      value={commentBody}
                      onChange={(e) => setCommentBody(e.target.value)}
                      placeholder="Add a triage comment..."
                      className="flex-1 px-3 py-1.5 rounded-lg bg-[#090b0d] border border-[#222933] text-white"
                    />
                    <button
                      type="submit"
                      disabled={!commentBody.trim() || commentMutation.isPending}
                      className="px-3 py-1.5 rounded-lg bg-[#c7ff35] text-[#090b0d] font-semibold"
                    >
                      Post
                    </button>
                  </form>
                </div>
              )}
            </div>

            {/* Activity History */}
            <div className="rounded-xl bg-[#0f1318] border border-[#222933] p-5 space-y-3 text-xs">
              <div className="flex items-center gap-2">
                <Activity size={15} className="text-[#ff7a18]" />
                <h2 className="font-semibold text-white">Workspace Activity History</h2>
              </div>
              {activities.length === 0 ? (
                <p className="text-[#6f7883]">No activity recorded yet.</p>
              ) : (
                <div className="space-y-1.5 max-h-48 overflow-y-auto">
                  {activities.map((act) => (
                    <div
                      key={act.id}
                      className="flex items-center justify-between gap-2 border-b border-[#1b222c] pb-1.5 last:border-0"
                    >
                      <div>
                        <span className="font-semibold text-white">{act.actor_name}</span>{" "}
                        <span className="text-[#aab2b9]">{act.detail}</span>
                      </div>
                      <span className="font-mono-code text-[10px] text-[#6f7883] shrink-0">
                        {new Date(act.created_at).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
