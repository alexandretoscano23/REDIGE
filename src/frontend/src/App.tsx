import React, { useEffect, useState } from "react";
import { REDIGEApp, type ConvertedOutputPayload, type ReviewOutcomePayload } from "./RedigeApp";
import {
  convertFileApi,
  downloadBase64Docx,
  fetchRulesApi,
  startReviewApi,
  validateFileApi,
} from "./apiClient";

export function App(): React.ReactElement {
  const [authorizedRuleIds, setAuthorizedRuleIds] = useState<string[]>([]);
  const [lastDocxBase64, setLastDocxBase64] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchRulesApi()
      .then((rules) => {
        if (active) setAuthorizedRuleIds(rules.filter((rule) => rule.implementada).map((rule) => rule.id));
      })
      .catch(() => {
        // A revisão continua funcionando: o servidor aplica as regras implementadas quando a lista não chega.
      });
    return () => {
      active = false;
    };
  }, []);

  const handleStartReview = async (file: File, ruleIds: string[]) => {
    const result = await startReviewApi(file, ruleIds);
    setLastDocxBase64(result.outputBase64);
    return {
      outcome: result.outcome,
      authorized: result.authorized,
    };
  };

  const handleDownload = (outcome: ReviewOutcomePayload) => {
    if (!lastDocxBase64 || !outcome.outputAvailable) return;
    downloadBase64Docx(lastDocxBase64, outcome.outputName || "minuta-revisada.docx");
  };

  const handleDownloadConverted = (result: ConvertedOutputPayload) => {
    downloadBase64Docx(result.outputBase64, result.outputName);
  };

  const handleDownloadReport = (outcome: ReviewOutcomePayload) => {
    const quote = (value: string | number | null | undefined): string => {
      const normalized = String(value ?? "").replace(/\r?\n/g, " ");
      return `"${normalized.replace(/"/g, '""')}"`;
    };
    const rows: string[][] = [["Tipo", "Regra", "Local", "Descrição", "Antes", "Depois"]];

    for (const change of outcome.engine?.changes ?? []) {
      rows.push([
        "Alteração aplicada",
        change.rule ?? "",
        change.location ?? "",
        change.detail ?? "",
        change.before ?? "",
        change.after ?? "",
      ]);
    }
    for (const pending of outcome.engine?.pending ?? []) {
      rows.push([
        "Pendente de revisão humana",
        pending.rule ?? "",
        pending.location,
        pending.reason,
        pending.snippet,
        "",
      ]);
    }

    if (rows.length === 1) {
      rows.push(["Sem alterações ou pendências registradas", "", "", outcome.message, "", ""]);
    }

    const csv = `\uFEFF${rows.map((row) => row.map(quote).join(";")).join("\r\n")}`;
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const baseName = (outcome.outputName ?? "minuta").replace(/_revisada\.docx$/i, "").replace(/\.docx$/i, "");
    link.href = url;
    link.download = `${baseName || "minuta"}_relatorio.csv`;
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <REDIGEApp
      appName="REDIGE"
      maxUploadMb={50}
      authorizedRuleIds={authorizedRuleIds}
      onValidateUpload={validateFileApi}
      onStartReview={handleStartReview}
      onDownloadOutput={handleDownload}
      onDownloadReport={handleDownloadReport}
      onConvertFile={convertFileApi}
      onDownloadConverted={handleDownloadConverted}
      onResetReview={() => setLastDocxBase64(null)}
    />
  );
}

export default App;
