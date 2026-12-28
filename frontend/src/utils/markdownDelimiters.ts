// ========== SPACES INSIDE BOLD AND ITALIC MARKS ==========
// CommonMark wants no space just inside ** or *, so "**text **" typed or pasted by hand shows its stars. The spaces
// move outside the marks. Marks are paired in the order they come on a line, so the words between two bold spans keep
// their spaces. A line whose marks don't pair up is left as typed.
function tidy(line: string, mark: RegExp, written: string): string {
  const parts = line.split(mark);
  if (parts.length < 3 || parts.length % 2 === 0) return line;
  return parts.map((part, index) => {
    if (index % 2 === 0) return part;
    const inside = part.trim();
    if (!inside) return `${written}${part}${written}`;
    const start = part.indexOf(inside);
    return `${part.slice(0, start)}${written}${inside}${written}${part.slice(start + inside.length)}`;
  }).join('');
}

export function normalizeMarkdownDelimiters(text: string): string {
  return text.split('\n').map((line) => {
    // A list's "* " is not a mark, and neither is a row of stars across the page.
    if (/^\s*(?:\*\s*){3,}$/.test(line)) return line;
    const bullet = /^\s*\*\s+/.exec(line)?.[0] ?? '';
    const rest = line.slice(bullet.length);
    return bullet + tidy(tidy(rest, /(?<![\\*])\*\*(?!\*)/, '**'), /(?<![\\*])\*(?!\*)/, '*');
  }).join('\n');
}
