"""Render a self-contained offline HTML decision atlas from ADR-INDEX.json (TASK-251).

Stdlib only, no server and no CDN: one file an architecture team can open in a
browser or attach to a review. Deterministic by construction: the same index and
ADR files produce byte-identical HTML.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Dict, List

HISTORICAL = {"superseded", "deprecated", "rejected", "retired"}

_CSS = """
:root { color-scheme: light dark; }
body { font: 15px/1.5 system-ui, sans-serif; margin: 0 auto; max-width: 1100px; padding: 1rem 1.5rem 4rem; }
h1, h2 { line-height: 1.2; }
.controls { display: flex; gap: 1rem; align-items: center; margin: 1rem 0 2rem; flex-wrap: wrap; }
input[type=search] { flex: 1 1 20rem; padding: .6rem .75rem; font: inherit; }
.badge { display: inline-block; border-radius: 999px; padding: .05rem .6rem; font-size: .8rem; font-weight: 600; }
.status-accepted { background: #d9f2e3; color: #11512d; }
.status-proposed { background: #e8e2f7; color: #3d2a73; }
.status-historical { background: #ececec; color: #555; }
table { border-collapse: collapse; width: 100%; margin-bottom: 2rem; }
th, td { text-align: left; padding: .4rem .6rem; border-bottom: 1px solid #d8d8d8; vertical-align: top; }
.adr { border: 1px solid #d8d8d8; border-radius: 6px; padding: .75rem 1rem; margin: .75rem 0; }
.adr.historical { opacity: .75; border-style: dashed; }
.adr pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: .85rem; }
.meta { color: #666; font-size: .85rem; }
"""

_JS = """
const search = document.getElementById('search');
const rows = Array.from(document.querySelectorAll('.adr'));
const empty = document.getElementById('empty');
search.addEventListener('input', () => {
  const q = search.value.trim().toLowerCase();
  let shown = 0;
  for (const row of rows) {
    const hit = !q || row.dataset.search.includes(q);
    row.hidden = !hit;
    if (hit) shown++;
  }
  empty.hidden = shown !== 0;
});
"""


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _status_class(status: str) -> str:
    lowered = status.casefold()
    if lowered in HISTORICAL:
        return "status-historical"
    if lowered == "accepted":
        return "status-accepted"
    return "status-proposed"


def _read_texts(adr_dir: Path, adrs: List[Dict]) -> Dict[str, str]:
    texts: Dict[str, str] = {}
    for adr in adrs:
        name = str(adr.get("path") or "")
        candidate = adr_dir / name
        try:
            texts[str(adr.get("id"))] = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            texts[str(adr.get("id"))] = ""
    return texts


def _payload(index: Dict, adr_dir: Path) -> Dict:
    adrs = sorted(
        (adr for adr in index.get("adrs", []) if isinstance(adr, dict)),
        key=lambda item: (str(item.get("date") or ""), str(item.get("id") or "")),
    )
    relationships = sorted(
        (rel for rel in index.get("relationships", []) if isinstance(rel, dict)),
        key=lambda item: (str(item.get("source") or ""), str(item.get("target") or ""), str(item.get("type") or "")),
    )
    texts = _read_texts(adr_dir, adrs)
    return {"adrs": adrs, "relationships": relationships, "texts": texts}


def render(index: Dict, adr_dir: Path) -> str:
    data = _payload(index, adr_dir)
    adrs = data["adrs"]
    relationships = data["relationships"]
    texts = data["texts"]

    superseded = [
        rel for rel in relationships if rel.get("type") == "superseded-by" and rel.get("resolved")
    ]
    chain_lines = [
        f"<li><strong>{_esc(rel['source'])}</strong> &rarr; {_esc(rel['target'])}</li>"
        for rel in superseded
    ] or ["<li>No supersession relationships recorded.</li>"]

    timeline_rows = [
        f"<tr><td>{_esc(adr.get('date') or '')}</td><td>{_esc(adr.get('id') or '')}</td>"
        f"<td><span class=\"badge {_status_class(str(adr.get('status') or ''))}\">"
        f"{_esc(adr.get('status') or '')}</span></td><td>{_esc(adr.get('title') or '')}</td></tr>"
        for adr in adrs
    ]
    relation_rows = [
        f"<tr><td>{_esc(rel.get('source') or '')}</td><td>{_esc(rel.get('type') or '')}</td>"
        f"<td>{_esc(rel.get('target') or '')}</td>"
        f"<td>{'resolved' if rel.get('resolved') else 'dangling'}</td></tr>"
        for rel in relationships
    ] or ['<tr><td colspan="4">No relationships recorded.</td></tr>']

    cards = []
    for adr in adrs:
        adr_id = str(adr.get("id") or "")
        status = str(adr.get("status") or "")
        historical = status.casefold() in HISTORICAL
        search_text = " ".join([
            adr_id,
            str(adr.get("title") or ""),
            status,
            " ".join(str(topic) for topic in adr.get("topics") or []),
        ]).casefold()
        text = texts.get(adr_id, "")
        cards.append(
            f'<article class="adr{" historical" if historical else ""}" '
            f'id="{_esc(adr_id)}" data-search="{_esc(search_text)}">'
            f'<h3>{_esc(adr_id)} &mdash; {_esc(adr.get("title") or "")} '
            f'<span class="badge {_status_class(status)}">{_esc(status)}</span>'
            f'{" <em>(historical)</em>" if historical else ""}</h3>'
            f'<p class="meta">{_esc(adr.get("date") or "")} · '
            f'{_esc(adr.get("decision_summary") or "")}</p>'
            f'<details><summary>Full text</summary><pre>{_esc(text)}</pre></details>'
            f'</article>'
        )

    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>ADR Kit decision atlas</title>",
        f"<style>{_CSS}</style>",
        "</head>",
        "<body>",
        "<h1>ADR Kit decision atlas</h1>",
        '<p class="meta">Generated from ADR-INDEX.json and the ADR files. Offline, self-contained, deterministic.</p>',
        "<h2>Timeline</h2>",
        "<table><thead><tr><th>Date</th><th>ADR</th><th>Status</th><th>Title</th></tr></thead><tbody>",
        *timeline_rows,
        "</tbody></table>",
        "<h2>Supersession chains</h2>",
        "<ul>",
        *chain_lines,
        "</ul>",
        "<h2>Relationships</h2>",
        "<table><thead><tr><th>Source</th><th>Type</th><th>Target</th><th>State</th></tr></thead><tbody>",
        *relation_rows,
        "</tbody></table>",
        "<h2>Decisions</h2>",
        '<div class="controls"><input id="search" type="search" placeholder="Search id, title, topic, status"></div>',
        '<p id="empty" hidden>No decisions match that search.</p>',
        *cards,
        f"<script>{_JS}</script>",
        "</body>",
        "</html>",
        "",
    ])


def build(index_path: Path, output: Path, adr_dir: Path | None = None) -> bool:
    """Write the atlas; returns True when the output changed."""
    index = json.loads(index_path.read_text(encoding="utf-8"))
    rendered = render(index, adr_dir or index_path.parent)
    if output.is_file() and output.read_text(encoding="utf-8") == rendered:
        return False
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(rendered, encoding="utf-8", newline="\n")
    return True
