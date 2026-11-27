# Ski trip agent plan

Planned Nov 27, 2026. Build it in Cursor. Attach this file to Cursor's chat at the start of each session.

**Budget rule (his words, Nov 27, 2026): "I'm not going to pay for API credits."** Every model in this plan is free: Google's Gemini free tier for the live app, and for the comparison, Claude on Anthropic's one time signup credit, OpenAI models through GitHub Models, and a local model on your Mac through Ollama.

## Goal

Add an "Ask" box to the Ski Trip Ranker. A skier types a question like "Which January weekend has the best snow for under $600 on Ikon Base?" and an agent answers by calling the ranker's own functions. Your ski group uses it, you learn from what they ask, and an eval compares Gemini, Claude, OpenAI, and a local model.

Skills it earns: LLM, Claude API, OpenAI, Cursor, MCP, and evals. It also earns the two PM skills you have no proof for yet: user research (real people using it) and product strategy (deciding what to build next from what they did).

How to describe the OpenAI part honestly: you used OpenAI's models and its `openai` Python package, served free through GitHub Models. List it as OpenAI, and say "through GitHub Models" if an interviewer asks.

## Done when

- Your ski group has used the live app, and you've read every question they asked.
- The eval has 20 questions, including real ones that failed, and the README compares the models.
- A one page note says who used it, for what, and what you'd build next and cut.
- You can explain the agent loop and one eval case for 5 minutes without notes.

## Rules for every session

- Read each diff Cursor proposes and say what each changed line does before you accept it.
- The agent never does the math. Scores, filters, and pass rules come from `ranker.py` through the tools. The model only picks tools and writes the answer.
- API keys go in `.env` only (already in `.gitignore`). Never paste a key into Cursor's chat.
- Stay on free tiers. If any service asks for a card, stop and pick another route.

## Before Dec 10: build it and get it to your ski group

### Session 0: setup (30 minutes)

1. Open this folder in Cursor. Commit or set aside the open README edit, then make a branch: `git checkout -b agent`.
2. Copy `GEMINI_API_KEY` from the data question agent's `.env` into this folder's `.env`. It's the free tier key you already use.
3. Install Google's SDK in `.venv` (`pip install google-genai`) and add it to `requirements.txt`.
4. Leave `summary.py` alone. Claude's pick only runs with a paid key, so the page already skips it without one.

### Session 1: tools and frozen data (1.5 hours)

- `upcoming_weekends()` uses today's date, so answers change every day. Add a `today` parameter to it and to `rank_trips()`. Leave the default as the real today, so the app works as before.
- Add `snapshot.py`: it saves today's `fetch_weather()` result to `evals/snapshot_<date>.csv`. The eval runs on this frozen copy so its right answers never move.
- Add `tools.py` with three read only tools that return small tables:
  - `rank_trips`: pass, travel mode, weekends, max cost, max travel hours, how many rows.
  - `resort_forecast`: one resort's days between two dates.
  - `list_resorts`: resort facts (pass, Ikon Base, opening date, travel, cost).
- Write the first test (week 10 of the learn to build plan): run `rank_trips` on the snapshot and check the top resort.

### Session 2: the agent (1.5 hours)

- Add `agent.py`: a tool use loop on `gemini-3.5-flash-lite` (the free model with the largest daily limit) with the three tools. The data question agent's `agent.py` already has this loop, including the free tier's rate limit retries, so have Cursor copy that pattern.
- System prompt rules: answer only from tool results; say plainly when the data can't answer (lift tickets, lodging, crowds); call a weekend more than 7 days out a rough guess; keep answers to two or three sentences.
- A failed tool call goes back to the model with the error, so it can fix its own call.
- Log every question to `logs/questions.jsonl`: time, question, tools called, answer, tokens, seconds.
- Run it from the command line: `python agent.py "your question"`.

### Session 3: first eval (1.5 hours)

- Write 12 questions against one snapshot. Code computes each right answer from `rank_trips` on that snapshot; never type an answer by hand.
- Cover each kind: best pick, filters (pass, cost, drive only), one resort's forecast, a comparison of two resorts, an Ikon Base blackout weekend (expect "not allowed"), and two the data can't answer (expect a plain "I don't know").
- The grader checks that the expected resort or number appears in the answer, and that every number in the answer appears in the tool results.
- Pause a few seconds between questions to stay under the free tier's per minute limit. A full run may use most of a day's free requests, so run it once a day.
- Run it, then fix the prompt or tools until most pass. Save each run's results.

### Session 4: Ask tab and deploy (1.5 hours)

- Add an "Ask" tab to `app.py` with the question box and the answer.
- Add a daily question cap that stays under the free tier's daily limit, and an optional password. When the cap is hit, the tab says "Out of questions for today" instead of an error.
- Add one line under the box: questions go to Google's free Gemini tier, so don't type anything private. Google may use free tier prompts to improve its products.
- Streamlit Community Cloud can wipe local files when the app restarts, so `logs/questions.jsonl` would not survive there. Write the live app's question log to a free Google Sheet instead, and keep the local file for runs on your Mac.
- Push to GitHub and deploy on Streamlit Community Cloud (free), with the Gemini key and the Sheet's credentials in its secrets.
- Send the link to your ski group, for conditions questions on the Dec 12 to 16 trip and for later weekends.

## After the trip: learn, compare, ship

### Session 5: learn from users (1 hour)

- Read the question log. List what people asked, what failed, and what nobody asked.
- Add the real questions that failed to the eval, up to 20 in total.
- Write the one page note: who used it, for what, what you'd build next, and what you'd cut. This is your product strategy proof.

### Session 6: four models (2.5 hours)

Set up the free access first, at the start of this session, not earlier:

- **Claude:** make an account at platform.claude.com to claim the signup credit (about $5 by other sites' reports; Anthropic doesn't publish the amount, and it may expire about 14 days after you claim it). It needs phone verification but no card. Never add a card. Put `ANTHROPIC_API_KEY` in `.env`. Use `claude-haiku-5-5` (about a tenth of a cent per question) for the main runs. Add one run on `claude-opus-5-5` (about 5 to 10 cents per question) only if the credit balance in the Console still allows it.
- **OpenAI:** make a GitHub personal access token with the Models permission and put it in `.env` as `GITHUB_TOKEN`. Use `openai/gpt-4.1-mini` through GitHub Models' OpenAI compatible endpoint with the `openai` Python package. Check GitHub's docs for the current endpoint and model list. Limits: about 150 requests a day and 8,000 input tokens per request, so keep tool results short.
- **Local:** install Ollama (free) and download one small open model that supports tool calls, about 5 GB. Your Mac (M4, 16 GB memory, 43 GB free disk) can run that size. It uses the same `openai` package, pointed at Ollama.

Then compare:

- Put each model behind one provider switch: Gemini Flash Lite, Claude, OpenAI, and the local model.
- Claude can't be forced to call a tool on its last turn (on current models that returns an error), so steer it from the prompt instead.
- Run the 20 question eval twice on each. With 20 questions, one question is 5 points, so one run can mislead. Spread runs across days if a free daily limit runs out.
- Make a table of score, seconds per answer, and what the model would cost at paid prices. Only Gemini is free with no expiry and can run on Streamlit, so it likely stays the live model. Write down what you'd switch to if you had a budget, and why.

### Session 7: MCP server and ship (1 hour)

- Add `mcp_server.py` with the same three tools, copying the pattern from the data question agent's `mcp_server.py`, so Claude Desktop, Claude Code, or Cursor can ask the ranker.
- Merge the branch, put the model table in the README, and screenshot it for the LinkedIn post. The post covers the build and what users taught you, not the career change.
- Update skills.md and projects.md in the career log.

## Public launch: January 2027

Added Nov 27, 2026. The goal is outside users, which is the strongest proof for product PM roles. January and February are peak ski season, so launch right after session 7.

### Session 8: get ready (2 hours)

- **Pick the audience and a target.** Launch for skiers in the Triangle and the Southeast, where the Raleigh travel numbers are right. Write down one target before launch, for example 50 visitors in the first month, so you can say later whether you hit it.
- **Say who it's for on the page.** One line under the title: built for skiers starting from Raleigh; travel times and costs start there.
- **Usage count** (from the backlog). Count page visits and Ask questions per day, with no names or personal data. Store the counts in the same Google Sheet as the question log.
- **Feedback box** (from the backlog). A short text box ("What would make this more useful?") that saves to the same Sheet, with the date and the page settings. No name or email required.
- **Protect the free limits.** Check that the Ask tab's daily cap and its "Out of questions for today" message work. The ranker itself has no AI cost, so it keeps working when the cap is hit.
- **Keep it free and ad free.** Open Meteo's free API is for non commercial use.

### Session 9: launch (1 hour)

- Write a short post: what it does, who it's for, the link, one screenshot, and a request for feedback.
- Post it yourself where Southeast skiers already talk: East Coast ski forums, a Raleigh or Triangle ski club, and friends who ski. Read each place's rules on self promotion first.
- The LinkedIn post can link to it too. It covers the build and what users taught you, not the career change.

### Every week for 4 weeks (30 minutes a week)

- Read the usage counts, the feedback, and the question log.
- Pick one change, ship it, and note it in a short changelog in the README with the date and the reason ("3 people asked for X").
- Track four numbers each week: visits, Ask questions, feedback entries, and Ask answers that failed.

### Session 10: launch review (1 hour)

- Write one page: who came, what they did, what you changed and why, and whether you hit your target.
- Decide what's next, from the data: other home cities (if people outside Raleigh asked), a JavaScript rewrite (if people left because the app sleeps or looks rough), or a paid model (if the free cap ran out often).
- Turn it into one interview story and one resume bullet, and update skills.md, projects.md, and wins.md in the career log.

## Backlog

Empty. The usage count and feedback box moved into session 8 of the public launch.

## Time and cost

About 11.5 hours through session 7, plus about 6 hours for the public launch (sessions 8 to 10 and the weekly reviews), so about 17.5 hours in all (estimate). Sessions 0 to 4 are about 6.5 hours, so the app reaches your ski group by Dec 10 at your 5 hours a week if you start this weekend.

Money: $0. Gemini free tier, Anthropic's signup credit, GitHub Models, Ollama, Streamlit Community Cloud, and GitHub are all free. Two eval runs on Claude Haiku use well under a dollar of the credit (estimate). Cursor's free plan limits how many agent requests you get; check its current limits before you start, and if you run out, finish that session in Claude Code.
