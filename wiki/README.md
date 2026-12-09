# The wiki

The handbook for the firmware: the radio's interface, its menu, its features and its apps. It is plain
Markdown in this folder, built into static pages by `web/tools/mkwiki.py`, and published with the rest of
the site at `/wiki/`. It is not the repository's built-in wiki, so the pages are versioned with the code
and reviewed in the same pull requests.

## Writing a page

1. Write `<name>.md` here, starting with a `# Title` line. That line is the page's title and the name in
   the sidebar.
2. Add `<name>` to a group in `nav.json`. The order there is the sidebar's order and the previous and
   next links.
3. Put screenshots in `img/` and write them as `![what it shows](img/name.png)`. An image alone on its
   line becomes a figure with the alt text as its caption.
4. Build and look: `python web/tools/mkwiki.py -o build/wiki`, then open `build/wiki/index.html`.

The builder stops on a page that `nav.json` lists but does not exist, on an image it cannot find, and on
a link to a page that is not there.

## What the Markdown supports

| Written | Shown as |
| --- | --- |
| `# Title` | the page's title, once, at the top |
| `## Section` and `### Part` | sections, with an id for links |
| `- item` and `1. item` | lists, nested with two spaces |
| `\| a \| b \|` with a dashes row under it | a table |
| a fenced block of three backticks | code |
| `> text` | a note; start it with Warn or Note to colour it |
| `**bold**`, `*italic*`, `` `code` `` | as written |
| `[text](page.md)` | a link; a `.md` link becomes `.html`, and `home.md` is `index.html` |
| `{{MENU}}` | a key cap: <kbd>MENU</kbd> |
| `[[have]]`, `[[pc]]`, `[[todo]]`, `[[exp]]` | a status badge |

## The rules of the writing

- Short sentences, plain English, no em dashes and no rhetorical flourishes. Say what happened and what
  to do.
- Say what was tested and how. "On a radio" means a person tried it on one. Do not write it otherwise.
- One subject per page, and facts from the repository docs rather than from memory. The sources are
  `docs/RADIO.md` for the interface, `docs/ROADMAP.md` for the state, `docs/K5-FEATURES.md` for what the
  other firmwares do, and `src/app/app.c` for the menu's item order and values.
- Screenshots come from the firmware's own screen code, `python tests/ui_preview.py --screenshots`.

## Publishing

`web/tools/mksite.py` calls the builder, so every Pages run publishes the wiki with the page. Nothing
else is needed, and nothing here is generated: the HTML is built each time.

## Pages made from other files

Do not add `make-apps.md` or `app-api.md` here. The first is `docs/MAKE-APPS.md`. The second is made from
`docs/app_api.h`, which `python tools/mkappapi.py` writes from the headers (`make check` fails when it is stale).

## Versions

The wiki at `/wiki/` is `main`. Each release also has its own copy at `/wiki/v/<tag>/`, built from the files of its
tag, so a release needs no extra step. To add or correct a page of a release after it is out, put the file in
`wiki/archive/<tag>/`. `wiki/versions.json` names releases from before the wiki and the commit their pages come from.

## App pages

`apps-*.md` are not files here. They are made from the manifests of UV-5R-Mini-Apps when the site is built, and are the
same under every firmware version. To change what a page says about an app, change the app's `manifest.json`.
`wiki/apps.md` is the overview; its index of apps is added at build time.
