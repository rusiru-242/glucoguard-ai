export const MAX_UPLOAD_MB = Number(import.meta.env.VITE_MAX_UPLOAD_MB ?? 10);
export const ACCEPTED = [".csv", ".xlsx"];

/** Client-side checks before upload; the API checks type, content, size and rows again. */
export function checkFile(file: File, maxMb = MAX_UPLOAD_MB): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED.some((ext) => name.endsWith(ext))) {
    return `“${file.name}” is not a CSV or Excel (.xlsx) file.`;
  }
  if (file.size === 0) return `“${file.name}” is empty.`;
  if (file.size > maxMb * 1024 * 1024) {
    return `“${file.name}” is ${(file.size / 1024 / 1024).toFixed(1)} MB; the limit is ${maxMb} MB.`;
  }
  return null;
}
