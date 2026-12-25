# Setup and deployment

Everything here has a free plan. Limits change, so check each provider's page before you rely on a number.

## What you need to create

| What | Needed for | Where |
|---|---|---|
| Groq API key | Language model | https://console.groq.com/keys |
| Gemini API key | Second model and fallback | https://aistudio.google.com/apikey |
| Supabase project | Hosted database | https://supabase.com/dashboard |
| GitHub repository, public | Code, CI, free Actions minutes | https://github.com/new |
| Render account | Backend | https://dashboard.render.com |
| Vercel account | Dashboard | https://vercel.com/new |

One model key is enough to start. Never paste a key into code, chat or a commit. Do not turn on billing for the Gemini project if you want to stay on its free plan.

## 1. Try a model on your computer

1. Copy `backend/.env.example` to `backend/.env`.
2. Add `GEMINI_API_KEY` or `GROQ_API_KEY`. `OPENROUTER_API_KEY` is an optional backup with a small daily limit.
3. Look at the limits page in your Groq console and Google AI Studio. Compare them with `DEFAULT_LIMITS` in `backend/anvik/llm/router.py` and correct that table if yours are different.
4. Check the keys and model names, from the `backend` folder. This makes one tiny call per model and never shows a key:

```powershell
.venv\Scripts\python -m anvik.doctor
```

5. Run three cases before anything bigger:

```powershell
.venv\Scripts\python -m anvik.evals.run --engine llm --split dev --only cfg-timeout idx-orders bug-coupon --name llm-first-try
```

If a model name no longer exists, change `LLM_FAST_ROUTES` or `LLM_STRONG_ROUTES` in `.env`. The format is `provider:model`, separated by commas.

## 2. Database on Supabase

1. Create a project in the Singapore region, the same one as in `render.yaml`, and save the database password in your password manager.
2. Open **Connect** and copy the **Session pooler** address. The direct address needs IPv6, which Render does not offer.
3. Replace the password placeholder. Encode special characters in the password, for example `@` becomes `%40`.
4. This address is your `DATABASE_URL`.

The app creates its own tables when it starts. It also turns on row level security for each table, because Supabase makes the `public` schema reachable over HTTP. Free Supabase projects pause after a period without use. Open the dashboard to resume one. Neon works with the same setting.

## 3. GitHub

Make this folder, the one with `README.md`, the root of the repository. Check that `.env` is not in the list of files before you commit. CI runs on every push and needs no secret.

For model evals in the cloud, add `GROQ_API_KEY` and `GEMINI_API_KEY` under **Settings > Secrets and variables > Actions**. Then start the **model eval** workflow by hand.

## 4. Backend on Render

1. Choose **New > Blueprint** and select the repository. Render reads `render.yaml`.
2. Enter `DATABASE_URL`, `GROQ_API_KEY`, `GEMINI_API_KEY`, and for now `CORS_ORIGINS=http://localhost:3000`.
3. After the deployment, open `https://YOUR-SERVICE.onrender.com/readyz`. It should answer `{"status":"ready"}`.

A free Render service sleeps when nobody uses it, and the first visit then takes about a minute. The recorded runs on the dashboard work during that time. A run that was active continues after the server wakes up.

## 5. Dashboard on Vercel

1. Import the repository and set **Root Directory** to `web`.
2. Add `NEXT_PUBLIC_API_URL` with the Render address, and `NEXT_PUBLIC_REPO_URL` with the repository address.
3. Deploy. Then set `CORS_ORIGINS` on Render to the exact Vercel address, without a slash at the end.

## 6. Check the live site

- [ ] A recording plays on the home page.
- [ ] A rules engine run starts, waits, and finishes after approval.
- [ ] A language model run does the same.
- [ ] The page of a running incident shows "still private" in a private browser window.
- [ ] The site works on a phone.

## Optional: patches written by a model

On a hosted server the `apply_patch` operation is off. To turn it on:

1. Create a fine-grained GitHub token for this repository only, with **Actions: read and write** and nothing else. Give it a short expiry.
2. On Render set `SANDBOX_MODE=github`, `GITHUB_TOKEN` and `GITHUB_REPO=owner/name`.

Such patches then run in the `sandbox` workflow, which has no secrets and no network. This path is tested with a simulated GitHub, not yet with the real service.

## Optional: read a real app

This works on your own app. It never changes that app.

1. In `backend/.env`, remove the `#` before the `WATCH_` lines and enter your addresses, repository and Render service name. Health and commits already work now.
2. For the log, open your account settings on Render and create an API key for the workspace with **Read** for services, deploys and logs only. Leave environment variables off. Put it in `.env` as `RENDER_API_KEY`.
3. From the `backend` folder:

```powershell
.venv\Scripts\python -m anvik.watch --hours 24
```

Render's documentation does not say if the log API works for free services. If it does not, the report says that the log is not available and does not claim that the app is healthy.

To show the public status on the website, set the same `WATCH_` values on Render.

## Problems

| You see | Do this |
|---|---|
| "The server did not answer" | Open `/healthz` on the backend. If that works, check `CORS_ORIGINS`. |
| "No language model is configured" | Add a key on Render and deploy again |
| Runs end with "No model could answer" | Daily quota is finished or a model name changed. Read the Render log. |
| Database connection fails | Use the session pooler address and encode the password |
| "patches are disabled" | Expected. See the optional section above. |
