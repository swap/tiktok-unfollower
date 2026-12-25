import json
import os
import random
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
import httpx

from . import xgnarly

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
PASS_WEB = "https://www.tiktok.com/passport/web/account/info/"
PASS_API = "https://api.tiktokv.com/passport/account/info/v2/"
PAGE = "https://www.tiktok.com/foryou"
ROOT = Path(__file__).resolve().parent.parent
KEYS = [
    "TIKTOK_SESSIONID",
    "TIKTOK_SESSIONID_SS",
    "TIKTOK_SID_TT",
    "TIKTOK_SID_GUARD",
    "TIKTOK_UID_TT",
    "TIKTOK_UID_TT_SS",
    "TIKTOK_TTWID",
    "TIKTOK_MSTOKEN",
    "TIKTOK_ODIN_TT",
    "TIKTOK_MULTI_SIDS",
    "TIKTOK_PASSPORT_CSRF_TOKEN",
    "TIKTOK_PASSPORT_CSRF_TOKEN_DEFAULT",
    "TIKTOK_TT_CSRF_TOKEN",
]
COOKIES = {
    "sessionid": "TIKTOK_SESSIONID",
    "sessionid_ss": "TIKTOK_SESSIONID_SS",
    "sid_tt": "TIKTOK_SID_TT",
    "sid_guard": "TIKTOK_SID_GUARD",
    "uid_tt": "TIKTOK_UID_TT",
    "uid_tt_ss": "TIKTOK_UID_TT_SS",
    "ttwid": "TIKTOK_TTWID",
    "msToken": "TIKTOK_MSTOKEN",
    "odin_tt": "TIKTOK_ODIN_TT",
    "multi_sids": "TIKTOK_MULTI_SIDS",
    "passport_csrf_token": "TIKTOK_PASSPORT_CSRF_TOKEN",
    "passport_csrf_token_default": "TIKTOK_PASSPORT_CSRF_TOKEN_DEFAULT",
    "tt_csrf_token": "TIKTOK_TT_CSRF_TOKEN",
}
ENV2C = {v: k for k, v in COOKIES.items()}


def env(key, default=""):
    return (os.environ.get(key) or default).strip().strip('"')


def read_env(path):
    path = Path(path)
    out = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if " #" in v:
            v = v.split(" #", 1)[0].strip()
        out[k.strip()] = v
    return out


def write_env(path, data):
    lines = [f"{k}={data.get(k, '')}" for k in KEYS]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def jar(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return {}
    out = {}
    for item in data:
        name = item.get("name")
        if name in COOKIES and item.get("value") is not None:
            out[name] = str(item["value"])
    return out


def fill_env(folder=None):
    folder = Path(folder or ROOT)
    path = folder / ".env"
    data = read_env(path)
    if not any(k.startswith("TIKTOK_") and not data.get(k) for k in KEYS):
        return data, False
    cookie_path = None
    candidates = [folder / "cookies.json", *folder.glob("*.json")]
    for p in candidates:
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(raw, list) and raw and isinstance(raw[0], dict) and "name" in raw[0]:
            cookie_path = p
            break
    if not cookie_path:
        return data, False
    bag = jar(cookie_path)
    changed = False
    for cname, ekey in COOKIES.items():
        if bag.get(cname) and not data.get(ekey):
            data[ekey] = bag[cname]
            changed = True
    if changed:
        write_env(path, data)
    return data, changed


def load_env(folder=None):
    folder = Path(folder or ROOT)
    data, _ = fill_env(folder)
    data.update(read_env(folder / ".env"))
    for k in KEYS:
        cur = (os.environ.get(k) or "").strip().strip('"').strip("'")
        if cur:
            continue
        v = (data.get(k) or "").strip().strip('"').strip("'")
        if v:
            os.environ[k] = v
    return {k: env(k) for k in KEYS}


def jar_env():
    return {cname: env(ekey) for ekey, cname in ENV2C.items() if env(ekey)}


class Auth:
    def __init__(self, cookies=None):
        self.cookies = {k: v for k, v in (cookies or jar_env()).items() if v}
        self.user = {}
        self.csrf = ""
        self.client = self._client()

    def _client(self):
        if curl_requests is not None:
            return curl_requests.Session(impersonate="chrome", timeout=30.0, headers=self.base())
        return httpx.Client(timeout=30.0, follow_redirects=True, headers=self.base())

    def base(self):
        h = {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.tiktok.com/",
            "Origin": "https://www.tiktok.com",
        }
        if self.cookies.get("msToken"):
            h["X-Ms-Token"] = self.cookies["msToken"]
        return h

    def cstr(self):
        return "; ".join(f"{k}={v}" for k, v in self.cookies.items() if v)

    def headers(self, extra=None):
        h = dict(self.base())
        h["Cookie"] = self.cstr()
        if extra:
            h.update(extra)
        return h

    def did(self):
        ttwid = self.cookies.get("ttwid", "")
        if not ttwid:
            return str(random.randint(7000000000000000000, 7999999999999999999))
        if "1%7C" in ttwid:
            head = ttwid.replace("1%7C", "", 1).split("%7C")[0]
            if head.isdigit():
                return head
        return str(random.randint(7000000000000000000, 7999999999999999999))

    def params(self, extra=None):
        base = {
            "WebIdLastTime": str(int(time.time()) - 3600),
            "aid": "1988",
            "app_language": "en",
            "app_name": "tiktok_web",
            "browser_language": "en-US",
            "browser_name": "Mozilla",
            "browser_online": "true",
            "browser_platform": "Win32",
            "browser_version": UA.split("Mozilla/", 1)[-1],
            "channel": "tiktok_web",
            "cookie_enabled": "true",
            "data_collection_enabled": "true",
            "device_id": self.did(),
            "device_platform": "web_pc",
            "focus_state": "true",
            "from_page": "user",
            "history_len": "2",
            "isNonPersonalized": "false",
            "is_fullscreen": "false",
            "is_page_visible": "true",
            "os": "windows",
            "priority_region": "MA",
            "referer": "",
            "region": "MA",
            "root_referer": "",
            "screen_height": "900",
            "screen_width": "1400",
            "tz_name": "Africa/Casablanca",
            "user_is_login": "true",
            "webcast_language": "en",
        }
        if extra:
            base.update(extra)
        return base

    def sign(self, params, body=b"", page=None):
        pairs = [(k, str(v)) for k, v in params.items()]
        return xgnarly.sign(
            pairs,
            UA,
            ms_token=self.cookies.get("msToken", ""),
            body=body,
            page=page,
        )

    def signed_get(self, url, params, referer=None, page=None):
        query = self.sign(params, page=page)
        extra = {"Referer": referer} if referer else None
        return self.client.get(f"{url}?{query}", headers=self.headers(extra))

    def signed_post(self, url, params, data=None, referer=None, page=None):
        body = urlencode(data).encode("utf-8") if data else b""
        query = self.sign(params, body=body, page=page)
        extra = {"Accept": "application/json, text/plain, */*"}
        token = self.csrf or self.cookies.get("tt_csrf_token", "")
        if token:
            extra["tt-csrf-token"] = token
        if body:
            extra["Content-Type"] = "application/x-www-form-urlencoded"
        if referer:
            extra["Referer"] = referer
        kwargs = {"content": body} if body else {}
        return self.client.post(f"{url}?{query}", headers=self.headers(extra), **kwargs)

    def absorb(self, r):
        fresh = r.headers.get("x-ms-token") or r.cookies.get("msToken")
        if fresh:
            self.cookies["msToken"] = fresh
        return bool(fresh)

    def ok_sess(self):
        return bool(self.cookies.get("sessionid") or self.cookies.get("sid_tt"))

    def from_pass(self, url=None):
        url = url or PASS_API
        try:
            r = self.client.get(url, params={"aid": "1459", "app_name": "tiktok_web"}, headers=self.headers())
            data = r.json().get("data") or {}
            if data.get("error_code") or data.get("name") == "session_expired":
                return False
            uid = data.get("user_id_str") or data.get("user_id")
            if not uid and not data.get("username"):
                return False
            self.user = {
                "id": str(uid) if uid else "",
                "username": data.get("username") or "",
                "nickname": data.get("screen_name") or data.get("name") or "",
                "secUid": data.get("sec_user_id") or "",
            }
            return True
        except Exception:
            return False

    def from_page(self):
        try:
            r = self.client.get(PAGE, headers=self.headers({"Accept": "text/html"}))
            if r.cookies.get("tt_csrf_token"):
                self.cookies["tt_csrf_token"] = r.cookies["tt_csrf_token"]
            m = re.search(
                r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">(.*?)</script>',
                r.text,
            )
            if not m:
                if not self.csrf:
                    tok = re.search(r'"csrfToken"\s*:\s*"([^"]+)"', r.text)
                    if tok:
                        self.csrf = tok.group(1)
                return False
            scope = json.loads(m.group(1)).get("__DEFAULT_SCOPE__", {})
            ctx = scope.get("webapp.app-context", {})
            if ctx.get("csrfToken"):
                self.csrf = ctx["csrfToken"]
            user = ctx.get("user")
            if not isinstance(user, dict) or not user.get("uid"):
                return False
            self.user = {
                "id": str(user["uid"]),
                "username": user.get("uniqueId") or "",
                "nickname": user.get("nickName") or user.get("nickname") or "",
                "secUid": user.get("secUid") or "",
            }
            return True
        except Exception:
            return False

    def from_sids(self):
        mid = self.cookies.get("multi_sids") or ""
        uid = ""
        if "%3A" in mid:
            uid = mid.split("%3A", 1)[0]
        elif ":" in mid:
            uid = mid.split(":", 1)[0]
        if not uid.isdigit():
            return False
        self.user = {"id": uid, "username": "", "nickname": "", "secUid": ""}
        return True

    def login(self):
        if not self.ok_sess():
            return False
        if self.from_pass(PASS_API) or self.from_pass(PASS_WEB):
            if not self.csrf:
                self.from_page()
            return True
        if self.from_page():
            return True
        return self.from_sids()

    def close(self):
        self.client.close()


def load_auth(folder=None):
    folder = Path(folder or ROOT)
    load_env(folder)
    return Auth(cookies=jar_env())
