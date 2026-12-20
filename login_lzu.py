#!/usr/bin/env python3
"""兰州大学校园网自动认证，支持 Windows 登录后静默运行。"""

import os
import subprocess
import sys
import time

AUTH_URL = "http://10.10.0.166/srun_portal_pc?ac_id=2&theme=pro"

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "login_lzu.log")
LOG_LIMIT = 256 * 1024


def read_config():
    import json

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


def need_login():
    # A captive portal may return a login form with HTTP 200. Do not follow
    # redirects, use the system proxy, or treat arbitrary HTML as success.
    from http.client import HTTPConnection, HTTPException

    for host, path, status, body in (
        ("connectivitycheck.platform.hicloud.com", "/generate_204", 204, b""),
        ("www.msftconnecttest.com", "/connecttest.txt", 200, b"Microsoft Connect Test"),
    ):
        conn = HTTPConnection(host, timeout=3)
        try:
            conn.request("GET", path, headers={"Cache-Control": "no-cache"})
            response = conn.getresponse()
            if response.status == status and response.read(64).strip() == body:
                return False
        except (OSError, HTTPException):
            continue
        finally:
            conn.close()
    return True


def do_login(force=False):
    cfg = read_config()
    if cfg is None:
        log("Missing or invalid config.json, login skipped")
        return False

    from playwright.sync_api import sync_playwright, Error as BrowserError

    log("launching headless Chromium...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-proxy-server"])
        try:
            page = browser.new_page()
            page.set_default_timeout(10000)
            for attempt in range(2):
                try:
                    log("opening campus portal...")
                    response = page.goto(AUTH_URL)
                    if response and response.ok:
                        break
                except BrowserError:
                    pass
                if attempt:
                    log("campus portal unavailable")
                    return False
                time.sleep(3)

            # Wait for the form instead of guessing its load time. The portal
            # may display an online account page if Wi-Fi recovered meanwhile.
            try:
                if page.url.split("/", 3)[:3] != AUTH_URL.split("/", 3)[:3]:
                    log("unexpected portal origin, no credentials submitted")
                    return False
                page.evaluate("""() => {
                    const tab = document.querySelector('.tab-item[data-data="account"]');
                    if (tab) tab.click();
                }""")
                page.locator("#login-account").wait_for(state="visible")
                page.locator("#password").wait_for(state="visible")
            except BrowserError:
                log("login form unavailable, checking connection")
                return not need_login()

            if not force and get_ssid() not in ("LZU", "iLZU"):
                log("Wi-Fi changed, no credentials submitted")
                return False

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
            log("login submitted, checking connection")
            # One submission only. Stop at the first verified connection.
            for delay in (1, 2, 4, 5):
                time.sleep(delay)
                if not need_login():
                    log("verify: online")
                    return True
            log("still offline after login attempt")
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
            for _ in range(9):
                time.sleep(5)
                ssid = get_ssid()
                if ssid:
                    break
        if ssid not in ("LZU", "iLZU"):
            log("Not campus Wi-Fi, skip" if ssid else "No SSID detected, skip")
            return 0
        log("SSID: '%s'", ssid)
        if not need_login():
            log("already online, skip")
            return 0

    if silent:
        return launch_browser_worker()
    return 0 if do_login(force=force) else 1


if __name__ == "__main__":
    try:
        result = main()
    except Exception as exc:
        if not ("--silent" in sys.argv or "--authenticate" in sys.argv):
            raise
        # Browser errors may contain page data. Keep only the error type.
        log("AutoLogin error: %s", type(exc).__name__)
        result = 1
    if "--silent" in sys.argv:
        log("login_lzu.py exit %d", result)
    sys.exit(result)
