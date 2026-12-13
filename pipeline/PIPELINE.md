# Kami daily-question pipeline

Kami is a daily anime trivia game. Each LA-time (America/Los_Angeles) day it shows 5 "scenes" (questions).
Players name any valid answer; less popular answers score higher. The site is in `site/` and deploys
automatically (Cloudflare Pages) whenever `main` is pushed. Only `site/` is served to the public;
`pipeline/` is private working space.

The owner is Ansu. He approves questions from his phone. Keep messages to him short and plain.

## Files
- `site/data/library.json` — anime + character library (answers, tags, traits, popularity order).
- `site/data/schedule.json` — `{date: [scenes]}`; the game uses today's entry, else its own rotation. Past days are kept
  on purpose (the game's "Dive More" practice mode replays them) — never delete old dates.
- `pipeline/question_bank.json` — the question types to choose from.
- `pipeline/proposals/<date>.json` — the proposed scenes for a date (date keys like `2026-12-14`, no zero padding).
- `pipeline/history.json` — questions already published (for the 30-day no-repeat rule).
- `pipeline/kami.py` — toolkit; run `python3 pipeline/kami.py` for usage.

## Job 1 — propose tomorrow (~9:40 PM LA)
1. `D=$(python3 pipeline/kami.py date +1)` — tomorrow's LA date.
2. `python3 pipeline/kami.py bank` — see question types and answer counts.
3. Pick 5 questions: **3 or 4 anime questions and 1 or 2 character questions** (vary it day to day).
   - Skip anything used in the last 30 days and anything with fewer than 20 valid answers.
   - Mix it up: don't pick two questions that overlap heavily (e.g. "ghosts" and "horror" on the same day).
   - You may write a new question in the same format if it uses an existing tag/trait and passes `check`
     (character questions can combine traits, e.g. `"trait":["fire powers","ice powers"]`).
     A character question may also add `"show":["Magic"]` to accept anyone from an anime with that tag
     (the "uses magic" question does this, since trait tags alone miss many mages).
4. For each, choose a **Kami answer** with `python3 pipeline/kami.py kami anime=Ghost` (or `trait="wears glasses"`; see `python3 pipeline/kami.py traits` for all 429 traits).
   Pick a deep cut that a dedicated fan could plausibly know and that clearly fits the question,
   not just the single most obscure entry. Use your own knowledge to make sure it really fits.
5. Write `pipeline/proposals/$D.json`, e.g.
   `[{"q":"Name an anime with ghosts","anime":"Ghost","kami":["Yami Shibai","2013 · TV SHORT"]}, {"q":"Name a character who wears glasses","trait":["wears glasses"],"kami":["Shinpachi Shimura","Gintama"]}, ...]`
6. `python3 pipeline/kami.py check pipeline/proposals/$D.json` must print OK. Fix and repeat if not.
7. Commit and push (`git add pipeline && git commit -m "Propose questions for $D" && git push`).
   This does NOT change the live site.
8. Send Ansu the questions (`python3 pipeline/kami.py show ...` output), saying they go live at
   12:00 AM LA time; he can reply "approve" or ask for changes before 11:50 PM LA.
9. If he replies with changes: edit the proposal, re-run `check`, commit and push, and confirm briefly.
   If he replies after 11:50 PM LA (after Job 2 ran), also run the publish step below for that date.

## Job 2 — publish (~11:50 PM LA)
1. `D=$(python3 pipeline/kami.py date +1)`.
2. If `pipeline/proposals/$D.json` is missing or fails `check`, create a valid one yourself (Job 1 steps 2–6).
3. `python3 pipeline/kami.py publish $D`, then commit and push (`git add -A && git commit -m "Publish questions for $D" && git push`).
   Cloudflare deploys within about a minute; the game switches at 12:00 AM LA.
4. Send Ansu one short line: published, and list the 5 questions.

Never edit `site/` files other than `site/data/schedule.json` in these jobs.
