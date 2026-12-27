import { type Doc, type OpenPage, imageUrl } from "./api";

// How many of the five columns a publisher takes on a wide screen. Written out, so that Tailwind finds the names.
const span = ["", "lg:col-span-1", "lg:col-span-2", "lg:col-span-3", "lg:col-span-4", "lg:col-span-5"];
const columns = ["", "lg:grid-cols-1", "lg:grid-cols-2", "lg:grid-cols-3", "lg:grid-cols-4", "lg:grid-cols-5"];

/** Every document as its first page. Small publishers share a shelf. */
export default function Library({ documents, onOpen }: { documents: Doc[]; onOpen: (page: OpenPage) => void }) {
  const publishers = [...new Set(documents.map((doc) => doc.publisher))];
  return (
    <section aria-labelledby="library" className="bg-desk/60">
      <div className="mx-auto max-w-7xl px-4 py-14 md:px-10">
        <h2 id="library" className="font-display text-3xl md:text-4xl">What you can ask about</h2>
        <p className="mt-2 text-lg text-muted">
          {documents.length} public documents, {documents.reduce((sum, doc) => sum + doc.pages.length, 0)} pages. Open any of them.
        </p>
        <div className="mt-8 grid grid-flow-row-dense gap-x-5 gap-y-10 lg:grid-cols-5">
          {publishers.map((publisher) => {
            const shelf = documents.filter((doc) => doc.publisher === publisher);
            const size = Math.min(shelf.length, 5);
            return (
              <div key={publisher} className={span[size]}>
                <h3 className="border-b-2 border-cover pb-1 text-lg font-semibold">{publisher}</h3>
                <ul className={`mt-4 grid grid-cols-2 gap-x-5 gap-y-6 sm:grid-cols-3 ${columns[size]}`}>
                  {shelf.map((doc) => (
                    <li key={doc.doc_id}>
                      <button
                        onClick={() => onOpen({ doc_id: doc.doc_id, page_num: doc.pages[0], label: doc.label })}
                        className="group block w-full text-left"
                        title={doc.title}
                      >
                        <span className="block aspect-[4/5] overflow-hidden rounded-sm bg-white shadow-sm transition-[translate,box-shadow] duration-200 ease-out group-hover:-translate-y-1 group-hover:shadow-lg motion-reduce:transition-none">
                          <img
                            src={imageUrl({ doc_id: doc.doc_id, page_num: doc.pages[0] }, 480)}
                            alt=""
                            loading="lazy"
                            className="size-full object-cover object-[left_top]"
                          />
                        </span>
                        <span className="mt-3 block font-semibold leading-snug group-hover:underline">{doc.label}</span>
                        <span className="text-sm text-muted">{doc.pages.length} pages</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
