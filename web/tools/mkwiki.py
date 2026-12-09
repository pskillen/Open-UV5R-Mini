#!/usr/bin/env python3
"""Make the wiki (wiki/*.md) into the static pages at wiki/ in the built site.

  python web/tools/mkwiki.py [-o build/wiki]

The pages are Markdown, one file each, and wiki/nav.json says which pages there are, what they are
called and how they are grouped in the sidebar. The built pages carry no scripts from other sites and
no build step: mksite.py calls make() so the wiki goes out with the page at /wiki/.

What the Markdown here supports: headings (# is the page title, ## and ### the sections), paragraphs,
lists (nested with two spaces), tables, fenced code, blockquotes, links, images, **bold**, *italic*,
`code`, ":::tab Name" blocks ended by ":::" (a switch between alternatives), {{KEY}} for a key cap and [[have]], [[pc]], [[todo]], [[exp]] for a status badge. A link to
another page ends in .md and is rewritten to .html. An image alone on its line becomes a figure with
its alt text as the caption.
"""
import argparse
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = 'https://github.com/MegaTheLEGEND/Open-UV5R-Mini'
SITE = '../index.html'

BADGES = {
    'have': ('have', 'on a radio'),
    'pc': ('pc', 'PC only'),
    'todo': ('todo', 'to do'),
    'exp': ('exp', 'experimental'),
}


def slug(text, seen):
    """A heading's id, made unique in the page."""
    s = re.sub(r'`|\*|\[|\]|\(|\)|\{\{|\}\}', '', text).lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-') or 'section'
    n, base = 1, s
    while s in seen:
        n += 1
        s = '%s-%d' % (base, n)
    seen.add(s)
    return s


def inline(text):
    """One line or cell of Markdown to HTML."""
    s = html.escape(text, quote=False)
    codes = []

    def keep(m):
        codes.append('<code>%s</code>' % m.group(1))
        return '\x00%d\x00' % (len(codes) - 1)

    s = re.sub(r'`([^`]+)`', keep, s)

    # images and links (the text between the brackets is already escaped)
    def image(m):
        alt, src = m.group(1), m.group(2)
        return '<img src="%s" alt="%s">' % (src, alt)

    def link(m):
        label, href = m.group(1), m.group(2)
        if href == 'home.md':
            href = 'index.html'
        elif href.endswith('.md'):
            href = href[:-3] + '.html'
        out = '<a href="%s"' % href
        if href.startswith('http'):
            out += ' rel="noopener"'
        return out + '>' + label + '</a>'

    s = re.sub(r'!\[([^\]]*)\]\(([^)\s]+)\)', image, s)
    s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, s)
    s = re.sub(r'\{\{([^}]+)\}\}', r'<kbd>\1</kbd>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', s)
    for name, (cls, label) in BADGES.items():
        s = s.replace('[[%s]]' % name, '<span class="b %s">%s</span>' % (cls, label))
    return re.sub('\x00(\\d+)\x00', lambda m: codes[int(m.group(1))], s)


def table(rows):
    """A table from its source lines: the first row is the head, the second the dashes."""
    cells = [[c.strip() for c in r.strip().strip('|').split('|')] for r in rows]
    head, body = cells[0], cells[2:]
    out = ['<div class="tw"><table>', '<thead><tr>']
    out += ['<th>%s</th>' % inline(c) for c in head]
    out += ['</tr></thead><tbody>']
    for r in body:
        out.append('<tr>' + ''.join('<td>%s</td>' % inline(c) for c in r) + '</tr>')
    out += ['</tbody></table></div>']
    return ''.join(out)


def list_tree(items):
    """(indent, ordered, text) rows to nested lists."""
    root = []
    stack = [(-1, root)]
    for ind, ordered, text in items:
        node = {'ordered': ordered, 'text': text, 'kids': []}
        while len(stack) > 1 and ind <= stack[-1][0]:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((ind, node['kids']))
    return root


def list_html(nodes):
    out, i = [], 0
    while i < len(nodes):
        ordered = nodes[i]['ordered']
        out.append('<ol>' if ordered else '<ul>')
        while i < len(nodes) and nodes[i]['ordered'] == ordered:
            n = nodes[i]
            out.append('<li>' + inline(n['text']) + list_html(n['kids']) + '</li>')
            i += 1
        out.append('</ol>' if ordered else '</ul>')
    return ''.join(out)


BLOCK_START = re.compile(r'^(:::|#{2,4}\s|\s*[-*]\s|\s*\d+\.\s|>\s?|\||\s*```|---+\s*$|!\[[^\]]*\]\([^)]+\)\s*$)')


def convert(text):
    """Markdown to (title, body html, [h2 headings])."""
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    title, body, toc, seen = None, [], [], set()
    i = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()

        if not s:
            i += 1
            continue

        if s.startswith(':::tab '):               # alternatives under one switch (wiki.js); all shown without scripts
            tabs = []
            while i < len(lines) and lines[i].strip() != ':::':
                if lines[i].strip().startswith(':::tab '):
                    tabs.append((lines[i].strip()[7:], []))
                else:
                    tabs[-1][1].append(lines[i])
                i += 1
            if i == len(lines):
                raise SystemExit('a ":::tab" block needs a closing ":::"')
            i += 1
            body.append('<div class="tabs">%s</div>' % ''.join(
                '<section data-tab="%s"><p class="tab-name">%s</p>%s</section>'
                % (html.escape(name), html.escape(name), convert('# .\n' + '\n'.join(part))[1])
                for name, part in tabs))
            continue

        if s.startswith('```'):
            i += 1
            code = []
            while i < len(lines) and not lines[i].strip().startswith('```'):
                code.append(lines[i][len(line) - len(line.lstrip()):])
                i += 1
            i += 1
            body.append('<pre><code>%s</code></pre>' % html.escape('\n'.join(code)))
            continue

        m = re.match(r'^(#{1,4})\s+(.*)$', s)
        if m:
            level, head = len(m.group(1)), m.group(2).strip()
            if level == 1 and title is None:
                title = re.sub(r'`|\*', '', head)
            else:
                hid = slug(head, seen)
                tag = 'h2' if level <= 2 else 'h3'
                if tag == 'h2':
                    toc.append((hid, re.sub(r'`|\*', '', head)))
                body.append('<%s id="%s">%s</%s>' % (tag, hid, inline(head), tag))
            i += 1
            continue

        if re.match(r'^---+$', s) and not body:
            i += 1
            continue
        if re.match(r'^---+$', s):
            body.append('<hr>')
            i += 1
            continue

        if s.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                rows.append(lines[i])
                i += 1
            if len(rows) >= 2:
                body.append(table(rows))
            continue

        if s.startswith('>'):
            quote = []
            while i < len(lines) and lines[i].strip().startswith('>'):
                quote.append(re.sub(r'^\s*>\s?', '', lines[i]))
                i += 1
            kind = ''
            first = ' '.join(quote).strip().lower()
            if first.startswith(('note', 'warning', 'caution')):
                kind = ' class="note"'
            body.append('<blockquote%s>%s</blockquote>' % (kind, convert_plain(quote)))
            continue

        m = re.match(r'^(\s*)([-*]|\d+\.)\s+(.*)$', line)
        if m:
            items = []
            while i < len(lines):
                m2 = re.match(r'^(\s*)([-*]|\d+\.)\s+(.*)$', lines[i])
                if m2:
                    items.append([len(m2.group(1)), m2.group(2)[0].isdigit(), m2.group(3).strip()])
                    i += 1
                elif items and lines[i].strip() and not BLOCK_START.match(lines[i]):
                    items[-1][2] += ' ' + lines[i].strip()       # a wrapped line of the item above
                    i += 1
                else:
                    break
            body.append(list_html(list_tree([tuple(x) for x in items])))
            continue

        m = re.match(r'^!\[([^\]]*)\]\(([^)\s]+)\)$', s)
        if m:
            alt, src = m.group(1), m.group(2)
            if alt:
                body.append('<figure><img src="%s" alt="%s"><figcaption>%s</figcaption></figure>'
                            % (src, alt, inline(alt)))
            else:
                body.append('<p><img src="%s" alt=""></p>' % src)
            i += 1
            continue

        # a paragraph, up to the next blank line or block
        para = [s]
        i += 1
        while i < len(lines) and lines[i].strip() and not BLOCK_START.match(lines[i]):
            para.append(lines[i].strip())
            i += 1
        body.append('<p>%s</p>' % inline(' '.join(para)))

    if title is None:
        raise SystemExit('a page needs a "# Title" line')
    return title, '\n'.join(body), toc


def convert_plain(lines):
    """The inside of a blockquote: paragraphs only."""
    paras, cur = [], []
    for line in lines:
        if line.strip():
            cur.append(line.strip())
        elif cur:
            paras.append(' '.join(cur))
            cur = []
    if cur:
        paras.append(' '.join(cur))
    return ''.join('<p>%s</p>' % inline(p) for p in paras)


PAGE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{head_title}</title>
<meta name="description" content="{desc}">
<meta name="color-scheme" content="dark">
<link rel="stylesheet" href="wiki.css">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="bar">
  <a class="brand" href="index.html"><span class="mark">UV-5R</span> Mini wiki</a>
  {picker}
  <nav class="site" aria-label="The project">
    <a href="{up}index.html">About</a>
    <a href="{up}flash.html">Build and flash</a>
    <a href="{up}remote.html#apps">Apps</a>
    <a href="{repo}">GitHub</a>
  </nav>
</header>
<div class="layout">
  <aside class="side">
    <div class="find"><label for="q">Find a page</label>
      <input id="q" type="search" placeholder="keys, menu, apps" autocomplete="off" spellcheck="false"></div>
    <nav class="nav" aria-label="Wiki pages">
{nav}
    </nav>
    <p class="side-foot">This wiki is written by hand in <code>wiki/</code> and built into the site. <a href="{repo}/blob/main/wiki/README.md">How to add a page</a>.</p>
  </aside>
  <main id="main">
    <p class="crumb">{crumb}</p>
    <h1>{title}</h1>
{tocbox}
{body}
{pager}
  </main>
</div>
<footer class="foot">
  <p>Open UV-5R Mini is an independent project. Baofeng did not make it and does not support it. The
     firmware and this wiki are on <a href="{repo}">GitHub</a>.</p>
  <p>No build is known to be safe to flash. Read <a href="{up}flash.html">the flasher page</a> and back up your radio first.</p>
</footer>
<script src="wiki.js"></script>
</body>
</html>
'''


# Pages that are not written in wiki/: they are made from the repository's own files at every build, so they follow them.
MADE = ('make-apps', 'app-api')

# Page and group names, the same in every version, whatever its files call them.
TITLES = {
    'install': 'Installation', 'screen': 'Main screen', 'keys': 'Key bindings', 'memory-map': 'Flash memory map',
    'menu': 'Menu reference', 'hidden': 'Hidden menu', 'features': 'Feature status', 'computer': 'Web tools and cable',
    'updates': 'Firmware and app updates', 'make-apps': 'App development', 'app-api': 'App API reference',
    'help': 'Troubleshooting', 'contribute': 'Contributing',
}
GROUPS = {'Start here': 'Getting started', 'Using the radio': 'Radio reference', 'Make apps': 'Development',
          'Help and work': 'Support'}

# The app pages are not versioned: they are the apps repository as it is when the site is built (daily, and at every
# push), the same under every firmware version. Category in a manifest -> (page, title).
APP_PAGES = {'Listen': ('apps-listen', 'Receiver apps'), 'Tools': ('apps-tools', 'Utility apps'),
             'Digital': ('apps-digital', 'Digital mode apps'), 'Games': ('apps-games', 'Games'),
             'Bluetooth': ('apps-bluetooth', 'Bluetooth apps')}
BUILT_IN = {'apps'} | {p for p, _ in APP_PAGES.values()}
FIRST_SHELF = (1, 0, 8)                     # the first release that takes apps from the external flash


def number(v):
    m = re.match(r'v?(\d+)\.(\d+)\.(\d+)$', v or '')
    return tuple(int(x) for x in m.groups()) if m else None


def load_apps(src, market):
    """The apps repository's manifests, each with 'minimum': the oldest release it is built for. src: a checkout.
    market: the site's market/index.json (which release took which app), or None."""
    built = {}
    if market and os.path.exists(market):
        for v in json.load(open(market, encoding='utf-8'))['versions']:
            n = number(v['name'])
            if n:
                for a in v.get('extra', []) + v.get('apps', []):
                    built[a['name']] = min(n, built.get(a['name'], n))
    apps = []
    for f in sorted(os.listdir(src)):
        path = os.path.join(src, f, 'manifest.json')
        if os.path.isfile(path):
            m = json.load(open(path, encoding='utf-8'))
            said = number(m.get('system', ''))
            known = [n for n in (said, built.get(m['name'])) if n]
            m['minimum'] = '.'.join(map(str, max(known + [FIRST_SHELF]))) if known else None
            pic = os.path.join(src, f, os.path.basename(m.get('picture', '') or 'none'))
            m['picture_file'] = (f + '.png', pic) if os.path.isfile(pic) else None
            apps.append(m)
    if not apps:
        raise SystemExit('wiki: no apps in %s (a clone of UV-5R-Mini-Apps)' % src)
    return sorted(apps, key=lambda m: m['name'])


def app_page(name, apps):
    """The Markdown of 'apps' (the overview, from wiki/apps.md, and an index) or of a category's page."""
    def plain(t):
        return ' '.join(str(t).split()).replace('|', '/')

    def minimum(m):
        return m['minimum'] or 'not built for a release yet'

    if name == 'apps':
        with open(os.path.join(ROOT, 'wiki', 'apps.md'), encoding='utf-8') as f:
            out = [f.read().replace('\r\n', '\n').split('## Every app')[0].rstrip(), '', '## Every app', '',
                   '| App | Category | Version | Minimum firmware |', '| --- | --- | --- | --- |']
        for m in apps:
            page, title = APP_PAGES.get(m.get('category'), ('apps-tools', 'Utility apps'))
            out.append('| %s | [%s](%s.md) | %s | %s |' % (m['name'], title, page, m.get('version', ''), minimum(m)))
        return '\n'.join(out) + '\n'
    category = next(c for c, (p, _) in APP_PAGES.items() if p == name)
    out = ['# %s' % APP_PAGES[category][1], '',
           'From [UV-5R-Mini-Apps](https://github.com/MegaTheLEGEND/UV-5R-Mini-Apps). An app\'s keys are on the radio: '
           'hold the flashlight key with the app open.']
    for m in apps:
        if (m.get('category') if m.get('category') in APP_PAGES else 'Tools') != category:
            continue
        out += ['', '## %s' % m['name'], '', '| Version | Minimum firmware |', '| --- | --- |',
                '| %s | %s |' % (m.get('version', ''), minimum(m))]
        if m['picture_file']:
            out += ['', '![%s screen](img/apps/%s)' % (m['name'], m['picture_file'][0])]
        out += ['', plain(m.get('description', ''))]
        if m.get('mod'):
            out += ['', '**Needs a hardware change:** ' + plain(m['mod'])]
        if m.get('warning'):
            out += ['', '**Warning:** ' + plain(m['warning'])]
    return '\n'.join(out) + '\n'


def from_docs(name, root, ref):
    """The Markdown of a page in MADE, from the tree at root; links to the repository go to ref."""
    def read(*p):
        with open(os.path.join(root, *p), encoding='utf-8') as f:
            return f.read().replace('\r\n', '\n')

    if name == 'make-apps':                       # docs/MAKE-APPS.md, its links pointed where they go from the site
        def link(m):
            href, _, mark = m.group(1).partition('#')
            if not href or '://' in href:
                return m.group(0)
            if href == 'app_api.h':
                return '](app-api.md)'
            path = os.path.normpath(os.path.join('docs', href)).replace(os.sep, '/')
            return '](%s/blob/%s/%s%s)' % (REPO, ref, path, '#' + mark if mark else '')
        return re.sub(r'\]\(([^)\s]*)\)', link, read('docs', 'MAKE-APPS.md'))


def api_page(root):
    """The app interface (docs/app_api.h of the tree at root) as tables: (body html, [h2 headings])."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    from mkappapi import items, bare            # the splitter that wrote the file reads it back
    with open(os.path.join(root, 'docs', 'app_api.h'), encoding='utf-8') as f:
        text = f.read().replace('\r\n', '\n')
    body, toc, seen = [], [], set()

    def esc(t):
        return html.escape(t, quote=False)

    def words(comment):
        t = re.sub(r'/\*|\*/|^\s*//', ' ', comment, flags=re.M)
        t = ' '.join(re.sub(r'^\s*\*(?=\s|$)', ' ', t, flags=re.M).split())
        return t.strip('- ')

    def split(code):
        """A statement and what its comments say: (declaration, description, frozen)."""
        said = [words(c) for c in re.findall(r'/\*.*?\*/|//[^\n]*', code, flags=re.S)]
        decl = ' '.join(bare(code).split()).rstrip(';')
        return decl, ' '.join(s for s in said if s != 'frozen'), 'frozen' in said

    def head(level, name):
        hid = slug(name, seen)
        if level == 2:
            toc.append((hid, name))
        body.append('<h%d id="%s">%s</h%d>' % (level, hid, esc(name), level))

    def grid(columns, rows):
        if rows:
            body.append('<div class="tw"><table class="api"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
                ''.join('<th>%s</th>' % c for c in columns),
                ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % c for c in r) for r in rows)))

    def code(t):
        return '<code>%s</code>' % esc(t)

    def statements(chunk):
        """Each statement of chunk with the comments above it."""
        notes = []
        for kind, src in items(chunk):
            if kind == 'comment':
                notes.append(words(src))
            elif kind == 'code':
                yield ' '.join(notes), src
                notes = []

    parts = re.split(r'^/\* (----|====) (.*?) (?:----|====) \*/\n', text, flags=re.M)[1:]
    sections = [(parts[i + 1], parts[i + 2]) for i in range(0, len(parts), 3)]

    body.append('<p>Everything an app can use, made from <code>docs/app_api.h</code>, which is generated from the '
                'firmware\'s headers. <a href="make-apps.html">App development</a> is the guide.</p>')
    body.append('<p>A function marked <em>frozen</em> can be used. Its behaviour is not promised to stay the same in a '
                'later major version of the interface.</p>')

    for title, chunk in sections:
        if 'Feature tables' in title:
            head(2, 'Feature tables')
            body.append('<p>Ask for one with <code>SYS_Feature(id, revision)</code>. A system without it answers 0. '
                        'Every table starts with <code>size</code> and <code>rev</code>.</p>')
            ids, rest = [], []
            for line in chunk.split('\n'):
                m = re.match(r'#define (SYS_FEATURE_\w+) (\d+)u\s*/\* (.*?): (\w+), revision (\w+) \*/', line)
                if m:
                    ids.append([code(m.group(1)), m.group(2), code(m.group(4)), code(m.group(3))])
                else:
                    rest.append(line)
            grid(['Feature', 'Id', 'Table', 'Header'], ids)
            for block in re.split(r'^(?=/\* [\w/]+\.h \*/$)', '\n'.join(rest), flags=re.M):
                m = re.match(r'/\* ([\w/]+\.h) \*/\n', block)
                if not m:
                    continue
                notes, constants = [], []
                for above, src in statements(block[m.end():]):
                    if src.startswith('#define'):
                        d = re.match(r'#define\s+(\w+)\s+(\S+)', src)
                        constants.append([code(d.group(1)), code(d.group(2)),
                                          esc(' '.join(filter(None, [above, split(src[d.end():])[1]])))])
                        continue
                    s = re.match(r'typedef struct \{\n(.*)\n\}\s*(\w+);', src, re.S)
                    if not s:
                        continue
                    head(3, s.group(2))
                    body.append('<p>%s<code>%s</code></p>' % (esc(above + ' ') if above else '', esc(m.group(1))))
                    grid(['Constant', 'Value', 'Description'], constants)
                    constants = []
                    rows = []
                    for over, member in statements(s.group(1)):
                        decl, after, _ = split(member)
                        if re.match(r'uint16_t (size|rev)\b', decl):
                            continue
                        decl = re.sub(r'\(\*(\w+)\)', r'\1', decl)
                        rows.append([code(decl), esc(' '.join(filter(None, [over, after])))])
                    grid(['Member', 'Description'], rows)
        elif 'helpers' in title:
            head(2, 'Helpers in app/userapp.h')
            rows, above = [], []
            for kind, src in items(chunk):
                if kind == 'comment':
                    above.append(words(src))
                    continue
                if kind != 'code':
                    continue
                m = re.match(r'#define\s+(\w+\([^)]*\))', src) or re.match(r'static inline ([^{]*\))', src)
                if m:
                    rows.append([code(' '.join(m.group(1).split())), esc(' '.join(above))])
                    above = []
            grid(['Helper', 'Description'], rows)
        elif title.endswith('.h'):
            head(2, title)
            rows = []
            for above, src in statements(chunk):
                decl, after, frozen = split(src)
                decl = re.sub(r'^extern ', '', decl)
                rows.append([code(decl), esc(' '.join(filter(None, [above, after]))), 'frozen' if frozen else ''])
            grid(['Function or variable', 'Description', 'Status'], rows)
        elif 'Functions' not in title:
            raise SystemExit('wiki: a part of docs/app_api.h that the page does not know: ' + title)
    return '\n'.join(body), toc


APP_PAGES_TITLES = {p: t for p, t in APP_PAGES.values()}


def nav_of(src, root):
    """wiki/nav.json, with the pages this tree can make and the ones it has that an older nav does not list."""
    nav = json.load(open(os.path.join(src, 'nav.json'), encoding='utf-8'))
    listed = {n for g in nav['groups'] for n in g['pages']}
    have = {'make-apps': 'MAKE-APPS.md', 'app-api': 'app_api.h'}
    made = [n for n, f in have.items() if os.path.exists(os.path.join(root, 'docs', f))]
    for g in nav['groups']:
        g['pages'] = [n for n in g['pages'] if n not in MADE or n in made]
    new = [n for n in made if n not in listed]
    if new:
        nav['groups'].append({'name': 'Make apps', 'pages': new})
    for g in nav['groups']:
        g['name'] = GROUPS.get(g['name'], g['name'])
    if 'memory-map' not in listed and os.path.exists(os.path.join(src, 'memory-map.md')):
        nav['groups'][0]['pages'].append('memory-map')
    nav['groups'] = [g for g in nav['groups'] if g['pages']]
    return nav


def make_one(out, root, version, versions, apps):
    """One version of the wiki, from the tree at root, into out/. versions: [(name, {page names})], 'main' first."""
    src = os.path.join(root, 'wiki')
    nav = nav_of(src, root)
    main = version == 'main'
    up = '../' if main else '../../../'          # to the site's root
    order, pages = [], {}
    for group in nav['groups']:
        for name in group['pages']:
            order.append(name)

    for name in order:
        path = os.path.join(src, name + '.md')
        if name == 'app-api':                    # tables, made straight to HTML
            body, toc = api_page(root)
            pages[name] = {'title': TITLES[name], 'body': body, 'toc': toc}
            continue
        if name in BUILT_IN:
            text = app_page(name, apps)
        elif name in MADE:
            text = from_docs(name, root, version)
        elif os.path.exists(path):
            text = open(path, encoding='utf-8').read()
        else:
            raise SystemExit('wiki/nav.json lists %s, but wiki/%s.md is missing' % (name, name))
        title, body, toc = convert(text)
        title = APP_PAGES_TITLES.get(name) or TITLES.get(name, title)
        pages[name] = {'title': title, 'body': body, 'toc': toc}

    known = set(order)
    for f in sorted(os.listdir(src)):
        if f.endswith('.md') and f[:-3] not in known and f != 'README.md':
            print('wiki: %s is not in nav.json, left out' % f)

    # a broken picture or a link to a page that is not there never gets published
    files = {fname(n) for n in order}
    for name in order:
        body = pages[name]['body']
        for m in re.finditer(r'<img src="([^"]+)"', body):
            path = m.group(1)
            if '://' not in path and not path.startswith('img/apps/') and not os.path.exists(os.path.join(src, path)):
                raise SystemExit('wiki: %s.md uses %s, which is not there' % (name, path))
        for m in re.finditer(r'<a href="([^"]+)"', body):
            href = m.group(1).split('#')[0]
            if href and '://' not in href and not href.startswith(('#', '..', 'mailto:')) and href not in files:
                raise SystemExit('wiki: %s.md links to %s, which is not a page' % (name, href))

    os.makedirs(out, exist_ok=True)

    for name, group in [(n, g['name']) for g in nav['groups'] for n in g['pages']]:
        pages[name]['group'] = group

    for idx, name in enumerate(order):
        page = pages[name]
        navhtml = []
        for group in nav['groups']:
            navhtml.append('<p class="group">%s</p><ul>' % html.escape(group['name']))
            for n in group['pages']:
                cls = ' class="on"' if n == name else ''
                navhtml.append('<li><a href="%s"%s>%s</a></li>' % (fname(n), cls, html.escape(pages[n]['title'])))
            navhtml.append('</ul>')

        tocb = ''
        if len(page['toc']) >= 3:
            items = ''.join('<li><a href="#%s">%s</a></li>' % (i, html.escape(t)) for i, t in page['toc'])
            tocb = '<nav class="page-toc" aria-label="On this page"><p>On this page</p><ul>%s</ul></nav>' % items

        pager = []
        if idx:
            pager.append('<a class="prev" href="%s"><span>Previous</span>%s</a>'
                         % (fname(order[idx - 1]), html.escape(pages[order[idx - 1]]['title'])))
        if idx + 1 < len(order):
            pager.append('<a class="next" href="%s"><span>Next</span>%s</a>'
                         % (fname(order[idx + 1]), html.escape(pages[order[idx + 1]]['title'])))
        pager = '<nav class="pager">%s</nav>' % ''.join(pager) if pager else ''

        options = []
        for other, has in versions:
            file = fname(name if name in has else 'home')
            if other == version:
                href = file
            elif main:
                href = 'v/%s/%s' % (other, file)
            else:
                href = ('../../%s' if other == 'main' else '../%%s/%s' % file) % (file if other == 'main' else other)
            options.append('<option value="%s"%s>%s</option>' % (href, ' selected' if other == version else '', other))
        picker = '<select id="ver" aria-label="Version of the wiki">%s</select>' % ''.join(options)
        body = page['body'].replace('href="../', 'href="' + up)

        desc = nav.get('descriptions', {}).get(name, nav.get('about', 'The Open UV-5R Mini wiki.'))

        with open(os.path.join(out, fname(name)), 'w', encoding='utf-8', newline='\n') as f:
            head_title = html.escape(page['title']) if name == 'home' else \
                html.escape(page['title']) + ' | Open UV-5R Mini wiki'
            f.write(PAGE.format(title=html.escape(page['title']), head_title=head_title, desc=html.escape(desc),
                                crumb=html.escape(page['group']), nav='\n'.join(navhtml),
                                tocbox=tocb, body=body, pager=pager, repo=REPO, up=up, picker=picker))

    for f in ('wiki.css', 'wiki.js'):
        shutil.copy(os.path.join(ROOT, 'wiki', f), os.path.join(out, f))    # today's: they go with the template
    img = os.path.join(src, 'img')
    if os.path.isdir(img):
        shutil.copytree(img, os.path.join(out, 'img'))
    os.makedirs(os.path.join(out, 'img', 'apps'), exist_ok=True)
    shutil.copy(os.path.join(ROOT, 'wiki', 'img', 'app_channels.png'), os.path.join(out, 'img'))
    for m in apps:
        if m['picture_file']:
            shutil.copy(m['picture_file'][1], os.path.join(out, 'img', 'apps', m['picture_file'][0]))
    open(os.path.join(out, '.nojekyll'), 'w').close()
    return len(order)


def git(*args):
    return subprocess.run(['git'] + list(args), cwd=ROOT, capture_output=True, check=True).stdout


def extract(ref, paths, to):
    with tarfile.open(fileobj=io.BytesIO(git('archive', ref, *paths))) as t:
        for m in t.getmembers():
            if m.isfile():
                dest = os.path.join(to, *m.name.split('/'))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, 'wb') as f:
                    f.write(t.extractfile(m).read())


def releases():
    """[(tag, the commit its wiki is taken from)], newest first: every release with a wiki, and those wiki/versions.json
    names (releases from before the wiki)."""
    named = json.load(open(os.path.join(ROOT, 'wiki', 'versions.json'), encoding='utf-8'))
    try:
        tags = git('tag', '--sort=-v:refname').decode().split()
        out = []
        for tag in tags:
            if tag in named:
                out.append((tag, named[tag]))
            elif git('ls-tree', tag, 'wiki/nav.json').strip():
                out.append((tag, tag))
        return out
    except (OSError, subprocess.CalledProcessError):
        return []                                # a copy without git: main only


def make(out, apps_dir=None, market=None):
    """Write the wiki into out/ (the site's wiki/ folder): main there, each release under out/v/<tag>/. A release is
    built from its own files, with wiki/archive/<tag>/ of today's tree laid over them (a page added or put right since)."""
    apps = load_apps(apps_dir or os.environ.get('UV5R_APPS') or os.path.join(os.path.dirname(ROOT), 'UV-5R-Mini-Apps'),
                     market)
    if os.path.isdir(out):
        shutil.rmtree(out)
    with tempfile.TemporaryDirectory() as tmp:
        trees = [('main', ROOT)]
        for tag, wiki_ref in releases():
            root = os.path.join(tmp, tag)
            extract(wiki_ref, ['wiki'], root)
            extract(tag, ['docs'], root)
            over = os.path.join(ROOT, 'wiki', 'archive', tag)
            if os.path.isdir(over):
                shutil.copytree(over, os.path.join(root, 'wiki'), dirs_exist_ok=True)
            trees.append((tag, root))
        versions = [(v, {n for g in nav_of(os.path.join(r, 'wiki'), r)['groups'] for n in g['pages']}) for v, r in trees]
        count = 0
        for version, root in trees:
            count += make_one(out if version == 'main' else os.path.join(out, 'v', version), root, version, versions, apps)
    return count


def fname(name):
    return 'index.html' if name == 'home' else name + '.html'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--out', default=os.path.join(ROOT, 'build', 'wiki'))
    ap.add_argument('--apps', help='a clone of UV-5R-Mini-Apps (default: UV5R_APPS, or next to this repository)')
    ap.add_argument('--market', help='a built site\'s market/index.json, for each app\'s minimum firmware')
    a = ap.parse_args()
    n = make(a.out, a.apps, a.market)
    print('wiki: %d pages in %s' % (n, a.out))


if __name__ == '__main__':
    main()
