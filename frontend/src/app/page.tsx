"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight, BriefcaseBusiness, FileText, FolderOpen, LayoutDashboard,
  LogOut, Search, ShieldCheck, Upload, Download, Users, Clock3,
  LockKeyhole, Plus, GitBranch, MessageSquare, CheckCircle2, GitMerge,
  Save, Eye
} from "lucide-react";

const API = "/backend";

type User = { id: number; name: string; email: string; role: string };
type Matter = {
  id: number; name: string; client_name?: string;
  description?: string; role?: string;
};
type DocumentItem = {
  id: number; filename: string; original_name?: string;
  folder_id?: number | null; folder_path?: string;
  source?: { source_id: string; source_revision: number; sha256: string; replaces_source_revision?: number | null } | null;
};
type FolderItem = { id: number; name: string; parent_id: number | null; path: string };
type EvidenceReview = { matter_id: string | null; fields: Array<{
  key: string; label: string; sources: Array<{ source_id: string; source_revision: number;
    reference: string; value: string; status: string; document_id: number | null; filename?: string }>;
  corrections: Array<{ id: number; value: string; note: string; label: string }>;
  current_correction: { value: string; note: string; label: string } | null;
}> };
type Draft = {
  id: number; title: string; content?: string; version: number;
};
type Branch = {
  id: number; name: string; content: string; version: number;
  base_version: number; draft_id: number;
};
type BranchVersion = { id: number; version: number; parent_version: number; author_id: number; change_note: string; created_at: string; content: string };
type MultiMergePreview = { id: number; left_branch_id: number; right_branch_id: number;
  left_version: number; right_version: number; base_version: number; draft_version: number;
  combined_content: string; conflicts: Array<{ line_start: number; base: string; left: string; right: string }>;
  content_sha256: string; revision: number; status: string };
type Comment = {
  id: number; body: string; anchor_text: string;
  user_id: number; status: string;
};
type Preview = {
  draft_content: string; branch_content: string;
  draft_version: number; branch_version: number;
  has_conflict: boolean; approved: boolean;
  already_merged: boolean; can_merge: boolean;
};
type BranchConflict = { serverVersion: number; serverContent: string; localContent: string };

class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(message: string, status: number, detail: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

const DEMOS = [
  { name: "Maya Sen", email: "maya@vaidh.demo", password: "maya123", role: "Partner" },
  { name: "Arjun Rao", email: "arjun@vaidh.demo", password: "arjun123", role: "Lawyer" },
  { name: "Nisha Verma", email: "nisha@vaidh.demo", password: "nisha123", role: "Lawyer" },
  { name: "Kabir Das", email: "kabir@vaidh.demo", password: "kabir123", role: "Reviewer" },
  { name: "Leena Shah", email: "leena@vaidh.demo", password: "leena123", role: "Partner" },
];

async function request(path: string, token?: string, options: RequestInit = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.detail;
    throw new ApiError(
      typeof detail === "string" ? detail :
      detail ? JSON.stringify(detail) : `Request failed (${response.status})`,
      response.status, detail
    );
  }
  return response;
}

export default function Home() {
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [matters, setMatters] = useState<Matter[]>([]);
  const [selected, setSelected] = useState<Matter | null>(null);
  const [activeView, setActiveView] = useState("overview");
  const [team, setTeam] = useState<Array<{id:number; name:string; email:string; role:string}>>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [folders, setFolders] = useState<FolderItem[]>([]);
  const [currentFolderId, setCurrentFolderId] = useState<number | null>(null);
  const [documentSearch, setDocumentSearch] = useState("");
  const [searchResults, setSearchResults] = useState<Array<{ document_id: number; filename: string; snippet: string; folder_path: string }>>([]);
  const [previewDocument, setPreviewDocument] = useState<{ id: number; filename: string; text: string } | null>(null);
  const [docxEditedText, setDocxEditedText] = useState("");
  const [evidenceReview, setEvidenceReview] = useState<EvidenceReview | null>(null);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [draftContent, setDraftContent] = useState("");
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branch, setBranch] = useState<Branch | null>(null);
  const [branchVersions, setBranchVersions] = useState<BranchVersion[]>([]);
  const [mergeBranchId, setMergeBranchId] = useState("");
  const [multiMerge, setMultiMerge] = useState<MultiMergePreview | null>(null);
  const [multiMergeContent, setMultiMergeContent] = useState("");
  const [multiMergeApproved, setMultiMergeApproved] = useState(false);
  const [branchContent, setBranchContent] = useState("");
  const [branchSaveId, setBranchSaveId] = useState("");
  const [branchConflict, setBranchConflict] = useState<BranchConflict | null>(null);
  const [conflictResolution, setConflictResolution] = useState("");
  const [isOnline, setIsOnline] = useState(() => typeof navigator === "undefined" ? true : navigator.onLine);
  const [presence, setPresence] = useState<Array<{ user_id: number; name: string; last_seen: string }>>([]);
  const [comments, setComments] = useState<Comment[]>([]);
  const [commentText, setCommentText] = useState("");
  const [anchorText, setAnchorText] = useState("");
  const [branchName, setBranchName] = useState("");
  const [draftTitle, setDraftTitle] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [approvalStatus, setApprovalStatus] = useState("");
  const [selectedText, setSelectedText] = useState("");
  const [aiInstruction, setAiInstruction] = useState("Make this wording clearer without changing its meaning.");
  const [aiRequestId, setAiRequestId] = useState("");
  const [aiAttempt, setAiAttempt] = useState(0);
  const [aiStatus, setAiStatus] = useState("");
  const [aiSuggestion, setAiSuggestion] = useState("");
  const [aiBehavior, setAiBehavior] = useState("normal");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("editor");
  const [inviteToken, setInviteToken] = useState("");
  const [acceptInviteMode, setAcceptInviteMode] = useState(false);
  const [acceptInviteToken, setAcceptInviteToken] = useState("");
  const [acceptInviteName, setAcceptInviteName] = useState("");
  const [acceptInvitePassword, setAcceptInvitePassword] = useState("");
  const [email, setEmail] = useState("maya@vaidh.demo");
  const [password, setPassword] = useState("maya123");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");

  const partner = selected?.role === "partner";
  const canEdit = selected?.role === "partner" || selected?.role === "editor";
  const canComment = ["partner", "editor", "reviewer"].includes(selected?.role || "");

  async function loadMatters(auth: string) {
    const response = await request("/cases", auth);
    const data = await response.json();
    setMatters(Array.isArray(data) ? data : data.cases || []);
    setSelected(null);
  }

  async function login(e?: React.FormEvent) {
    e?.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await request("/auth/login", undefined, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      const data = await response.json();
      const auth = data.access_token || data.token;
      if (!auth) throw new Error("Login response did not contain an access token.");
      setToken(auth);
      sessionStorage.setItem("vaidh_token", auth);
      const meResponse = await request("/auth/me", auth);
      const meData = await meResponse.json();
      setUser(meData.user || meData);
      await loadMatters(auth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const saved = sessionStorage.getItem("vaidh_token");
    if (!saved) return;
    request("/auth/me", saved)
      .then(r => r.json())
      .then(async data => {
        setToken(saved);
        setUser(data.user || data);
        await loadMatters(saved);
      })
      .catch(() => {
        sessionStorage.removeItem("vaidh_token");
        setToken("");
      });
  }, []);

  useEffect(() => {
    const online = () => setIsOnline(true);
    const offline = () => setIsOnline(false);
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
    };
  }, []);

  async function loadDrafts(caseId: number, auth = token) {
    const response = await request(`/cases/${caseId}/drafts`, auth);
    const data: Draft[] = await response.json();
    setDrafts(data);
    if (data.length) {
      await openDraft(data[0].id, auth);
    } else {
      setDraft(null);
      setDraftContent("");
      setBranches([]);
      setBranch(null);
    }
  }

  const loadBranches = useCallback(async (caseId: number, auth = token) => {
    const response = await request(`/cases/${caseId}/branches`, auth);
    setBranches(await response.json());
  }, [token]);

  async function openMatter(matter: Matter) {
    setSelected(matter);
    setActiveView("matter");
    setTeam([]);
    setError("");
    setDraft(null);
    setBranch(null);
    setPreview(null);
    try {
      const response = await request(`/cases/${matter.id}/documents`, token);
      const data = await response.json();
      setDocuments(Array.isArray(data) ? data : data.documents || []);
      const evidenceResponse = await request(`/cases/${matter.id}/evidence-review`, token);
      setEvidenceReview(await evidenceResponse.json());
      const folderResponse = await request(`/cases/${matter.id}/folders`, token);
      setFolders(await folderResponse.json());
      setCurrentFolderId(null);
      setSearchResults([]);
      await loadDrafts(matter.id);
      await loadBranches(matter.id);
      const teamResponse = await request(`/cases/${matter.id}/team`, token);
      setTeam(await teamResponse.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load matter.");
    }
  }

  async function openDraft(id: number, auth = token) {
    try {
      const response = await request(`/drafts/${id}`, auth);
      const data: Draft = await response.json();
      setDraft(data);
      setDraftContent(data.content || "");
      setBranch(null);
      setPreview(null);
      if (selected) await loadBranches(selected.id, auth);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load draft.");
    }
  }

  async function createDraft() {
    if (!selected || !draftTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(`/cases/${selected.id}/drafts`, token, {
        method: "POST",
        body: JSON.stringify({ title: draftTitle, content: "" }),
      });
      const data = await response.json();
      setDraftTitle("");
      await loadDrafts(selected.id);
      await openDraft(data.id);
      setNotice("Draft created.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create draft.");
    } finally {
      setBusy(false);
    }
  }

  async function saveDraft() {
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(`/drafts/${draft.id}`, token, {
        method: "PUT",
        body: JSON.stringify({
          content: draftContent,
          expected_version: draft.version,
        }),
      });
      const data = await response.json();
      setDraft({ ...draft, content: data.content, version: data.version });
      setDrafts(items => items.map(d =>
        d.id === draft.id ? { ...d, version: data.version } : d
      ));
      setNotice(`Draft saved · Version ${data.version}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Draft save failed.");
    } finally {
      setBusy(false);
    }
  }

  async function createBranch() {
    if (!draft || !branchName.trim()) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(`/drafts/${draft.id}/branches`, token, {
        method: "POST",
        body: JSON.stringify({ name: branchName }),
      });
      const data = await response.json();
      setBranchName("");
      await loadBranches(selected!.id);
      await openBranch(data.id);
      setNotice("Independent branch created from the saved draft.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create branch.");
    } finally {
      setBusy(false);
    }
  }

  async function openBranch(id: number) {
    setError("");
    try {
      const response = await request(`/branches/${id}`, token);
      const data: Branch = await response.json();
      setBranch(data);
      setBranchSaveId("");
      const pendingKey = user ? `vaidh-pending-branch-${user.id}-${id}` : "";
      const pendingRaw = pendingKey ? localStorage.getItem(pendingKey) : null;
      let restoredPending = false;
      if (pendingRaw) {
        try {
          const pending = JSON.parse(pendingRaw) as { content: string; base_version: number; save_id: string };
          if (pending.content !== data.content) {
            setBranchContent(pending.content);
            setBranchSaveId(pending.save_id);
            if (pending.base_version !== data.version) {
              setBranchConflict({ serverVersion: data.version, serverContent: data.content, localContent: pending.content });
              setConflictResolution(pending.content);
            }
            restoredPending = true;
          }
        } catch {
          if (pendingKey) localStorage.removeItem(pendingKey);
        }
      }
      if (!restoredPending) setBranchContent(data.content);
      setPreview(null);
      const [commentResponse, approvalResponse, versionResponse] = await Promise.all([
        request(`/branches/${id}/comments`, token),
        request(`/branches/${id}/approval`, token),
        request(`/branches/${id}/versions`, token),
      ]);
      setComments(await commentResponse.json());
      const approval = await approvalResponse.json();
      setApprovalStatus(approval.status);
      setBranchVersions(await versionResponse.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load branch.");
    }
  }

  const saveBranch = useCallback(async (autosaveId?: string) => {
    if (!branch) return;
    const saveId = autosaveId || branchSaveId || crypto.randomUUID();
    setBranchSaveId(saveId);
    setBusy(true);
    setError("");
    try {
      const response = await request(`/branches/${branch.id}`, token, {
        method: "PUT",
        body: JSON.stringify({
          content: branchContent,
          expected_version: branch.version,
          save_id: saveId,
          change_note: "Saved branch edits",
        }),
      });
      const data: Branch = await response.json();
      setBranch(data);
      setBranchContent(data.content);
      setBranchSaveId("");
      setBranchConflict(null);
      if (user) localStorage.removeItem(`vaidh-pending-branch-${user.id}-${branch.id}`);
      setPreview(null);
      setApprovalStatus("stale");
      if (selected) await loadBranches(selected.id);
      setNotice(`Branch saved · Version ${data.version}. Previous approval is now stale.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.detail && typeof err.detail === "object") {
        const detail = err.detail as { current_version?: number; current_content?: string };
        if (detail.current_version && typeof detail.current_content === "string") {
          setBranchConflict({ serverVersion: detail.current_version, serverContent: detail.current_content, localContent: branchContent });
          setConflictResolution(branchContent);
        }
      }
      setError(err instanceof Error ? err.message : "Branch save failed.");
    } finally {
      setBusy(false);
    }
  }, [branch, branchContent, branchSaveId, token, selected, user, loadBranches]);

  async function resolveBranchConflict() {
    if (!branch || !branchConflict || !canEdit) return;
    setBusy(true);
    try {
      const saveId = crypto.randomUUID();
      const response = await request(`/branches/${branch.id}`, token, {
        method: "PUT", body: JSON.stringify({ content: conflictResolution,
          expected_version: branchConflict.serverVersion, save_id: saveId,
          change_note: "Resolved concurrent edits" }),
      });
      const data: Branch = await response.json();
      setBranch(data);
      setBranchContent(data.content);
      setBranchConflict(null);
      setBranchSaveId("");
      setNotice(`Conflict resolved as branch v${data.version}; both copies were available during resolution.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resolve branch conflict.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!branch || !user || !canEdit || branchConflict || branchContent === branch.content) return;
    const saveId = branchSaveId || crypto.randomUUID();
    const pendingKey = `vaidh-pending-branch-${user.id}-${branch.id}`;
    localStorage.setItem(pendingKey, JSON.stringify({
      content: branchContent, base_version: branch.version, save_id: saveId,
    }));
    if (!isOnline) return;
    const timer = window.setTimeout(() => { void saveBranch(saveId); }, 1200);
    return () => window.clearTimeout(timer);
  }, [branch, branchContent, branchSaveId, branchConflict, canEdit, isOnline, saveBranch, user]);

  useEffect(() => {
    if (!branch || !token) return;
    let stopped = false;
    const sync = async () => {
      try {
        await request(`/branches/${branch.id}/presence`, token, { method: "POST" });
        const [branchResponse, presenceResponse] = await Promise.all([
          request(`/branches/${branch.id}`, token),
          request(`/branches/${branch.id}/presence`, token),
        ]);
        if (stopped) return;
        const remote: Branch = await branchResponse.json();
        setPresence(await presenceResponse.json());
        if (remote.version > branch.version) {
          if (branchContent === branch.content) {
            setBranch(remote);
            setBranchContent(remote.content);
            const versionsResponse = await request(`/branches/${branch.id}/versions`, token);
            if (!stopped) setBranchVersions(await versionsResponse.json());
          } else {
            setBranchConflict({ serverVersion: remote.version, serverContent: remote.content, localContent: branchContent });
            setConflictResolution(branchContent);
          }
        }
      } catch (err) {
        if (!stopped && err instanceof ApiError && err.status === 403) {
          setError("Matter access was revoked. Local unsent text remains on this device and was not saved.");
        }
      }
    };
    void sync();
    const timer = window.setInterval(() => { void sync(); }, 2500);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [branch, branchContent, token]);

  async function restoreBranchVersion(version: BranchVersion) {
    if (!branch || !canEdit) return;
    const note = window.prompt(`Restore version ${version.version}. Add a change note:`, `Restored version ${version.version}`);
    if (!note?.trim()) return;
    setBusy(true);
    try {
      await request(`/branches/${branch.id}/restore`, token, {
        method: "POST", body: JSON.stringify({ revision_id: version.id, expected_version: branch.version, change_note: note }),
      });
      await openBranch(branch.id);
      setNotice(`Restored wording as a new version after v${branch.version}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not restore version.");
    } finally {
      setBusy(false);
    }
  }

  async function createMultiMerge() {
    if (!branch || !mergeBranchId || !selected) return;
    setBusy(true);
    try {
      const response = await request(`/cases/${selected.id}/multi-merges`, token, {
        method: "POST", body: JSON.stringify({ left_branch_id: branch.id, right_branch_id: Number(mergeBranchId) }),
      });
      const data: MultiMergePreview = await response.json();
      setMultiMerge(data);
      setMultiMergeContent(data.combined_content);
      setMultiMergeApproved(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not compare branches.");
    } finally {
      setBusy(false);
    }
  }

  async function saveMultiMergeResolution() {
    if (!multiMerge) return;
    setBusy(true);
    try {
      const response = await request(`/multi-merges/${multiMerge.id}/resolve`, token, {
        method: "PUT", body: JSON.stringify({ expected_revision: multiMerge.revision, combined_content: multiMergeContent }),
      });
      const data: MultiMergePreview = await response.json();
      setMultiMerge(data);
      setMultiMergeContent(data.combined_content);
      setMultiMergeApproved(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save merge resolution.");
    } finally {
      setBusy(false);
    }
  }

  async function approveMultiMerge() {
    if (!multiMerge) return;
    setBusy(true);
    try {
      await request(`/multi-merges/${multiMerge.id}/approve`, token, { method: "POST" });
      setMultiMergeApproved(true);
      setNotice("Partner approved these branch versions and the exact combined text hash.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not approve combined text.");
    } finally {
      setBusy(false);
    }
  }

  async function mergeMultiBranches() {
    if (!multiMerge) return;
    setBusy(true);
    try {
      const response = await request(`/multi-merges/${multiMerge.id}/merge`, token, { method: "POST" });
      const data = await response.json();
      setNotice(`Combined branches merged into draft v${data.draft_version}.`);
      await loadDrafts(selected!.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not merge branches.");
    } finally {
      setBusy(false);
    }
  }

  async function requestRewrite(retry = false) {
    if (!branch || !selected || !canEdit || !selectedText.trim()) return;
    const requestId = retry && aiRequestId ? aiRequestId : crypto.randomUUID();
    const attemptNumber = retry ? aiAttempt + 1 : 1;
    setAiRequestId(requestId);
    setAiAttempt(attemptNumber);
    setAiSuggestion("");
    setAiStatus("Requesting suggestion…");
    setError("");
    try {
      const createdResponse = await request("/ai/rewrite", token, {
        method: "POST",
        body: JSON.stringify({
          request_id: requestId, attempt_number: attemptNumber,
          case_id: selected.id, branch_id: branch.id, branch_version: branch.version,
          selected_text: selectedText, instruction: aiInstruction,
          context: branchContent, demo_behavior: aiBehavior,
        }),
      });
      let result = await createdResponse.json();
      setAiStatus(result.status === "ready" ? "Suggestion ready to review" : result.status === "failed" ? "Suggestion failed" : "Generating suggestion…");
      while (result.status === "pending") {
        await new Promise(resolve => window.setTimeout(resolve, 400));
        const statusResponse = await request(`/ai/rewrite/${requestId}/${attemptNumber}`, token);
        result = await statusResponse.json();
        if (result.status === "cancelled") {
          setAiStatus("Request cancelled");
          return;
        }
      }
      if (result.status === "ready") {
        setAiSuggestion(result.suggestion || "");
        setAiStatus("Suggestion ready to review");
      } else if (result.status === "failed") {
        setAiStatus("Suggestion failed. Retry to create a new attempt.");
      }
    } catch (err) {
      setAiStatus("Request failed. Retry to create a new attempt.");
      setError(err instanceof Error ? err.message : "AI suggestion failed.");
    }
  }

  async function cancelRewrite() {
    if (!aiRequestId || !aiAttempt) return;
    try {
      await request(`/ai/rewrite/${aiRequestId}/${aiAttempt}/cancel`, token, { method: "POST" });
      setAiStatus("Request cancelled");
      setAiSuggestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel request.");
    }
  }

  async function acceptRewrite() {
    if (!aiRequestId || !aiAttempt || !branch) return;
    setBusy(true);
    try {
      await request(`/ai/rewrite/${aiRequestId}/${aiAttempt}/accept`, token, { method: "POST" });
      await openBranch(branch.id);
      setAiStatus("Suggestion accepted as one new branch revision");
      setAiSuggestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Suggestion is stale or cannot be applied.");
    } finally {
      setBusy(false);
    }
  }

  async function createInvite() {
    if (!selected || !inviteEmail.trim() || !partner) return;
    setBusy(true);
    try {
      const response = await request(`/cases/${selected.id}/invites`, token, {
        method: "POST", body: JSON.stringify({ email: inviteEmail, role: inviteRole, expires_in_hours: 24 }),
      });
      const data = await response.json();
      setInviteToken(data.invite_token);
      setInviteEmail("");
      setNotice(`Single-use ${data.role} invitation created. It expires ${new Date(data.expires_at).toLocaleString()}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create invitation.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeAccess(memberId: number) {
    if (!selected || !partner) return;
    setBusy(true);
    try {
      await request(`/cases/${selected.id}/access/${memberId}`, token, { method: "DELETE" });
      const response = await request(`/cases/${selected.id}/team`, token);
      setTeam(await response.json());
      setNotice("Matter access revoked. Future requests are checked against current access.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke access.");
    } finally {
      setBusy(false);
    }
  }

  async function acceptInvite() {
    setLoading(true);
    setError("");
    try {
      const response = await request("/invites/accept", undefined, {
        method: "POST", body: JSON.stringify({
          token: acceptInviteToken, name: acceptInviteName, password: acceptInvitePassword,
        }),
      });
      const data = await response.json();
      setEmail(data.email);
      setPassword(acceptInvitePassword);
      setAcceptInviteMode(false);
      setNotice("Invitation accepted. Sign in with the invited account to open the matter.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept invitation.");
    } finally {
      setLoading(false);
    }
  }

  async function addComment() {
    if (!branch || !commentText.trim()) return;
    setBusy(true);
    setError("");
    try {
      await request(`/branches/${branch.id}/comments`, token, {
        method: "POST",
        body: JSON.stringify({
          body: commentText,
          anchor_text: anchorText,
        }),
      });
      setCommentText("");
      setAnchorText("");
      const response = await request(`/branches/${branch.id}/comments`, token);
      setComments(await response.json());
      setNotice("Review comment added.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add comment.");
    } finally {
      setBusy(false);
    }
  }

  async function approveBranch() {
    if (!branch) return;
    setBusy(true);
    setError("");
    try {
      await request(`/branches/${branch.id}/approve`, token, { method: "POST" });
      setApprovalStatus("approved");
      setPreview(null);
      setNotice("Branch approved at its current version.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    } finally {
      setBusy(false);
    }
  }

  async function loadPreview() {
    if (!branch) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(`/branches/${branch.id}/merge-preview`, token);
      setPreview(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create merge preview.");
    } finally {
      setBusy(false);
    }
  }

  async function mergeBranch() {
    if (!branch || !preview) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(`/branches/${branch.id}/merge`, token, {
        method: "POST",
        body: JSON.stringify({
          expected_draft_version: preview.draft_version,
          expected_branch_version: preview.branch_version,
        }),
      });
      const data = await response.json();
      setNotice(data.status === "already_merged"
        ? "This branch was already merged."
        : `Merge successful · Main draft version ${data.draft_version}`);
      await loadDrafts(selected!.id);
      await loadBranches(selected!.id);
      setPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Merge failed.");
    } finally {
      setBusy(false);
    }
  }

  async function uploadFile(file?: File) {
    if (!file || !selected) return;
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      body.append("file", file);
      const uploadResponse = await request(`/cases/${selected.id}/documents`, token, { method: "POST", body });
      const uploaded = await uploadResponse.json();
      if (currentFolderId) {
        await request(`/documents/${uploaded.id}/location`, token, {
          method: "PATCH", body: JSON.stringify({ folder_id: currentFolderId }),
        });
      }
      setNotice("Document uploaded successfully.");
      const response = await request(`/cases/${selected.id}/documents`, token);
      setDocuments(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function createFolder() {
    if (!selected || !canEdit) return;
    const name = window.prompt("New folder name:");
    if (!name?.trim()) return;
    try {
      const response = await request(`/cases/${selected.id}/folders`, token, {
        method: "POST", body: JSON.stringify({ name, parent_id: currentFolderId }),
      });
      const folder = await response.json();
      const list = await request(`/cases/${selected.id}/folders`, token);
      setFolders(await list.json());
      setCurrentFolderId(folder.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create folder.");
    }
  }

  async function renameCurrentFolder() {
    if (!currentFolderId || !canEdit) return;
    const folder = folders.find(item => item.id === currentFolderId);
    if (!folder) return;
    const name = window.prompt("Rename folder:", folder.name);
    if (!name?.trim()) return;
    try {
      await request(`/folders/${folder.id}`, token, { method: "PATCH", body: JSON.stringify({ name }) });
      const list = await request(`/cases/${selected!.id}/folders`, token);
      setFolders(await list.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rename folder.");
    }
  }

  async function moveDocument(doc: DocumentItem, folderId: number | null) {
    try {
      await request(`/documents/${doc.id}/location`, token, {
        method: "PATCH", body: JSON.stringify({ folder_id: folderId }),
      });
      const response = await request(`/cases/${selected!.id}/documents`, token);
      setDocuments(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not move document.");
    }
  }

  async function renameDocument(doc: DocumentItem) {
    const filename = window.prompt("Rename document:", doc.filename);
    if (!filename?.trim()) return;
    try {
      await request(`/documents/${doc.id}/location`, token, {
        method: "PATCH", body: JSON.stringify({ filename }),
      });
      const response = await request(`/cases/${selected!.id}/documents`, token);
      setDocuments(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not rename document.");
    }
  }

  async function previewFile(doc: DocumentItem) {
    try {
      const response = await request(`/documents/${doc.id}/preview`, token);
      const data = await response.json();
      setPreviewDocument(data);
      setDocxEditedText(data.text);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed.");
    }
  }

  async function searchDocuments() {
    if (!selected || documentSearch.trim().length < 2) return;
    try {
      const response = await request(`/cases/${selected.id}/search?q=${encodeURIComponent(documentSearch)}`, token);
      setSearchResults(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed.");
    }
  }

  async function exportEditedDocx() {
    if (!previewDocument || !canEdit) return;
    const original = previewDocument.text.split("\n");
    const edited = docxEditedText.split("\n");
    if (original.length !== edited.length) {
      setError("Keep the paragraph count unchanged for this formatting-preserving DOCX export.");
      return;
    }
    try {
      const response = await request(`/documents/${previewDocument.id}/docx-export`, token, {
        method: "POST", body: JSON.stringify({ edits: edited.flatMap((text, paragraph_index) =>
          text === original[paragraph_index] ? [] : [{ paragraph_index, text }]
        ) }),
      });
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `edited-${previewDocument.filename}`;
      anchor.click();
      URL.revokeObjectURL(url);
      setNotice("Edited DOCX exported. Original document structure and paragraph styles are retained; review formatting before final use.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "DOCX export failed.");
    }
  }

  async function downloadFile(doc: DocumentItem) {
    try {
      const response = await request(`/documents/${doc.id}/download`, token);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.original_name || doc.filename || "document";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  }

  async function saveEvidenceCorrection(fieldKey: string, label: string) {
    if (!selected || !canEdit) return;
    const value = window.prompt(`Lawyer correction for ${label}:`);
    if (!value?.trim()) return;
    const note = window.prompt("Correction note (optional):") || "";
    setBusy(true);
    try {
      await request(`/cases/${selected.id}/evidence-corrections`, token, {
        method: "POST", body: JSON.stringify({ field_key: fieldKey, value, note }),
      });
      const response = await request(`/cases/${selected.id}/evidence-review`, token);
      setEvidenceReview(await response.json());
      setNotice("Lawyer correction saved. Partner approval is still separate.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save correction.");
    } finally {
      setBusy(false);
    }
  }

  function navigate(view: string) {
    setError("");
    setNotice("");
    setActiveView(view);
    if (view === "overview" || view === "matters") {
      setSelected(null);
      setDraft(null);
      setBranch(null);
      setPreview(null);
      return;
    }
    if (!selected && matters.length) {
      void openMatter(matters[0]).then(() => setActiveView(view));
    } else if (selected) {
      if (view === "team") {
        request(`/cases/${selected.id}/team`, token)
          .then(r => r.json())
          .then(setTeam)
          .catch(err => setError(err instanceof Error ? err.message : "Could not load team."));
      }
    }
  }

  function logout() {
    sessionStorage.removeItem("vaidh_token");
    setToken("");
    setUser(null);
    setMatters([]);
    setSelected(null);
    setDraft(null);
    setBranch(null);
  }

  const filtered = matters.filter(m =>
    `${m.name} ${m.client_name || ""} ${m.description || ""}`
      .toLowerCase().includes(query.toLowerCase())
  );
  const visibleDocuments = documents.filter(doc => doc.folder_id === currentFolderId);

  const panel: React.CSSProperties = {
    background: "white", border: "1px solid #e9e5ed", borderRadius: 14,
    padding: 20, marginBottom: 20,
  };
  const field: React.CSSProperties = {
    width: "100%", padding: "11px 13px", border: "1px solid #ded9e5",
    borderRadius: 9, background: "#fff", color: "#28243a", font: "inherit",
  };
  const action: React.CSSProperties = {
    display: "inline-flex", alignItems: "center", gap: 8,
    padding: "10px 15px", border: "none", borderRadius: 9,
    background: "#40345f", color: "white", cursor: "pointer",
    fontWeight: 600, marginTop: 10,
  };
  const mutedAction: React.CSSProperties = {
    ...action, background: "#eeeaf4", color: "#40345f",
  };
  const folderTools = <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "12px 0" }}>
    <select style={{ ...field, maxWidth: 280 }} value={currentFolderId ?? "root"}
      onChange={e => setCurrentFolderId(e.target.value === "root" ? null : Number(e.target.value))}>
      <option value="root">Main folder</option>
      {folders.map(folder => <option key={folder.id} value={folder.id}>{folder.path}</option>)}
    </select>
    {canEdit && <button style={mutedAction} onClick={createFolder}>Create nested folder here</button>}
    {canEdit && currentFolderId !== null && <button style={mutedAction} onClick={renameCurrentFolder}>Rename current folder</button>}
    <input style={{ ...field, maxWidth: 250 }} placeholder="Search files in this matter" value={documentSearch}
      onChange={e => setDocumentSearch(e.target.value)} onKeyDown={e => { if (e.key === "Enter") void searchDocuments(); }} />
    <button style={mutedAction} onClick={searchDocuments}><Search size={15} /> Search</button>
  </div>;
  const renderDocument = (doc: DocumentItem) => <div className="document-row" key={doc.id}>
    <span className="doc-icon"><FileText size={20} /></span>
    <div className="doc-info"><strong>{doc.filename}</strong><small>{doc.folder_path || "Main folder"}{doc.source ? ` · Source v${doc.source.source_revision}` : " · Uploaded document"}</small></div>
    <button className="icon-button" onClick={() => void previewFile(doc)} title="Preview"><Eye size={17} /></button>
    {canEdit && <button className="icon-button" onClick={() => void renameDocument(doc)} title="Rename"><FileText size={17} /></button>}
    {canEdit && <select aria-label={`Move ${doc.filename}`} value={doc.folder_id ?? ""}
      onChange={e => void moveDocument(doc, e.target.value ? Number(e.target.value) : null)}>
      <option value="">Main folder</option>{folders.map(folder => <option key={folder.id} value={folder.id}>{folder.path}</option>)}
    </select>}
    <button className="icon-button" onClick={() => void downloadFile(doc)} title="Download"><Download size={18} /></button>
  </div>;

  if (!user) return (
    <main className="login-page">
      <div className="login-art">
        <div className="brand"><span className="brand-mark">V</span> vaidh<span className="brand-dot">.</span></div>
        <div className="login-copy">
          <span className="eyebrow">A BETTER WAY TO PRACTICE</span>
          <h1>Legal work,<br /><em>thoughtfully</em><br />connected.</h1>
          <p>One workspace for your matters, documents, and the people moving them forward.</p>
        </div>
        <div className="art-footer"><ShieldCheck size={17} /> Private by design. Built for legal teams.</div>
      </div>
      <div className="login-panel">
        <div className="login-form-wrap">
          <span className="eyebrow">WELCOME BACK</span>
          <h2>Your workspace<br />awaits.</h2>
          <p className="muted">Sign in to continue to your legal workspace.</p>
          <form onSubmit={login}>
            <label>Email address</label>
            <input value={email} onChange={e => setEmail(e.target.value)} type="email" required />
            <label>Password</label>
            <input value={password} onChange={e => setPassword(e.target.value)} type="password" required />
            {error && <div className="error">{error}</div>}
            <button className="primary full" disabled={loading}>
              {loading ? "Signing in..." : "Sign in"} <ArrowRight size={17} />
            </button>
          </form>
          <button type="button" style={{ ...mutedAction, marginTop: 12 }} onClick={() => setAcceptInviteMode(value => !value)}>
            {acceptInviteMode ? "Back to sign in" : "Accept a matter invitation"}
          </button>
          {acceptInviteMode && <div style={{ marginTop: 10 }}>
            <label>Single-use invite token</label>
            <input style={field} value={acceptInviteToken} onChange={e => setAcceptInviteToken(e.target.value)} />
            <label>Your name</label>
            <input style={field} value={acceptInviteName} onChange={e => setAcceptInviteName(e.target.value)} />
            <label>Create account password (8+ characters)</label>
            <input style={field} type="password" value={acceptInvitePassword} onChange={e => setAcceptInvitePassword(e.target.value)} />
            <button type="button" style={action} disabled={loading || !acceptInviteToken || !acceptInviteName || acceptInvitePassword.length < 8} onClick={acceptInvite}>Accept invitation</button>
          </div>}
          {notice && <p role="status">{notice}</p>}
          <div className="demo-box">
            <div className="demo-title"><span>DEMO ACCESS</span><span>Choose a profile</span></div>
            {DEMOS.map(d => <button className="demo-user" key={d.email}
              onClick={() => { setEmail(d.email); setPassword(d.password); }}>
              <span className="avatar small">{d.name.split(" ").map(x => x[0]).join("")}</span>
              <span className="demo-name">{d.name}<small>{d.role}</small></span>
              <ArrowRight size={15} />
            </button>)}
          </div>
        </div>
      </div>
    </main>
  );

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">V</span> vaidh<span className="brand-dot">.</span></div>
        <div className="workspace-label">WORKSPACE</div>
        <button className={`nav-item ${activeView === "overview" ? "active" : ""}`} onClick={() => navigate("overview")}><LayoutDashboard size={18} /> Overview</button>
        <button className={`nav-item ${activeView === "matters" || activeView === "matter" ? "active" : ""}`} onClick={() => navigate("matters")}><BriefcaseBusiness size={18} /> Matters <span>{matters.length}</span></button>
        <button className={`nav-item ${activeView === "documents" ? "active" : ""}`} onClick={() => navigate("documents")}><FileText size={18} /> Documents</button>
        <button className={`nav-item ${activeView === "team" ? "active" : ""}`} onClick={() => navigate("team")}><Users size={18} /> Team</button>
        <div className="sidebar-bottom">
          <div className="secure-note"><LockKeyhole size={17} /><span>Secure workspace<small>Your access is role-based</small></span></div>
          <button className="profile" onClick={logout}>
            <span className="avatar">{user.name.split(" ").map(x => x[0]).join("")}</span>
            <span>{user.name}<small>{user.role}</small></span>
            <LogOut size={17} />
          </button>
        </div>
      </aside>

      <section className="main-content">
        <header className="topbar">
          <div><span className="breadcrumb">Workspace</span><span className="slash">/</span><strong>{selected ? selected.name : "Overview"}</strong></div>
          <div className="top-user"><span className="online-dot" /> All changes protected
            <span className="avatar small">{user.name.split(" ").map(x => x[0]).join("")}</span>
          </div>
        </header>

        <div className="page-content">
          <div className="welcome-row">
            <div>
              <span className="eyebrow">VAIDH LEGAL WORKSPACE</span>
              <h1>{selected ? selected.name : `Good to see you, ${user.name.split(" ")[0]}.`}</h1>
              <p>{selected ? "Matter documents, drafts and team collaboration." : "Here's what's happening across your workspace."}</p>
            </div>
            {selected && <button className="secondary" onClick={() => {
              setSelected(null); setDraft(null); setBranch(null); setPreview(null);
            }}>← Back to overview</button>}
          </div>

          {error && <div className="error banner">{error}</div>}
          {notice && <div className="success banner" onClick={() => setNotice("")}>{notice} ×</div>}

          {activeView === "team" && selected ? <>
            <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">MATTER COLLABORATORS</span><h2><Users size={20} /> Team members</h2></div>
                <span className="access-pill">{team.length} members</span>
              </div>
              {team.map(member => <div className="document-row" key={member.id}>
                <span className="avatar small">{member.name.split(" ").map(x => x[0]).join("")}</span>
                <div className="doc-info"><strong>{member.name}</strong><small>{member.email}</small></div>
                <span className="access-pill">{member.role}</span>
                {partner && member.id !== user.id && <button style={mutedAction} disabled={busy} onClick={() => revokeAccess(member.id)}>Revoke</button>}
              </div>)}
              {team.length === 0 && <div className="empty-state">No team members found for this matter.</div>}
              {partner && <div style={{ borderTop: "1px solid #eeeaf4", marginTop: 18, paddingTop: 16 }}>
                <h3>Invite to this matter</h3>
                <input style={field} type="email" placeholder="Invitee email" value={inviteEmail} onChange={e => setInviteEmail(e.target.value)} />
                <select style={{ ...field, marginTop: 8 }} value={inviteRole} onChange={e => setInviteRole(e.target.value)}>
                  <option value="editor">Lawyer/editor</option><option value="reviewer">Reviewer</option>
                </select>
                <button style={mutedAction} disabled={busy || !inviteEmail.trim()} onClick={createInvite}>Create single-use invite</button>
                {inviteToken && <p style={{ overflowWrap: "anywhere" }}>Invite token: <code>{inviteToken}</code></p>}
              </div>}
            </div>
          </> : activeView === "documents" && selected ? <>
            <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">MATTER FILES</span><h2><FileText size={20} /> Documents</h2></div>
                <label className="primary upload-button"><Upload size={16} /> {busy ? "Working..." : "Upload document"}
                  <input type="file" hidden disabled={busy || !canEdit} onChange={e => uploadFile(e.target.files?.[0])} />
                </label>
              </div>
              {folderTools}
              {searchResults.map(result => <div className="document-row" key={`search-${result.document_id}`}>
                <div className="doc-info"><strong>{result.filename}</strong><small>{result.folder_path || "Main folder"} · {result.snippet}</small></div>
                <button className="icon-button" onClick={() => void previewFile({ id: result.document_id, filename: result.filename })} title="Preview"><Eye size={17} /></button>
              </div>)}
              {visibleDocuments.map(renderDocument)}
              {visibleDocuments.length === 0 && <div className="empty-state">No documents in this folder.</div>}
          {previewDocument && (
            <div style={{
              ...panel,
              marginTop: 20,
              border: "1px solid #ded6eb",
              maxHeight: "75vh",
              overflowY: "auto",
            }}>
              <div className="section-heading">
                <div>
                  <span className="eyebrow">DOCUMENT PREVIEW</span>
                  <h2><FileText size={20} /> {previewDocument.filename}</h2>
                </div>
                <button
                  className="secondary"
                  onClick={() => setPreviewDocument(null)}
                >
                  Close preview
                </button>
              </div>
              <pre style={{
                whiteSpace: "pre-wrap",
                overflowWrap: "anywhere",
                lineHeight: 1.8,
                fontFamily: "inherit",
                fontSize: 14,
                color: "#302b3b",
                background: "#faf9fc",
                padding: 20,
                borderRadius: 10,
                maxHeight: "55vh",
                overflowY: "auto",
              }}>{previewDocument.text}</pre>
            </div>
          )}
            </div>
          </> : !selected ? <>
            <div className="stats-grid">
              <div className="stat-card"><div className="stat-icon lavender"><BriefcaseBusiness size={19} /></div><span>Accessible matters</span><strong>{matters.length.toString().padStart(2, "0")}</strong><small>Based on your permissions</small></div>
              <div className="stat-card"><div className="stat-icon peach"><FileText size={19} /></div><span>Workspace</span><strong>Active</strong><small>Documents and collaboration</small></div>
              <div className="stat-card"><div className="stat-icon mint"><ShieldCheck size={19} /></div><span>Access level</span><strong className="role-stat">{user.role}</strong><small>Role-based permissions</small></div>
            </div>
            <div className="section-heading">
              <div><span className="eyebrow">YOUR WORKSPACE</span><h2>Recent matters</h2></div>
              <div className="search-box"><Search size={17} /><input placeholder="Search matters..." value={query} onChange={e => setQuery(e.target.value)} /></div>
            </div>
            <div className="matter-grid">
              {filtered.map((m, i) => <button className="matter-card" key={m.id} onClick={() => openMatter(m)}>
                <div className="matter-top"><span className={`matter-icon tone-${i % 3}`}><FolderOpen size={20} /></span><span className="matter-arrow"><ArrowRight size={17} /></span></div>
                <span className="matter-type">LEGAL MATTER</span><h3>{m.name}</h3><p>{m.client_name || m.description || "Matter workspace"}</p>
                <div className="matter-footer"><span><Clock3 size={14} /> Workspace</span><span className="access-pill">{m.role || "Accessible"}</span></div>
              </button>)}
              {filtered.length === 0 && <div className="empty-state">No matters match your search.</div>}
            </div>
          </> : <>
            <div className="matter-summary">
              <div><span className="eyebrow">MATTER OVERVIEW</span><h2>{selected.name}</h2><p>{selected.description || selected.client_name || "Shared matter workspace"}</p></div>
              <span className="access-pill"><ShieldCheck size={14} /> {selected.role} access</span>
            </div>

            {evidenceReview?.matter_id === "A-ACQ-001" && <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">SOURCE REVIEW</span><h2>Evidence-linked terms</h2></div>
                <span className="access-pill">Corrections do not approve a draft</span>
              </div>
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
                  <thead><tr><th style={{ padding: 9 }}>Term</th><th style={{ padding: 9 }}>Source evidence</th><th style={{ padding: 9 }}>Lawyer correction</th><th style={{ padding: 9 }}>Action</th></tr></thead>
                  <tbody>{evidenceReview.fields.map(item => <tr key={item.key} style={{ borderTop: "1px solid #eeeaf4", verticalAlign: "top" }}>
                    <th style={{ padding: 10 }}>{item.label}</th>
                    <td style={{ padding: 10 }}>{item.sources.map((source, index) => <div key={`${source.source_id}-${source.source_revision}-${index}`} style={{ marginBottom: 8 }}>
                      <strong>{source.value}</strong><small style={{ display: "block", color: "#77718a" }}>
                        {source.status === "available" ? <>{source.filename} · {source.reference} · Source v{source.source_revision}{item.sources.some(other => other.source_id === source.source_id && other.source_revision > source.source_revision) ? " · Older version" : ""}</> : <>Source unavailable · {source.reference} · Source v{source.source_revision}</>}
                        {source.document_id && <button className="icon-button" onClick={() => { const doc = documents.find(d => d.id === source.document_id); if (doc) void downloadFile(doc); }}>Open source</button>}
                      </small>
                    </div>)}</td>
                    <td style={{ padding: 10 }}>{item.corrections.length ? item.corrections.map(c => <p key={c.id}><strong>{c.label}: {c.value}</strong>{c.note && <small style={{ display: "block" }}>{c.note}</small>}</p>) : <span className="muted">None entered</span>}</td>
                    <td style={{ padding: 10 }}><button style={mutedAction} disabled={!canEdit || busy} onClick={() => saveEvidenceCorrection(item.key, item.label)}>Add correction</button></td>
                  </tr>)}</tbody>
                </table>
              </div>
            </div>}

            <div style={panel}>
              <div className="section-heading document-heading">
                <div><span className="eyebrow">MATTER FILES</span><h2>Documents</h2></div>
                <label className="primary upload-button"><Upload size={16} /> {busy ? "Working..." : "Upload document"}
                  <input type="file" hidden disabled={busy || !canEdit} onChange={e => uploadFile(e.target.files?.[0])} />
                </label>
              </div>
              {folderTools}
              {searchResults.map(result => <div className="document-row" key={`search-${result.document_id}`}>
                <div className="doc-info"><strong>{result.filename}</strong><small>{result.folder_path || "Main folder"} · {result.snippet}</small></div>
                <button className="icon-button" onClick={() => void previewFile({ id: result.document_id, filename: result.filename })} title="Preview"><Eye size={17} /></button>
              </div>)}
              {visibleDocuments.map(renderDocument)}
              {visibleDocuments.length === 0 && <div className="empty-state"><FolderOpen size={28} /><strong>No documents in this folder</strong><span>Upload a document or choose another folder.</span></div>}
            </div>

            <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">WORKING DOCUMENTS</span><h2><FileText size={20} /> Draft editor</h2></div>
              </div>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 16 }}>
                <select style={{ ...field, maxWidth: 310 }} value={draft?.id || ""}
                  onChange={e => e.target.value && openDraft(Number(e.target.value))}>
                  <option value="">Select a draft</option>
                  {drafts.map(d => <option key={d.id} value={d.id}>{d.title} · v{d.version}</option>)}
                </select>
                <input style={{ ...field, maxWidth: 260 }} placeholder="New draft title"
                  value={draftTitle} onChange={e => setDraftTitle(e.target.value)} />
                <button style={mutedAction} disabled={busy || !canEdit || !draftTitle.trim()} onClick={createDraft}>
                  <Plus size={16} /> Create draft
                </button>
              </div>

              {draft ? <>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 10 }}>
                  <strong>{draft.title}</strong>
                  <span className="access-pill">Main draft · Version {draft.version}</span>
                </div>
                <textarea style={{ ...field, minHeight: 190, resize: "vertical", lineHeight: 1.65 }}
                  value={draftContent} onChange={e => setDraftContent(e.target.value)}
                  readOnly={!canEdit} placeholder="Write or paste agreement wording here..." />
                <button style={action} disabled={busy || !canEdit} onClick={saveDraft}>
                  <Save size={16} /> {busy ? "Saving..." : "Save draft"}
                </button>
                <p style={{ color: "#77718a", fontSize: 12, marginTop: 8 }}>
                  Version checks protect against overwriting a newer saved draft.
                </p>
              </> : <div className="empty-state"><FileText size={26} /><strong>No draft selected</strong><span>Create a draft to begin collaborative editing.</span></div>}
            </div>

            {draft && <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">PARALLEL WORK</span><h2><GitBranch size={20} /> Revision branches</h2></div>
              </div>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 15 }}>
                <input style={{ ...field, maxWidth: 300 }} placeholder="e.g. Arjun's proposed revision"
                  value={branchName} onChange={e => setBranchName(e.target.value)} />
                <button style={mutedAction} disabled={busy || !canEdit || !branchName.trim()} onClick={createBranch}>
                  <Plus size={16} /> Create branch from saved draft
                </button>
              </div>
              {branches.filter(b => b.draft_id === draft.id).length === 0
                ? <p style={{ color: "#77718a" }}>No branches for this draft yet.</p>
                : branches.filter(b => b.draft_id === draft.id).map(b =>
                  <button key={b.id} onClick={() => openBranch(b.id)}
                    style={{
                      ...mutedAction, width: "100%", justifyContent: "space-between",
                      background: branch?.id === b.id ? "#e9e2f3" : "#f6f3f8",
                      marginBottom: 7,
                    }}>
                    <span><GitBranch size={16} /> {b.name}</span>
                    <span>v{b.version} · Base v{b.base_version}</span>
                  </button>
                )}
              {branches.filter(b => b.draft_id === draft.id && b.id !== branch?.id).length > 0 && <div style={{ display: "flex", gap: 10, marginTop: 12, flexWrap: "wrap" }}>
                <select style={{ ...field, maxWidth: 300 }} value={mergeBranchId} onChange={e => setMergeBranchId(e.target.value)}>
                  <option value="">Compare with another branch</option>
                  {branches.filter(b => b.draft_id === draft.id && b.id !== branch?.id).map(b => <option key={b.id} value={b.id}>{b.name} · v{b.version}</option>)}
                </select>
                <button style={mutedAction} disabled={busy || !mergeBranchId} onClick={createMultiMerge}>Compare three-way merge</button>
              </div>}
              {multiMerge && <div style={{ marginTop: 18, padding: 14, background: "#f8f6fa", borderRadius: 10 }}>
                <h3>Three-way merge · branches {multiMerge.left_branch_id} v{multiMerge.left_version} and {multiMerge.right_branch_id} v{multiMerge.right_version}</h3>
                <p>Shared base v{multiMerge.base_version} · Parent draft v{multiMerge.draft_version} · Status: <strong>{multiMerge.status}</strong></p>
                {multiMerge.conflicts.map((conflict, index) => <div key={index} style={{ padding: 10, border: "1px solid #d7a9ad", borderRadius: 8, marginBottom: 10 }}>
                  <strong>Conflict near line {conflict.line_start}</strong>
                  <p>Base: <code>{conflict.base}</code></p><p>First branch: <code>{conflict.left}</code></p><p>Second branch: <code>{conflict.right}</code></p>
                </div>)}
                <label>Combined text. Resolve all visible conflict markers before approval.</label>
                <textarea style={{ ...field, minHeight: 170, marginTop: 5 }} value={multiMergeContent} onChange={e => setMultiMergeContent(e.target.value)} readOnly={!canEdit} />
                {canEdit && <button style={mutedAction} disabled={busy} onClick={saveMultiMergeResolution}>Save combined text</button>}
                {multiMergeContent !== multiMerge.combined_content && <p role="status">Unsaved merge text. Save it before partner approval.</p>}
                <p>Approved text SHA-256: <code>{multiMerge.content_sha256}</code></p>
                {partner && multiMerge.status === "ready_for_approval" && <button style={mutedAction} disabled={busy || multiMergeContent !== multiMerge.combined_content} onClick={approveMultiMerge}>Partner approve exact merge</button>}
                {partner && multiMergeApproved && <button style={action} disabled={busy} onClick={mergeMultiBranches}>Merge both branches into draft</button>}
              </div>}
            </div>}

            {branch && draft?.id === branch.draft_id && <div style={panel}>
              <div className="section-heading">
                <div><span className="eyebrow">BRANCH WORKSPACE</span><h2>{branch.name}</h2></div>
                <span className="access-pill">Branch v{branch.version}</span>
              </div>
            <p role="status" style={{ color: isOnline ? "#466b54" : "#9b5d38" }}>
              {isOnline ? "Online · changes autosave after a short pause" : "Offline · unsent edits are kept in this browser"}
              {presence.length > 0 && ` · Present: ${presence.map(item => item.name).join(", ")}`}
            </p>
              <textarea style={{ ...field, minHeight: 190, resize: "vertical", lineHeight: 1.65 }}
                value={branchContent} onChange={e => { setBranchContent(e.target.value); setBranchSaveId(""); }}
                onSelect={e => {
                  const start = e.currentTarget.selectionStart;
                  const end = e.currentTarget.selectionEnd;
                  if (start !== end) setSelectedText(e.currentTarget.value.slice(start, end));
                }}
                readOnly={!canEdit} />
              <button style={action} disabled={busy || !canEdit} onClick={() => saveBranch()}>
                <Save size={16} /> Save branch
              </button>
              {branchConflict && <div style={{ marginTop: 14, border: "1px solid #c8878f", padding: 14, borderRadius: 10 }}>
                <h3>Concurrent edit needs resolution</h3>
                <p>Your local edit and the latest server version are both preserved below.</p>
                <label>Latest saved version v{branchConflict.serverVersion}</label>
                <pre style={{ whiteSpace: "pre-wrap", background: "#f8f6fa", padding: 10 }}>{branchConflict.serverContent}</pre>
                <label>Your unsent copy</label>
                <pre style={{ whiteSpace: "pre-wrap", background: "#f8f6fa", padding: 10 }}>{branchConflict.localContent}</pre>
                <label>Resolved text</label>
                <textarea style={{ ...field, minHeight: 120 }} value={conflictResolution} onChange={e => setConflictResolution(e.target.value)} />
                <button style={action} disabled={busy || !canEdit} onClick={resolveBranchConflict}>Save resolution as a new version</button>
              </div>}
              <div style={{ marginTop: 16 }}>
                <strong>Immutable versions</strong>
                {branchVersions.map(version => <div key={version.id} className="document-row">
                  <div className="doc-info"><strong>v{version.version} · {version.change_note}</strong><small>Parent v{version.parent_version} · {team.find(member => member.id === version.author_id)?.name || `User ${version.author_id}`} · {new Date(version.created_at).toLocaleString()}</small></div>
                  {canEdit && version.version !== branch.version && <button style={mutedAction} disabled={busy} onClick={() => restoreBranchVersion(version)}>Restore as new version</button>}
                </div>)}
              </div>

              <div style={{ borderTop: "1px solid #eee9f1", marginTop: 22, paddingTop: 18 }}>
                <h3>AI rewrite selected text</h3>
                <p style={{ color: "#77718a", fontSize: 13 }}>Select text in this branch, save the branch first, then request a demo suggestion.</p>
                <textarea style={{ ...field, minHeight: 58 }} readOnly value={selectedText} placeholder="Selected text appears here" />
                <input style={{ ...field, marginTop: 8 }} value={aiInstruction} onChange={e => setAiInstruction(e.target.value)} aria-label="Rewrite instruction" />
                <label style={{ display: "block", marginTop: 8, fontSize: 13 }}>Demo response timing
                  <select style={{ ...field, marginTop: 4 }} value={aiBehavior} onChange={e => setAiBehavior(e.target.value)}>
                    <option value="normal">Normal</option><option value="delayed">Delayed</option><option value="failed">Failed (retry demo)</option>
                  </select>
                </label>
                <button style={mutedAction} disabled={!canEdit || !selectedText.trim() || aiStatus.startsWith("Generating") || busy} onClick={() => requestRewrite(false)}>Request suggestion</button>
                {aiStatus && <p role="status">{aiStatus}</p>}
                {aiStatus.startsWith("Generating") && <button style={mutedAction} onClick={cancelRewrite}>Cancel</button>}
                {aiStatus.includes("failed") && <button style={mutedAction} onClick={() => requestRewrite(true)}>Retry</button>}
                {aiSuggestion && <div style={{ marginTop: 10, padding: 14, background: "#f8f6fa", borderRadius: 10 }}>
                  <strong>Proposed replacement</strong><p style={{ whiteSpace: "pre-wrap" }}>{aiSuggestion}</p>
                  <button style={action} disabled={busy || !canEdit} onClick={acceptRewrite}>Accept as branch revision</button>
                  <button style={mutedAction} onClick={cancelRewrite}>Reject</button>
                </div>}
              </div>

              <div style={{ borderTop: "1px solid #eee9f1", marginTop: 22, paddingTop: 18 }}>
                <h3><MessageSquare size={18} /> Review comments</h3>
                {comments.map(c => <div key={c.id} style={{ padding: 12, background: "#f8f6fa", borderRadius: 9, marginTop: 9 }}>
                  <p style={{ margin: 0 }}>{c.body}</p>
                  {c.anchor_text && <small style={{ color: "#76698d" }}>Anchored to: “{c.anchor_text}”</small>}
                </div>)}
                {comments.length === 0 && <p style={{ color: "#77718a" }}>No review comments yet.</p>}
                {canComment && <div style={{ marginTop: 14 }}>
                  <input style={{ ...field, marginBottom: 8 }} placeholder="Quoted text / clause anchor (optional)"
                    value={anchorText} onChange={e => setAnchorText(e.target.value)} />
                  <textarea style={{ ...field, minHeight: 75 }} placeholder="Write a review comment..."
                    value={commentText} onChange={e => setCommentText(e.target.value)} />
                  <button style={mutedAction} disabled={busy || !commentText.trim()} onClick={addComment}>
                    <MessageSquare size={16} /> Add comment
                  </button>
                </div>}
              </div>

              <div style={{ borderTop: "1px solid #eee9f1", marginTop: 22, paddingTop: 18 }}>
                <h3><ShieldCheck size={18} /> Approval & merge</h3>
                <p style={{ color: "#77718a" }}>
                  Approval status: <strong>{approvalStatus || "Not checked"}</strong>
                </p>
                {partner && <button style={mutedAction} disabled={busy} onClick={approveBranch}>
                  <CheckCircle2 size={16} /> Approve current branch version
                </button>}
                <div>
                  <button style={action} disabled={busy} onClick={loadPreview}>
                    <Eye size={16} /> Generate merge preview
                  </button>
                </div>
                {preview && <div style={{ marginTop: 16, padding: 16, borderRadius: 10, background: "#f7f4fa" }}>
                  <h3>Merge preview</h3>
                  <p>Main draft version: {preview.draft_version} · Branch version: {preview.branch_version}</p>
                  <p>Approval: {preview.approved ? "Current" : "Missing or stale"}</p>
                  <p>Conflict: {preview.has_conflict ? "Yes — parent draft changed" : "No"}</p>
                  <p>Already merged: {preview.already_merged ? "Yes" : "No"}</p>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(220px,1fr))", gap: 12 }}>
                    <div><strong>Current main draft</strong><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", fontSize: 13 }}>{preview.draft_content}</pre></div>
                    <div><strong>Proposed branch</strong><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", fontSize: 13 }}>{preview.branch_content}</pre></div>
                  </div>
                  {partner && <button style={action} disabled={busy || !preview.can_merge} onClick={mergeBranch}>
                    <GitMerge size={16} /> Merge approved branch
                  </button>}
                  {!preview.can_merge && <p style={{ color: "#8a5360", fontSize: 13 }}>
                    Merge unavailable. Check partner approval, branch version and parent draft conflicts.
                  </p>}
                </div>}
              </div>
            </div>}
          </>}

          <footer className="footer">VAIDH WORKSPACE <span>Confidential • Access-controlled • Built for better legal work</span></footer>
        </div>
      </section>
    </main>
  );
}
