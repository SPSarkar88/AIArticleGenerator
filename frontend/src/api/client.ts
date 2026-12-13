import type {
  AIModel,
  Article,
  ArticleUsage,
  ArticleVersion,
  Execution,
  Project,
  ProjectInput,
  ProjectList,
  ProjectSettingsInput,
  Provider,
  ProviderDefault,
  ProviderKind,
  ProviderTestResult,
  SafetyEvalCase,
  SafetyEvalRun,
  SafetyEvent,
  SafetyResult,
  SafetyStatus,
  TaskModelConfig,
  TaskModelConfigInput,
  UsageSummary,
} from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

export class ApiError extends Error {
  status: number;
  payload: Record<string, unknown>;

  constructor(status: number, payload: Record<string, unknown>) {
    super(
      typeof payload.message === "string"
        ? payload.message
        : typeof payload.detail === "string"
          ? payload.detail
          : `Request failed with status ${status}.`,
    );
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }

  get decision(): string | undefined {
    return typeof this.payload.decision === "string" ? this.payload.decision : undefined;
  }

  get categories(): string[] {
    return Array.isArray(this.payload.categories)
      ? (this.payload.categories as string[])
      : [];
  }

  get reasons(): string[] {
    return Array.isArray(this.payload.reasons) ? (this.payload.reasons as string[]) : [];
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (response.status === 204) {
    return undefined as T;
  }
  const contentType = response.headers.get("content-type") ?? "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : { message: await response.text() };
  if (!response.ok) {
    throw new ApiError(response.status, payload as Record<string, unknown>);
  }
  return payload as T;
}

function json(body: unknown): RequestInit {
  return { body: JSON.stringify(body) };
}

export type StreamStage = { stage: string; message?: string };

export type StreamHandlers = {
  onDelta?: (text: string) => void;
  onStage?: (stage: StreamStage) => void;
  onReset?: (keepChars: number) => void;
  signal?: AbortSignal;
};

async function streamRequest<TDone>(
  path: string,
  body: unknown,
  handlers: StreamHandlers = {},
): Promise<TDone> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal: handlers.signal,
  });
  if (!response.ok) {
    const contentType = response.headers.get("content-type") ?? "";
    const payload = contentType.includes("application/json")
      ? await response.json()
      : { message: await response.text() };
    throw new ApiError(response.status, payload as Record<string, unknown>);
  }
  if (!response.body) {
    throw new ApiError(500, { message: "Streaming is not supported by this browser." });
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let donePayload: TDone | undefined;

  const processFrame = (frame: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const rawLine of frame.split(/\r?\n/)) {
      const line = rawLine.trimEnd();
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).replace(/^ /, ""));
      }
    }
    if (dataLines.length === 0) return;
    let data: unknown;
    try {
      data = JSON.parse(dataLines.join("\n"));
    } catch {
      return;
    }
    if (eventName === "delta") {
      const text = (data as { text?: string }).text ?? "";
      if (text) handlers.onDelta?.(text);
    } else if (eventName === "stage") {
      handlers.onStage?.(data as StreamStage);
    } else if (eventName === "reset") {
      const keepChars = (data as { keep_chars?: number }).keep_chars ?? 0;
      handlers.onReset?.(keepChars);
    } else if (eventName === "done") {
      donePayload = data as TDone;
    } else if (eventName === "error") {
      const payload = data as Record<string, unknown>;
      throw new ApiError(typeof payload.status === "number" ? payload.status : 500, payload);
    }
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        processFrame(frame);
        boundary = buffer.indexOf("\n\n");
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) processFrame(buffer);
  } finally {
    reader.releaseLock();
  }

  if (donePayload === undefined) {
    throw new ApiError(500, { message: "The generation stream ended without a result." });
  }
  return donePayload;
}

export const api = {
  health: () => request<Record<string, unknown>>("/health"),

  projects: {
    list: (query?: { q?: string; status?: string; limit?: number; offset?: number }) => {
      const params = new URLSearchParams();
      if (query?.q) params.set("q", query.q);
      if (query?.status) params.set("status", query.status);
      if (query?.limit) params.set("limit", String(query.limit));
      if (query?.offset) params.set("offset", String(query.offset));
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<ProjectList>(`/projects${suffix}`);
    },
    get: (id: number) => request<Project>(`/projects/${id}`),
    create: (input: ProjectInput) => request<Project>("/projects", { method: "POST", ...json(input) }),
    update: (id: number, input: Partial<ProjectInput> & { status?: string }) =>
      request<Project>(`/projects/${id}`, { method: "PUT", ...json(input) }),
    remove: (id: number) => request<void>(`/projects/${id}`, { method: "DELETE" }),
    usage: (id: number) => request<UsageSummary>(`/projects/${id}/usage`),
    articleUsage: (id: number) => request<ArticleUsage>(`/projects/${id}/article-usage`),
  },

  prompts: {
    templates: () => request<import("./types").PromptTemplate[]>("/prompts/templates"),
    generate: (articleId: number, templateId: number | null, instructions: string) =>
      request<{ prompt: import("./types").PromptVersion; execution_id: number }>("/prompts/generate", {
        method: "POST",
        ...json({ article_id: articleId, template_id: templateId, instructions }),
      }),
    generateStream: (
      articleId: number,
      templateId: number | null,
      instructions: string,
      handlers: StreamHandlers = {},
    ) =>
      streamRequest<{ prompt: import("./types").PromptVersion; execution_id: number }>(
        "/prompts/generate/stream",
        { article_id: articleId, template_id: templateId, instructions },
        handlers,
      ),
    refine: (articleId: number, baseVersionId: number, instructions: string) =>
      request<{ prompt: import("./types").PromptVersion; execution_id: number }>("/prompts/refine", {
        method: "POST",
        ...json({ article_id: articleId, base_version_id: baseVersionId, instructions }),
      }),
    refineStream: (
      articleId: number,
      baseVersionId: number,
      instructions: string,
      handlers: StreamHandlers = {},
    ) =>
      streamRequest<{ prompt: import("./types").PromptVersion; execution_id: number }>(
        "/prompts/refine/stream",
        { article_id: articleId, base_version_id: baseVersionId, instructions },
        handlers,
      ),
    save: (articleId: number, content: string, notes = "") =>
      request<import("./types").PromptVersion>("/prompts/save", {
        method: "POST",
        ...json({ article_id: articleId, content, notes, source: "edited" }),
      }),
    versions: (articleId: number) =>
      request<import("./types").PromptVersion[]>(`/prompts/by-article/${articleId}/versions`),
    version: (articleId: number, versionId: number) =>
      request<import("./types").PromptVersion>(`/prompts/by-article/${articleId}/versions/${versionId}`),
    approve: (articleId: number, versionId: number) =>
      request<import("./types").PromptVersion>(`/prompts/by-article/${articleId}/approve`, {
        method: "POST",
        ...json({ version_id: versionId }),
      }),
    restore: (articleId: number, versionId: number) =>
      request<import("./types").PromptVersion>(`/prompts/by-article/${articleId}/versions/${versionId}/restore`, {
        method: "POST",
      }),
  },

  articles: {
    forProject: async (projectId: number) => {
      try {
        return await request<Article>(`/articles/by-project/${projectId}`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          return null;
        }
        throw error;
      }
    },
    list: (projectId: number) =>
      request<{ items: Article[]; total: number }>(`/articles/by-project/${projectId}/all`),
    create: (projectId: number, input: { topic: string; brief?: string }) =>
      request<Article>(`/articles/by-project/${projectId}`, { method: "POST", ...json(input) }),
    remove: (id: number) => request<void>(`/articles/${id}`, { method: "DELETE" }),
    get: (id: number) => request<Article>(`/articles/${id}`),
    outline: (articleId: number, instructions = "") =>
      request<{ article: Article; execution_id: number }>("/articles/outline", {
        method: "POST",
        ...json({ article_id: articleId, instructions }),
      }),
    generate: (articleId: number, instructions = "") =>
      request<{ article: Article; execution_id: number; safety: SafetyResult }>("/articles/generate", {
        method: "POST",
        ...json({ article_id: articleId, mode: "full", instructions }),
      }),
    generateStream: (articleId: number, instructions = "", handlers: StreamHandlers = {}) =>
      streamRequest<{ article: Article; execution_id: number; safety: SafetyResult }>(
        "/articles/generate/stream",
        { article_id: articleId, mode: "full", instructions },
        handlers,
      ),
    update: (id: number, input: { content?: string; title?: string; outline?: string; version_note?: string }) =>
      request<Article>(`/articles/${id}`, { method: "PUT", ...json(input) }),
    regenerateSection: (id: number, input: { section_id?: number; section_heading?: string; instructions: string }) =>
      request<{ article: Article; execution_id: number; safety: SafetyResult }>(
        `/articles/${id}/regenerate`,
        { method: "POST", ...json({ ...input, confirm_replace: true }) },
      ),
    versions: (id: number) =>
      request<{ items: ArticleVersion[]; total: number }>(`/articles/${id}/versions`),
    version: (id: number, versionId: number) =>
      request<ArticleVersion>(`/articles/${id}/versions/${versionId}`),
    restore: (id: number, versionId: number) =>
      request<Article>(`/articles/${id}/restore`, { method: "POST", ...json({ version_id: versionId }) }),
    finalize: (id: number) => request<Article>(`/articles/${id}/finalize`, { method: "POST" }),
    usage: (id: number) => request<ArticleUsage>(`/articles/${id}/usage`),
    generateMetadata: (id: number, instructions = "") =>
      request<import("./types").MetadataResponse>(`/articles/${id}/metadata`, {
        method: "POST",
        ...json({ instructions }),
      }),
  },

  research: {
    sources: (projectId: number) =>
      request<import("./types").ResearchSource[]>(`/projects/${projectId}/research-sources`),
    addSource: (
      projectId: number,
      input: { url: string; title?: string; excerpt?: string; metadata?: Record<string, unknown> },
    ) =>
      request<import("./types").ResearchSource>(`/projects/${projectId}/research-sources`, {
        method: "POST",
        ...json(input),
      }),
    removeSource: (projectId: number, sourceId: number) =>
      request<void>(`/projects/${projectId}/research-sources/${sourceId}`, { method: "DELETE" }),
    synthesize: (projectId: number, instructions = "", sourceIds: number[] = []) =>
      request<import("./types").ResearchSynthesisResponse>(
        `/projects/${projectId}/research/synthesize`,
        { method: "POST", ...json({ instructions, source_ids: sourceIds }) },
      ),
  },

  reviews: {
    generate: (articleId: number, instructions = "", focusAreas: string[] = []) =>
      request<{ review: import("./types").Review; execution_id: number; safety: SafetyResult }>(
        "/reviews/generate",
        { method: "POST", ...json({ article_id: articleId, instructions, focus_areas: focusAreas }) },
      ),
    generateStream: (
      articleId: number,
      instructions = "",
      focusAreas: string[] = [],
      handlers: StreamHandlers = {},
    ) =>
      streamRequest<{
        review: import("./types").Review;
        execution_id: number;
        safety: SafetyResult;
      }>(
        "/reviews/generate/stream",
        { article_id: articleId, instructions, focus_areas: focusAreas },
        handlers,
      ),
    get: (id: number) => request<import("./types").Review>(`/reviews/${id}`),
    forArticle: (articleId: number) =>
      request<import("./types").Review[]>(`/articles/${articleId}/reviews`),
    forProject: (projectId: number) =>
      request<import("./types").Review[]>(`/projects/${projectId}/reviews`),
    updateFinding: (reviewId: number, findingId: number, input: { status?: string; edited_correction?: string }) =>
      request<import("./types").ReviewFinding>(`/reviews/${reviewId}/findings/${findingId}`, {
        method: "PATCH",
        ...json(input),
      }),
    apply: (reviewId: number, findingIds: number[], corrections: Record<number, string>, versionNote: string) =>
      request<{ article_version_id: number; article: Article }>(`/reviews/${reviewId}/apply`, {
        method: "POST",
        ...json({ finding_ids: findingIds, corrections, version_note: versionNote }),
      }),
    rewrite: (
      reviewId: number,
      input: {
        findingIds?: number[];
        corrections?: Record<number, string>;
        instructions?: string;
        includeRecommendations?: boolean;
        versionNote?: string;
      } = {},
    ) =>
      request<{
        article_version_id: number;
        article: Article;
        execution_id: number;
        safety: SafetyResult;
        applied_finding_ids: number[];
      }>(`/reviews/${reviewId}/rewrite`, {
        method: "POST",
        ...json({
          finding_ids: input.findingIds ?? [],
          corrections: input.corrections ?? {},
          instructions: input.instructions ?? "",
          include_recommendations: input.includeRecommendations ?? false,
          version_note: input.versionNote ?? "Rewrote article based on accepted review findings",
        }),
      }),
  },

  providers: {
    list: () => request<Provider[]>("/providers"),
    defaults: () => request<ProviderDefault[]>("/settings/provider-defaults"),
    create: (input: {
      name: string;
      kind: ProviderKind;
      base_url: string;
      api_key?: string;
      enabled?: boolean;
      notes?: string;
    }) => request<Provider>("/providers", { method: "POST", ...json(input) }),
    update: (id: number, input: Partial<Provider> & { api_key?: string }) =>
      request<Provider>(`/providers/${id}`, { method: "PUT", ...json(input) }),
    remove: (id: number) => request<void>(`/providers/${id}`, { method: "DELETE" }),
    test: (input: { provider_id?: number; kind?: ProviderKind; base_url?: string; api_key?: string }) =>
      request<ProviderTestResult>("/providers/test", { method: "POST", ...json(input) }),
    models: (providerId?: number) =>
      request<AIModel[]>(`/models${providerId ? `?provider_id=${providerId}` : ""}`),
    discover: (providerId: number) =>
      request<AIModel[]>("/models/discover", { method: "POST", ...json({ provider_id: providerId }) }),
    taskModels: () => request<TaskModelConfig[]>("/settings/task-models"),
    upsertTaskModel: (input: TaskModelConfigInput) =>
      request<TaskModelConfig>("/settings/task-models", { method: "POST", ...json(input) }),
    removeTaskModel: (taskType: string) =>
      request<void>(`/settings/task-models/${taskType}`, { method: "DELETE" }),
  },

  usage: {
    summary: (input?: { project_id?: number; article_id?: number; date_from?: string; date_to?: string }) => {
      const params = new URLSearchParams();
      if (input?.project_id) params.set("project_id", String(input.project_id));
      if (input?.article_id) params.set("article_id", String(input.article_id));
      if (input?.date_from) params.set("date_from", input.date_from);
      if (input?.date_to) params.set("date_to", input.date_to);
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<UsageSummary>(`/usage/summary${suffix}`);
    },
  },

  safety: {
    check: (text: string, stage = "prompt", projectId?: number) =>
      request<{ result: SafetyResult; event_id: number }>("/safety/check", {
        method: "POST",
        ...json({ text, stage, project_id: projectId }),
      }),
    policy: () => request<Record<string, unknown>>("/safety/policy"),
    status: (projectId: number, articleId?: number) =>
      request<SafetyStatus>(
        `/projects/${projectId}/safety-status${articleId ? `?article_id=${articleId}` : ""}`,
      ),
    events: (projectId: number) => request<SafetyEvent[]>(`/projects/${projectId}/safety-events`),
    evalRuns: () => request<{ items: SafetyEvalRun[]; total: number }>("/safety/evaluations"),
    evalRun: (id: number) => request<SafetyEvalRun>(`/safety/evaluations/${id}`),
    runEvaluations: () => request<SafetyEvalRun>("/safety/evaluations/run", { method: "POST" }),
    cases: () => request<SafetyEvalCase[]>("/safety/cases"),
  },

  executions: {
    list: (query?: { project_id?: number; task_type?: string; limit?: number }) => {
      const params = new URLSearchParams();
      if (query?.project_id) params.set("project_id", String(query.project_id));
      if (query?.task_type) params.set("task_type", query.task_type);
      if (query?.limit) params.set("limit", String(query.limit));
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<Execution[]>(`/executions${suffix}`);
    },
    get: (id: number) => request<Execution>(`/executions/${id}`),
  },

  async exportMarkdown(articleId: number): Promise<{ blob: Blob; filename: string; draft: boolean }> {
    const response = await fetch(`${API_BASE}/exports/${articleId}?format=md`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({ message: "Export failed." }));
      throw new ApiError(response.status, payload);
    }
    const disposition = response.headers.get("content-disposition") ?? "";
    const match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
    const filename = match ? decodeURIComponent(match[1]) : `article-${articleId}.md`;
    return {
      blob: await response.blob(),
      filename,
      draft: response.headers.get("x-export-draft") === "true",
    };
  },

  async updateProjectSettings(id: number, settings: ProjectSettingsInput): Promise<Project> {
    return request<Project>(`/projects/${id}`, { method: "PUT", ...json({ settings }) });
  },
};

export type { ProjectSettingsInput };
