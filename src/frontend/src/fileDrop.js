/**
 * Resolve a browser DataTransfer file list to one supported selection.
 * Kept framework-independent so the drag/drop decision can be unit-tested in Node.
 * @param {ArrayLike<File>} files
 * @returns {{ ok: true, file: File } | { ok: false, message: string }}
 */
export function resolveDroppedFile(files) {
  const selected = Array.from(files);

  if (selected.length === 0) {
    return {
      ok: false,
      message: "Nenhum arquivo foi identificado. Tente selecionar pelo botão.",
    };
  }

  if (selected.length > 1) {
    return {
      ok: false,
      message: "Envie apenas um arquivo por vez.",
    };
  }

  return { ok: true, file: selected[0] };
}

/**
 * Check an extension against an allow-list, case-insensitively.
 * @param {string} filename
 * @param {readonly string[]} extensions
 */
export function fileHasAllowedExtension(filename, extensions) {
  const dotIndex = filename.lastIndexOf(".");
  if (dotIndex < 0) return false;

  const extension = filename.slice(dotIndex).toLowerCase();
  return extensions.some((allowed) => allowed.toLowerCase() === extension);
}
