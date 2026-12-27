export type Box = { x: number; y: number; w: number; h: number };
export type PageRef = { doc_id: string; page_num: number; label: string };
export type Citation = PageRef & { quote: string; boxes: Box[]; figure_boxes: Box[] };
/** A page to show. boxes is missing when nobody quoted it, and empty when the quote could not be found on it. */
export type OpenPage = PageRef & { boxes?: Box[]; figure_boxes?: Box[] };
export type Doc = {
  doc_id: string;
  label: string;
  title: string;
  publisher: string;
  source_url: string;
  pages: number[];
};
export type Result = {
  question: string;
  mode: "live" | "saved" | "search";
  answer: string | null;
  found: boolean;
  numbers_checked: boolean;
  figures: string[];
  citations: Citation[];
  sources: PageRef[];
};
export type Example = { question: string; note: string };
export type Status = { live: boolean; read_by_patram: boolean; examples: Example[]; cover: Result | null; documents: Doc[] };

export async function call<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(path, body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

export const imageUrl = (page: { doc_id: string; page_num: number }, width?: number) =>
  `/api/pages/${page.doc_id}/${page.page_num}${width ? `?width=${width}` : ""}`;

export const same = (a: PageRef | null, b: PageRef) => a?.doc_id === b.doc_id && a.page_num === b.page_num;

/** One entry per page, with the marks of every quote from that page. */
export function byPage(citations: Citation[]): Required<OpenPage>[] {
  const pages: Required<OpenPage>[] = [];
  for (const { doc_id, page_num, label, boxes, figure_boxes } of citations) {
    const known = pages.find((page) => same(page, { doc_id, page_num, label }));
    if (known) {
      known.boxes = [...known.boxes, ...boxes];
      known.figure_boxes = [...known.figure_boxes, ...figure_boxes];
    } else pages.push({ doc_id, page_num, label, boxes, figure_boxes });
  }
  return pages;
}

export const hindi = (text: string) => (/[\u0900-\u097f]/.test(text) ? "hi" : undefined);
