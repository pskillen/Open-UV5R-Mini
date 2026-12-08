#!/usr/bin/env python3
"""Make the wiki (wiki/*.md) into the static pages at wiki/ in the built site.

  python web/tools/mkwiki.py [-o build/wiki]

The pages are Markdown, one file each, and wiki/nav.json says which pages there are, what they are
called and how they are grouped in the sidebar. The built pages carry no scripts from other sites and
no build step: mksite.py calls make() so the wiki goes out with the page at /wiki/.

What the Markdown here supports: headings (# is the page title, ## and ### the sections), paragraphs,
lists (nested with two spaces), tables, fenced code, blockquotes, links, images, **bold**, *italic*,
`code`, {{KEY}} for a key cap and [[have]], [[pc]], [[todo]], [[exp]] for a status badge. A link to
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


BLOCK_START = re.compile(r'^(#{2,4}\s|\s*[-*]\s|\s*\d+\.\s|>\s?|\||\s*```|---+\s*$|!\[[^\]]*\]\([^)]+\)\s*$)')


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

    head = read('docs', 'app_api.h')              # the interface, a section for each header it was taken from
    parts = re.split(r'^/\* (?:----|====) (.*?) (?:----|====) \*/\n', head, flags=re.M)
    out = ['# The app interface', '',
           'Everything an app can use. This page is made from `docs/app_api.h`, which `tools/mkappapi.py` generates '
           'from the firmware\'s headers. [Make your own app](make-apps.md) is the guide.', '',
           'A system function marked `frozen` is kept for apps that already call it. Do not use it in a new app.']
    for title, body in zip(parts[1::2], parts[2::2]):
        title = re.sub(r'^\d\. ', '', title)
        out += ['', '## %s' % title]
        if body.strip():
            out += ['', '```c', body.strip('\n'), '```']
    return '\n'.join(out) + '\n'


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
    if 'memory-map' not in listed and os.path.exists(os.path.join(src, 'memory-map.md')):
        nav['groups'][0]['pages'].append('memory-map')
    nav['groups'] = [g for g in nav['groups'] if g['pages']]
    return nav


def make_one(out, root, version, versions):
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
        if name in MADE:
            text = from_docs(name, root, version)
        elif os.path.exists(path):
            text = open(path, encoding='utf-8').read()
        else:
            raise SystemExit('wiki/nav.json lists %s, but wiki/%s.md is missing' % (name, name))
        title, body, toc = convert(text)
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
            if '://' not in path and not os.path.exists(os.path.join(src, path)):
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


def make(out):
    """Write the wiki into out/ (the site's wiki/ folder): main there, each release under out/v/<tag>/. A release is
    built from its own files, with wiki/archive/<tag>/ of today's tree laid over them (a page added or put right since)."""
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
            count += make_one(out if version == 'main' else os.path.join(out, 'v', version), root, version, versions)
    return count


def fname(name):
    return 'index.html' if name == 'home' else name + '.html'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-o', '--out', default=os.path.join(ROOT, 'build', 'wiki'))
    a = ap.parse_args()
    n = make(a.out)
    print('wiki: %d pages in %s' % (n, a.out))


if __name__ == '__main__':
    main()
