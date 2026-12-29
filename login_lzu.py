#!/usr/bin/env python3
"""兰州大学校园网自动认证，支持 Windows 登录后静默运行。"""

import json
import os
import subprocess
import sys
import time

AUTH_URL = "http://10.10.0.166/srun_portal_pc?ac_id=2&theme=pro"

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "login_lzu.log")
LOG_LIMIT = 256 * 1024


def read_config():
    try:
        with open(os.path.join(BASE, "config.json"), encoding="utf-8-sig") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            return None
        for key in ("username", "password"):
            if not isinstance(cfg.get(key), str) or not cfg[key].strip():
                return None
        if cfg.get("domain") not in ("", "@study"):
            return None
        return cfg
    except (OSError, ValueError):
        return None


def rotate_log():
    # Once per run, before the worker starts. Keep exactly one previous log.
    try:
        if os.path.getsize(LOG) >= LOG_LIMIT:
            os.replace(LOG, LOG + ".1")
    except OSError:
        # A missing, locked or read-only log must not prevent login.
        pass


def log(msg, *args):
    t = time.strftime("%Y-%m-%d %H:%M:%S")
    line = msg if not args else msg % args
    print(f"[{t}] {line}")
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{t}] {line}\n")
    except Exception:
        pass


def launch_browser_worker():
    # The task starts pythonw.exe (GUI subsystem). Give the worker and its
    # console children an invisible console from creation, including Node.
    python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    return subprocess.call(
        [python, os.path.abspath(__file__), "--authenticate"],
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def get_ssid():
    try:
        r = subprocess.run(
            [os.path.join(os.environ["SystemRoot"], "System32", "netsh.exe"),
             "wlan", "show", "interfaces"], timeout=5,
            capture_output=True, text=True, encoding="gbk", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        for line in r.stdout.splitlines():
            line = line.strip()
            key, _, value = line.partition(":")
            if key.strip() == "SSID":
                return value.strip()
    except Exception:
        pass
    return ""


def portal_data(raw):
    # The school returns JSON or JSONP. Only decode data, never run the callback.
    try:
        data = json.loads(raw[raw.index(b"{"):raw.rindex(b"}") + 1])
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def portal_online():
    """True/False for a known session state, None if the portal is unavailable."""
    from http.client import HTTPConnection, HTTPException
    from urllib.parse import urlsplit

    conn = HTTPConnection(urlsplit(AUTH_URL).netloc, timeout=0.9)
    try:
        path = "/cgi-bin/rad_user_info?callback=checkStatus&_=%d" % (time.time_ns() // 1000000)
        conn.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = conn.getresponse()
        if response.status == 200:
            data = portal_data(response.read(32768))
            if data.get("error") == "ok" and data.get("user_name"):
                return True
            if data.get("error") == "not_online_error" or data.get("res") == "not_online_error":
                return False
    except (OSError, HTTPException):
        pass
    finally:
        conn.close()
    return None


def need_login():
    # A captive portal may return a login form with HTTP 200. Do not follow
    # redirects, use the system proxy, or treat arbitrary HTML as success.
    from http.client import HTTPConnection, HTTPException
    from threading import Event, Thread

    online = Event()

    def probe(host, path, status, body):
        conn = HTTPConnection(host, timeout=1.25)
        try:
            conn.request("GET", path, headers={"Cache-Control": "no-cache"})
            response = conn.getresponse()
            if response.status == status and response.read(64).strip() == body:
                online.set()
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()

    # Bound DNS waits too. A successful probe can finish the check immediately.
    for target in (
        ("connectivitycheck.platform.hicloud.com", "/generate_204", 204, b""),
        ("www.msftconnecttest.com", "/connecttest.txt", 200, b"Microsoft Connect Test"),
    ):
        Thread(target=probe, args=target, daemon=True).start()
    return not online.wait(1.5)


def has_session():
    state = portal_online()
    if state is None:
        log("campus status unavailable, checking Internet")
        return not need_login()
    return state


def do_login(force=False):
    cfg = read_config()
    if cfg is None:
        log("Missing or invalid config.json, login skipped")
        return False

    from playwright.sync_api import sync_playwright, Error as BrowserError

    from urllib.parse import urlsplit, parse_qs

    log("launching headless Chromium...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-proxy-server"])
        try:
            page = browser.new_page()
            page.set_default_timeout(10000)
            # An SSID can be present before DHCP and the route are ready.
            # Only navigation is retried, never credential submission.
            until = time.monotonic() + 18
            for delay in (0, 0.6, 1.2, 2, 4, 6):
                if delay:
                    time.sleep(min(delay, max(0, until - time.monotonic())))
                    if not force and get_ssid() not in ("LZU", "iLZU"):
                        log("Wi-Fi changed while waiting for portal")
                        return False
                try:
                    remaining_ms = int(1000 * (until - time.monotonic()))
                    if remaining_ms <= 0:
                        log("campus portal timed out, no submission")
                        return has_session()
                    log("opening campus portal...")
                    response = page.goto(AUTH_URL, timeout=min(10000, remaining_ms))
                    if response and response.ok:
                        break
                except BrowserError:
                    pass
            else:
                log("campus portal unavailable, no submission")
                return has_session()

            # The portal opens on SSO. Its account tab uses a plain "data"
            # attribute, not a data-* attribute. Older themes may differ.
            if page.url.split("/", 3)[:3] != AUTH_URL.split("/", 3)[:3]:
                log("unexpected portal origin, no credentials submitted")
                return False
            try:
                if not force and portal_online() is True:
                    log("session became active during browser startup, no submission")
                    return True
                button = page.locator("#login-account")
                if not button.is_visible():
                    tab = page.locator('.tab-item[data="account"], .tab-item[data-data="account"]')
                    if not tab.count():
                        tab = page.get_by_text("账号认证", exact=True)
                    if tab.count():
                        tab.first.evaluate("el => el.click()")
                        log("selected account login tab")
                    else:
                        log("account tab not found, waiting for form")
                button.wait_for(state="visible")
                page.locator("#username").wait_for(state="visible")
                page.locator("#password").wait_for(state="visible")
            except BrowserError:
                log("login form unavailable, no credentials submitted")
                return has_session()

            if not force and get_ssid() not in ("LZU", "iLZU"):
                log("Wi-Fi changed, no credentials submitted")
                return False

            # Recheck just before the click in case of a concurrent manual login.
            if not force and portal_online() is True:
                log("session already active before click, no submission")
                return True

            replies = []

            def capture_reply(response):
                url = urlsplit(response.url)
                if (url.netloc == urlsplit(AUTH_URL).netloc and url.path == "/cgi-bin/srun_portal"
                        and parse_qs(url.query).get("action") == ["login"]):
                    replies.append(response)

            page.on("response", capture_reply)
            # Pass values separately from JS source. Check the origin again
            # immediately before filling. Some portal versions use id="domain realSelect".
            submitted = page.evaluate("""({url, user, password, domain}) => {
                if (location.origin !== new URL(url).origin) return false;
                const u = document.querySelector('#username');
                const p = document.querySelector('#password');
                const btn = document.querySelector('#login-account');
                const sel = document.querySelector('select#domain, select.domain, select[id~="domain"]');
                if (!u || !p || !btn || btn.disabled || (domain && !sel)) return false;
                if (sel) {
                    sel.value = domain;
                    sel.dispatchEvent(new Event('change', {bubbles: true}));
                    const item = [...document.querySelectorAll('.select-items div')]
                        .find(el => el.dataset.value === domain);
                    if (item) item.click();
                    if (sel.value !== domain) return false;
                }
                for (const [input, value] of [[u, user], [p, password]]) {
                    input.value = value;
                    input.dispatchEvent(new Event('input', {bubbles: true}));
                    input.dispatchEvent(new Event('change', {bubbles: true}));
                }
                btn.click();
                return true;
            }""", dict(url=AUTH_URL, user=cfg["username"], password=cfg["password"], domain=cfg["domain"]))
            if not submitted:
                log("portal form or domain mismatch, no login submitted")
                return False
            log("login button clicked, waiting for portal confirmation")
            # Check the browser's own login response separately from session state.
            # Never record response bodies, query strings or personal details.
            acknowledged = False
            for ms in (250, 500, 1000, 2000, 3500, 5000):
                page.wait_for_timeout(ms)
                while replies:
                    reply = replies.pop()
                    try:
                        if reply.ok and portal_data(reply.body()).get("error") == "ok":
                            acknowledged = True
                    except BrowserError:
                        pass
                if has_session():
                    if acknowledged:
                        log("automatic login confirmed by portal response")
                    else:
                        log("online after click, login source unconfirmed")
                    return True
            log("no active session after login attempt")
            return False
        finally:
            browser.close()


def main():
    if "--check-config" in sys.argv:
        return 0 if read_config() is not None else 1
    if "--check" in sys.argv:
        return int(need_login())
    if "--authenticate" in sys.argv:
        return 0 if do_login() else 1

    silent = "--silent" in sys.argv
    force = "--force" in sys.argv
    rotate_log()
    log("=== LZU AutoLogin (%s) ===", sys.executable)
    if not force:
        ssid = get_ssid()
        if silent and not ssid:
            log("Waiting up to 45s for Wi-Fi...")
            deadline = time.monotonic() + 45
            delay = 0.4
            while not ssid and time.monotonic() < deadline:
                time.sleep(min(delay, max(0, deadline - time.monotonic())))
                ssid = get_ssid()
                delay = min(2, delay * 1.5)
        if ssid not in ("LZU", "iLZU"):
            log("Not campus Wi-Fi, skip" if ssid else "No SSID detected, skip")
            return 0
        log("SSID: '%s'", ssid)
        if has_session():
            log("already online, no submission")
            return 0

    if silent:
        return launch_browser_worker()
    return 0 if do_login(force=force) else 1


if __name__ == "__main__":
    started = time.monotonic()
    try:
        result = main()
    except Exception as exc:
        if not ("--silent" in sys.argv or "--authenticate" in sys.argv):
            raise
        # Browser errors may contain page data. Keep only the error type.
        log("AutoLogin error: %s", type(exc).__name__)
        result = 1
    if "--silent" in sys.argv:
        log("login_lzu.py exit %d (%.2fs)", result, time.monotonic() - started)
    sys.exit(result)
