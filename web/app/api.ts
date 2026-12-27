export type Box = { x: number; y: number; w: number; h: number };
export type PageRef = { doc_id: string; page_num: number; label: string };
export type Citation = PageRef & { quote: string; boxes: Box[] };
export type Doc = {
  doc_id: string;
  label: string;
  title: string;
  publisher: string;
  source_url: string;
  pages: number[];
};
export type Status = { live: boolean; read_by_patram: boolean; examples: string[]; documents: Doc[] };
export type Result = {
  question: string;
  mode: "live" | "saved" | "search";
  answer: string | null;
  found: boolean;
  numbers_checked: boolean;
  citations: Citation[];
  sources: PageRef[];
};

export async function call<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(path, body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

export const imageUrl = (page: PageRef) => `/api/pages/${page.doc_id}/${page.page_num}`;
