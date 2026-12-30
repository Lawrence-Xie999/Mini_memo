# -*- coding: utf-8 -*-
"""memo_tool.py — 备忘录滚动助手 v0.3(追踪到物料到人手的配套:任务不丢)

用法:
  python memo_tool.py daily     # 每天08:15定时/手动: 确保今天段存在+滚动昨日未完成
  python memo_tool.py weekly    # 周一兜底: 本周文件不存在时自动创建+上周未完成滚入
  python memo_tool.py daily --dir <目录>   # 测试用

任务备注语法: 任务文本后接 " --备注: xxx",备注跟随任务滚动,统计按任务本体。
循环任务表: 周文件顶部 <!-- 循环任务 --> 表格(星期|分类|任务),daily 按星期几自动生成到当天段。
状态机(2026-12-17 拍板):
  [ ]待办  [o]进行中  [x]完成  [?]疑问  [-]取消  [→]已滚动走
滚动规则:
  昨天段(或上周)里的 [ ]/[o]/[?] → 滚进今天段(标"滚自MM-DD"),原行改 [→]
  [x]/[-] 不滚动。滚动时同分类归位(### 标题保持)。
  滚自标记只留一个最老的日期(2026-12-21 拍板): 没标记时用任务来源日,有了就一直沿用。
  分类 1~4 的标题即使当天没有任务也保留(2026-12-21 拍板); 5.待办 只在有任务时出现。
文件名(2026-12-17 拍板: ISO自然周 + 月份标注):
  2026-12_W51-1214-1220.md  = 2026年12月, ISO第51周, 12/14(一)~12/20(日)
兼容旧名: 文件名含本周周一的 MMDD 即认(如 2026W3-1214-1218.md)
"""
import os
import re
import sys
import glob
import datetime

# MEMO_ROOT = r'C:\Users\quicktron\Documents\Mercado\work\auto\memo'   # 下分 <年>\<年-月>\
MEMO_ROOT = os.environ.get('MEMO_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'memo')


MEMO_DIR = None            # 测试用(--dir): 指定后只在这一个目录里找/写,不看年月目录
CATS_DEFAULT = ['### 1. 异动追踪', '### 2. 任务令', '### 3. 填表',
                '### 4. 软件', '### 5. 待办']
KEEP_EMPTY_CATS = 4        # 分类 1~4 没任务也保留标题; 5.待办 只在有任务时出现
RE_DAY = re.compile(r'^## (?:\d{2}-)?(\d{2}-\d{2}) (周.)\s*$')   # 兼容旧文件的 26-12-14 年缀形态
RE_TASK = re.compile(r'^\s*(?:-\s*)?\[([^\]]*)\]\s*(.*)$')   # 兼容 '- [ ] x' 和 '[]x'
# 行尾括号标记: (每周周三) / (滚自12-17) / (滚自上周)。可能叠了好几个,要全部剥掉
RE_TAIL_TAG = re.compile(r'\s*\((?:每周[^)]*|滚自[^)]*|上周)\)\s*$')
RE_ROLL_DATE = re.compile(r'滚自(\d{2}-\d{2})')      # 带日期的滚自标记
RE_ROLL_TAG = re.compile(r'\s*\(滚自[^)]*\)')        # 任意滚自标记(含 滚自上周)


# ---------- 周与文件定位 ----------

def week_monday(d):
    """该日期所在自然周(周一起始)的周一"""
    return d - datetime.timedelta(days=d.weekday())


def week_filename(d):
    m1 = week_monday(d)
    sunday = m1 + datetime.timedelta(days=6)
    iso = m1.isocalendar()[1]
    return '%04d-%02d_W%02d-%02d%02d-%02d%02d.md' % (
        m1.year, m1.month, iso, m1.month, m1.day, sunday.month, sunday.day)


def month_dir(m1):
    r"""某周周一所在月份目录: memo\<年>\<年-月>。跨年周(如 12-28 起)归周一的月份/年份"""
    if MEMO_DIR:                                    # 测试用: --dir 指定单一目录
        return MEMO_DIR
    return os.path.join(MEMO_ROOT, '%04d' % m1.year, '%04d-%02d' % (m1.year, m1.month))


def search_dirs(m1):
    """找文件时查的目录: 周一所在月 + 它的上一个月(周内跨月时旧文件可能在上月目录)"""
    if MEMO_DIR:
        return [MEMO_DIR]
    d = month_dir(m1)
    prev = month_dir(m1.replace(day=1) - datetime.timedelta(days=1))
    return [d] if prev == d else [d, prev]


def seg_date(monday, seg_key):
    """段 'MM-DD' → date。按本周周一就近推算,兼容跨月/跨年(如 12/28 那周里的 01-02)"""
    m, dd = int(seg_key[:2]), int(seg_key[3:5])
    for y in (monday.year - 1, monday.year, monday.year + 1):
        try:
            d = datetime.date(y, m, dd)
        except ValueError:                          # 如 02-29,跳过
            continue
        if monday - datetime.timedelta(days=3) <= d <= monday + datetime.timedelta(days=10):
            return d
    return datetime.date(monday.year, m, dd)


def find_week_file(d):
    """本周文件: 新命名优先;兼容旧命名(含本周周一的 MMDD)"""
    m1 = week_monday(d)
    newf = os.path.join(month_dir(m1), week_filename(d))
    if os.path.exists(newf):
        return newf
    key = '%02d%02d' % (m1.month, m1.day)          # 本周周一的 MMDD
    for dr in search_dirs(m1):
        for f in glob.glob(os.path.join(dr, '*.md')):
            if key in os.path.basename(f):
                return f
    return None


def find_prev_week_file(d):
    """上周文件(上周可能在上一个月/年的目录里,所以查两个目录)"""
    pm = week_monday(d - datetime.timedelta(days=7))
    key = '%02d%02d' % (pm.month, pm.day)
    for dr in search_dirs(pm):
        for f in glob.glob(os.path.join(dr, '*.md')):
            if key in os.path.basename(f):
                return f
    return None


# ---------- 解析 ----------

def split_day_sections(text):
    """按 ## MM-DD 周X 切日期段。返回 [{key, head, lines}] 按出现顺序(含首段 key=None)"""
    segs = []
    cur = {'key': None, 'head': None, 'lines': []}
    for l in text.split('\n'):
        m = RE_DAY.match(l)
        if m:
            if cur['key'] is not None or any(x.strip() for x in cur['lines']):
                segs.append(cur)
            cur = {'key': m.group(1), 'head': l, 'lines': []}
        else:
            cur['lines'].append(l)
    segs.append(cur)
    return segs


def norm_state(st):
    st = (st or '').strip()
    return st if st else ' '


def is_task(line):
    return bool(RE_TASK.match(line))


def task_state(line):
    return norm_state(RE_TASK.match(line).group(1))


def task_text(line):
    return RE_TASK.match(line).group(2)


def norm_cat(header):
    """'### 3. 填表' 之类的标题 → 标准分类标题; 认不出原样返回"""
    m = re.match(r'^###\s*([1-5])\s*\.', header.strip())
    if m:
        for c in CATS_DEFAULT:
            if c.startswith('### %s.' % m.group(1)):
                return c
    return header.strip()


def cats_to_show(cats):
    """决定日期段输出哪些分类标题(按标准顺序):
    1~4 永远保留(空着也留标题); 5.待办 等只在有任务时出现; 自定义分类排最后"""
    out = [c for i, c in enumerate(CATS_DEFAULT) if i < KEEP_EMPTY_CATS or c in cats]
    out += [c for c in cats if c not in CATS_DEFAULT]
    return out


def collect_unfinished(seg):
    """收集段里要滚动的任务: [(分类标题, 子标题，任务文本)]"""
    out, cur_cat = [], CATS_DEFAULT[0]
    cur_sub=''
    for l in seg['lines']:
        if l.startswith('#### '):
            cur_sub=l.strip()
            continue
        if l.startswith('### '):
            cur_cat = norm_cat(l)
            cur_sub = ''
            continue
        if is_task(l) and task_state(l) in (' ', 'o', '?'):
            out.append((cur_cat, cur_sub, task_text(l)))
    return out

def collect_sub(seg):
    """收集段里的子分类结构: [(主分类标题, 子分类标题, [备注行])] 按出现顺序。
    子分类为 '' 表示备注直接挂在主分类标题下。
    备注只收紧跟标题的 --备注 行;遇到任务/其他正文就关闭备注区。"""
    out=[]
    cur_cat=CATS_DEFAULT[0]
    zone=False          # 备注区开关: 刚出现标题,后面还在收 --备注 行
    target=None         # 当前备注要追加进的列表(某条记录的第三个元素)
    for l in seg['lines']:
        if l.startswith('### '):
            cur_cat=norm_cat(l)
            zone, target=False, None        # 开区,但记录等真出现备注再建(惰性)
            continue        

        if l.startswith('#### '):
            rec=(cur_cat, l.strip(), [])
            out.append(rec)
            zone, target= True, rec[2]
            continue
        if not zone:                        # 备注区关那么就过
            continue
        s=l.strip()                 
        if not s:                           # 空行: 还在备注区里等
            continue
        if s.startswith('--备注'):
            if target is None:
                rec=(cur_cat, '', [])       # 备注挂在主分类下 → 建 sub='' 的记录
                out.append(rec)
                target=rec[2]
            target.append(s)
        else:
            zone, target=False, None        # 第一个任务/正文行 → 关区
    return out


# ---------- 循环任务 与 备注 ----------

RECUR_MARK = '<!-- 循环任务(每周自动生成,勿删本段) -->'
RE_RECUR = re.compile(r'^\|\s*(周[一二三四五六日])\s*\|\s*([1-5])\s*\|\s*(.+?)\s*\|\s*$')


def split_note(text):
    """'任务文本 --备注: xxx' → (任务文本, 备注或'')"""
    parts = re.split(r'\s*--备注[:：]\s*', text, 1)
    return (parts[0].strip(), parts[1].strip() if len(parts) > 1 else '')


def strip_tail_tags(text):
    """剥掉行尾所有括号标记(每周x / 滚自xx / 上周),叠了几个就剥几个"""
    t = text.rstrip()
    while True:
        t2 = RE_TAIL_TAG.sub('', t)
        if t2 == t:
            return t
        t = t2


def body_key(text):
    """任务正文的比对键: 去掉 --备注 和行尾 (每周x)/(滚自xx-xx) 标记"""
    return strip_tail_tags(split_note(text)[0]).strip()


def retag_roll(text, fallback_date):
    """滚动时只保留一个滚自标记,且是最老的那个日期:
    - 文本里已有 滚自MM-DD → 取第一个(按叠加顺序就是最早的)
    - 没有 → 用 fallback_date(任务来自哪一天, MM-DD)
    其它标记(每周x)、--备注 原样保留"""
    m = RE_ROLL_DATE.search(text)
    oldest = m.group(1) if m else fallback_date
    base = RE_ROLL_TAG.sub('', text).rstrip()
    return '%s  (滚自%s)' % (base, oldest) if oldest else base


def parse_recurring(text):
    """解析周文件顶部的循环任务表 → [(星期中文, 分类序号str, 任务文本)]"""
    out = []
    for l in text.split('\n'):
        m = RE_RECUR.match(l.strip())
        if m:
            out.append((m.group(1), m.group(2), m.group(3)))
    return out


def cat_header(idx, block_lines):
    """分类序号('2') → 今天段里的分类标题行;没有则用默认"""
    pfx = '### %s.' % idx
    for l in block_lines:
        if l.strip().startswith(pfx):
            return l
    for c in CATS_DEFAULT:
        if c.startswith(pfx):
            return c
    return CATS_DEFAULT[-1]


def ensure_recur_block(text):
    """周文件顶部没有循环任务表 → 播种默认表(周三APAC/周四Mercado)。
    返回 (新文本, 是否已有表)"""
    if RECUR_MARK in text:
        return text, True
    block = [RECUR_MARK,
             '| 星期 | 分类 | 任务 |',
             '|:---|:---|:---|',
             '| 周三 | 2 | 跟进APAC项目进度 |',
             '| 周四 | 2 | 跟进Mercado项目进度 |',
             '| 周五 | 2 | Mercado任务令邮件 |',
             '']
    lines = text.split('\n')
    pos = 0
    for i, l in enumerate(lines):
        if l.startswith('# '):
            pos = i + 1
            break
    lines[pos:pos] = [''] + block
    return '\n'.join(lines), False


def apply_recurring(lines, today_head, wd_today, items):
    """把当日循环任务插进今天段对应分类下(当天已有同正文任务则跳过)。
    返回 (新lines, 实际插入条数)"""
    tstart = None
    for i, l in enumerate(lines):
        if l.strip() == today_head:
            tstart = i
            break
    if tstart is None:
        return lines, 0
    tend = len(lines)
    for i in range(tstart + 1, len(lines)):
        if RE_DAY.match(lines[i]):
            tend = i
            break
    have = set()
    for i in range(tstart + 1, tend):
        t = RE_TASK.match(lines[i].strip())
        if t:
            have.add(body_key(t.group(2)))
    added = 0
    for wd2, idx_str, task in items:
        body, _ = split_note(task)
        if body_key(body) in have:
            continue
        header = cat_header(idx_str, lines[tstart:tend])
        cat_at = None
        for i in range(tstart + 1, tend):
            if lines[i].strip() == header.strip():
                cat_at = i
                break
        if cat_at is None:
            lines.insert(tend, header)
            tend += 1
            cat_at = tend - 1
        pos = cat_at + 1
        while pos < tend and not lines[pos].startswith('### '):
            pos += 1
        lines.insert(pos, '- [ ] ' + task + ' (每周%s)' % wd_today)
        have.add(body_key(body))
        added += 1
    return lines, added


# ---------- 滚动 ----------

def roll_into(text, src_seg, src_key, today_head):
    """把 src_seg 的未完成滚进今天段(无则创建),src_seg 已滚任务原地改 [→]。
    返回 (新全文, 滚动条数)。src_key = 源段日期键(如 '12-16'), 用作滚自标记的兜底日期"""
    lines = text.split('\n')
    rolled = collect_unfinished(src_seg)

    # ① src 段内已滚任务原地改 [→](从后往前,避免行号错位)
    src_head_line = None
    for i, l in enumerate(lines):
        if l.strip() == src_seg['head'].strip():
            src_head_line = i
            break
    if src_head_line is not None:
        for k in range(len(src_seg['lines'])):
            j = src_head_line + 1 + k
            if j < len(lines) and is_task(lines[j]) and task_state(lines[j]) in (' ', 'o', '?'):
                lines[j] = '- [→] ' + task_text(lines[j])

    # ② 组装今天段: 按标准分类顺序归位(1~4 标题空着也留)
    subs = collect_sub(src_seg)                   # [(主分类, 子分类或'', [备注行])]
    known = {(c, s) for c, s, _n in subs}         # 已知归属集合,兜底用
    by_key, cats = {}, []
    for cat, sub, txt in rolled:
        if sub and (cat, sub) not in known:
            sub = ''                              # 找不到归属块 → 归到分类直下,不许丢任务
        if (cat, sub) not in by_key:
            by_key[(cat, sub)] = []
        by_key[(cat, sub)].append('- [ ] ' + retag_roll(txt, src_key))
        if cat not in cats:
            cats.append(cat)
    for c, _s, _n in subs:                        # 名下有子分类的主分类也要出现(常驻)
        if c not in cats:
            cats.append(c)
    today = [today_head]
    for cat in cats_to_show(cats):
        today.append(cat)
        for c2, s2, notes2 in subs:               # 分类级备注('' 记录)紧贴标题
            if c2 == cat and s2 == '':
                today.extend(notes2)
        today.extend(by_key.get((cat, ''), []))   # 直属任务(无子分类)
    for cat in cats_to_show(cats):
        today.append(cat)
        for c2, s2, notes2 in subs:               # 分类级备注('' 记录)紧贴标题
            if c2 == cat and s2 == '':
                today.extend(notes2)
        today.extend(by_key.get((cat, ''), []))   # 直属任务(无子分类)
        first = True
        for c2, s2, notes2 in subs:               # 子分类块,保持出现顺序
            if c2 != cat or s2 == '':
                continue
            if not first:
                today.append('')                  # 块与块之间一个空行
            first = False
            today.append(s2)
            today.extend(notes2)
            today.extend(by_key.get((cat, s2), []))

    # ③ 今天段头不存在则追加到文件末尾
    if today_head not in [l.strip() for l in lines]:
        lines += [''] + today
    return '\n'.join(lines), len(rolled)


# ---------- 子命令 ----------

def cmd_daily(d):
    f = find_week_file(d)
    if f is None:
        print('本周文件不存在,请先跑 weekly。目标名: ' + week_filename(d))
        return
    today_head = '## %s %s' % ('%02d-%02d' % (d.month, d.day),
                               '周' + '一二三四五六日'[d.weekday()])
    text = open(f, encoding='utf-8').read()
    # 循环任务表: 无则播种默认(周三APAC/周四Mercado)
    text, _had = ensure_recur_block(text)
    wd_today = '周' + '一二三四五六日'[d.weekday()]
    items = [(w2, i2, t) for (w2, i2, t) in parse_recurring(text) if w2 == wd_today]
    if today_head in text:
        # 今天段已存在 → 仍检查循环任务是否缺(手动建段/新的一天表变化)
        lines = text.split('\n')
        lines, added = apply_recurring(lines, today_head, wd_today, items)
        text = '\n'.join(lines)
        open(f, 'w', encoding='utf-8').write(text)
        print('循环任务检查: %s' % ('当日循环任务已就位' if added == 0 else '新增%d条循环任务' % added))
        return
    # 今天之前最近的日期段: 按真实日期比较(不能用字符串比,跨月如 12-31 vs 01-01 会错)
    monday = week_monday(d)
    segs = split_day_sections(text)
    prev, prev_date = None, None
    for s in segs:
        if not s['key']:
            continue
        sd = seg_date(monday, s['key'])
        if sd < d and (prev_date is None or sd > prev_date):
            prev, prev_date = s, sd
    if prev is None:
        print('找不到昨天的日期段,不滚动。')
        return
    text2, n = roll_into(text, prev, prev['key'], today_head)
    lines = text2.split('\n')
    lines, added = apply_recurring(lines, today_head, wd_today, items)
    text2 = '\n'.join(lines)
    open(f, 'w', encoding='utf-8').write(text2)
    unfinished = sum(1 for l in text2.split('\n')
                     if is_task(l) and task_state(l) in (' ', 'o', '?'))
    print('✔ 今日段已创建(%d 条滚动,原行已标 [→];循环任务新增%d)。本周未完成合计: %d' %
          (n, added, unfinished))
    print('  文件: %s' % f)


def cmd_weekly(d):
    f = find_week_file(d)
    if f is not None:
        print('本周文件已存在: %s' % f)
        return
    prevf = find_prev_week_file(d)
    rolled, cats = [], []
    if prevf:
        ptext = open(prevf, encoding='utf-8').read()
        psegs = [s for s in split_day_sections(ptext) if s['key']]
        # 整周按任务正文聚合: 只认最后一次"真实状态"(跳过 [→] 影子行),
        # 这样周一标了 [ ] 但后来某天已 [x]/[-] 的任务不会被误滚
        order, first_seen, last = [], {}, {}
        for seg in psegs:
            cur_cat = CATS_DEFAULT[0]
            for l in seg['lines']:
                if l.startswith('### '):
                    cur_cat = norm_cat(l)
                    continue
                if not is_task(l):
                    continue
                txt, st = task_text(l), task_state(l)
                k = body_key(txt)
                if k not in first_seen:
                    first_seen[k] = seg['key']      # 上周最早出现的日期(兜底用)
                    order.append(k)
                if st == '→':                       # 影子行不算最新状态
                    continue
                last[k] = (cur_cat, txt, st)
        for k in order:
            cat, txt, st = last[k]
            if st not in (' ', 'o', '?'):
                continue
            if cat not in cats:
                cats.append(cat)
            # 只留一个最老的滚自日期; 没标过的用上周首次出现的日期
            rolled.append((cat, retag_roll(txt, first_seen[k])))
    today_head = '## %s %s' % ('%02d-%02d' % (d.month, d.day),
                               '周' + '一二三四五六日'[d.weekday()])
    content = ['# %s (ISO W%d)' % (d.strftime('%Y-%m'), d.isocalendar()[1]), today_head]
    by_cat = {}
    for cat, txt in rolled:
        by_cat.setdefault(cat, []).append('- [ ] ' + txt)
    for cat in cats_to_show(cats):                  # 1~4 标题空着也留
        content.append(cat)
        content.extend(by_cat.get(cat, []))
    # 循环任务表跨周持久: 从上周文件原样带走
    if prevf:
        ptext = open(prevf, encoding='utf-8').read()
        pmark = ptext.find(RECUR_MARK)
        if pmark >= 0:
            plines = ptext[pmark:].split('\n')
            block = [plines[0]]
            for pl in plines[1:]:
                if pl.strip().startswith('|') or (pl.strip().startswith('<!--') and not block):
                    block.append(pl)
                elif pl.strip() == '':
                    break
                else:
                    break
            content = block + [''] + content
    outdir = month_dir(week_monday(d))              # 跨月/跨年: 新月份目录不存在就建
    os.makedirs(outdir, exist_ok=True)
    nf = os.path.join(outdir, week_filename(d))
    open(nf, 'w', encoding='utf-8').write('\n'.join(content))
    print('✔ 本周文件已创建(滚入 %d 项上周未完成): %s' % (len(rolled), nf))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'daily'
    d = datetime.date.today()
    if '--dir' in sys.argv:
        globals()['MEMO_DIR'] = sys.argv[sys.argv.index('--dir') + 1]
    if cmd == 'daily':
        cmd_daily(d)
    elif cmd == 'weekly':
        cmd_weekly(d)
    else:
        print('未知命令: %s(可用: daily / weekly)' % cmd)


if __name__ == '__main__':
    main()
