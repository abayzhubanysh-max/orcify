/**
 * Жария сайттың «сервері»: тақта, мұрағат және есептеулер браузердің өзінде жүреді.
 * Мысалдардың жауаптары — backend/scripts/record_demo.py жазған нағыз Gemma 4 нәтижелері.
 * Келушінің өз мәтініне видеокартадағы Gemma жауап береді (live.ts), егер ол қосылған болса.
 */
import { ApiError, DemoLimit } from "../lib/errors";
import type {
  Budgets,
  CouncilRole,
  DetectiveReport,
  Experiment,
  ExperimentCreate,
  IssueCreate,
  IssueUpdate,
  JiraBoard,
  JiraIssue,
  McpServerHealth,
  MemoryCorrection,
  MemoryRevision,
  PlanRequest,
  PostRecord,
  ProgressEvent,
  ReportRecord,
  ScenarioChange,
  TaskCreateRequest,
  TaskResult,
  TelegramStatus,
  TemplateInfo,
} from "../types/api";
import { analyze, calculate, createExperiment, plan, remember, simulate, type MonthFlow } from "./calc";
import { askLive, isContract, LIVE, streamLive } from "./live";

interface RecordedTask {
  request: { text: string; domain?: string; post_template?: string; file?: string; opening_balance?: number };
  events: { data: ProgressEvent }[];
  board: JiraBoard;
}
interface Recording {
  tasks: Record<string, RecordedTask>;
  seed: { tasks: string[]; board: JiraBoard; year: string };
  templates: TemplateInfo[];
  mcp: McpServerHealth[];
  answers: Record<string, unknown>;
  reports: ReportRecord[];
  posts: PostRecord[];
  history: Record<string, MonthFlow[]>;
}

const LIMIT =
  "Бұл – демо нұсқа: ЖИ тек дайын мысалдарға жауап береді. Мысалдардың бірін таңдап, мәтінін өзгертпей жіберіңіз.";
const LOCAL_ONLY = {
  Legal: "Өз келісімшартыңыз тек толық нұсқада жасалады: шарт деректері бұлтқа жіберілмейді. Мұнда дайын мысалды қараңыз.",
  Finance: "Өз банк үзіндіңіз тек толық нұсқада талданады: оның жолдары бұлтқа жіберілмейді. Мұнда дайын мысалды қараңыз.",
};
const NO_BOT = "Демо нұсқада Telegram-бот қосылмаған.";
const wait = (ms: number) => new Promise<void>((done) => window.setTimeout(done, ms));
const now = () => new Date().toISOString();

let recording: Recording;
let board: JiraBoard;
let posts: PostRecord[];
let reports: ReportRecord[];
let budgets: Budgets = { items: [] };
let experiments: Experiment[] = [];
const revisions = new Map<string, MemoryRevision[]>();
let nextKey: number;
const waiting = new Map<string, { task: RecordedTask | null; body: TaskCreateRequest }>();
let loading: Promise<void> | null = null;

const resultOf = (task: RecordedTask): TaskResult | undefined => task.events.find((e) => e.data.result)?.data.result;

function load(): Promise<void> {
  loading ??= fetch("/demo/data.json")
    .then((response) => {
      if (!response.ok) throw new ApiError(response.status, null);
      return response.json() as Promise<Recording>;
    })
    .then((data) => {
      recording = data;
      board = structuredClone(data.seed.board);
      const seeds = data.seed.tasks.map((name) => resultOf(data.tasks[name]!));
      posts = data.posts.filter((p) => seeds.some((r) => r?.smm?.post.post_id === p.post.post_id));
      reports = data.reports.filter((r) => r.file.report_id === data.seed.year);
      const keys = Object.values(data.tasks).flatMap((t) => t.board.issues.map((i) => Number(i.key.split("-")[1])));
      nextKey = Math.max(...keys) + 1;
    })
    .catch((error: unknown) => {
      loading = null;
      throw error;
    });
  return loading;
}

function put(issue: JiraIssue) {
  board.issues = [issue, ...board.issues.filter((i) => i.key !== issue.key)];
}

function find(body: TaskCreateRequest): RecordedTask | null {
  return (
    Object.values(recording.tasks).find(
      ({ request: r }) =>
        r.text === body.text.trim() &&
        r.domain === body.domain &&
        r.post_template === body.post_template &&
        r.file === body.attachment?.filename &&
        (!r.file || r.opening_balance === body.opening_balance),
    ) ?? null
  );
}

function answer(key: string): unknown {
  const found = recording.answers[key];
  if (found === undefined) throw new DemoLimit(LIMIT);
  return found;
}

/** Мысал болса — жазылған жауап, болмаса видеокартадағы модель. */
async function respond(key: string, pause: number, path: string, body: object): Promise<unknown> {
  if (LIVE && !(key in recording.answers)) return askLive(path, body);
  const found = answer(key);
  await wait(pause);
  return found;
}

function report(id: string): ReportRecord {
  const found = reports.find((r) => r.file.report_id === id);
  if (!found) throw new ApiError(404, null);
  return found;
}

function investigate(id: string, month: string | null): DetectiveReport {
  if (id !== recording.seed.year) throw new DemoLimit("Демо нұсқада тергеу кофехананың 12 айлық есебіне жазылған. Сол есепті таңдаңыз.");
  const found = answer("detective|" + (month ?? "")) as DetectiveReport;
  // Түсіндірмесі жазылмаған ай ұсынылмайды.
  const months = found.months.filter(
    (m) => !(recording.answers["detective|" + m] as DetectiveReport).meaningful || "story|" + m in recording.answers,
  );
  return { ...found, months };
}

async function route(method: string, path: string, body: unknown): Promise<unknown> {
  const url = new URL(path, "http://demo");
  const parts = url.pathname.split("/").slice(2);
  const [area, second = "", id = "", action] = parts;
  const call = method + " " + parts.slice(0, 2).join("/");

  if (area === "finance" && second === "reports" && action === "memory") {
    const found = report(id);
    let saved = revisions.get(id) ?? [];
    if (method === "DELETE") saved = [];
    if (method === "POST") {
      const { corrections } = body as { corrections: MemoryCorrection[] };
      saved = [...saved, { number: saved.length + 1, created_at: now(), corrections }];
    }
    revisions.set(id, saved);
    const view = found.baseline && remember(found, found.baseline, recording.history[id] ?? [], saved);
    if (!view) throw new ApiError(409, null);
    return view;
  }

  if (area === "telegram") {
    const status: TelegramStatus = {
      configured: false, polling: false, bot_username: null, bot_name: null, linked_chats: 0, handled_messages: 0,
      completed_runs: 0, auto_send: false, auto_pending: 0, auto_sent: 0, auto_failed: 0, last_error: null,
    };
    return status;
  }
  if (path.endsWith("/telegram")) throw new DemoLimit(NO_BOT);
  if (area === "health")
    return second === "mcp" ? recording.mcp : { status: "ok", llm: { reachable: false, model: "Gemma 4 E4B", latency_ms: 0 } };

  if (area === "tasks") {
    const task_id = crypto.randomUUID();
    const request = body as TaskCreateRequest;
    waiting.set("/api/tasks/" + task_id + "/events", { task: find(request), body: request });
    return { task_id, events_url: "/api/tasks/" + task_id + "/events" };
  }

  switch (call) {
    case "GET jira/board":
      return structuredClone(board);
    case "POST jira/issues": {
      const issue: JiraIssue = {
        description: "", status: "todo", type: "task", priority: "medium", labels: [], story_points: null,
        assignee: null, domain: null, task_id: null, parent_key: null, attachments: [],
        ...(body as IssueCreate), key: board.project_key + "-" + nextKey++, created_at: now(), updated_at: now(),
      };
      put(issue);
      return issue;
    }
    case "PATCH jira/issues": {
      const index = board.issues.findIndex((i) => i.key === id);
      const current = board.issues[index];
      if (!current) throw new ApiError(404, null);
      const issue = { ...current, ...(body as IssueUpdate), updated_at: now() };
      if (issue.status !== current.status) put(issue);
      else board.issues[index] = issue;
      return issue;
    }
    case "DELETE jira/issues":
      board.issues = board.issues.filter((i) => i.key !== id);
      return undefined;
    case "POST jira/clear": {
      const before = board.issues.length;
      board.issues = (body as { scope: string }).scope === "all" ? [] : board.issues.filter((i) => i.status !== "done");
      return { removed: before - board.issues.length };
    }
    case "GET posts/templates":
      return recording.templates;
    case "GET posts":
      return [...posts];
    case "GET finance/budgets":
      return budgets;
    case "PUT finance/budgets":
      return (budgets = body as Budgets);
    case "GET finance/reports":
      return [...reports];
    case "DELETE finance/reports":
      reports = reports.filter((r) => r.file.report_id !== id);
      return undefined;
    case "POST finance/reports": {
      const { baseline } = report(id);
      if (!baseline) throw new ApiError(409, null);
      if (parts[4] === "calculate") return calculate(baseline, (body as { changes: ScenarioChange[] }).changes);
      const { question } = body as { question: string };
      if (id === recording.seed.year) return respond("scenario|" + question, 1400, "scenario", { question, baseline });
      if (!LIVE) throw new DemoLimit(LIMIT);
      return askLive("scenario", { question, baseline });
    }
    case "POST legal/contracts":
      throw new DemoLimit(
        "Түзетілген шарт тек толық нұсқада жасалады. Дайын Word құжатын көру үшін «Хат-алмасудан келісімшарт» мысалын іске қосыңыз.",
      );
    case "POST lab/futures": {
      const { baseline } = report(id);
      const result = baseline && simulate(baseline, recording.history[id] ?? [], (body as { changes: ScenarioChange[] }).changes);
      if (!result) throw new ApiError(409, null);
      return result;
    }
    case "GET lab/detective":
      return investigate(id, url.searchParams.get("month"));
    case "POST lab/detective":
      await wait(1800);
      return answer("story|" + url.searchParams.get("month"));
    case "GET lab/experiments":
      return [...experiments];
    case "POST lab/experiments": {
      if (id === "plan") return plan(body as PlanRequest);
      if (id === "draft") {
        const { question } = body as { question: string };
        return respond("draft|" + question, 1200, "draft", { question });
      }
      const created = createExperiment(body as ExperimentCreate);
      experiments = [created, ...experiments];
      return created;
    }
    case "PUT lab/experiments": {
      const { values, finish } = body as { values: (number | null)[]; finish: boolean };
      const current = experiments.find((e) => e.id === id);
      if (!current || action !== "values") throw new ApiError(404, null);
      const schedule = current.schedule.map((d, i) => ({ ...d, value: values[i] ?? null }));
      const saved = { ...current, schedule, finished: finish, outcome: finish ? analyze(schedule) : null };
      experiments = experiments.map((e) => (e.id === id ? saved : e));
      return saved;
    }
    case "DELETE lab/experiments":
      experiments = experiments.filter((e) => e.id !== id);
      return undefined;
    case "POST lab/customers": {
      const { offer, batch } = body as { offer: string; batch: number };
      return respond("customers|" + batch + "|" + offer, 900, "customers", { offer, batch });
    }
    case "POST lab/council": {
      const { question, role, report_id } = body as { question: string; role: CouncilRole; report_id?: string | null };
      if (id === "verdict") return respond("verdict|" + question, 1500, "council/verdict", body as object);
      const baseline = reports.find((r) => r.file.report_id === report_id)?.baseline ?? null;
      return respond("opinion|" + role + "|" + question, 1500, "council", { ...(body as object), baseline });
    }
  }
  throw new ApiError(404, null);
}

export async function demoRequest<T>(path: string, init?: RequestInit): Promise<T> {
  await load();
  const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
  return (await route(init?.method ?? "GET", path, body)) as T;
}

const SLOW = new Set(["writing_copy", "extracting_entities", "generating_report", "planning_tasks", "rendering_post", "analyzing_csv"]);

/** Аяқталған жазба галереяға, мұрағатқа және тақтаға түседі. */
function finish(task: RecordedTask) {
  const result = resultOf(task);
  const post = recording.posts.find((p) => p.post.post_id === result?.smm?.post.post_id);
  if (post) posts = [{ ...post, post: { ...post.post, created_at: now() } }, ...posts.filter((p) => p.post.post_id !== post.post.post_id)];
  const made = recording.reports.find((r) => r.file.report_id === result?.finance?.report_file?.report_id);
  // Зертхана жазбалары 12 айлық есепке қатысты, сондықтан ол бірінші тұрады.
  if (made) reports = [...reports.filter((r) => r.file.report_id !== made.file.report_id), made];
  reports.sort((a, b) => Number(b.file.report_id === recording.seed.year) - Number(a.file.report_id === recording.seed.year));
  const touched = new Set(task.events.flatMap((e) => (e.data.issue ? [e.data.issue.key] : [])));
  for (const issue of [...task.board.issues].reverse()) if (touched.has(issue.key)) put({ ...issue, updated_at: now() });
}

/** Видеокартада жасалған нәтиже де галереяға түседі. */
function keep(result: TaskResult | undefined) {
  if (result?.smm) posts = [{ post: result.smm.post, content: result.smm.content, issue_key: result.issue_key ?? null }, ...posts];
}

/** EventSource орнына: жазылған оқиғаларды жеделдетіп қайта ойнатады немесе видеокартаның ағынын береді. */
export class DemoStream {
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  private listener: ((message: MessageEvent<string>) => void) | null = null;
  private closed = false;

  constructor(url: string) {
    void this.play(url);
  }
  addEventListener(_name: string, listener: EventListener) {
    this.listener = listener as (message: MessageEvent<string>) => void;
  }
  close() {
    this.closed = true;
  }
  private emit(event: ProgressEvent) {
    this.listener?.(new MessageEvent("progress", { data: JSON.stringify(event) }));
  }
  private fail(message: string) {
    this.emit({ status: "failed", progress: 100, error: { code: "demo", message } });
  }
  private async live(body: TaskCreateRequest | undefined) {
    if (body?.attachment || body?.domain === "Finance") return this.fail(LOCAL_ONLY.Finance);
    if (body?.domain === "Legal" || (body && !body.domain && isContract(body.text))) return this.fail(LOCAL_ONLY.Legal);
    if (!LIVE || !body) return this.fail(LIMIT);
    try {
      for await (const event of streamLive(body, nextKey - 1)) {
        if (event.issue) {
          put(event.issue);
          nextKey = Math.max(nextKey, Number(event.issue.key.split("-")[1]) + 1);
        }
        if (event.status === "completed") keep(event.result);
        if (this.closed) return;
        this.emit(event);
        if (event.status === "completed" || event.status === "failed") return;
      }
      this.fail("Байланыс үзілді. Тапсырманы қайта жіберіңіз.");
    } catch (error) {
      this.fail(error instanceof DemoLimit ? error.message : "Байланыс үзілді. Тапсырманы қайта жіберіңіз.");
    }
  }
  private async play(url: string) {
    await wait(250);
    if (this.closed) return;
    this.onopen?.();
    const job = waiting.get(url);
    waiting.delete(url);
    if (!job?.task) {
      await this.live(job?.body);
      return;
    }
    const { task } = job;
    for (const { data } of task.events) {
      if (data.status === "completed") finish(task);
      const issue = data.issue && { ...data.issue, updated_at: now() };
      if (issue && data.status !== "completed") put(issue);
      this.emit(issue ? { ...data, issue } : data);
      await wait(SLOW.has(data.status) ? 1700 : 550);
      if (this.closed) return;
    }
  }
}
