import { KIND } from "../format.js";

const PATHS = {
  ok: "M3 8.5l3.2 3.2L13 4.8",
  hold: "M5.5 3.5v9M10.5 3.5v9",
  stop: "M4 4l8 8M12 4l-8 8",
  back: "M10 3.5L5.5 8l4.5 4.5",
  next: "M6 3.5L10.5 8 6 12.5",
};

export function Icon({ kind }) {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[kind]} />
    </svg>
  );
}

export const Spinner = () => <span className="spinner" aria-hidden="true" />;

// A status is always a word plus an icon, so it never depends on colour alone.
export function Status({ word }) {
  return (
    <span className={`status status-${KIND[word]}`}>
      <Icon kind={KIND[word]} />
      {word}
    </span>
  );
}
