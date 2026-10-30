// Importing a book or script file (HTML from the book tool, TXT or Markdown) as chapters.
// ---- Book / script import -------------------------------------------------------------
export type BookChapter = { title: string; minutes?: number; text: string };
export type Book = { title: string; chapters: BookChapter[] };
export type BatchItem = {
  index: number;
  title: string;
  status: "waiting" | "working" | "done" | "failed";
  jobId?: string;
  seconds?: number;
  progress?: number;
  error?: string;
};
export type MergedBook = { jobId: string; seconds: number; chapters: { index: number; start_seconds: number }[] };

export function parseBookFile(name: string, content: string): Book {
  const looksHtml = /\.html?$/i.test(name) || /^\s*<(!doctype|html)/i.test(content);
  if (looksHtml) {
    // DOMParser never runs the page's scripts: the file is only read as data.
    const doc = new DOMParser().parseFromString(content, "text/html");
    doc.querySelectorAll("script,style,nav,aside,button,footer").forEach(el => el.remove());
    const title = (doc.querySelector("h1")?.textContent || doc.title.split("|")[0] || name).trim();
    const sections = Array.from(doc.querySelectorAll("section")).filter(sec => sec.querySelector("h2"));
    const chapters: BookChapter[] = sections.map((sec, i) => {
      const heading = sec.querySelector("h2")?.textContent?.trim() || `الفصل ${i + 1}`;
      const minutes = Number(/نحو\s*(\d+)/.exec(sec.querySelector(".chapter-num")?.textContent || "")?.[1]) || undefined;
      const lines = Array.from(sec.querySelectorAll("p"))
        .map(el => (el.textContent || "").replace(/\s+/g, " ").trim())
        .filter(Boolean);
      return { title: heading, minutes, text: lines.join("\n\n") };
    });
    if (chapters.length) return { title, chapters };
    const body = Array.from(doc.querySelectorAll("p"))
      .map(el => (el.textContent || "").replace(/\s+/g, " ").trim())
      .filter(Boolean)
      .join("\n\n");
    return { title, chapters: body ? [{ title: "النص", text: body }] : [] };
  }
  // Plain text / Markdown: chapters start at lines like "الفصل 3 ..." or "## ..."
  const lines = content.replace(/\r/g, "").split("\n");
  const heading = /^\s*(?:#{1,3}\s*)?(?:الفصل|Chapter)\s*[\u0660-\u0669\d]+.*$|^\s*#{1,3}\s+.+$/i;
  const chapters: BookChapter[] = [];
  let current: { title: string; body: string[] } | null = null;
  for (const line of lines) {
    if (heading.test(line)) {
      if (current) chapters.push({ title: current.title, text: current.body.join("\n").trim() });
      current = { title: line.replace(/^\s*#+\s*/, "").trim(), body: [] };
    } else if (current) current.body.push(line);
    else if (line.trim()) current = { title: "المقدمة", body: [line] };
  }
  if (current) chapters.push({ title: current.title, text: current.body.join("\n").trim() });
  const real = chapters.filter(c => c.text);
  return { title: name.replace(/\.[^.]+$/, ""), chapters: real.length ? real : [{ title: "النص", text: content.trim() }] };
}

