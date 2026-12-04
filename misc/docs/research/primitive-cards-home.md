# Where primitive cards live: the new-package gate's record

*2026-12-04. A new-package gate (fleet first, then third-party candidates, then a verdict) run before building the card tool. Kept so the next gate for a similar capability starts from it.*

```
verdict: extend opsward
why: opsward already diagnoses, generates and maintains skills, subagents and hooks; subagents.py
     renders a generated artifact with a source-hash marker and classifies in-sync / stale. Cards
     are a new artifact class in that domain and need no new dependency.
home: opsward/cards.py (find, validate, fingerprint, check, ack) and opsward/svgcard.py (text layout,
      light/dark style, the drawing), CLI `opsward cards ls|check|render|ack`.
fleet:
  opsward - extend - subagents.py (source-hash marker, twin_status), scan.py, fleet.py
  a document publisher - compose - publish/replace by id and lookup by metadata already exist; the
      adapter that publishes cards stays with its owner, not in opsward
  a link-resolver seam in a session dashboard - compose - a "primitive name -> card link" resolver
  toolery - compose (optional) - harvests skills and agents into a catalog; could list primitives
      without a card. Name clash to avoid: toolery.Card is its catalog record
  skill - not a home - centred on SKILL.md install and search; subagents and hooks are outside it
  a private repo of skills - not a home for the tool (public packages cannot depend on it); the
      right place for that repo's own card.json files
candidates:
  svg.py     | MIT | 0 deps | pure | 15 kB  | partial (no text layout)   | study
  drawsvg    | MIT | 0 deps | pure | 45 kB  | partial (no width wrap)    | avoid
  svgwrite   | MIT | 0 deps | pure | 67 kB  | partial; repo archived     | avoid
  fonttools  | MIT | 0 deps | pure | 1.3 MB | overkill at run time       | study (dev-time width table)
  pillow     | MIT-CMU | 0 deps | native | 5.6 MB | overkill               | avoid
  jinja2     | BSD | 1 dep  | pure | 135 kB | overkill for one template  | avoid
  satori (npm) | MPL-2.0 | 11 deps | 27 MB | overkill (HTML to SVG)     | avoid
fleet searches for the drawing layer (no fleet package draws SVG or lays out text):
  ir discover packages "generate svg diagram from yaml spec" -> ij, kroki (a diagram-as-text service)
  ir discover packages "infographic card render html" -> nw, idrop (unrelated)
  ir discover skills "diagram svg render from spec" -> loomun-render, shaping-dev-imaging, cutan-style (media renderers)
  rg for hand-rolled text measuring -> three ad hoc copies outside packages (an app-icon script, a book figure kit, a lyric-video scene)
decision on layout: f-string SVG plus a committed per-character width table (measured once in a
  browser), so wrapping at run time is stdlib only.
```
