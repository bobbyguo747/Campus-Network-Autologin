#!/usr/bin/env python3
"""
LZU Auto Login - Playwright Chromium
Opens headless browser, fills login form via JS, submits, runs actual JS encryption
Works even when session/cookie is cached
"""

import os, subprocess, sys, time
from playwright.sync_api import sync_playwright

##--------------------------------------------------------------------------运行前按照下面的提示修改配置
AUTH_URL = "http://10.10.0.166/srun_portal_pc?ac_id=2&theme=pro"
USERNAME = "username"                                               ##用户名，就是你学校邮箱@前面那一坨
PASSWORD = "password"                                               ##密码，你自己的统一身份认证密码
DOMAIN   = "type"                                                   ##登陆类型，使用校园网的类型，@eLearning就填@study，@lzu.edu.cn就不填注意是什么都不填把type删掉只保留引号也不要加空格
##--------------------------------------------------------------------------其他都不用动了

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "login_lzu.log")


def log(msg, *args):
    t = time.strftime("%Y-%m-%d %H:%M:%S")
    line = msg if not args else msg % args
    print(f"[{t}] {line}")
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"[{t}] {line}\n")
    except Exception:
        pass


def get_ssid():
    try:
        r = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True, text=True, encoding="gbk", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        for line in r.stdout.splitlines():
            line = line.strip()
            if "SSID" in line and ":" in line:
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""


def need_login():
    import requests
    for url in ["http://www.baidu.com", "http://cp.cloudflare.com"]:
        try:
            r = requests.get(url, timeout=4, allow_redirects=False)
            if r.status_code in (200, 204) and "10.10.0.166" not in (r.text or ""):
                return False
        except Exception:
            continue
    return True


def do_login():
    log("launching headless Chromium...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(15000)

        log("navigating to auth page...")
        page.goto(AUTH_URL)
        time.sleep(2)

        # Use JavaScript to fill and submit - bypasses DOM state issues
        page.evaluate("""
            (() => {
                // Switch to account tab if visible
                const tabs = document.querySelectorAll('.tab-item');
                tabs.forEach(t => { if(t.dataset && t.dataset.data === 'account') t.click(); });
            })();
        """)
        time.sleep(1)

        page.evaluate("""
            (() => {
                const u = document.querySelector('#username');
                if (u) u.value = '%s';
                const p = document.querySelector('#password');
                if (p) p.value = '%s';
            })();
        """ % (USERNAME, PASSWORD))
        log("filled credentials via JS")

        # Select domain
        page.evaluate("""
            (() => {
                const sel = document.querySelector('#domain');
                if (sel) {
                    sel.value = '%s';
                    sel.dispatchEvent(new Event('change'));
                }
                // Also try the custom selector
                const items = document.querySelectorAll('.select-items div');
                items.forEach(el => {
                    if (el.dataset && el.dataset.value === '%s') el.click();
                });
            })();
        """ % (DOMAIN, DOMAIN))
        time.sleep(0.5)

        log("clicking login button...")
        page.evaluate("""
            (() => {
                const btn = document.querySelector('#login-account');
                if (btn) btn.click();
                // Fallback: try to trigger login programmatically
                const inputs = document.querySelectorAll('input');
                inputs.forEach(inp => {
                    if (inp.name === 'password' || inp.id === 'password') {
                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                        inp.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                });
            })();
        """)

        log("waiting for login result...")
        time.sleep(8)

        # Check result
        url = page.url
        title = page.title()
        content_len = len(page.content())

        log("URL: %s", url)
        log("title: %s", title)
        log("content size: %d", content_len)

        success = False
        if "logout" in title.lower():
            log("login OK (title shows logout/home)")
            success = True
        elif "10.10.0.166" not in url:
            log("redirected away from auth - likely success")
            success = True
        else:
            # Check for success indicators in the page
            html = page.content().lower()
            if "logout" in html:
                log("login OK (found logout in page)")
                success = True
            else:
                log("login status uncertain, waiting 3s...")
                time.sleep(3)
                if not need_login():
                    log("online confirmed via HTTP check")
                    success = True
                else:
                    log("still offline after login attempt")

        browser.close()
        return success


def main():
    log("=" * 44)
    log("LZU Auto Login")
    log("=" * 44)

    force = "--force" in sys.argv
    check = "--check" in sys.argv

    if not force and not check:
        ssid = get_ssid()
        if ssid not in ("LZU", "iLZU"):
            log("not on campus WiFi (SSID=%s), skip", ssid or "(none)")
            return 0

    if check:
        return 0 if not need_login() else 1

    if not force and not need_login():
        log("already online, skip")
        return 0

    ok = do_login()
    if ok:
        time.sleep(3)
        log("verify: %s", "online" if not need_login() else "delayed")
        return 0
    log("login failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
