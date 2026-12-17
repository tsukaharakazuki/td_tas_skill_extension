// ブロック型エディタの画面の動き。block-editor.html に埋め込まれる（DATA・lintMail・blocks.mjs の関数を使う）。
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var clone = function (v) { return JSON.parse(JSON.stringify(v)); };
  var S = { design: clone(DATA.design), subject: DATA.content.subject || "", preheader: DATA.content.preheader || "", sel: null, hist: [], fut: [], sp: false, editing: null };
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
    finishEdit();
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
  // intent: "push"（取り込んで反映計画まで）/ "save"（下書きとして保存するだけ）。どちらも承認ではない
  function packageText(intent) {
    var c = content();
    return JSON.stringify({
      format: "engage-mail-edit/1", mode: "blocks", slug: DATA.slug, workspace: DATA.workspace, templateName: DATA.templateName,
      editorId: DATA.editorId || null, intent: intent || "push", renderer: RENDERER,
      baseSha: DATA.baseSha, savedAt: new Date().toISOString(), contentSum: contentSum(c), design: S.design, content: c
    }, null, 2);
  }
  // 「コピー」と「保存用テキスト」は先頭に依頼文を付ける（貼って送るだけで取り込みと反映計画の依頼になる）。取り込み側は最初の { から読む
  var REQUEST_LINE = "この内容を取り込んで、反映計画の表を出して";
  var SAVE_LINE = "この内容を下書きに保存して（plan・push はしない）。エディタID: " + (DATA.editorId || "-");
  function pasteText(intent) { return (intent === "save" ? SAVE_LINE : REQUEST_LINE) + "\n\n" + packageText(intent); }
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
    + ".blk.sel .tag{display:block}.empty{padding:40px;text-align:center;color:#5b6472;font:13px sans-serif;border:2px dashed #b9bec7}"
    + ".blk.sel .ed{cursor:text;outline:1px dashed rgba(26,92,214,.45);outline-offset:2px}.blk.sel .ed:hover{outline-color:#1a5cd6;background-image:linear-gradient(rgba(26,92,214,.06),rgba(26,92,214,.06))}"
    + ".ed[contenteditable]{outline:2px solid #1a5cd6!important;outline-offset:2px;cursor:text;background-image:none!important;white-space:pre-wrap}"
    + ".ed[data-raw]{font:13px/1.7 Menlo,Consolas,monospace}";
  function rowOf(b, st) {
    if (blockDef(b.type)) return renderBlockRow(b, st);
    return '<tr><td style="padding:12px 16px;background:#fdecea;color:#b42318;font:13px sans-serif;">' + escText(defOf(b).label) + ": 使えない種類です。選んで削除してください。</td></tr>";
  }
  function blockInner(b, st) {
    return '<span class="tag">' + escText(defOf(b).label) + "</span>"
      + '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="width:100%"><tbody>' + rowOf(b, st) + "</tbody></table>";
  }
  function blockEl(id) { return root.querySelector('.blk[data-id="' + cssEsc(id) + '"]'); }
  // 1 ブロックだけ描き直す。直し終えるたびに全部を描き直すと、押した先の要素が入れ替わってクリックが効かなくなるため
  function redrawBlock(id) {
    var el = blockEl(id), b = blockById(id);
    if (!el || !b) { renderCanvas(); return; }
    el.innerHTML = sanitize(blockInner(b, settingsOf(S.design)));
    markEditable();
  }
  function renderCanvas() {
    finishEdit();
    var st = settingsOf(S.design);
    var html = S.design.blocks.map(function (b) {
      var cls = "blk" + (b.id === S.sel ? " sel" : "");
      return '<div class="' + cls + '" draggable="true" data-id="' + escText(b.id) + '">' + blockInner(b, st) + "</div>";
    }).join("");
    if (!S.design.blocks.length) html = '<div class="empty">左の一覧からブロックを追加してください。</div>';
    // スマホ表示では、送るメールの @media と同じ指定（余白を詰めるなど）をそのまま効かせる
    root.innerHTML = "<style>" + CANVAS_CSS + (S.sp ? MOBILE_CSS : "") + '</style><div style="background:' + st.contentBg + ';">' + sanitize(html) + "</div>";
    $("scroll").style.background = st.bg;
    markEditable();
  }

  // ---- プレビュー上でそのまま文字を直す ----
  // 選んだブロックの文字（点線で囲まれた所）をクリックすると、その場で書き換えられる（押した位置にカーソルが入る）。
  // 文章は Enter で段落、Shift+Enter で改行。1 行の項目は Enter で確定。Esc で取り消し。既存の太字・リンクは記法（**…**・[…](…)）で保たれる
  // 直した内容は、右の欄と同じ記法（**太字**、[文言](URL)、空行で段落）に戻して設計データに入れる。
  // 見た目が変わらなければ設計データも変えない。記法に戻すと中身が変わる文字は、記法のまま直す
  function editTargets(b, el) {
    var t = [];
    var add = function (node, obj, key, kind) { if (node) t.push({ el: node, blk: el, obj: obj, key: key, kind: kind }); };
    var td = el.querySelector("td");
    if (b.type === "heading") add(el.querySelector("h1,h2"), b, "text", "inline");
    else if (b.type === "text") add(td, b, "text", "para");
    else if (b.type === "button") add(el.querySelector("a"), b, "label", "line");
    else if (b.type === "header" && !b.logoUrl) add(td && td.querySelector("div"), b, "text", "line");
    else if (b.type === "coupon") {
      var divs = el.querySelectorAll("td[align=center] > div");
      add(divs[0], b, "title", "line"); add(divs[1], b, "code", "line"); if (b.note) add(divs[2], b, "note", "inline");
    } else if (b.type === "products") {
      var cells = el.querySelectorAll("td[valign=top]");
      (b.items || []).forEach(function (it, i) {
        var cell = cells[i]; if (!cell) return;
        var kids = Array.prototype.filter.call(cell.children, function (n) { return n.tagName === "DIV"; });
        var keys = [];
        // productCell と同じ表示順（商品名 → 価格 → リンク文言）で対応付ける
        keys.push("title");
        if (it.price) keys.push("price");
        if (it.href && it.label) keys.push("label");
        keys.forEach(function (k, j) { var n = kids[j]; if (n) add(k === "label" ? n.querySelector("a") : n, it, k, "line"); });
      });
    }
    return t;
  }
  function markEditable() {
    if (!S.sel) return;
    var el = blockEl(S.sel), b = blockById(S.sel);
    if (!el || !b) return;
    editTargets(b, el).forEach(function (t) { t.el.classList.add("ed"); t.el.title = "クリックでこの場で直せます"; t.el._target = t; });
  }
  function cssEsc(v) { return String(v).replace(/["\\]/g, "\\$&"); }
  // 直した DOM を記法の文字に戻す（line は記法を付けずに文字だけ）
  function toMarkup(node, kind) {
    var out = "", gap = false, brs = 0, parts = collectParts(node, false, null, []);
    (kind === "line" ? parts : joinLinks(parts)).forEach(function (p) {
      // 段落の終わりの改行は、ブラウザが置いた目印なので数えない
      if (p.gap) { gap = true; brs = 0; return; }
      if (p.br) { brs += 1; return; }
      if (gap && out) out += kind === "para" ? "\n\n" : "\n";
      out += "\n".repeat(brs) + (kind === "line" ? p.s : p.link ? linkMarkup(p) : boldMarkup(p));
      gap = false; brs = 0;
    });
    return out;
  }
  // 差し込みの外だけを書き換える
  function outsideLiquid(s, fn) { return s.split(LIQUID).map(function (p, i) { return i % 2 ? p : fn(p); }).join(""); }
  // DOM を、文字（太字・リンクの印つき）・改行・段落の区切りの並びにする
  function collectParts(node, bold, link, out) {
    node.childNodes.forEach(function (n) {
      if (n.nodeType === 3) {
        var last = out[out.length - 1], mark = (bold ? "1" : "0").repeat(n.nodeValue.length);
        if (last && last.s && last.link === link) { last.s += n.nodeValue; last.marks += mark; }
        else if (n.nodeValue) out.push({ s: n.nodeValue, marks: mark, link: link });
        return;
      }
      if (n.nodeType !== 1) return;
      var tag = n.tagName, gap = tag === "P" || tag === "DIV";
      if (tag === "BR") { out.push({ br: true }); return; }
      if (gap) out.push({ gap: true });
      collectParts(n, bold || tag === "STRONG" || tag === "B", tag === "A" && n.getAttribute("href") ? n : link, out);
      if (gap) out.push({ gap: true });
    });
    return out;
  }
  // 太字の記法は行をまたげず、中に * も書けない。差し込みの外の改行で分けて 1 行ずつ付け、* を含む行は文字だけにする
  function boldLines(s) {
    var lines = [""], plain = [""];
    s.split(LIQUID).forEach(function (p, i) {
      (i % 2 ? [p] : p.split("\n")).forEach(function (x, j) {
        if (j) { lines.push(""); plain.push(""); }
        lines[lines.length - 1] += x; if (!(i % 2)) plain[plain.length - 1] += x;
      });
    });
    return lines.map(function (l, i) { return l.trim() && plain[i].indexOf("*") < 0 ? "**" + l + "**" : l; }).join("\n");
  }
  // 差し込みの一部だけが太字なら、差し込み全体を太字にそろえる（** が差し込みの中に入ると、差し込みが壊れるため）
  function boldMarkup(p) {
    var pos = 0, out = "", from = 0;
    var marks = p.s.split(LIQUID).map(function (x, i) {
      var m = p.marks.slice(pos, pos + x.length); pos += x.length;
      return i % 2 && m.indexOf("1") >= 0 ? "1".repeat(x.length) : m;
    }).join("");
    for (var i = 1; i <= marks.length; i += 1) {
      if (i < marks.length && marks[i] === marks[from]) continue;
      out += marks[from] === "1" ? boldLines(p.s.slice(from, i)) : p.s.slice(from, i); from = i;
    }
    return out;
  }
  function linkMarkup(p) {
    var label = outsideLiquid(p.s, function (x) { return x.replace(/\n/g, " ").replace(/\]/g, "］"); });
    return label.trim() ? "[" + label + "](" + p.link.getAttribute("href") + ")" : label;
  }
  // リンクの途中の改行は、リンクを分けずに文言の中の改行として扱う
  function joinLinks(parts) {
    return parts.reduce(function (out, p, i) {
      var last = out[out.length - 1], next = parts[i + 1];
      if (p.br && last && last.link && next && next.link === last.link) last.s += "\n";
      else if (p.link && last && last.link === p.link) last.s += p.s;
      else out.push(p);
      return out;
    }, []);
  }
  // 読み戻した文字の余分な空白・改行を整える（差し込みの中は変えない）
  function tidy(v, kind) {
    if (kind === "line") return outsideLiquid(v, function (p) { return p.replace(/\s*\n\s*/g, " "); }).trim();
    return outsideLiquid(v, function (p) { return p.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n"); }).replace(/^\n+|\n+$/g, "");
  }
  function readText(t) {
    var v = toMarkup(t.el, t.raw ? "line" : t.kind);
    if (t.before.indexOf("\u00a0") < 0) v = v.replace(/\u00a0/g, " ");
    return t.raw ? v.replace(/\n+$/, "") : tidy(v, t.kind);
  }
  // 見た目（HTML）とテキスト版が同じか。テキスト版も比べるのは、使えない URL のリンクが HTML では文言だけになるため
  function looksSame(a, b, kind) {
    var look = function (v) {
      var d = { blocks: [{ type: kind === "para" ? "text" : "heading", text: tidy(v, kind) }] };
      return renderBlockRow(d.blocks[0], settingsOf(d)) + designToText(d);
    };
    return kind === "line" ? a === tidy(b, kind) : look(a) === look(b);
  }
  // 編集できる状態にする。単行の項目と、記法に戻すと中身が変わる文字は、設計データの文字をそのまま出して直す
  function openTarget(t) {
    var v = t.obj[t.key];
    t.before = String(v == null ? "" : v);
    t.raw = t.kind !== "line" && !looksSame(readText(t), t.before, t.kind);
    t.swapped = t.raw || (t.kind === "line" && t.el.textContent !== t.before);
    if (t.swapped) t.el.textContent = t.before;
    t.el.setAttribute("contenteditable", t.raw ? "plaintext-only" : "true");
    if (t.raw && t.el.contentEditable !== "plaintext-only") t.el.setAttribute("contenteditable", "true");
    if (t.raw) { t.el.setAttribute("data-raw", "1"); toast("この文字は、記法（**太字**・[文言](URL)・差し込み）のまま直します。"); }
    t.el.spellcheck = false;
    t.blk.draggable = false; // ドラッグで文字を選べるようにする
    t.el.focus();
  }
  // 直している途中の文字を確定する（古い画面の文字で、ほかの場所で直した内容を上書きしないよう、変更・描き直しの前に必ず通す）
  function finishEdit() { if (S.editing) S.editing.done(false); }
  function startEdit(t) {
    if (S.editing) return;
    var fut = S.fut;
    endTyping(); remember(false);
    var before = t.obj[t.key], on = { blur: function () { done(false); }, input: onInput, keydown: onKeyEdit, paste: onPaste };
    S.editing = { t: t, done: done };
    openTarget(t);
    Object.keys(on).forEach(function (k) { t.el.addEventListener(k, on[k]); });
    function done(cancel) {
      if (!S.editing || S.editing.t !== t) return;
      Object.keys(on).forEach(function (k) { t.el.removeEventListener(k, on[k]); });
      if (cancel) t.obj[t.key] = before; else commit(t, before);
      if (t.obj[t.key] === before) { S.hist.pop(); S.fut = fut; } // 変えなかったときは「元に戻す」「やり直す」の履歴も変えない
      S.editing = null; t.blk.draggable = true; endTyping(); redrawBlock(t.blk.dataset.id); syncPanel(); refreshStatus();
    }
    function onInput() { commit(t, before); syncPanel(); refreshStatus(); }
    function onKeyEdit(e) { editKey(e, t, done); }
    // 貼り付けは文字だけにする（Web ページの色・リンク・表を持ち込まない）
    function onPaste(e) {
      e.preventDefault();
      var text = (e.clipboardData || window.clipboardData).getData("text/plain");
      insertLines(t.kind === "line" ? text.replace(/\s*\n\s*/g, " ") : text.replace(/\r\n?/g, "\n"));
    }
  }
  function insertLines(text) {
    text.split("\n").forEach(function (line, i) {
      if (i) document.execCommand("insertLineBreak");
      if (line) document.execCommand("insertText", false, line);
    });
  }
  function editKey(e, t, done) {
    e.stopPropagation();
    // 日本語入力の変換中（IME の確定・取消）の Enter / Esc は、直す操作として扱わない
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Escape") { e.preventDefault(); done(true); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
      e.preventDefault();
      if (t.kind === "line" || t.raw) return;
      document.execCommand("styleWithCSS", false, false); document.execCommand("bold"); return;
    }
    if (e.key !== "Enter") return;
    if (t.kind === "line" || (t.kind === "inline" && !e.shiftKey)) { e.preventDefault(); t.el.blur(); return; }
    // 文章の Enter（段落を分ける）だけブラウザに任せる
    if (e.shiftKey || t.raw) { e.preventDefault(); document.execCommand("insertLineBreak"); }
  }
  // 見た目が変わっていなければ、直す前の文字のままにする
  function commit(t, before) {
    var v = readText(t);
    t.obj[t.key] = (t.raw ? v === t.before.replace(/\n+$/, "") : looksSame(v, t.before, t.kind)) ? before : v;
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
  // 設計データの項目とつながった入力欄。プレビューで直した文字は、欄を作り直さずに値だけ入れ替える（押した欄にそのまま入力できる）
  function boundInput(kind, target, key, opts) {
    var el = makeInput(kind, target[key], opts, function (v) { setProp(target, key, v); });
    el._bound = { target: target, key: key };
    return el;
  }
  function syncPanel() {
    $("panel").querySelectorAll("input[type=text],textarea").forEach(function (el) {
      var v = el._bound && String(el._bound.target[el._bound.key] == null ? "" : el._bound.target[el._bound.key]);
      if (el._bound && el.value !== v) el.value = v;
    });
  }

  function renderPanel() {
    var p = $("panel"); p.textContent = "";
    var b = S.sel ? blockById(S.sel) : null;
    if (!b) return renderSettings(p);
    var h = document.createElement("h2"); h.textContent = defOf(b).label + " ブロック"; p.appendChild(h);
    p.appendChild(blockActions(b));
    if (["heading", "text", "button", "coupon", "products"].indexOf(b.type) >= 0 || (b.type === "header" && !b.logoUrl)) {
      var hint = document.createElement("p"); hint.className = "empty";
      hint.textContent = "プレビューの点線で囲まれた文字をクリックすると、その場で直せます（Enter で確定、Esc で取り消し）。"; p.appendChild(hint);
    }
    defOf(b).fields.forEach(function (f) {
      if (f[2] === "items") { p.appendChild(itemsEditor(b, f)); return; }
      p.appendChild(fieldWrap(f[1], boundInput(f[2], b, f[0], f[3]), f[2]));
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
      f[3].forEach(function (sf) { card.appendChild(fieldWrap(sf[1], boundInput(sf[2], it, sf[0], null), sf[2])); });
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
  // 押した場所を覚えておく。文字を選んで枠の外で離したときや、確定で高さが変わったときは、離した場所が押した場所と違うため
  var press = null;
  function pressCanvas(e) {
    if (e.button) return;
    var blk = e.target.closest(".blk"), ed = e.target.closest(".ed"), cur = S.editing;
    press = { id: blk ? blk.dataset.id : null, inside: Boolean(cur && cur.t.el.contains(e.target)) };
    if (!cur || press.inside) return;
    var next = ed && ed._target;
    finishEdit();
    if (!next) return;
    // 同じブロックの別の文字を押したとき: 確定の描き直しで要素が入れ替わるので、同じ項目を探し直して続ける
    e.preventDefault();
    root.querySelectorAll(".blk.sel .ed").forEach(function (n) {
      if (n._target.obj === next.obj && n._target.key === next.key) { startEdit(n._target); placeCaret(n._target, e); press.inside = true; }
    });
  }
  // 押した位置にカーソルを入れる（中身を入れ替えたときは末尾）。位置が分からないブラウザでは、ブラウザが決めた位置のまま
  function placeCaret(t, e) {
    var sel = root.getSelection ? root.getSelection() : window.getSelection();
    if (!sel) return;
    if (t.swapped) { sel.selectAllChildren(t.el); sel.collapseToEnd(); return; }
    var at = document.caretPositionFromPoint && document.caretPositionFromPoint(e.clientX, e.clientY, { shadowRoots: [root] });
    if (at && t.el.contains(at.offsetNode)) sel.collapse(at.offsetNode, at.offset);
  }
  function selectBlock(id) {
    if (id !== S.sel) $("panel").scrollTop = 0;
    S.sel = id; renderCanvas(); renderPanel();
    if (id) showPanel();
  }
  function bindCanvas() {
    // 並べ替えの後など、押しても click が来ないことがある。前の記録を次の操作に持ち越さないよう、押すたびに消す
    document.addEventListener("mousedown", function () { press = null; }, true);
    root.addEventListener("mousedown", pressCanvas);
    root.addEventListener("click", function (e) {
      e.preventDefault();
      var p = press || { id: undefined, inside: Boolean(S.editing && S.editing.t.el.contains(e.target)) };
      press = null;
      if (S.editing && p.inside) return; // 直している最中のクリック（文字の位置を選ぶ）
      var el = e.target.closest ? e.target.closest(".blk") : null, ed = e.target.closest ? e.target.closest(".ed") : null;
      if (p.id !== undefined && p.id !== (el ? el.dataset.id : null)) { el = p.id && blockEl(p.id); ed = null; }
      if (ed && ed._target) { startEdit(ed._target); placeCaret(ed._target, e); return; }
      selectBlock(el ? el.dataset.id : null);
    });
    // 確定で高さが縮み、離した場所がプレビューの外になったときも、押したブロックを選ぶ
    document.addEventListener("click", function () {
      var p = press; press = null;
      if (p && p.id && !p.inside) selectBlock(p.id);
    });
    // ダブルクリックは、選んでいないブロックでもすぐ直し始める
    root.addEventListener("dblclick", function (e) {
      var el = e.target.closest ? e.target.closest(".blk") : null;
      if (!el || S.editing) return;
      if (el.dataset.id !== S.sel) { S.sel = el.dataset.id; renderCanvas(); renderPanel(); }
      var b = blockById(S.sel), blk = blockEl(S.sel);
      var targets = b && blk ? editTargets(b, blk) : [];
      var pick = targets.filter(function (t) { var r = t.el.getBoundingClientRect(); return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom; })[0];
      if (pick) { startEdit(pick); placeCaret(pick, e); }
    });
    root.addEventListener("dragstart", function (e) {
      if (S.editing) { e.preventDefault(); return; }
      press = null;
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
  function copyText(force, intent) {
    var n = errors().length;
    if (intent !== "save" && n && force !== true) { ask("要修正のチェックが " + n + " 件あります（このまま送ると push の前の確認で止まります）。このままコピーしますか？", function () { copyText(true, intent); }); return; }
    var text = pasteText(intent);
    var fallback = function () {
      var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
      var ok = false; try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
      ta.remove(); return ok;
    };
    var okMsg = intent === "save"
      ? "下書き保存の内容をコピーしました。チャットに貼ってそのまま送ると、エディタID " + DATA.editorId + " の下書きとして保存されます（Engage には送りません）。"
      : "コピーしました。チャットの入力欄に貼って、そのまま送ってください（取り込みの依頼文も入っています）。";
    var done = function (ok) { toast(ok ? okMsg : "コピーできませんでした。「保存用テキスト」の欄を全部選んでコピーし、チャットに貼って送ってください。"); if (!ok) showPackage(intent); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallback()); });
    else done(fallback());
  }
  function showPackage(intent) { $("dlg-text").value = pasteText(intent === "save" ? "save" : "push"); openDlg($("dlg")); $("dlg-text").select(); }
  function copyPlain(text, msg) {
    var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
    var ok = false; try { ok = document.execCommand("copy"); } catch (e) { /* 手動コピーを案内する */ }
    ta.remove(); toast(ok ? msg : "コピーできませんでした。表示中のエディタID " + text + " を手でコピーしてください。");
  }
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
    $("btn-copy").onclick = function () { copyText(false, "push"); }; $("btn-save").onclick = function () { copyText(false, "save"); };
    $("btn-show").onclick = function () { showPackage("push"); }; $("btn-text").onclick = showPlain;
    $("eid").onclick = function () { copyPlain(DATA.editorId, "エディタID " + DATA.editorId + " をコピーしました。別のチャットでも「エディタID " + DATA.editorId + " を開いて」で続きを開けます。"); };
    $("btn-html").onclick = function () { $("html-text").value = content().html; openDlg($("dlg-html")); };
    $("dlg-close").onclick = function () { closeDlg($("dlg")); };
    $("html-close").onclick = function () { closeDlg($("dlg-html")); };
    $("pv-pc").onclick = function () { setWidth(false); }; $("pv-sp").onclick = function () { setWidth(true); };
    document.addEventListener("keydown", onKey);
    window.addEventListener("beforeunload", function (e) { if (isDirty()) { e.preventDefault(); e.returnValue = ""; } });
  }
  function onKey(e) {
    var typing = Boolean(S.editing) || /INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "");
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !typing) { e.preventDefault(); if (e.shiftKey) redo(); else undo(); }
    if ((e.key === "Delete" || e.key === "Backspace") && S.sel && !typing && !document.querySelector("dialog[open]")) { e.preventDefault(); removeBlock(S.sel); }
  }
  function setWidth(sp) {
    S.sp = sp; renderCanvas();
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
    $("eid").textContent = "エディタID: " + (DATA.editorId || "-");
    if (DATA.lastSave) $("eid").title = "最後の保存: " + new Date(DATA.lastSave).toLocaleString("ja-JP") + "（クリックで ID をコピー）";
    $("hint-name").textContent = DATA.templateName + " ";
    root = $("canvas").attachShadow({ mode: "open" });
    buildPalette(); bindCanvas(); bindTop(); bindPlain();
    renderAll(); offerRestore(); adaptToPreview();
  }
  init();
})();
