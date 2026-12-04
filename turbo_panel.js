/* ============================================================
 * MiniDayZ TURBO — 魔改调参面板
 * 在游戏右上角加一个 ⚙ 按钮，实时开关各种改动。
 * 全部通过运行时接口生效，无需重新生成 data.js。
 *
 *   运行时接口（已实测）：
 *     window.cr_getC2Runtime().tD          -> 全局变量表 [{name, data}, ...]
 *     window.cr_getC2Runtime().S[1030]      -> 武器对象类型
 *         .instances / .q                  -> 武器实例数组
 *         inst.cc[3]                       -> 弹匣内弹药数
 *         inst.cc[6]                       -> 耐久度
 *
 * 状态存在 localStorage['mdz_turbo_panel']，刷新后保留。
 * 快捷键 F2 开合。
 * ============================================================ */
(function () {
  'use strict';

  var LS_KEY = 'mdz_turbo_panel';
  var WEAPON_TYPE = 1030;
  var MAG_TARGET = 999;
  var DUR_TARGET = 100;

  // 载具
  var VEHICLE_TYPE = 1067;
  var VEH_FUEL = 9999;
  var VEH_DUR = 9999;
  var VEH_SPEED_SCALE = 3;      // 载具行为参数放大倍率
  // Vehicle 行为的默认参数（运行时 inst.type.be 里能找到）
  var VEH_PARAMS = { 1000: 1, 250: 1, 125: 1, 150: 1, 225: 1 };
  var vehState = new WeakMap();   // 类型 -> 行为参数原始值
  var vehOrig = new WeakMap();   // 实例 -> cc 原始值

  /* ---------- 改动项定义 ----------
   * vars: { 变量名: [关闭时的值, 开启时的值] }
   *      关闭时写回「关闭值」，开启时写「开启值」。
   *      关闭值用游戏原版值；开着的时候每 400ms 复写一次，
   *      防止被难度设定/新的一天重置覆盖。
   */
  var OPTS = [
    {
      group: '物资与刷新',
      items: [
        {
          id: 'loot', label: '物资快速刷新', hint: '搜过的箱子每 60 秒重新刷物资',
          vars: { LOOT_RESPAWN_TIME: [1480, 60] }
        },
        {
          id: 'zedn', label: '僵尸更多', hint: '每个安全区 15 只（原 5）',
          vars: { Zed_per_base: [5, 15] }
        },
        {
          id: 'zedt', label: '僵尸刷新更快', hint: '复活间隔 15 秒（原 60）',
          vars: { ZED_RESPAWN_TIME: [60, 15] }
        },
        {
          id: 'zedr', label: '僵尸刷新更远', hint: '刷新半径 5000（原 2000）',
          vars: { respawn_radius_npc: [2000, 5000] }
        },
        {
          id: 'airdrop', label: '空投频繁', hint: '每 60 秒一架（原 360）',
          vars: { Airdrop_Timer_ALL: [360, 60] }
        }
      ]
    },
    {
      group: '战斗',
      items: [
        {
          id: 'zeddmg', label: '僵尸不伤人', hint: '所有僵尸伤害 0',
          vars: { Zed_dmg: [9, 0], Zed_army_dmg: [13, 0], Zed_fast_dmg: [6, 0] }
        },
        {
          id: 'mag', label: '无限弹匣', hint: '弹匣拉满 999 发', weapon: true
        },
        {
          id: 'dur', label: '满耐久', hint: '所有武器耐久 100%', weapon: true
        }
      ]
    },
    {
      group: '生存',
      items: [
        {
          id: 'food', label: '不饿不渴', hint: '饥饿口渴速度归零',
          vars: {
            Novice_starving: [0.5, 0], Novice_thirsty: [0.5, 0],
            Regular_starving: [0.75, 0], Regular_thirsty: [0.75, 0],
            Veteran_starving: [1, 0], Veteran_thirsty: [1, 0]
          }
        },
        {
          id: 'cold', label: '不受寒冷', hint: '不再冻伤',
          vars: { Day_cold: [6, 0], Night_cold: [1, 0], Rain_cold: [1, 0] }
        }
      ]
    },
    {
      group: '成长',
      items: [
        {
          id: 'perkfree', label: '技能免费', hint: '学技能不花钱',
          vars: { perk_cost: [100, 0] }
        },
        {
          id: 'perkall', label: '全 perk 开启', hint: '132 个 perk 全部激活', perks: true
        }
      ]
    },
    {
      group: '载具',
      items: [
        {
          id: 'vehfuel', label: '永不缺油', hint: '油量锁满，油箱无限',
          vehicle: 'fuel'
        },
        {
          id: 'vehdur', label: '无限耐久', hint: '车永不报废',
          vehicle: 'dur'
        },
        {
          id: 'vehspeed', label: '载具加速', hint: '速度/操控 ×' + 3,
          vehicle: 'speed'
        }
      ]
    },
    {
      group: '解锁',
      items: [
        {
          id: 'unlockall', label: '全部角色/武器解锁', hint: '18 角色 + 8 武器 + 5 道具全开',
          unlock: true
        }
      ]
    },
    {
      group: '世界',
      items: [
        {
          id: 'daynight', label: '白天更长', hint: '昼夜周期 1800（原 720）',
          vars: { Day_Night_speed: [720, 1800] }
        },
        {
          id: 'rain', label: '一直下雨', hint: '常驻降雨',
          vars: { Rain: [0, 1] }
        }
      ]
    }
  ];

  /* 推荐预设：只包含「爽但还能玩」的组合 */
  var RECOMMENDED = ['loot', 'mag', 'dur', 'zeddmg', 'food', 'zedn', 'airdrop', 'perkfree', 'unlockall',
                   'vehfuel', 'vehdur', 'vehspeed'];

  /* ---------- 运行时辅助 ---------- */
  function rt() {
    try { return window.cr_getC2Runtime && window.cr_getC2Runtime(); } catch (e) { return null; }
  }
  function globals() {
    var r = rt();
    return (r && r.tD) ? r.tD : null;
  }
  function findVar(name) {
    var g = globals();
    if (!g) return null;
    for (var i = 0; i < g.length; i++) if (g[i] && g[i].name === name) return g[i];
    return null;
  }
  function setVar(name, val) {
    var v = findVar(name);
    if (v) { v.data = val; return true; }
    return false;
  }

  /* ---------- 状态 ---------- */
  var state = {};
  function loadState() {
    try {
      var raw = localStorage.getItem(LS_KEY);
      state = raw ? JSON.parse(raw) : {};
      if (!state || typeof state !== 'object') state = {};
    } catch (e) { state = {}; }
    // 首次使用：默认只开推荐项
    if (!state.__init) {
      state.__init = 1;
      RECOMMENDED.forEach(function (id) { state[id] = true; });
      saveState();
    }
  }
  function saveState() {
    try { localStorage.setItem(LS_KEY, JSON.stringify(state)); } catch (e) { }
  }

  /* ---------- 应用逻辑 ---------- */
  function applyAll() {
    var g = globals();
    if (!g) return;
    for (var gi = 0; gi < OPTS.length; gi++) {
      var items = OPTS[gi].items;
      for (var ii = 0; ii < items.length; ii++) {
        var it = items[ii];
        if (it.vars) {
          var st = state[it.id];
          if (st === undefined) continue;   // 未触碰 → 保持游戏原值
          for (var name in it.vars) {
            if (!Object.prototype.hasOwnProperty.call(it.vars, name)) continue;
            var pair = it.vars[name];
            setVar(name, st ? pair[1] : pair[0]);
          }
        }
        if (it.unlock && state[it.id] !== undefined) {
          // 所有 *unlock 变量设为 1，进度变量拉满
          for (var u = 0; u < g.length; u++) {
            var ue = g[u];
            if (!ue || typeof ue.name !== 'string') continue;
            if (ue.name.indexOf('unlock') < 0) continue;
            if (ue.name.endsWith('_progress') || ue.name.indexOf('_progress_step') >= 0) {
              ue.data = ue.name.indexOf('char_') === 0 ? 10 : 200;
            } else if (ue.name !== 'unlock') {
              ue.data = state[it.id] ? 1 : 0;
            }
          }
        }
        if (it.vehicle && state[it.id] !== undefined) {
          applyVehicles(it.vehicle, state[it.id]);
        }
        if (it.perks && state[it.id] !== undefined) {
          // perk 全开 / 全关
          for (var k = 0; k < g.length; k++) {
            var e = g[k];
            if (e && typeof e.name === 'string' && e.name.indexOf('perk_') === 0
              && e.name !== 'perk_cost') {
              e.data = state[it.id] ? 1 : 0;
            }
          }
        }
      }
    }
    enforceWeapons();
  }

  /* ---------- 载具 ---------- */
  function applyVehicles(kind, on) {
    var r = rt();
    if (!r || !r.S) return;
    var t = r.S[VEHICLE_TYPE];
    if (!t) return;
    var list = t.instances || t.q || [];
    for (var i = 0; i < list.length; i++) {
      var inst = list[i];
      if (!inst) continue;
      var a = inst.cc;
      if (a) {
        if (kind === 'fuel' || kind === 'dur') {
          var rec = vehOrig.get(inst);
          if (!rec) {
            rec = { c1: a[1], c2: a[2], c3: a[3], c4: a[4] };
            vehOrig.set(inst, rec);
          }
          if (kind === 'fuel') { a[3] = on ? VEH_FUEL : rec.c3; a[4] = on ? VEH_FUEL : rec.c4; }
          if (kind === 'dur') { a[1] = on ? VEH_DUR : rec.c1; a[2] = on ? VEH_DUR : rec.c2; }
        }
      }
      if (kind === 'speed') scaleVehicle(inst, on ? VEH_SPEED_SCALE : 1);
    }
  }

  /* Vehicle 行为实例 = inst.da[0]
     B = 行为参数数组 [最大速度, 加速度, 刹车, 转向, 悬挂, ...]
     Za/za/Bb 是同值的具名副本（行为内部直接用它们）
     放大这几项 = 车更快更灵活 */
  var VEH_SCALE_KEYS = ['Za', 'za', 'Bb'];

  function scaleVehicle(inst, factor) {
    var beh = inst && inst.da && inst.da[0];
    if (!beh) return;
    var rec = vehState.get(inst);
    if (!rec) {
      rec = { named: {}, arr: [] };
      for (var k = 0; k < VEH_SCALE_KEYS.length; k++) {
        var key = VEH_SCALE_KEYS[k];
        if (typeof beh[key] === 'number') rec.named[key] = beh[key];
      }
      if (Array.isArray(beh.B)) {
        for (var i = 0; i < Math.min(beh.B.length, 5); i++) {
          if (typeof beh.B[i] === 'number') rec.arr.push([i, beh.B[i]]);
        }
      }
      vehState.set(inst, rec);
    }
    for (var key2 in rec.named) {
      beh[key2] = factor === 1 ? rec.named[key2] : rec.named[key2] * factor;
    }
    for (var j = 0; j < rec.arr.length; j++) {
      beh.B[rec.arr[j][0]] = factor === 1 ? rec.arr[j][1] : rec.arr[j][1] * factor;
    }
  }

  function enforceWeapons() {
    if (!state.mag && !state.dur) return;
    var r = rt();
    if (!r || !r.S) return;
    var t = r.S[WEAPON_TYPE];
    if (!t) return;
    var list = t.instances || t.q || [];
    for (var i = 0; i < list.length; i++) {
      var a = list[i] && list[i].cc;
      if (!a) continue;
      if (state.mag && typeof a[3] === 'number' && a[3] < MAG_TARGET) a[3] = MAG_TARGET;
      if (state.dur && typeof a[6] === 'number' && a[6] < DUR_TARGET) a[6] = DUR_TARGET;
    }
  }

  /* ---------- UI ---------- */
  var btn, panel, statusEl;
  function buildUI() {
    if (document.getElementById('mdzTurboBtn')) return;

    var st = document.createElement('style');
    st.textContent = [
      '#mdzTurboBtn{position:fixed;top:8px;right:8px;z-index:99999;',
      'background:rgba(18,20,24,.88);color:#9dc651;border:2px solid #9dc651;',
      'font-family:"Courier New",monospace;font-size:15px;font-weight:bold;',
      'padding:6px 12px;cursor:pointer;border-radius:4px;user-select:none;',
      'box-shadow:0 0 10px rgba(0,0,0,.6)}',
      '#mdzTurboBtn:hover{background:#9dc651;color:#12141a}',
      '#mdzTurboPanel{position:fixed;top:48px;right:8px;z-index:99999;width:340px;',
      'max-height:88vh;overflow-y:auto;display:none;',
      'background:rgba(14,16,20,.96);border:2px solid #9dc651;border-radius:6px;',
      'color:#d8dde3;font-family:"Courier New","Microsoft YaHei",monospace;font-size:13px;',
      'padding:10px 12px;box-shadow:0 4px 22px rgba(0,0,0,.75)}',
      '#mdzTurboPanel h3{margin:0 0 8px;font-size:14px;color:#9dc651;letter-spacing:1px}',
      '#mdzTurboPanel .grp{margin:10px 0 4px;color:#8fa3b8;font-size:12px;',
      'border-bottom:1px solid #2b323c;padding-bottom:3px}',
      '#mdzTurboPanel label{display:flex;align-items:flex-start;gap:8px;',
      'padding:4px 2px;cursor:pointer;line-height:1.35}',
      '#mdzTurboPanel label:hover{background:rgba(157,198,81,.10)}',
      '#mdzTurboPanel input[type=checkbox]{margin:2px 0 0;accent-color:#9dc651;',
      'width:15px;height:15px;cursor:pointer;flex:none}',
      '#mdzTurboPanel .tx{flex:1}',
      '#mdzTurboPanel .hint{display:block;color:#6f7d8c;font-size:11px}',
      '#mdzTurboPanel .bar{display:flex;gap:6px;margin-bottom:8px}',
      '#mdzTurboPanel button{flex:1;background:#232a33;color:#9dc651;',
      'border:1px solid #3d4756;border-radius:3px;padding:6px 4px;cursor:pointer;',
      'font-family:inherit;font-size:12px}',
      '#mdzTurboPanel button:hover{background:#9dc651;color:#12141a}',
      '#mdzTurboPanel .foot{margin-top:10px;padding-top:7px;border-top:1px solid #2b323c;',
      'color:#6f7d8c;font-size:11px;line-height:1.5}'
    ].join('');
    document.head.appendChild(st);

    btn = document.createElement('div');
    btn.id = 'mdzTurboBtn';
    btn.textContent = '⚙ 魔改';
    btn.title = 'F2 开关调参面板';
    document.body.appendChild(btn);

    panel = document.createElement('div');
    panel.id = 'mdzTurboPanel';
    document.body.appendChild(panel);

    btn.addEventListener('click', toggle);
    document.addEventListener('keydown', function (e) {
      if (e.key === 'F2') { e.preventDefault(); toggle(); }
    });
  }

  function toggle() {
    if (!panel) buildUI();
    if (panel.style.display === 'block') {
      panel.style.display = 'none';
    } else {
      render();
      panel.style.display = 'block';
      applyAll();
    }
  }

  function render() {
    if (!panel) return;
    var html = '<h3>⚙ MiniDayZ 魔改面板</h3>';
    html += '<div class="bar">' +
      '<button data-act="all">全部开启</button>' +
      '<button data-act="rec">推荐组合</button>' +
      '<button data-act="off">全部关闭</button>' +
      '<button data-act="reset">重置</button>' +
      '</div>';

    for (var gi = 0; gi < OPTS.length; gi++) {
      var g = OPTS[gi];
      html += '<div class="grp">' + g.group + '</div>';
      for (var ii = 0; ii < g.items.length; ii++) {
        var it = g.items[ii];
        var on = state[it.id] === true ? ' checked' : '';
        html += '<label><input type="checkbox" data-id="' + it.id + '"' + on + '>' +
          '<span class="tx">' + it.label +
          (it.hint ? '<span class="hint">' + it.hint + '</span>' : '') +
          '</span></label>';
      }
    }
    html += '<div class="foot">改动即时生效并自动保存。<br>' +
      '弹匣/耐久每 30ms 兜底一次，全局变量每 400ms 复写一次，防止被游戏重置。<br>' +
      '快捷键 <b>F2</b> 开合面板。</div>';
    panel.innerHTML = html;

    panel.querySelectorAll('input[type=checkbox]').forEach(function (cb) {
      cb.addEventListener('change', function () {
        state[cb.getAttribute('data-id')] = cb.checked;
        saveState();
        applyAll();
        updateStatus();
      });
    });
    panel.querySelectorAll('button[data-act]').forEach(function (b) {
      b.addEventListener('click', function () {
        var act = b.getAttribute('data-act');
        var allIds = [];
        OPTS.forEach(function (g) { g.items.forEach(function (it) { allIds.push(it.id); }); });
        if (act === 'all') {
          allIds.forEach(function (id) { state[id] = true; });
        } else if (act === 'rec') {
          allIds.forEach(function (id) { delete state[id]; });
          RECOMMENDED.forEach(function (id) { state[id] = true; });
        } else if (act === 'off') {
          allIds.forEach(function (id) { state[id] = false; });
        } else if (act === 'reset') {
          state = { __init: 1 };
          RECOMMENDED.forEach(function (id) { state[id] = true; });
          try { localStorage.removeItem(LS_KEY); } catch (e) { }
        }
        saveState();
        render();
        applyAll();
        updateStatus();
      });
    });
    updateStatus();
  }

  function updateStatus() {
    if (!panel) return;
    var g = globals();
    var on = 0, total = 0;
    for (var gi = 0; gi < OPTS.length; gi++) {
      var items = OPTS[gi].items;
      for (var ii = 0; ii < items.length; ii++) {
        total++;
        if (state[items[ii].id] === true) on++;
      }
    }
    var foot = panel.querySelector('.foot');
    if (foot && g) {
      var z = findVar('Zed_dmg');
      foot.innerHTML = '已开启 <b>' + on + '/' + total + '</b> 项' +
        '　运行时变量表：<b>' + g.length + '</b>' +
        (z ? '　僵尸伤害：<b>' + z.data + '</b>' : '') +
        '<br>改动即时生效并自动保存。弹匣/耐久每 30ms 兜底，全局变量每 400ms 复写一次。' +
        '<br>快捷键 <b>F2</b> 开合面板。';
    }
  }

  /* ---------- 启动 ---------- */
  function start() {
    loadState();
    buildUI();
    applyAll();
    setInterval(applyAll, 400);       // 全局变量复写
    setInterval(enforceWeapons, 30);  // 弹匣/耐久兜底
    setInterval(function () {         // 载具兜底（耐久/油量容易被消耗）
      if (state.vehfuel) applyVehicles('fuel', true);
      if (state.vehdur) applyVehicles('dur', true);
    }, 100);
    console.log('[TURBO] 魔改面板已启用（F2 开合）');
  }

  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start);
})();
