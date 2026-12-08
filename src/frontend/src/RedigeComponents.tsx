import React, { useMemo } from "react";

export type ThemeMode = "light" | "dark";
export type PageKey = "review" | "results" | "converter";
export type MessageKind = "success" | "warning" | "error" | "neutral";

export interface ThemePalette {
    primary: string;
    onPrimary: string;
    primaryContainer: string;
    onPrimaryContainer: string;
    secondary: string;
    onSecondary: string;
    secondaryContainer: string;
    onSecondaryContainer: string;
    error: string;
    onError: string;
    errorContainer: string;
    onErrorContainer: string;
    success: string;
    onSuccess: string;
    successContainer: string;
    onSuccessContainer: string;
    warning: string;
    onWarning: string;
    warningContainer: string;
    onWarningContainer: string;
    background: string;
    surface: string;
    surfaceLowest: string;
    surfaceLow: string;
    surfaceContainer: string;
    surfaceHigh: string;
    text: string;
    muted: string;
    outline: string;
    outlineVariant: string;
    diffDelBg: string;
    diffDelText: string;
    diffInsBg: string;
    diffInsText: string;
}

export const THEMES: Record<ThemeMode, ThemePalette> = {
    light: {
        primary: "#022448",
        onPrimary: "#FFFFFF",
        primaryContainer: "#EBF1FF",
        onPrimaryContainer: "#022448",
        secondary: "#555F70",
        onSecondary: "#FFFFFF",
        secondaryContainer: "#D6E0F4",
        onSecondaryContainer: "#273140",
        error: "#BA1A1A",
        onError: "#FFFFFF",
        errorContainer: "#FFEDEA",
        onErrorContainer: "#93000A",
        success: "#146C2E",
        onSuccess: "#FFFFFF",
        successContainer: "#E6F4EA",
        onSuccessContainer: "#0D4A1F",
        warning: "#8A5300",
        onWarning: "#FFFFFF",
        warningContainer: "#FFF4E0",
        onWarningContainer: "#5C3700",
        background: "#FAF9FC",
        surface: "#FAF9FC",
        surfaceLowest: "#FFFFFF",
        surfaceLow: "#F4F3F7",
        surfaceContainer: "#EEEDF1",
        surfaceHigh: "#E9E7EB",
        text: "#1A1C1E",
        muted: "#43474E",
        outline: "#74777F",
        outlineVariant: "#C4C6CF",
        diffDelBg: "#FFEDEA",
        diffDelText: "#93000A",
        diffInsBg: "#EBF1FF",
        diffInsText: "#022448",
    },
    dark: {
        primary: "#ADC8F5",
        onPrimary: "#133155",
        primaryContainer: "#1E3A5F",
        onPrimaryContainer: "#D5E3FF",
        secondary: "#BDC7DA",
        onSecondary: "#273140",
        secondaryContainer: "#40495A",
        onSecondaryContainer: "#D9E3F7",
        error: "#FFB4AB",
        onError: "#690005",
        errorContainer: "#5C1414",
        onErrorContainer: "#FFDAD6",
        success: "#8BD5A1",
        onSuccess: "#0D3318",
        successContainer: "#173822",
        onSuccessContainer: "#B4F0C2",
        warning: "#F4C16B",
        onWarning: "#422900",
        warningContainer: "#3A2B13",
        onWarningContainer: "#FFE0A8",
        background: "#121316",
        surface: "#121316",
        surfaceLowest: "#0D0E11",
        surfaceLow: "#1A1C1E",
        surfaceContainer: "#1E2022",
        surfaceHigh: "#292A2D",
        text: "#E3E2E6",
        muted: "#C4C6CF",
        outline: "#8E9199",
        outlineVariant: "#43474E",
        diffDelBg: "#3B1818",
        diffDelText: "#FFB4AB",
        diffInsBg: "#1A2B45",
        diffInsText: "#D5E3FF",
    },
};

export interface MetricItem {
    value: string | number;
    label: string;
}

export interface ChangeItem {
    rule?: string | null;
    location?: string | null;
    detail?: string | null;
    before?: string | null;
    after?: string | null;
}

export interface PendingItem {
    rule?: string | null;
    location: string;
    reason: string;
    snippet: string;
}

export interface RuleSummary {
    id: string;
    nome: string;
}

function getThemeVars(theme: ThemeMode): React.CSSProperties {
    const t = THEMES[theme] ?? THEMES.light;
    return {
        "--mf-primary": t.primary,
        "--mf-on-primary": t.onPrimary,
        "--mf-primary-container": t.primaryContainer,
        "--mf-on-primary-container": t.onPrimaryContainer,
        "--mf-secondary": t.secondary,
        "--mf-on-secondary": t.onSecondary,
        "--mf-secondary-container": t.secondaryContainer,
        "--mf-on-secondary-container": t.onSecondaryContainer,
        "--mf-error": t.error,
        "--mf-on-error": t.onError,
        "--mf-error-container": t.errorContainer,
        "--mf-on-error-container": t.onErrorContainer,
        "--mf-success": t.success,
        "--mf-on-success": t.onSuccess,
        "--mf-success-container": t.successContainer,
        "--mf-on-success-container": t.onSuccessContainer,
        "--mf-warning": t.warning,
        "--mf-on-warning": t.onWarning,
        "--mf-warning-container": t.warningContainer,
        "--mf-on-warning-container": t.onWarningContainer,
        "--mf-background": t.background,
        "--mf-surface": t.surface,
        "--mf-surface-lowest": t.surfaceLowest,
        "--mf-surface-low": t.surfaceLow,
        "--mf-surface-container": t.surfaceContainer,
        "--mf-surface-high": t.surfaceHigh,
        "--mf-text": t.text,
        "--mf-muted": t.muted,
        "--mf-outline": t.outline,
        "--mf-outline-variant": t.outlineVariant,
        "--mf-diff-del-bg": t.diffDelBg,
        "--mf-diff-del-text": t.diffDelText,
        "--mf-diff-ins-bg": t.diffInsBg,
        "--mf-diff-ins-text": t.diffInsText,
    } as React.CSSProperties;
}

export function tokenizeText(text: string): string[] {
    if (!text) return [];
    const regex = /\s+|[\p{L}\p{N}_]+|[^\p{L}\p{N}_\s]/gu;
    return text.match(regex) ?? [];
}

interface DiffOp {
    tag: "equal" | "delete" | "insert" | "replace";
    i1: number;
    i2: number;
    j1: number;
    j2: number;
}

function computeTokenDiffOps(oldTokens: string[], newTokens: string[]): DiffOp[] {
    const m = oldTokens.length;
    const n = newTokens.length;
    if (m === 0 && n === 0) return [];
    if (m === 0) return [{ tag: "insert", i1: 0, i2: 0, j1: 0, j2: n }];
    if (n === 0) return [{ tag: "delete", i1: 0, i2: m, j1: 0, j2: 0 }];

    const dp: number[][] = Array.from({ length: m + 1 }, () =>
        Array<number>(n + 1).fill(0)
    );
    for (let i = m - 1; i >= 0; i--) {
        for (let j = n - 1; j >= 0; j--) {
            if (oldTokens[i] === newTokens[j]) {
                dp[i][j] = 1 + dp[i + 1][j + 1];
            } else {
                dp[i][j] = Math.max(dp[i + 1][j], dp[i][j + 1]);
            }
        }
    }

    const rawMatches: Array<[number, number, number]> = [];
    let i = 0;
    let j = 0;
    while (i < m && j < n) {
        if (oldTokens[i] === newTokens[j]) {
            let len = 0;
            while (
                i + len < m &&
                j + len < n &&
                oldTokens[i + len] === newTokens[j + len]
            ) {
                len++;
            }
            rawMatches.push([i, j, len]);
            i += len;
            j += len;
        } else if (dp[i + 1][j] >= dp[i][j + 1]) {
            i++;
        } else {
            j++;
        }
    }
    rawMatches.push([m, n, 0]);

    const ops: DiffOp[] = [];
    let i1 = 0;
    let j1 = 0;
    for (const [ai, bj, size] of rawMatches) {
        const i2 = ai;
        const j2 = bj;
        let tag: DiffOp["tag"] | null = null;
        if (i1 < i2 && j1 < j2) {
            tag = "replace";
        } else if (i1 < i2) {
            tag = "delete";
        } else if (j1 < j2) {
            tag = "insert";
        }
        if (tag) {
            ops.push({ tag, i1, i2, j1, j2 });
        }
        i1 = i2 + size;
        j1 = j2 + size;
        if (size > 0) {
            ops.push({ tag: "equal", i1: ai, i2: i1, j1: bj, j2: j1 });
        }
    }

    return ops;
}

export function DiffSide({
    before,
    after,
    side,
}: {
    before: string;
    after: string;
    side: "before" | "after";
}): React.ReactElement {
    const content = useMemo(() => {
        const oldTokens = tokenizeText(before);
        const newTokens = tokenizeText(after);
        const ops = computeTokenDiffOps(oldTokens, newTokens);
        const nodes: React.ReactNode[] = [];

        ops.forEach((op, idx) => {
            if (side === "before") {
                if (op.tag === "equal") {
                    nodes.push(
                        <React.Fragment key={idx}>
                            {oldTokens.slice(op.i1, op.i2).join("")}
                        </React.Fragment>
                    );
                } else if (op.tag === "delete" || op.tag === "replace") {
                    const changed = oldTokens.slice(op.i1, op.i2).join("");
                    nodes.push(
                        <del
                            key={idx}
                            className="rounded-[4px] px-[2px] py-[1px] no-underline [text-decoration-line:line-through] [text-decoration-thickness:1px]"
                            style={{
                                backgroundColor: "var(--mf-diff-del-bg)",
                                color: "var(--mf-diff-del-text)",
                            }}
                        >
                            {changed}
                        </del>
                    );
                }
            } else {
                if (op.tag === "equal") {
                    nodes.push(
                        <React.Fragment key={idx}>
                            {newTokens.slice(op.j1, op.j2).join("")}
                        </React.Fragment>
                    );
                } else if (op.tag === "insert" || op.tag === "replace") {
                    const changed = newTokens.slice(op.j1, op.j2).join("");
                    nodes.push(
                        <ins
                            key={idx}
                            className="rounded-[4px] px-[2px] py-[1px] font-bold no-underline [text-decoration-line:underline] [text-decoration-thickness:2px]"
                            style={{
                                backgroundColor: "var(--mf-diff-ins-bg)",
                                color: "var(--mf-diff-ins-text)",
                            }}
                        >
                            {changed}
                        </ins>
                    );
                }
            }
        });

        return nodes;
    }, [before, after, side]);

    if (content.length === 0) {
        return <span aria-label="sem conteúdo">—</span>;
    }

    return <>{content}</>;
}

export function REDIGEThemeProvider({
    theme = "light",
    children,
}: {
    theme?: ThemeMode;
    children: React.ReactNode;
}): React.ReactElement {
    return (
        <div
            className="min-h-screen w-full"
            style={{
                ...getThemeVars(theme),
                backgroundColor: "var(--mf-background)",
                color: "var(--mf-text)",
                fontFamily: "'PT Sans', Arial, sans-serif",
            }}
        >
            <style>{`
        @import url('https://fonts.googleapis.com/css2?family=PT+Mono&family=PT+Sans:wght@400;700&family=PT+Serif:wght@700&display=swap');
        @import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Outlined:wght,FILL@100..700,0..1&display=block');
        .mf-font-head { font-family: 'PT Serif', Georgia, serif; }
        .mf-font-ui { font-family: 'PT Sans', Arial, sans-serif; }
        .mf-font-mono { font-family: 'PT Mono', monospace; }
        .material-symbols-outlined {
          font-family: 'Material Symbols Outlined';
          font-weight: normal;
          font-style: normal;
          font-size: 1.2em;
          line-height: 1;
          display: inline-block;
          white-space: nowrap;
          direction: ltr;
          -webkit-font-feature-settings: 'liga';
          -webkit-font-smoothing: antialiased;
          vertical-align: middle;
        }
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after {
            animation-duration: .01ms !important;
            transition-duration: .01ms !important;
            scroll-behavior: auto !important;
          }
        }
      `}</style>
            {children}
        </div>
    );
}

export function BrandHeader({
    page = "review",
    theme = "light",
    onNavigate,
    onToggleTheme,
}: {
    page?: PageKey;
    theme?: ThemeMode;
    onNavigate?: (page: PageKey) => void;
    onToggleTheme?: () => void;
}): React.ReactElement {
    const reviewActive = page === "review" || page === "results";
    const converterActive = page === "converter";

    return (
        <header
            className="w-full box-border px-4 py-4 sm:px-[clamp(16px,3vw,40px)]"
            style={{
                backgroundColor: "var(--mf-surface-lowest)",
                borderBottom: "1px solid var(--mf-outline-variant)",
            }}
        >
            <div className="flex items-center justify-between gap-3">
                <div className="flex flex-col gap-[4px] leading-[1.2]">
                    <strong
                        className="mf-font-head text-[20px] sm:text-[22px] font-bold tracking-[-0.25px]"
                        style={{ color: "var(--mf-text)" }}
                    >
                        REDIGE
                    </strong>
                    <span className="hidden sm:inline text-[13px]" style={{ color: "var(--mf-muted)" }}>
                        Revisão técnico-normativa de minutas
                    </span>
                </div>

                <nav className="flex items-center gap-4 sm:gap-6" aria-label="Navegação principal">
                    <button
                        type="button"
                        onClick={() => onNavigate?.("review")}
                        className="cursor-pointer border-0 border-b-2 bg-transparent px-[2px] pt-[11px] pb-[9px] text-[12px] sm:text-[14px] min-h-[38px] transition-colors"
                        style={{
                            borderBottomColor: reviewActive ? "var(--mf-primary)" : "transparent",
                            color: reviewActive ? "var(--mf-primary)" : "var(--mf-muted)",
                        }}
                    >
                        Revisão de minuta
                    </button>

                    <button
                        type="button"
                        onClick={() => onNavigate?.("converter")}
                        className="cursor-pointer border-0 border-b-2 bg-transparent px-[2px] pt-[11px] pb-[9px] text-[12px] sm:text-[14px] min-h-[38px] transition-colors"
                        style={{
                            borderBottomColor: converterActive ? "var(--mf-primary)" : "transparent",
                            color: converterActive ? "var(--mf-primary)" : "var(--mf-muted)",
                        }}
                    >
                        Conversor .DOC
                    </button>

                    <button
                        type="button"
                        onClick={() => onToggleTheme?.()}
                        aria-label={theme === "dark" ? "Ativar tema claro" : "Ativar tema escuro"}
                        className="flex h-[38px] w-[40px] cursor-pointer items-center justify-center rounded-[8px] bg-transparent transition-colors"
                        style={{
                            color: "var(--mf-muted)",
                            border: "1px solid var(--mf-outline-variant)",
                        }}
                    >
                        <span className="material-symbols-outlined" aria-hidden="true">
                            {theme === "dark" ? "light_mode" : "dark_mode"}
                        </span>
                    </button>
                </nav>
            </div>
        </header>
    );
}

export function Footer({
    page = "review",
    maxUploadMb,
}: {
    page?: PageKey;
    maxUploadMb: number | string;
}): React.ReactElement {
    const detailsMap: Record<PageKey, string> = {
        review: `.DOC / .DOCX · máx. ${maxUploadMb} MB`,
        results: "Relatório comparativo · 3 colunas",
        converter: `Conversor .DOC → .DOCX · máx. ${maxUploadMb} MB`,
    };
    const details = detailsMap[page] ?? "Sistema de apoio à revisão técnico-normativa";

    return (
        <footer
            className="flex flex-col items-start justify-between gap-2 px-4 py-4 text-[13px] sm:flex-row sm:items-center sm:gap-[8px_20px] sm:px-[clamp(16px,3vw,40px)]"
            style={{
                borderTop: "1px solid var(--mf-outline-variant)",
                backgroundColor: "var(--mf-surface-lowest)",
                color: "var(--mf-muted)",
            }}
        >
            <span>REDIGE · Sistema de apoio à revisão técnico-normativa (UFPB)</span>
            <span className="mf-font-mono text-[12px]">{details}</span>
        </footer>
    );
}

export function MessageBanner({
    kind,
    body,
}: {
    kind: MessageKind;
    body: React.ReactNode;
}): React.ReactElement {
    const iconMap: Record<MessageKind, string> = {
        success: "check_circle",
        warning: "warning",
        error: "error",
        neutral: "info",
    };
    const icon = iconMap[kind] ?? "info";

    const styleMap: Record<MessageKind, React.CSSProperties> = {
        success: {
            borderColor: "var(--mf-success)",
            backgroundColor: "var(--mf-success-container)",
            color: "var(--mf-on-success-container)",
        },
        warning: {
            borderColor: "var(--mf-warning)",
            backgroundColor: "var(--mf-warning-container)",
            color: "var(--mf-on-warning-container)",
        },
        error: {
            borderColor: "var(--mf-error)",
            backgroundColor: "var(--mf-error-container)",
            color: "var(--mf-on-error-container)",
        },
        neutral: {
            borderColor: "var(--mf-outline-variant)",
            backgroundColor: "var(--mf-surface-low)",
            color: "var(--mf-muted)",
        },
    };

    return (
        <div
            className="my-3 flex items-start gap-[10px] rounded-[8px] px-[14px] py-[12px] text-[14px] leading-[1.55]"
            style={{
                border: "1px solid var(--mf-outline-variant)",
                backgroundColor: "var(--mf-surface-low)",
                color: "var(--mf-text)",
                ...styleMap[kind],
            }}
        >
            <span
                className="material-symbols-outlined mt-[1px] shrink-0"
                aria-hidden="true"
            >
                {icon}
            </span>
            <div>{body}</div>
        </div>
    );
}

export function MetricsGrid({ items }: { items: MetricItem[] }): React.ReactElement {
    return (
        <div
            aria-label="Resumo da revisão"
            className="my-5 grid grid-cols-1 overflow-hidden rounded-[12px] md:grid-cols-3"
            style={{
                border: "1px solid var(--mf-outline-variant)",
                backgroundColor: "var(--mf-surface-lowest)",
            }}
        >
            {items.map((item, idx) => (
                <div
                    key={`${item.label}-${idx}`}
                    className={`flex min-w-0 flex-col gap-[6px] px-5 py-4 ${idx > 0
                        ? "border-t md:border-t-0 md:border-l"
                        : ""
                        }`}
                    style={{ borderColor: "var(--mf-outline-variant)" }}
                >
                    <b
                        className="mf-font-head text-[28px] font-bold leading-[1.2]"
                        style={{ color: "var(--mf-text)" }}
                    >
                        {String(item.value)}
                    </b>
                    <span className="text-[13px] leading-[1.4]" style={{ color: "var(--mf-muted)" }}>
                        {item.label}
                    </span>
                </div>
            ))}
        </div>
    );
}

export function ChangesTable({
    changes,
}: {
    changes: ChangeItem[];
}): React.ReactElement {
    return (
        <div
            className="w-full overflow-x-auto rounded-[12px]"
            style={{
                border: "1px solid var(--mf-outline-variant)",
                backgroundColor: "var(--mf-surface-lowest)",
            }}
        >
            <table
                className="w-full min-w-[900px] table-fixed border-collapse text-[14px] leading-[1.6]"
                style={{ color: "var(--mf-text)" }}
            >
                <thead>
                    <tr>
                        <th
                            scope="col"
                            className="w-[12%] px-4 py-3 text-left text-[12px] font-bold normal-case"
                            style={{ color: "var(--mf-muted)", backgroundColor: "var(--mf-surface-low)", borderBottom: "1px solid var(--mf-outline-variant)" }}
                        >
                            Regra
                        </th>
                        <th
                            scope="col"
                            className="w-[18%] px-4 py-3 text-left text-[12px] font-bold normal-case"
                            style={{
                                color: "var(--mf-muted)",
                                backgroundColor: "var(--mf-surface-low)",
                                borderBottom: "1px solid var(--mf-outline-variant)",
                            }}
                        >
                            Onde
                        </th>
                        <th
                            scope="col"
                            className="w-[35%] px-4 py-3 text-left text-[12px] font-bold normal-case"
                            style={{
                                color: "var(--mf-muted)",
                                backgroundColor: "var(--mf-surface-low)",
                                borderBottom: "1px solid var(--mf-outline-variant)",
                            }}
                        >
                            Antes
                        </th>
                        <th
                            scope="col"
                            className="w-[35%] px-4 py-3 text-left text-[12px] font-bold normal-case"
                            style={{
                                color: "var(--mf-muted)",
                                backgroundColor: "var(--mf-surface-low)",
                                borderBottom: "1px solid var(--mf-outline-variant)",
                            }}
                        >
                            Depois
                        </th>
                    </tr>
                </thead>
                <tbody>
                    {changes.length === 0 ? (
                        <tr>
                            <td colSpan={4} className="p-4">
                                Nenhuma alteração foi registrada nesta revisão.
                            </td>
                        </tr>
                    ) : (
                        changes.map((change, index) => {
                            const before = String(change.before ?? "");
                            const after = String(change.after ?? "");
                            const isLast = index === changes.length - 1;
                            return (
                                <tr key={index}>
                                    <td
                                        className="break-words p-4 align-top font-bold"
                                        style={{ borderBottom: isLast ? "0" : "1px solid var(--mf-outline-variant)" }}
                                    >
                                        {change.rule ?? "—"}
                                        {change.detail && <small className="mt-1 block font-normal opacity-80">{change.detail}</small>}
                                    </td>
                                    <td
                                        className="break-words p-4 align-top font-bold"
                                        style={{
                                            borderBottom: isLast
                                                ? "0"
                                                : "1px solid var(--mf-outline-variant)",
                                        }}
                                    >
                                        {String(change.location ?? "")}
                                    </td>
                                    <td
                                        className="break-words p-4 align-top"
                                        style={{
                                            borderBottom: isLast
                                                ? "0"
                                                : "1px solid var(--mf-outline-variant)",
                                        }}
                                    >
                                        <DiffSide before={before} after={after} side="before" />
                                    </td>
                                    <td
                                        className="break-words p-4 align-top"
                                        style={{
                                            borderBottom: isLast
                                                ? "0"
                                                : "1px solid var(--mf-outline-variant)",
                                        }}
                                    >
                                        <DiffSide before={before} after={after} side="after" />
                                    </td>
                                </tr>
                            );
                        })
                    )}
                </tbody>
            </table>
        </div>
    );
}

export function PendingList({
    pending,
    title,
}: {
    pending: PendingItem[];
    title: string;
}): React.ReactElement | null {
    if (!pending || pending.length === 0) {
        return null;
    }

    return (
        <div
            className="my-[14px] rounded-[12px] px-[18px] py-[14px]"
            style={{
                border: "1px solid var(--mf-warning)",
                backgroundColor: "var(--mf-warning-container)",
                color: "var(--mf-on-warning-container)",
            }}
        >
            <h3 className="mt-0 mb-2 text-[14px] font-bold text-inherit">
                {title} ({pending.length})
            </h3>
            <ul className="m-0 list-disc pl-5">
                {pending.map((item, idx) => (
                    <li key={idx} className="my-[7px]">
                        {item.rule && <b className="mr-1">{item.rule}</b>}
                        <b>{item.location}</b>: {item.reason}
                        <small className="block break-words opacity-90">{item.snippet}</small>
                    </li>
                ))}
            </ul>
        </div>
    );
}

export function ScopeDetails({
    covered,
    notCovered,
    catalogVersion,
    catalogStatus,
}: {
    covered: RuleSummary[];
    notCovered: RuleSummary[];
    catalogVersion: string;
    catalogStatus: string;
}): React.ReactElement {
    const done = covered.map((rule) => `${rule.id} ${rule.nome}`).join(", ");
    const todo = notCovered.map((rule) => `${rule.id} ${rule.nome}`).join(", ");

    return (
        <details
            className="mt-[18px] rounded-[8px] px-4 py-3"
            style={{
                border: "1px solid var(--mf-outline-variant)",
                backgroundColor: "var(--mf-surface-lowest)",
            }}
        >
            <summary
                className="cursor-pointer text-[14px] font-bold"
                style={{ color: "var(--mf-text)" }}
            >
                Escopo e limitações desta revisão
            </summary>
            <ul
                className="mt-[10px] mb-0 list-disc pl-5 text-[13px] leading-[1.6]"
                style={{ color: "var(--mf-muted)" }}
            >
                <li>
                    <b>Regras executadas:</b> {done}.
                </li>
                <li>
                    <b>Regras ainda não implementadas:</b> {todo || "nenhuma listada"}.
                </li>
                <li>
                    As Classes B e C (sugestões e comentários nativos do Word) ainda não
                    estão implementadas.
                </li>
                <li>
                    Cabeçalhos, rodapés, notas, caixas de texto e numeração automática do
                    Word não são analisados. Trechos citados de outras normas não são
                    alterados.
                </li>
                <li>
                    A ausência de correções não comprova conformidade normativa
                    integral.
                </li>
                <li>
                    <b>Catálogo {catalogVersion}:</b> {catalogStatus}
                </li>
            </ul>
        </details>
    );
}
