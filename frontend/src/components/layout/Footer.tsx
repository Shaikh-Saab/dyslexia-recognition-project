export function Footer() {
  return (
    <footer className="relative z-20 w-full border-t border-line bg-surface px-6 py-4 mt-auto">
      {/* 2026-08-31: was max-w-4xl (896px) -- measured at ~115 characters
          per line at that width, well past the ~60-80 range recommended
          for readability generally and tighter still for dyslexia
          legibility specifically (this is real disclaimer content, not
          decoration, in a tool built around exactly that need). max-w-lg
          (512px) brings it to ~66 chars/line, in line with every other
          body paragraph already measured on this page (20-62 chars/line). */}
      <p className="max-w-lg mx-auto text-xs text-ink-3 text-center">
        Solo undergraduate final year project. Not affiliated with any medical or educational authority. Results are
        illustrative of an experimental pipeline and are not clinically validated.
      </p>
    </footer>
  );
}
