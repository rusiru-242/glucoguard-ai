/**
 * A small text reader for the PDFs Chromium prints (page.pdf): enough to check what each page
 * says. It reads uncompressed object tables, Flate content streams, the fonts' ToUnicode maps and
 * the text operators (Tf, Tj, TJ). Not a general PDF parser.
 */
import zlib from "node:zlib";

type Objects = Map<string, string>;

function objects(pdf: Buffer): Objects {
  const raw = pdf.toString("latin1");
  const out: Objects = new Map();
  for (const m of raw.matchAll(/(\d+) 0 obj([\s\S]*?)endobj/g)) out.set(m[1]!, m[2]!);
  return out;
}

function stream(obj: string): string {
  const start = obj.indexOf("stream");
  const end = obj.lastIndexOf("endstream");
  if (start < 0 || end < 0) return "";
  let data = Buffer.from(obj.slice(start + 6, end).replace(/^\r?\n/, ""), "latin1");
  if (/\/FlateDecode/.test(obj)) data = zlib.inflateSync(data);
  return data.toString("latin1");
}

const hexToString = (hex: string) =>
  String.fromCodePoint(
    ...(hex.match(/.{4}/g) ?? []).map((h) => Number.parseInt(h, 16)).filter((n) => n > 0),
  );

interface CMap {
  /** hex digits per glyph code: 2 (one byte) or 4, from the codespace range */
  width: number;
  map: Map<string, string>;
}

/** ToUnicode CMap: glyph code (hex) -> text. */
function toUnicode(cmap: string): CMap {
  const range = /begincodespacerange\s*<([0-9A-Fa-f]+)>/.exec(cmap);
  const width = range ? range[1]!.length : 4;
  const key = (hex: string) => hex.toUpperCase().padStart(width, "0");
  const map = new Map<string, string>();
  for (const block of cmap.matchAll(/beginbfchar([\s\S]*?)endbfchar/g)) {
    for (const m of block[1]!.matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>/g)) {
      map.set(key(m[1]!), hexToString(m[2]!));
    }
  }
  for (const block of block_ranges(cmap)) {
    const [lo, hi, dst] = block;
    const start = Number.parseInt(lo, 16);
    const end = Number.parseInt(hi, 16);
    const base = Number.parseInt(dst, 16);
    for (let code = start; code <= end; code++) {
      map.set(key(code.toString(16)), String.fromCodePoint(base + code - start));
    }
  }
  return { width, map };
}

function block_ranges(cmap: string): [string, string, string][] {
  const out: [string, string, string][] = [];
  for (const block of cmap.matchAll(/beginbfrange([\s\S]*?)endbfrange/g)) {
    for (const m of block[1]!.matchAll(/<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>/g)) {
      out.push([m[1]!, m[2]!, m[3]!]);
    }
  }
  return out;
}

function fontsOf(page: string, objs: Objects): Map<string, CMap> {
  let res = /\/Resources\s*(\d+) 0 R/.exec(page)?.[1];
  const resources = res ? (objs.get(res) ?? "") : page;
  let fontDict = /\/Font\s*<<([\s\S]*?)>>/.exec(resources)?.[1] ?? "";
  res = /\/Font\s*(\d+) 0 R/.exec(resources)?.[1];
  if (res) fontDict = objs.get(res) ?? "";
  const fonts = new Map<string, CMap>();
  for (const m of fontDict.matchAll(/\/(\w+)\s+(\d+) 0 R/g)) {
    const font = objs.get(m[2]!) ?? "";
    const ref = /\/ToUnicode\s+(\d+) 0 R/.exec(font)?.[1];
    fonts.set(m[1]!, ref ? toUnicode(stream(objs.get(ref) ?? "")) : EMPTY);
  }
  return fonts;
}

const EMPTY: CMap = { width: 4, map: new Map() };

function decode(hex: string, cmap: CMap): string {
  const h = hex.toUpperCase();
  let out = "";
  for (let i = 0; i < h.length; i += cmap.width)
    out += cmap.map.get(h.slice(i, i + cmap.width)) ?? "";
  return out;
}

/** The text of each page, in drawing order (text runs joined by spaces). */
export function pdfPageTexts(pdf: Buffer): string[] {
  const objs = objects(pdf);
  const pages = [...objs.values()].filter((o) => /\/Type\s*\/Page\b(?!s)/.test(o));
  return pages.map((page) => {
    const fonts = fontsOf(page, objs);
    const refs = /\/Contents\s*(\[[^\]]*\]|\d+ 0 R)/.exec(page)?.[1] ?? "";
    const parts: string[] = [];
    for (const ref of refs.matchAll(/(\d+) 0 R/g)) {
      const content = stream(objs.get(ref[1]!) ?? "");
      let cmap = EMPTY;
      for (const op of content.matchAll(
        /\/(\w+)\s+[\d.]+\s+Tf|(\[[^\]]*\])\s*TJ|<([0-9A-Fa-f]*)>\s*Tj/g,
      )) {
        if (op[1]) cmap = fonts.get(op[1]) ?? EMPTY;
        else if (op[2]) {
          parts.push(
            [...op[2].matchAll(/<([0-9A-Fa-f]*)>/g)].map((m) => decode(m[1]!, cmap)).join(""),
          );
        } else if (op[3] !== undefined) parts.push(decode(op[3], cmap));
      }
    }
    return parts.join(" ").replace(/\s+/g, " ").trim();
  });
}
