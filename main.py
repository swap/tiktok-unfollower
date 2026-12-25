import sys
import time
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

DOCKER = "-docker" in sys.argv

from funcs.auth import load_auth
from funcs.unfollow import Unfollower
from funcs.panel import menu, progress_view


def _stamp():
    return datetime.now(tz=timezone.utc).strftime("%H:%M:%S")


def launch(docker=False):
    if docker and not any(m in sys.argv for m in ("all", "whitelist", "friends")):
        print("docker mode needs a mode: all, whitelist or friends")
        sys.exit(1)
    auth = load_auth(ROOT)
    if not auth.ok_sess():
        print("login failed: no TIKTOK_SESSIONID / TIKTOK_SID_TT in env, .env, or cookies.json")
        sys.exit(1)
    if not auth.login():
        print("login failed: cookies present but TikTok rejected the session (expired or invalid)")
        sys.exit(1)
    who = auth.user.get("username") or auth.user.get("id") or "?"
    if docker:
        mode = next(m for m in ("all", "whitelist", "friends") if m in sys.argv)
    else:
        mode = menu(who)
    uf = Unfollower(auth)
    events = []
    started = int(time.time())
    def note(msg):
        events.append({"t": _stamp(), "m": msg})
        del events[:-50]
    if docker:
        note(f"started docker mode as @{who}, mode={mode}")
        uf.run(mode, note)
    else:
        from rich.live import Live
        worker = threading.Thread(target=uf.run, args=(mode, note), daemon=True)
        worker.start()
        try:
            with Live(progress_view(uf, events, started, who), refresh_per_second=4, screen=True) as live:
                while worker.is_alive():
                    live.update(progress_view(uf, events, started, who))
                    time.sleep(0.25)
                live.update(progress_view(uf, events, started, who))
                time.sleep(2)
        except KeyboardInterrupt:
            uf.stopped = True
            note("interrupted, waiting for current action...")
            worker.join(timeout=30)
    auth.close()
    print(f"\ndone: {len(uf.done)} unfollowed, {len(uf.skipped)} skipped, {len(uf.failed)} failed")


if __name__ == "__main__":
    launch(docker=DOCKER)
