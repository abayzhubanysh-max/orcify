import type {
  CouncilRole,
  CouncilVerdict,
  CustomerReaction,
  DetectiveReport,
  DetectiveStory,
  Experiment,
  ExperimentCreate,
  ExperimentDraft,
  ExperimentPlan,
  FuturesResult,
  Opinion,
  PlanRequest,
  Budgets,
  ClearBoardResponse,
  ReportRecord,
  ScenarioAnswer,
  ScenarioChange,
  ScenarioResult,
  ContractData,
  DocumentInfo,
  HealthResponse,
  IssueCreate,
  IssueUpdate,
  JiraBoard,
  JiraIssue,
  McpServerHealth,
  MemoryCorrection,
  MemoryView,
  PostRecord,
  SendPostResponse,
  TaskCreatedResponse,
  TaskCreateRequest,
  TelegramStatus,
  TemplateInfo,
  ValidationErrorResponse,
} from "../types/api";
import { DEMO } from "../demo/mode";
import { DemoStream, demoRequest } from "../demo/server";
import { ApiError } from "./errors";

export { ApiError };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (DEMO) return demoRequest<T>(path, init);
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    let validation: ValidationErrorResponse | null = null;
    if (response.status === 422) {
      validation = (await response.json()) as ValidationErrorResponse;
    }
    throw new ApiError(response.status, validation);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Прогресс ағыны: EventSource немесе жария демодағы жазба. */
export const openStream = (url: string): EventSource | DemoStream => (DEMO ? new DemoStream(url) : new EventSource(url));

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  mcpHealth: () => request<McpServerHealth[]>("/api/health/mcp"),
  createTask: (body: TaskCreateRequest) => request<TaskCreatedResponse>("/api/tasks", json("POST", body)),
  renderContract: (body: ContractData) => request<DocumentInfo>("/api/legal/contracts", json("POST", body)),

  board: () => request<JiraBoard>("/api/jira/board"),
  createIssue: (body: IssueCreate) => request<JiraIssue>("/api/jira/issues", json("POST", body)),
  updateIssue: (key: string, body: IssueUpdate) => request<JiraIssue>(`/api/jira/issues/${key}`, json("PATCH", body)),
  deleteIssue: (key: string) => request<void>(`/api/jira/issues/${key}`, { method: "DELETE" }),

  postTemplates: () => request<TemplateInfo[]>("/api/posts/templates"),
  posts: () => request<PostRecord[]>("/api/posts"),
  sendPostToTelegram: (postId: string) => request<SendPostResponse>(`/api/posts/${postId}/telegram`, { method: "POST" }),
  telegramStatus: () => request<TelegramStatus>("/api/telegram/status"),
  clearBoard: (scope: "done" | "all") => request<ClearBoardResponse>("/api/jira/clear", json("POST", { scope })),

  budgets: () => request<Budgets>("/api/finance/budgets"),
  saveBudgets: (body: Budgets) => request<Budgets>("/api/finance/budgets", json("PUT", body)),
  reports: () => request<ReportRecord[]>("/api/finance/reports"),
  deleteReport: (id: string) => request<void>(`/api/finance/reports/${id}`, { method: "DELETE" }),
  futures: (id: string, changes: ScenarioChange[]) =>
    request<FuturesResult>(`/api/lab/futures/${id}`, json("POST", { changes })),
  investigate: (id: string, month: string | null) =>
    request<DetectiveReport>(`/api/lab/detective/${id}${month ? "?month=" + month : ""}`),
  detectiveStory: (id: string, month: string) =>
    request<DetectiveStory>(`/api/lab/detective/${id}/story?month=${month}`, { method: "POST" }),
  draftExperiment: (question: string) =>
    request<ExperimentDraft>("/api/lab/experiments/draft", json("POST", { question })),
  planExperiment: (body: PlanRequest) => request<ExperimentPlan>("/api/lab/experiments/plan", json("POST", body)),
  experiments: () => request<Experiment[]>("/api/lab/experiments"),
  createExperiment: (body: ExperimentCreate) => request<Experiment>("/api/lab/experiments", json("POST", body)),
  saveExperiment: (id: string, values: (number | null)[], finish: boolean) =>
    request<Experiment>(`/api/lab/experiments/${id}/values`, json("PUT", { values, finish })),
  deleteExperiment: (id: string) => request<void>(`/api/lab/experiments/${id}`, { method: "DELETE" }),
  customers: (offer: string, batch: number) =>
    request<CustomerReaction[]>("/api/lab/customers", json("POST", { offer, batch })),
  opinion: (question: string, role: CouncilRole, report_id: string | null, previous: Opinion[]) =>
    request<Opinion>("/api/lab/council", json("POST", { question, role, report_id, previous })),
  councilVerdict: (question: string, opinions: Opinion[]) =>
    request<CouncilVerdict>("/api/lab/council/verdict", json("POST", { question, opinions })),
  memory: (id: string) => request<MemoryView>(`/api/finance/reports/${id}/memory`),
  correctMemory: (id: string, corrections: MemoryCorrection[]) =>
    request<MemoryView>(`/api/finance/reports/${id}/memory`, json("POST", { corrections })),
  resetMemory: (id: string) => request<MemoryView>(`/api/finance/reports/${id}/memory`, { method: "DELETE" }),
  askScenario: (id: string, question: string) =>
    request<ScenarioAnswer>(`/api/finance/reports/${id}/scenario`, json("POST", { question })),
  calculateScenario: (id: string, changes: ScenarioChange[]) =>
    request<ScenarioResult>(`/api/finance/reports/${id}/scenario/calculate`, json("POST", { changes })),
  sendReportToTelegram: (id: string) =>
    request<SendPostResponse>(`/api/finance/reports/${id}/telegram`, { method: "POST" }),
};
