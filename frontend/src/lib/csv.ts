/** RFC 4180 CSV parsing for the batch results table (in memory only). */
export type Row = Record<string, string>;

/** The API prefixes text cells starting with = + - @ tab CR with "'" (formula-injection guard,
 * backend/app/services/export.py); undo it for display. */
export function unescapeCell(cell: string): string {
  return /^'[=+\-@\t\r]/.test(cell) ? cell.slice(1) : cell;
}

export function parseCsv(text: string): { columns: string[]; rows: Row[] } {
  const records: string[][] = [];
  let field = "";
  let record: string[] = [];
  let quoted = false;
  const src = text.replace(/^\ufeff/, "");
  for (let i = 0; i < src.length; i++) {
    const c = src[i]!;
    if (quoted) {
      if (c === '"') {
        if (src[i + 1] === '"') {
          field += '"';
          i++;
        } else quoted = false;
      } else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") {
      record.push(field);
      field = "";
    } else if (c === "\n" || c === "\r") {
      if (c === "\r" && src[i + 1] === "\n") i++;
      record.push(field);
      records.push(record);
      record = [];
      field = "";
    } else field += c;
  }
  if (field !== "" || record.length) {
    record.push(field);
    records.push(record);
  }
  const [header, ...body] = records;
  const columns = header ?? [];
  const rows = body
    .filter((r) => r.length > 1 || (r[0] ?? "") !== "")
    .map((r) => Object.fromEntries(columns.map((c, j) => [c, unescapeCell(r[j] ?? "")])));
  return { columns, rows };
}

/** "Age (63 years) [higher, 27%]; BMI (34.2 kg/m²) [lower, 9%]" -> items. */
export interface CellItem {
  name: string;
  value: string;
  direction: "higher" | "lower";
  share: number;
}
export function parseExplanationCell(cell: string): CellItem[] {
  if (!cell) return [];
  const out: CellItem[] = [];
  // the value may contain parentheses ("Blood pressure (systolic 146 mmHg, ...)"): stop at the
  // first ") [higher|lower, n%]"
  const re = /(.+?) \((.*?)\) \[(higher|lower), ([\d.]+)%\](?:; |$)/gy;
  let m: RegExpExecArray | null;
  while ((m = re.exec(cell)) !== null) {
    out.push({
      name: m[1]!,
      value: m[2]!,
      direction: m[3] as "higher" | "lower",
      share: Number(m[4]),
    });
  }
  return out;
}
