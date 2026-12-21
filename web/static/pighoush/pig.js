/* ==========================================================================
   PigHoush 外壳脚本（顶栏 logo / 主题）
   职责：品牌替换 + 顶栏监控条（/api/stats）+ 深浅主题切换
   约束：不改页面任何业务 id / 事件；监控接口失败时保持 "—" 且不报错。
   ========================================================================== */
(function () {
  'use strict';

  var THEME_KEY = 'pighoush_tela_theme';
  var root = document.documentElement;

  function themeIcon() {
    return root.getAttribute('data-pighoush') === 'light'
      ? '/ui/static/pighoush/icon.png'
      : '/ui/static/pighoush/icon-white.png';
  }

  // 两套图标：浅色皮肤用深色图标，深色皮肤用白色图标。只认这一个入口，
  // 切主题时跟着换，否则浅色下白色图标等于隐形。
  function syncLogoIcon() {
    var logo = document.querySelector('header.topbar .logo');
    if (!logo) return;
    var img = logo.querySelector('img');
    if (!img) {
      logo.innerHTML = '<img alt="PigHoush">';
      img = logo.querySelector('img');
      if (!img) return;
    }
    var want = themeIcon();
    if (img.getAttribute('src') !== want) img.setAttribute('src', want);
  }

  function applyTheme(t) {
    root.setAttribute('data-pighoush', t === 'light' ? 'light' : 'dark');
    try { localStorage.setItem(THEME_KEY, t); } catch (e) {}
    var btn = document.getElementById('pighThemeBtn');
    if (btn) btn.textContent = t === 'light' ? '深色' : '浅色';
    syncLogoIcon();
  }

  function fmtMB(mb) {
    var n = Number(mb) || 0;
    return n >= 1024 ? (n / 1024).toFixed(1) + 'G' : Math.round(n) + 'M';
  }

  function setBar(id, pct) {
    var el = document.getElementById(id);
    if (!el) return;
    var v = Math.max(0, Math.min(100, Number(pct) || 0));
    el.style.width = v + '%';
  }

  function setVal(id, txt) {
    var el = document.getElementById(id);
    if (el) el.textContent = txt;
  }

  function buildMonitor() {
    if (document.getElementById('pighMon')) return;
    var header = document.querySelector('header.topbar');
    if (!header) return;
    var bar = document.createElement('div');
    bar.className = 'pigh-mon';
    bar.id = 'pighMon';
    var defs = [
      ['cpu', 'CPU', '#34d399'],
      ['gpu', 'GPU', '#22d3ee'],
      ['vram', '显存', '#4E9BE8'],
      ['mem', '内存', '#fbbf24'],
      ['swap', '页面文件', '#94a3b8']
    ];
    defs.forEach(function (d) {
      var key = d[0], label = d[1], color = d[2];
      var cap = key.charAt(0).toUpperCase() + key.slice(1);
      var item = document.createElement('div');
      item.className = 'pigh-mon-item';
      item.setAttribute('data-mon', key);
      item.innerHTML =
        '<span class="pigh-mon-fill" id="mon' + cap + 'Bar" style="background:' + color + '"></span>' +
        '<span class="pigh-mon-body"><b>' + label + '</b>' +
        '<span class="pigh-mon-val" id="mon' + cap + '">—</span></span>';
      bar.appendChild(item);
    });
    header.insertAdjacentElement('afterend', bar);
  }

  function renderStats(s) {
    /* 最近一次 /api/stats 留档：页面里别的模块（模型弹窗的防爆评估等）
       要实时数字就读 window.__pighStats，不用自己再起一条轮询。 */
    window.__pighStats = (s && typeof s === 'object') ? s : null;
    if (!s || typeof s !== 'object') {
      ['monCpu', 'monGpu', 'monVram', 'monMem', 'monSwap'].forEach(function (id) { setVal(id, '—'); });
      return;
    }
    setVal('monCpu', Math.round(s.cpu) + '%');
    setBar('monCpuBar', s.cpu);

    var gpuTxt = Math.round(s.gpu_util) + '%';
    if (s.gpu_temp) gpuTxt += ' ' + Math.round(s.gpu_temp) + '℃';
    setVal('monGpu', gpuTxt);
    setBar('monGpuBar', s.gpu_util);
    var gpuItem = document.querySelector('.pigh-mon-item[data-mon="gpu"]');
    if (gpuItem) {
      gpuItem.title = (s.gpu_name || 'GPU') +
        (s.gpu_temp ? ' · ' + Math.round(s.gpu_temp) + '℃' : '') +
        (s.gpu_power ? ' · ' + Math.round(s.gpu_power) + 'W' : '');
    }

    if (s.vram_total) {
      setVal('monVram', fmtMB(s.vram_used) + ' / ' + fmtMB(s.vram_total));
      setBar('monVramBar', (s.vram_used / s.vram_total) * 100);
    } else { setVal('monVram', '—'); }

    if (s.mem_total) {
      setVal('monMem', fmtMB(s.mem_used) + ' / ' + fmtMB(s.mem_total));
      setBar('monMemBar', (s.mem_used / s.mem_total) * 100);
    } else { setVal('monMem', '—'); }

    if (s.swap_total) {
      setVal('monSwap', fmtMB(s.swap_used) + ' / ' + fmtMB(s.swap_total));
      setBar('monSwapBar', (s.swap_used / s.swap_total) * 100);
    } else { setVal('monSwap', '—'); }

    /* 喊一声「数字到了」：订阅方自己判断要不要重画（没人订阅就算了） */
    try { if (typeof window.__pighStatsHook === 'function') window.__pighStatsHook(s); } catch (e) {}
  }

  var timer = null;
  function poll() {
    fetch('/api/stats', { cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(renderStats)
      .catch(function () {
        ['monCpu', 'monGpu', 'monVram', 'monMem', 'monSwap'].forEach(function (id) { setVal(id, '—'); });
      });
  }

  function decorate() {
    if (!window.__pighTitle) {
      window.__pighTitle = 1;
      if (/^PigHoush Tela/.test(document.title)) {
        document.title = document.title.replace(/^PigHoush Tela\s*Studio/, 'PigHoush Tela');
      }
    }
    syncLogoIcon();
    var brand = document.querySelector('header.topbar .brand');
    if (brand && !brand.getAttribute('data-pigh')) {
      brand.setAttribute('data-pigh', '1');
      if (brand.textContent.indexOf('PigHoush') === -1) {
        brand.insertAdjacentHTML('afterbegin', '<span class="pigh-brand-main">PigHoush</span>');
      } else if (!brand.querySelector('.pigh-brand-main')) {
        brand.innerHTML = brand.innerHTML.replace('PigHoush', '<span class="pigh-brand-main">PigHoush</span>');
      }
    }
    var topR = document.querySelector('header.topbar .top-r');
    if (topR && !document.getElementById('pighThemeBtn')) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.id = 'pighThemeBtn';
      btn.className = 'btn pigh-theme-btn';
      btn.textContent = root.getAttribute('data-pighoush') === 'light' ? '深色' : '浅色';
      btn.title = '切换 PigHoush 深浅主题';
      btn.addEventListener('click', function () {
        applyTheme(root.getAttribute('data-pighoush') === 'light' ? 'dark' : 'light');
      });
      var langBtn = document.getElementById('langToggleBtn');
      if (langBtn && langBtn.parentElement === topR && langBtn.nextSibling) {
        topR.insertBefore(btn, langBtn.nextSibling);
      } else {
        topR.insertBefore(btn, topR.firstChild);
      }
    }
  }


  function boot() {
    try {
      var saved = localStorage.getItem(THEME_KEY);
      if (saved) root.setAttribute('data-pighoush', saved);
    } catch (e) {}
    decorate();
    try {
      new MutationObserver(syncLogoIcon).observe(root, { attributes: true, attributeFilter: ['data-pighoush'] });
    } catch (e) {}
    buildMonitor();
    poll();
    if (timer) clearInterval(timer);
    timer = setInterval(poll, 1500);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
