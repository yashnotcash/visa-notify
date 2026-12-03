#!/usr/bin/env python3
"""
US visa slot NOTIFIER (notify-only, by design).

Watches PUBLIC official pages for signs that student-visa (F/M/J) appointments
in India have opened and pings you on Telegram. It never logs in to, polls or
books on the appointment portal: that breaks the portal's terms and gets
accounts blocked or appointments cancelled. You do the booking.

Usage:
  python3 monitor.py --test              # send a Telegram test message
  python3 monitor.py --once              # one check cycle, then exit
  python3 monitor.py --duration 3300     # loop for 55 min, then exit (GitHub Actions)
  python3 monitor.py                     # loop forever (laptop)

Secrets: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID env vars (used on GitHub Actions)
override the values in config.json. Stdlib only, Python 3.8+.
"""
import argparse, html, json, os, random, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.environ.get("MONITOR_CONFIG", os.path.join(HERE, "config.json"))
STATE_PATH = os.environ.get("MONITOR_STATE", os.path.join(HERE, "state.json"))
UA = "Mozilla/5.0 (personal visa-notifier; checks every few minutes)"
IST = timezone(timedelta(hours=5, minutes=30))
FAIL_ALERT_AT = 6            # consecutive failures before a warning
FAIL_REALERT_EVERY = 12 * 3600


def log(*a):
    print(datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"), *a, flush=True)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def to_text(raw):
    raw = re.sub(r"(?s)<!\[CDATA\[(.*?)\]\]>", lambda m: "\n" + m.group(1) + "\n", raw)  # RSS headlines
    raw = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", "\n", raw)
    raw = html.unescape(raw)
    lines = [re.sub(r"\s+", " ", l).strip() for l in raw.splitlines()]
    return [l for l in lines if l]


def telegram(cfg, text):
    tg = cfg.get("telegram", {})
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or tg.get("bot_token")
    chat = os.environ.get("TELEGRAM_CHAT_ID") or tg.get("chat_id")
    if not token or not chat or "PASTE" in str(token):
        raise RuntimeError("Telegram token/chat id missing (set secrets or config.json)")
    base = tg.get("api_base", "https://api.telegram.org")
    data = urllib.parse.urlencode({"chat_id": chat, "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    with urllib.request.urlopen(urllib.request.Request(f"{base}/bot{token}/sendMessage", data=data),
                                timeout=20) as r:
        return json.load(r).get("ok", False)


def notify(cfg, text, repeat=1):
    """Urgent alerts repeat so one missed buzz doesn't cost a slot."""
    for i in range(repeat):
        try:
            telegram(cfg, text)
        except Exception as e:
            log("telegram failed:", e)
        if i < repeat - 1:
            time.sleep(4)


# ---- checkers ---------------------------------------------------------------

def wait_time_snippets(src, raw):
    """{city: text following the city name} for each configured city."""
    lines = to_text(raw)
    out = {}
    n = src.get("context_lines", 6)
    cities = src.get("cities", [src.get("city", "New Delhi")])
    for city in cities:
        for i, l in enumerate(lines):
            if city.lower() in l.lower():
                row = [l]
                for nxt in lines[i + 1:i + n]:
                    # stop at the next watched city's row so changes don't bleed across
                    if any(c.lower() in nxt.lower() for c in cities if c != city):
                        break
                    row.append(nxt)
                out[city] = " | ".join(row)
                break
    return out


def keyword_lines(src, raw):
    kws = [k.lower() for k in src.get("keywords", ["appointment", "slot", "student visa", "F-1"])]
    return sorted({l for l in to_text(raw) if any(k in l.lower() for k in kws)})


def expedite_line(cfg):
    u = cfg.get("expedite_url")
    return f"\nExpedite request (after booking): {u}" if u else ""


def mark_problem(cfg, st, name, url, reason):
    st["fails"] = st.get("fails", 0) + 1
    log(f"[{name}] {reason} ({st['fails']} in a row)")
    now = time.time()
    if st["fails"] >= FAIL_ALERT_AT and now - st.get("last_fail_alert", 0) > FAIL_REALERT_EVERY:
        st["last_fail_alert"] = now
        notify(cfg, f"⚠️ Visa monitor: '{name}' keeps failing ({reason}). "
                    f"Other sources still run. Check it by hand: {url}")


def run_source(cfg, state, src):
    name, url = src["name"], src["url"]
    st = state.setdefault(name, {})
    try:
        raw = fetch(url)
    except Exception as e:
        mark_problem(cfg, st, name, url, f"fetch failed: {e}")
        return

    portal = cfg["portal_url"]
    if src["type"] == "wait_time":
        now = wait_time_snippets(src, raw)
        if not now:
            mark_problem(cfg, st, name, url, "no city found on page (layout changed or JS-only)")
            return
        old = st.get("fp") or {}
        changed = [c for c in now if c in old and old[c] != now[c]]
        st["fp"] = {**old, **now}
        if changed:
            # Every watched city is treated as equally urgent: any post works.
            lines = [f"📍 {c}\n  now: {now[c][:160]}\n  was: {old[c][:160]}" for c in changed]
            notify(cfg, f"🚨 {', '.join(changed).upper()}: student-visa wait time CHANGED\n"
                        + "\n".join(lines) +
                        f"\n\nOpen the portal now and check ALL cities: {portal}"
                        + expedite_line(cfg), repeat=3)
    elif src["type"] == "page_change":
        hits = keyword_lines(src, raw)
        old = st.get("fp")
        st["fp"] = hits
        if old is not None:
            new = [h for h in hits if h not in set(old)]
            if new:
                body = "\n".join("• " + n[:200] for n in new[:6])
                notify(cfg, f"🚨 {name}: new relevant text\n{body}\n{url}\n\nPortal: {portal}"
                            + expedite_line(cfg), repeat=2)
    else:
        log(f"[{name}] unknown source type {src['type']}")
        return
    st["fails"] = 0
    log(f"[{name}] ok")


def cycle(cfg, state):
    on_actions = bool(os.environ.get("GITHUB_ACTIONS"))
    for src in cfg["sources"]:
        if on_actions and src.get("skip_on_actions"):
            continue  # site blocks GitHub's servers; only checked when run on a laptop
        run_source(cfg, state, src)
        time.sleep(random.uniform(1, 3))
    meta = state.setdefault("_meta", {})
    now = time.time()
    if now - meta.get("last_beat", 0) > 86400:
        if meta.get("last_beat"):
            notify(cfg, "💚 Visa monitor still running (daily check-in).")
        meta["last_beat"] = now
    save_json(STATE_PATH, state)   # save every cycle: survives a killed job


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--duration", type=int, default=0, help="seconds to run, then exit")
    args = ap.parse_args()

    cfg = load_json(CONFIG_PATH, None)
    if not cfg:
        sys.exit("Missing config.json")

    if args.test:
        ok = telegram(cfg, "✅ Visa notifier test: alerts will arrive here.")
        print("sent" if ok else "Telegram rejected the message")
        sys.exit(0 if ok else 1)

    state = load_json(STATE_PATH, {})
    if not state:
        notify(cfg, "▶️ Visa monitor is live. First check is a baseline; "
                    "you'll be alerted on any change after this.")
    interval = max(int(cfg.get("interval_seconds", 240)), 180)  # floor: be polite
    deadline = time.time() + args.duration if args.duration else None
    log(f"watching {len(cfg['sources'])} sources every ~{interval}s"
        + (f" for {args.duration}s" if deadline else ""))
    while True:
        try:
            cycle(cfg, state)
        except Exception as e:
            log("cycle error:", e)
        if args.once:
            return
        sleep_for = interval + random.uniform(0, 30)
        if deadline and time.time() + sleep_for > deadline:
            log("duration reached, exiting cleanly")
            return
        time.sleep(sleep_for)


if __name__ == "__main__":
    main()
