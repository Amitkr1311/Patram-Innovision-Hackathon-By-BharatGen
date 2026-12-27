const paths = {
  left: "M15 5l-7 7 7 7",
  right: "M9 5l7 7-7 7",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  close: "M6 6l12 12M18 6L6 18",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5",
  check: "M5 12.5l4.5 4.5L19 7",
  copy: "M9 9h10v11H9zM15 9V4H5v11h4",
  out: "M14 5h5v5M19 5l-9 9M10 6H5v13h13v-5",
  whole: "M6 3h12v18H6z",
  proof: "M4 9h16v6H4zM12 3v3M12 18v3",
};

export default function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="size-5 shrink-0 fill-none stroke-current stroke-2">
      <path d={paths[name]} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
