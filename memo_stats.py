# -*- coding: utf-8 -*-
"""memo_stats.py — 备忘录周健康报告(只读,不改任何文件)

用法:
  python memo_stats.py            # 本周报告(周一早上的"健康检查",也可随时跑)
  python memo_stats.py --dir <目录>   # 测试用

统计口径(2026-12-17 批准, 2026-12-21 修订):
  首次出现日 : 取任务行上的 (滚自MM-DD) 日期(跨月/跨年自动推算);
               没有滚自标记就是该行所在的日期段。
  滞留天数   : 今天 - 首次出现日(跨周连续计算,不因换周清零); ≥5 天标 ⚠
  新增       : 首次出现日落在本周(周一~周日)的任务数; 滚入的不算新增
  周完成率   : [x] / 全部非[-] 任务(含滚入的)
  滚动次数   : 本周文件里该任务被滚走的次数 = [→] 行数 + 从更早日期滚入(算 1 次)
  取消率     : [-] 占全部任务比例
"""
import os
import re
import sys
import datetime

# 复用 memo_tool 的解析器(单一事实来源,不复制正则)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import memo_tool
from memo_tool import (RE_DAY, week_monday, find_week_file, find_prev_week_file,
                       split_day_sections, is_task, task_state, task_text,
                       week_filename, strip_tail_tags, seg_date as resolve_seg_date)

WARNING_STALE = 5          # 滞留超过 N 天 → ⚠


# ---------- 日期与文本小工具 ----------


def resolve_roll_date(mmdd, ref):
    """'滚自12-17' 的 '12-17' → date。以 ref(今天)为参照:
    候选日期比今天还晚 60 天以上 → 一定是去年的日期(跨年,如 1 月看 12-28)"""
    m, dd = int(mmdd[:2]), int(mmdd[3:5])
    y = ref.year
    try:
        d = datetime.date(y, m, dd)
    except ValueError:
        d = datetime.date(y, m, 28)
    if d > ref + datetime.timedelta(days=60):
        d = d.replace(year=y - 1)
    return d


def body_key(text):
    """任务正文比对键: 去掉 --备注 和行尾所有 (每周x)/(滚自xx-xx)/(上周) 标记"""
    t = re.split(r'\s*--备注[:：]\s*', text)[0]
    return strip_tail_tags(t).strip()


def clean_text(text):
    """报告里展示的任务名: 任务正文 + 备注(如有),不带滚自/每周标记"""
    parts = re.split(r'\s*--备注[:：]\s*', text, 1)
    body = strip_tail_tags(parts[0]).strip()
    if len(parts) > 1 and parts[1].strip():
        return '%s --备注: %s' % (body, strip_tail_tags(parts[1]).strip())
    return body


# ---------- 数据收集 ----------

def collect_tasks(path, monday, today):
    """读一个周文件,按任务正文聚合 → {key: {text, final, first, rolls, seg_first}}"""
    tasks = {}
    if not path or not os.path.exists(path):
        return tasks
    text = open(path, encoding='utf-8').read()
    arrows = {}                                  # key -> [→] 行数
    for seg in split_day_sections(text):
        if not seg['key']:
            continue
        seg_date = resolve_seg_date(monday, seg['key'])
        for l in seg['lines']:
            if not is_task(l):
                continue
            st, txt = task_state(l), task_text(l)
            k = body_key(txt)
            t = tasks.setdefault(k, {'final': st, 'first': seg_date,
                                     'seg_first': seg_date, 'text': clean_text(txt)})
            if st != '→':                        # [→] 是影子行,不算最新状态
                t['final'] = st
            if seg_date < t['seg_first']:
                t['seg_first'] = seg_date
            if seg_date < t['first']:
                t['first'] = seg_date
            if st == '→':
                arrows[k] = arrows.get(k, 0) + 1
            m = memo_tool.RE_ROLL_DATE.search(txt)
            if m:                                # 滚自标记给出更早的来源日
                d = resolve_roll_date(m.group(1), today)
                if d < t['first']:
                    t['first'] = d
    for k, t in tasks.items():
        # 滚动次数 = 本周被滚走的 [→] 次数 + 是否从更早日期滚入(是则 +1)
        t['rolls'] = arrows.get(k, 0) + (1 if t['first'] < t['seg_first'] else 0)
    return tasks


# ---------- 报告 ----------

def report(d):
    today = datetime.date.today()
    monday = week_monday(d)
    week_end = monday + datetime.timedelta(days=6)
    f = find_week_file(d)
    tasks = collect_tasks(f, monday, today)
    if not tasks:
        print('本周文件不存在或没有任务。目标: %s' % week_filename(d))
        return
    active = {k: t for k, t in tasks.items() if t['final'] in (' ', 'o', '?')}
    done = {k: t for k, t in tasks.items() if t['final'] == 'x'}
    cancelled = {k: t for k, t in tasks.items() if t['final'] == '-'}
    total_live = len(active) + len(done)
    rate = (100.0 * len(done) / total_live) if total_live else 0.0

    # 任务流量: 新增 = 首次出现日落在本周的任务(滚入的不算);按天分布
    added_by_day = {}
    for t in tasks.values():
        if monday <= t['first'] <= week_end:
            added_by_day[t['first']] = added_by_day.get(t['first'], 0) + 1
    added_today = added_by_day.get(today, 0)
    added_total = sum(added_by_day.values())

    # 上周新增趋势(同样口径)
    added_prev_week = None
    prevf = find_prev_week_file(d)
    if prevf:
        pm = week_monday(d - datetime.timedelta(days=7))
        ptasks = collect_tasks(prevf, pm, today)
        added_prev_week = sum(1 for t in ptasks.values()
                              if pm <= t['first'] <= pm + datetime.timedelta(days=6))

    print('=' * 46)
    print(' 备忘录周健康报告  %s' % today.strftime('%Y-%m-%d %a'))
    print('=' * 46)
    trend = ('(上周 %d)' % added_prev_week) if added_prev_week is not None else ''
    print('任务流量: 本周新增%d(今日+%d)%s | 完成%d | 现存%d | 净变化%+d' % (
        added_total, added_today, trend, len(done), len(active),
        added_total - len(done) - len(cancelled)))
    day_names = '一二三四五六日'
    flow = ' | '.join(
        '%s %d' % (day_names[(monday + datetime.timedelta(days=i)).weekday()],
                   added_by_day.get(monday + datetime.timedelta(days=i), 0))
        for i in range(7))
    print('新增分布: ' + flow)
    print('完成率: %d/%d = %.0f%%   取消: %d   进行中: %d' % (
        len(done), total_live, rate, len(cancelled),
        sum(1 for t in active.values() if t['final'] == 'o')))
    if active:
        print('滚动分布: ' + ', '.join(
            '滚%d次×%d' % (n, sum(1 for t in active.values() if t['rolls'] == n))
            for n in sorted({t['rolls'] for t in active.values()})))
    else:
        print('滚动分布: (无进行中任务)')

    ranked = sorted(active.values(), key=lambda t: max(0, (today - t['first']).days), reverse=True)
    if ranked:
        print('\n— 滞留排行(TOP%d, 首次出现 → 今) —' % min(8, len(ranked)))
        for t in ranked[:8]:
            days = max(0, (today - t['first']).days)
            mark = '⚠' if days >= WARNING_STALE else ' '
            st = {'o': 'o ', '?': '? '}.get(t['final'], '')
            print(' %s %2d天 | %s%s' % (mark, days, st, t['text'][:60]))
    q = [t for t in tasks.values() if t['final'] == '?']
    if q:
        print('\n— [?] 疑问项 —')
        for t in q:
            print('  ? %s' % t['text'][:46])
    print('\n评价: ' + (
        '高效的一周!' if rate >= 70 else
        '正常范围。' if rate >= 45 else
        '⚠ 完成率偏低:任务在堆积,考虑砍掉[-]或升级求助。'))


def main():
    d = datetime.date.today()
    if '--dir' in sys.argv:
        memo_tool.MEMO_DIR = sys.argv[sys.argv.index('--dir') + 1]
    report(d)


if __name__ == '__main__':
    main()
