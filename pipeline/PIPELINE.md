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
- `pipeline/workbook/Kami_Database.xlsx` — Ansu's master database workbook (source of `library.json`; rebuild with
  `python3 pipeline/build_library.py`). Research results are added to it every night — never overwrite it with an
  older copy.
- `pipeline/research/<date>.json` — each night's answer research (applied with `kami.py research`).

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
7. **Answer research (like Krillion's answer sheets)** — for each of the 5 questions, find valid answers the game
   would wrongly reject, and wrong tags it would wrongly accept:
   a. `python3 pipeline/kami.py missing 'trait=wears glasses'` (or `anime=Ghost`, or with `;show=...` exactly as the
      question spec) lists the ~400 most popular characters/anime that are NOT accepted yet. Go through it and pick
      every one that genuinely fits (use your own knowledge; when unsure, check a wiki/fandom page).
   b. Do 1–3 web searches per question for lists of fitting answers (e.g. a fandom category page "Characters who wear
      glasses", AniList/MAL tag pages, "list of pirate anime") and add fitting popular answers not yet accepted,
      including ones not in the database at all.
   c. While looking, note clear mistakes in the current pool (a character tagged with a trait that belongs to someone
      else, e.g. Eren "has a moustache" = his father) and add them as "remove" items. Only clear, sourced errors.
   d. Write `pipeline/research/$D.json` (format at the top of `pipeline/research.py`): one item per answer, with
      `"evidence"` = the URL that supports it (or "known canon" for very famous facts) and a short `"note"`.
      Keep it focused: typically 10–60 adds per question, only answers a fan could plausibly type.
   e. `python3 pipeline/kami.py research $D` — applies it to the game right away (rebuilds `site/data/library.json`
      = workbook + all research not yet written into it), adds not-in-database answers to the proposal, and re-checks
      the proposal (must print OK). The workbook itself is updated weekly (Job 2, Sundays), because it is a ~5 MB
      file and git keeps every version.
   f. If research shows a chosen Kami answer is wrong, pick a different one and re-check.
8. Commit and push (`git add -A && git commit -m "Propose questions + answer research for $D" && git push`).
   This updates the answer database on the live site (more accepted answers for every question) but not the day's
   questions (those go live in Job 2).
9. Send Ansu the questions (`python3 pipeline/kami.py show ...` output) plus one line of research results
   (e.g. "Research: 84 answers added, 3 wrong tags fixed"), saying they go live at 12:00 AM LA time; he can reply
   "approve" or ask for changes before 11:50 PM LA.
10. If he replies with changes: edit the proposal, re-run `check`, run research (step 7) for any new question,
    commit and push, and confirm briefly. If he replies after 11:50 PM LA (after Job 2 ran), also run the publish step
    below for that date.

### Loose-tag check (part of step 7, every night)
For each of tomorrow's anime questions, list the 40 most popular accepted titles (`Lib().pool({"anime": TAG})`) and read them
as a fan would. Any title that makes you say "that's not a <topic> anime" goes into `pipeline/tag_fixes.json` under that tag
(exact title, or a prefix ending in `*` for a whole series). Be strict for "Name a <topic> anime" and "about <topic>", lenient
for "with <topic>". Then rerun `kami.py research <date>`; the build applies the file and prints any title it couldn't match.
Never remove the day's Kami answer.

## Job 2 — publish (~11:50 PM LA)
1. `D=$(python3 pipeline/kami.py date +1)`.
2. If `pipeline/proposals/$D.json` is missing or fails `check`, create a valid one yourself (Job 1 steps 2–6; do the
   research step 7 too if there is time before midnight LA, otherwise skip it).
3. `python3 pipeline/kami.py publish $D`.
   **Sundays (LA date) only:** also run `python3 pipeline/kami.py consolidate` — writes the week's research into the
   workbook ("Daily Research" + "Change Log" sheets, trait/tag cells). Then commit and push (`git add -A && git commit -m "Publish questions for $D" && git push`).
   Cloudflare deploys within about a minute; the game switches at 12:00 AM LA.
4. Send Ansu one short line: published, and list the 5 questions.

Never edit `site/` files other than `site/data/schedule.json` and (through `kami.py research` / `build_library.py`)
`site/data/library.json` in these jobs.

## When Ansu sends a new workbook
The master copy is `pipeline/workbook/Kami_Database.xlsx` (he can download it from GitHub). If he edits an older copy:
first run `consolidate` on the repo copy, replace the file with his, then set `pipeline/research/consolidated.txt` to
`0-0-0` and run `consolidate` again — re-applying research is safe ("already accepted" / "nothing to remove"), but if
his copy already has a "Daily Research" sheet, delete its rows first so the log isn't duplicated. Then
`python3 pipeline/build_library.py`, check, commit, push.
