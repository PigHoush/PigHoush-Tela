/* ==========================================================================
   PigHoush Tela — 新版 UI 测试层（节点搬家 + 可见性同步）
   --------------------------------------------------------------------------
   只在 <html data-ui="next"> 时工作，旧 UI（不带 ?ui=next）完全不走这里。

   做法：不改一行控件、不改一个 id、不重写任何业务逻辑，只把现成的节点
   换个父容器 —— 输入框、下拉、按钮、事件监听、弹层全部原样带走，
   所以「功能一个都不会少」是由结构本身保证的，不靠人去补。

   搬家清单：
     · #proSide          移出 .p-mid，成为第三栏
     · 03 / 04 卡        从 .p-tail 的各页签尾栈并入左栏对应页签组
     · 02 内容卡         各页签各一张，移进中栏 .nx-dock，可见性跟随原页签组
     · #vidSubSeg       视频子模式条提到左栏最顶
   ========================================================================== */
(function () {
  var root = document.documentElement;
  if (root.getAttribute('data-ui') !== 'next') return;

  var $ = function (id) { return document.getElementById(id); };
  var VIEWS = ['video', 'swap', 'image'];
  var CARD02 = { video: 'vidCol2', swap: 'swpCol2', image: 'imgCol2' };

  /* 把 el 的可见性绑到 src 的 .hidden 上（页签切换改的是 src 的 class） */
  function follow(src, el) {
    if (!src || !el) return;
    var sync = function () {
      el.classList.toggle('hidden', src.classList.contains('hidden'));
    };
    new MutationObserver(sync).observe(src, { attributes: true, attributeFilter: ['class'] });
    sync();
  }

  function init() {
    var layout = $('vidProPane');
    if (!layout) return;
    var left = layout.querySelector('.p-left');
    var mid = layout.querySelector('.p-mid');
    var tail = $('proTail');
    var side = $('proSide');
    if (!left || !mid) return;

    /* 1) 生成历史：搬出中栏，独占第三栏 */
    if (side && side.parentElement !== layout) layout.appendChild(side);

    /* 2) 03 / 04 参数卡：尾栈并进左栏对应页签组（子节点原样搬，事件不丢） */
    VIEWS.forEach(function (k) {
      var grp = $('pane-' + k);
      var t = $('pane-' + k + '-tail');
      if (!grp || !t) return;
      while (t.firstElementChild) grp.appendChild(t.firstElementChild);
    });
    if (tail) tail.style.display = 'none';

    /* 3) 02 内容卡：移进中栏素材坞（舞台下方、执行卡上方） */
    var exec = mid.querySelector('.p-exec');
    var dock = document.createElement('div');
    dock.className = 'nx-dock';
    if (exec) mid.insertBefore(dock, exec); else mid.appendChild(dock);

    VIEWS.forEach(function (k) {
      var card = $(CARD02[k]);
      var grp = $('pane-' + k);
      if (!card || !grp) return;
      var wrap = document.createElement('div');
      wrap.className = 'nx-dockg';
      wrap.appendChild(card);
      dock.appendChild(wrap);
      follow(grp, wrap);
    });

    /* 4) 视频子模式条：提到左栏最顶 */
    var seg = $('vidSubSeg');
    var vgrp = $('pane-video');
    if (seg && vgrp) {
      var bar = document.createElement('div');
      bar.className = 'nx-modes';
      bar.appendChild(seg);
      left.insertBefore(bar, left.firstChild);
      follow(vgrp, bar);
    }

    /* 5) 顶栏挂个「新版测试 / 回旧版」标记，随时能退回原 UI */
    var topR = document.querySelector('.top-r');
    if (topR && !topR.querySelector('.nx-back')) {
      var flag = document.createElement('span');
      flag.className = 'nx-flag';
      flag.textContent = '新版 UI 测试';
      var back = document.createElement('a');
      back.className = 'nx-back';
      back.href = location.pathname;
      back.textContent = '回旧版';
      topR.insertBefore(back, topR.firstChild);
      topR.insertBefore(flag, topR.firstChild);
    }

    /* 6) 每张编号卡右上角加一个折叠箭头：只增按钮，不动原控件；
       折叠状态按卡片 id 记在本地，刷新后还是你上次的样子（默认全展开）。 */
    function addFold(scope) {
      if (!scope) return;
      scope.querySelectorAll('.card > .pipe-hd').forEach(function (hd) {
        if (hd.querySelector('.nx-fold')) return;
        var card = hd.parentElement;
        var key = card.id ? 'pighoush_next_fold_' + card.id : '';
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'nx-fold';
        btn.title = '收起 / 展开这张卡';
        btn.textContent = '▾';
        hd.appendChild(btn);
        btn.addEventListener('click', function (e) {
          e.preventDefault();
          e.stopPropagation();
          var folded = card.classList.toggle('nx-folded');
          btn.textContent = folded ? '▸' : '▾';
          if (key) { try { localStorage.setItem(key, folded ? '1' : '0'); } catch (err) {} }
        });
        if (key) {
          try {
            if (localStorage.getItem(key) === '1') {
              card.classList.add('nx-folded');
              btn.textContent = '▸';
            }
          } catch (err) {}
        }
      });
    }
    addFold(left);
    addFold(dock);

/* 7) 主题直链：?ui=next&theme=light|dark 强制本次主题，方便对照截图，不改本地记忆 */
    try {
      var th = new URLSearchParams(location.search).get('theme');
      if (th === 'light' || th === 'dark') root.setAttribute('data-pighoush', th);
    } catch (e) {}

/* 7) ?p= 直链：站点自己的处理跑在会话快照恢复之前，会被快照覆盖回来。
       这里等恢复完了再压一次，直链/截图才真的落在指定页签上。 */
    var want = null;
    try { want = new URLSearchParams(location.search).get('p'); } catch (e) {}
    if (want && typeof window.setTask === 'function') {
      setTimeout(function () {
        try { if (typeof task === 'undefined' || task !== want) window.setTask(want); } catch (e) {}
      }, 700);
    }

    root.setAttribute('data-ui-ready', '1');

    /* 8) ?test=1：弹层测试条 —— 把二级弹层逐个打开看皮，不改任何弹层逻辑 */
    /* 弹层清单：测试条按钮与 ?popup= 直开共用同一份 */
    var NX_ITEMS = [
      ['模型管理', function () { window.openModal('mdlModalBox'); }],
      ['设置', function () { window.openModal('setModalBox'); }],
      ['素材包', function () { window.openPackLib(); }],
      ['LoRA 栈', function () { window.openLoraStack(); }],
      ['核对明细', function () {
        var p = null;
        try { p = window.preflightPlan; } catch (e) {}
        if (!p) { try { window.appToast('先在页面上生成一次预览，核对明细才有内容'); } catch (e2) {} return; }
        window.openPreflightModal(p);
      }],
      ['任务中心·历史', function () { window.qcOpen('history'); }],
      ['任务中心·队列', function () { window.qcOpen('queue'); }],
      ['任务中心·提示词', function () { window.qcOpen('prompts'); }],
      ['拆分器', function () { window.openSplitter(); }],
      ['日志面板', function () { window.openLogConsole(); }],
      ['素材组', function () { window.openGroups(); }]
    ];
    var NX_KEY = {
      models: 0, settings: 1, pack: 2, lora: 3, preflight: 4,
      'qc-history': 5, 'qc-queue': 6, 'qc-prompts': 7,
      splitter: 8, log: 9, groups: 10
    };

    try {
      var _q = new URLSearchParams(location.search);
      /* 用 &popup= 直开单屏截图时不挂测试条，免得挡住弹层自己的按钮 */
      if (_q.get('test') === '1' && !_q.get('popup')) buildTestbar();
      var _want = _q.get('popup');
      if (_want && NX_KEY[_want] !== undefined) {
        setTimeout(function () {
          try { NX_ITEMS[NX_KEY[_want]][1](); } catch (err) { console.warn('[nx-test] popup ' + _want, err); }
        }, 400);
      }
    } catch (e) {}

    function buildTestbar() {
      if (document.querySelector('.nx-testbar')) return;
      var bar = document.createElement('div');
      bar.className = 'nx-testbar';

      var title = document.createElement('span');
      title.className = 't';
      title.textContent = '弹层测试';
      bar.appendChild(title);

      var ITEMS = NX_ITEMS;
      ITEMS.forEach(function (it) {
        var b = document.createElement('button');
        b.type = 'button';
        b.textContent = it[0];
        b.addEventListener('click', function (e) {
          e.preventDefault();
          e.stopPropagation();
          try { it[1](); } catch (err) { console.warn('[nx-test] ' + it[0], err); }
        });
        bar.appendChild(b);
      });

      var sp = document.createElement('span');
      sp.className = 'sp';
      bar.appendChild(sp);

      var close = document.createElement('button');
      close.type = 'button';
      close.textContent = '全部关掉';
      close.addEventListener('click', function (e) {
        e.preventDefault();
        document.querySelectorAll('.mask').forEach(function (m) {
          m.classList.remove('open');
          m.classList.add('hidden');
        });
        try { window.qcClose(); } catch (err) {}
        try { document.getElementById('tskBannerBox').classList.add('hidden'); } catch (err) {}
      });
      bar.appendChild(close);

      document.body.appendChild(bar);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();