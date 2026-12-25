# tiktok-unfollow

TikTok mass unfollow utility for personal and educational use.

The project fetches your following list from TikTok, displays a Rich interface with mode selection, and unfollows accounts with built-in rate-limit safety.

## Disclaimer

This project is provided for **personal and educational purposes only**.

* This project is **not affiliated with, endorsed by, sponsored by, or officially connected to TikTok or ByteDance Ltd.**
* You are solely responsible for how you use this software and for ensuring that your use complies with applicable laws, regulations, and TikTok's terms and policies.
* The software may interact with TikTok accounts using authenticated sessions. Improper use of automated requests or session credentials may result in restrictions, suspension, or termination of an account.
* **Never share your session credentials or cookies with anyone.** Treat them as sensitive authentication credentials.
* The software is provided **"as is"**, without warranties of any kind. The authors and contributors are not responsible for account restrictions, data loss, service interruptions, or other consequences resulting from its use.
* Use only accounts that you own or have explicit authorization to access.

By using this software, you acknowledge and accept these risks and responsibilities.

Released under the **MIT License**. See [LICENSE](LICENSE).

## stack

- [Python](https://www.python.org) 3.12+
- [curl_cffi](https://github.com/lexiforest/curl_cffi) (browser TLS impersonation)
- [httpx](https://www.python-httpx.org) (fallback HTTP client)
- [Rich](https://rich.readthedocs.io)
- [Docker](https://www.docker.com) (optional)

## modes

| # | mode | what it does |
| - | ---- | ------------ |
| 1 | **all** | unfollow everyone |
| 2 | **whitelist** | unfollow everyone except usernames listed in `users.txt` |
| 3 | **friends** | unfollow everyone except mutuals (people who follow you back) |

## safety

- 3–6 s random delay + jitter between each unfollow
- burst pause (60–120 s) every 8 actions
- hard cap of 180 unfollows per hour
- automatic backoff (5–15 min) on rate-limit or risk responses
- Ctrl+C gracefully stops mid-run

## usage

### normal

1. Download / clone the project
2. Install [Python](https://www.python.org/downloads/) (3.12+)
3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Export TikTok cookies after logging in with [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm)

5. Copy env and fill cookies:

```bash
cp .env.example .env
```

Paste into `.env` using the exact `TIKTOK_*` labels, or drop a `cookies.json` in the same folder as `main.py` (auto-fills empty `.env` keys).

6. (Optional) Edit `users.txt` to whitelist accounts — one username per line, `@` prefix is optional:

```
@bestfriend
cool_creator
```

7. Run:

```bash
python main.py
```

Pick a mode from the menu and it runs with a live progress panel.

### docker

```bash
docker build -f dockerfile -t uf .
docker run --env-file .env uf python main.py -docker friends
```

A mode is required: `all`, `whitelist` or `friends` (plain logs, no Rich).

Same mode locally: `python main.py -docker friends`  
Rich UI locally: `python main.py`

## Support

Feel free to support me or the project on Ko-fi:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/E1E01DZ4X3)
