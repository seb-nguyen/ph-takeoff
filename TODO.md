# TODO (things only you can do)

## 0. Push the second round

The second round's commits on `main` are local only (specs, project cost, schedules,
columns and the rest; see SUMMARY.md). Review them with `git log
origin/main..main`, then `git push`. If the app is already deployed,
the push redeploys it.

## 1. Deploy (about 15 minutes, both free)

Full steps are in [docs/DEPLOY.md](docs/DEPLOY.md).

1. **Render (backend).** Sign in at https://render.com with GitHub → New →
   Blueprint → pick `seb-nguyen/ph-takeoff`. `render.yaml` fills in everything.
   Leave `ALLOWED_ORIGINS` empty for now. When it's live, open
   `https://<your-service>.onrender.com/api/health` and expect `{"status":"ok"}`.
2. **Vercel (frontend).** Sign in at https://vercel.com with GitHub → Add New →
   Project → import `ph-takeoff` → Root Directory `frontend` (Vite is
   auto-detected) → add env var `VITE_API_URL` = your Render URL, no trailing
   slash → Deploy.
3. **Lock CORS.** On Render, set `ALLOWED_ORIGINS` to your Vercel URL
   (e.g. `https://ph-takeoff.vercel.app`) and let it redeploy.
4. **Add the live link** to the top of `README.md`.

Free Render instances sleep after ~15 idle minutes; the first request then
takes up to a minute. The app shows a "waking up the server" note meanwhile.

## 2. Have an engineer check the factors

Every value tagged `VERIFY` in `backend/app/factors.toml` (listed in
SUMMARY.md) and the placeholder prices. Edit the file and restart; no code
changes needed.

## 3. Tidy the parent `engineering-stuff` repo (optional)

`ph-takeoff/` is now its own repository inside your private
`engineering-stuff` repo folder. That outer repo currently shows the
`ph-takeoff/.gitkeep` deletion and all `ph-takeoff` files as untracked. To
keep the two separate, run in `engineering stuff/`:

```bash
echo "ph-takeoff/" >> .gitignore
git rm --cached ph-takeoff/.gitkeep
git add .gitignore && git commit -m "Track ph-takeoff as its own repo"
```

Its first commit (from before this project) also carries a Claude
co-author line, if you want that history clean too.
