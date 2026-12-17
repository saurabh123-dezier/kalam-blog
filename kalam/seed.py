"""Idempotent seed data so Kalam looks polished and welcoming on first launch."""

from __future__ import annotations

from flask import current_app

from kalam.db import get_db
from kalam.security import (
    estimate_read_time,
    extract_plain_text,
    hash_password,
    sanitize_blog_html,
)


def seed_initial_data() -> None:
    """Populate initial authors, posts, tags, likes, comments, and follows if DB is empty."""
    db = get_db()
    if current_app.config.get("DATABASE_URL"):
        db.execute("SELECT pg_advisory_xact_lock(948271)")
    existing_users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing_users > 0:
        return

    authors = [
        {
            "name": "Kalam Admin",
            "username": "admin",
            "email": "admin@kalam.local",
            "password": hash_password("admin1234"),
            "bio": "Kalam platform administrator aur community manager.",
            "website_url": "",
            "twitter_handle": "",
            "github_handle": "",
            "is_admin": 1,
            "is_verified": 1,
        },
        {
            "name": "Aarav Sharma",
            "username": "aarav",
            "email": "aarav@kalam.local",
            "password": hash_password("kalam1234"),
            "bio": "Software engineer aur weekend kahani-kaar. Technology, AI aur simple living par likhta hoon.",
            "website_url": "https://kalam.local/u/aarav",
            "twitter_handle": "aarav_writes",
            "github_handle": "aarav-dev",
            "is_admin": 0,
            "is_verified": 1,
        },
        {
            "name": "Meera Nair",
            "username": "meera",
            "email": "meera@kalam.local",
            "password": hash_password("kalam1234"),
            "bio": "Product designer & chai enthusiast. Minimalist design, career tips aur books par notes.",
            "website_url": "",
            "twitter_handle": "meera_notes",
            "github_handle": "",
            "is_admin": 0,
            "is_verified": 1,
        },
        {
            "name": "Kabir Verma",
            "username": "kabir",
            "email": "kabir@kalam.local",
            "password": hash_password("kalam1234"),
            "bio": "Hindi aur Hinglish mein chhoti kahaniyan, safar ke kisse aur zindagi ke tajurbe.",
            "website_url": "",
            "twitter_handle": "",
            "github_handle": "",
            "is_admin": 0,
            "is_verified": 0,
        },
    ]

    author_ids: dict[str, int] = {}
    for author in authors:
        cur = db.execute(
            """
            INSERT INTO users (
                name, username, email, password_hash, bio, website_url,
                twitter_handle, github_handle, is_admin, is_verified, verified_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                CASE WHEN ? = 1 THEN datetime('now') ELSE NULL END
            )
            """,
            (
                author["name"],
                author["username"],
                author["email"],
                author["password"],
                author["bio"],
                author["website_url"],
                author["twitter_handle"],
                author["github_handle"],
                author["is_admin"],
                author["is_verified"],
                author["is_verified"],
            ),
        )
        author_ids[author["username"]] = cur.lastrowid

    sample_posts = [
        {
            "author": "aarav",
            "title": "Shuruat Kaise Karein: Apna Pehla Tech Blog Likhne Ki Asaan Guide",
            "slug": "shuruat-kaise-karein-pehla-tech-blog",
            "subtitle": "Perfect words ka intezaar chhodein — jo aapne aaj seekha hai, wahi kal kisi aur ki madad kar sakta hai.",
            "category": "Tutorial & Guide",
            "tags": ["writing", "tech", "beginners", "productivity"],
            "views": 184,
            "published_at": "2026-12-10 10:15:00",
            "html": """
<p>Bahut log blog likhna shuru karna chahte hain, par ek hi dar unhe rok leta hai: <em>"Mera likha hua kaun padhega?"</em> Sach baat ye hai ki jab aap koi problem solve karte hain aur uska seedha rasta likh dete hain, toh woh kisi aur ke 3 ghante bacha sakta hai.</p>
<h2>1. Chhota Topic Chunein</h2>
<p>Poori kitaab likhne ki koshish mat karein. Sirf ek focused sawaal uthayein — jaise <strong>SQLite mein full-text search kaise lagayein</strong> ya <strong>Python virtual environment kyun zaroori hai</strong>.</p>
<blockquote>"Acha blog woh nahi jismein mushkil shabd hon — acha blog woh hai jise padhkar reader ka kaam aasaan ho jaye."</blockquote>
<h2>2. Code Aur Examples Zaroor Dalein</h2>
<p>Agar aap coding par likh rahe hain toh ek chhota, runnable snippet zaroor share karein:</p>
<pre><code>def greet_reader(name: str) -&gt; str:
    return f"Namaste {name}, Kalam par aapka swagat hai!"</code></pre>
<h2>3. Consistency Perfection Se Badi Hai</h2>
<p>Hafte mein sirf ek imaandar post likhein. Draft save karein, ek cup chai ke baad dubara padhein, aur bina zyada soche <strong>Publish</strong> daba dein.</p>
""",
        },
        {
            "author": "meera",
            "title": "Minimalism Sirf Design Nahi, Sochne Ka Tarika Hai",
            "slug": "minimalism-sirf-design-nahi-sochne-ka-tarika",
            "subtitle": "Jab screen par shor kam hota hai, tab ideas zyada saaf sunayi dete hain.",
            "category": "Vichaar",
            "tags": ["design", "minimalism", "focus"],
            "views": 142,
            "published_at": "2026-12-11 14:30:00",
            "html": """
<p>Aaj kal har app hamara dhyan kheenchne ki race mein hai — popups, flashing badges, aur infinite sidebars. Par jab baat padhne aur likhne ki aati hai, tab humein sirf ek shaant kagaz aur saaf aksharon ki zaroorat hoti hai.</p>
<h2>Whitespace Kyun Zaroori Hai?</h2>
<p>Achha layout woh hota hai jahan har element ko saans lene ki jagah mile. Jab line length comfortable ho aur contrast aankhon ko chubhe nahi, tab 10 minute ka article bhi 2 minute jaisa lagta hai.</p>
<ul>
<li><strong>Kam distractions:</strong> Sirf wahi buttons rakhein jo us waqt kaam ke hain.</li>
<li><strong>Saaf typography:</strong> Heading aur body ke beech clear farq hona chahiye.</li>
<li><strong>Sukoon bhare rang:</strong> Warm paper light mode aur gehra charcoal dark mode.</li>
</ul>
<p>Agli baar jab aap kuch banayein ya likhein, khud se poochein: <em>"Ismein se kya hataya ja sakta hai?"</em></p>
""",
        },
        {
            "author": "kabir",
            "title": "बनारस की वो सुबह और एक अनजान मुसाफ़िर की चाय",
            "slug": "banaras-ki-woh-subah-ek-anjaan-musafir",
            "subtitle": "सफर हमेशा मंजिल तक जाने के लिए नहीं होते, कुछ रास्ते सिर्फ ठहरने के लिए बने होते हैं।",
            "category": "Kahani & Sahitya",
            "tags": ["hindi", "kahani", "travel", "banaras"],
            "views": 219,
            "published_at": "2026-12-12 07:45:00",
            "html": """
<p>दिसंबर की हल्की धुंध अभी अस्सी घाट की सीढ़ियों पर ठहरी हुई थी। सुबह के करीब साढ़े पाँच बजे होंगे, जब गंगा की लहरों पर दूर से किसी मंदिर की घंटी की आवाज़ तैरकर आ रही थी।</p>
<p>मैंने एक छोटे से कुल्हड़ वाली दुकान के पास बैठकर चाय माँगी। बगल में बैठे एक बुज़ुर्ग मुसाफ़िर ने अपनी डायरी बंद की और मुस्कुराते हुए बोले — <strong>"पहली बार आए हो क्या?"</strong></p>
<blockquote>"शहर को देखना हो तो कैमरे से नहीं, सुबह की ख़ामोशी में बैठकर देखो — हर घाट अपनी कहानी खुद सुनाता है।"</blockquote>
<p>उस दिन मुझे समझ आया कि हम अक्सर अपनी ज़िंदगी की भागदौड़ में इतनी तेज़ चलते हैं कि छोटे-छोटे खूबसूरत लम्हों को पढ़ना ही भूल जाते हैं।</p>
""",
        },
        {
            "author": "aarav",
            "title": "2027 Mein Python Backend Seekhne Ka Practical Roadmap",
            "slug": "python-backend-seekhne-ka-practical-roadmap",
            "subtitle": "Frameworks ke peeche mat bhagiye — pehle HTTP, SQL aur clean architecture ko samjhein.",
            "category": "Technology",
            "tags": ["python", "backend", "career", "sqlite"],
            "views": 165,
            "published_at": "2026-12-12 18:20:00",
            "html": """
<p>Naye developers aksar poochte hain ki kya unhe pehle Flask seekhna chahiye, FastAPI ya Django? Jawab simple hai: <strong>kisi ek ko pakdein aur uske sath ek real project banayein</strong>.</p>
<h3>Teen Cheezein Jo Har Backend Developer Ko Aani Chahiye</h3>
<ol>
<li><strong>Databases &amp; SQL:</strong> Sirf ORM par depend mat rahein — joins, indexes aur constraints khud likhna seekhein.</li>
<li><strong>Authentication &amp; Security:</strong> Password hashing, CSRF protection aur input sanitization har real app ki neev hain.</li>
<li><strong>Automated Testing:</strong> Apne routes aur edge cases ke liye chhote tests likhein taaki code badalte waqt bharosa rahe.</li>
</ol>
<p>Jab aapka ek chhota sa blogging app ya task manager end-to-end chalne lagega, tab aapka confidence alag level par hoga.</p>
""",
        },
        {
            "author": "meera",
            "title": "Deep Work: Roz Sirf 90 Minute Bina Phone Ke Kaam Karne Ka Jaadu",
            "slug": "deep-work-roz-90-minute-bina-phone",
            "subtitle": "Har 5 minute mein notification check karne ki aadat hamari creativity ko kaise khatam karti hai.",
            "category": "Career & Padhai",
            "tags": ["productivity", "habits", "study"],
            "views": 98,
            "published_at": "2026-12-13 09:00:00",
            "html": """
<p>Kya aapne notice kiya hai ki aaj kal ek ghante lagatar padhna ya code likhna kitna mushkil lagta hai? Iski wajah hamari memory nahi, balki har 4 minute mein aane wala context switch hai.</p>
<p>Pichle ek mahine se main roz subah <strong>90-minute Focus Block</strong> follow kar rahi hoon:</p>
<ul>
<li>Phone doosre kamre mein silent par.</li>
<li>Ek clear goal — jaise "aaj ka draft complete karna hai".</li>
<li>Paani ki bottle aur ek notebook paas mein.</li>
</ul>
<p>Sirf do hafton mein aap mehsoos karenge ki aapka kaam jaldi bhi ho raha hai aur quality bhi behtar hui hai.</p>
""",
        },
    ]

    post_ids: list[int] = []
    for item in sample_posts:
        clean_html = sanitize_blog_html(item["html"])
        plain_text = extract_plain_text(clean_html)
        read_mins = estimate_read_time(plain_text)
        cur = db.execute(
            """
            INSERT INTO posts (
                author_id, title, slug, subtitle, content_html, content_text,
                cover_image, category, status, read_time_mins, views_count,
                created_at, updated_at, published_at
            )
            VALUES (?, ?, ?, ?, ?, ?, '', ?, 'published', ?, ?, ?, ?, ?)
            """,
            (
                author_ids[item["author"]],
                item["title"],
                item["slug"],
                item["subtitle"],
                clean_html,
                plain_text,
                item["category"],
                read_mins,
                item["views"],
                item["published_at"],
                item["published_at"],
                item["published_at"],
            ),
        )
        post_id = cur.lastrowid
        post_ids.append(post_id)
        for tag in item["tags"]:
            db.execute(
                "INSERT OR IGNORE INTO post_tags (post_id, tag) VALUES (?, ?)",
                (post_id, tag),
            )

    # Seed realistic engagement (likes, follows, comments)
    db.execute(
        "INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?, ?)",
        (author_ids["meera"], author_ids["aarav"]),
    )
    db.execute(
        "INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?, ?)",
        (author_ids["kabir"], author_ids["aarav"]),
    )
    db.execute(
        "INSERT OR IGNORE INTO follows (follower_id, following_id) VALUES (?, ?)",
        (author_ids["aarav"], author_ids["kabir"]),
    )

    for pid in post_ids:
        db.execute(
            "INSERT OR IGNORE INTO likes (user_id, post_id) VALUES (?, ?)",
            (author_ids["meera"], pid),
        )
        db.execute(
            "INSERT OR IGNORE INTO likes (user_id, post_id) VALUES (?, ?)",
            (author_ids["kabir"], pid),
        )

    db.execute(
        "INSERT INTO comments (post_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
        (
            post_ids[0],
            author_ids["meera"],
            "Bahut saaf aur practical guide hai Aarav! Bilkul sahi kaha ki perfection ka wait nahi karna chahiye.",
            "2026-12-10 12:00:00",
        ),
    )
    db.execute(
        "INSERT INTO comments (post_id, user_id, body, created_at) VALUES (?, ?, ?, ?)",
        (
            post_ids[2],
            author_ids["aarav"],
            "वाह कबीर भाई, पढ़कर सच में बनारस के घाट की ठंडक और सुकून महसूस हो गया!",
            "2026-12-12 09:30:00",
        ),
    )

    db.commit()
