from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.frontmatter import strip_frontmatter

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(slots=True)
class MarkdownSection:
    heading: str
    level: int
    start_line: int
    end_line: int
    body: str

    @property
    def markdown(self) -> str:
        return self.body


def split_markdown_sections(content: str) -> list[MarkdownSection]:
    # YAML frontmatter is metadata, not an article section. It stays in the
    # content and is preserved by replacement, but is not listed as a section.
    body = strip_frontmatter(content)
    offset = len(content) - len(body)
    lines = content.splitlines(keepends=True)
    body_lines = body.splitlines(keepends=True)
    headings: list[tuple[int, int, str]] = []
    for index, line in enumerate(body_lines, start=offset):
        match = HEADING_RE.match(line.rstrip("\r\n"))
        if match:
            headings.append((index, len(match.group(1)), match.group(2).strip()))

    if not headings:
        if body.strip():
            return [MarkdownSection("Introduction", 1, offset, len(lines), body)]
        return []

    sections: list[MarkdownSection] = []
    if headings[0][0] > offset:
        preamble = "".join(lines[offset : headings[0][0]]).strip()
        if preamble:
            sections.append(MarkdownSection("Introduction", 1, offset, headings[0][0], preamble))

    for position, (start, level, heading) in enumerate(headings):
        end = len(lines)
        for next_start, next_level, _ in headings[position + 1 :]:
            if next_level <= level:
                end = next_start
                break
        text = "".join(lines[start:end]).strip()
        sections.append(MarkdownSection(heading, level, start, end, text))
    return sections


def markdown_to_section_rows(content: str) -> list[dict]:
    rows: list[dict] = []
    for position, section in enumerate(split_markdown_sections(content)):
        body = section.body
        first_line, _, rest = body.partition("\n")
        if HEADING_RE.match(first_line):
            body = rest.strip()
        rows.append(
            {
                "heading": section.heading,
                "level": section.level,
                "position": position,
                "content": body,
            }
        )
    return rows


def replace_section(content: str, section_index: int, replacement: str) -> str:
    sections = split_markdown_sections(content)
    if section_index < 0 or section_index >= len(sections):
        raise IndexError("Section index out of range")
    target = sections[section_index]
    lines = content.splitlines(keepends=True)
    before = "".join(lines[: target.start_line])
    after = "".join(lines[target.end_line :])
    new_content = f"{before}{replacement.strip()}\n\n{after}".strip()
    return new_content + ("\n" if new_content else "")


def derive_title(content: str, fallback: str) -> str:
    for line in content.splitlines():
        match = re.match(r"^#\s+(.+)$", line.strip())
        if match:
            return match.group(1).strip()[:400]
    return fallback[:400]
