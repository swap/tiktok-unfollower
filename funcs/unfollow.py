import random
import time
from pathlib import Path
from .auth import Auth

HOST = "https://www.tiktok.com"
API = "https://www.tiktok.com/api"
FOLLOWING_API = f"{API}/user/list/"
UNFOLLOW_API = f"{API}/commit/follow/user/"
SCENE_FOLLOWING = 21
SCENE_FOLLOWERS = 67
BASE_DELAY = (3, 6)
BURST_CAP = 8
BURST_PAUSE = (60, 120)
HOURLY_CAP = 180
HOURLY_WINDOW = 3600
JITTER = (0.5, 2.0)
BACKOFF_CODES = {0: 0, 2154: 300, 3002325: 600, 3002282: 900}
SKIP_WORDS = ("rate", "limit", "banned", "forbid", "block", "spam", "risk", "verify", "captcha")


def _load_whitelist(path):
    p = Path(path)
    if not p.is_file():
        return set()
    out = set()
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip().lstrip("@").lower()
        if line:
            out.add(line)
    return out


class FetchError(RuntimeError):
    pass


class Unfollower:
    def __init__(self, auth):
        self.auth = auth
        self.following = []
        self.followers = set()
        self.done = []
        self.skipped = []
        self.failed = []
        self.hourly_log = []
        self.burst_count = 0
        self.stopped = False

    def _hourly_ok(self):
        now = time.monotonic()
        self.hourly_log = [t for t in self.hourly_log if now - t < HOURLY_WINDOW]
        return len(self.hourly_log) < HOURLY_CAP

    def _record_action(self):
        self.hourly_log.append(time.monotonic())
        self.burst_count += 1

    def _sleep(self, note):
        if self.burst_count >= BURST_CAP:
            wait = random.uniform(*BURST_PAUSE)
            note(f"burst pause {int(wait)}s")
            time.sleep(wait)
            self.burst_count = 0
            return
        wait = random.uniform(*BASE_DELAY) + random.uniform(*JITTER)
        time.sleep(wait)

    def _backoff(self, code, msg, note):
        low = msg.lower() if msg else ""
        if any(w in low for w in SKIP_WORDS):
            wait = max(300, BACKOFF_CODES.get(code, 300))
            note(f"rate-limit detected ({msg}), backing off {wait}s")
            time.sleep(wait)
            self.burst_count = 0
            return True
        if code in BACKOFF_CODES and BACKOFF_CODES[code] > 0:
            wait = BACKOFF_CODES[code]
            note(f"error {code}, backing off {wait}s")
            time.sleep(wait)
            self.burst_count = 0
            return True
        return False

    def _fetch_list(self, note, scene, label, max_pages=200):
        uname = self.auth.user.get("username") or ""
        own_id = str(self.auth.user.get("id") or "")
        page_path = f"www.tiktok.com/@{uname}" if uname else "www.tiktok.com/foryou"
        cursor = "0"
        out = {}
        for page in range(1, max_pages + 1):
            params = self.auth.params({
                "secUid": self.auth.user.get("secUid") or "",
                "count": "30",
                "maxCursor": "0",
                "minCursor": cursor,
                "isNonPersonalized": "false",
                "odinId": own_id,
                "scene": str(scene),
            })
            r = self.auth.signed_get(
                FOLLOWING_API,
                params,
                referer=f"{HOST}/@{uname}",
                page=page_path,
            )
            fresh = self.auth.absorb(r)
            if r.status_code != 200 or not r.content:
                raise FetchError(f"{label} page {page}: http {r.status_code}, {len(r.content)} bytes, new msToken={fresh}, got {len(out)} so far")
            try:
                data = r.json()
            except ValueError:
                raise FetchError(f"{label} page {page}: invalid json")
            code = data.get("statusCode", data.get("status_code", 0))
            if code or "userList" not in data:
                raise FetchError(f"{label} page {page}: code {code} {data.get('status_msg') or 'no userList'}")
            before = len(out)
            for u in data["userList"] or []:
                info = u.get("user") or {}
                user_id = str(info.get("id") or "")
                if user_id:
                    out[user_id] = {
                        "id": user_id,
                        "uniqueId": (info.get("uniqueId") or "").lower(),
                        "nickname": info.get("nickname") or "",
                        "secUid": info.get("secUid") or "",
                        "relation": info.get("relation"),
                    }
            note(f"{label} page {page}: total {len(out)}, new msToken={fresh}")
            if not data.get("hasMore"):
                return list(out.values())
            nxt = str(data.get("minCursor") or "0")
            if nxt in ("0", cursor) or len(out) == before:
                raise FetchError(f"{label} page {page}: pagination stuck at {len(out)}")
            cursor = nxt
            time.sleep(random.uniform(1.5, 3.0))
        raise FetchError(f"{label}: more than {max_pages} pages")

    def fetch_following(self, note):
        self.following = self._fetch_list(note, SCENE_FOLLOWING, "following")
        return self.following

    def fetch_followers(self, note):
        self.followers = {u["id"] for u in self._fetch_list(note, SCENE_FOLLOWERS, "followers")}
        return self.followers

    def is_mutual(self, u):
        return u["relation"] == 2 or u["id"] in self.followers

    def _do_unfollow(self, user, note):
        uid = user["id"]
        sec_uid = user.get("secUid") or ""
        own = self.auth.user
        own_id = str(own.get("id") or "")
        page_path = f"www.tiktok.com/@{own.get('username') or user.get('uniqueId', '')}"
        params = self.auth.params({
            "type": "0",
            "action_type": "0",
            "user_id": uid,
            "sec_user_id": sec_uid,
            "from": "18",
            "channel_id": "0",
            "from_pre": "0",
            "fromWeb": "1",
            "odinId": own_id,
        })
        try:
            r = self.auth.signed_post(
                UNFOLLOW_API,
                params,
                referer=f"{HOST}/@{user.get('uniqueId', '')}",
                page=page_path,
            )
        except Exception as e:
            return {"ok": False, "code": -1, "msg": str(e)}
        if r.status_code in (401, 403):
            return {"ok": False, "code": -3, "msg": "login required"}
        try:
            data = r.json()
        except Exception:
            return {"ok": False, "code": -7, "msg": "invalid response"}
        code = data.get("status_code", -1)
        msg = data.get("status_msg", "")
        return {"ok": code == 0, "code": code, "msg": msg}

    def run(self, mode, note, whitelist_path="users.txt"):
        whitelist = set()
        if mode == "whitelist":
            whitelist = _load_whitelist(whitelist_path)
            note(f"whitelist: {len(whitelist)} users")
        if mode == "whitelist" and not whitelist:
            note("users.txt is missing or empty, stopping")
            return
        try:
            self.fetch_following(note)
            if mode == "friends":
                self.fetch_followers(note)
        except Exception as exc:
            note(f"list incomplete, nothing unfollowed: {exc}")
            return
        targets = []
        for u in self.following:
            uname = u["uniqueId"]
            uid = u["id"]
            if mode == "whitelist" and (uname in whitelist or uid in whitelist):
                self.skipped.append(u)
                continue
            if mode == "friends":
                if self.is_mutual(u):
                    self.skipped.append(u)
                    continue
            targets.append(u)
        note(f"will unfollow {len(targets)}, skip {len(self.skipped)}")
        for i, user in enumerate(targets):
            if self.stopped:
                note("stopped by user")
                break
            if not self._hourly_ok():
                note("hourly cap hit, waiting 10 minutes")
                time.sleep(600)
                continue
            uname = user.get("uniqueId") or user["id"]
            result = self._do_unfollow(user, note)
            if result["ok"]:
                self.done.append(user)
                self._record_action()
                note(f"[{i+1}/{len(targets)}] unfollowed @{uname}")
            else:
                backed = self._backoff(result["code"], result["msg"], note)
                if result["code"] == -3:
                    note("session expired, stopping")
                    break
                if not backed:
                    self.failed.append(user)
                    note(f"[{i+1}/{len(targets)}] failed @{uname}: {result['msg']}")
                else:
                    targets.append(user)
            self._sleep(note)
        note(f"done: {len(self.done)} unfollowed, {len(self.skipped)} skipped, {len(self.failed)} failed")
