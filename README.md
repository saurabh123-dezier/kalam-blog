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

## Chalane Ka Tarika (Run Locally)

1. Double-click **`run.bat`**, ya terminal mein run karein:
   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```
2. Browser mein kholein: `http://127.0.0.1:5000`

### Demo Account (Optional)
- **Username:** `aarav` (ya `meera`, `kabir`)
- **Password:** `kalam1234`

## Tests Chalayein

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
