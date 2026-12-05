#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MiniDayZ+ Reimagined 2.3.8 —— TURBO v7 生成器
从 data.orig.js（原版备份）读取，生成修改过的 data.js。可反复重跑，不会累积修改。

关键修正（v7）：
  Spawn_drop 调用是 Spawn_drop(物品ID, x, y, 变体) ——
  **第一个参数才是物品 ID**，之前改的第四个参数是耐久/变体，所以枪一直刷不出来。
  本版改为修改参数 1。

改动：
  1. 90% 的物资生成点改成「枪 + 它对应的弹药」成对（37 把枪全覆盖）
  2. 所有弹药数量固定 100 发（19 种口径/投射物）
  3. 经验收益 ×15（死亡扣分不变）
  4. 物品消耗 -1 → +1（越用越多）
  5. 堆叠上限解锁到 31415926
"""
import copy
import json
import random
import re
import sys
import os

sys.setrecursionlimit(20000)

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "data.orig.js")
DST = os.path.join(HERE, "data.js")

# ───────────────────────── 可调参数 ─────────────────────────
XP_MULT = 15
LOOT_GUN_RATE = 0.30      # 常量生成点里改成枪+弹药的比例（其余保留原版衣物食物）
RANDOM_LIST_GUN_RATIO = 0.3   # 随机列表里换成枪/弹药的元素比例（其余保留原版）
SPAWN_POINT_GUN_RATIO = 0.30  # obj218 硬编码物资点改成枪/弹药的比例
ALL_AMMO_COUNT = 100      # 所有弹药固定数量

INFINITE_ITEMS = True
INFINITE_STACK = True

# 移动速度：玩家 obj193 的 var3 是「速度加成」，游戏先归零再按 perk 累加。
# AltMove 行为的基础速度实测为 5，总速度 = 5 + var3。
# 想 N 倍速 → SPEED_BONUS = 5*N - 5。5 倍 = 20（总速度 25）。
SPEED_BONUS = 20
PLAYER_OBJ = 193

# 武器弹匣容量 & 品质（写在 Spawn_drop 里，每把枪一条）
WEAPON_MAG_SIZE = 999       # 弹匣容量（雷明顿870原=6，PKM原=50，M134原=200）
WEAPON_QUALITY = 100        # 品质/耐久档位（原为 25/25/50/50/75/100 随机）

# 全局变量初值覆盖（运行时面板可再实时改回来）
GLOBAL_DEFAULTS = {
    "LOOT_RESPAWN_TIME": 300,     # 搜过的箱子重新刷物资的间隔（原 1480）
    "Zed_per_base": 15,           # 每个安全区的僵尸数（原 5）
    "ZED_RESPAWN_TIME": 15,       # 僵尸复活间隔（原 60）
    "respawn_radius_npc": 5000,   # 僵尸刷新半径（原 2000）
    "Airdrop_Timer_ALL": 60,      # 空投间隔（原 360）
    "Day_Night_speed": 1800,      # 昼夜周期（原 720）
    "Rain": 1,                    # 一直下雨（原 0）
    "perk_cost": 0,               # 学技能免费（原 100）
}

# 载具
VEHICLE_SPEED_SCALE = 1       # Vehicle 行为参数放大倍率（1=交给面板运行时控制）
VEHICLE_PARAMS = {1000: 1, 250: 1, 125: 1, 150: 1, 225: 1}  # Vehicle 行为默认参数 -> 用途见下

# 解锁：所有角色 / 武器 / 道具默认解锁
UNLOCK_ALL = True              # True = 全部解锁
UNLOCK_PROGRESS_WEAPON = 200   # 武器解锁进度上限（界面显示 /200）
UNLOCK_PROGRESS_CHAR = 10      # 角色解锁进度（判定阈值是 3）

# 枪 → 它用的弹药
GUN_AMMO = {
    151: 12, 152: 12, 156: 13, 158: 11, 159: 14, 160: 15, 161: 15, 167: 16,
    168: 13, 169: 69, 172: 13, 173: 12, 174: 13, 175: 138, 176: 12, 177: 11,
    178: 17, 181: 100, 182: 100, 185: 101, 191: 11, 193: 11, 194: 14, 196: 17,
    197: 13, 198: 11, 199: 11, 230: 105, 232: 11, 233: 11, 234: 105, 237: 15,
    238: 15, 240: 101, 241: 11, 245: 138, 246: 13,
}
GUN_ORDER = sorted(GUN_AMMO)

# 衣物 / 背包 / 护甲 / 头盔（这些在原版里生成点很少，主动补进去）
GEAR_IDS = [
    # 裤子
    300, 301, 302, 303, 304, 305, 306,
    # 上衣
    350, 351, 352, 353, 354, 355, 358, 360, 361, 362, 363, 364, 365, 366,
    # 背包 / 挎包
    450, 451, 452, 453, 454, 455, 456, 462,
    # 背心 / 护甲
    400, 401, 402, 404, 405, 408,
    # 头盔 / 帽子
    251, 252, 253, 255, 256, 258, 259, 261, 263, 264, 266, 267, 268, 277,
]

# 近战工具（斧头类优先 —— 砍树/破门必备）
TOOL_IDS = [
    202,  # 手斧
    204,  # 消防斧
    205,  # 撬棍
    206,  # 镐
    208,  # 大锤
    213,  # 电锯
    203,  # 棒球棍
    200,  # 管钳
    201,  # 铁锹
    211,  # 武士刀
    209,  # 十字军剑
    210,  # 平底锅
    207,  # 干草叉
    212,  # 带刺球棒
    42,   # 猎刀
    43,   # 军刀
    44,   # 屠刀
    82,   # 钢锯
    110,  # 磨刀石
]

# 食物/消耗品
FOOD_IDS = [
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 30, 31, 33, 62, 63, 121,
    18, 19, 28, 29, 46, 710,   # 医疗/药品
]

# 弹药不再生成（枪已无限弹匣 + 背包弹药不减，捡弹药没意义）
SPAWN_AMMO = False

# 衣物在常量生成点里占的比例（在枪之外额外分配）
GEAR_SPAWN_RATIO = 0.20

# 弹药物品对象 ID（按 ammo_* 图片逐个核实）
AMMO_OBJECTS = [
    30,    # 5.56x45
    29,    # .45 ACP
    31,    # 7.62x54R
    58,    # 7.62x39
    57,    # 5.45x39
    59,    # .357 M
    28,    # 12 号霰弹
    444,   # .22 LR
    566,   # 9x19 P
    137,   # 9x18 M
    138,   # 9x39
    941,   # 40mm 榴弹
    942,   # VOG-25 榴弹
    1102,  # .308 Win
    1369,  # 12.7x108
    1441,  # 40mm 瘟疫榴弹
    927,   # 50 BMG 弹药箱
    393,   # 自制箭
    396,   # 复合箭
]
AMMO_OBJ_SET = set(AMMO_OBJECTS)

CONSUME_VARS = (11, 12, 13, 15, 16)

# 近战工具的对象 ID（消防斧/撬棍/手斧/镐/大锤/电锯/棒球棍/管钳/武士刀/十字军剑）
TOOL_OBJS_SET = {94, 93, 33, 463, 464, 1084, 60, 30, 1085, 1086, 1087, 1088, 1089}
# ────────────────────────────────────────────────────────────

raw = open(SRC, encoding="utf-8").read()
bom = raw.startswith("\ufeff")
body = raw.lstrip("\ufeff")

m = re.search(r'\[189,40,null,\d+,false,false,false,\d+,false,\[\[1,\[2,"Spawn_drop"\]\]\]\]', body)
if m:
    nxt = re.search(r'\[189,40,null,\d+,false,false,false,\d+,false,\[\[1,\[2,"', body[m.end():])
    blk = body[m.start(): m.end() + nxt.start()] if nxt else body[m.start():]
    valid = {int(x) for x in re.findall(r'\[\[0,\[0,0\]\],\[8,0\],\[7,\[0,(\d+)\]\]\]', blk)}
    bad = [(g, a) for g, a in GUN_AMMO.items() if g not in valid or a not in valid]
    if bad:
        sys.exit(f"[中止] 枪/弹药不在生成表: {bad}")
    print(f"[检查] {len(GUN_AMMO)} 把枪及其弹药均可生成 ✓（生成表 {len(valid)} 种）")

# ── 武器层（文本级，括号配对精确替换）：弹匣容量 + 品质 ──

def _match_close(t, i):
    """t[i]=='['，返回该数组结束后的下标"""
    d = 0
    while i < len(t):
        if t[i] == '[':
            d += 1
        elif t[i] == ']':
            d -= 1
            if d == 0:
                return i + 1
        i += 1
    raise ValueError("括号不匹配")


ACTION_RE = re.compile(r'\[(\d+),88,null,(\d+),false,')

# 第一遍：找出所有「武器品质特征」的对象 ID
QUALITY_TAIL = '[[0,25],[0,25],[0,50],[0,50],[0,75],[0,100]]'
weapon_objs = set()
for m in ACTION_RE.finditer(body):
    end = _match_close(body, m.start())
    seg = body[m.start():end]
    if f'[10,6],[7,[19,82,{QUALITY_TAIL}]' in seg:
        weapon_objs.add(int(m.group(1)))
if not weapon_objs:
    sys.exit("[中止] 没找到武器品质特征，无法定位武器对象")
print(f"[武器] 识别 {len(weapon_objs)} 个武器对象")

# 第二遍：逐个动作改写
out = []
pos = 0
n_q = n_m = n_f = n_v = n_rl = 0
for m in ACTION_RE.finditer(body):
    if m.start() < pos:
        continue
    oid = int(m.group(1))
    uid = m.group(2)
    if oid not in weapon_objs:
        continue
    end = _match_close(body, m.start())
    seg = body[m.start():end]
    if f'[10,6],[7,[19,82,{QUALITY_TAIL}]' in seg:
        # 品质 -> 固定 100
        new_seg = f'[{oid},88,null,{uid},false,[[10,6],[7,[0,{WEAPON_QUALITY}]]]]'
        n_q += 1
    elif '[10,3],[7,[19,80,' in seg:
        # 弹匣容量 random(N) -> 999
        new_seg = f'[{oid},88,null,{uid},false,[[10,3],[7,[0,{WEAPON_MAG_SIZE}]]]]'
        n_m += 1
    elif '[10,3],[7,[19,247,' in seg:
        # perk_farmer 的弹匣加成 -> 0
        new_seg = f'[{oid},88,null,{uid},false,[[10,3],[7,[0,0]]]]'
        n_f += 1
    else:
        continue
    out.append(body[pos:m.start()])
    out.append(new_seg)
    pos = end
out.append(body[pos:])
body = ''.join(out)
print(f"[武器] 弹匣 {n_m} 处改为 {WEAPON_MAG_SIZE} 发，品质 {n_q} 处改为 {WEAPON_QUALITY}，农夫加成 {n_f} 处归零")

# ── 载具：放大 Vehicle 行为参数（速度/操控）──
if VEHICLE_SPEED_SCALE != 1:
    VH_RE = re.compile(r'\[1067,(\d+),"Vehicle",\d+,(?:false|true),\[\[0,\[0,(\d+)\]\]\]\]')
    VH_RE2 = re.compile(r'\[1067,(\d+),"Vehicle",(\d+),(false|true),\[\[0,\[0,(\d+)\]\]\]\]')
    def scale_veh2(m):
        global n_v
        act, uid, flag, val = m.group(1), m.group(2), m.group(3), int(m.group(4))
        if val not in VEHICLE_PARAMS:
            return m.group(0)
        n_v += 1
        return f'[1067,{act},"Vehicle",{uid},{flag},[[0,[0,{val*VEHICLE_SPEED_SCALE}]]]]'
    body = VH_RE2.sub(scale_veh2, body)
    print(f"[载具] Vehicle 行为参数 ×{VEHICLE_SPEED_SCALE}：{n_v} 处（1000/250/125/150/225）")

# ── 物资生成点 obj218 (spawn_loot_point)：var0 = 物品 ID ──
#    这些是地图上硬编码的物资点，Trigger_spawn 每轮按 var0 生成对应物品。
#    原版 190 个点里「罐装豆子(id=1)」占 33 处最多，这才是背包被塞满的根源。
SPAWN_POINT_RE = re.compile(r'\[218,88,null,(\d+),false,\[\[10,0\],\[7,\[0,(\d+)\]\]\]\]')
_n_sp = 0
_loot_cycle = []


def _build_cycle():
    """枪 + 衣物 + 工具（含斧头）+ 食物 交替，循环使用"""
    out = list(GUN_ORDER)
    out.extend(GEAR_IDS)
    out.extend(TOOL_IDS)
    out.extend([202, 204, 205])   # 斧头类加权
    out.extend(FOOD_IDS)
    return out or [GUN_ORDER[0]]


_LOOT_CYCLE = _build_cycle()


_n_sp_total = 0
_n_sp_gun = 0


def replace_spawn_point(m):
    """按比例把物资点改成枪/弹药，其余保留原版（衣物/食物/工具）"""
    global _n_sp_total, _n_sp_gun
    uid = m.group(1)
    orig = int(m.group(2))
    idx = _n_sp_total
    _n_sp_total += 1
    # 每隔 1/ratio 个换一个枪，保证均匀分布
    step = max(1, int(round(1.0 / SPAWN_POINT_GUN_RATIO)))
    if idx % step != 0:
        return m.group(0)          # 保留原版物品
    item = _LOOT_CYCLE[_n_sp_gun % len(_LOOT_CYCLE)]
    _n_sp_gun += 1
    return f'[218,88,null,{uid},false,[[10,0],[7,[0,{item}]]]]'


body = SPAWN_POINT_RE.sub(replace_spawn_point, body)

# 物资点里剩余的弹药也换成衣物/工具（枪已无限弹匣）
_AMMO_SET = {11, 12, 13, 14, 15, 16, 17, 58, 69, 100, 101, 104, 105, 106, 138, 758, 794, 51, 52}
_SP_CYCLE = GEAR_IDS + TOOL_IDS * 2 + [202, 204, 205] * 3 + FOOD_IDS
_n_sp_swap = 0
_sp_total2 = 0


def swap_ammo_spawn(m):
    global _n_sp_swap, _sp_total2
    uid = m.group(1)
    val = int(m.group(2))
    _sp_total2 += 1
    if val in _AMMO_SET:
        item = _SP_CYCLE[_n_sp_swap % len(_SP_CYCLE)]
        _n_sp_swap += 1
        return f'[218,88,null,{uid},false,[[10,0],[7,[0,{item}]]]]'
    return m.group(0)


body = SPAWN_POINT_RE.sub(swap_ammo_spawn, body)
print(f"[掉落] 物资生成点 obj218：共 {_n_sp_total} 处，其中 {_n_sp_gun} 处改为枪，"
      f"{_n_sp_swap} 处原弹药改为衣物/工具，其余保留原版食物工具")

data = json.loads(body)
project = data["project"]

S = dict(xp_nodes=0, xp_penalty=0, consume=0, stack=0, ammo=0, speed=0, globals=0, unlock=0)
spawn_calls = []     # 参数1 为常量的调用（物品 ID 引用）
spawn_random_lists = []  # 参数1 为随机列表的调用（列表引用）


def scale_xp(expr):
    if isinstance(expr, list):
        if len(expr) == 2 and expr[0] == 0 and isinstance(expr[1], (int, float)) \
                and not isinstance(expr[1], bool):
            if expr[1] > 0:
                expr[1] = expr[1] * XP_MULT
                S["xp_nodes"] += 1
            else:
                S["xp_penalty"] += 1
            return
        for v in expr:
            if isinstance(v, list):
                scale_xp(v)


def walk(o):
    if isinstance(o, list):
        # 1. 经验
        if (len(o) == 6 and o[0] == -1 and o[1] == 122
                and isinstance(o[5], list) and len(o[5]) == 2):
            a, b = o[5]
            if (isinstance(a, list) and len(a) == 2 and a[0] == 11
                    and a[1] == "expierence_points"
                    and isinstance(b, list) and len(b) >= 2 and b[0] == 7):
                scale_xp(b[1])

        # 2. 收集 Spawn_drop 调用（参数列表 [13, p1, p2, p3, p4]）
        if (len(o) >= 6 and o[0] == 189 and o[1] == 69
                and isinstance(o[5], list) and len(o[5]) >= 2):
            pars = o[5]
            if (isinstance(pars[0], list) and pars[0] == [1, [2, "Spawn_drop"]]
                    and isinstance(pars[1], list) and len(pars[1]) >= 2
                    and pars[1][0] == 13):
                args = pars[1]
                p1 = args[1]
                # 参数1 是数字常量 → 物品 ID 固定
                if (isinstance(p1, list) and len(p1) == 2 and p1[0] == 7
                        and isinstance(p1[1], list) and len(p1[1]) == 2
                        and p1[1][0] == 0 and isinstance(p1[1][1], int)):
                    spawn_calls.append(p1[1])
                # 参数1 是 [19,82,[[0,N],...]] → 从列表里随机选物品 ID
                elif (isinstance(p1, list) and len(p1) == 2 and p1[0] == 7
                        and isinstance(p1[1], list) and len(p1[1]) == 3
                        and p1[1][0] == 19 and p1[1][1] == 82
                        and isinstance(p1[1][2], list)):
                    spawn_random_lists.append(p1[1][2])

        # 3. 所有弹药：数量固定
        if (len(o) >= 5 and isinstance(o[0], int) and o[0] in AMMO_OBJ_SET
                and o[1] == 88 and isinstance(o[5], list) and len(o[5]) == 2
                and o[5][0] == [10, 1]):
            val = o[5][1]
            if isinstance(val, list) and val[0] == 7:
                old = val[1]
                if not (isinstance(old, list) and old[0] == 20):
                    val[1] = [0, ALL_AMMO_COUNT]
                    S["ammo"] += 1

        # 4. 弹药数量加成归零
        if (len(o) >= 5 and isinstance(o[0], int) and o[0] in AMMO_OBJ_SET
                and o[1] == 83 and isinstance(o[5], list) and len(o[5]) == 2
                and o[5][0] == [10, 1]
                and isinstance(o[5][1], list) and o[5][1][0] == 7
                and isinstance(o[5][1][1], list) and o[5][1][1][0] == 0):
            o[5][1] = [7, [0, 0]]

        # 4.5 近战工具品质拉满（斧头类用几下就坏很烦）
        if (len(o) >= 5 and isinstance(o[0], int) and o[0] in TOOL_OBJS_SET
                and o[1] == 88 and isinstance(o[5], list) and len(o[5]) == 2
                and o[5][0] == [10, 6]):
            val = o[5][1]
            if (isinstance(val, list) and val[0] == 7
                    and isinstance(val[1], list) and val[1][0] == 19):
                val[1] = [0, 100]
                S["toolq"] = S.get("toolq", 0) + 1

        # 5. 物品消耗 -1 → +1
        if (len(o) == 2 and o[0] == 0 and isinstance(o[1], list)
                and len(o[1]) == 3 and o[1][0] == 5
                and isinstance(o[1][1], list) and len(o[1][1]) == 5
                and o[1][1][:2] == [21, 6] and o[1][1][4] in CONSUME_VARS
                and o[1][2] == [0, 1]):
            o[1][2][1] = -1
            S["consume"] += 1

        # 5.5 移动速度：把「速度加成归零」改成常驻基数
        if (len(o) >= 5 and isinstance(o[0], int) and o[0] == PLAYER_OBJ
                and o[1] == 88 and isinstance(o[5], list) and len(o[5]) == 2
                and o[5][0] == [10, 3] and o[5][1] == [7, [0, 0]]):
            o[5][1] = [7, [0, SPEED_BONUS]]
            S["speed"] += 1

        # 6. 堆叠上限解锁
        if (len(o) == 4 and o[0] == 18
                and o[1] == [12, [23, "perk_cybb"], [0, 1]]
                and o[2] == [0, 31415926]):
            o.clear()
            o.extend([0, 31415926])
            S["stack"] += 1
            return

        for v in o:
            walk(v)
    elif isinstance(o, dict):
        for v in o.values():
            walk(v)


def set_unlocks(o):
    """把所有 *unlock 变量设为 1（已解锁），进度变量拉满"""
    if isinstance(o, list):
        if (len(o) >= 4 and isinstance(o[0], int) and o[0] == 1
                and isinstance(o[1], str) and isinstance(o[3], (int, float))
                and not isinstance(o[3], bool) and 'unlock' in o[1]):
            nm = o[1]
            if nm.endswith('_progress') or '_progress_step' in nm:
                o[3] = UNLOCK_PROGRESS_WEAPON if not nm.startswith('char_') else UNLOCK_PROGRESS_CHAR
            elif nm != 'unlock':
                o[3] = 1
            S["unlock"] += 1
        for v in o:
            set_unlocks(v)
    elif isinstance(o, dict):
        for v in o.values():
            set_unlocks(v)


def set_globals(o):
    """把全局变量初值改成推荐值"""
    if isinstance(o, list):
        if (len(o) >= 4 and isinstance(o[0], int) and o[0] == 1
                and isinstance(o[1], str) and o[1] in GLOBAL_DEFAULTS
                and isinstance(o[3], (int, float)) and not isinstance(o[3], bool)):
            o[3] = GLOBAL_DEFAULTS[o[1]]
            S["globals"] += 1
        for v in o:
            set_globals(v)
    elif isinstance(o, dict):
        for v in o.values():
            set_globals(v)


walk(project)
set_globals(project)
if UNLOCK_ALL:
    set_unlocks(project)

# ── 核心：把 Spawn_drop 的参数1（真正的物品 ID）改成枪 / 对应弹药 ──
total = len(spawn_calls)
paid = int(total * LOOT_GUN_RATE)
if paid % 2:
    paid -= 1
# 非枪物品轮转池：衣物权重2、工具权重2、斧头额外加权、食物权重1
_AXES = [202, 204, 205]          # 手斧 / 消防斧 / 撬棍
_FILLER = GEAR_IDS * 2 + TOOL_IDS * 2 + _AXES * 3 + FOOD_IDS
if not _FILLER:
    _FILLER = GEAR_IDS

gun_pos = 0
fill_pos = 0
for idx in range(paid):
    gun = GUN_ORDER[gun_pos % len(GUN_ORDER)]
    if idx % 2 == 0:
        spawn_calls[idx][1] = gun              # 枪
    else:
        if SPAWN_AMMO:
            spawn_calls[idx][1] = GUN_AMMO[gun]
        else:
            spawn_calls[idx][1] = _FILLER[fill_pos % len(_FILLER)]
            fill_pos += 1
        gun_pos += 1

# ── 随机列表：把 Spawn_drop 参数1 的「随机物品列表」换成枪/弹药 ──
def build_loot_list(n, orig_ids=None):
    """保留一部分原版元素，其余换成枪/衣物/工具，保证物资多样性"""
    base = []
    for gun in GUN_ORDER:
        base.append(gun)
    base.extend(GEAR_IDS)
    base.extend(TOOL_IDS * 2)
    base.extend(_AXES * 3)
    out_ids = []
    step = max(1, int(round(1.0 / RANDOM_LIST_GUN_RATIO))) if RANDOM_LIST_GUN_RATIO > 0 else 10**9
    gi = 0
    for i in range(n):
        if orig_ids is not None and i % step != 0:
            out_ids.append(orig_ids[i])      # 保留原版
        else:
            out_ids.append(base[gi % len(base)])
            gi += 1
    return out_ids[:n]


for lst in spawn_random_lists:
    n = len(lst)
    if n == 0:
        continue
    orig_ids = []
    for e in lst:
        if isinstance(e, list) and len(e) == 2 and e[0] == 0 and isinstance(e[1], int):
            orig_ids.append(e[1])
        else:
            orig_ids.append(1)
    ids = build_loot_list(n, orig_ids)
    lst.clear()
    lst.extend([0, i] for i in ids)

# ── 衣物/背包补充：把一部分生成点改成衣物，避免满地都是枪 ──
_n_gear = 0
if GEAR_SPAWN_RATIO > 0:
    gear_start = paid
    gear_end = min(total, paid + int(total * GEAR_SPAWN_RATIO))
    _gear_pool = GEAR_IDS + TOOL_IDS * 2 + _AXES * 2 + FOOD_IDS * 2
    for idx in range(gear_start, gear_end):
        spawn_calls[idx][1] = _gear_pool[_n_gear % len(_gear_pool)]
        _n_gear += 1

# ── 清除剩余弹药生成点：全部改成衣物/工具/食物 ──
#    枪已经有无限弹匣 + 背包弹药不减，地上再刷弹药纯属浪费生成位。
AMMO_IDS = {11, 12, 13, 14, 15, 16, 17, 58, 69, 100, 101, 104, 105, 106, 138, 758, 794, 51, 52}
_SWAP_POOL = GEAR_IDS * 2 + TOOL_IDS * 2 + _AXES * 2 + FOOD_IDS * 4
_n_swap = 0
for _call in spawn_calls:
    if _call[1] in AMMO_IDS:
        _call[1] = _SWAP_POOL[_n_swap % len(_SWAP_POOL)]
        _n_swap += 1

# ── 出生自带消防斧（id=204）──
#    注意：必须放在配对逻辑之后执行，且直接覆盖「第一个 Spawn_drop」，
#    因为配对会把初始装备的 T恤(350) 改成枪，按原 ID 匹配会落空。
STARTER_AXE = 204


def grant_starter_axe(proj):
    try:
        base = proj[6][0][1][555][7][14]
    except (IndexError, TypeError, KeyError):
        print("[开局] ✗ 找不到初始装备节点，跳过")
        return 0

    n = 0

    def walk(x, depth=0):
        nonlocal n
        if depth > 12:
            return
        if isinstance(x, list):
            # 判断是不是「动作列表」（元素都是动作，且含 Spawn_drop）
            if (x and isinstance(x[0], list) and len(x[0]) >= 6 and isinstance(x[0][0], int)
                    and all(isinstance(e, list) and len(e) >= 6 and isinstance(e[0], int) for e in x)):
                has_spawn = any(len(e) >= 6 and e[0] == 189 and e[1] == 69
                                and isinstance(e[5], list) and len(e[5]) >= 2
                                and isinstance(e[5][0], list) and e[5][0] == [1, [2, "Spawn_drop"]]
                                for e in x)
                if has_spawn:
                    for e in x:
                        if (len(e) >= 6 and e[0] == 189 and e[1] == 69
                                and isinstance(e[5], list) and len(e[5]) >= 2
                                and isinstance(e[5][0], list)
                                and e[5][0] == [1, [2, "Spawn_drop"]]):
                            e[5][1][1] = [7, [0, STARTER_AXE]]
                            n += 1
                            break          # 每个动作列表只覆盖第一件
            for y in x:
                walk(y, depth + 1)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y, depth + 1)

    walk(base)
    return n


_n_starter = grant_starter_axe(project)
print(f"[开局] 出生自带消防斧(204)：{_n_starter} 个角色分支各 1 把")

out = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
open(DST, "w", encoding="utf-8").write(("\ufeff" if bom else "") + out)

# ★ 关键：游戏用 Service Worker 离线缓存，sw.js 按 offline.js 里的 version 生成缓存名。
#   版本不变就一直用缓存的旧 data.js —— 改文件也不会生效。
#   所以每次生成后必须换一个 version，强制 SW 重新下载 data.js。
import hashlib
OFFLINE = os.path.join(HERE, "offline.js")
if os.path.exists(OFFLINE):
    digest = hashlib.md5(out.encode("utf-8")).hexdigest()[:12]
    new_ver = "2.3.8-turbo-" + digest
    oj = open(OFFLINE, encoding="utf-8").read()
    oj2 = re.sub(r'"version"\s*:\s*"[^"]*"', '"version": "%s"' % new_ver, oj, count=1)
    if oj2 != oj:
        open(OFFLINE, "w", encoding="utf-8").write(oj2)
        print(f"[缓存] offline.js 版本已更新为 {new_ver}（强制 Service Worker 重新加载 data.js）")

print(f"[掉落] 常量生成点 {total} 个：{paid} 个（{paid*100//total}%）改为枪+弹药成对"
      f"（{paid//2} 对，覆盖 {len(GUN_ORDER)} 把枪）")
print(f"[掉落] 衣物/背包补充：{_n_gear} 处（原版衣物生成点偏少）")
print(f"[掉落] 清除弹药生成点：{_n_swap} 处改为衣物/工具/食物（枪已无限弹匣）")
print(f"[掉落] 随机列表 {len(spawn_random_lists)} 处：{int(RANDOM_LIST_GUN_RATIO*100)}% 元素改为枪/弹药，"
      f"其余保留原版物品")
print(f"[弹药] {len(AMMO_OBJECTS)} 种口径数量固定 {ALL_AMMO_COUNT} 发（{S['ammo']} 处赋值，加成归零）")
print(f"[经验] 常量节点 ×{XP_MULT}：{S['xp_nodes']} 个；扣分保持原样 {S['xp_penalty']} 处")
if INFINITE_ITEMS:
    print(f"[无限] 消耗动作 -1 → +1：{S['consume']} 处")
if INFINITE_STACK:
    print(f"[上限] 堆叠上限解锁：{S['stack']} 处")
print(f"[工具] 近战工具品质拉满 100%：{S.get('toolq',0)} 处")
print(f"[速度] 玩家移动速度常驻加成 +{SPEED_BONUS}（{S['speed']} 处）")
print(f"[全局] 全局变量初值覆盖 {S['globals']} 处：{', '.join(sorted(GLOBAL_DEFAULTS))}")
if UNLOCK_ALL:
    print(f"[解锁] 角色/武器/道具全部解锁：{S['unlock']} 个变量设为已解锁")
print(f"[输出] {DST}  {os.path.getsize(DST) / 1024 / 1024:.1f} MB")
