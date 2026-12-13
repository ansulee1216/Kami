# Kami

The daily anime ascent.

- `site/` — the website (this is what Cloudflare Pages serves; build output directory = `site`, no build command)
- `pipeline/` — daily question pipeline; see `pipeline/PIPELINE.md`

To turn on ads after AdSense approval, edit the `window.KAMI_ADS={...}` line near the top of `site/index.html`.
