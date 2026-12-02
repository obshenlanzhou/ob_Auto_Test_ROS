"""Conservative HTML retrieval text with unchanged-source block coordinates.

Only explicit main regions (or body) are selected. Malformed nesting falls back
wholesale to the original HTML. Complex tables and mathematical markup remain
literal HTML; their structure is never guessed. No scripts or URLs are executed.
"""
from __future__ import annotations

from bisect import bisect_right
from html.parser import HTMLParser
import re
from urllib.parse import quote

_VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
_SKIP = {'script', 'style', 'head', 'nav'}
_BLOCK = set('address article aside blockquote body dd details div dl dt fieldset figcaption '
             'figure footer form h1 h2 h3 h4 h5 h6 header hr li main ol p pre section '
             'summary table ul'.split())
_LITERAL_INLINE = {'sup', 'sub', 'math', 'svg'}


class _Node:
    def __init__(self, tag, attrs, start, end=0):
        self.tag, self.attrs, self.start, self.end = tag, dict(attrs), start, end
        self.children = []


class _Tree(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.offsets = [0] + [m.end() for m in re.finditer('\n', text)]
        self.root = _Node('#root', [], 0, len(text))
        self.stack = [self.root]
        self.errors = []

    def source_offset(self):
        line, column = self.getpos()
        return self.offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        start = self.source_offset()
        node = _Node(tag, attrs, start, start + len(self.get_starttag_text()))
        self.stack[-1].children.append(node)
        if tag not in _VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            self.errors.append('mismatched closing tag: ' + tag)
            return
        node = self.stack.pop()
        end = self.text.find('>', self.source_offset())
        node.end = len(self.text) if end < 0 else end + 1

    def handle_data(self, value):
        self.stack[-1].children.append(value)

    def finish(self):
        self.feed(self.text)
        self.close()
        if len(self.stack) > 1:
            self.errors.append('unclosed tags: ' + ', '.join(n.tag for n in self.stack[1:6]))


def _nodes(node):
    yield node
    for child in node.children:
        if isinstance(child, _Node):
            yield from _nodes(child)


def _skip(node):
    if node.tag in _SKIP or node.attrs.get('role') == 'navigation':
        return True
    classes = set((node.attrs.get('class') or '').split())
    # Restrict decoration rules to their semantic wrapper, never arbitrary
    # body classes or aside/hidden elements (which can hold notes and tabs).
    return (node.tag == 'header' and bool(classes & {'navbar', 'wy-nav-top'})) or (
        node.tag == 'footer' and bool(classes & {'site-footer', 'rst-footer-buttons'}))


def _raw_text(node):
    return ''.join(c if isinstance(c, str) else ('\n' if c.tag == 'br' else _raw_text(c))
                   for c in node.children if isinstance(c, str) or not _skip(c))


def _fence(value):
    return '`' * max(3, 1 + max((len(m) for m in re.findall('`+', value)), default=0))


def _label(value):
    return value.replace('\\', '\\\\').replace('[', '\\[').replace(']', '\\]')


def _url(value):
    if any(c.isspace() or c in '()<>' for c in value):
        return '<' + quote(value, safe='/:#?&=%+@,;!~*\'()-._') + '>'
    return value


class _Renderer:
    def __init__(self, source):
        self.source = source
        self.starts = []
        cursor = 0
        for line in source.splitlines(keepends=True):
            self.starts.append(cursor)
            cursor += len(line)
        self.lines, self.ranges, self.warnings = [], [], []

    def span(self, node):
        return [max(1, bisect_right(self.starts, node.start)),
                max(1, bisect_right(self.starts, max(node.start, node.end - 1)))]

    def raw(self, node):
        return self.source[node.start:node.end]

    def blank(self, span):
        if self.lines and self.lines[-1] != '':
            self.lines.append(''); self.ranges.append(span[:])

    def emit(self, value, span, blank=True):
        if blank:
            self.blank(span)
        for line in value.split('\n'):
            self.lines.append(line); self.ranges.append(span[:])

    def inline(self, node):
        if _skip(node):
            return ''
        if node.tag in _LITERAL_INLINE:
            return self.raw(node)
        if node.tag == 'br':
            return '\n'
        if node.tag == 'img':
            alt, src = node.attrs.get('alt') or '', node.attrs.get('src') or ''
            return '![' + _label(alt) + '](' + _url(src) + ')' if src else alt
        if node.tag == 'code':
            value = _raw_text(node)
            fence = '`' * (1 + max((len(m) for m in re.findall('`+', value)), default=0))
            pad = ' ' if value.startswith((' ', '`')) or value.endswith((' ', '`')) else ''
            return fence + pad + value + pad + fence
        parts = []
        for child in node.children:
            if isinstance(child, str):
                parts.append(re.sub(r'\s+', ' ', child))
            else:
                value = self.inline(child)
                parts.append('\n' + value + '\n' if child.tag in _BLOCK and value else value)
        value = ''.join(parts)
        if node.tag == 'a':
            if 'headerlink' in (node.attrs.get('class') or '').split():
                return ''
            href = node.attrs.get('href') or ''
            if href and not href.lower().startswith('javascript:'):
                return '[' + _label(value) + '](' + _url(href) + ')'
        return value

    def children(self, node, prefix=''):
        pending = []
        def flush():
            value = ''.join(pending).strip()
            if value:
                self.emit(prefix + value, self.span(node))
            pending.clear()
        for c in node.children:
            if isinstance(c, str):
                pending.append(re.sub(r'\s+', ' ', c))
            elif _skip(c):
                continue
            elif c.tag in _BLOCK:
                flush(); self.block(c, prefix)
            else:
                pending.append(self.inline(c))
        flush()

    def literal(self, node, reason):
        raw = self.raw(node)
        fence = _fence(raw)
        span = self.span(node)
        self.emit(fence + 'html', span)
        offset = node.start
        for line in raw.splitlines(keepends=True):
            end = offset + len(line)
            line_span = [bisect_right(self.starts, offset),
                         bisect_right(self.starts, max(offset, end - 1))]
            self.emit(line.rstrip('\r\n'), line_span, blank=False)
            offset = end
        self.emit(fence, span, blank=False)
        self.warnings.append(reason + ' retained as literal HTML')

    def table(self, node):
        all_nodes = list(_nodes(node))
        complex_table = any(n is not node and (n.tag in {'table', 'caption', 'colgroup', 'tfoot', 'pre'}
                            or n.attrs.get('rowspan', '1') not in ('', '1')
                            or n.attrs.get('colspan', '1') not in ('', '1')) for n in all_nodes)
        rows = [[c for c in n.children if isinstance(c, _Node) and c.tag in {'td', 'th'}]
                for n in all_nodes if n.tag == 'tr']
        rows = [row for row in rows if row]
        if (complex_table or not rows or not any(c.tag == 'th' for c in rows[0])
                or any(len(row) != len(rows[0]) for row in rows)
                or any(c.tag == 'th' for row in rows[1:] for c in row)):
            self.literal(node, 'table'); return
        formatted = ['| ' + ' | '.join(self.inline(c).strip().replace('|', '\\|').replace('\n', '<br>')
                                       for c in row) + ' |' for row in rows]
        formatted.insert(1, '|' + '|'.join('---' for _ in rows[0]) + '|')
        self.emit('\n'.join(formatted), self.span(node))

    def listing(self, node, prefix):
        items = [c for c in node.children if isinstance(c, _Node) and c.tag == 'li']
        step = -1 if 'reversed' in node.attrs else 1
        try: number = int(node.attrs.get('start', len(items) if step == -1 else 1))
        except (TypeError, ValueError): number = 1
        for item in node.children:
            if isinstance(item, str):
                if item.strip(): self.emit(prefix + re.sub(r'\s+', ' ', item).strip(), self.span(node))
                continue
            if item.tag != 'li':
                self.block(item, prefix)
                continue
            try: number = int(item.attrs.get('value', number))
            except (TypeError, ValueError): pass
            marker = str(number) + '.' if node.tag == 'ol' else '-'
            number += step
            # Emit the list label once. Render nested blocks separately so pre
            # text is neither flattened nor duplicated by an inline traversal.
            pending = []
            labeled = False
            def flush():
                nonlocal labeled
                value = ''.join(pending).strip()
                if value:
                    self.emit(prefix + (marker + ' ' if not labeled else '  ') + value, self.span(item))
                    labeled = True
                pending.clear()
            for child in item.children:
                if isinstance(child, str): pending.append(re.sub(r'\s+', ' ', child))
                elif _skip(child): continue
                elif child.tag == 'p' and not any(isinstance(n, _Node) and n.tag in _BLOCK for n in child.children):
                    pending.append(self.inline(child)); flush()
                elif child.tag in _BLOCK:
                    flush()
                    if not labeled: self.emit(prefix + marker, self.span(item)); labeled = True
                    self.block(child, prefix + '  ')
                else: pending.append(self.inline(child))
            flush()

    def block(self, node, prefix=''):
        if _skip(node): return
        span = self.span(node)
        if re.fullmatch('h[1-6]', node.tag):
            self.emit('#' * int(node.tag[1]) + ' ' + self.inline(node).strip(), span)
        elif node.tag == 'pre':
            code = _raw_text(node).replace('\r\n', '\n').replace('\r', '\n')
            if not code: return
            fence = _fence(code)
            # A terminal newline already separates code from its closing fence.
            # Additional leading/trailing blank lines and all indentation remain.
            value = fence + '\n' + code + ('' if code.endswith('\n') else '\n') + fence
            self.emit(value, span, blank=False)
        elif node.tag == 'table': self.table(node)
        elif node.tag in {'ul', 'ol'}: self.listing(node, prefix)
        elif node.tag == 'dd': self.children(node, prefix + '  ')
        elif node.tag == 'hr': self.emit('---', span)
        else: self.children(node, prefix)


def extract_html(text: str) -> dict:
    """Return Markdown, original-source line ranges, extraction state and notes."""
    if not isinstance(text, str): raise TypeError('extract_html expects str')
    if not text.strip():
        return {'markdown': '', 'line_ranges': [], 'extracted': False, 'warnings': ['empty input']}
    def fallback(warnings):
        return {'markdown': text, 'line_ranges': [[i, i] for i in range(1, len(text.splitlines()) + 1)],
                'extracted': False, 'warnings': warnings}
    tree = _Tree(text)
    try: tree.finish()
    except Exception as error: return fallback(['HTML parser failure: ' + type(error).__name__])
    if tree.errors: return fallback(['malformed HTML; original retained'] + tree.errors[:3])
    roots = []
    def find_main(node):
        if _skip(node): return
        if node.tag == 'main' or node.attrs.get('role') == 'main':
            roots.append(node); return
        for c in node.children:
            if isinstance(c, _Node): find_main(c)
    find_main(tree.root)
    if not roots:
        bodies = [n for n in _nodes(tree.root) if n.tag == 'body']
        roots = bodies or [tree.root]
    renderer = _Renderer(text)
    for root in roots: renderer.children(root)
    while renderer.lines and not renderer.lines[-1].strip():
        renderer.lines.pop(); renderer.ranges.pop()
    if not renderer.lines: return fallback(['no convertible main/body content'])
    markdown = '\n'.join(renderer.lines)
    if len(markdown.splitlines()) != len(renderer.ranges):
        return fallback(['unsupported line separators; original retained'])
    return {'markdown': markdown, 'line_ranges': renderer.ranges,
            'extracted': True, 'warnings': renderer.warnings}
