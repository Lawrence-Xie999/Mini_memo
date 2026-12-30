# -*- coding: utf-8 -*-
"""smoke_test.py — 开发期冒烟测试(纯内存样例,不碰真实数据)

用法: python smoke_test.py
全过 → 打印 OK;有失败 → 打印 got/want 差异,退出码 1。
以后 roll_into 组装、weekly 聚合的断言也往这里加。
"""
import memo_tool as m

SAMPLE = """### 4. 软件
- [-] 已取消,不该被收集
#### 4.1 PMO工作台
--备注：60%精力
- [ ] 熟悉代码
#### 4.2 ISC项目
- [ ] 需求调研

### 5. 待办
--备注：直接挂在主分类上的备注
- [ ] 买贴纸
"""
seg = {'key': '12-29', 'head': '## 12-29 周二', 'lines': SAMPLE.split('\n')}


def check(name, got, want):
    if got == want:
        print('%-18s OK' % name)
        return True
    print('%-18s MISMATCH\n  got : %r\n  want: %r' % (name, got, want))
    return False


ok = True
ok &= check('collect_subcats', m.collect_subcats(seg), [
    ('### 4. 软件', '#### 4.1 PMO工作台', ['--备注：60%精力']),
    ('### 4. 软件', '#### 4.2 ISC项目', []),
    ('### 5. 待办', '', ['--备注：直接挂在主分类上的备注']),
])
ok &= check('collect_unfinished', m.collect_unfinished(seg), [
    ('### 4. 软件', '#### 4.1 PMO工作台', '熟悉代码'),
    ('### 4. 软件', '#### 4.2 ISC项目', '需求调研'),
    ('### 5. 待办', '', '买贴纸'),
])
raise SystemExit(0 if ok else 1)
