# Opportunity Scout — 100% Free Setup Guide

Emails you a digest of new hackathons, fellowships, scholarships, and startup
programs every 2 days. Uses Gemini 2.5 Flash (free, no credit card) + GitHub
Actions (free). Zero ongoing cost.

---

## File structure

```
opportunity-scout/
├── scout.py
├── requirements.txt
├── .github/
│   └── workflows/
│       └── scout.yml
└── README.md
```

---

## Step 1 — Get your free Gemini API key

1. Go to **aistudio.google.com**
2. Sign in with your Google account
3. Click **Get API key** → **Create API key**
4. Copy it — you'll add it as a GitHub secret in Step 3

No credit card required. Free tier = 1,500 requests/day on Gemini 2.5 Flash.
You'll use ~1 request per run = basically unlimited for this use case.

---

## Step 2 — Create a GitHub repo

1. Go to **github.com** → **New repository**
2. Name it `opportunity-scout` (set to Private)
3. Upload all four files, keeping the folder structure:
   - `scout.py` → root
   - `requirements.txt` → root
   - `.github/workflows/scout.yml` → in that nested folder

   Easiest way: create the repo, then use **Add file → Upload files**
   and drag everything in. GitHub will create the folders automatically.

---

## Step 3 — Get a Gmail App Password

Gmail requires a special app password (not your regular password) for SMTP:

1. Go to **myaccount.google.com/security**
2. Make sure **2-Step Verification** is ON
3. Search "App passwords" in the search bar at the top
4. Click it → give it a name like "Opportunity Scout"
5. Copy the 16-character password shown (format: `xxxx xxxx xxxx xxxx`)
   — save it now, Google won't show it again

---

## Step 4 — Add secrets to GitHub

In your repo: **Settings → Secrets and variables → Actions → New repository secret**

Add all four secrets:

| Secret name          | Value                                       |
|----------------------|---------------------------------------------|
| `GEMINI_API_KEY`     | API key from Google AI Studio (Step 1)      |
| `RECIPIENT_EMAIL`    | Your email address (where reports go)       |
| `SENDER_EMAIL`       | The Gmail address sending the emails        |
| `GMAIL_APP_PASSWORD` | The 16-char app password from Step 3        |

---

## Step 5 — Test it manually

1. Go to your repo → **Actions** tab
2. Click **Opportunity Scout** in the left sidebar
3. Click **Run workflow** → **Run workflow** (green button)
4. Watch the logs — should complete in about 30–60 seconds
5. Check your inbox (and spam folder first time)

---

## Step 6 — Done. It runs automatically.

The schedule `0 8 */2 * *` fires every 2 days at 8 AM UTC (4 AM ET).

To change the schedule, edit `.github/workflows/scout.yml`:
```yaml
- cron: "0 8 */2 * *"    # every 2 days at 8 AM UTC  ← current
- cron: "0 12 * * 1,4"   # every Monday + Thursday at noon UTC
- cron: "0 9 * * 1"      # every Monday at 9 AM UTC
```

---

## Adding more sources

Open `scout.py` and add entries to the `SOURCES` list at the top:

```python
{"url": "https://example.com/programs", "label": "Example programs"},
```

The agent will scrape and extract opportunities from any public page you add.

---

## Cost breakdown

| Component         | Cost     |
|-------------------|----------|
| Gemini 2.5 Flash  | Free     |
| GitHub Actions    | Free     |
| Gmail SMTP        | Free     |
| **Total**         | **$0**   |

---

## Troubleshooting

**No email arriving?**
- Check spam folder (first run often lands there — mark as Not Spam)
- Double-check `SENDER_EMAIL` and `GMAIL_APP_PASSWORD` are exact
- 2FA must be enabled on the Gmail account before app passwords work

**"RESOURCE_EXHAUSTED" error in logs?**
- Very unlikely (you'd need 1,500+ runs in a day)
- Just re-run the workflow — it'll work once the minute window resets

**JSON parse error?**
- Gemini occasionally wraps output in markdown fences
- The script strips these automatically; if it still fails, re-run once
