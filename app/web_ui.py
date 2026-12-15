"""面板页面：单文件 HTML（内联 CSS/JS），离线可用，无构建步骤。"""

ADMIN_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>极影视进度桥</title>
<link rel="icon" href="/favicon.ico?v=__ICON_V__">
<script>
(function () {
  var theme = 'dark';
  try {
    var saved = localStorage.getItem('bridge-theme');
    if (saved === 'light' || saved === 'dark') theme = saved;
    else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) theme = 'light';
  } catch (err) {}
  document.documentElement.setAttribute('data-theme', theme);
})();
</script>
<style>
:root{
  color-scheme:dark;
  --bg:#0B0E14; --surface:#121722; --surface-2:#171E2C; --surface-3:#1C2433;
  --line:#243044; --line-soft:#19212F;
  --fg:#E9EDF5; --dim:#B3BDCC; --faint:#8794A8;
  --accent:#5B7CFA; --accent-strong:#4B68F0; --accent-ink:#B4C2FF; --accent-soft:rgba(91,124,250,.14);
  --ok:#3ED598; --ok-ink:#7CE9BD; --warn:#F2B341; --warn-ink:#F7D07F; --err:#F0616D; --err-ink:#FFA0A7;
  --ok-soft:rgba(62,213,152,.10); --warn-soft:rgba(242,179,65,.10); --err-soft:rgba(240,97,109,.10);
  --input-bg:#0D1119; --track:#273246; --topbar-bg:rgba(11,14,20,.9);
  --mono:ui-monospace,SFMono-Regular,"SF Mono",Consolas,monospace;
  --shadow:0 16px 38px rgba(0,0,0,.5); --radius:14px;
}
:root[data-theme="light"]{
  color-scheme:light;
  --bg:#F3F5FA; --surface:#FFFFFF; --surface-2:#F7F9FD; --surface-3:#EEF2F9;
  --line:#D4DCE9; --line-soft:#E6ECF5;
  --fg:#121827; --dim:#3E4A5F; --faint:#5A677E;
  --accent:#3F5BD9; --accent-strong:#3A55D0; --accent-ink:#2C44B4; --accent-soft:rgba(63,91,217,.10);
  --ok:#0B7A52; --ok-ink:#0A6B48; --warn:#8F5D00; --warn-ink:#7A4F00; --err:#BE2F3E; --err-ink:#A72635;
  --ok-soft:rgba(11,122,82,.10); --warn-soft:rgba(143,93,0,.10); --err-soft:rgba(190,47,62,.10);
  --input-bg:#FFFFFF; --track:#DCE3EE; --topbar-bg:rgba(255,255,255,.92);
  --shadow:0 16px 38px rgba(23,35,58,.14);
}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{background:var(--bg);color:var(--fg);font:14px/1.62 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased;overflow-x:hidden}
a{color:var(--accent-ink);text-decoration:none}
button{font:inherit;color:inherit;cursor:pointer}
button:disabled{opacity:.5;cursor:not-allowed}
input,select,textarea{font:inherit;color:inherit}
img{max-width:100%}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:6px}
.hide{display:none !important}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}

/* 顶栏 */
.topbar{display:flex;align-items:center;gap:10px;padding:12px 26px;min-height:60px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--topbar-bg);backdrop-filter:blur(10px);z-index:40}
.brand{display:flex;align-items:center;gap:10px;min-width:0}
.brand img{width:30px;height:30px;border-radius:8px;display:block;flex:0 0 30px}
.brand-text{display:flex;align-items:baseline;gap:8px;min-width:0;flex-wrap:wrap}
.brand b{font-weight:650;font-size:15px;white-space:nowrap}
.brand .ver{color:var(--faint);font-size:12px;font-family:var(--mono);white-space:nowrap}
.spacer{flex:1}
.pill{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;font-size:12.5px;color:var(--dim);background:var(--surface);white-space:nowrap}
.pill .dot{width:7px;height:7px;border-radius:50%;background:var(--faint);flex:0 0 7px}
.pill.ok{color:var(--ok-ink);border-color:var(--ok)}
.pill.ok .dot{background:var(--ok);box-shadow:0 0 0 4px var(--ok-soft)}
.pill.warn{color:var(--warn-ink);border-color:var(--warn)}
.pill.warn .dot{background:var(--warn);box-shadow:0 0 0 4px var(--warn-soft)}
.pill.err{color:var(--err-ink);border-color:var(--err)}
.pill.err .dot{background:var(--err);box-shadow:0 0 0 4px var(--err-soft)}
.icon-btn{width:36px;height:36px;display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--line);border-radius:9px;background:transparent;color:var(--dim);font-size:16px;line-height:1;flex:0 0 auto}
.icon-btn:hover{color:var(--fg);border-color:var(--faint)}

/* 按钮 */
.primary{background:var(--accent-strong);border:1px solid transparent;color:#fff;border-radius:9px;padding:9px 16px;font-weight:600;transition:filter .15s}
.primary:hover:not(:disabled){filter:brightness(1.08)}
.ghost{background:transparent;border:1px solid var(--line);border-radius:9px;padding:8px 13px;color:var(--dim);transition:border-color .15s,color .15s,background .15s}
.ghost:hover:not(:disabled){color:var(--fg);border-color:var(--faint);background:var(--surface-2)}
.danger{background:transparent;border:1px solid var(--err);color:var(--err-ink);border-radius:9px;padding:8px 13px}
.danger:hover:not(:disabled){background:var(--err-soft)}
.sm{padding:5px 10px;font-size:12.5px;border-radius:7px}
.danger-text{color:var(--err-ink)}
.block{width:100%}

/* 布局与侧栏 */
.shell{display:flex;align-items:flex-start;min-height:calc(100vh - 60px)}
.side{width:212px;flex:0 0 212px;position:sticky;top:60px;height:calc(100vh - 60px);border-right:1px solid var(--line);padding:20px 14px;display:flex;flex-direction:column;gap:4px;overflow-y:auto;background:var(--bg)}
.side a.nav-link{display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:9px;color:var(--dim);position:relative;font-size:13.5px;text-decoration:none;white-space:nowrap}
.side a.nav-link:hover{background:var(--surface);color:var(--fg)}
.side a.nav-link[aria-current="page"]{background:var(--accent-soft);color:var(--accent-ink);font-weight:600}
.side a.nav-link[aria-current="page"]::before{content:"";position:absolute;left:0;top:9px;bottom:9px;width:2px;border-radius:2px;background:var(--accent)}
.side .svg{width:17px;height:17px;flex:0 0 17px}
.side-foot{margin-top:auto;padding:12px 10px 4px;color:var(--faint);font-size:12px;line-height:1.55;word-break:break-all;border-top:1px solid var(--line-soft)}
main{flex:1;min-width:0;padding:28px 34px 150px}
.wrap{max-width:960px;margin:0 auto}
/* 主区域 */
.hero{padding-bottom:18px;border-bottom:1px solid var(--line)}
.hero h1{margin:0;font-size:26px;line-height:1.3;font-weight:650;letter-spacing:-.01em;display:flex;align-items:center;gap:11px}
.hero h1.page-title{font-size:23px;display:block}
.hero h1 .dot{width:10px;height:10px;border-radius:50%;background:var(--ok);flex:0 0 10px;animation:pulse 2.4s ease-in-out infinite}
.hero h1.warn .dot{background:var(--warn);animation:none}
.hero h1.err .dot{background:var(--err);animation:none}
@keyframes pulse{0%,100%{box-shadow:0 0 0 0 rgba(62,213,152,.28)}50%{box-shadow:0 0 0 7px rgba(62,213,152,0)}}
.hero p{margin:8px 0 0;color:var(--dim);font-size:13.5px;word-break:break-word}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);padding:20px 0 4px}
.metric{padding:2px 20px;border-left:1px solid var(--line);min-width:0}
.metric:first-child{padding-left:0;border-left:0}
.metric .n{font-family:var(--mono);font-size:24px;line-height:1.2;font-variant-numeric:tabular-nums;color:var(--fg)}
.metric .n.ok{color:var(--ok-ink)}
.metric .n.err{color:var(--err-ink)}
.metric .l{color:var(--faint);font-size:12.5px;margin-top:3px}
section.block{margin-top:28px}
section.block > h2{font-size:12.5px;font-weight:600;color:var(--dim);letter-spacing:.04em;margin:0 0 12px;display:flex;align-items:center;gap:10px}
section.block > h2::after{content:"";flex:1;height:1px;background:var(--line-soft)}
.hint-line{color:var(--faint);font-size:12.5px;margin:10px 0 0;line-height:1.6}

/* 卡片、播放与进度条 */
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:16px}
.card.empty{border-style:dashed}
.live-card{margin-bottom:10px;display:flex;flex-direction:column;gap:8px}
.live-head{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.live-pos{font-family:var(--mono);font-size:17px;color:var(--ok-ink);white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}
.live-time{color:var(--faint);font-size:12px;white-space:nowrap}
.live-meta{min-width:0}
.bar{height:5px;border-radius:999px;background:var(--track);overflow:hidden;margin-top:7px;min-width:90px;position:relative}
.bar-fill{height:100%;width:0;border-radius:999px;background:var(--accent);transition:width .3s}
.bar-fill.unknown{width:18%;opacity:.55}
.bar-fill.moving{width:35%;animation:bar-slide 1.8s ease-in-out infinite}
@keyframes bar-slide{0%{transform:translateX(-110%)}100%{transform:translateX(310%)}}
.bar-live{height:5px}

/* 表格与文本 */
.table-wrap{border:1px solid var(--line);border-radius:var(--radius);overflow-x:auto;background:var(--surface)}
table{width:100%;border-collapse:collapse;font-size:13px}
thead th{text-align:left;font-weight:550;color:var(--faint);padding:10px 14px;background:var(--surface-2);border-bottom:1px solid var(--line);white-space:nowrap}
tbody td{padding:11px 14px;border-bottom:1px solid var(--line-soft);vertical-align:top}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:var(--surface-2)}
.mono{font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:12.5px;color:var(--dim);white-space:nowrap}
.name{color:var(--fg);font-weight:550;word-break:break-word}
.sub{color:var(--faint);font-size:12px;margin-top:2px;word-break:break-word}
.tag{display:inline-flex;align-items:center;padding:2px 9px;border-radius:999px;font-size:11.5px;border:1px solid var(--line);color:var(--dim);white-space:nowrap;line-height:1.5}
.tag.ok{color:var(--ok-ink);border-color:var(--ok);background:var(--ok-soft)}
.tag.warn{color:var(--warn-ink);border-color:var(--warn);background:var(--warn-soft)}
.tag.err{color:var(--err-ink);border-color:var(--err);background:var(--err-soft)}
.empty{padding:26px 14px;text-align:center;color:var(--faint);font-size:13px}
.cell-actions{white-space:nowrap}
.row-actions{display:flex;gap:6px;flex-wrap:wrap}
.records-table{min-width:760px}

/* 事件时间线 */
.events{display:flex;flex-direction:column}
.event{display:flex;gap:12px;padding:10px 2px;border-bottom:1px solid var(--line-soft);font-size:13px}
.event:last-child{border-bottom:0}
.event .when{color:var(--faint);font-family:var(--mono);font-size:12px;white-space:nowrap;flex:0 0 auto;padding-top:1px}
.event .body{min-width:0}
.event .what{color:var(--fg);word-break:break-word}
.event .meta{color:var(--faint);font-size:12px;margin-top:2px;word-break:break-word}

/* 提示条 */
.notice{display:flex;gap:10px;align-items:flex-start;padding:11px 14px;border-radius:11px;border:1px solid var(--line);font-size:13px;margin-top:18px;line-height:1.55}
.notice.warn{color:var(--warn-ink);border-color:var(--warn);background:var(--warn-soft)}
.notice.err{color:var(--err-ink);border-color:var(--err);background:var(--err-soft)}
.notice .notice-title{font-weight:600;margin-right:4px;white-space:nowrap}
/* 表单与设置 */
.group{border:1px solid var(--line);border-radius:var(--radius);background:var(--surface);padding:4px 18px;margin-top:18px}
.group h3{font-size:12.5px;font-weight:600;color:var(--dim);letter-spacing:.04em;margin:14px 0 2px}
.field{display:flex;gap:20px;align-items:flex-start;padding:14px 0;border-bottom:1px solid var(--line-soft)}
.field:last-child{border-bottom:0}
.field-meta{flex:1;min-width:0;padding-top:2px}
.field-meta .name{font-size:13.5px;font-weight:550;display:block}
.field-meta .hint{color:var(--faint);font-size:12.5px;line-height:1.55;margin-top:3px}
.field-control{flex:0 0 auto;display:flex;flex-direction:column;align-items:flex-end;gap:6px;max-width:100%}
.inline-control{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
input[type=text],input[type=url],input[type=number],input[type=password],input[type=search],select{background:var(--input-bg);border:1px solid var(--line);border-radius:9px;padding:9px 11px;color:var(--fg);min-height:38px;transition:border-color .15s,box-shadow .15s}
input::placeholder{color:var(--faint);opacity:1}
input:focus,select:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}
input.invalid,select.invalid{border-color:var(--err);box-shadow:0 0 0 1px var(--err)}
.field input[type=number],.field input[type=password],.field select{width:180px}
.field input[type=number]{text-align:right;font-family:var(--mono)}
.field input.wide{width:340px;max-width:100%}
.field input[type=password]{width:180px}
.field-error{color:var(--err-ink);font-size:12.5px;text-align:right;line-height:1.5;max-width:360px;word-break:break-word}
.field-error:empty{display:none}
.result{font-size:12.5px;text-align:right;line-height:1.5;max-width:360px;word-break:break-word}
.result.ok{color:var(--ok-ink)}
.result.err{color:var(--err-ink)}
.result:empty{display:none}
.switch{position:relative;display:inline-block;width:44px;height:26px;flex:0 0 44px}
.switch input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
.switch .track{position:absolute;inset:0;border-radius:999px;background:var(--track);border:1px solid var(--line);transition:background .18s,border-color .18s}
.switch .knob{position:absolute;top:4px;left:4px;width:18px;height:18px;border-radius:50%;background:var(--faint);transition:transform .18s,background .18s}
.switch input:checked + .track{background:var(--accent-soft);border-color:var(--accent)}
.switch input:checked + .track + .knob{transform:translateX(18px);background:var(--accent)}
.switch input:focus-visible + .track{outline:2px solid var(--accent);outline-offset:2px}

/* 保存栏、toast */
.savedbar{position:fixed;left:0;right:0;bottom:0;display:flex;justify-content:center;pointer-events:none;z-index:30;padding:0 16px 18px}
.savedbar .inner{pointer-events:auto;display:flex;align-items:center;gap:10px;background:var(--surface-2);border:1px solid var(--line);border-radius:12px;padding:10px 12px 10px 16px;box-shadow:var(--shadow);max-width:calc(100vw - 32px);flex-wrap:wrap}
.savedbar .txt{color:var(--dim);font-size:13px}
#toast{position:fixed;left:50%;top:72px;transform:translate(-50%,-10px);opacity:0;pointer-events:none;background:var(--surface-2);border:1px solid var(--line);color:var(--fg);border-radius:10px;padding:10px 16px;font-size:13px;transition:opacity .2s,transform .2s;z-index:60;box-shadow:var(--shadow);max-width:min(90vw,520px);text-align:center}
#toast.show{opacity:1;transform:translate(-50%,0)}
#toast.err{border-color:var(--err);color:var(--err-ink)}

/* 登录 / 阻断页 */
.center-view{max-width:420px;margin:56px auto;padding:0 20px}
.auth-card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:28px;box-shadow:var(--shadow)}
.auth-card img{width:46px;height:46px;border-radius:12px;display:block;margin-bottom:16px}
.auth-card h1{font-size:20px;margin:0 0 8px;line-height:1.35;font-weight:650}
.auth-card p{color:var(--dim);font-size:13.5px;margin:0 0 18px;line-height:1.6}
.auth-card input{width:100%;margin-bottom:12px}
.msg{color:var(--err-ink) !important;font-size:12.5px;min-height:18px;margin:10px 0 0 !important}
.auth-card .sub{color:var(--faint) !important;font-size:12.5px;margin-bottom:14px !important;word-break:break-word}

/* 工具 / 记录 / 日志 */
.tool-row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.tool-row input[type=search]{flex:1;min-width:220px}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:14px}
.toolbar input[type=search]{flex:1;min-width:220px}
.check{display:inline-flex;align-items:center;gap:7px;color:var(--dim);font-size:13px;cursor:pointer}
.check input{accent-color:var(--accent);width:16px;height:16px}
.action-row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.pager{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px;color:var(--dim);font-size:12.5px}
.pager-controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.inline-label{display:inline-flex;align-items:center;gap:6px;color:var(--dim);font-size:12.5px}
.inline-label select{padding:5px 8px;min-height:30px;border-radius:7px}
pre.out{margin:14px 0 0;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:var(--surface);color:var(--fg);font-family:var(--mono);font-size:12.5px;line-height:1.65;white-space:pre-wrap;word-break:break-word;max-height:420px;overflow:auto}
pre.log-out{max-height:560px;min-height:180px}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation:none !important;transition:none !important}
  .bar-fill.moving{width:45%;transform:none}
}
@media (max-width:900px){
  .shell{display:block}
  .side{width:auto;height:auto;position:static;border-right:0;border-bottom:1px solid var(--line);padding:6px 12px;flex-direction:row;align-items:center;overflow-x:auto;gap:2px;background:var(--bg)}
  .side a.nav-link{padding:8px 12px;flex:0 0 auto}
  .side a.nav-link[aria-current="page"]::before{display:none}
  .side-foot{display:none}
  main{padding:22px 18px 150px}
  .wrap{max-width:100%}
  .metrics{grid-template-columns:repeat(2,1fr);row-gap:16px}
  .metric{padding:0 14px}
  .metric:nth-child(odd){border-left:0;padding-left:0}
  .field{flex-wrap:wrap;gap:10px}
  .field-control{align-items:flex-start;width:100%}
  .inline-control{justify-content:flex-start;width:100%}
  .field input.wide{width:100%}
  .field input[type=text],.field input[type=url],.field input[type=number],.field input[type=password],.field select{width:100%}
  .field-error,.result{text-align:left;max-width:100%}
  .inline-control input[type=password]{flex:1;min-width:140px}
}
@media (max-width:640px){
  .topbar{flex-wrap:wrap;padding:10px 14px;row-gap:8px}
  .brand b{font-size:14.5px}
  .hero h1{font-size:22px}
  .hero h1.page-title{font-size:21px}
  .metrics{grid-template-columns:repeat(2,1fr)}
  .center-view{margin:28px auto}
  .group{padding:4px 14px}
  .pager{align-items:flex-start}
  .tool-row input[type=search],.toolbar input[type=search]{min-width:0;flex-basis:100%}
  .savedbar{padding:0 10px 12px}
  .savedbar .inner{width:100%;justify-content:flex-end}
  .savedbar .txt{margin-right:auto}
}

</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <img src="/icon.png?v=__ICON_V__" alt="" width="30" height="30">
    <div class="brand-text"><b>极影视进度桥</b><span class="ver" id="brandVersion"></span></div>
  </div>
  <div class="spacer"></div>
  <span class="pill hide" id="statusPill"><span class="dot" aria-hidden="true"></span><span id="pillText">连接中</span></span>
  <button class="icon-btn" id="themeBtn" type="button" title="切换主题" aria-label="切换主题">☀</button>
  <button class="ghost hide" id="logoutBtn" type="button">退出登录</button>
</header>

<section class="center-view hide" id="authView" aria-labelledby="authTitle">
  <div class="auth-card card">
    <img src="/icon.png?v=__ICON_V__" alt="" width="46" height="46">
    <h1 id="authTitle">登录</h1>
    <p id="authHint">输入管理密码，进入控制台。</p>
    <form id="authForm" novalidate>
      <label class="sr-only" for="pwd">管理密码</label>
      <input type="password" id="pwd" placeholder="管理密码" autocomplete="current-password" required>
      <button class="primary block" id="authBtn" type="submit">进入</button>
    </form>
    <p class="msg" id="authMsg" role="alert" aria-live="assertive"></p>
  </div>
</section>

<section class="center-view hide" id="blockedView" aria-labelledby="blockedTitle">
  <div class="auth-card card">
    <img src="/icon.png?v=__ICON_V__" alt="" width="46" height="46">
    <h1 id="blockedTitle">当前 IP 不在面板白名单内</h1>
    <p>该地址无权访问控制台。请在服务器配置的 IP 白名单中加入当前 IP（支持 IP 或 CIDR），或换用允许的地址访问。</p>
    <p class="sub" id="blockedHint"></p>
    <button class="ghost block" id="blockedRetry" type="button">重新检查</button>
  </div>
</section>

<div class="shell hide" id="appView">
  <nav class="side" aria-label="主导航">
    <a class="nav-link" href="#overview" data-view="overview" aria-current="page">
      <svg class="svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 13h5l2 4 3-9 2 5h4"/></svg>概览</a>
    <a class="nav-link" href="#records" data-view="records">
      <svg class="svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/></svg>记录</a>
    <a class="nav-link" href="#tools" data-view="tools">
      <svg class="svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="11" cy="11" r="6.2"/><path d="M15.5 15.5 20 20"/></svg>工具</a>
    <a class="nav-link" href="#settings" data-view="settings">
      <svg class="svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/></svg>设置</a>
    <a class="nav-link" href="#logs" data-view="logs">
      <svg class="svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 17l6-5-6-5M12 19h8"/></svg>日志</a>
    <div class="side-foot">
      <div id="sideUpstream">上游 —</div>
      <div id="sideMode">模式 — · 端口 —</div>
    </div>
  </nav>

  <main>
    <div class="wrap">
      <section id="view-overview" class="view">
        <div class="hero">
          <h1 id="stateTitle"><span class="dot" aria-hidden="true"></span><span id="stateText">正在读取状态</span></h1>
          <p id="stateSub">等待第一次状态同步</p>
        </div>
        <div class="notice err hide" id="schemaWarn" role="alert">
          <span class="notice-title">数据库结构不完整</span><span id="schemaWarnText"></span>
        </div>
        <div class="metrics">
          <div class="metric"><div class="n" id="mRecords">–</div><div class="l">本地记录</div></div>
          <div class="metric"><div class="n" id="mReports">–</div><div class="l">累计上报</div></div>
          <div class="metric"><div class="n ok" id="mWritten">–</div><div class="l">写库成功</div></div>
          <div class="metric"><div class="n" id="mFailed">–</div><div class="l">写库失败</div></div>
        </div>
        <section class="block">
          <h2>正在播放</h2>
          <div id="liveList"><div class="card empty">正在加载…</div></div>
        </section>
        <section class="block">
          <h2>最近同步</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>时间</th><th>片名 / 文件</th><th>位置</th><th>状态</th></tr></thead>
              <tbody id="recentBody"><tr><td colspan="4" class="empty">正在加载…</td></tr></tbody>
            </table>
          </div>
        </section>
        <section class="block">
          <h2>同步事件</h2>
          <div class="events" id="eventList"><div class="empty">正在加载…</div></div>
        </section>
      </section>
      <section id="view-records" class="view hide">
        <div class="hero">
          <h1 class="page-title">记录</h1>
          <p>本地进度库里的记录，可按片名、文件名或条目 ID 搜索；操作成功后会刷新列表。</p>
        </div>
        <section class="block">
          <form class="toolbar" id="recordSearchForm" role="search">
            <label class="sr-only" for="recordQuery">搜索记录</label>
            <input type="search" id="recordQuery" placeholder="片名、文件名或条目 ID" autocomplete="off">
            <button class="primary" type="submit">搜索</button>
            <button class="ghost" id="recordClear" type="button">清空</button>
          </form>
          <div class="pager" id="recordPager">
            <span id="recordSummary">共 0 条</span>
            <div class="pager-controls">
              <label class="inline-label">每页
                <select id="recordLimit"><option value="20">20</option><option value="50">50</option></select>
              </label>
              <button class="ghost sm" id="recordPrev" type="button">上一页</button>
              <span class="mono" id="recordPageInfo">1 / 1</span>
              <button class="ghost sm" id="recordNext" type="button">下一页</button>
            </div>
          </div>
          <div class="table-wrap">
            <table class="records-table">
              <thead><tr><th>片名 / 文件</th><th>位置</th><th>状态</th><th>更新时间</th><th>操作</th></tr></thead>
              <tbody id="recordBody"><tr><td colspan="5" class="empty">正在加载…</td></tr></tbody>
            </table>
          </div>
        </section>
      </section>

      <section id="view-tools" class="view hide">
        <div class="hero">
          <h1 class="page-title">工具</h1>
          <p>按片名、文件名或 collection_id 查询条目与片头片尾，也可以恢复默认设置或清理维护数据。</p>
        </div>
        <section class="block">
          <h2>查询条目 / 片头片尾</h2>
          <form class="tool-row" id="toolForm" role="search">
            <label class="sr-only" for="toolQuery">查询关键字</label>
            <input type="search" id="toolQuery" placeholder="片名、文件名，或 collection_id" autocomplete="off">
            <button class="primary" id="toolBtn" type="submit">查询</button>
          </form>
          <pre class="out" id="toolOut" aria-live="polite">还没有查询。</pre>
        </section>
        <section class="block">
          <h2>维护</h2>
          <div class="action-row">
            <button class="ghost" id="pruneBtn" type="button">清理过期数据</button>
            <button class="danger" id="resetBtn" type="button">恢复默认设置</button>
          </div>
          <p class="hint-line">「恢复默认设置」会清除面板里保存的设置，回到环境变量默认值，本地进度与日志不受影响。</p>
        </section>
      </section>
      <section id="view-settings" class="view hide">
        <div class="hero">
          <h1 class="page-title">设置</h1>
          <p>改动保存后即时生效，不需要重启容器。上游地址变更后会立刻重建连接。</p>
        </div>

        <div class="group">
          <h3>上游与访问</h3>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="upstream_url">极影视地址</label>
              <div class="hint">例如 http://192.168.2.8:8021；换设备部署时改这里</div>
            </div>
            <div class="field-control">
              <div class="inline-control">
                <input type="url" id="upstream_url" class="wide" placeholder="http://host:port" autocomplete="off" spellcheck="false">
                <button class="ghost" id="testBtn" type="button">测试连接</button>
              </div>
              <div class="field-error" id="err-upstream_url" role="alert"></div>
              <div class="result" id="testResult" role="status" aria-live="polite"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="allowed_ips">面板 IP 白名单</label>
              <div class="hint">逗号分隔，支持 IP 或 CIDR；留空表示不限制。只影响控制台，不影响播放代理。新白名单若不含当前访问 IP，后端会拒绝保存。</div>
            </div>
            <div class="field-control">
              <input type="text" id="allowed_ips" class="wide" placeholder="192.168.2.0/24, 10.0.0.5" autocomplete="off" spellcheck="false">
              <div class="field-error" id="err-allowed_ips" role="alert"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="webhook_url">Webhook 通知地址</label>
              <div class="hint">可选。留空不发送通知；填写以 http:// 或 https:// 开头的地址</div>
            </div>
            <div class="field-control">
              <input type="url" id="webhook_url" class="wide" placeholder="https://example.com/webhook" autocomplete="off" spellcheck="false">
              <div class="field-error" id="err-webhook_url" role="alert"></div>
            </div>
          </div>
        </div>

        <div class="group">
          <h3>同步行为</h3>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="native_enabled">原生进度写入</label>
              <div class="hint">关闭后只记录到本地库，不再写极影视数据库</div>
            </div>
            <div class="field-control">
              <label class="switch"><input type="checkbox" id="native_enabled"><span class="track"></span><span class="knob"></span></label>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="played_threshold">已看阈值</label>
              <div class="hint">进度比例达到该值就标记为已看，0–1 之间的数字，0.9 表示 90%</div>
            </div>
            <div class="field-control">
              <input type="number" id="played_threshold" step="0.01" min="0" max="1" inputmode="decimal">
              <div class="field-error" id="err-played_threshold" role="alert"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="sync_grace_seconds">删除同步宽限期</label>
              <div class="hint">极影视没有记录且本地超过这个秒数，就认为那边删了，本地跟着清</div>
            </div>
            <div class="field-control">
              <input type="number" id="sync_grace_seconds" step="1" min="0" inputmode="numeric">
              <div class="field-error" id="err-sync_grace_seconds" role="alert"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="collection_cover">合集封面兜底</label>
              <div class="hint">合集本身没有封面时，用其中一集的封面作为兜底</div>
            </div>
            <div class="field-control">
              <label class="switch"><input type="checkbox" id="collection_cover"><span class="track"></span><span class="knob"></span></label>
            </div>
          </div>
        </div>
        <div class="group">
          <h3>写入节奏</h3>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="native_min_interval">写库最小间隔</label>
              <div class="hint">秒；播放结束那次上报不受限制</div>
            </div>
            <div class="field-control">
              <input type="number" id="native_min_interval" step="1" min="0" inputmode="numeric">
              <div class="field-error" id="err-native_min_interval" role="alert"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="sync_stream_prefs">音轨 / 字幕偏好</label>
              <div class="hint">把客户端选的音轨与字幕写回极影视</div>
            </div>
            <div class="field-control">
              <label class="switch"><input type="checkbox" id="sync_stream_prefs"><span class="track"></span><span class="knob"></span></label>
            </div>
          </div>
        </div>

        <div class="group">
          <h3>日志级别</h3>
          <div class="field">
            <div class="field-meta">
              <label class="name" for="log_level">日志级别</label>
              <div class="hint">排查问题时用 DEBUG，平时 INFO 就够</div>
            </div>
            <div class="field-control">
              <select id="log_level">
                <option value="DEBUG">DEBUG</option>
                <option value="INFO">INFO</option>
                <option value="WARNING">WARNING</option>
                <option value="ERROR">ERROR</option>
              </select>
            </div>
          </div>
        </div>

        <div class="group">
          <h3>安全</h3>
          <div class="field">
            <div class="field-meta">
              <div class="name">修改管理密码</div>
              <div class="hint">改完当前会话会续期，其它设备需要重新登录</div>
            </div>
            <div class="field-control">
              <div class="inline-control">
                <input type="password" id="oldPwd" placeholder="原密码" autocomplete="current-password">
                <input type="password" id="newPwd" placeholder="新密码（≥6 位）" autocomplete="new-password">
                <button class="ghost" id="pwdBtn" type="button">修改</button>
              </div>
              <div class="result" id="pwdResult" role="status" aria-live="polite"></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <div class="name">导出配置</div>
              <div class="hint">把当前设置导出成 .env 片段，方便换机器部署</div>
            </div>
            <div class="field-control">
              <div class="inline-control"><button class="ghost" id="exportBtn" type="button">导出 bridge.env</button></div>
            </div>
          </div>
          <div class="field">
            <div class="field-meta">
              <div class="name">下载进度库备份</div>
              <div class="hint">下载当前本地进度库 progress.db 的完整备份</div>
            </div>
            <div class="field-control">
              <div class="inline-control"><button class="ghost" id="backupBtn" type="button">下载 progress.db</button></div>
            </div>
          </div>
        </div>
      </section>

      <section id="view-logs" class="view hide">
        <div class="hero">
          <h1 class="page-title">日志</h1>
          <p>最近 200 行运行日志；自动刷新只在日志页可见且页面在前台时运行。</p>
        </div>
        <section class="block">
          <div class="toolbar">
            <button class="ghost" id="logRefresh" type="button">立即刷新</button>
            <label class="check"><input type="checkbox" id="logAuto" checked> 自动刷新（每 3 秒）</label>
            <span class="sub" id="logUpdated" role="status" aria-live="polite"></span>
          </div>
          <pre class="out log-out" id="logOut" aria-live="off">正在加载日志…</pre>
        </section>
      </section>
    </div>
  </main>
</div>

<div class="savedbar hide" id="saveBar" role="region" aria-label="保存设置">
  <div class="inner">
    <span class="txt" id="saveBarText">设置有未保存的修改</span>
    <button class="primary" id="saveBtn" type="button">保存更改</button>
    <button class="ghost" id="discardBtn" type="button">放弃</button>
  </div>
</div>
<div id="toast" role="status" aria-live="polite"></div>
<script>
'use strict';
const $ = (id) => document.getElementById(id);
const API = '/admin/api';
const VIEWS = ['overview', 'records', 'tools', 'settings', 'logs'];
const THEME_KEY = 'bridge-theme';
const SETTING_FIELDS = ['native_enabled', 'played_threshold', 'native_min_interval', 'sync_grace_seconds', 'sync_stream_prefs', 'collection_cover', 'log_level', 'upstream_url', 'allowed_ips', 'webhook_url'];
const VALIDATED_FIELDS = ['played_threshold', 'native_min_interval', 'sync_grace_seconds', 'upstream_url', 'webhook_url', 'allowed_ips'];
const KIND_TEXT = {
  cleared: '极影视记录已清空，本地已同步删除',
  override: '极影视进度覆盖了本地记录',
  played: '进度到达阈值，已标记为已看',
  unplayed: '已标记为未看',
  client_write: '客户端写回进度',
  client_write_failed: '客户端写回进度失败',
  native_write: '已写入极影视原生进度',
  native_write_failed: '写入极影视原生进度失败',
  native_sync: '面板手动写回原生进度',
  deleted: '已删除本地记录',
  pruned: '已清理过期数据'
};

const state = {
  inApp: false,
  view: 'overview',
  needsSetup: false,
  theme: 'dark',
  timers: { status: null, logs: null },
  statusCtrl: null,
  logsCtrl: null,
  settingsSnapshot: null,
  dirty: false,
  saving: false,
  logAuto: true,
  lastLogErrAt: 0
};

const rec = {
  items: [],
  total: 0,
  offset: 0,
  limit: 20,
  query: '',
  seq: 0,
  ctrl: null
};

let toastTimer = null;
let authBusy = false;

/* ---------- 通用工具 ---------- */
function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}
function clearNode(parent) {
  while (parent.firstChild) parent.removeChild(parent.firstChild);
}
function pad2(n) { return String(n).padStart(2, '0'); }
function fmtClock(d) { return pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds()); }
function fmtWhen(value) {
  if (value === null || value === undefined || value === '' || value === 0) return '—';
  let d;
  if (typeof value === 'number') d = new Date(value < 1e12 ? value * 1000 : value);
  else d = new Date(value);
  if (!d || isNaN(d.getTime())) return '—';
  const now = new Date();
  const clock = fmtClock(d);
  const sameDay = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
  return sameDay ? clock : (pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + clock);
}
function fmtTicks(ticks) {
  const n = Number(ticks);
  if (!Number.isFinite(n) || n <= 0) return '00:00:00';
  const sec = Math.floor(n / 1e7);
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return String(h).padStart(2, '0') + ':' + pad2(m) + ':' + pad2(s);
}
function fmtSeconds(value) {
  const n = Number(value);
  if (!Number.isFinite(n) || n < 0) return '??:??';
  const total = Math.floor(n);
  return pad2(Math.floor(total / 60)) + ':' + pad2(total % 60);
}
function fmtSkips(skips) {
  if (!Array.isArray(skips) || !skips.length) return '（没有片头片尾记录）';
  return skips.map((item) => {
    const start = item && item.start != null ? item.start : null;
    const end = item && item.end != null ? item.end : null;
    return fmtSeconds(start) + ' – ' + fmtSeconds(end);
  }).join('；');
}
function ago(seconds) {
  const n = Number(seconds);
  if (!Number.isFinite(n) || n < 5) return '刚刚';
  if (n < 60) return Math.round(n) + ' 秒前';
  if (n < 3600) return Math.round(n / 60) + ' 分钟前';
  if (n < 86400) return Math.round(n / 3600) + ' 小时前';
  return Math.round(n / 86400) + ' 天前';
}
function setVersion(v) {
  const text = v ? String(v) : '';
  $('brandVersion').textContent = text && text.charAt(0).toLowerCase() !== 'v' ? 'v' + text : text;
}
function isHttpUrl(value) {
  const v = String(value || '').trim();
  return v.indexOf('http://') === 0 || v.indexOf('https://') === 0;
}
function labelOf(entry) {
  entry = entry || {};
  const itemId = entry.item_id ? String(entry.item_id) : '';
  const title = entry.title ? String(entry.title) : (entry.file ? String(entry.file) : (itemId || '（未知条目）'));
  let sub = '';
  if (entry.title && entry.file) sub = String(entry.file);
  else if (entry.title && itemId) sub = itemId;
  else if (entry.file && itemId) sub = itemId;
  return { title: title, sub: sub };
}
function positiveNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? n : 0;
}
function durationTicksOf(entry) {
  if (!entry) return 0;
  const direct = positiveNumber(entry.duration_ticks) || positiveNumber(entry.runtime_ticks) || positiveNumber(entry.run_time_ticks) || positiveNumber(entry.item_duration_ticks);
  if (direct) return direct;
  if (typeof entry.body_summary === 'string' && entry.body_summary) {
    try {
      const parsed = JSON.parse(entry.body_summary);
      if (parsed && typeof parsed === 'object') {
        const keys = ['RunTimeTicks', 'DurationTicks', 'RuntimeTicks'];
        for (const key of keys) {
          const val = positiveNumber(parsed[key]);
          if (val) return val;
        }
      }
    } catch (_) { /* body_summary 截断或不是 JSON 时忽略 */ }
  }
  return 0;
}
function makeBar(ratio, opts) {
  opts = opts || {};
  const bar = node('div', 'bar' + (opts.live ? ' bar-live' : ''));
  const fill = node('div', 'bar-fill');
  if (ratio !== null && ratio !== undefined && Number.isFinite(ratio)) {
    const clamped = Math.max(0, Math.min(1, ratio));
    fill.style.width = (clamped * 100).toFixed(1) + '%';
    bar.setAttribute('role', 'progressbar');
    bar.setAttribute('aria-valuemin', '0');
    bar.setAttribute('aria-valuemax', '100');
    bar.setAttribute('aria-valuenow', String(Math.round(clamped * 100)));
    bar.title = '进度 ' + Math.round(clamped * 100) + '%';
  } else if (opts.live) {
    fill.classList.add('moving');
    bar.title = '正在播放（总时长未知）';
  } else if (opts.played) {
    fill.style.width = '100%';
    bar.title = '已看';
  } else {
    fill.classList.add('unknown');
    bar.title = '总时长未知，仅显示已播放位置';
  }
  bar.appendChild(fill);
  return bar;
}

/* ---------- 主题、提示 ---------- */
function storedTheme() {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === 'light' || v === 'dark' ? v : null;
  } catch (_) { return null; }
}
function systemTheme() {
  return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
}
function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.setAttribute('data-theme', theme);
  const btn = $('themeBtn');
  if (!btn) return;
  btn.textContent = theme === 'dark' ? '☀' : '☾';
  const label = theme === 'dark' ? '切换到浅色主题' : '切换到深色主题';
  btn.title = label;
  btn.setAttribute('aria-label', label);
}
function initTheme() {
  applyTheme(storedTheme() || systemTheme());
  if (window.matchMedia) {
    const mq = window.matchMedia('(prefers-color-scheme: light)');
    const onChange = (ev) => { if (!storedTheme()) applyTheme(ev.matches ? 'light' : 'dark'); };
    if (mq.addEventListener) mq.addEventListener('change', onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }
}
function toggleTheme() {
  const next = state.theme === 'dark' ? 'light' : 'dark';
  applyTheme(next);
  try { localStorage.setItem(THEME_KEY, next); } catch (_) {}
}
function toast(text, isError) {
  const el = $('toast');
  if (!el) return;
  el.textContent = text;
  el.className = 'show' + (isError ? ' err' : '');
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = isError ? 'err' : ''; }, 3200);
}
/* ---------- 网络请求 ---------- */
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status || 0;
    this.handled = false;
    this.cancelled = false;
  }
}
async function fetchWithTimeout(url, options, timeoutMs) {
  const opts = Object.assign({ credentials: 'same-origin' }, options || {});
  const ctrl = new AbortController();
  const outer = opts.signal;
  let onOuter = null;
  if (outer) {
    if (outer.aborted) ctrl.abort();
    else {
      onOuter = () => ctrl.abort();
      outer.addEventListener('abort', onOuter, { once: true });
    }
  }
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; ctrl.abort(); }, timeoutMs || 10000);
  opts.signal = ctrl.signal;
  try {
    return await fetch(url, opts);
  } catch (err) {
    if (timedOut) throw new ApiError('请求超时，请稍后重试', 0);
    if ((outer && outer.aborted) || (err && err.name === 'AbortError')) {
      const cancelled = new ApiError('请求已取消', 0);
      cancelled.cancelled = true;
      throw cancelled;
    }
    throw new ApiError('无法连接控制台，请检查网络或服务状态', 0);
  } finally {
    clearTimeout(timer);
    if (outer && onOuter) outer.removeEventListener('abort', onOuter);
  }
}
async function api(path, options) {
  const opts = Object.assign({}, options || {});
  const method = (opts.method || 'GET').toUpperCase();
  if (method !== 'GET') opts.headers = Object.assign({ 'X-Requested-With': 'fetch' }, opts.headers || {});
  const res = await fetchWithTimeout(API + path, opts, opts.timeout || 10000);
  let raw = '';
  try { raw = await res.text(); } catch (_) { raw = ''; }
  let data = {};
  if (raw) {
    try { data = JSON.parse(raw); } catch (_) { data = {}; }
  }
  if (!res.ok) {
    const detail = data && typeof data.detail === 'string' && data.detail ? data.detail : ('请求失败（HTTP ' + res.status + '）');
    const err = new ApiError(detail, res.status);
    const authPaths = ['/login', '/setup', '/session'];
    if (authPaths.indexOf(path) === -1 && state.inApp) {
      if (res.status === 401) err.handled = handleSessionExpired();
      else if (res.status === 403) err.handled = handleBlocked(detail);
    }
    throw err;
  }
  return data;
}
function post(path, body, timeout) {
  const opts = { method: 'POST', timeout: timeout || 12000 };
  if (body !== undefined) {
    opts.headers = { 'Content-Type': 'application/json' };
    opts.body = JSON.stringify(body);
  }
  return api(path, opts);
}

/* ---------- 视图与登录态 ---------- */
function stopStatusPolling() {
  if (state.timers.status) {
    clearInterval(state.timers.status);
    state.timers.status = null;
  }
  if (state.statusCtrl) {
    state.statusCtrl.abort();
    state.statusCtrl = null;
  }
}
function stopLogPolling() {
  if (state.timers.logs) {
    clearInterval(state.timers.logs);
    state.timers.logs = null;
  }
  if (state.logsCtrl) {
    state.logsCtrl.abort();
    state.logsCtrl = null;
  }
}
function stopAllPolling() {
  stopStatusPolling();
  stopLogPolling();
}
function showOnly(which) {
  state.inApp = which === 'app';
  $('authView').classList.toggle('hide', which !== 'auth');
  $('blockedView').classList.toggle('hide', which !== 'blocked');
  $('appView').classList.toggle('hide', which !== 'app');
  $('logoutBtn').classList.toggle('hide', which !== 'app');
  $('statusPill').classList.toggle('hide', which !== 'app');
  if (which !== 'app') {
    stopAllPolling();
    $('saveBar').classList.add('hide');
  } else {
    syncSaveBar();
  }
}
function setAuthMode(mode, hint) {
  const setup = mode === 'setup';
  $('authTitle').textContent = setup ? '设置管理密码' : '登录';
  $('authHint').textContent = hint || (setup ? '第一次使用，先给控制台设一个密码（至少 6 位）。' : '输入管理密码，进入控制台。');
  $('authBtn').textContent = setup ? '保存并进入' : '进入';
  $('pwd').placeholder = setup ? '管理密码（至少 6 位）' : '管理密码';
  $('pwd').autocomplete = setup ? 'new-password' : 'current-password';
  $('pwd').value = '';
  $('authMsg').textContent = '';
  $('authBtn').disabled = false;
  authBusy = false;
}
function handleBlocked(detail) {
  stopAllPolling();
  showOnly('blocked');
  $('blockedHint').textContent = detail && detail !== '该 IP 不在白名单里' ? String(detail) : '';
  return true;
}
function handleSessionExpired() {
  stopAllPolling();
  showOnly('auth');
  state.needsSetup = false;
  setAuthMode('login', '会话已过期，请重新登录。');
  $('authMsg').textContent = '会话已过期，请重新登录';
  if ($('pwd').focus) $('pwd').focus();
  return true;
}
async function submitAuth(e) {
  if (e) e.preventDefault();
  if (authBusy) return;
  const pwd = $('pwd').value;
  if (!pwd) {
    $('authMsg').textContent = '请输入管理密码';
    $('pwd').focus();
    return;
  }
  if (state.needsSetup && pwd.length < 6) {
    $('authMsg').textContent = '密码至少 6 位';
    $('pwd').focus();
    return;
  }
  authBusy = true;
  const btn = $('authBtn');
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = state.needsSetup ? '正在保存…' : '正在登录…';
  $('authMsg').textContent = '';
  try {
    await post(state.needsSetup ? '/setup' : '/login', { password: pwd }, 15000);
    $('pwd').value = '';
    authBusy = false;
    btn.disabled = false;
    btn.textContent = label;
    await enterApp();
  } catch (err) {
    authBusy = false;
    btn.disabled = false;
    btn.textContent = label;
    if (err.status === 403) {
      handleBlocked(err.message);
      return;
    }
    $('authMsg').textContent = err.status === 401 ? (err.message || '密码不对') : (err.message || '登录失败');
  }
}
async function doLogout() {
  const btn = $('logoutBtn');
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    await post('/logout', undefined, 8000);
    state.dirty = false;
    location.reload();
  } catch (e) {
    btn.disabled = false;
    if (e.handled) {
      state.dirty = false;
      location.reload();
    }
    else toast('退出失败：' + e.message, true);
  }
}
async function boot() {
  $('blockedHint').textContent = '';
  let s;
  try {
    s = await api('/session', { timeout: 8000 });
  } catch (e) {
    showOnly('auth');
    setAuthMode('login', '暂时无法连接控制台，请确认服务在运行后刷新重试。');
    $('authMsg').textContent = e.message;
    return;
  }
  state.needsSetup = !!s.needs_setup;
  setVersion(s.version || '');
  if (s.allowed === false) {
    showOnly('blocked');
    return;
  }
  if (s.authenticated) {
    await enterApp();
    return;
  }
  showOnly('auth');
  setAuthMode(state.needsSetup ? 'setup' : 'login');
}
async function enterApp() {
  state.dirty = false;
  state.saving = false;
  showOnly('app');
  $('statusPill').className = 'pill';
  $('pillText').textContent = '连接中';
  try {
    await loadSettings();
  } catch (e) {
    if (!state.inApp) return;
    if (!e.handled && !e.cancelled) toast('读取设置失败：' + e.message, true);
  }
  if (!state.inApp) return;
  let initial = (location.hash || '').replace('#', '');
  if (VIEWS.indexOf(initial) === -1) initial = 'overview';
  switchView(initial, { force: true });
}
/* ---------- 导航与轮询 ---------- */
function switchView(name, opts) {
  opts = opts || {};
  if (VIEWS.indexOf(name) === -1) name = 'overview';
  if (!opts.force && state.view === 'settings' && name !== 'settings' && state.dirty) {
    if (!confirm('设置有未保存的修改，确定离开设置吗？')) return false;
  }
  stopStatusPolling();
  stopLogPolling();
  state.view = name;
  for (const v of VIEWS) {
    const section = $('view-' + v);
    if (section) section.classList.toggle('hide', v !== name);
    const link = document.querySelector('.side a[data-view="' + v + '"]');
    if (link) {
      if (v === name) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
  }
  try { history.replaceState(null, '', '#' + name); } catch (_) {}
  syncSaveBar();
  if (!state.inApp) return true;
  if (name === 'overview') {
    startStatusPolling();
  } else if (name === 'records') {
    loadRecords();
  } else if (name === 'logs') {
    loadLogs(true);
    if (state.logAuto) startLogPolling(false);
  }
  return true;
}
function startStatusPolling() {
  stopStatusPolling();
  if (!state.inApp || state.view !== 'overview' || document.hidden) return;
  pollStatus();
  state.timers.status = setInterval(() => { if (!document.hidden) pollStatus(); }, 5000);
}
async function pollStatus() {
  if (!state.inApp || state.view !== 'overview' || document.hidden) return;
  if (state.statusCtrl) return;
  const ctrl = new AbortController();
  state.statusCtrl = ctrl;
  try {
    const data = await api('/status', { signal: ctrl.signal, timeout: 8000 });
    if (state.statusCtrl === ctrl && state.inApp) renderStatus(data || {});
  } catch (e) {
    if (state.statusCtrl === ctrl && !e.handled && !e.cancelled) renderStatusError(e);
  } finally {
    if (state.statusCtrl === ctrl) state.statusCtrl = null;
  }
}

/* ---------- 概览渲染 ---------- */
function setHero(cls, text, sub) {
  $('stateTitle').className = cls || '';
  $('stateText').textContent = text;
  $('stateSub').textContent = sub;
}
function renderStatusError(e) {
  $('statusPill').className = 'pill err';
  $('pillText').textContent = '连接中断';
  $('stateTitle').className = 'err';
  $('stateText').textContent = '连不上控制台';
  $('stateSub').textContent = (e && e.message ? e.message : '网络异常') + '，稍后会自动重试。';
}
function renderStatus(s) {
  const stats = s.stats || {};
  setVersion(s.version || '');
  const upstream = s.upstream || '未配置';
  const lastNative = Number(stats.last_native_at) || 0;
  const sinceWrite = lastNative > 0 ? Math.max(0, Date.now() / 1000 - lastNative) : 0;
  const writerAvailable = s.writer_available !== false;
  let mode;
  if (s.native_enabled === false) mode = 'paused';
  else if (!writerAvailable) mode = 'unavailable';
  else if (lastNative > 0 && sinceWrite < 90) mode = 'syncing';
  else mode = 'idle';

  const pill = $('statusPill');
  if (mode === 'syncing') {
    pill.className = 'pill ok';
    $('pillText').textContent = '正在同步';
    setHero('', '正在同步', '最近一次写库 ' + ago(sinceWrite) + ' · 上游 ' + upstream);
  } else if (mode === 'paused') {
    pill.className = 'pill warn';
    $('pillText').textContent = '写入暂停';
    setHero('warn', '写入已暂停', '面板里关闭了原生进度写入，进度只记在本地库 · 上游 ' + upstream);
  } else if (mode === 'unavailable') {
    pill.className = 'pill err';
    $('pillText').textContent = '未配置原生写入';
    setHero('err', '原生写入不可用', '写入器未就绪，请检查 NATIVE_MODE / NATIVE_USER 配置 · 上游 ' + upstream);
  } else {
    pill.className = 'pill';
    $('pillText').textContent = '空闲';
    const lastText = lastNative > 0 ? '最近一次写库 ' + ago(sinceWrite) : '还没有写库记录';
    setHero('', '空闲', lastText + ' · 上游 ' + upstream);
  }

  $('sideUpstream').textContent = '上游 ' + upstream;
  $('sideMode').textContent = '模式 ' + (s.native_mode == null ? '—' : s.native_mode) + ' · 端口 ' + (s.listen_port == null ? '—' : s.listen_port);

  $('mRecords').textContent = s.progress_records == null ? '–' : String(s.progress_records);
  $('mReports').textContent = stats.progress == null ? '0' : String(stats.progress);
  $('mWritten').textContent = stats.native_written == null ? '0' : String(stats.native_written);
  const failed = Number(stats.native_failed) || 0;
  $('mFailed').textContent = String(failed);
  $('mFailed').className = 'n' + (failed > 0 ? ' err' : '');

  const schemaWarn = $('schemaWarn');
  if (s.schema && s.schema.ok === false) {
    const missing = Array.isArray(s.schema.missing) ? s.schema.missing.map((x) => String(x)) : [];
    $('schemaWarnText').textContent = missing.length
      ? '缺少：' + missing.join('、') + '。请检查数据库迁移或服务启动日志。'
      : '缺少必要的表或列，部分功能可能不可用，请检查数据库迁移或服务启动日志。';
    schemaWarn.classList.remove('hide');
  } else {
    schemaWarn.classList.add('hide');
  }

  renderLive(s.sessions);
  renderRecent(s.recent);
  renderEvents(s.events);
}
function renderLive(sessions) {
  const wrap = $('liveList');
  clearNode(wrap);
  const list = Array.isArray(sessions) ? sessions : [];
  if (!list.length) {
    wrap.appendChild(node('div', 'card empty', '当前没有正在播放的会话。'));
    return;
  }
  for (const entry of list) {
    const card = node('div', 'card live-card');
    const head = node('div', 'live-head');
    head.appendChild(node('span', 'live-pos', fmtTicks(entry && entry.position_ticks)));
    head.appendChild(node('span', 'live-time', ago(entry && entry.active_for) + '更新'));
    card.appendChild(head);
    const meta = node('div', 'live-meta');
    const label = labelOf(entry);
    meta.appendChild(node('div', 'name', label.title));
    if (label.sub) meta.appendChild(node('div', 'sub', label.sub));
    card.appendChild(meta);
    const total = durationTicksOf(entry);
    const pos = Math.max(0, Number(entry && entry.position_ticks) || 0);
    const ratio = total > 0 ? Math.max(0, Math.min(1, pos / total)) : null;
    card.appendChild(makeBar(ratio, { live: true }));
    wrap.appendChild(card);
  }
}
function renderRecent(recent) {
  const tbody = $('recentBody');
  clearNode(tbody);
  const list = Array.isArray(recent) ? recent : [];
  if (!list.length) {
    const tr = node('tr');
    const td = node('td', 'empty', '还没有同步记录。在 Hills 里播一段就会出现在这里。');
    td.colSpan = 4;
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }
  for (const e of list) {
    const tr = node('tr');
    const tdTime = node('td', 'mono', fmtWhen(e.received_at));
    if (e.received_at) tdTime.title = String(e.received_at);
    tr.appendChild(tdTime);
    const tdName = node('td');
    const label = labelOf(e);
    tdName.appendChild(node('div', 'name', label.title));
    if (label.sub) tdName.appendChild(node('div', 'sub', label.sub));
    tr.appendChild(tdName);
    const tdPos = node('td');
    tdPos.appendChild(node('div', 'mono', fmtTicks(e.position_ticks)));
    const total = durationTicksOf(e);
    const pos = Math.max(0, Number(e.position_ticks) || 0);
    const ratio = total > 0 ? Math.max(0, Math.min(1, pos / total)) : null;
    tdPos.appendChild(makeBar(ratio, { played: !!e.played }));
    tr.appendChild(tdPos);
    const tdStatus = node('td');
    tdStatus.appendChild(node('span', 'tag ' + (e.played ? 'ok' : ''), e.played ? '已看' : '播放中'));
    tr.appendChild(tdStatus);
    tbody.appendChild(tr);
  }
}
function renderEvents(events) {
  const wrap = $('eventList');
  clearNode(wrap);
  const list = Array.isArray(events) ? events : [];
  if (!list.length) {
    wrap.appendChild(node('div', 'empty', '暂无事件。删除极影视记录或进度被覆盖时会记在这里。'));
    return;
  }
  for (const ev of list) {
    const row = node('div', 'event');
    row.appendChild(node('span', 'when', fmtWhen(ev.ts)));
    const body = node('div', 'body');
    const kind = ev.kind ? String(ev.kind) : '';
    let what = KIND_TEXT[kind];
    if (!what) what = ev.detail ? String(ev.detail) : (kind || '未知事件');
    body.appendChild(node('div', 'what', what));
    const parts = [];
    if (ev.title) parts.push(String(ev.title));
    if (ev.item_id) parts.push(String(ev.item_id));
    if (ev.detail && what !== ev.detail) parts.push(String(ev.detail));
    if (parts.length) body.appendChild(node('div', 'meta', parts.join(' · ')));
    row.appendChild(body);
    wrap.appendChild(row);
  }
}
/* ---------- 设置与校验 ---------- */
function setResult(id, text, cls) {
  const el = $(id);
  if (!el) return;
  el.textContent = text || '';
  el.className = 'result' + (cls ? ' ' + cls : '');
}
function setFieldError(name, msg) {
  const err = $('err-' + name);
  const input = $(name);
  if (err) {
    err.textContent = msg || '';
    err.classList.toggle('hide', !msg);
  }
  if (input) {
    input.classList.toggle('invalid', !!msg);
    if (msg) input.setAttribute('aria-invalid', 'true');
    else input.removeAttribute('aria-invalid');
  }
}
function clearAllFieldErrors() {
  for (const name of VALIDATED_FIELDS) setFieldError(name, '');
  setResult('testResult', '', '');
}
function applySettings(cfg) {
  const s = cfg || {};
  $('native_enabled').checked = !!s.native_enabled;
  $('sync_stream_prefs').checked = !!s.sync_stream_prefs;
  $('collection_cover').checked = !!s.collection_cover;
  $('played_threshold').value = s.played_threshold == null ? '' : String(s.played_threshold);
  $('native_min_interval').value = s.native_min_interval == null ? '' : String(s.native_min_interval);
  $('sync_grace_seconds').value = s.sync_grace_seconds == null ? '' : String(s.sync_grace_seconds);
  const levelSelect = $('log_level');
  const level = s.log_level == null ? 'INFO' : String(s.log_level);
  let hasLevel = false;
  for (const option of levelSelect.options) {
    if (option.value === level) { hasLevel = true; break; }
  }
  if (!hasLevel) {
    const option = document.createElement('option');
    option.value = level;
    option.textContent = level;
    levelSelect.appendChild(option);
  }
  levelSelect.value = level;
  $('upstream_url').value = s.upstream_url == null ? '' : String(s.upstream_url);
  $('allowed_ips').value = s.allowed_ips == null ? '' : String(s.allowed_ips);
  $('webhook_url').value = s.webhook_url == null ? '' : String(s.webhook_url);
}
function formValues() {
  return {
    native_enabled: $('native_enabled').checked,
    played_threshold: $('played_threshold').value.trim(),
    native_min_interval: $('native_min_interval').value.trim(),
    sync_grace_seconds: $('sync_grace_seconds').value.trim(),
    sync_stream_prefs: $('sync_stream_prefs').checked,
    collection_cover: $('collection_cover').checked,
    log_level: $('log_level').value,
    upstream_url: $('upstream_url').value.trim(),
    allowed_ips: $('allowed_ips').value.trim(),
    webhook_url: $('webhook_url').value.trim()
  };
}
function snapshotValues() {
  const s = state.settingsSnapshot || {};
  return {
    native_enabled: !!s.native_enabled,
    played_threshold: s.played_threshold == null ? '' : String(s.played_threshold),
    native_min_interval: s.native_min_interval == null ? '' : String(s.native_min_interval),
    sync_grace_seconds: s.sync_grace_seconds == null ? '' : String(s.sync_grace_seconds),
    sync_stream_prefs: !!s.sync_stream_prefs,
    collection_cover: !!s.collection_cover,
    log_level: s.log_level == null ? 'INFO' : String(s.log_level),
    upstream_url: s.upstream_url == null ? '' : String(s.upstream_url),
    allowed_ips: s.allowed_ips == null ? '' : String(s.allowed_ips),
    webhook_url: s.webhook_url == null ? '' : String(s.webhook_url)
  };
}
function computeDirty() {
  if (!state.settingsSnapshot) return false;
  return JSON.stringify(formValues()) !== JSON.stringify(snapshotValues());
}
function syncSaveBar() {
  const show = state.inApp && state.view === 'settings' && state.dirty;
  $('saveBar').classList.toggle('hide', !show);
  $('saveBarText').textContent = state.saving ? '正在保存设置…' : '设置有未保存的修改';
}
function updateDirty() {
  state.dirty = computeDirty();
  syncSaveBar();
}
async function loadSettings() {
  const cfg = await api('/settings', { timeout: 10000 });
  state.settingsSnapshot = cfg || {};
  applySettings(state.settingsSnapshot);
  clearAllFieldErrors();
  state.dirty = false;
  syncSaveBar();
}
function discardSettings() {
  if (state.saving) return;
  if (state.settingsSnapshot) applySettings(state.settingsSnapshot);
  clearAllFieldErrors();
  state.dirty = false;
  syncSaveBar();
  toast('已放弃修改');
}
function readNumberField(name, label, min, max) {
  const raw = $(name).value.trim();
  if (raw === '') {
    setFieldError(name, label + '不能为空');
    return null;
  }
  const num = Number(raw);
  if (!Number.isFinite(num)) {
    setFieldError(name, label + '必须是数字');
    return null;
  }
  if (min !== null && min !== undefined && num < min) {
    setFieldError(name, label + '不能小于 ' + min);
    return null;
  }
  if (max !== null && max !== undefined && num > max) {
    setFieldError(name, label + '不能大于 ' + max);
    return null;
  }
  setFieldError(name, '');
  return num;
}
function validateSettings() {
  let ok = true;
  const threshold = readNumberField('played_threshold', '已看阈值', 0, 1);
  if (threshold === null) ok = false;
  const interval = readNumberField('native_min_interval', '写库最小间隔', 0, null);
  if (interval === null) ok = false;
  const grace = readNumberField('sync_grace_seconds', '删除同步宽限期', 0, null);
  if (grace === null) ok = false;
  const upstream = $('upstream_url').value.trim();
  if (!isHttpUrl(upstream)) {
    setFieldError('upstream_url', upstream ? '极影视地址必须以 http:// 或 https:// 开头' : '请填写极影视地址');
    ok = false;
  } else {
    setFieldError('upstream_url', '');
  }
  const webhook = $('webhook_url').value.trim();
  if (webhook && !isHttpUrl(webhook)) {
    setFieldError('webhook_url', 'Webhook 地址必须以 http:// 或 https:// 开头，或留空');
    ok = false;
  } else {
    setFieldError('webhook_url', '');
  }
  if (!ok) {
    toast('请先修正标红的设置项', true);
    const first = document.querySelector('#view-settings .invalid');
    if (first && first.focus) first.focus();
    return null;
  }
  return {
    native_enabled: $('native_enabled').checked,
    played_threshold: threshold,
    native_min_interval: interval,
    sync_grace_seconds: grace,
    sync_stream_prefs: $('sync_stream_prefs').checked,
    collection_cover: $('collection_cover').checked,
    log_level: $('log_level').value,
    upstream_url: upstream,
    allowed_ips: $('allowed_ips').value.trim(),
    webhook_url: webhook
  };
}
async function saveSettings() {
  if (state.saving) return;
  const payload = validateSettings();
  if (!payload) return;
  state.saving = true;
  const btn = $('saveBtn');
  btn.disabled = true;
  btn.textContent = '保存中…';
  btn.setAttribute('aria-busy', 'true');
  syncSaveBar();
  try {
    const r = await post('/settings', payload, 15000);
    const options = r && r.options ? r.options : payload;
    state.settingsSnapshot = options;
    applySettings(options);
    clearAllFieldErrors();
    state.dirty = false;
    toast('设置已保存');
  } catch (e) {
    if (!e.handled && !e.cancelled) {
      if (e.status === 400 && /白名单|IP/i.test(e.message || '')) setFieldError('allowed_ips', e.message);
      toast(e.message || '保存失败', true);
    }
  } finally {
    state.saving = false;
    btn.disabled = false;
    btn.textContent = '保存更改';
    btn.removeAttribute('aria-busy');
    syncSaveBar();
  }
}
async function testUpstream() {
  const url = $('upstream_url').value.trim();
  if (!isHttpUrl(url)) {
    setFieldError('upstream_url', url ? '极影视地址必须以 http:// 或 https:// 开头' : '请先填写极影视地址');
    if ($('upstream_url').focus) $('upstream_url').focus();
    return;
  }
  setFieldError('upstream_url', '');
  const btn = $('testBtn');
  if (btn.disabled) return;
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = '测试中…';
  setResult('testResult', '正在测试 ' + url + ' …', '');
  try {
    const r = await post('/upstream/test', { url: url }, 15000);
    if (r && r.ok) {
      const parts = [];
      if (r.server) parts.push(String(r.server));
      if (r.version) parts.push(String(r.version));
      if (typeof r.ms === 'number') parts.push(r.ms + 'ms');
      setResult('testResult', '连接成功：' + (parts.join(' · ') || '极影视'), 'ok');
    } else {
      const reason = (r && r.error) ? String(r.error) : ('HTTP ' + (r && r.status != null ? r.status : '—'));
      setResult('testResult', '连接失败：' + reason + (r && typeof r.ms === 'number' ? ' · ' + r.ms + 'ms' : ''), 'err');
    }
  } catch (e) {
    if (!e.handled && !e.cancelled) setResult('testResult', '测试失败：' + e.message, 'err');
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}
async function changePassword() {
  const oldPwd = $('oldPwd').value;
  const newPwd = $('newPwd').value;
  if (!oldPwd) {
    setResult('pwdResult', '请输入原密码', 'err');
    $('oldPwd').focus();
    return;
  }
  if (newPwd.length < 6) {
    setResult('pwdResult', '新密码至少 6 位', 'err');
    $('newPwd').focus();
    return;
  }
  const btn = $('pwdBtn');
  if (btn.disabled) return;
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = '修改中…';
  setResult('pwdResult', '', '');
  try {
    await post('/password', { old: oldPwd, new: newPwd }, 15000);
    $('oldPwd').value = '';
    $('newPwd').value = '';
    setResult('pwdResult', '密码已修改', 'ok');
    toast('管理密码已修改');
  } catch (e) {
    if (!e.handled && !e.cancelled) {
      setResult('pwdResult', e.message || '修改失败', 'err');
      toast(e.message || '修改失败', true);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}
async function downloadFile(path, filename, fallbackType) {
  try {
    const res = await fetchWithTimeout(API + path, {}, 30000);
    if (!res.ok) {
      let detail = '下载失败（HTTP ' + res.status + '）';
      try {
        const data = await res.json();
        if (data && data.detail) detail = String(data.detail);
      } catch (_) {}
      if (res.status === 401 && state.inApp) handleSessionExpired();
      else if (res.status === 403 && state.inApp) handleBlocked(detail);
      toast(detail, true);
      return;
    }
    const blob = await res.blob();
    const typed = blob.type ? blob : new Blob([blob], { type: fallbackType || 'application/octet-stream' });
    const url = URL.createObjectURL(typed);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    toast('已开始下载 ' + filename);
  } catch (e) {
    toast('下载失败：' + (e && e.message ? e.message : '网络异常'), true);
  }
}
async function resetSettings() {
  if (!confirm('恢复所有面板设置为环境变量默认值？本地进度与日志不受影响。')) return;
  const btn = $('resetBtn');
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    const r = await post('/settings/reset');
    if (r && r.options) {
      state.settingsSnapshot = r.options;
      applySettings(r.options);
      clearAllFieldErrors();
      state.dirty = false;
      syncSaveBar();
    }
    toast('已恢复默认设置');
  } catch (e) {
    if (!e.handled && !e.cancelled) toast(e.message || '恢复默认失败', true);
  } finally {
    btn.disabled = false;
  }
}
async function runPrune() {
  if (!confirm('清理过期的同步事件与运行时数据？不会删除进度记录。')) return;
  const btn = $('pruneBtn');
  if (btn.disabled) return;
  btn.disabled = true;
  try {
    const r = await post('/maintenance/prune');
    const removed = (r && r.removed) || {};
    toast('已清理：事件 ' + (removed.events || 0) + ' 条，运行时 ' + (removed.runtime || 0) + ' 条');
  } catch (e) {
    if (!e.handled && !e.cancelled) toast(e.message || '清理失败', true);
  } finally {
    btn.disabled = false;
  }
}
/* ---------- 记录页 ---------- */
function setRecordMessage(text) {
  const tbody = $('recordBody');
  clearNode(tbody);
  const tr = node('tr');
  const td = node('td', 'empty', text);
  td.colSpan = 5;
  tr.appendChild(td);
  tbody.appendChild(tr);
}
function updatePager() {
  const pages = Math.max(1, Math.ceil(rec.total / rec.limit));
  const page = Math.min(pages, Math.floor(rec.offset / rec.limit) + 1);
  $('recordPageInfo').textContent = page + ' / ' + pages;
  $('recordPrev').disabled = rec.offset <= 0;
  $('recordNext').disabled = rec.offset + rec.limit >= rec.total;
}
function renderRecords() {
  const tbody = $('recordBody');
  clearNode(tbody);
  const items = rec.items;
  if (!items.length) {
    setRecordMessage(rec.query ? '没有找到匹配的记录。' : '本地还没有记录。在 Hills 里播一段就会出现。');
  } else {
    for (let i = 0; i < items.length; i++) {
      const r = items[i] || {};
      const tr = node('tr');
      const label = labelOf(r);
      const tdName = node('td');
      tdName.appendChild(node('div', 'name', label.title));
      if (label.sub) tdName.appendChild(node('div', 'sub', label.sub));
      else if (r.item_id) tdName.appendChild(node('div', 'sub', 'ID: ' + r.item_id));
      tr.appendChild(tdName);
      const tdPos = node('td');
      tdPos.appendChild(node('div', 'mono', fmtTicks(r.position_ticks)));
      const total = durationTicksOf(r);
      const pos = Math.max(0, Number(r.position_ticks) || 0);
      const ratio = total > 0 ? Math.max(0, Math.min(1, pos / total)) : null;
      tdPos.appendChild(makeBar(ratio, { played: !!r.played }));
      tr.appendChild(tdPos);
      const tdStatus = node('td');
      tdStatus.appendChild(node('span', 'tag ' + (r.played ? 'ok' : ''), r.played ? '已看' : '未看'));
      tr.appendChild(tdStatus);
      const tdTime = node('td', 'mono', fmtWhen(r.received_at));
      if (r.received_at) tdTime.title = String(r.received_at);
      tr.appendChild(tdTime);
      const tdAct = node('td', 'cell-actions');
      const actions = node('div', 'row-actions');
      const playedBtn = node('button', 'ghost sm', r.played ? '标记未看' : '标记已看');
      playedBtn.type = 'button';
      playedBtn.dataset.act = 'played';
      playedBtn.dataset.idx = String(i);
      actions.appendChild(playedBtn);
      const syncBtn = node('button', 'ghost sm', '写回原生');
      syncBtn.type = 'button';
      syncBtn.dataset.act = 'native-sync';
      syncBtn.dataset.idx = String(i);
      actions.appendChild(syncBtn);
      const delBtn = node('button', 'ghost sm danger-text', '删除');
      delBtn.type = 'button';
      delBtn.dataset.act = 'delete';
      delBtn.dataset.idx = String(i);
      actions.appendChild(delBtn);
      tdAct.appendChild(actions);
      tr.appendChild(tdAct);
      tbody.appendChild(tr);
    }
  }
  const from = rec.total > 0 ? rec.offset + 1 : 0;
  const to = Math.min(rec.offset + items.length, rec.total);
  let summary = '共 ' + rec.total + ' 条';
  if (rec.query) summary += '（搜索：' + rec.query + '）';
  if (rec.total > 0) summary += ' · 当前 ' + from + '–' + to;
  $('recordSummary').textContent = summary;
  updatePager();
}
async function loadRecords() {
  if (!state.inApp) return;
  if (rec.ctrl) {
    const prev = rec.ctrl;
    rec.ctrl = null;
    prev.abort();
  }
  const seq = ++rec.seq;
  const ctrl = new AbortController();
  rec.ctrl = ctrl;
  const params = '?q=' + encodeURIComponent(rec.query) + '&limit=' + rec.limit + '&offset=' + rec.offset;
  if (!rec.items.length) setRecordMessage('正在加载记录…');
  try {
    const data = await api('/records' + params, { signal: ctrl.signal, timeout: 10000 });
    if (seq !== rec.seq || state.view !== 'records' || !state.inApp) return;
    rec.items = Array.isArray(data.items) ? data.items : [];
    rec.total = Number.isFinite(Number(data.total)) ? Math.max(0, Number(data.total)) : rec.items.length;
    if (rec.offset > 0 && rec.items.length === 0) {
      if (rec.total === 0) {
        rec.offset = 0;
        renderRecords();
        return;
      }
      rec.offset = Math.max(0, Math.floor((rec.total - 1) / rec.limit) * rec.limit);
      loadRecords();
      return;
    }
    renderRecords();
  } catch (e) {
    if (e.cancelled) return;
    if (!e.handled) {
      setRecordMessage('加载记录失败：' + (e.message || '网络异常'));
      $('recordSummary').textContent = '加载失败';
      toast('加载记录失败：' + (e.message || '网络异常'), true);
    }
  } finally {
    if (rec.ctrl === ctrl) rec.ctrl = null;
  }
}
async function onRecordAction(e) {
  const target = e.target && e.target.closest ? e.target.closest('button[data-act]') : null;
  if (!target || target.disabled) return;
  const idx = Number(target.dataset.idx);
  const r = rec.items[idx];
  if (!r) return;
  const act = target.dataset.act;
    if (act === 'played') {
      const next = !r.played;
      target.disabled = true;
      try {
      const playedBody = { played: next };
      if (r.token_hash) playedBody.token_hash = r.token_hash;
      const res = await post('/items/' + encodeURIComponent(String(r.item_id || '')) + '/played', playedBody);
      toast((next ? '已标记为已看' : '已标记为未看') + (res && res.changed != null ? '（' + res.changed + ' 条）' : ''));
      target.disabled = false;
      await loadRecords();
    } catch (err) {
      target.disabled = false;
      if (!err.handled && !err.cancelled) toast(err.message || '操作失败', true);
    }
  } else if (act === 'native-sync') {
    const body = {};
    if (r.position_ticks !== undefined && r.position_ticks !== null && Number.isFinite(Number(r.position_ticks))) body.position_ticks = Number(r.position_ticks);
    if (r.token_hash) body.token_hash = r.token_hash;
    target.disabled = true;
    try {
      const res = await post('/items/' + encodeURIComponent(String(r.item_id || '')) + '/native-sync', body);
      toast('已写回原生进度' + (res && res.changed != null ? '（' + res.changed + ' 条）' : ''));
      target.disabled = false;
      await loadRecords();
    } catch (err) {
      target.disabled = false;
      if (!err.handled && !err.cancelled) toast(err.message || '写回失败', true);
    }
  } else if (act === 'delete') {
    const label = r.title || r.file || r.item_id || '该记录';
    if (!confirm('删除本地记录「' + label + '」？删除后 Hills 下次读取会以极影视为准。')) return;
    target.disabled = true;
    try {
      await post('/records/delete', { token_hash: r.token_hash, item_id: r.item_id });
      toast('已删除本地记录');
      target.disabled = false;
      await loadRecords();
    } catch (err) {
      target.disabled = false;
      if (!err.handled && !err.cancelled) toast(err.message || '删除失败', true);
    }
  }
}

/* ---------- 工具页 ---------- */
async function runToolQuery() {
  const q = $('toolQuery').value.trim();
  if (!q) {
    $('toolOut').textContent = '先输入片名、文件名或 collection_id。';
    $('toolQuery').focus();
    return;
  }
  const btn = $('toolBtn');
  if (btn.disabled) return;
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = '查询中…';
  $('toolOut').textContent = '正在查询「' + q + '」…';
  try {
    let data;
    try {
      data = await api('/skips?q=' + encodeURIComponent(q), { timeout: 12000 });
    } catch (e) {
      if (e.handled || e.cancelled) throw e;
      data = await api('/search?q=' + encodeURIComponent(q), { timeout: 12000 });
    }
    const matches = Array.isArray(data.matches) ? data.matches : [];
    if (!matches.length) {
      $('toolOut').textContent = '没有找到匹配「' + q + '」的条目。';
      return;
    }
    const lines = [];
    for (const m of matches) {
      lines.push('片名：' + (m.title ? String(m.title) : '（无片名）'));
      lines.push('  条目 ID：' + (m.collection_id ? String(m.collection_id) : '—') + (m.video_id ? ' · 文件 ID ' + String(m.video_id) : ''));
      lines.push('  文件：' + (m.file ? String(m.file) : '—'));
      const skips = Array.isArray(m.skips) ? m.skips : null;
      lines.push('  片头片尾：' + (skips === null ? '（接口未返回）' : fmtSkips(skips)));
      lines.push('');
    }
    $('toolOut').textContent = '找到 ' + matches.length + ' 个条目（查询：' + q + '）\n\n' + lines.join('\n').replace(/\s+$/, '');
  } catch (e) {
    if (!e.handled && !e.cancelled) {
      $('toolOut').textContent = '查询失败：' + (e.message || '网络异常');
      toast('查询失败：' + (e.message || '网络异常'), true);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}
/* ---------- 日志页 ---------- */
function startLogPolling(loadNow) {
  if (state.timers.logs) {
    clearInterval(state.timers.logs);
    state.timers.logs = null;
  }
  if (!state.inApp || state.view !== 'logs' || !state.logAuto || document.hidden) return;
  if (loadNow !== false) loadLogs(true);
  state.timers.logs = setInterval(() => { if (!document.hidden) loadLogs(false); }, 3000);
}
async function loadLogs(manual) {
  if (!state.inApp || state.view !== 'logs') return;
  if (state.logsCtrl) return;
  const ctrl = new AbortController();
  state.logsCtrl = ctrl;
  try {
    const data = await api('/logs?limit=200', { signal: ctrl.signal, timeout: 8000 });
    if (state.view !== 'logs' || !state.inApp) return;
    const pre = $('logOut');
    const lines = Array.isArray(data.lines) ? data.lines.map((x) => String(x)) : [];
    const nearBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 48;
    pre.textContent = lines.length ? lines.join('\n') : '（暂无日志）';
    if (nearBottom) pre.scrollTop = pre.scrollHeight;
    $('logUpdated').textContent = '更新于 ' + fmtClock(new Date());
  } catch (e) {
    if (e.cancelled) return;
    if (!e.handled) {
      $('logUpdated').textContent = '刷新失败：' + (e.message || '网络异常');
      const now = Date.now();
      if (manual || now - state.lastLogErrAt > 10000) {
        state.lastLogErrAt = now;
        toast('日志刷新失败：' + (e.message || '网络异常'), true);
      }
    }
  } finally {
    if (state.logsCtrl === ctrl) state.logsCtrl = null;
  }
}

/* ---------- 事件绑定与启动 ---------- */
function bindSettings() {
  for (const id of SETTING_FIELDS) {
    const input = $(id);
    if (!input) continue;
    const onEdit = () => {
      if (VALIDATED_FIELDS.indexOf(id) !== -1) setFieldError(id, '');
      if (id === 'upstream_url') setResult('testResult', '', '');
      updateDirty();
    };
    input.addEventListener('input', onEdit);
    input.addEventListener('change', onEdit);
  }
  $('saveBtn').addEventListener('click', saveSettings);
  $('discardBtn').addEventListener('click', discardSettings);
  $('testBtn').addEventListener('click', testUpstream);
  $('pwdBtn').addEventListener('click', changePassword);
  $('exportBtn').addEventListener('click', () => downloadFile('/export', 'bridge.env', 'text/plain'));
  $('backupBtn').addEventListener('click', () => downloadFile('/backup', 'progress.db', 'application/octet-stream'));
  for (const id of ['oldPwd', 'newPwd']) {
    $(id).addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        changePassword();
      }
    });
  }
}
function bindRecords() {
  $('recordSearchForm').addEventListener('submit', (e) => {
    e.preventDefault();
    rec.query = $('recordQuery').value.trim();
    rec.offset = 0;
    loadRecords();
  });
  $('recordClear').addEventListener('click', () => {
    $('recordQuery').value = '';
    rec.query = '';
    rec.offset = 0;
    loadRecords();
  });
  $('recordLimit').addEventListener('change', () => {
    rec.limit = Number($('recordLimit').value) === 50 ? 50 : 20;
    rec.offset = 0;
    loadRecords();
  });
  $('recordPrev').addEventListener('click', () => {
    if (rec.offset <= 0) return;
    rec.offset = Math.max(0, rec.offset - rec.limit);
    loadRecords();
  });
  $('recordNext').addEventListener('click', () => {
    if (rec.offset + rec.limit >= rec.total) return;
    rec.offset += rec.limit;
    loadRecords();
  });
  $('recordBody').addEventListener('click', onRecordAction);
}
function bindTools() {
  $('toolForm').addEventListener('submit', (e) => {
    e.preventDefault();
    runToolQuery();
  });
  $('resetBtn').addEventListener('click', resetSettings);
  $('pruneBtn').addEventListener('click', runPrune);
}
function bindLogs() {
  $('logRefresh').addEventListener('click', () => loadLogs(true));
  $('logAuto').addEventListener('change', () => {
    state.logAuto = $('logAuto').checked;
    if (!state.inApp || state.view !== 'logs') return;
    if (state.logAuto) {
      if (!document.hidden) startLogPolling(true);
    } else if (state.timers.logs) {
      clearInterval(state.timers.logs);
      state.timers.logs = null;
    }
  });
}
function bindGlobalEvents() {
  $('themeBtn').addEventListener('click', toggleTheme);
  $('authForm').addEventListener('submit', submitAuth);
  $('blockedRetry').addEventListener('click', () => location.reload());
  $('logoutBtn').addEventListener('click', doLogout);
  for (const link of document.querySelectorAll('.side a[data-view]')) {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      switchView(link.dataset.view);
    });
  }
  window.addEventListener('beforeunload', (e) => {
    if (state.inApp && state.dirty) {
      e.preventDefault();
      e.returnValue = '';
      return '';
    }
  });
  document.addEventListener('visibilitychange', () => {
    if (!state.inApp) return;
    if (document.hidden) {
      stopStatusPolling();
      stopLogPolling();
    } else if (state.view === 'overview') {
      startStatusPolling();
    } else if (state.view === 'logs') {
      if (state.logAuto) startLogPolling(true);
      else loadLogs(true);
    }
  });
  bindSettings();
  bindRecords();
  bindTools();
  bindLogs();
}

initTheme();
bindGlobalEvents();
boot();
</script>
</body>
</html>
"""
