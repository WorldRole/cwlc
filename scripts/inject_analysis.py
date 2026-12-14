#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 analysis_data.json 注入 live_src/index.html 的 ANALYSIS_DATA 标记区"""
import json, re, base64, os

BASE_DIR = os.environ.get('SSQ_DIR') or os.path.dirname(os.path.abspath(__file__))
HTML = os.environ.get('SSQ_HTML') or next(
    (p for p in (os.path.join(BASE_DIR, 'site', 'index.html'),
                 os.path.join(BASE_DIR, 'live_src', 'index.html')) if os.path.exists(p)),
    os.path.join(BASE_DIR, 'index.html'))
DATA = os.path.join(BASE_DIR, 'analysis_data.json')

data = json.load(open(DATA, encoding='utf-8'))

# 去重并按发布时间倒序（保证前端拿到的就是最新在前）
for key in ('predicts', 'essence', 'zhcw'):
    lst = data.get(key) or []
    seen, out = set(), []
    for it in lst:
        k = it.get('url') or it.get('title')
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(it)
    out.sort(key=lambda x: str(x.get('date') or ''), reverse=True)
    data[key] = out
# 作者字段清洗：抓取噪声（相关内容/欢迎语/长句）一律回落到来源名
for key in ('predicts', 'essence', 'zhcw'):
    for it in data.get(key) or []:
        a = str(it.get('author') or '').strip()
        if (not a) or ('相关' in a) or ('欢迎' in a) or len(a) > 12 or re.search(r'[，。！\|]', a):
            it['author'] = it.get('source') or '乐彩网'
draws = data.get('lc_draws') or []
draws.sort(key=lambda x: str(x.get('code') or ''), reverse=True)
data['lc_draws'] = draws
payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
# 避免 HTML 中出现 </script>
payload = payload.replace('</', '<\\/')

src = open(HTML, encoding='utf-8').read()
new, n = re.subn(
    r'(/\* === ANALYSIS_DATA_START === \*/)(.*?)(/\* === ANALYSIS_DATA_END === \*/)',
    lambda m: m.group(1) + '\nconst ANALYSIS_DATA = ' + payload + ';\n' + m.group(3),
    src, flags=re.S)
if n != 1:
    raise SystemExit('标记区未匹配: %d' % n)
# ---- 同步刷新内嵌应用（专家/精华/资讯内页首屏数据），避免内页空白或旧内容 ----
def _ssq_bounds(text):
    i = text.index('window.SSQ = ') + len('window.SSQ = ')
    depth, j, instr, esc = 0, i, False, False
    while j < len(text):
        c = text[j]
        if instr:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                instr = False
        else:
            if c == '"':
                instr = True
            elif c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    return i, j + 1
        j += 1
    raise ValueError('SSQ 花括号不平衡')

m_emb = re.search(r'<script id="ssqEmbedData" type="text/plain">(.*?)</script>', new, re.S)
if m_emb:
    app = base64.b64decode(re.sub(r'\s+', '', m_emb.group(1))).decode('utf-8')
    a, b = _ssq_bounds(app)
    ssq = json.loads(app[a:b])
    preds = data.get('predicts') or []
    arts = []
    for i, it in enumerate(preds):
        arts.append({
            'id': i + 1, 'e': it.get('author') or it.get('source') or '乐彩网',
            't': it.get('title') or '', 'p': str(it.get('issue') or ''),
            'tm': str(it.get('date') or '')[:16],
            'b': (it.get('text') or it.get('summary') or ''),
            'u': it.get('url') or '', 'src': it.get('source') or '乐彩网', 'pick': True})
    ssq['arts'] = arts
    zlist = data.get('zhcw') or data.get('essence') or []
    ssq['zc'] = [{
        'id': i + 1, 'e': it.get('author') or it.get('source') or '中彩网',
        't': it.get('title') or '', 'p': str(it.get('issue') or ''),
        'tm': str(it.get('date') or '')[:16],
        'b': (it.get('text') or it.get('summary') or ''),
        'u': it.get('url') or '', 'src': it.get('source') or '中彩网'} for i, it in enumerate(zlist)]
    if data.get('news'):
        ssq['news'] = [{k: it.get(k) for k in ('t', 's', 'tm', 'a', 'u', 'p', 'k', 'ts')}
                       for it in data['news']]
    ssq.setdefault('meta', {})['generated'] = data.get('fetched_at')

    # ---- 用 Supabase 真实开奖刷新内页“往期”列表（否则内页数据会停在被导出的那一期）----
    def _supa_cfg():
        url = os.environ.get('SSQ_SUPA_URL') or 'https://bdzjoecuaqwlmkdrmgfh.supabase.co'
        key = os.environ.get('SSQ_WRITE_KEY') or ''
        if not key:
            p = os.path.join(BASE_DIR, 'ssq_service_key.txt')
            if os.path.exists(p):
                key = open(p, encoding='utf-8').read().strip()
        if not key:
            key = 'sb_publishable_SlE7Z88lLWXMlTC50kphLg_y0fOmYlz'
        return url.rstrip('/'), key

    def _fetch_draws(url, key, limit=2200):
        import urllib.request
        cols = ('code,draw_date,red,blue,sales,pool_money,p1_count,p1_amount,'
                'p1_places,p2_count,p2_amount,prizes')
        out, page = [], 1000
        while len(out) < limit:
            q = '%s/rest/v1/ssq_draws?select=%s&order=code.desc&limit=%d&offset=%d' % (
                url, cols, min(page, limit - len(out)), len(out))
            req = urllib.request.Request(q, headers={
                'apikey': key, 'Authorization': 'Bearer ' + key,
                'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=25) as r:
                arr = json.loads(r.read().decode('utf-8'))
            if not isinstance(arr, list) or not arr:
                break
            out.extend(arr)
            if len(arr) < page:
                break
        return out

    PN = {1: '一等奖', 2: '二等奖', 3: '三等奖', 4: '四等奖', 5: '五等奖', 6: '六等奖',
          7: '七等奖', 8: '二等奖特别奖', 9: '六等奖翻番奖'}
    WK = '日一二三四五六'
    try:
        url, key = _supa_cfg()
        rows = _fetch_draws(url, key)
        old = {}
        for it in (ssq.get('list') or []):
            old[str(it.get('c'))] = it
        merged, added = [], 0
        for x in rows:
            code = str(x.get('code') or '')
            if not re.match(r'^\d{7}$', code):
                continue
            try:
                reds = [int(v) for v in str(x.get('red') or '').split(',') if v.strip()]
                blue = int(x.get('blue'))
            except Exception:
                continue
            if len(reds) != 6:
                continue
            d = str(x.get('draw_date') or '')[:10]
            ent = dict(old.get(code) or {})
            for _k, _dv in (('bonus', []), ('dl', ''), ('off', ''), ('vid', '')):
                if _k not in ent:
                    ent[_k] = list(_dv) if isinstance(_dv, list) else _dv
            ent['c'] = code
            ent['d'] = d
            try:
                import datetime
                dt = datetime.date(*[int(v) for v in d.split('-')])
                ent['w'] = WK[(dt.weekday() + 1) % 7]
            except Exception:
                ent.setdefault('w', '')
            ent['r'] = reds
            ent['b'] = blue
            if not ent.get('dl') and d:
                try:
                    import datetime as _dt
                    _dl = _dt.date(*[int(v) for v in d.split('-')]) + _dt.timedelta(days=60)
                    ent['dl'] = '为%d年%02d月%02d日' % (_dl.year, _dl.month, _dl.day)
                except Exception:
                    pass
            if x.get('sales') not in (None, '', '_'):
                ent['s'] = int(x['sales'])
            if x.get('pool_money') not in (None, '', '_'):
                ent['p'] = int(x['pool_money'])
            if x.get('p1_places'):
                ent['prov'] = str(x['p1_places'])
            pr = x.get('prizes')
            if isinstance(pr, list) and pr:
                rr = []
                for q in pr:
                    try:
                        t = int(q.get('type'))
                        nm = PN.get(t)
                        if not nm:
                            continue
                        rr.append((t, [nm, int(q.get('count')), float(q.get('amount'))]))
                    except Exception:
                        continue
                if rr:
                    rr.sort(key=lambda v: v[0])
                    ent['rows'] = [v[1] for v in rr]
            merged.append(ent)
            if code not in old:
                added += 1
        if merged:
            merged.sort(key=lambda e: str(e.get('c')))
            ssq['list'] = merged
            print('embed list refreshed: %d 期（新增 %d，最新 %s）' % (
                len(merged), added, merged[-1].get('c')))
    except Exception as e:
        print('embed list refresh skipped: %s' % e)

    app = app[:a] + json.dumps(ssq, ensure_ascii=False, separators=(',', ':')) + app[b:]
    # 合并进内页的实时条目：正文取全文而不是截断摘要
    app = app.replace("b:String(a.summary||'').replace(/&nbsp;/g,' ').slice(0,120)",
                      "b:String(a.text||a.summary||'').replace(/&nbsp;/g,' ')")
    emb = base64.b64encode(app.encode('utf-8')).decode()
    new = new[:m_emb.start(1)] + emb + new[m_emb.end(1):]

OUT = os.environ.get('SSQ_OUT') or HTML
os.makedirs(os.path.dirname(OUT), exist_ok=True) if os.path.dirname(OUT) else None
open(OUT, 'w', encoding='utf-8').write(new)
print('injected bytes=%d at=%s items=predicts:%d essence:%d lc_draws:%d news:%d' % (
    len(payload), data.get('fetched_at'),
    len(data.get('predicts', [])), len(data.get('essence', [])), len(data.get('lc_draws', [])),
    len(data.get('news', []))))
