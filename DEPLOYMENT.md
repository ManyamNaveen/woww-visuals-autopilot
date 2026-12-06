# Deployment Steps: WOWW VISUALS Autopilot

> ⚠️ **FIRST, on the OLD laptop:** remove the local daily task so it can't upload at the same time as the cloud:
>
> ```powershell
> Unregister-ScheduledTask -TaskName "WOWW Visuals Daily Shorts" -Confirm:$false
> ```

Follow these steps in order. Copy and paste the values exactly.

- GitHub user: **ManyamNaveen**
- Google Cloud project: **woww-visuals-autopilot**
- YouTube channel: **@woww-visuals**

The GitHub email and the YouTube email do **not** need to match.

---

## Part 0: Move the project to the other laptop

The code was built on the **old laptop** in `C:\Personal\woww-visuals-source`. That folder is a separate local git repository with no remote, so copy the files over instead of connecting the two repositories.

### On the OLD laptop
1. Use the ready zip `C:\Personal\woww-visuals-full.zip`. It is the exact project, including `.env` and `secrets\`.
   If extracting shows **Skip / Try again** for the secret files (security software on a company laptop can block key files),
   click **Skip** and recreate just those files with step 3 below. Everything else works as is.
2. Copy the zip to the pendrive.

### On the NEW laptop
1. Copy the zip from the pendrive to the **Desktop**, right-click it → **Extract All…** → **Extract**.
   (Double-clicking only previews the zip.)
2. Copy everything from the extracted `woww-visuals-source` folder **into your existing repository folder**, replacing the old files.
   If `.github` is not visible, click **View → Show → Hidden items** in File Explorer.
3. **Only if `.env` or `secrets\client_secret.json` are missing:** recreate them. In PowerShell, inside your repository folder:

   ```powershell
   Copy-Item .env.example .env
   New-Item -ItemType Directory -Force secrets
   notepad .env
   ```

   In Notepad, replace the placeholder values and save:

   | Line | Where to get the value |
   |---|---|
   | `AI_API_KEY=` | https://aistudio.google.com/apikey: copy your existing key, or click **Create API key** |
   | `CLOUDFLARE_ACCOUNT_ID=` | https://dash.cloudflare.com: open your account; the **Account ID** is in the right sidebar of the account home page (also the long code in the URL) |
   | `CLOUDFLARE_API_TOKEN=` | https://dash.cloudflare.com/profile/api-tokens → **Create Token** → template **Workers AI** → **Use template** → **Continue to summary** → **Create Token** → copy |

   (Or open `.env` on the old laptop in Notepad and type the same values.)

   Then get the YouTube OAuth file:
   1. Open https://console.cloud.google.com/auth/clients?project=woww-visuals-autopilot
   2. Click **Create client** → **Application type:** `Desktop app` → **Name:** `woww-desktop-2` → **Create**.
   3. Click **Download JSON**.
   4. Rename it to `client_secret.json` and move it into the `secrets` folder of your repository.

   The YouTube token (`secrets\youtube_token.json`) is created on this laptop in **Part 4**.
4. Commit the code:

   ```powershell
   git add -A
   git commit -m "WOWW autopilot: Telugu pipeline, YouTube scheduling, GitHub Actions"
   ```

   `.env` and `secrets\` are not committed, because `.gitignore` excludes them. That's expected.
5. Install FFmpeg and the Python packages:

   ```powershell
   winget install Gyan.FFmpeg
   uv venv .venv --python 3.11
   uv pip install --python .venv\Scripts\python.exe -r requirements.txt
   ```

   If `uv` is not installed, use these instead:

   ```powershell
   py -3.11 -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

6. Check everything:

   ```powershell
   .venv\Scripts\python.exe -m woww_autopilot doctor
   ```

   Every row should be green **except "YouTube token"**, which turns green after Part 4.
   Open a new PowerShell window if FFmpeg shows "Not found" right after installing.

> **If your existing repository is already on GitHub:** in Part 5, skip creating `woww-visuals-autopilot` and just run `git push`.
> Then replace `woww-visuals-autopilot` with your repository's name in all GitHub links in Parts 5–7.

> In the steps below, `C:\Personal\woww-visuals-source` means **your repository folder on the new laptop**.

---

## Part 1: Put the homepage and privacy pages online

1. Open https://github.com/new
2. **Repository name:** `ManyamNaveen.github.io`
3. Choose **Public**, then click **Create repository**.
4. Click the link **"uploading an existing file"**.
5. Drag in these two files from `C:\Personal\woww-visuals-source\site\`:
   - `index.html`
   - `privacy.html`
6. Click **Commit changes**.
7. Wait 2 minutes, then open https://manyamnaveen.github.io/ and check that the page loads.

---

## Part 2: Google Branding page

1. Open https://console.cloud.google.com/auth/branding?project=woww-visuals-autopilot
2. Fill in:
   - **Application home page:** `https://manyamnaveen.github.io/`
   - **Application privacy policy link:** `https://manyamnaveen.github.io/privacy.html`
   - **Authorized domains → Add domain:** `manyamnaveen.github.io`
3. Do **not** upload a logo.
4. Click **Save**.

---

## Part 3: Publish the app

1. Open https://console.cloud.google.com/auth/audience?project=woww-visuals-autopilot
2. Click **Publish app**, then **Confirm**. The status should say **In production**.
   If Google mentions verification, ignore it. You don't need to submit anything.

---

## Part 4: Sign in to YouTube again (so the token never expires)

In the VS Code terminal (PowerShell), paste:

```powershell
cd C:\Personal\woww-visuals-source
.venv\Scripts\python.exe -m woww_autopilot auth
```

A browser window opens. Then:

1. Choose the account that owns **@woww-visuals**.
2. Click **Advanced → Go to WOWW Visuals Autopilot (unsafe)**. This is your own app, so it's safe.
3. Click **Continue** / **Allow**.

The terminal should print: `Authorised: Woww Visuals AI (@woww-visuals)`

---

## Part 5: Create the private code repository and upload the code

1. Open https://github.com/new
2. **Repository name:** `woww-visuals-autopilot`
3. Choose **Private**. Do **not** tick README, .gitignore or license.
4. Click **Create repository**.
5. In the VS Code terminal, paste:

   ```powershell
   cd C:\Personal\woww-visuals-source
   git remote add origin https://github.com/ManyamNaveen/woww-visuals-autopilot.git
   git push -u origin main
   ```

   If a GitHub login window pops up, sign in.
6. Open https://github.com/ManyamNaveen/woww-visuals-autopilot, click **Watch** (top right) → **All Activity**.
   This makes sure you get an email if a daily run fails.

---

## Part 6: Add the 5 secrets

1. Open https://github.com/ManyamNaveen/woww-visuals-autopilot/settings/secrets/actions
2. For each row: click **New repository secret**, type the **Name** exactly, paste the value, and click **Add secret**.

| Name | Value to paste |
|---|---|
| `AI_API_KEY` | the value after `AI_API_KEY=` in your `.env` file |
| `CLOUDFLARE_ACCOUNT_ID` | the value after `CLOUDFLARE_ACCOUNT_ID=` in your `.env` file |
| `CLOUDFLARE_API_TOKEN` | the value after `CLOUDFLARE_API_TOKEN=` in your `.env` file |
| `YOUTUBE_CLIENT_SECRET_JSON` | the full text of `C:\Personal\woww-visuals-source\secrets\client_secret.json` (open it in Notepad, Ctrl+A, Ctrl+C) |
| `YOUTUBE_TOKEN_JSON` | the full text of `C:\Personal\woww-visuals-source\secrets\youtube_token.json` (open it in Notepad, Ctrl+A, Ctrl+C). **Do Part 4 first.** |
| `HF_TOKEN` *(optional)* | a free Hugging Face read token: more free AI video when Kaggle is unavailable |
| `KAGGLE_USERNAME` *(optional)* | the `username` value in `secrets\kaggle.json`: free Kaggle GPU animates every scene |
| `KAGGLE_KEY` *(optional)* | the `key` value in `secrets\kaggle.json` |

Without the Kaggle secrets, only the opening scene becomes AI video (free Hugging Face quota), and the
other scenes are animated stills.

---

## Part 7: Test the cloud run

1. Open https://github.com/ManyamNaveen/woww-visuals-autopilot/actions/workflows/daily-shorts.yml
2. Click **Run workflow**, then:
   - tick **"Render only (skip YouTube upload)"**
   - in **"Day to produce"**, type `2026-11-30`. 29 Nov was already scheduled from the laptop, so testing that day would do nothing.
   - click the green **Run workflow** button.
   This makes the videos without uploading them. On 30 Nov the scheduled run re-uses those ideas, then renders and uploads them.
3. Wait about 40 minutes (5 Shorts + 1 long video).
   - **Green ✔:** it works. Go to Part 8.
   - **Red ✖:** open the run, click the red step and copy the error.

---

## Part 8: Turn off the laptop job (only after Part 7 is green)

Otherwise the laptop and the cloud would both upload videos.

⚠️ Do this on the **OLD laptop**, where the daily 05:30 task was registered. Also run it on the new laptop if you ever ran `install_task.ps1` there.
In PowerShell, paste:

```powershell
Unregister-ScheduledTask -TaskName "WOWW Visuals Daily Shorts" -Confirm:$false
```

From now on, GitHub runs everything every day at **05:40 IST**, and the laptop can stay off.

---

## Part 9: Ask YouTube to allow public uploads

Until Google approves this, the videos upload but stay **private**.

1. Find your **project number** at https://console.cloud.google.com/home/dashboard?project=woww-visuals-autopilot
2. Open https://support.google.com/youtube/contact/yt_api_form
3. Fill in:
   - **Project number:** the number from step 1
   - **Website:** `https://manyamnaveen.github.io/`
   - **Channel:** `https://www.youtube.com/@woww-visuals`
   - **Use case:** `Uploading my own original AI-assisted videos to my own channel: 5 Shorts + 1 long video with a custom thumbnail per day, scheduled with publishAt. Requesting a quota increase to 20,000 units/day to allow retries.`
4. Submit. Approval usually takes a few days to a few weeks.
   Until then, publish the scheduled videos yourself in YouTube Studio → Content (about 1 minute a day).

---

## After setup: how you'll know if something needs you

- Every day at 05:40 IST, 5 new Telugu Shorts are made and scheduled for **07:30, 09:30, 13:00, 19:00 and 21:30 IST**, plus 1 long video (with a custom thumbnail) at **18:00 IST**.
- If a run fails, GitHub opens an **issue** in the repository and **emails you**. The issue explains the cause and the fix.
- If no email arrives, everything is working.

### If you ever get "YouTube token expired"
1. Run Part 4 again.
2. Update the `YOUTUBE_TOKEN_JSON` secret with the new `secrets\youtube_token.json` (Part 6).
3. Re-run the workflow (Part 7, without ticking "Render only").
