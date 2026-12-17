import json, os, time
from playwright.sync_api import sync_playwright

ASSETS = '/home/claude/proj/CCAO-F-Exam-Simulator-Android/app/src/main/assets/www'
ORIGIN = 'https://appassets.androidplatform.net'
START = ORIGIN + '/assets/www/index.html'
UA = ('Mozilla/5.0 (Linux; Android 14; Pixel 7 Build/UQ1A; wv) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36')

MOCK_NATIVE = """
(() => {
  const data = %s;
  window.__nativeData = data;
  window.CCAOFNative = {
    setItem(k, v) { data[k] = String(v); },
    removeItem(k) { delete data[k]; },
    getAll() { return JSON.stringify(data); }
  };
})();
"""

RESULTS = []
def check(name, cond, detail=''):
    RESULTS.append((bool(cond), name, detail))
    print(('PASS ' if cond else 'FAIL ') + name + ((' -- ' + str(detail)) if detail and not cond else ''))
    return cond


class App:
    """One 'app launch' = one fresh browser context (fresh WebView localStorage unless carried over)."""
    def __init__(self, browser, width=360, height=780, native=None, local=None, clock=None, native_on=True):
        self.ctx = browser.new_context(viewport={'width': width, 'height': height}, is_mobile=True,
                                       has_touch=True, device_scale_factor=2.625, user_agent=UA)
        self.external = []
        self.errors = []
        def route(r):
            url = r.request.url
            if url.startswith(ORIGIN + '/assets/www/'):
                path = os.path.join(ASSETS, url[len(ORIGIN + '/assets/www/'):].split('?')[0])
                if os.path.isfile(path):
                    ct = 'text/html' if path.endswith('.html') else 'application/javascript'
                    return r.fulfill(status=200, body=open(path, 'rb').read(), headers={'Content-Type': ct + '; charset=utf-8'})
                return r.fulfill(status=404, body='')
            self.external.append(url)
            return r.abort()
        self.ctx.route('**/*', route)
        if native_on:
            self.ctx.add_init_script(MOCK_NATIVE % json.dumps(native or {}))
        if local:
            self.ctx.add_init_script("(() => { if (!sessionStorage.__seeded) { const d = %s; for (const k in d) localStorage.setItem(k, d[k]); sessionStorage.__seeded = 1; } })();" % json.dumps(local))
        self.page = self.ctx.new_page()
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.on('console', lambda m: m.type == 'error' and self.errors.append(m.text))
        if clock is not None:
            self.page.clock.install(time=clock / 1000)
            self.page.clock.pause_at(clock / 1000)   # time moves only when the test advances it
        self.page.goto(START)
        self.page.wait_for_selector('main > section:not(.hidden)')
        self.page.wait_for_timeout(150)
        self.cdp = None

    # ---------- state helpers ----------
    def native(self):
        return self.page.evaluate('window.__nativeData ? JSON.parse(JSON.stringify(window.__nativeData)) : null')
    def local(self):
        return self.page.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    def session(self):
        return self.page.evaluate("JSON.parse(localStorage.getItem('ccaof.session.v1') || 'null')")
    def visible(self, sel):
        return self.page.is_visible(sel)
    def screen(self):
        for n in ['home', 'exam', 'results', 'review']:
            if not self.page.eval_on_selector('#screen-' + n, 'e => e.classList.contains("hidden")'):
                return n
    def cur_q(self):
        return self.page.evaluate("""() => { const s = JSON.parse(localStorage.getItem('ccaof.session.v1'));
            const id = s.ids[s.current]; return window.CCAOF_QUESTIONS.find(q => q.id === id); }""")
    def tap(self, sel):
        self.page.locator(sel).first.scroll_into_view_if_needed()
        self.page.tap(sel)
        self.page.wait_for_timeout(30)
    def modal_open(self):
        return not self.page.eval_on_selector('#modal', 'e => e.classList.contains("hidden")')
    def modal_btn(self, label):
        self.page.locator('#modalBtns button', has_text=label).first.tap()
        self.page.wait_for_timeout(30)

    # ---------- actions ----------
    def start(self, mode='practice', set_key='1', minutes=None, shuffle=True):
        if self.screen() != 'home':
            raise RuntimeError('not on home')
        self.tap(f'label.mode:has(input[value="{mode}"])')
        self.page.select_option('#setSel', set_key)
        if minutes is not None:
            self.page.fill('#minutes', str(minutes)); self.page.dispatch_event('#minutes', 'change')
        if self.page.is_checked('#shuffle') != shuffle:
            self.tap('label.check')
        self.tap('#btnStart')
        if self.modal_open():
            self.modal_btn('Discard & Start')
        self.page.wait_for_timeout(50)

    def answer(self, q, correct=True, method='tap'):
        """Answer the current question by touch. method: 'tap' or 'drag' (drag-drop only)."""
        if q['type'] in ('single', 'multiple'):
            want = q['correct'] if correct else [o['id'] for o in q['options'] if o['id'] not in q['correct']][:len(q['correct'])]
            for oid in want:
                self.tap(f'#qCard label.opt:has(input[value="{oid}"])')
            return want
        dd = q['dragdrop']
        if dd['mode'] == 'order':
            key = {('pos%d' % (i + 1)): it for i, it in enumerate(dd['correctOrder'])}
        else:
            key = dict(dd['mapping'])
        if not correct:
            ks = list(key.keys()); vals = [key[k] for k in ks]; vals = vals[1:] + vals[:1]
            key = dict(zip(ks, vals))
        for slot, item in key.items():
            if method == 'drag':
                self.touch_drag(f'#qCard .chip[data-item="{item}"]', f'#qCard [data-slot="{slot}"]')
            else:
                self.tap(f'#qCard .chip[data-item="{item}"]')
                self.tap(f'#qCard [data-slot="{slot}"]')
        return key

    def touch_drag(self, src_sel, dst_sel, hold_ms=320):
        """Real touch events via CDP: press-and-hold, move in steps, release."""
        if self.cdp is None:
            self.cdp = self.ctx.new_cdp_session(self.page)
        p = self.page
        p.locator(src_sel).first.scroll_into_view_if_needed()
        b = p.locator(src_sel).first.bounding_box()
        x0, y0 = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
        self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x0, 'y': y0}]})
        p.wait_for_timeout(hold_ms)
        d = p.locator(dst_sel).first.bounding_box()
        x1, y1 = d['x'] + d['width'] / 2, d['y'] + d['height'] / 2
        # if target is off-screen, drag near the edge to trigger auto-scroll until it is visible
        vh = p.viewport_size['height']
        steps = 12
        for i in range(1, steps + 1):
            x = x0 + (x1 - x0) * i / steps
            y = y0 + (min(max(y1, 5), vh - 5) - y0) * i / steps
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x, 'y': y}]})
            p.wait_for_timeout(16)
        target_ok = False
        for _ in range(300):
            d = p.locator(dst_sel).first.bounding_box()
            y1 = d['y'] + d['height'] / 2
            if 150 < y1 < vh - 100:
                x1 = d['x'] + d['width'] / 2
                self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x1, 'y': y1}]})
                p.wait_for_timeout(40)
                d = p.locator(dst_sel).first.bounding_box()
                x1, y1 = d['x'] + d['width'] / 2, d['y'] + d['height'] / 2
                self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x1, 'y': y1}]})
                p.wait_for_timeout(40)
                if p.evaluate("([x, y, s]) => { const e = document.elementFromPoint(x, y); return !!(e && e.closest(s) === document.querySelector(s)); }", [x1, y1, dst_sel.replace('#qCard ', '#qCard ')]):
                    target_ok = True
                    break
                continue
            self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x1, 'y': 40 if y1 < 150 else vh - 20}]})
            p.wait_for_timeout(30)
        self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        p.wait_for_timeout(60)

    def close(self):
        """Simulates the app being closed (WebView destroyed). Returns the native backup data."""
        data = self.native()
        self.ctx.close()
        return data


def summary():
    ok = sum(1 for r in RESULTS if r[0])
    print('\n%d/%d checks passed' % (ok, len(RESULTS)))
    for r in RESULTS:
        if not r[0]:
            print('  FAILED:', r[1], r[2])
    return ok, len(RESULTS)
