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
