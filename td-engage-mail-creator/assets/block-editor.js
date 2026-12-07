// ブロック型エディタの画面の動き。block-editor.html に埋め込まれる（DATA・lintMail・blocks.mjs の関数を使う）。
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var clone = function (v) { return JSON.parse(JSON.stringify(v)); };
  var S = { design: clone(DATA.design), subject: DATA.content.subject || "", preheader: DATA.content.preheader || "", sel: null, hist: [], fut: [] };
  var initialKey = snapshotKey();
  var storeKey = "engage-mail-edit:" + DATA.slug + ":" + DATA.baseSha;
  var typingTimer = null;
  var root = null;
  var ICON = { header: "b-header", heading: "b-heading", text: "b-text", image: "b-image", button: "b-button", divider: "b-divider", spacer: "b-spacer", products: "b-products", coupon: "b-coupon", footer: "b-footer", html: "b-html" };

  function snapshotKey() { return JSON.stringify([S.design, S.subject, S.preheader]); }
  function svg(id, label) { return '<svg class="i"' + (label ? "" : ' aria-hidden="true"') + '><use href="#' + id + '"/></svg>'; }
  // 知らない種類のブロック（AI が design.json に書き間違えた等）でも画面が止まらないようにする
  function defOf(b) { return blockDef(b.type) || { label: "不明なブロック（" + b.type + "）", fields: [] }; }
  function blockById(id) { return S.design.blocks.find(function (b) { return b.id === id; }) || null; }
  function indexOf(id) { return S.design.blocks.findIndex(function (b) { return b.id === id; }); }
  function newId() {
    var n = S.design.blocks.length + 1;
    while (blockById("b" + n)) n += 1;
    return "b" + n;
  }

  // ---- 履歴（元に戻す・やり直す）----
  // 入力中の連続した変更は 1 回分にまとめる（元に戻す・やり直す・他の操作でまとめを終える）
  function remember(coalesce) {
    if (coalesce && typingTimer) { clearTimeout(typingTimer); typingTimer = setTimeout(endTyping, 800); return; }
    if (!coalesce) endTyping();
    S.hist.push(snapshotKey()); S.fut = [];
    if (S.hist.length > 200) S.hist.shift();
    if (coalesce) typingTimer = setTimeout(endTyping, 800);
  }
  function endTyping() { if (typingTimer) clearTimeout(typingTimer); typingTimer = null; }
  function restore(key) {
    var v = JSON.parse(key);
    S.design = v[0]; S.subject = v[1]; S.preheader = v[2];
    if (S.sel && !blockById(S.sel)) S.sel = null;
    $("subject").value = S.subject; $("preheader").value = S.preheader;
    renderAll();
  }
  function undo() { endTyping(); if (!S.hist.length) return; S.fut.push(snapshotKey()); restore(S.hist.pop()); }
  function redo() { endTyping(); if (!S.fut.length) return; S.hist.push(snapshotKey()); restore(S.fut.pop()); }

  // ---- 本文と保存ファイル ----
  function content() {
    var c = contentFromDesign(S.design, S.subject);
    return { subject: S.subject, preheader: S.preheader === "" ? null : S.preheader, html: c.html, plaintext: c.plaintext };
  }
  function packageText() {
    var c = content();
    return JSON.stringify({
      format: "engage-mail-edit/1", mode: "blocks", slug: DATA.slug, workspace: DATA.workspace, templateName: DATA.templateName,
      baseSha: DATA.baseSha, savedAt: new Date().toISOString(), contentSum: contentSum(c), design: S.design, content: c
    }, null, 2);
  }
  // 「コピー」と「保存用テキスト」は先頭に依頼文を付ける（貼って送るだけで取り込みと反映計画の依頼になる）。取り込み側は最初の { から読む
  var REQUEST_LINE = "この内容を取り込んで、反映計画の表を出して";
  function pasteText() { return REQUEST_LINE + "\n\n" + packageText(); }
  function isDirty() { return snapshotKey() !== initialKey; }

  // ---- 描画 ----
  function renderAll() { renderCanvas(); renderPanel(); refreshStatus(); }
  function refreshStatus() {
    var dirty = isDirty();
    $("state").textContent = dirty ? "開いた時から変更あり" : "変更なし";
    $("state").className = "state" + (dirty ? " dirty" : "");
    $("btn-undo").disabled = !S.hist.length; $("btn-redo").disabled = !S.fut.length;
    var c = content();
    renderChecks(lintDesign(S.design).concat(lintMail(c)));
    // 一度でも操作した後は、今の状態を残す（取り消して元に戻ったら、残した内容を消す）
    try {
      if (dirty) localStorage.setItem(storeKey, snapshotKey());
      else if (S.hist.length || S.fut.length) localStorage.removeItem(storeKey);
    } catch (e) { $("nostore").hidden = false; }
  }
  function renderChecks(list) {
    var ul = $("checks"); ul.textContent = "";
    var label = { error: "要修正", warn: "注意", info: "参考" };
    if (!list.length) list = [{ level: "ok", text: "問題は見つかりませんでした。" }];
    list.forEach(function (c) {
      var li = document.createElement("li"); li.className = c.level;
      li.innerHTML = svg(c.level === "ok" ? "i-check" : "i-alert");
      var s = document.createElement("span"); s.textContent = (label[c.level] ? label[c.level] + ": " : "") + c.text;
      li.appendChild(s); ul.appendChild(li);
    });
  }
  var CANVAS_CSS = ".blk{position:relative;outline:1px dashed transparent;cursor:pointer}"
    + ".blk:hover{outline-color:#9db8f0}.blk.sel{outline:2px solid #1a5cd6;z-index:1}"
    + ".blk.drop-before{box-shadow:0 -3px 0 #1a5cd6}.blk.drop-after{box-shadow:0 3px 0 #1a5cd6}"
    + ".tag{position:absolute;left:0;top:-20px;background:#1a5cd6;color:#fff;font:11px/18px sans-serif;padding:0 6px;border-radius:3px 3px 0 0;display:none}"
    + ".blk.sel .tag{display:block}.empty{padding:40px;text-align:center;color:#5b6472;font:13px sans-serif;border:2px dashed #b9bec7}";
  function rowOf(b, st) {
    if (blockDef(b.type)) return renderBlockRow(b, st);
    return '<tr><td style="padding:12px 16px;background:#fdecea;color:#b42318;font:13px sans-serif;">' + escText(defOf(b).label) + ": 使えない種類です。選んで削除してください。</td></tr>";
  }
  function renderCanvas() {
    var st = settingsOf(S.design);
    var html = S.design.blocks.map(function (b) {
      var cls = "blk" + (b.id === S.sel ? " sel" : "");
      return '<div class="' + cls + '" draggable="true" data-id="' + escText(b.id) + '"><span class="tag">' + escText(defOf(b).label) + "</span>"
        + '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="width:100%"><tbody>' + rowOf(b, st) + "</tbody></table></div>";
    }).join("");
    if (!S.design.blocks.length) html = '<div class="empty">左の一覧からブロックを追加してください。</div>';
    root.innerHTML = "<style>" + CANVAS_CSS + '</style><div style="background:' + st.contentBg + ';">' + sanitize(html) + "</div>";
    $("scroll").style.background = st.bg;
  }

  // 画面に出す前に、HTML ブロックの自由記述に入りうる実行可能な部分を除く（送る HTML は変えない）
  function sanitize(html) {
    var doc = new DOMParser().parseFromString("<body>" + html + "</body>", "text/html");
    doc.querySelectorAll("script,iframe,object,embed,link,meta,base,form,frame,frameset").forEach(function (n) { n.remove(); });
    doc.querySelectorAll("*").forEach(function (el) {
      Array.prototype.slice.call(el.attributes).forEach(function (a) {
        if (/^on/i.test(a.name) || /^(javascript|vbscript|data):/i.test(a.value.replace(/[\s\u0000-\u001f]+/g, "")) || a.name === "srcdoc") el.removeAttribute(a.name);
      });
    });
    return doc.body.innerHTML;
  }

  // ---- 入力欄 ----
  function fieldWrap(label, input, kind) {
    var w = document.createElement("label"); w.className = "field" + (kind === "check" ? " check" : "");
    if (kind === "check") { w.appendChild(input); w.appendChild(document.createTextNode(label)); return w; }
    w.appendChild(document.createTextNode(label)); w.appendChild(input); return w;
  }
  function makeInput(kind, value, opts, onChange) {
    var el;
    if (kind === "textarea" || kind === "code") { el = document.createElement("textarea"); if (kind === "code") el.className = "code"; el.spellcheck = false; }
    else if (kind === "select") {
      el = document.createElement("select");
      opts.forEach(function (o) { var op = document.createElement("option"); op.value = o[0]; op.textContent = o[1]; el.appendChild(op); });
    } else { el = document.createElement("input"); el.type = kind === "number" ? "number" : kind === "check" ? "checkbox" : "text"; }
    if (kind === "check") el.checked = !!value; else el.value = value == null ? "" : String(value);
    if (kind === "url") el.placeholder = "https://";
    el.addEventListener(kind === "select" || kind === "check" ? "change" : "input", function () {
      onChange(kind === "check" ? el.checked : kind === "number" ? (el.value === "" ? "" : Number(el.value)) : el.value);
    });
    if (kind === "color") return colorInput(el, value, onChange);
    return el;
  }
  function colorInput(text, value, onChange) {
    var wrap = document.createElement("div"); wrap.className = "colorrow";
    var pick = document.createElement("input"); pick.type = "color";
    pick.value = /^#[0-9a-f]{6}$/i.test(value || "") ? value : "#ffffff";
    text.placeholder = "空欄で既定の色";
    pick.addEventListener("input", function () { text.value = pick.value; onChange(pick.value); });
    wrap.appendChild(pick); wrap.appendChild(text); return wrap;
  }
  function setProp(target, key, v) { remember(true); target[key] = v; renderCanvas(); refreshStatus(); }

  function renderPanel() {
    var p = $("panel"); p.textContent = "";
    var b = S.sel ? blockById(S.sel) : null;
    if (!b) return renderSettings(p);
    var h = document.createElement("h2"); h.textContent = defOf(b).label + " ブロック"; p.appendChild(h);
    p.appendChild(blockActions(b));
    defOf(b).fields.forEach(function (f) {
      if (f[2] === "items") { p.appendChild(itemsEditor(b, f)); return; }
      p.appendChild(fieldWrap(f[1], makeInput(f[2], b[f[0]], f[3], function (v) { setProp(b, f[0], v); }), f[2]));
    });
  }
  function blockActions(b) {
    var box = document.createElement("div"); box.className = "actions";
    [["上へ", "i-up", function () { move(b.id, -1); }], ["下へ", "i-down", function () { move(b.id, 1); }],
      ["複製", "i-copy", function () { duplicate(b.id); }], ["削除", "i-trash", function () { removeBlock(b.id); }]].forEach(function (a) {
      var btn = document.createElement("button"); btn.type = "button"; btn.innerHTML = svg(a[1]) + a[0];
      if (a[0] === "削除") btn.className = "danger";
      btn.onclick = a[2]; box.appendChild(btn);
    });
    return box;
  }
  function itemsEditor(b, f) {
    var box = document.createElement("div"); box.className = "items";
    (b.items || []).forEach(function (it, i) {
      var card = document.createElement("div"); card.className = "item";
      var head = document.createElement("div"); head.className = "row";
      head.innerHTML = "<span>" + (i + 1) + " 個目</span>";
      [["上へ", "i-up", -1], ["下へ", "i-down", 1], ["削除", "i-trash", 0]].forEach(function (a) {
        var btn = document.createElement("button"); btn.type = "button"; btn.className = "icon"; btn.title = a[0];
        btn.setAttribute("aria-label", (i + 1) + " 個目を" + a[0]); btn.innerHTML = svg(a[1]);
        btn.onclick = function () { editItems(b, i, a[2]); }; head.appendChild(btn);
      });
      card.appendChild(head);
      f[3].forEach(function (sf) { card.appendChild(fieldWrap(sf[1], makeInput(sf[2], it[sf[0]], null, function (v) { setProp(it, sf[0], v); }), sf[2])); });
      box.appendChild(card);
    });
    var add = document.createElement("button"); add.type = "button"; add.innerHTML = svg("i-plus") + "商品を追加";
    add.onclick = function () { editItems(b, -1, "add"); }; box.appendChild(add);
    if ((b.items || []).length >= MAX_ITEMS) { add.disabled = true; add.title = "商品は " + MAX_ITEMS + " 個までです"; }
    return box;
  }
  function editItems(b, i, op) {
    remember(false);
    var items = b.items = (b.items || []).slice();
    if (op === "add") items.push(clone(BLOCKS.products.defaults.items[0]));
    else if (op === 0) items.splice(i, 1);
    else if (items[i + op]) { var t = items[i]; items[i] = items[i + op]; items[i + op] = t; }
    renderAll();
  }
  function renderSettings(p) {
    var h = document.createElement("h2"); h.textContent = "全体の設定"; p.appendChild(h);
    var s = S.design.settings = S.design.settings || {};
    [["bg", "外側の背景色", "color"], ["contentBg", "本文の背景色", "color"], ["text", "文字色", "color"], ["accent", "アクセント色（ボタン・リンク）", "color"],
      ["font", "書体", "select", [["gothic", "ゴシック"], ["mincho", "明朝"]]]].forEach(function (f) {
      p.appendChild(fieldWrap(f[1], makeInput(f[2], s[f[0]], f[3], function (v) { setProp(s, f[0], v); }), f[2]));
    });
    var note = document.createElement("p"); note.className = "empty";
    note.textContent = "ブロックをクリックすると、そのブロックの設定がここに出ます。"; p.appendChild(note);
  }

  // ---- ブロックの操作 ----
  // 縦に並べた狭い表示では設定の欄がプレビューの下にあるので、ブロックを選んだらそこへ移る（外側のページは動かさない）
  function showPanel() {
    if (window.matchMedia && window.matchMedia("(max-width: 760px)").matches) window.scrollTo({ top: $("panel").offsetTop });
  }
  function insertBlock(type, at) {
    remember(false);
    var b = newBlock(type, newId());
    var bl = S.design.blocks, last = bl.length && bl[bl.length - 1].type === "footer";
    // 選んでいるブロックの後ろ。選んでいなければ末尾（フッターがあればその前）
    var i = at == null ? (S.sel ? indexOf(S.sel) + 1 : bl.length - (last && type !== "footer" ? 1 : 0)) : at;
    S.design.blocks.splice(i, 0, b); S.sel = b.id; renderAll(); showPanel();
  }
  function move(id, d) {
    var i = indexOf(id), j = i + d, bl = S.design.blocks;
    if (j < 0 || j >= bl.length) return;
    remember(false); var t = bl[i]; bl[i] = bl[j]; bl[j] = t; renderAll();
  }
  function moveTo(id, at) {
    var bl = S.design.blocks, i = indexOf(id);
    if (i < 0) return;
    remember(false); var b = bl.splice(i, 1)[0]; bl.splice(at > i ? at - 1 : at, 0, b); renderAll();
  }
  function duplicate(id) {
    remember(false);
    var i = indexOf(id), b = clone(S.design.blocks[i]); b.id = newId();
    S.design.blocks.splice(i + 1, 0, b); S.sel = b.id; renderAll(); showPanel();
  }
  function removeBlock(id) {
    remember(false);
    S.design.blocks.splice(indexOf(id), 1); S.sel = null; renderAll();
  }

  // ---- キャンバスの操作（クリック・ドラッグ）----
  function dropTarget(e) {
    var el = e.target.closest ? e.target.closest(".blk") : null;
    if (!el) return { at: S.design.blocks.length, el: null };
    var r = el.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2, i = indexOf(el.dataset.id);
    return { at: after ? i + 1 : i, el: el, after: after };
  }
  function clearDrop() { root.querySelectorAll(".drop-before,.drop-after").forEach(function (n) { n.classList.remove("drop-before", "drop-after"); }); }
  function bindCanvas() {
    root.addEventListener("click", function (e) {
      e.preventDefault();
      var el = e.target.closest ? e.target.closest(".blk") : null;
      var next = el ? el.dataset.id : null;
      if (next !== S.sel) $("panel").scrollTop = 0;
      S.sel = next; renderCanvas(); renderPanel();
      if (next) showPanel();
    });
    root.addEventListener("dragstart", function (e) {
      var el = e.target.closest ? e.target.closest(".blk") : null;
      if (el) e.dataTransfer.setData("text/x-move", el.dataset.id);
    });
    root.addEventListener("dragover", function (e) {
      e.preventDefault(); clearDrop();
      var t = dropTarget(e); if (t.el) t.el.classList.add(t.after ? "drop-after" : "drop-before");
    });
    root.addEventListener("dragleave", clearDrop);
    root.addEventListener("drop", function (e) {
      e.preventDefault(); clearDrop();
      var t = dropTarget(e), mv = e.dataTransfer.getData("text/x-move"), nw = e.dataTransfer.getData("text/x-new");
      if (mv) moveTo(mv, t.at); else if (nw && blockDef(nw)) insertBlock(nw, t.at);
    });
  }
  function buildPalette() {
    Object.keys(BLOCKS).forEach(function (type) {
      var btn = document.createElement("button"); btn.type = "button"; btn.draggable = true;
      btn.innerHTML = svg(ICON[type]) + BLOCKS[type].label;
      btn.onclick = function () { insertBlock(type); };
      btn.addEventListener("dragstart", function (e) { e.dataTransfer.setData("text/x-new", type); });
      $("palette").appendChild(btn);
    });
  }

  // ---- ダイアログ・保存 ----
  function openDlg(d) { if (d.showModal) d.showModal(); else d.setAttribute("open", ""); }
  function closeDlg(d) { if (d.close) d.close(); else d.removeAttribute("open"); }
  function ask(text, onYes) {
    $("ask-text").textContent = text;
    $("ask-yes").onclick = function () { closeDlg($("ask")); onYes(); };
    $("ask-no").onclick = function () { closeDlg($("ask")); };
    openDlg($("ask"));
  }
  function toast(msg) {
    var t = $("toast"); t.textContent = msg; t.classList.add("on");
    setTimeout(function () { t.classList.remove("on"); }, 6000);
  }
  function errors() { return lintDesign(S.design).concat(lintMail(content())).filter(function (c) { return c.level === "error"; }); }
  function download(force) {
    if (IN_PREVIEW) { toast(PREVIEW_DL_MSG); return; }
    var n = errors().length;
    if (n && !force) { ask("要修正のチェックが " + n + " 件あります（このままでは push の前の確認で止まります）。このまま保存ファイルを作りますか？", function () { download(true); }); return; }
    var name = DATA.slug + ".mail.json";
    var a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([packageText()], { type: "application/json" })); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 5000);
    toast(name + " のダウンロードを始めました。作業フォルダに置いて、チャットで「" + DATA.templateName + " を取り込んで、反映計画の表を出して」と送ってください。見当たらないときは「push 用にコピー」を使ってください。");
  }
  // AI Studio のファイル表示（sandbox の srcdoc iframe）ではダウンロードが禁止されている（12/6 実機で確認）。「コピー」を主にする
  var IN_PREVIEW = (function () { try { return location.href === "about:srcdoc"; } catch (e) { return true; } })();
  var PREVIEW_DL_MSG = "この画面ではダウンロードできません（AI Studio の表示）。「push 用にコピー」を押してチャットに貼り、そのまま送ってください。";
  function adaptToPreview() {
    if (IN_PREVIEW) $("alt-note").textContent = "「push 用にコピー」が効かないときは「保存用テキスト」から手でコピーしてください。この画面ではダウンロードできません。";
  }
  function copyText(force) {
    var n = errors().length;
    if (n && force !== true) { ask("要修正のチェックが " + n + " 件あります（このまま送ると push の前の確認で止まります）。このままコピーしますか？", function () { copyText(true); }); return; }
    var text = pasteText();
    var fallback = function () {
      var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
      var ok = false; try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove(); return ok;
    };
    var done = function (ok) { toast(ok ? "コピーしました。チャットの入力欄に貼って、そのまま送ってください（取り込みの依頼文も入っています）。" : "コピーできませんでした。「保存用テキスト」の欄を全部選んでコピーし、チャットに貼って送ってください。"); if (!ok) showPackage(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallback()); });
    else done(fallback());
  }
  function showPackage() { $("dlg-text").value = pasteText(); openDlg($("dlg")); $("dlg-text").select(); }
  function showPlain() {
    var manual = typeof S.design.settings.plaintext === "string";
    $("plain-manual").checked = manual;
    $("plain-text").readOnly = !manual;
    $("plain-text").value = manual ? S.design.settings.plaintext : designToText(S.design);
    openDlg($("dlg-plain"));
  }
  function bindPlain() {
    $("plain-manual").onchange = function () {
      remember(false);
      S.design.settings.plaintext = $("plain-manual").checked ? $("plain-text").value : null;
      showPlain(); refreshStatus();
    };
    $("plain-text").addEventListener("input", function () { if ($("plain-manual").checked) { remember(true); S.design.settings.plaintext = $("plain-text").value; refreshStatus(); } });
    $("plain-close").onclick = function () { closeDlg($("dlg-plain")); };
  }

  // ---- 起動 ----
  function bindTop() {
    $("subject").value = S.subject; $("preheader").value = S.preheader;
    $("subject").addEventListener("input", function () { remember(true); S.subject = $("subject").value; refreshStatus(); });
    $("preheader").addEventListener("input", function () { remember(true); S.preheader = $("preheader").value; refreshStatus(); });
    $("btn-undo").onclick = undo; $("btn-redo").onclick = redo;
    $("btn-settings").onclick = function () { S.sel = null; renderCanvas(); renderPanel(); };
    $("btn-dl").onclick = function () { download(false); };
    $("btn-copy").onclick = copyText; $("btn-show").onclick = showPackage; $("btn-text").onclick = showPlain;
    $("btn-html").onclick = function () { $("html-text").value = content().html; openDlg($("dlg-html")); };
    $("dlg-close").onclick = function () { closeDlg($("dlg")); };
    $("html-close").onclick = function () { closeDlg($("dlg-html")); };
    $("pv-pc").onclick = function () { setWidth(false); }; $("pv-sp").onclick = function () { setWidth(true); };
    document.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", function (e) { if (isDirty()) { e.preventDefault(); e.returnValue = ""; } });
  }
  function onKey(e) {
    var typing = /INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "");
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !typing) { e.preventDefault(); if (e.shiftKey) redo(); else undo(); }
    if ((e.key === "Delete" || e.key === "Backspace") && S.sel && !typing && !document.querySelector("dialog[open]")) { e.preventDefault(); removeBlock(S.sel); }
  }
  function setWidth(sp) {
    $("canvas").style.width = sp ? "375px" : "600px";
    $("pv-pc").setAttribute("aria-pressed", String(!sp)); $("pv-sp").setAttribute("aria-pressed", String(sp));
  }
  function offerRestore() {
    var saved = null;
    try { saved = localStorage.getItem(storeKey); } catch (e) { $("nostore").hidden = false; return; }
    if (!saved || saved === initialKey) return;
    try { var v = JSON.parse(saved); if (!Array.isArray(v) || v.length !== 3 || !v[0] || !Array.isArray(v[0].blocks)) throw new Error("bad"); } catch (e) { return; }
    $("restore").classList.add("on");
    $("btn-restore").onclick = function () { remember(false); restore(saved); $("restore").classList.remove("on"); };
    $("btn-discard").onclick = function () { try { localStorage.removeItem(storeKey); } catch (e) { /* 何もしない */ } $("restore").classList.remove("on"); };
  }
  function init() {
    S.design.settings = S.design.settings || {};
    document.title = "メール編集: " + DATA.templateName;
    $("title").textContent = DATA.templateName;
    $("ws").textContent = "ワークスペース: " + DATA.workspace;
    $("kind").textContent = DATA.isNew ? "新規テンプレート" : "既存テンプレート";
    $("hint-name").textContent = DATA.templateName + " ";
    root = $("canvas").attachShadow({ mode: "open" });
    buildPalette(); bindCanvas(); bindTop(); bindPlain();
    renderAll(); offerRestore(); adaptToPreview();
  }
  init();
})();
