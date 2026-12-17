# Kalam — Minimalist Multi-User Blogging Platform

**Kalam** ek clean, Notion / Ghost-inspired Hinglish multi-user blogging platform hai jahan koi bhi account banakar apne blogs likh, save aur publish kar sakta hai.

## Features

- **Open Reading + Instant Author Accounts:** Bina login kiye sabhi public blogs padhein; sign up karke turant naya blog publish karein.
- **Minimalist Notion/Ghost Rich Editor (`/write`):**
  - Headings (`H2`, `H3`), Bold, Italic, Underline, Quote, Code Block, Lists, Links, Divider, aur Inline Image upload
  - Markdown line shortcuts (`## `, `### `, `> `, `- `, `1. `) aur `Ctrl+S` quick draft save
  - Cover Image upload + Draft / Publish workflow + Read-time aur Word Count estimate
- **Discovery & Reader Engagement:**
  - Live search (title, content, `#tags`, ya author name), category chips, aur sorting (Latest, Popular, Sabse Liked)
  - Likes, Bookmarks (`Saved Blogs`), 1-level Threaded Comments, Author Follow & `Following` feed
- **Author Dashboard (`/dashboard`) & Profiles (`/u/<username>`):**
  - Views, likes, comments, aur followers stats; Published vs Drafts filter aur quick actions
  - Profile settings (`/settings`) mein avatar photo upload, bio, social links aur password update
- **Main Managing / Admin Dashboard (`/admin`):**
  - Total accounts count (aaj / pichle 7 din), Verified vs Pending counts, aur sabhi accounts ki full list
  - 1-click **Verify / Unverify** (verified tick badge), **Suspend / Activate**, **Admin role**, aur blog moderation
- **Light & Dark Mode:** Eye-friendly warm paper light theme aur dark ink theme.

## Chalane Ka Tarika (Antigravity ke Bina Bhi Chalta Hai)

1. **Desktop Control Panel UI:** **`Kalam Manager.bat`** par double-click karein — bina kisi black terminal window ke server Start/Stop/Restart kar sakte hain, browser mein khol sakte hain, aur Windows Auto-Start ON/OFF kar sakte hain.
2. **Direct Website Open (Silent Background):** **`Open Kalam.bat`** par double-click karein.
3. **Classic Terminal Mode:** **`run.bat`** ya `.\.venv\Scripts\python.exe -m kalam.wsgi` chalayein.
4. Browser mein kholein: `http://127.0.0.1:5000` (Chrome/Edge address bar se **Install Kalam** app ke roop mein bhi install kar sakte hain).

## Cloud Deploy Kaise Karein (GitHub se Live)

### 1. Vercel par Deploy (`vercel.json` + `api/index.py` + `public/static/` ready)
1. Code ko GitHub par push karein.
2. [Vercel](https://vercel.com) par **Add New Project** -> apna GitHub repo import karein (Framework Preset `Other` ya default chhodein).
3. **Environment Variables** mein set karein:
   - `KALAM_SECRET_KEY`: koi bhi random strong string
   - `DATABASE_URL`: permanent data ke liye apna PostgreSQL URL (e.g. Neon, Supabase, ya Vercel Postgres) — agar na dein to app `/tmp` SQLite demo mode mein chalegi (cold restart par data reset ho jayega).
4. **Deploy** par click karein.

### 2. Render / Railway / Cloud Run par Deploy (`render.yaml`, `Procfile`, `Dockerfile` ready)
- **Render:** GitHub repo connect karke Blueprint (`render.yaml`) ya Web Service (`pip install -r requirements.txt` aur `gunicorn kalam.wsgi:app --bind 0.0.0.0:$PORT`) select karein + free PostgreSQL database attach karein.
- **Railway / Docker:** `Procfile` aur `Dockerfile` included hain.

### 3. GitHub Pages & Netlify Note
- **GitHub Pages** sirf static HTML/CSS/JS host karta hai — wahan Python server aur database nahi chal sakte.
- **Netlify** natively sirf static sites aur Node.js/TypeScript/Go backends chalata hai — Python Flask backend ke liye **Vercel** ya **Render** use karein.

## Tests Chalayein

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -v
```
