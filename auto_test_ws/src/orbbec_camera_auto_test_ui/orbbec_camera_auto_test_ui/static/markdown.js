"use strict";

function appendMarkdownInline(parent, source) {
  const tokenPattern = /(`[^`]*`|\*\*[^*]+\*\*|\*[^*]+\*|\[[^\]]+\]\([^)]+\))/g;
  let cursor = 0;

  for (const match of source.matchAll(tokenPattern)) {
    if (match.index > cursor) {
      parent.appendChild(document.createTextNode(source.slice(cursor, match.index)));
    }

    const token = match[0];
    let element = null;
    let content = "";
    if (token.startsWith("`")) {
      element = document.createElement("code");
      content = token.slice(1, -1);
    } else if (token.startsWith("**")) {
      element = document.createElement("strong");
      content = token.slice(2, -2);
    } else if (token.startsWith("*")) {
      element = document.createElement("em");
      content = token.slice(1, -1);
    } else {
      const linkMatch = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      if (linkMatch && /^(https?:|mailto:)/i.test(linkMatch[2].trim())) {
        element = document.createElement("a");
        element.href = linkMatch[2].trim();
        element.target = "_blank";
        element.rel = "noopener noreferrer";
        content = linkMatch[1];
      }
    }

    if (element) {
      element.textContent = content;
      parent.appendChild(element);
    } else {
      parent.appendChild(document.createTextNode(token));
    }
    cursor = match.index + token.length;
  }

  if (cursor < source.length) {
    parent.appendChild(document.createTextNode(source.slice(cursor)));
  }
}

function markdownTableCells(line) {
  let value = line.trim();
  if (value.startsWith("|")) value = value.slice(1);
  if (value.endsWith("|")) value = value.slice(0, -1);

  const cells = [];
  let cell = "";
  for (let index = 0; index < value.length; index += 1) {
    const character = value[index];
    if (character === "\\" && value[index + 1] === "|") {
      cell += "|";
      index += 1;
    } else if (character === "|") {
      cells.push(cell.trim());
      cell = "";
    } else {
      cell += character;
    }
  }
  cells.push(cell.trim());
  return cells;
}

function isMarkdownTableSeparator(line) {
  const cells = markdownTableCells(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function renderMarkdown(source) {
  const container = document.createElement("div");
  container.className = "markdown-body";
  const lines = String(source || "").replace(/\r\n?/g, "\n").split("\n");
  let index = 0;

  const startsBlock = (line, nextLine = "") =>
    !line.trim() ||
    /^#{1,6}\s+/.test(line) ||
    /^```/.test(line.trim()) ||
    /^\s*(?:[-+*]|\d+\.)\s+/.test(line) ||
    /^\s*>\s?/.test(line) ||
    /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line) ||
    (line.includes("|") && isMarkdownTableSeparator(nextLine));

  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.trim().match(/^```\s*([\w-]*)\s*$/);
    if (fence) {
      const codeLines = [];
      index += 1;
      while (index < lines.length && !/^```\s*$/.test(lines[index].trim())) {
        codeLines.push(lines[index]);
        index += 1;
      }
      if (index < lines.length) index += 1;
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      if (fence[1]) code.dataset.language = fence[1];
      code.textContent = codeLines.join("\n");
      pre.appendChild(code);
      container.appendChild(pre);
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      const element = document.createElement(`h${heading[1].length}`);
      appendMarkdownInline(element, heading[2].replace(/\s+#+\s*$/, ""));
      container.appendChild(element);
      index += 1;
      continue;
    }

    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      container.appendChild(document.createElement("hr"));
      index += 1;
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && isMarkdownTableSeparator(lines[index + 1])) {
      const headers = markdownTableCells(line);
      const alignments = markdownTableCells(lines[index + 1]).map((cell) => {
        if (cell.startsWith(":") && cell.endsWith(":")) return "center";
        if (cell.endsWith(":")) return "right";
        return "left";
      });
      const table = document.createElement("table");
      const thead = document.createElement("thead");
      const headerRow = document.createElement("tr");
      headers.forEach((text, cellIndex) => {
        const cell = document.createElement("th");
        cell.style.textAlign = alignments[cellIndex] || "left";
        appendMarkdownInline(cell, text);
        headerRow.appendChild(cell);
      });
      thead.appendChild(headerRow);
      table.appendChild(thead);
      const tbody = document.createElement("tbody");
      index += 2;
      while (index < lines.length && lines[index].trim() && lines[index].includes("|")) {
        const row = document.createElement("tr");
        const values = markdownTableCells(lines[index]);
        headers.forEach((_, cellIndex) => {
          const cell = document.createElement("td");
          cell.style.textAlign = alignments[cellIndex] || "left";
          appendMarkdownInline(cell, values[cellIndex] || "");
          row.appendChild(cell);
        });
        tbody.appendChild(row);
        index += 1;
      }
      table.appendChild(tbody);
      const wrapper = document.createElement("div");
      wrapper.className = "markdown-table-wrap";
      wrapper.appendChild(table);
      container.appendChild(wrapper);
      continue;
    }

    const listMatch = line.match(/^\s*([-+*]|\d+\.)\s+(.+)$/);
    if (listMatch) {
      const ordered = /\d+\./.test(listMatch[1]);
      const list = document.createElement(ordered ? "ol" : "ul");
      if (ordered) list.start = Number.parseInt(listMatch[1], 10);
      while (index < lines.length) {
        const itemMatch = lines[index].match(/^\s*([-+*]|\d+\.)\s+(.+)$/);
        if (!itemMatch || /\d+\./.test(itemMatch[1]) !== ordered) break;
        const item = document.createElement("li");
        appendMarkdownInline(item, itemMatch[2]);
        list.appendChild(item);
        index += 1;
      }
      container.appendChild(list);
      continue;
    }

    if (/^\s*>\s?/.test(line)) {
      const quote = document.createElement("blockquote");
      const quoteLines = [];
      while (index < lines.length && /^\s*>\s?/.test(lines[index])) {
        quoteLines.push(lines[index].replace(/^\s*>\s?/, ""));
        index += 1;
      }
      appendMarkdownInline(quote, quoteLines.join(" "));
      container.appendChild(quote);
      continue;
    }

    const paragraphLines = [line.trim()];
    index += 1;
    while (
      index < lines.length &&
      !startsBlock(lines[index], lines[index + 1] || "")
    ) {
      paragraphLines.push(lines[index].trim());
      index += 1;
    }
    const paragraph = document.createElement("p");
    appendMarkdownInline(paragraph, paragraphLines.join(" "));
    container.appendChild(paragraph);
  }

  return container;
}

function feedbackPreviewText(text) {
  const pre = document.createElement("pre");
  pre.className = "feedback-attachment-text";
  pre.textContent = text;
  return pre;
}

function feedbackReportPreview(source) {
  const markdown = source.replace(/^\uFEFF/, "");
  const lines = markdown.split("\n");
  if (lines.length > 2500 || lines.some(line => line.length > 2048 || line.split("|").length > 50)) {
    return feedbackPreviewText(source);
  }
  return renderMarkdown(markdown);
}
