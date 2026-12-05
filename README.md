# WOWW VISUALS Autopilot

Fully automated YouTube Shorts channel pipeline for **https://www.youtube.com/@woww-visuals**.

Every day it generates 5 original Telugu Shorts (Telugu voice + captions, Telugu | English titles) and uploads them to YouTube with
**scheduled publishing**, so YouTube itself releases them at the best slots. Your PC only needs to be
on once per day.

| Slot | Time (IST) | Why |
|------|-----------|-----|
| morning-1 | 07:30 | commute / wake-up scroll |
| morning-2 | 09:30 | mid-morning break |
| afternoon | 13:00 | lunch peak |
| evening   | 19:00 | India prime time (also US East morning) |
| night     | 21:30 | India late-night peak (also US/EU morning) |

Edit `config/settings.yaml → schedule.slots` to change them.

## Pipeline (per Short)

1. **Story**: Gemini writes one ~30 s Telugu story (కథ) with a hook, rising mystery and a twist. It produces 6 scenes, each with a narration line, an image description, a *motion prompt* for the video model, plus a short Telugu title and the cover text.
2. **Images**: Cloudflare Workers AI (FLUX) renders one vertical still for each scene, using the same main-character description every time.
3. **Video**: each still is animated into a ~5 s clip by a free Hugging Face ZeroGPU Space (Wan 2.2 image-to-video, with LTX-Video as backup). No key is needed, but an `HF_TOKEN` raises the daily GPU quota. A scene whose clip fails falls back to a zoom/pan over its still (`production.visual_mode: stills` turns video off).
4. **Voiceover**: Microsoft Edge neural Telugu TTS (free, no key).
5. **Music**: a generated ambient pad, or a random track from `assets/music/`.
6. **Render**: FFmpeg upscales the clips to 1080×1920 at 30 fps with motion interpolation and fits each one to its narration. There are **no subtitles**; only a thumbnail-style title (white line + huge yellow word, black outline, red shadow) appears on the first 1.7 s, so it is the Short's cover.
7. **Upload**: YouTube Data API v3, private with `publishAt` set to the slot time, flagged as AI/synthetic media.

## One-time setup

### 1. Local tools (already done on this PC)
```powershell
winget install Gyan.FFmpeg
uv venv .venv --python 3.11          # or: py -3.11 -m venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env          # then fill in the keys
.venv\Scripts\python.exe -m woww_autopilot doctor
```

### 2. YouTube API credentials (Google Cloud Console)
1. Go to https://console.cloud.google.com/, create a project (for example `woww-visuals-autopilot`).
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. **Google Auth Platform / OAuth consent screen**:
   - User type **External**, then fill in the app name and your email.
   - **Data access / Scopes**: add `.../auth/youtube.upload` and `.../auth/youtube.readonly`.
   - **Audience**: add the Google account that owns @woww-visuals as a test user, then click **Publish app** (status *In production*).
     If the app stays in *Testing*, the sign-in expires every 7 days and the automation stops.
4. **Clients → Create client → Desktop app**. Download the JSON and save it as `secrets\client_secret.json`.

### 3. Authorise and test the upload
```powershell
.venv\Scripts\python.exe -m woww_autopilot auth          # browser opens; choose the WOWW VISUALS channel
.venv\Scripts\python.exe -m woww_autopilot test-upload   # uploads the latest test Short as PRIVATE
```
`auth` prints the channel handle and warns you if it is not `@woww-visuals`. Google may show
"Google hasn't verified this app". Click **Advanced → Go to (app)**. This is your own app.

### 4. Turn on the daily automation
```powershell
.\scripts\install_task.ps1 -Time "05:30"
Start-ScheduledTask -TaskName "WOWW Visuals Daily Shorts"   # optional: run now
```
The task:
- wakes the PC from sleep;
- runs at boot if 05:30 was missed;
- retries up to 3 times (every 20 min) if anything failed.

Logs are written to `logs\daily_<date>.log`.

## Run in the cloud (laptop can stay off): GitHub Actions

The workflow `.github/workflows/daily-shorts.yml` runs every day at **05:40 IST** on GitHub's servers. It is free: a private repo gets 2,000 minutes a month, and one run (5 Shorts + 1 long video) takes about 35–45 minutes, roughly 1,300 minutes a month.

1. Create a **private** repository on https://github.com/new (for example `woww-visuals-autopilot`). Don't add a README.
2. Push this project:
   ```powershell
   git remote add origin https://github.com/<your-username>/woww-visuals-autopilot.git
   git push -u origin main
   ```
3. In the repo, open **Settings → Secrets and variables → Actions → New repository secret** and add:

   | Secret name | Value |
   |---|---|
   | `AI_API_KEY` | Gemini key (from your `.env`) |
   | `CLOUDFLARE_ACCOUNT_ID` | from your `.env` |
   | `CLOUDFLARE_API_TOKEN` | from your `.env` |
   | `YOUTUBE_CLIENT_SECRET_JSON` | the full contents of `secrets\client_secret.json` |
   | `YOUTUBE_TOKEN_JSON` | the full contents of `secrets\youtube_token.json` |

4. **Actions** tab → *Daily Shorts* → **Run workflow** with "Render only" ticked, to test it.
5. Once that run is green, **turn off the laptop task** so the two don't both upload:
   ```powershell
   Unregister-ScheduledTask -TaskName "WOWW Visuals Daily Shorts" -Confirm:$false
   ```

Each day's run state is committed to `data/runs/<date>.json`, so a day is never uploaded twice. The daily commit also keeps GitHub from disabling the schedule after 60 days without repository activity.

> The OAuth app must be **In production** (Google Auth Platform → Audience → Publish app).
> In *Testing* mode the YouTube token dies every 7 days. You would then have to run `auth` again locally and paste the new `secrets\youtube_token.json` into the `YOUTUBE_TOKEN_JSON` secret.

## Important YouTube API limits

- **Audit required for public videos.** YouTube locks videos uploaded by *unverified* API projects (created after July 2020) to **private**.
  Until your project passes the free compliance audit, scheduled videos stay private even after their publish time.
  Request the audit at https://support.google.com/youtube/contact/yt_api_form (use case: uploading your own original content to your own channel).
  Until it is approved, set `publishing_mode: "private_review"` and publish each video by hand in YouTube Studio. That takes one click per video.
- **Quota:** 10,000 units/day. One upload costs ~1,600 and a thumbnail 50, so 5 Shorts + 1 long video + thumbnail ≈ **9,650 units**. That fits, but leaves no room for test uploads or retries on the same day. Shorts upload first, so a quota problem only ever affects the long video. You can ask for more quota in the same audit form (Part 9 of DEPLOYMENT.md).
- Videos are marked `containsSyntheticMedia` (YouTube's AI disclosure) and `madeForKids=false`.

## Commands
```text
doctor        Check FFmpeg, API keys, OAuth files
generate      Only generate concepts (JSON)
make          Produce Shorts locally without uploading (outputs/test/)
auth          YouTube sign-in + channel check
channel       Show the authorised channel
test-upload   Upload the latest test Short as private
upload DIR    Upload a produced folder (--privacy / --publish-at)
slots         Show today's slots and planned publish times
daily         Full run: 5 concepts → 5 Shorts → upload + schedule (re-runnable)
              --date YYYY-MM-DD to pre-produce a future day, --no-upload to skip uploads
```

## Publishing modes (`config/settings.yaml → production.publishing_mode`)
- `scheduled` (default): upload private and auto-publish at the slot times.
- `private_review`: upload private only; you review and publish by hand.
- `public`: publish immediately on upload.
