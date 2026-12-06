# Marking helper

Fast hand-marking of ad boundaries on new (held-out) episodes. Standalone tool: it
only reads the pipeline (main, all flags at defaults) and never changes it.

## Use

```bash
# 1. build a review package (audio file, audio URL, or feed URL)
python tools/marking/mark_prep.py path/to/episode.mp3 --out ~/marking/ep1
python tools/marking/mark_prep.py https://example.com/feed.xml --episode 0 --redownload --out ~/marking/ep1   # newest item, 2 downloads
python tools/marking/mark_prep.py ep.mp3 --second ep_other_download.mp3 --out ~/marking/ep1                   # slot diff from two files

# 2. open it:   firefox ~/marking/ep1/index.html     (file:// is fine)
#    or serve:  python ~/marking/ep1/serve.py --port 8765   (HTTP Range support, for the home server)

# 3. after marking press E (export) and convert:
python tools/marking/export_truth.py marking_<id>.json --format generic > truth.json
python tools/marking/export_truth.py marking_<id>.json --format owner_mapped > owner_mapped_<id>.json
```

`mark_prep.py` options: `--episode N` / `--match TEXT` (feed item), `--title`,
`--description-file` (show notes; sponsor names help the detector), `--second` /
`--redownload` (dynamic-insertion slot diff via `slot_align`), `--transcript` (reuse an
existing `transcript.json`), `--compact` (64 kbps mono copy of the audio, much smaller),
`--no-detect` (candidates only, no pipeline proposals). Transcription uses whisper with
2 threads under `flock /tmp/whisper.lock`.

## What the package contains

* `index.html` – the whole review UI (data, waveform and code inline; audio is a sibling file).
* `audio.<ext>` – the audio (hard link to the source when possible).
* `review_data.json` – the same data as plain JSON.
* `serve.py` – tiny static server with Range support.

**Proposals** (from the current pipeline, MP3 restart markers, show-note sponsors, and the
slot diff when two downloads are given) are *suggestions*. **Alternative edge candidates**
are sentence breaks (S), pauses (P), energy silences (Z), MP3 encoder restarts (R) and
chapters (C).

## Review keys (press `?` in the page)

| key | action |
|---|---|
| `←` `→` | nudge the edge by 0.1 s (`Shift` 0.5 s, `,` `.` 0.02 s) |
| `N` / `P` | snap to next / previous candidate |
| `Space` / `B` / `V` / `K` | play across the edge / before / after / stop |
| `Enter` | accept this edge, then the other edge, then the next ad |
| `Tab`, `J` / `L` | switch start/end edge, previous / next ad |
| `X` | reject the proposal (recorded as a rejected proposal) |
| `I` `H` `C` | ad type: inserted / host-read / cross-promo-unsure (required to finish an ad) |
| `1`…`6` | optional edge uncertainty ±0.1 / 0.25 / 0.5 / 1 / 2 / 5 s |
| `-` `=` | zoom waveform |
| `U` / `Ctrl+Z` | undo |
| `E` | export JSON |

Mouse: click the waveform to set the edge; `Shift`+click to just listen; click a word to
put the edge at it; click the top timeline to move the focus point, then **+ Add missed ad**.
Work is autosaved in the browser (localStorage) and can be re-imported from an export.

## Anti-anchoring

The proposal is drawn as a dashed grey marker; your edge is yellow. Until you press Enter,
an edge is shown as *pending, not confirmed*. **Hide suggestion** removes the dashed marker
entirely. The waveform and transcript are always shown, and no ad can be finished without
choosing its type. Rejected proposals and still-pending ones are exported separately, so a
later analysis can tell confirmed edges from untouched suggestions.

## Export format

`marking_<id>.json` has `meta`, `generic` (`{episode: {ads: [[start, end, label]]}}`, the
`eval/groundtruth/owner_partial.json` format that `eval/score_segments.py --gt` loads),
`mapped` (the `eval_work/owner/owner_mapped.json` format `{episode: [{label, kind, owner,
mapped, n_match}]}` plus `ad_type`, `boundary_uncertainty_s: [start, end]`, `edge_confirmed`,
`note`, `source`), `rejected_proposals`, `pending_proposals` and `session`.
`ad_type` maps to `kind`: inserted → `dynamic`, host-read → `host_read`,
cross-promo-unsure → `cross_promo_unsure` (kept in the file; `owner_score2.truth()` only
reads `dynamic`/`host_read`).

Episode ideas (feeds verified by a scan on 2026-12-05): see `SUGGESTED_EPISODES.md`.

## Caveats

* Tested in headless Chrome only (`tests/test_marking_tools.py`, `e2e_check.mjs`). The page uses
  plain DOM, canvas, `<audio>` and localStorage, nothing Firefox-specific, but it has **not** been
  run in Firefox or on a Steam Deck. If audio seeking misbehaves from a `file://` page, use
  `serve.py` (Range support). Use `-`/`=` to change the waveform zoom on a small screen.
* Slot diff is only as good as the two downloads: identical downloads prove nothing about static
  ads, and a same-fill slot never shows up in the diff.
* `mp3_restarts.py` is a tool-local copy of the encoder-restart detector from PR #17.
