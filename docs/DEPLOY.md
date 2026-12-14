# Deploying PH Takeoff (free tiers)

PH Takeoff deploys as two parts:

| Part | Host | What runs there |
|------|------|-----------------|
| API (`backend/`) | [Render](https://render.com), free web service | FastAPI + Uvicorn, Python 3.12 |
| Web app (`frontend/`) | [Vercel](https://vercel.com), free Hobby plan | Static Vite build of the React app |

The two parts need each other's URLs, so deploy them in this order:

1. Deploy the **API on Render** and note its URL.
2. Deploy the **frontend on Vercel**, with `VITE_API_URL` set to the Render URL.
3. Set **`ALLOWED_ORIGINS` on Render** to the Vercel URL.

The API is stateless: it stores nothing between requests, so Render's free
tier can sleep or restart without losing data.

Before you start, you need:

- the repository pushed to GitHub (e.g. `https://github.com/seb-nguyen/ph-takeoff`)
- a Render account and a Vercel account (both can sign in with GitHub)

---

## 1. API on Render

### Option A: Blueprint (uses `render.yaml`)

The repository's [`render.yaml`](../render.yaml) describes the service: free
plan, root directory `backend`, Python 3.12.10, health check `/api/health`.

1. In the Render Dashboard, click **New → Blueprint**.
2. Connect your GitHub account if asked, then select the `ph-takeoff` repository.
3. Render reads `render.yaml` and shows one web service, `ph-takeoff-api`.
4. Render asks for a value for `ALLOWED_ORIGINS`. You don't have the Vercel
   URL yet, so leave it empty for now. An empty value allows every origin,
   and step 3 sets the real value.
5. Click **Deploy Blueprint** (older dashboards label it **Apply**) and wait
   for the first build. It takes a few minutes.

### Option B: Manual web service

1. In the Render Dashboard, click **New → Web Service** and select the repository.
2. Fill in:

   | Field | Value |
   |-------|-------|
   | Name | `ph-takeoff-api` (any name works; it becomes part of the URL) |
   | Language / Runtime | Python 3 |
   | Branch | `main` |
   | Root Directory | `backend` |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
   | Instance Type | Free |

3. Under **Environment Variables**, add:

   | Key | Value |
   |-----|-------|
   | `PYTHON_VERSION` | `3.12.10` |
   | `ALLOWED_ORIGINS` | leave empty for now (set in step 3) |

4. Optional, under **Advanced**: set **Health Check Path** to `/api/health`.
5. Click **Create Web Service**.

### Check the API

Your service URL looks like `https://ph-takeoff-api.onrender.com`. Render
adds a suffix if the name is taken. Open:

```
https://<your-service>.onrender.com/api/health
```

It should return `{"status":"ok"}`. To check the bundled samples, open
`/api/samples`, which should list the sample DXF files.

---

## 2. Frontend on Vercel

1. In the Vercel dashboard, click **Add New… → Project** and import the
   `ph-takeoff` repository.
2. Configure the project:

   | Field | Value |
   |-------|-------|
   | Root Directory | `frontend` (click **Edit** next to the field) |
   | Framework Preset | Vite (usually detected automatically) |
   | Build Command | `npm run build` |
   | Output Directory | `dist` |
   | Install Command | `npm install` (default) |

3. Under **Environment Variables**, add:

   | Key | Value |
   |-----|-------|
   | `VITE_API_URL` | your Render URL, e.g. `https://ph-takeoff-api.onrender.com`. Use `https`, with **no trailing slash** and no `/api`. |

4. Click **Deploy**. Your site URL looks like `https://ph-takeoff.vercel.app`.

**Vite bakes `VITE_API_URL` into the JavaScript at build time.** If you add
or change the variable after a deploy, it has no effect until you rebuild:
go to **Deployments**, open the latest one, choose **⋯ → Redeploy**, and
leave the build cache off.

---

## 3. Allow the frontend's origin on Render

1. In Render, open the `ph-takeoff-api` service and go to **Environment**.
2. Set `ALLOWED_ORIGINS` to your Vercel URL, for example:

   ```
   https://ph-takeoff.vercel.app
   ```

   Use the exact origin: scheme and host only, with no trailing slash and no
   path. Separate multiple origins with commas. For example, to also allow a
   local frontend:

   ```
   https://ph-takeoff.vercel.app,http://localhost:5173
   ```

3. Save. Render restarts the service with the new value.

Vercel preview deployments have their own URLs, such as
`https://ph-takeoff-git-branch-you.vercel.app`. They are blocked by CORS
unless you add them to `ALLOWED_ORIGINS`.

---

## 4. Verify end to end

1. Open `https://<your-service>.onrender.com/api/health` and wait for
   `{"status":"ok"}`. This also wakes the service if it was asleep.
2. Open the Vercel site, load a sample, run the estimate, and download the
   Excel file.
3. In the browser's DevTools **Network** tab, API calls should go to
   `https://<your-service>.onrender.com/api/...`. If they go to
   `https://<your-site>.vercel.app/api/...`, see the troubleshooting table
   below.

---

## Free-tier behavior

- **Cold starts.** Render's free web services sleep after about 15 minutes
  without traffic. The next request wakes the service, which takes roughly
  **30–60 seconds**. The first upload or estimate after a quiet period is
  slow; later ones are fast. Before a demo, open `/api/health` to wake the
  service.
- **Nothing is lost on sleep.** The browser keeps the uploaded file and
  sends it again with every estimate and export.
- **Upload limit.** The API rejects DXF files over 20 MB (HTTP 413).

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Browser console shows *"blocked by CORS policy: No 'Access-Control-Allow-Origin' header"* | `ALLOWED_ORIGINS` on Render doesn't exactly match the site's origin. Common mismatches are a trailing slash, `http` vs `https`, or a preview URL. | Set it to the exact origin shown in the browser's address bar (no trailing slash) and save. |
| CORS error, but `ALLOWED_ORIGINS` looks right | The API crashed or is still waking up. Platform error pages have no CORS headers, so the browser reports them as CORS errors. | Check the service's **Logs** in Render. Open `/api/health`, wait for it to respond, then retry. |
| API calls go to `https://<site>.vercel.app/api/...` and return **404** (or HTML, giving a *"Unexpected token '<'"* JSON error) | `VITE_API_URL` was not set when the frontend was **built**, so the app calls its own origin. | Set `VITE_API_URL` in Vercel → **Settings → Environment Variables** (Production), then **Redeploy**. Changing the variable alone does nothing. |
| API calls go to `https://<service>.onrender.com//api/...` or `.../api/api/...` and fail | `VITE_API_URL` has a trailing slash or ends in `/api`. | Use the bare origin, e.g. `https://ph-takeoff-api.onrender.com`, then redeploy. |
| Browser blocks the request as *mixed content* | `VITE_API_URL` starts with `http://`. | Use the `https://` Render URL, then redeploy. |
| First request hangs for up to a minute, or times out once | Cold start on Render's free tier. | Wait and retry. Optionally open `/api/health` first. |
| Render build fails: *"Could not open requirements file"* | The root directory is not `backend`. | Set **Root Directory** to `backend` in the service settings. |
| Render start fails: *"Could not import module 'app.main'"* | Wrong root directory or start command. | Root Directory `backend`; Start Command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. |
| Render shows *"No open ports detected"* | The start command doesn't bind to `0.0.0.0:$PORT`. | Use the exact start command above. |
| Build picks the wrong Python version, or a pinned package fails to install | `PYTHON_VERSION` is missing. | Add `PYTHON_VERSION=3.12.10` to the Render environment. |
| "Try a sample" shows no samples in production | The API can't find the repo's `samples/` folder. In that case `/api/samples` returns `[]`. | Upload a DXF instead, or check that `samples/` is committed to the deployed branch. |

---

## Running the local frontend against the deployed API

Create `frontend/.env.local` (git ignores it):

```
VITE_API_URL=https://ph-takeoff-api.onrender.com
```

Add `http://localhost:5173` to `ALLOWED_ORIGINS` on Render, then run
`npm run dev`. Delete the file to go back to the local backend through the
Vite proxy.
