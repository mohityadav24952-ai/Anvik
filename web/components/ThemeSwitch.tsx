"use client";

/** Runs before the first paint, so the page never flashes in the wrong theme. The market looks best at night, so that is the start. */
export const THEME_SCRIPT = `try{var t=localStorage.getItem("theme")}catch(e){}document.documentElement.dataset.theme=t==="day"||t==="night"?t:"night"`;

/** The current theme lives on <html>. CSS shows the matching label, so this needs no state. */
export function ThemeSwitch() {
  function change() {
    const root = document.documentElement;
    const next = root.dataset.theme === "night" ? "day" : "night";
    root.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      // Private windows may refuse storage. The switch still works for this page.
    }
  }
  const icon = "size-5 fill-none stroke-current stroke-2 [stroke-linecap:round]";
  return (
    <button type="button" onClick={change} className="ml-1 flex min-h-11 items-center gap-2 px-2 outline-white sm:ml-3 sm:border-l sm:border-white/25 sm:pl-5">
      <span className="only-day flex items-center gap-2"><svg aria-hidden viewBox="0 0 24 24" className={icon}><path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z" /></svg><span className="max-sm:sr-only">Night</span></span>
      <span className="only-night flex items-center gap-2"><svg aria-hidden viewBox="0 0 24 24" className={icon}><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M5 19l1.4-1.4M17.6 6.4 19 5" /></svg><span className="max-sm:sr-only">Day</span></span>
    </button>
  );
}
