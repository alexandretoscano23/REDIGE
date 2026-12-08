import React, { useEffect, useMemo, useRef, useState } from "react";
import { fileHasAllowedExtension, resolveDroppedFile } from "./fileDrop.js";
import {
    BrandHeader,
    ChangeItem,
    ChangesTable,
    Footer,
    MessageBanner,
    MessageKind,
    MetricsGrid,
    REDIGEThemeProvider,
    PageKey,
    PendingItem,
    PendingList,
    RuleSummary,
    ScopeDetails,
    ThemeMode,
} from "./RedigeComponents";

export type RunStatusType = "DONE" | "ERROR" | "PENDING";

export interface ValidationPayload {
    ok: boolean;
    message: string;
    filename?: string;
    sizeBytes?: number;
}

export interface VerificationCheck {
    name: string;
    ok: boolean;
    detail: string;
}

export interface VerificationPayload {
    checks: VerificationCheck[];
}

export interface EnginePayload {
    changes: ChangeItem[];
    pending: PendingItem[];
    paragraphs: number;
}

export interface ReviewOutcomePayload {
    status: RunStatusType;
    message: string;
    outputName?: string;
    outputDownloadUrl?: string;
    convertedFromDoc?: boolean;
    validation?: ValidationPayload;
    verification?: VerificationPayload | null;
    engine?: EnginePayload | null;
    rulesCovered: RuleSummary[];
    rulesNotCovered: RuleSummary[];
    catalogVersion: string;
    catalogStatus: string;
    outputAvailable?: boolean;
}

export interface ConvertedOutputPayload {
    outputName: string;
    outputBase64: string;
    sizeBytes: number;
    message?: string;
    sourceFormat?: string;
    alreadyDocx?: boolean;
}

const REVIEW_EXTENSIONS = [".doc", ".docx"] as const;
const CONVERTER_EXTENSIONS = [".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".html", ".htm"] as const;
const CONVERTER_ACCEPT = CONVERTER_EXTENSIONS.join(",");

function isSupportedReviewFile(file: File): boolean {
    return fileHasAllowedExtension(file.name, REVIEW_EXTENSIONS);
}

function isSupportedConverterFile(file: File): boolean {
    return fileHasAllowedExtension(file.name, CONVERTER_EXTENSIONS);
}

interface FileDropZoneProps {
    inputId: string;
    accept: string;
    ariaLabel: string;
    title: string;
    activeTitle: string;
    helperText: string;
    onFile: (file: File) => void;
    onError: (message: string) => void;
    inputKey?: number;
}

/**
 * Área única de seleção/arraste. O input está associado ao label, então o
 * clique, teclado e drop usam o mesmo fluxo de seleção de arquivo.
 */
function FileDropZone({
    inputId,
    accept,
    ariaLabel,
    title,
    activeTitle,
    helperText,
    onFile,
    onError,
    inputKey,
}: FileDropZoneProps): React.ReactElement {
    const [isDragActive, setIsDragActive] = useState(false);

    const handleDrop = (event: React.DragEvent<HTMLLabelElement>): void => {
        event.preventDefault();
        event.stopPropagation();
        setIsDragActive(false);

        const resolution = resolveDroppedFile(event.dataTransfer.files);
        if (!resolution.ok) {
            onError(resolution.message);
            return;
        }
        onFile(resolution.file);
    };

    return (
        <label
            htmlFor={inputId}
            onDragEnter={(event) => {
                event.preventDefault();
                if (Array.from(event.dataTransfer.types).includes("Files")) {
                    setIsDragActive(true);
                }
            }}
            onDragOver={(event) => {
                event.preventDefault();
                event.dataTransfer.dropEffect = "copy";
                setIsDragActive(true);
            }}
            onDragLeave={(event) => {
                event.preventDefault();
                const nextTarget = event.relatedTarget;
                if (nextTarget instanceof Node && event.currentTarget.contains(nextTarget)) return;
                setIsDragActive(false);
            }}
            onDrop={handleDrop}
            className="mt-[18px] flex min-h-[220px] cursor-pointer flex-col items-center justify-center gap-2 rounded-[12px] px-4 py-6 text-center transition-colors focus-within:outline-2 focus-within:outline-offset-2"
            style={{
                backgroundColor: isDragActive
                    ? "var(--mf-primary-container)"
                    : "var(--mf-surface)",
                border: `1.5px dashed ${isDragActive ? "var(--mf-primary)" : "var(--mf-outline)"}`,
            }}
        >
            <span
                className="material-symbols-outlined mb-[3px] text-[34px]"
                style={{ color: "var(--mf-muted)" }}
                aria-hidden="true"
            >
                upload_file
            </span>
            <span className="text-[16px] font-bold" style={{ color: "var(--mf-text)" }}>
                {isDragActive ? activeTitle : title}
            </span>
            <span className="text-[14px]" style={{ color: "var(--mf-primary)" }}>
                {helperText}
            </span>
            <input
                key={inputKey}
                id={inputId}
                type="file"
                accept={accept}
                aria-label={ariaLabel}
                className="sr-only"
                onChange={(event) => {
                    const file = event.currentTarget.files?.item(0) ?? null;
                    event.currentTarget.value = "";
                    if (file) onFile(file);
                }}
            />
        </label>
    );
}

export interface REDIGEAppProps {
    appName?: string;
    maxUploadMb?: number;
    initialTheme?: ThemeMode;
    initialPage?: PageKey;
    formatSize?: (sizeBytes: number) => string;
    onValidateUpload?: (file: File | null) => Promise<ValidationPayload> | ValidationPayload;
    onStartReview?: (
        file: File,
        authorizedRuleIds: string[]
    ) => Promise<{ outcome: ReviewOutcomePayload; authorized: string[] }>;
    authorizedRuleIds?: string[];
    reviewOutcome?: ReviewOutcomePayload | null;
    onDownloadOutput?: (outcome: ReviewOutcomePayload) => void;
    onDownloadReport?: (outcome: ReviewOutcomePayload) => void;
    onConvertFile?: (file: File) => Promise<ConvertedOutputPayload>;
    onDownloadConverted?: (output: ConvertedOutputPayload) => void;
    onResetReview?: () => void;
}

function defaultFormatSize(sizeBytes: number): string {
    if (sizeBytes < 1000) return `${sizeBytes} B`;
    if (sizeBytes < 1_000_000) return `${(sizeBytes / 1000).toFixed(1)} KB`;
    return `${(sizeBytes / 1_000_000).toFixed(1)} MB`;
}

export function REDIGEApp({
    appName = "REDIGE",
    maxUploadMb = 50,
    initialTheme = "light",
    initialPage = "review",
    formatSize = defaultFormatSize,
    onValidateUpload,
    onStartReview,
    authorizedRuleIds = [],
    reviewOutcome = null,
    onDownloadOutput,
    onDownloadReport,
    onConvertFile,
    onDownloadConverted,
    onResetReview,
}: REDIGEAppProps): React.ReactElement {
    const [theme, setTheme] = useState<ThemeMode>(initialTheme);
    const [page, setPage] = useState<PageKey>(initialPage);
    const [selectedFile, setSelectedFile] = useState<File | null>(null);
    const [validation, setValidation] = useState<ValidationPayload | null>(null);
    const [isValidating, setIsValidating] = useState(false);
    const [isReviewing, setIsReviewing] = useState(false);
    const [outcome, setOutcome] = useState<ReviewOutcomePayload | null>(reviewOutcome);
    const [usedRules, setUsedRules] = useState<string[]>(authorizedRuleIds);
    const [diffFilter, setDiffFilter] = useState("");
    const [converterFile, setConverterFile] = useState<File | null>(null);
    const [converterResult, setConverterResult] = useState<ConvertedOutputPayload | null>(null);
    const [isConverting, setIsConverting] = useState(false);
    const [converterError, setConverterError] = useState<string | null>(null);
    const [operationError, setOperationError] = useState<string | null>(null);
    const [fileInputKey, setFileInputKey] = useState(0);
    const validationRequest = useRef(0);

    // Evita que um arquivo solto fora da zona abra o documento no navegador.
    // O evento continua propagando até o FileDropZone para concluir o drop.
    useEffect(() => {
        const isFileDrag = (event: DragEvent): boolean =>
            Boolean(event.dataTransfer && Array.from(event.dataTransfer.types).includes("Files"));

        const preventBrowserNavigation = (event: DragEvent): void => {
            if (isFileDrag(event)) event.preventDefault();
        };

        window.addEventListener("dragover", preventBrowserNavigation, true);
        window.addEventListener("drop", preventBrowserNavigation, true);
        return () => {
            window.removeEventListener("dragover", preventBrowserNavigation, true);
            window.removeEventListener("drop", preventBrowserNavigation, true);
        };
    }, []);

    const activeOutcome = outcome ?? reviewOutcome;
    const activeUsedRules = usedRules.length > 0 ? usedRules : authorizedRuleIds;

    const toggleTheme = () => {
        setTheme((prev) => (prev === "dark" ? "light" : "dark"));
    };

    const goReview = () => setPage("review");
    const goConverter = () => setPage("converter");

    const handleNewReview = () => {
        validationRequest.current += 1;
        setIsValidating(false);
        setPage("review");
        setSelectedFile(null);
        setValidation(null);
        setOutcome(null);
        setUsedRules([]);
        setDiffFilter("");
        setOperationError(null);
        setFileInputKey((k) => k + 1);
        onResetReview?.();
    };

    const validateSelectedFile = async (file: File | null): Promise<void> => {
        const requestId = validationRequest.current + 1;
        validationRequest.current = requestId;
        setSelectedFile(file);
        setValidation(null);
        setIsValidating(false);
        setOperationError(null);
        setOutcome(null);
        onResetReview?.();

        if (!file) {
            setIsValidating(false);
            return;
        }

        if (!isSupportedReviewFile(file)) {
            setOperationError(
                "A revisão aceita arquivos .DOC e .DOCX. Para PDF, ODT, RTF, TXT ou HTML, use o Conversor para DOCX."
            );
            return;
        }

        if (file.size > maxUploadMb * 1024 * 1024) {
            setOperationError(`O arquivo excede o limite de ${maxUploadMb} MB.`);
            return;
        }

        if (!onValidateUpload) return;

        setIsValidating(true);
        try {
            const result = await onValidateUpload(file);
            if (validationRequest.current === requestId) setValidation(result);
        } catch (error: unknown) {
            if (validationRequest.current === requestId) {
                setOperationError(
                    error instanceof Error
                        ? error.message
                        : "Não foi possível validar o arquivo. Confira se o back-end está ativo."
                );
            }
        } finally {
            if (validationRequest.current === requestId) setIsValidating(false);
        }
    };

    const handleConverterSelection = (file: File): void => {
        setConverterFile(null);
        setConverterResult(null);
        setConverterError(null);

        if (!isSupportedConverterFile(file)) {
            setConverterError("Formato não aceito. Use PDF, DOC, DOCX, ODT, RTF, TXT ou HTML.");
            return;
        }
        if (file.size > maxUploadMb * 1024 * 1024) {
            setConverterError(`O arquivo excede o limite de ${maxUploadMb} MB.`);
            return;
        }

        setConverterFile(file);
    };

    const handleReviewDropError = (message: string): void => {
        validationRequest.current += 1;
        setSelectedFile(null);
        setValidation(null);
        setIsValidating(false);
        setOperationError(message);
        onResetReview?.();
    };

    const handleConverterDropError = (message: string): void => {
        setConverterFile(null);
        setConverterResult(null);
        setConverterError(message);
    };

    const handleStartAnalysis = async (): Promise<void> => {
        if (!selectedFile || (onValidateUpload && validation?.ok !== true) || !onStartReview) return;
        setIsReviewing(true);
        setOperationError(null);
        try {
            const result = await onStartReview(selectedFile, authorizedRuleIds);
            setOutcome(result.outcome);
            setUsedRules([...result.authorized].sort());
            setPage("results");
        } catch (error: unknown) {
            setOperationError(
                error instanceof Error
                    ? error.message
                    : "Não foi possível concluir a análise. Confira se o back-end está ativo."
            );
        } finally {
            setIsReviewing(false);
        }
    };

    const handleConvertFile = async (): Promise<void> => {
        if (!converterFile || !onConvertFile) return;
        if (!isSupportedConverterFile(converterFile)) {
            setConverterError("Formato não aceito. Use PDF, DOC, DOCX, ODT, RTF, TXT ou HTML.");
            return;
        }
        setConverterError(null);
        setConverterResult(null);
        setIsConverting(true);
        try {
            const result = await onConvertFile(converterFile);
            setConverterResult(result);
        } catch (error: unknown) {
            setConverterError(
                error instanceof Error
                    ? error.message
                    : "Não foi possível converter o arquivo. Confira se o LibreOffice está instalado no servidor."
            );
        } finally {
            setIsConverting(false);
        }
    };

    const filteredChanges = useMemo(() => {
        const engine = activeOutcome?.engine;
        if (!engine) return [];
        const trimmed = diffFilter.trim().toLowerCase();
        if (!trimmed) return engine.changes;
        return engine.changes.filter((c) =>
            `${c.location ?? ""} ${c.before ?? ""} ${c.after ?? ""}`
                .toLowerCase()
                .includes(trimmed)
        );
    }, [activeOutcome, diffFilter]);

    const pageTitle = `${appName} | Revisão técnico-normativa`;
    const reviewBlocked =
        isReviewing ||
        isValidating ||
        !selectedFile ||
        !isSupportedReviewFile(selectedFile) ||
        (onValidateUpload ? validation?.ok !== true : false);

    const renderUploadFeedback = () => {
        if (operationError) {
            return <MessageBanner kind="error" body={operationError} />;
        }
        if (selectedFile) {
            if (isValidating) {
                return (
                    <MessageBanner
                        kind="neutral"
                        body={
                            <>
                                <span className="material-symbols-outlined" aria-hidden="true">
                                    progress_activity
                                </span>{" "}
                                Validando arquivo...
                            </>
                        }
                    />
                );
            }
            if (validation) {
                const label = validation.filename || selectedFile.name;
                const sizeLabel = formatSize(validation.sizeBytes ?? selectedFile.size);
                if (validation.ok) {
                    return (
                        <MessageBanner
                            kind="neutral"
                            body={
                                <>
                                    <b>{label}</b> · {sizeLabel}
                                    <br />
                                    {validation.message}
                                </>
                            }
                        />
                    );
                }
                return (
                    <MessageBanner
                        kind="error"
                        body={
                            <>
                                <b>Arquivo recusado.</b> {validation.message}
                            </>
                        }
                    />
                );
            }
        }

        return null;
    };

    const renderConverterFeedback = () => {
        if (converterError) {
            return <MessageBanner kind="error" body={converterError} />;
        }
        if (isConverting) {
            return (
                <MessageBanner
                    kind="neutral"
                    body={
                        <>
                            <span className="material-symbols-outlined" aria-hidden="true">progress_activity</span>{" "}
                            Convertendo para .DOCX. Isso pode levar alguns instantes...
                        </>
                    }
                />
            );
        }
        if (converterResult) {
            return (
                <>
                    <MessageBanner
                        kind="success"
                        body={
                            <>
                                <b>{converterResult.alreadyDocx ? "Arquivo DOCX validado." : "Arquivo convertido com sucesso."}</b><br />
                                <span className="mf-font-mono text-[12px]">{converterResult.outputName} · {formatSize(converterResult.sizeBytes)}</span>
                                <br />{converterResult.message ?? "Baixe o DOCX e envie-o na tela de revisão."}
                            </>
                        }
                    />
                    <button
                        type="button"
                        onClick={() => onDownloadConverted?.(converterResult)}
                        className="mt-3 cursor-pointer rounded-[8px] px-4 py-2 text-[14px] font-bold"
                        style={{ backgroundColor: "var(--mf-primary)", color: "var(--mf-on-primary)", border: "1px solid var(--mf-primary)" }}
                    >
                        Baixar DOCX convertido
                    </button>
                </>
            );
        }
        if (converterFile) {
            return (
                <MessageBanner
                    kind="neutral"
                    body={<><b>{converterFile.name}</b> · {formatSize(converterFile.size)}<br />Arquivo selecionado. Inicie a conversão quando estiver pronto.</>}
                />
            );
        }
        return null;
    };

    const renderResultsView = () => {
        if (!activeOutcome) {
            return (
                <div className="mx-auto w-[calc(100%-32px)] max-w-[1200px] pt-5 pb-11 sm:w-[calc(100%-48px)] sm:pt-7">
                    <MessageBanner
                        kind="neutral"
                        body="Nenhum resultado está disponível nesta sessão. Envie uma minuta para iniciar a revisão."
                    />
                    <button
                        type="button"
                        onClick={goReview}
                        className="cursor-pointer rounded-[8px] px-4 py-2 text-[14px] font-bold"
                        style={{
                            backgroundColor: "var(--mf-primary)",
                            color: "var(--mf-on-primary)",
                            border: "1px solid var(--mf-primary)",
                        }}
                    >
                        Voltar para envio de minuta
                    </button>
                </div>
            );
        }

        if (activeOutcome.status !== "DONE") {
            const failedChecks =
                activeOutcome.verification?.checks.filter((c) => !c.ok) ?? [];

            return (
                <div className="mx-auto w-[calc(100%-32px)] max-w-[1200px] pt-5 pb-11 sm:w-[calc(100%-48px)] sm:pt-7">
                    <MessageBanner
                        kind="error"
                        body={
                            <>
                                <b>Não foi possível concluir a revisão.</b>{" "}
                                {activeOutcome.message}
                                {failedChecks.map((check, i) => (
                                    <React.Fragment key={i}>
                                        <br />• {check.name}: {check.detail}
                                    </React.Fragment>
                                ))}
                            </>
                        }
                    />
                    <button
                        type="button"
                        onClick={goReview}
                        className="cursor-pointer rounded-[8px] px-4 py-2 text-[14px] font-bold"
                        style={{
                            backgroundColor: "var(--mf-primary)",
                            color: "var(--mf-on-primary)",
                            border: "1px solid var(--mf-primary)",
                        }}
                    >
                        Voltar para envio de minuta
                    </button>
                </div>
            );
        }

        const engine = activeOutcome.engine;
        const applied = engine ? engine.changes.length : 0;
        const pending = engine ? engine.pending.length : 0;
        const filename =
            activeOutcome.validation?.filename ||
            activeOutcome.outputName ||
            "Minuta enviada";
        const fileSize = activeOutcome.validation?.sizeBytes
            ? formatSize(activeOutcome.validation.sizeBytes)
            : "Tamanho não disponível";

        const displayApplied = applied;
        const displayPending = pending;
        const hasOutput = Boolean(activeOutcome.outputAvailable && onDownloadOutput);

        let summaryBannerKind: MessageKind | null = null;
        let summaryBannerBody: React.ReactNode = null;

        if (applied && activeOutcome.verification) {
            summaryBannerKind = "success";
            summaryBannerBody = (
                <>
                    <b>Verificação técnica do arquivo aprovada.</b> O arquivo de saída
                    passou pelas verificações técnicas executadas pelo sistema.
                </>
            );
        } else if (!applied) {
            if (activeOutcome.message === "Esta minuta está de acordo") {
                summaryBannerKind = "success";
                summaryBannerBody = (
                    <>
                        <b>Esta minuta está de acordo.</b> Nenhuma ocorrência foi
                        identificada nas regras efetivamente executadas nesta revisão. Isso
                        não certifica conformidade normativa integral.
                    </>
                );
            } else {
                summaryBannerKind = "neutral";
                summaryBannerBody = (
                    <>
                        <b>Nenhuma correção aplicada.</b> A ausência de alterações não
                        significa que a minuta esteja integralmente conforme.
                    </>
                );
            }
        }

        return (
            <div className="mx-auto w-[calc(100%-32px)] max-w-[1200px] pt-5 pb-11 sm:w-[calc(100%-48px)] sm:pt-7">
                <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-start">
                    <div className="flex-1">
                        <div
                            className="mb-2 flex items-center gap-2 text-[14px] font-bold"
                            style={{ color: "var(--mf-success)" }}
                        >
                            <span className="material-symbols-outlined" aria-hidden="true">
                                check_circle
                            </span>
                            Verificação técnica concluída
                        </div>
                        <h1
                            className="mf-font-head m-0 mb-2 text-[28px] font-bold leading-[1.25] tracking-[-0.25px] sm:text-[32px]"
                            style={{ color: "var(--mf-text)" }}
                        >
                            Resultado da revisão
                        </h1>
                        <div
                            className="mf-font-mono break-words text-[12px] leading-[1.55]"
                            style={{ color: "var(--mf-muted)" }}
                        >
                            {filename} · {fileSize}
                        </div>
                        <p
                            className="m-0 mt-1 text-[14px] leading-[1.55]"
                            style={{ color: "var(--mf-muted)" }}
                        >
                            Resultado restrito às regras implementadas e executadas nesta
                            revisão.
                        </p>
                    </div>

                    <div className="flex w-full flex-col gap-2 lg:w-auto lg:min-w-[360px]">
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1.3fr_1fr]">
                            <button
                                type="button"
                                disabled={!hasOutput}
                                onClick={() => onDownloadOutput?.(activeOutcome)}
                                className="flex min-h-[40px] cursor-pointer items-center justify-center gap-1.5 rounded-[8px] px-3 py-2 text-[13px] font-bold disabled:cursor-not-allowed disabled:opacity-60"
                                style={{
                                    backgroundColor: "var(--mf-primary)",
                                    color: "var(--mf-on-primary)",
                                    border: "1px solid var(--mf-primary)",
                                }}
                            >
                                <span className="material-symbols-outlined" aria-hidden="true">
                                    download
                                </span>
                                {applied
                                    ? "Baixar minuta revisada (.DOCX)"
                                    : "Baixar minuta convertida (.DOCX)"}
                            </button>

                            <button
                                type="button"
                                disabled={!onDownloadReport || activeOutcome.status !== "DONE"}
                                onClick={() => onDownloadReport?.(activeOutcome)}
                                className="min-h-[40px] cursor-pointer rounded-[8px] px-3 py-2 text-[13px] disabled:cursor-not-allowed disabled:opacity-60"
                                style={{
                                    backgroundColor: "var(--mf-surface-lowest)",
                                    color: "var(--mf-text)",
                                    border: "1px solid var(--mf-outline)",
                                }}
                            >
                                Baixar relatório (.CSV)
                            </button>
                        </div>

                        <button
                            type="button"
                            onClick={handleNewReview}
                            className="min-h-[40px] w-full cursor-pointer rounded-[8px] bg-transparent px-3 py-2 text-[14px] font-bold"
                            style={{ color: "var(--mf-primary)" }}
                        >
                            Iniciar nova revisão
                        </button>
                    </div>
                </div>

                {activeOutcome.convertedFromDoc && (
                    <MessageBanner
                        kind="warning"
                        body="O arquivo .DOC foi convertido para .DOCX antes da análise. Confira o resultado no Word, pois a conversão pode alterar detalhes de formatação."
                    />
                )}

                {summaryBannerKind && summaryBannerBody && (
                    <MessageBanner kind={summaryBannerKind} body={summaryBannerBody} />
                )}

                {engine && (
                    <>
                        <MetricsGrid
                            items={[
                                { value: String(displayApplied), label: "Alterações aplicadas" },
                                { value: String(displayPending), label: "Pontos pendentes" },
                                { value: String(engine.paragraphs), label: "Parágrafos analisados" },
                            ]}
                        />

                        {pending > 0 && (
                            <>
                                <MessageBanner
                                    kind="warning"
                                    body={`Existem ${pending} ponto(s) pendente(s) que dependem de conferência manual antes do encaminhamento final.`}
                                />
                                <PendingList pending={engine.pending} title="Pontos pendentes" />
                            </>
                        )}

                        {applied > 0 ? (
                            <>
                                <div className="mt-5 mb-[10px] flex flex-wrap items-center justify-between gap-4">
                                    <div
                                        className="flex flex-wrap items-center gap-[14px] text-[13px]"
                                        style={{ color: "var(--mf-muted)" }}
                                    >
                                        <span>
                                            <del
                                                className="rounded-[4px] px-[5px] py-[2px] line-through"
                                                style={{
                                                    backgroundColor: "var(--mf-diff-del-bg)",
                                                    color: "var(--mf-diff-del-text)",
                                                }}
                                            >
                                                Removido
                                            </del>
                                        </span>
                                        <span>
                                            <ins
                                                className="rounded-[4px] px-[5px] py-[2px] font-bold underline decoration-2"
                                                style={{
                                                    backgroundColor: "var(--mf-diff-ins-bg)",
                                                    color: "var(--mf-diff-ins-text)",
                                                }}
                                            >
                                                Alterado
                                            </ins>
                                        </span>
                                    </div>

                                    <input
                                        type="text"
                                        value={diffFilter}
                                        onChange={(e) => setDiffFilter(e.target.value)}
                                        placeholder="Filtrar por artigo ou trecho..."
                                        aria-label="Filtrar por artigo ou trecho"
                                        className="w-full rounded-[8px] px-3 py-2 text-[14px] sm:w-[280px]"
                                        style={{
                                            backgroundColor: "var(--mf-surface-lowest)",
                                            border: "1px solid var(--mf-outline-variant)",
                                            color: "var(--mf-text)",
                                        }}
                                    />
                                </div>

                                <ChangesTable changes={filteredChanges} />
                            </>
                        ) : (
                            <section
                                className="mt-5 rounded-[12px] p-6"
                                style={{
                                    border: "1px solid var(--mf-outline-variant)",
                                    backgroundColor: "var(--mf-surface-lowest)",
                                }}
                            >
                                <h2 className="mf-font-head m-0 mb-2 text-[22px]">
                                    Nenhuma alteração necessária nas regras verificadas
                                </h2>
                                <p
                                    className="m-0 max-w-[75ch]"
                                    style={{ color: "var(--mf-muted)" }}
                                >
                                    Não foram identificadas modificações automáticas para este
                                    documento. Resultado restrito às regras implementadas e
                                    executadas nesta revisão; recomenda-se a leitura integral da
                                    minuta antes da publicação.
                                </p>
                            </section>
                        )}

                        <p
                            className="mt-4 text-[14px] leading-[1.55]"
                            style={{ color: "var(--mf-muted)" }}
                        >
                            Categorias autorizadas nesta execução:{" "}
                            {activeUsedRules.length > 0
                                ? activeUsedRules.join(", ")
                                : "nenhuma"}
                            . O arquivo enviado não é gravado em disco (exceto uma pasta
                            temporária apagada imediatamente durante a conversão de .DOC) nem
                            enviado a serviços externos.
                        </p>

                        <ScopeDetails
                            covered={activeOutcome.rulesCovered}
                            notCovered={activeOutcome.rulesNotCovered}
                            catalogVersion={activeOutcome.catalogVersion}
                            catalogStatus={activeOutcome.catalogStatus}
                        />
                    </>
                )}
            </div>
        );
    };

    return (
        <REDIGEThemeProvider theme={theme}>
            <title>{pageTitle}</title>
            <div className="flex min-h-screen flex-col">
                <BrandHeader
                    page={page}
                    theme={theme}
                    onNavigate={(target) => {
                        if (target === "review") goReview();
                        else if (target === "converter") goConverter();
                        else setPage("results");
                    }}
                    onToggleTheme={toggleTheme}
                />

                <main className="flex-1">
                    {page === "review" && (
                        <div className="mx-auto w-[calc(100%-32px)] max-w-[1120px] pt-5 pb-11 sm:w-[calc(100%-48px)] sm:pt-7">
                            <div
                                className="mb-5 flex flex-col items-start justify-between gap-4 rounded-[12px] px-4 py-3.5 sm:flex-row sm:items-center sm:px-5 sm:py-4"
                                style={{
                                    border: "1px solid var(--mf-outline-variant)",
                                    backgroundColor: "var(--mf-surface-lowest)",
                                }}
                            >
                                <div className="flex items-center gap-4">
                                    <div
                                        className="flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-[8px] text-[24px]"
                                        style={{
                                            backgroundColor: "var(--mf-primary-container)",
                                            color: "var(--mf-on-primary-container)",
                                        }}
                                    >
                                        <span
                                            className="material-symbols-outlined"
                                            aria-hidden="true"
                                        >
                                            description
                                        </span>
                                    </div>
                                    <div>
                                        <div
                                            className="mb-[3px] text-[18px] font-bold"
                                            style={{ color: "var(--mf-text)" }}
                                        >
                                            Seu documento não está em .DOCX ou .DOC?
                                        </div>
                                        <div
                                            className="text-[16px] leading-[1.6]"
                                            style={{ color: "var(--mf-muted)" }}
                                        >
                                            Use o conversor integrado para preparar um arquivo .DOCX. O
                                            envio direto também aceita .DOC e .DOCX.
                                        </div>
                                    </div>
                                </div>

                                <button
                                    type="button"
                                    onClick={goConverter}
                                    className="w-full shrink-0 cursor-pointer whitespace-nowrap rounded-[8px] bg-[#0B3558] px-[14px] py-2 text-[14px] font-bold sm:w-auto"
                                    style={{
                                        border: "1px solid var(--mf-outline)",
                                        color: "#FFFFFF",
                                    }}
                                >
                                    Converter para DOCX
                                </button>
                            </div>

                            <div
                                className="rounded-[12px] p-4 sm:p-7"
                                style={{
                                    border: "1px solid var(--mf-outline-variant)",
                                    backgroundColor: "var(--mf-surface-lowest)",
                                }}
                            >
                                <div
                                    className="mf-font-head m-0 mb-[5px] text-[24px] font-bold leading-[1.3]"
                                    style={{ color: "var(--mf-text)" }}
                                >
                                    Envie sua minuta
                                </div>
                                <p
                                    className="m-0 text-[14px] leading-[1.55]"
                                    style={{ color: "var(--mf-muted)" }}
                                >
                                    Selecione o documento de resolução para verificar alterações
                                    técnico-normativas aplicáveis.
                                </p>

                                <FileDropZone
                                    inputId={`redige-review-file-${fileInputKey}`}
                                    inputKey={fileInputKey}
                                    accept=".doc,.docx"
                                    ariaLabel="Minuta em .DOC ou .DOCX"
                                    title="Arraste e solte sua minuta aqui"
                                    activeTitle="Solte a minuta para anexar"
                                    helperText="ou clique para selecionar (.DOC ou .DOCX)"
                                    onFile={(file) => void validateSelectedFile(file)}
                                    onError={handleReviewDropError}
                                />

                                {renderUploadFeedback()}

                                <div
                                    className="mt-5 flex flex-col justify-between gap-4 pt-4 sm:flex-row sm:items-center"
                                    style={{ borderTop: "1px solid var(--mf-outline-variant)" }}
                                >
                                    <div
                                        className="text-[12px]"
                                        style={{ color: "var(--mf-muted)" }}
                                    >
                                        A análise não armazena o documento após o término da sessão.
                                    </div>

                                    <button
                                        type="button"
                                        disabled={reviewBlocked}
                                        onClick={handleStartAnalysis}
                                        className="flex min-h-[42px] w-full cursor-pointer items-center justify-center gap-1.5 rounded-[8px] px-[18px] py-2 text-[14px] font-bold disabled:cursor-not-allowed sm:w-auto"
                                        style={{
                                            backgroundColor: reviewBlocked
                                                ? "var(--mf-surface-high)"
                                                : "var(--mf-primary)",
                                            color: reviewBlocked
                                                ? "var(--mf-muted)"
                                                : "var(--mf-on-primary)",
                                            border: `1px solid ${reviewBlocked
                                                ? "var(--mf-outline-variant)"
                                                : "var(--mf-primary)"}`,
                                        }}
                                    >
                                        <span
                                            className="material-symbols-outlined"
                                            aria-hidden="true"
                                        >
                                            play_arrow
                                        </span>
                                        {isReviewing ? "Revisando a minuta..." : "Iniciar análise"}
                                    </button>
                                </div>
                            </div>
                        </div>
                    )}

                    {page === "results" && renderResultsView()}

                    {page === "converter" && (
                        <div className="mx-auto w-[calc(100%-32px)] max-w-[1120px] pt-5 pb-11 sm:w-[calc(100%-48px)] sm:pt-7">
                            <div
                                className="rounded-[12px] p-4 sm:p-7"
                                style={{
                                    border: "1px solid var(--mf-outline-variant)",
                                    backgroundColor: "var(--mf-surface-lowest)",
                                }}
                            >
                                <h1
                                    className="mf-font-head m-0 mb-2 text-[28px] font-bold leading-[1.25] tracking-[-0.25px] sm:text-[32px]"
                                    style={{ color: "var(--mf-text)" }}
                                >
                                    Conversor para DOCX
                                </h1>
                                <p
                                    className="m-0 max-w-[68ch] text-[16px] leading-[1.55]"
                                    style={{ color: "var(--mf-muted)" }}
                                >
                                    Converta PDF, DOC, DOCX, ODT, RTF, TXT e HTML para DOCX. Arquivos PDF escaneados ou com layout complexo podem exigir ajustes após a conversão.
                                </p>

                                <FileDropZone
                                    inputId="redige-converter-file"
                                    accept={CONVERTER_ACCEPT}
                                    ariaLabel="Arquivo para conversão em DOCX"
                                    title="Selecione ou arraste um documento para conversão"
                                    activeTitle="Solte o documento para anexar"
                                    helperText="PDF, DOC, DOCX, ODT, RTF, TXT ou HTML"
                                    onFile={handleConverterSelection}
                                    onError={handleConverterDropError}
                                />

                                {renderConverterFeedback()}

                                <div className="mt-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                                    <button
                                        type="button"
                                        onClick={goReview}
                                        className="cursor-pointer rounded-[8px] bg-transparent px-3 py-2 text-left text-[14px] font-bold"
                                        style={{ color: "var(--mf-primary)" }}
                                    >
                                        ← Voltar para envio de minuta
                                    </button>

                                    <button
                                        type="button"
                                        disabled={!converterFile || isConverting || !onConvertFile}
                                        onClick={() => void handleConvertFile()}
                                        className="min-h-[42px] w-full cursor-pointer rounded-[8px] px-[18px] py-2 text-[14px] font-bold disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
                                        style={{
                                            backgroundColor: !converterFile || isConverting ? "var(--mf-surface-high)" : "var(--mf-primary)",
                                            color: !converterFile || isConverting ? "var(--mf-muted)" : "var(--mf-on-primary)",
                                            border: "1px solid var(--mf-outline-variant)",
                                        }}
                                    >
                                        {isConverting ? "Convertendo..." : "Converter para DOCX"}
                                    </button>
                                </div>
                            </div>
                        </div>
                    )}
                </main>

                <Footer page={page} maxUploadMb={maxUploadMb} />
            </div>
        </REDIGEThemeProvider>
    );
}
