export type DropResolution =
  | { ok: true; file: File }
  | { ok: false; message: string };

export function resolveDroppedFile(files: ArrayLike<File>): DropResolution;

export function fileHasAllowedExtension(
  filename: string,
  extensions: readonly string[],
): boolean;
