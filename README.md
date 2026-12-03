# India F-1 slot notifier on GitHub Actions + fast-booking playbook

Runs 24/7 on GitHub's servers for free, with no laptop needed. It checks official public
pages every ~4 minutes and sends a Telegram alert when something changes.
It **never** logs in to or books on the appointment portal. That breaks the portal's
terms, and the embassy cancels bot-made bookings. You book by hand.

## What it watches
| Source | Alerts when |
|---|---|
| travel.state.gov wait times: New Delhi (⭐, repeated 3×) + Mumbai, Chennai, Hyderabad, Kolkata | that city's row changes |
| Embassy India visas page + news page | a new line mentions appointment / slot / student / F-1 |
| travel.state.gov visa news | a new line mentions India / student / F-1 / appointment |

You also get a "live" message on the first run, a daily check-in, and a warning if a
source keeps failing (e.g. a site blocking GitHub's servers).

---

## Setup (about 10 minutes)

### 1. Telegram bot (skip if done)
1. In Telegram, message **@BotFather** → `/newbot` → copy the **token**.
2. Send "hi" to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates`
   in a browser and copy the number in `"chat":{"id": ...}`. That's your **chat id**.

### 2. Create the repo, PUBLIC
github.com → **New repository** → name it e.g. `visa-notify` → **Public** → Create.

Why public: Actions minutes are free and unlimited for public repos. A private repo gets
2,000 min/month, and this would use that up in about 2 days. The code has no secrets and
nothing personal (the token lives in encrypted Secrets, and the seen-state lives in the
Actions cache, not the repo).

### 3. Upload the files
**Option A (terminal):**
```bash
unzip visa-notify.zip && cd visa-notify
git init && git add . && git commit -m "visa slot notifier"
git branch -M main
git remote add origin https://github.com/<you>/visa-notify.git
git push -u origin main
```
**Option B (browser only):** on the empty repo page click **uploading an existing file**
and drag in `monitor.py`, `config.json`, `README.md`, `.gitignore`. Then
**Add file → Create new file**, type the name `.github/workflows/monitor.yml`
(the slashes create the folders), and paste in that file's contents. Drag-and-drop often
skips the hidden `.github` folder, which is why this step is separate.

### 4. Add your secrets (you type them in; never paste them into code or chat)
Repo → **Settings → Secrets and variables → Actions → New repository secret**:
- `TELEGRAM_BOT_TOKEN` = the BotFather token
- `TELEGRAM_CHAT_ID` = your chat id

### 5. Turn it on
1. **Actions** tab → enable workflows if asked → **visa-slot-monitor** → **Run workflow** →
   tick **Only send a Telegram test message** → Run. You should get ✅ on Telegram.
2. Click **Run workflow** again with the box **unticked**. This starts monitoring right away
   instead of waiting for the next cron trigger. You'll get "▶️ Visa monitor is live".
3. Open that run → **Watch for ~55 minutes** step and check every source says `ok`.
   If one says `fetch failed: 403` or `no city found`, that site is blocking GitHub or
   has changed its layout. The other sources keep running. Tell Claude and the parser can be adjusted.

### 6. Set the right portal link
Already set to https://www.ustraveldocs.com/in/. Only change `config.json` → `portal_url` if your
account is on a different site.

### How it stays on 24/7
Each run checks for ~55 min. Cron fires every 30 min, and GitHub keeps one run queued
behind the active one, so the next run starts as soon as the current one ends. GitHub's cron
is often late, and the queued run covers for that. **Stop it** after you book:
Actions → visa-slot-monitor → `···` → **Disable workflow**.

---

## Your deadline plan (early-January start)

The bot only shortens the time between a release and your click. These steps matter just as much:

1. **Pay the MRV fee now.** It's the US$185 visa application fee (paid in INR in the portal).
   Booking is blocked without it, and a re-application normally needs a new one.
2. **Book the earliest slot you can get at ANY of the 5 posts, even a late one.**
   You can choose any consular post in India, not just Delhi (that's why the bot watches all 5).
   You can only ask for an expedited interview once you already hold a confirmed appointment.
3. **Then submit an expedite / emergency request** in the portal, citing your I-20
   program start date. Attach the I-20 and the booked-appointment confirmation.
   It isn't guaranteed and they get many requests, so explain your situation accurately.
4. **Email your school's DSO today.** Ask for the latest allowed arrival date and whether
   they can issue a late-arrival letter or defer your I-20 start date if the interview
   comes late. They need lead time.
5. **Keep checking the portal by hand** 2–4 times a day. Individual cancellations don't
   appear on any public page, so the bot can't see them.
6. On X, follow **@USAndIndia**, tap the bell and choose **All posts**, and let Telegram and X
   break through Do Not Disturb.

### When an alert fires
Open the portal on a device that's already logged in, book the earliest acceptable date,
and take a screenshot. Have your DS-160 AA number, passport and MRV receipt ready beforehand.
