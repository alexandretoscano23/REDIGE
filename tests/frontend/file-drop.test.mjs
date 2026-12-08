import test from "node:test";
import assert from "node:assert/strict";
import { fileHasAllowedExtension, resolveDroppedFile } from "../../src/frontend/src/fileDrop.js";

const extensions = [".doc", ".docx"];

test("drop rejects an empty file list", () => {
  const result = resolveDroppedFile([]);
  assert.equal(result.ok, false);
  assert.match(result.message, /Nenhum arquivo/);
});

test("drop rejects more than one file", () => {
  const result = resolveDroppedFile([{ name: "a.docx" }, { name: "b.docx" }]);
  assert.equal(result.ok, false);
  assert.match(result.message, /apenas um arquivo/);
});

test("drop returns the exact selected file", () => {
  const file = { name: "minuta.docx", size: 123 };
  const result = resolveDroppedFile([file]);
  assert.equal(result.ok, true);
  assert.equal(result.file, file);
});

test("extension matching is case-insensitive", () => {
  assert.equal(fileHasAllowedExtension("MINUTA.DOCX", extensions), true);
  assert.equal(fileHasAllowedExtension("minuta.doc", extensions), true);
});

test("extension matching rejects unknown and extensionless names", () => {
  assert.equal(fileHasAllowedExtension("planilha.xlsx", extensions), false);
  assert.equal(fileHasAllowedExtension("minuta", extensions), false);
});
