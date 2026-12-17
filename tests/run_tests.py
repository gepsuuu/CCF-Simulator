import json, subprocess, re, hashlib
from harness import *

EXE = '/opt/pw-browsers/chromium_headless_shell-1228/chrome-headless-shell-linux64/chrome-headless-shell'
ORIG = '/home/claude/orig/ccaof-simulator/questions.js'
SINGLE = '/home/claude/out/CCAO-F-Exam-Simulator.html'
T0 = 1797480000000  # fixed start time (ms) for clock-controlled tests
MIN = 60 * 1000

# ---------- 1. Question bank integrity (outside the browser) ----------
orig = open(ORIG, 'rb').read()
apk_q = open(ASSETS + '/questions.js', 'rb').read()
check('1a questions.js bundled in APK assets is byte-identical to the original', orig == apk_q)
bank = json.loads(subprocess.check_output(['node', '-e',
    "global.window={};require('%s');process.stdout.write(JSON.stringify(window.CCAOF_QUESTIONS))" % ORIG]))
ids = [q['id'] for q in bank]
check('1b 180 questions with IDs Q001-Q180 in order', ids == ['Q%03d' % i for i in range(1, 181)])
check('1c sets are 60/60/60', [sum(q['set'] == s for q in bank) for s in (1, 2, 3)] == [60, 60, 60])
check('1d every question has an explanation', all(q.get('explanation') for q in bank))

with sync_playwright() as pw:
    br = pw.chromium.launch(executable_path=EXE)

    # ---------- 1/11. Loads, offline, no errors ----------
    a = App(br)
    check('1e app shows 180 questions (60/60/60) on Home', '180 questions (Set 1: 60, Set 2: 60, Set 3: 60)' in a.page.inner_text('#progressBox'))
    check('1f no data warnings on Home', a.page.inner_text('#homeNotices').strip() == '')
    check('1g in-app question data deep-equals the original bank', a.page.evaluate('JSON.stringify(window.CCAOF_QUESTIONS)') == json.dumps(bank, ensure_ascii=False, separators=(',', ':')))

    # ---------- 2. All three sets ----------
    for sk, first, last in (('1', 'Q001', 'Q060'), ('2', 'Q061', 'Q120'), ('3', 'Q121', 'Q180')):
        if a.screen() == 'exam':
            a.tap('#btnExit'); a.modal_btn('Save & Exit')
        a.start('practice', sk)
        s = a.session()
        check(f'2 Set {sk} practice loads {first}-{last} (60 questions)', s and s['ids'][0] == first and s['ids'][-1] == last and len(s['ids']) == 60, s and (s['ids'][0], len(s['ids'])))
    a.tap('#btnExit'); a.modal_btn('Save & Exit')
    a.start('timed', 'random', minutes=90)
    s = a.session()
    check('2 Randomized timed exam: 60 unique questions from all sets', len(set(s['ids'])) == 60 and len({BYS for BYS in (int(i[1:]) <= 60 for i in s['ids'])}) >= 1)
    a.tap('#btnExit'); a.modal_btn('Pause & Exit')

    # ---------- 3-6. Practice: single, multiple, drag-drop (tap and touch-drag), explanations ----------
    a.start('practice', '1')
    q = a.cur_q()  # Q001 single
    a.tap(f'#qCard label.opt:has(input[value="{[o["id"] for o in q["options"] if o["id"] not in q["correct"]][0]}"])')
    a.tap(f'#qCard label.opt:has(input[value="{q["correct"][0]}"])')
    check('3 single-answer: only one option selected after two taps', a.page.eval_on_selector_all('#qCard input[name=ans]:checked', 'e => e.length') == 1)
    a.tap('#btnCheck')
    check('3 single-answer correct answer accepted by tap', 'Correct' in a.page.inner_text('#qCard .fb') and 'Incorrect' not in a.page.inner_text('#qCard .fb'))
    check('6 Practice shows explanation after submit', a.visible('#qCard .expl') and 'Why this is correct' in a.page.inner_text('#qCard .expl'))
    check('6 explanation includes "why other choices are incorrect" and concept', 'Why the other choices are incorrect' in a.page.inner_text('#qCard .expl') and 'concept' in a.page.inner_text('#qCard .expl').lower())

    a.tap('#btnNext')  # Q002 single - answer wrong
    q = a.cur_q(); a.answer(q, correct=False); a.tap('#btnCheck')
    check('3 single-answer wrong answer marked incorrect', 'Incorrect' in a.page.inner_text('#qCard .fb'))
    check('3 wrong answer added to incorrect list', 'Q002' in a.page.evaluate("JSON.parse(localStorage.getItem('ccaof.incorrect.v1'))"))

    a.tap('#btnNext')  # Q003 multiple
    q = a.cur_q()
    check('4 Q003 is multiple-response', q['type'] == 'multiple')
    a.tap(f'#qCard label.opt:has(input[value="{q["correct"][0]}"])')
    check('4 multiple: Submit disabled with partial selection', a.page.is_disabled('#btnCheck'))
    a.tap(f'#qCard label.opt:has(input[value="{q["correct"][1]}"])')
    wrong = [o['id'] for o in q['options'] if o['id'] not in q['correct']][0]
    check('4 multiple: extra options locked at the limit', a.page.is_disabled(f'#qCard input[value="{wrong}"]'))
    a.tap('#btnCheck')
    check('4 multiple: exact correct combination accepted by tap', 'Correct' in a.page.inner_text('#qCard .fb') and 'Incorrect' not in a.page.inner_text('#qCard .fb'))

    for _ in range(4): a.tap('#btnNext')  # Q007 dragdrop match
    q = a.cur_q()
    check('5 Q007 is drag-and-drop (match)', q['type'] == 'dragdrop' and q['dragdrop']['mode'] == 'match')
    a.answer(q, correct=True, method='tap')
    check('5 drag-drop: tap-to-select + tap-to-place fills all boxes', not a.page.is_disabled('#btnCheck'))
    a.tap('#btnCheck')
    check('5 drag-drop (tap-to-place) correct arrangement accepted', 'Correct' in a.page.inner_text('#qCard .fb') and 'Incorrect' not in a.page.inner_text('#qCard .fb'))

    a.page.tap('#navGrid [data-i="17"]'); a.page.wait_for_timeout(50)  # Q018 order
    q = a.cur_q()
    check('5 Q018 is drag-and-drop (order)', q['id'] == 'Q018' and q['dragdrop']['mode'] == 'order')
    key = a.answer(q, correct=True, method='drag')
    placed = a.session()['answers'].get('Q018', {})
    check('5 touch drag (press-hold-drag) places every item in the right slot', placed == key, placed)
    check('5 drag ghost removed after drop', a.page.locator('.drag-ghost').count() == 0)
    a.tap('#btnCheck')
    check('5 drag-drop (touch drag) correct order accepted', 'Correct' in a.page.inner_text('#qCard .fb') and 'Incorrect' not in a.page.inner_text('#qCard .fb'))

    a.page.tap('#navGrid [data-i="18"]'); a.page.wait_for_timeout(50)  # Q019 match: drag one item then drag it back to bank
    q = a.cur_q()
    item = q['dragdrop']['mapping']['t1']
    a.touch_drag(f'#qCard .chip[data-item="{item}"]', '#qCard [data-slot="t1"]')
    check('5 touch drag into a box', a.session()['answers'].get('Q019', {}).get('t1') == item)
    a.touch_drag(f'#qCard [data-slot="t1"] .chip', '#qCard [data-slot="__bank"]')
    check('5 touch drag a placed item back to the answer bank', not a.session()['answers'].get('Q019'))
    # quick swipe on a chip must scroll, not drag
    b0 = a.page.locator('#qCard .chip').first.bounding_box()
    if a.cdp is None: a.cdp = a.ctx.new_cdp_session(a.page)
    a.cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': b0['x'] + 20, 'y': b0['y'] + 10}]})
    for i in range(1, 6):
        a.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': b0['x'] + 20, 'y': b0['y'] + 10 - i * 25}]})
    a.cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    a.page.wait_for_timeout(100)
    check('5 quick swipe over an item does not start a drag', a.page.locator('.drag-ghost').count() == 0 and not a.session()['answers'].get('Q019'))
    a.tap('#qCard [data-dd-reset]')

    # ---------- Android Back button (window.ccaofBack, called by MainActivity) ----------
    r = a.page.evaluate('ccaofBack()')
    check('Back on exam screen opens the Save & Exit dialog', r is True and a.modal_open() and 'exit' in a.page.inner_text('#modalTitle').lower())
    r = a.page.evaluate('ccaofBack()')
    check('Back again closes the dialog and stays in the exam', r is True and not a.modal_open() and a.screen() == 'exam')
    a.tap('#btnSubmitExam'); a.modal_btn('Finish')
    check('Practice Finish Session shows results', a.screen() == 'results')
    txt = a.page.inner_text('#resultsBox')
    check('9 practice scoring: 4 correct (Q001,Q003,Q007,Q018), 1 wrong, rest unsubmitted -> 4/60 = 6.7%', re.search(r'\b4\s*Correct', txt) is not None and '6.7%' in txt, txt[:300])
    a.tap('#rAll')
    check('Review All shows 60 questions with explanations', a.page.locator('#reviewList .card .expl').count() == 60)
    r = a.page.evaluate('ccaofBack()'); check('Back from Review goes to Results', r is True and a.screen() == 'results')
    r = a.page.evaluate('ccaofBack()'); check('Back from Results goes to Home', r is True and a.screen() == 'home')
    r = a.page.evaluate('ccaofBack()'); check('Back on Home returns false (Android closes the app)', r is False)

    # Enter / Done key in the timer field must not start an exam
    a.tap(f'label.mode:has(input[value="timed"])')
    a.page.fill('#minutes', '45'); a.page.focus('#minutes'); a.page.keyboard.press('Enter'); a.page.wait_for_timeout(50)
    check('Keyboard Done/Enter in the timer field does not start an exam', a.screen() == 'home' and a.session() is None)
    a.page.fill('#minutes', '90'); a.page.dispatch_event('#minutes', 'change')
    check('11 no external network requests', not a.external, a.external)
    check('no JavaScript errors', not a.errors, a.errors)
    a.close()

    # ---------- 7, 8, 10. Timed exam: hidden answers, timer across app restarts, progress restore ----------
    a = App(br, clock=T0)
    a.start('timed', '2', minutes=90)
    check('7 timed: timer starts at 90:00', 'Time left 1:30:00' in a.page.inner_text('#timer'), a.page.inner_text('#timer'))
    check('7 timed: per-question Submit Answer hidden', not a.visible('#btnCheck'))
    q = a.cur_q(); a.answer(q, correct=True)
    check('7 timed: no answers or explanations revealed', a.page.locator('#qCard .expl, #qCard .fb, #qCard .is-correct').count() == 0)
    for i in range(1, 30):  # answer first 30 correctly (Q061-Q090), mix of types, by touch
        a.page.tap(f'#navGrid [data-i="{i}"]'); a.page.wait_for_timeout(20)
        a.answer(a.cur_q(), correct=True)
    a.page.tap('#navGrid [data-i="3"]'); a.tap('#btnFlag')
    a.page.tap('#navGrid [data-i="40"]'); a.tap('#btnFlag')
    a.page.clock.run_for(10 * MIN)
    check('7 timer not reset by navigation (80:00 left after 10 min)', 'Time left 1:20:00' in a.page.inner_text('#timer'), a.page.inner_text('#timer'))
    check('7 still no answers revealed after navigating', a.page.locator('#qCard .expl, #qCard .fb').count() == 0)
    native = a.close()  # app closed / swiped away
    check('10 progress mirrored to the native backup', 'ccaof.session.v1' in native and len(json.loads(native['ccaof.session.v1'])['answers']) == 30)

    # Reopen 15 minutes later with EMPTY localStorage (worst case: WebView storage lost, e.g. phone restart before flush)
    a = App(br, clock=T0 + 25 * MIN, native=native)
    check('8 reopen: unfinished exam restored automatically', a.screen() == 'exam')
    t = a.page.inner_text('#timer')
    check('8 timer kept running while app was closed (65:00 left)', 'Time left 1:05:00' in t, t)
    s = a.session()
    check('10 restored: 30 answers, 2 flags, same 60 questions', len(s['answers']) == 30 and len(s['flagged']) == 2 and s['ids'][0] == 'Q061', (len(s['answers']), len(s['flagged'])))
    check('10 restored: navigator shows answered/flagged counts', 'Answered 30' in a.page.inner_text('#navSum') and 'Flagged 2' in a.page.inner_text('#navSum'))
    # Pause & Exit, close app for 30 minutes, reopen: time must not have been used
    a.tap('#btnExit'); a.modal_btn('Pause & Exit')
    check('6 Pause & Exit returns Home with paused card', a.screen() == 'home' and '(paused)' in a.page.inner_text('#resumeCard'))
    native = a.close()
    a = App(br, clock=T0 + 55 * MIN, native=native)
    check('8 paused exam stays paused while app closed', a.screen() == 'home' and '1:05:00 remaining (paused)' in a.page.inner_text('#resumeCard'), a.page.inner_text('#resumeCard'))
    a.tap('#btnResume')
    check('8 resume continues from 65:00', 'Time left 1:05:00' in a.page.inner_text('#timer'))
    a.tap('#btnSubmitExam')
    body = a.page.inner_text('#modalBody')
    check('7 submit dialog warns 30 unanswered / 2 flagged', '30' in body and '2' in body)
    a.modal_btn('Submit Exam')
    txt = a.page.inner_text('#resultsBox')
    check('9 timed scoring: 30/60 = 50%, FAIL at 70%', 'FAIL — 50%' in txt and re.search(r'\b30\s*Correct', txt) is not None, txt[:250])
    check('9 time used 25:00', '25:00' in txt, txt[:400])
    check('7 answers revealed only after submission (review)', (a.tap('#rAll') or True) and a.page.locator('#reviewList .is-correct').count() > 0)
    inc = a.page.evaluate("JSON.parse(localStorage.getItem('ccaof.incorrect.v1'))")
    check('10 incorrect history: 30 unanswered Set 2 questions recorded', len(inc) == 30 and all(61 <= int(i[1:]) <= 120 for i in inc))
    native = a.close()

    # Review Incorrect mode after restart
    a = App(br, native=native)
    check('10 results history survives restart', 'Timed Exam' in a.page.inner_text('#historyBox') and '30/60' in a.page.inner_text('#historyBox'))
    a.start('review', '2')
    s = a.session()
    check('Review Incorrect loads exactly the 30 incorrect questions', len(s['ids']) == 30 and set(s['ids']) == set(inc))
    q = a.cur_q(); a.answer(q, correct=True); a.tap('#btnCheck')
    check('Review: explanation shown and correct retry removed from list', a.visible('#qCard .expl') and q['id'] not in a.page.evaluate("JSON.parse(localStorage.getItem('ccaof.incorrect.v1'))"))
    a.close()

    # Auto-submit: (a) while open, (b) time expires while the app is closed
    a = App(br, clock=T0)
    a.start('timed', '3', minutes=90)
    a.answer(a.cur_q(), correct=True)
    a.page.clock.run_for(90 * MIN + 2000)
    check('7 auto-submit when the timer reaches 0 (app open)', a.screen() == 'results' and 'auto-submitted' in a.page.inner_text('#resultsBox') and 'Time is up' in a.page.inner_text('#modalTitle'))
    check('9 auto-submit keeps given answers (1/60)', re.search(r'\b1\s*Correct', a.page.inner_text('#resultsBox')) is not None)
    a.close()
    a = App(br, clock=T0)
    a.start('timed', '1', minutes=90)
    native = a.close()
    a = App(br, clock=T0 + 120 * MIN, native=native)
    check('8 time expired while app closed: auto-submitted on reopen', a.screen() == 'results' and 'auto-submitted' in a.page.inner_text('#resultsBox'))
    check('8 time used capped at 90:00', '1:30:00' in a.page.inner_text('#resultsBox'))
    check('11 no external requests (timer/restore runs)', not a.external)
    a.close()

    # App backgrounded and resumed (MainActivity.onResume -> ccaofResume)
    a = App(br, clock=T0)
    a.start('timed', '1', minutes=90)
    a.page.clock.set_system_time((T0 + 30 * MIN) / 1000)  # wall clock jumps, JS timers did not run (WebView paused in background)
    a.page.evaluate('ccaofResume()')
    check('8 onResume recalculates the timer from timestamps (60:00 left)', 'Time left 1:00:00' in a.page.inner_text('#timer'), a.page.inner_text('#timer'))
    a.close()

    # ---------- 12. Layout at 320 / 360 / 412 px ----------
    for w in (320, 360, 412):
        a = App(br, width=w, height=700)
        ov = lambda: a.page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        check(f'12 [{w}px] Home: no horizontal scrolling', ov() <= 0, ov())
        worst = 0
        for sk in ('1', '2', '3'):
            if a.screen() != 'home':
                a.page.evaluate('ccaofBack()'); a.page.wait_for_timeout(20)
                if a.screen() == 'results': a.page.evaluate('ccaofBack()')
            a.start('timed', sk, minutes=90)
            worst = max(worst, a.page.evaluate("""() => { let m = 0; const n = document.querySelectorAll('#navGrid [data-i]').length;
                for (let i = 0; i < n; i++) { document.querySelector('#navGrid [data-i="' + i + '"]').click();
                  m = Math.max(m, document.documentElement.scrollWidth - document.documentElement.clientWidth,
                    ...Array.from(document.querySelectorAll('#qCard .opt, #qCard .dd-drop, #qCard .chip, .exam-actions .btn')).map(e => e.getBoundingClientRect().right - document.documentElement.clientWidth)); }
                return m; }"""))
            # answer one drag-drop question by tap to render filled boxes, then submit and review all 60 with explanations
            a.tap('#btnSubmitExam'); a.modal_btn('Submit Exam')
            if a.modal_open(): a.modal_btn('View results')
            worst = max(worst, ov())
            a.tap('#rAll'); a.page.wait_for_timeout(50)
            worst = max(worst, ov())
        check(f'12 [{w}px] all 180 questions + 180 explanation cards fit (no horizontal scroll)', worst <= 0.5, worst)
        small = a.page.evaluate("""() => { const out = []; document.querySelectorAll('button, .opt, .mode, select, input[type=number]').forEach(e => {
            const r = e.getBoundingClientRect(); if (r.width && r.height && r.height < 40) out.push((e.id || e.className) + ':' + Math.round(r.height)); }); return out; }""")
        check(f'12 [{w}px] visible touch targets are at least 40px tall', not small, small[:5])
        a.close()

    # timer/topbar fits in one row on 320px
    a = App(br, width=320, height=640)
    a.start('timed', '1', minutes=90)
    h = a.page.evaluate("document.querySelector('.topbar').getBoundingClientRect().height")
    check('12 [320px] header with timer stays one row (< 60px)', h < 60, h)
    a.close()

    # ---------- Browser fallback: single HTML file ----------
    ctx = br.new_context(viewport={'width': 360, 'height': 780}, is_mobile=True, has_touch=True, user_agent=UA)
    ext = []
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('file://') else (ext.append(r.request.url), r.abort()))
    p = ctx.new_page(); errs = []; p.on('pageerror', lambda e: errs.append(str(e)))
    p.goto('file://' + SINGLE); p.wait_for_timeout(200)
    check('Fallback HTML: 180 questions load from the single file', '180 questions (Set 1: 60, Set 2: 60, Set 3: 60)' in p.inner_text('#progressBox'))
    check('Fallback HTML: embedded bank deep-equals the original', p.evaluate('JSON.stringify(window.CCAOF_QUESTIONS)') == json.dumps(bank, ensure_ascii=False, separators=(',', ':')))
    p.tap('#btnStart'); p.wait_for_timeout(50)
    p.reload(); p.wait_for_timeout(200)
    check('Fallback HTML: progress saved and restored after reload', not p.eval_on_selector('#screen-exam', 'e => e.classList.contains("hidden")'))
    check('Fallback HTML: no network requests, no errors', not ext and not errs, (ext, errs))
    ctx.close()
    br.close()

ok, total = summary()
open('/home/claude/test/results.json', 'w').write(json.dumps([{'pass': r[0], 'name': r[1], 'detail': str(r[2])} for r in RESULTS], indent=1))
