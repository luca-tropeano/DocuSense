export function downloadFile(content: string, filename: string, mime: string) {
  const url = URL.createObjectURL(new Blob(["\ufeff", content], { type: mime }));
  const link = window.document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function escapeHtml(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function toExcelHtml(data: Record<string, unknown>): string {
  const rows: Record<string, unknown>[] = Array.isArray(data.items)
    ? (data.items as Record<string, unknown>[])
    : Array.isArray(data.requirements)
      ? (data.requirements as Record<string, unknown>[])
      : [data];
  const headers: string[] = [];
  for (const row of rows) {
    for (const key of Object.keys(row)) if (!headers.includes(key)) headers.push(key);
  }
  const body = rows
    .map(
      (row) =>
        `<tr>${headers
          .map((key) => `<td>${escapeHtml(row[key])}</td>`)
          .join("")}</tr>`,
    )
    .join("");
  return `<table><thead><tr>${headers
    .map((key) => `<th>${escapeHtml(key)}</th>`)
    .join("")}</tr></thead><tbody>${body}</tbody></table>`;
}
