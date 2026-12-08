import type { ReviewOutcomePayload, ValidationPayload } from "./RedigeApp";

const API_BASE = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export interface RuleMetaDto {
  id: string;
  nome: string;
  descricao: string;
  fonte: string;
  implementada: boolean;
}

interface ApiErrorDto {
  detail?: unknown;
  message?: unknown;
}

interface RulesResponseDto {
  rules: RuleMetaDto[];
}

interface ReviewResponseDto {
  status: "DONE" | "ERROR";
  message: string;
  outputName?: string | null;
  outputBase64?: string | null;
  convertedFromDoc?: boolean;
  validation?: ValidationPayload | null;
  verification?: ReviewOutcomePayload["verification"];
  engine?: ReviewOutcomePayload["engine"];
  rulesCovered?: ReviewOutcomePayload["rulesCovered"];
  rulesNotCovered?: ReviewOutcomePayload["rulesNotCovered"];
  catalogVersion?: string;
  catalogStatus?: string;
}

export interface ReviewApiResult {
  outcome: ReviewOutcomePayload;
  authorized: string[];
  outputBase64: string | null;
}

export interface ConvertedFilePayload {
  outputName: string;
  outputBase64: string;
  sizeBytes: number;
  sourceFormat?: string;
  alreadyDocx?: boolean;
  message?: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

async function readJson<T>(response: Response, fallbackMessage: string): Promise<T> {
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    if (!response.ok) {
      throw new Error(`${fallbackMessage} (HTTP ${response.status}).`);
    }
    throw new Error("O servidor retornou uma resposta inválida.");
  }

  if (!response.ok) {
    const details = isRecord(payload) ? (payload as ApiErrorDto).detail : undefined;
    const message = typeof details === "string"
      ? details
      : isRecord(details) && typeof details.msg === "string"
        ? details.msg
        : isRecord(payload) && typeof payload.message === "string"
          ? payload.message
          : `${fallbackMessage} (HTTP ${response.status}).`;
    throw new Error(message);
  }

  return payload as T;
}

function getNetworkError(error: unknown): Error {
  if (error instanceof TypeError) {
    return new Error("Não foi possível conectar à API. Confira se o back-end está ativo em http://localhost:8000.");
  }
  if (error instanceof Error && error.message) return error;
  return new Error("Ocorreu um erro inesperado ao se comunicar com a API.");
}

export async function fetchRulesApi(): Promise<RuleMetaDto[]> {
  try {
    const response = await fetch(`${API_BASE}/api/rules`);
    const data = await readJson<RulesResponseDto>(response, "Falha ao carregar as regras");
    return Array.isArray(data.rules) ? data.rules : [];
  } catch (error: unknown) {
    throw getNetworkError(error);
  }
}

export async function validateFileApi(file: File | null): Promise<ValidationPayload> {
  const formData = new FormData();
  if (file) formData.append("file", file, file.name);

  try {
    const response = await fetch(`${API_BASE}/api/validate`, { method: "POST", body: formData });
    return await readJson<ValidationPayload>(response, "Falha ao validar o arquivo");
  } catch (error: unknown) {
    throw getNetworkError(error);
  }
}

export async function startReviewApi(file: File, authorizedRuleIds: string[]): Promise<ReviewApiResult> {
  const formData = new FormData();
  formData.append("file", file, file.name);
  formData.append("authorized", authorizedRuleIds.join(","));

  try {
    const response = await fetch(`${API_BASE}/api/review`, { method: "POST", body: formData });
    const payload = await readJson<ReviewResponseDto>(response, "Não foi possível concluir a revisão");
    const rulesCovered = payload.rulesCovered ?? [];
    const effectiveAuthorized = authorizedRuleIds.length > 0
      ? authorizedRuleIds
      : rulesCovered.map((rule) => rule.id);
    const outputBase64 = payload.outputBase64 ?? null;

    return {
      authorized: effectiveAuthorized,
      outputBase64,
      outcome: {
        status: payload.status,
        message: payload.message,
        outputName: payload.outputName ?? undefined,
        convertedFromDoc: payload.convertedFromDoc ?? false,
        outputAvailable: Boolean(outputBase64),
        validation: payload.validation ?? undefined,
        verification: payload.verification ?? null,
        engine: payload.engine ?? null,
        rulesCovered,
        rulesNotCovered: payload.rulesNotCovered ?? [],
        catalogVersion: payload.catalogVersion ?? "",
        catalogStatus: payload.catalogStatus ?? "",
      },
    };
  } catch (error: unknown) {
    throw getNetworkError(error);
  }
}

export async function convertFileApi(file: File): Promise<ConvertedFilePayload> {
  const formData = new FormData();
  formData.append("file", file, file.name);

  try {
    const response = await fetch(`${API_BASE}/api/convert`, { method: "POST", body: formData });
    const payload = await readJson<unknown>(response, "Não foi possível converter o arquivo");

    if (
      !isRecord(payload) ||
      typeof payload.outputBase64 !== "string" ||
      payload.outputBase64.length === 0 ||
      typeof payload.outputName !== "string" ||
      !payload.outputName.toLowerCase().endsWith(".docx") ||
      typeof payload.sizeBytes !== "number" ||
      !Number.isFinite(payload.sizeBytes) ||
      payload.sizeBytes <= 0
    ) {
      throw new Error("A API não retornou um arquivo DOCX válido para download.");
    }

    return {
      outputName: payload.outputName,
      outputBase64: payload.outputBase64,
      sizeBytes: payload.sizeBytes,
      sourceFormat: typeof payload.sourceFormat === "string" ? payload.sourceFormat : undefined,
      alreadyDocx: typeof payload.alreadyDocx === "boolean" ? payload.alreadyDocx : undefined,
      message: typeof payload.message === "string" ? payload.message : undefined,
    };
  } catch (error: unknown) {
    throw getNetworkError(error);
  }
}

export function downloadBase64Docx(base64: string, filename = "minuta-revisada.docx"): void {
  let binary: string;
  try {
    binary = atob(base64);
  } catch {
    throw new Error("O arquivo recebido está em um formato inválido e não pode ser baixado.");
  }

  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  const blob = new Blob([bytes], {
    type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
