"""上線星期（週三 0:00 → 2026/12/10 起週四 12:00）的互動測試。
用法：python3 tests/release_day_test.py
"""
import json, sys, threading, http.server, functools, pathlib
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent
SITE = str(ROOT.parent / 'public')
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 8766), functools.partial(Q, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()

ep = lambda i, air, sd, rc: {'id': i, 'airDate': air, 'minutes': '1', 'scriptDue': sd, 'roughCutDue': rc, 'infoText': ''}
seed = {
  'users': {'u1': {'email': 'genwie@gmail.com', 'name': '吳浚瑋', 'role': 'admin'}},
  'deals': {
    'old': {'brand': '週三老業配', 'briefUrl': 'https://x', 'quote': 30000, 'episodes': [ep('a', '2026-12-16', '2026-12-09', '2026-12-12')]},
    'ok': {'brand': '週四業配', 'briefUrl': 'https://x', 'quote': 40000, 'episodes': [ep('b', '2026-12-10', '2026-12-03', '2026-12-06')]},
    'past': {'brand': '十月業配', 'briefUrl': 'https://x', 'quote': 10000, 'episodes': [ep('c', '2026-10-07', '2026-10-01', '2026-10-03')]},
  },
  'settings': {'general': {'shareRatio': 50, 'editFee': 3000, 'splitCount': 2, 'calendarId': ''}, 'seeded': {}},
}
fails = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra)
    if not cond: fails.append(name)

def page_at(p, when):
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': 1200, 'height': 900}, locale='zh-TW', timezone_id='Asia/Taipei')
    ctx.add_init_script(f"window.__store={json.dumps(seed, ensure_ascii=False)}; window.__mockUser={json.dumps({'uid':'u1','email':'genwie@gmail.com','displayName':'吳浚瑋','photoURL':''})};")
    def route(r):
        u = r.request.url
        if 'gstatic.com/firebasejs' in u: r.fulfill(path=str(ROOT / 'mock' / u.split('/')[-1]), content_type='application/javascript'); return
        if '127.0.0.1' in u: r.continue_(); return
        r.abort()
    ctx.route('**/*', route)
    pg = ctx.new_page()
    pg.clock.set_fixed_time(when)
    pg.on('pageerror', lambda e: fails.append('pageerror ' + str(e)))
    return b, pg

with sync_playwright() as p:
    # 12/10 上午 11:00：週四業配還沒上線
    b, pg = page_at(p, '2026-12-10T11:00:00+08:00')
    pg.goto('http://127.0.0.1:8766/#home'); pg.wait_for_timeout(600)
    big = pg.inner_text('.stat-hero .big')
    check('中午前不算結案', big == 'NT$0', big)
    banner = pg.inner_text('.banner') if pg.query_selector('.banner') else ''
    check('首頁出現改到週四提醒', '週三老業配' in banner and '12/16→12/17' in banner and '星期四' in banner, banner)
    pg.goto('http://127.0.0.1:8766/#schedule'); pg.wait_for_timeout(400)
    days = [x.inner_text().replace('\n', ' ') for x in pg.query_selector_all('.sched-row .d')]
    check('12 月排程表', [d.split(' ')[0] for d in days] == ['12/2', '12/9', '12/10', '12/17', '12/24', '12/31'], str(days))
    check('排程表顯示 12:00', '星期四 12:00' in ' '.join(days) and '星期三 00:00' in ' '.join(days))
    pg.goto('http://127.0.0.1:8766/#payroll'); pg.wait_for_timeout(300)
    pg.click('#next'); pg.wait_for_timeout(300)
    check('第 4 季上線日 14 個', '本季上線日共 14 個' in pg.inner_text('main'))
    pg.goto('http://127.0.0.1:8766/#deal/ok'); pg.wait_for_timeout(300)
    t = pg.inner_text('main')
    check('合作頁顯示今天 12:00 上線', '今天 12:00 上線' in t and '12/10（四） 12:00' in t)
    # 新增合作：選週三被擋、選週四可以
    pg.goto('http://127.0.0.1:8766/#home'); pg.wait_for_timeout(300)
    pg.click('#new-deal'); pg.wait_for_timeout(200)
    check('表單標籤寫每週四 12:00', '每週四 12:00' in pg.inner_text('.ep-edit'))
    pg.fill('[name=brand]', '測試'); pg.fill('[name=briefUrl]', 'https://drive.google.com/t'); pg.fill('[name=quote]', '1000')
    pg.fill('.ep-edit [name=airDate]', '2026-12-16'); pg.fill('.ep-edit [name=minutes]', '1')
    pg.fill('.ep-edit [name=scriptDue]', '2026-12-11'); pg.fill('.ep-edit [name=roughCutDue]', '2026-12-12')
    pg.click('#save'); pg.wait_for_timeout(200)
    check('週三被擋', '星期四' in pg.inner_text('#form-err'), pg.inner_text('#form-err'))
    pg.click('#add-ep'); pg.wait_for_timeout(200)
    nxt = pg.query_selector_all('.ep-edit')[1].query_selector('[name=airDate]').input_value()
    check('新增一集帶下一個週四', nxt == '2026-12-17', nxt)
    pg.query_selector_all('[data-rm]')[1].click(); pg.wait_for_timeout(100)
    pg.fill('.ep-edit [name=airDate]', '2026-12-17'); pg.click('#save'); pg.wait_for_timeout(500)
    check('週四可以存檔', any(d['brand'] == '測試' for d in pg.evaluate('Object.values(window.__store.deals)')))
    # 一鍵改到週四
    pg.goto('http://127.0.0.1:8766/#home'); pg.wait_for_timeout(300)
    pg.click('#shift-all'); pg.wait_for_timeout(600)
    old = pg.evaluate('window.__store.deals.old')
    check('上線日改到 12/17', old['episodes'][0]['airDate'] == '2026-12-17', old['episodes'][0]['airDate'])
    check('截止日不動', old['episodes'][0]['scriptDue'] == '2026-12-09' and old['episodes'][0]['roughCutDue'] == '2026-12-12')
    check('記錄做動作的人', old.get('updatedBy') == 'genwie@gmail.com')
    check('提醒消失', pg.query_selector('#shift-all') is None)
    # 管理頁的上線星期設定
    pg.goto('http://127.0.0.1:8766/#admin'); pg.wait_for_timeout(300)
    check('設定頁有兩段上線星期', len(pg.query_selector_all('#rel-rows tr')) == 2)
    pg.screenshot(path=str(ROOT / 'out' / 'release-admin.png'), full_page=True)
    b.close()
    # 12/10 下午 13:00：週四業配算結案
    b, pg = page_at(p, '2026-12-10T13:00:00+08:00')
    pg.goto('http://127.0.0.1:8766/#home'); pg.wait_for_timeout(600)
    big = pg.inner_text('.stat-hero .big')
    check('中午後算結案', big == 'NT$40,000', big)
    b.close()
print('\n全部通過' if not fails else f'\n失敗：{fails}')
sys.exit(1 if fails else 0)
