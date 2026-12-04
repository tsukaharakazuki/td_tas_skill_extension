# td-web-sdk（Personalization Studio 用）リファレンス

Personalization Studio（Web コンテンツ最適化・In-Browser Messaging）の配信・自動描画で使う SDK。**td-js-sdk はStudio自動描画の代替ではない。** Step −1でStudioを使うと決めた場合に読む。独自UIでRT 2.0 Public APIを直接使う場合は `../client-side/SKILL.md`、サーバー経由は `../server-side/SKILL.md` を選ぶ。

## 0. 前提

- **版**: Web SDK 1.0.1。公式ドキュメントでは Beta 扱い。本番利用の可否はアカウント担当に確認する
- **ローダー**: `https://cdn.treasuredata.com/sdk/web/1.0/td-sdk.min.js`（マイナー版に固定。パッチは自動反映）
- **版の確認**: td-js-sdk の GitHub 版確認（Step 0）は行わない。CDN の bundle を読む: `curl -s https://cdn.treasuredata.com/sdk/web/1.0/td-sdk.min.js | grep -o 'version="[0-9.]*"'`
- **併用禁止**: 同じサイトに td-js-sdk と td-web-sdk を入れない（PV が二重送信になる。同じグローバル名 `Treasure` を使うと後から読み込まれた SDK が他方のスタブを乗っ取り、初期化が壊れる。`migration-from-js-sdk.md` §5）。併用が必要な場合は作業を止めてユーザーに確認する
- **移行案件**: 既存 td-js-sdk タグの対応は `migration-from-js-sdk.md` を併読する
- **情報源**: 公式ドキュメント（Web SDK 統合・イベントトラッキング・Personalization Studio）と、CDN bundle の実装確認。bundle で確認した項目は本文で「bundle確認」と書く

## 1. 確認事項（AskUserQuestion・web 経路）

W1. **用途**: Web コンテンツ最適化 / In-Browser Messaging（Pop-up・Inline）/ 両方
W2. **RT Personalization の接続情報**: `endpoint` と `WP13n-Token`（Audience Studio の Personalization 設定。エンドポイントはリージョン依存のため CSM に確認。`endpoint` はホスト名だけで、`https://` は SDK が付ける）。ブラウザ用はPublicサービスと配下のトークン、サーバー用（`server-side/SKILL.md`）は別のPrivateサービスと配下のトークンに分ける。サービス型は作成後変更不可。同一サービスでPublic/Privateを混在させず、適合する既存サービスは再利用する
W3. **新規か移行か**: 移行なら既存タグを貼ってもらい、`migration-from-js-sdk.md` の対応表で確認する
W4. **イベントの取り込み先**: `personalization` を設定すると、`trackEvent` / `trackPageview` は RT Personalization API に送られ、公式ドキュメントでは TD データベースに書き込まれないと書かれている。bundle でも、`personalization` を設定したインスタンスの `trackEvent` / `trackPageview` は records（`addRecord`）へ送られない。例外は描画した施策の表示・クリックで、SDK が `td_c360_personalization.events` へ records で送る（write key にこの DB への書き込み権限が要る）。DB にも残す必要があるか（必要なら `migration-from-js-sdk.md` §3-5 の2インスタンス構成にするか、CSM と取り込み経路を決める）
W5. **SSC 基盤**: 自社サーバーに SSC エンドポイントがあるか。無ければ `SSC_ENABLED = false`（`td_client_id` にフォールバック）
W6. **同意**: Web/RT経路は `startInSignedMode: false` で初期化し、既存CMP等の同意確定後だけ `startWebTrackingAfterConsent(true)` を呼ぶ。未確定・拒否では呼ばず、SSC/計測/広告収集も開始しない。JS経路のSigned固定ルールを適用しない。同意撤回時のSDK停止・キャッシュ削除・PAPI遅延応答/広告連携の抑止は、既存の同意設計へ統合する
W7. **PV の送り先**: `events`（推奨。RT Entry Criteria の入力）。既存の分析用に `pageviews` も残すか
W8. **Profiles API の連携先**: GTM / Meta / TikTok / DLPO / GAM から必要なものだけ選ぶ。TikTok は Pixel ベースコード・同意・イベント名（既定 `event_tracking`）・`td_segment_id` の受信設定を確認する。各連携先の実装は `../audience-sync/SKILL.md` を読み、§7 の差し替えを適用する

## 2. ローダー（`<head>` 最上部・全ページ）

公式ドキュメントのスニペットをそのまま使う（改変しない）。

```html
<script type="text/javascript">
!function(t,e){if(void 0===e[t]){e[t]=function(){e[t].clients.push(this),this._init=[Array.prototype.slice.call(arguments)]},e[t].clients=[];for(var r=function(t){return function(){return this["_"+t]=this["_"+t]||[],this["_"+t].push(Array.prototype.slice.call(arguments)),this}},s=["set","trackEvent","trackPageview","trackClicks","addRecord","setSignedMode","setAnonymousMode","blockEvents","unblockEvents","fetchGlobalID","fetchServerCookie","fetchUserSegments","fetchPersonalization","resetUUID","collectTags","ready"],c=0;c<s.length;c++){var o=s[c];e[t].prototype[o]=r(o)}var n=document.createElement("script");n.type="text/javascript",n.async=!0,n.src="https://cdn.treasuredata.com/sdk/web/1.0/td-sdk.min.js";var i=document.getElementsByTagName("script")[0];i.parentNode.insertBefore(n,i)}}("Treasure",this);
</script>
```

- stub のメソッドは16個（上の `s` 配列）。`collectTags` と `fetchPersonalization` を含む
- グローバルは `window.td` / `window.Treasure`

## 3. 初期化

```javascript
// ---- 設定（web-sdk 1.0.1） ----
var td = new Treasure({
  writeKey: 'YOUR_WRITE_KEY',                   // 書き込み専用APIキー
  database: 'YOUR_DATABASE',
  host: 'YOUR_REGION_HOST',                     // US us01 / Tokyo ap01 / AP02 ap02 / EU01 eu01 の *.records.in.treasuredata.com
  cdpHost: 'YOUR_REGION_CDP_HOST',              // PAPIを残す場合のみ。既存の正しいリージョン設定を維持
  startInSignedMode: false,                     // 同意確定後にSigned化（W6）
  useServerSideCookie: true,                    // SSC 基盤がある場合のみ（W5）
  sscDomain: 'YOUR_DOMAIN',                     // ルートドメイン（SSC 使用時のみ）
  sscServer: 'YOUR_SSC_DOMAIN',                 // SSC のホスト（SSC 使用時のみ。未指定だと ssc.{sscDomain}）
  personalization: {
    endpoint: 'YOUR_P13N_ENDPOINT',             // ホスト名のみ（https:// を付けない）。リージョン依存。CSM に確認（W2）
    token: 'YOUR_WP13N_TOKEN'                   // ブラウザに出る Public トークン（サーバー用の Private トークンは渡さない）（W2）
  }
});

var PV_EVENT_TABLE = 'events';                  // W7 の回答（推奨: events）
var SSC_ENABLED = true;                         // W5 の回答
var CLICK_TABLE = 'CLICK_TABLE_NAME';           // クリックテーブル名。空欄なら計測しない
```

- `personalization` を設定すると、イベントは RT Personalization API 経由になる（W4）
- `sscServer` は公式ドキュメントに記載がないが、bundle では js 版と同じく SSC の取得先に使われ、未指定なら `ssc.{sscDomain}` になる（実測）。移行では js 版の値をそのまま移す。新規で SSC の CNAME が `ssc.{sscDomain}` なら省いてよい

## 4. 識別子（`td.client` は存在しない）

td-js-sdk の `td.client.*` は web-sdk にない。公開 API を使う（bundle で確認）。

```javascript
// ---- 識別子（web-sdk 用） ----
var tdSscId = null; // fetchServerCookie 成功時に保持（失敗・未使用は null）

function getTdClientId() {
  return td.getUUID(); // td_client_id と同じ値（W5 で SSC なしのときの識別子）
}

// Profiles API の lookup・GTM 連携に渡す識別子。SSC があれば td_ssc_id、なければ td_client_id
function getTdIdForHandoff() {
  if (tdSscId) return { key: 'td_ssc_id', value: tdSscId };
  var cid = getTdClientId();
  return cid ? { key: 'td_client_id', value: cid } : null;
}
```

- `td.getUUID()` が `td_client_id` と一致することは、ブラウザで `_td` Cookie（js 版の値）と比べて確認する（移行確認事項）
- 公式ドキュメントには SSC 成功後の `td_ssc_id` が自動で付くとあるが、bundle 1.0.1 にその処理は無く、実測でも付かなかった。js 版と同じく §6 の成功コールバックで `td.set('$global', { td_ssc_id: sscId })` を行う
- `getUUID` などはスタブに無いため、SDK の読み込み前に呼ぶと TypeError になる。§6 の `whenTdSdkLoaded` の後に呼ぶ

## 5. PV（Personalization 用・1ページ1回）

```javascript
// ---- PV（Personalization 用）。1ページ1回 ----
var tdPvStartedKey = '__td_web_pv_started__' + PV_EVENT_TABLE;
var firePageviewOnce = function () {
  if (!tdWebTrackingConsent || window[tdPvStartedKey]) return;
  window[tdPvStartedKey] = true;
  td.trackEvent(PV_EVENT_TABLE, { event_name: 'page_view' }); // RT Entry Criteria の入力（公式）
  safeRun(startClickTracking);
  safeRun(execIdSync);
  safeRun(callProfileApi);
};
```

- 公式は「すべてのページロード（SPA ではルート変更）で `trackEvent` を呼ぶ」。ページごとに1回の呼び出しで足りる
- `trackPageview` も残っているが、既定の table は `pageviews`。Personalization の入力にしたい場合は使わない（W7）
- SPA の場合は、ルート変更ごとに `firePageviewOnce` の guard を外す仕組みが必要。ページ単位の guard の設計は別途行う

## 6. 実行（SSC と読み込み完了）

**Web SDK 1.0.1（確認時点の CDN 版）に `ready()` は無い。** `ready` は公式ローダーのスタブ配列にあるが本体に実装が無く、読み込み前に呼んだ分は実行されずに捨てられ、読み込み後は `td.ready` が `undefined` で TypeError になる（bundle 1.0.1・実測）。js 版の `td.ready(fn)` を移すと PV・SSC が一度も動かない。読み込み完了は、スタブに無い `getUUID` が使えるようになったことで判定する（公式ローダーは改変しない）。

```javascript
// ---- 実行 ----
// 広告Cookie収集（collect-tags と同じ。bundle で同じシグネチャを確認。除外するベンダーは配列から削除）
var TD_COLLECT_VENDORS = [
  'google_ads', 'google_ga', 'google_mp', 'meta', 'instagram', 'yahoojp_ads', 'line',
  'x', 'pinterest', 'snapchat', 'tiktok', 'marketo', 'tealium'
];
var TD_SDK_WAIT_MS = 10000; // 広告ブロッカー等で読み込まれない場合は、ここで待つのをやめる
var tdWebTrackingConsent = false;

// td.ready の代わり。読み込み後にスタブが本体へ置き換わり getUUID が生える（bundle）
function whenTdSdkLoaded(onLoaded) {
  var waited = 0;
  (function check() {
    if (typeof td.getUUID === 'function') { onLoaded(); return; }
    if (waited >= TD_SDK_WAIT_MS) return;
    waited += 50;
    setTimeout(check, 50);
  })();
}

function startWebTrackingAfterConsent(hasConsent) {
  if (hasConsent !== true) return;
  tdWebTrackingConsent = true;
  if (window.__td_web_tracking_started__) return;
  window.__td_web_tracking_started__ = true;
  whenTdSdkLoaded(function () {
    if (!tdWebTrackingConsent) return; // 読み込み待ちの間に撤回されたら何もしない
    // 読み込み後に呼ぶ。スタブのキューは呼び出し順でなくメソッド種別順に再生され、
    // 撤回時の setAnonymousMode より先に collectTags が走るため（bundle）
    td.setSignedMode(); // SSC取得より前
    td.set('$global', 'td_global_id', 'td_global_id'); // fetchGlobalID の前提（js 版と同じ）
    td.collectTags({ vendors: TD_COLLECT_VENDORS });
    if (SSC_ENABLED) {
      td.fetchServerCookie(
        function (sscId) {
          if (!tdWebTrackingConsent) return;
          tdSscId = sscId || null;
          if (tdSscId) td.set('$global', { td_ssc_id: tdSscId }); // 自動では付かない（bundle・実測）
          firePageviewOnce();
        },
        function () { firePageviewOnce(); } // SSC失敗でも同意済みならPVを1回
      );
    } else {
      firePageviewOnce();
    }
  });
}
// ここで自動実行しない。既存CMPの同意確定経路から1回だけ
// startWebTrackingAfterConsent(true); を呼ぶ。未確定/拒否では呼ばない。
```

- 同意が既に確定している場合も、既存の同意状態を確認するコードから `startWebTrackingAfterConsent(true)` を呼ぶ。同意を推定して `true` を直書きし自動実行しない。読み込み待ち / SSCの待機中に撤回された場合は `tdWebTrackingConsent = false` とし、SDKを匿名化/停止する
- `setSignedMode` / `set` / `collectTags` はスタブにあるので読み込み前でも呼べるが、キューは呼び出し順でなくメソッド種別順（`set` → `collectTags` → … → `setSignedMode` → `setAnonymousMode` …）に再生される（bundle）。同意の取り消しと前後させないため、上の例では読み込み後に呼んでいる。`getUUID` / `inSignedMode` / `getWriteKey` / `config` はスタブに無いので、`whenTdSdkLoaded` の後でしか使えない
- 撤回後の再同意で開始し直す設計（開始済みフラグの解除・古い SSC 応答の無効化）は、このテンプレートには含まない。既存の同意設計に合わせて足す
- PAPIを使う場合は `cdpHost` をUS `cdp.in.treasuredata.com` / Tokyo `cdp-tokyo.in.treasuredata.com` / EU01 `cdp-eu01.in.treasuredata.com` / AP02 `cdp-ap02.in.treasuredata.com` に合わせる（bundleで参照を確認）。既存値を無条件に削除しない
- `td.set('$global', 'td_global_id', 'td_global_id')` は web 版でも必要。無いと `fetchGlobalID` が `global id is not enabled` で失敗する（bundle・実測。js 4.4 も同じ判定）。signed mode でないとき、SDK は `td_global_id` / `td_client_id` / `td_ip` を送信前に外す（bundle）
- `personalization` を設定したインスタンスでは、送信の失敗も Console に出ない（ログ関数が空。bundle）。確認は Network で行う

## 7. 既存 js 版のコードを流用するときの差し替え

### 7-1. そのまま流用する（差し替え不要）

- `id-sync` の送信関数（`syncGoogleDdp` / `syncCriteo` / `syncTtd` / `syncAmazon` / `syncLiveRamp` / `syncDigitalGarage` / `execIdSync`）
- `audience-sync` の設定値・保存（`loadStoredSegments` など）・`execSegmentSync` / `sendSegments` / 連携先テンプレート（GTM 以外）。TikTok の `syncTikTokSegments` は td-js-sdk / td-web-sdk 共通でそのまま使う。W8 で選択した場合だけ、設定値 `TIKTOK_EVENT_NAME`・関数・共通ディスパッチ内の呼び出しを残す
- `track-clicks` の `startClickTracking`（bundle: 既定 `tableName` は `clicks`、`ignoreAttribute` は `td-ignore`）
- `collect-tags` の `td.collectTags({ vendors })`（bundle で同じシグネチャ。13ベンダーのキーは一部のみバンドルで確認。本番前に確認する）

### 7-2. 差し替える参照

| js 版の参照 | web 版 | 対象 |
|---|---|---|
| `td.client.track.uuid` | `getTdClientId()`（= `td.getUUID()`） | `getTdId('cid')`、Google DDP、Criteo |
| `td.client.host` | `td.config.host` | `getTdRegion(...)`、Criteo の postback |
| `td.client.writeKey` | `td.getWriteKey()` | `getTdPartnerAccount()`、Criteo |
| `getCookieByName('_td_ssc_id')`（`sid`） | `tdSscId` | `getTdId('sid')` |

`id-sync` の `getTdId` は次の形にする。

```javascript
function getTdId(idType, done) {
  if (idType === 'cid') { done(getTdClientId()); return; }
  if (idType === 'sid') { done(tdSscId); return; }
  td.fetchGlobalID(function (gid) { done(gid); }, function () { done(null); });
}
```

- `fetchGlobalID` は bundle で、signed mode と global id の有効化（§6 の `td_global_id` センチネル）が必要と確認。どちらかが欠けると `done(null)` になる

### 7-3. audience-sync の差し替え（2関数）

Profiles API の本体（`callProfileApi`）を、次に置き換える。

```javascript
function callProfileApi() {
  if (!isFilled(PROFILE_AUDIENCE_TOKEN) || !isFilled(PROFILE_LOOKUP_KEY)) { sendStoredSegmentsFallback(); return; }
  var id = getTdIdForHandoff();
  if (!id) { sendStoredSegmentsFallback(); return; }
  var keys = {};
  keys[PROFILE_LOOKUP_KEY] = id.value;
  tdPapiTimer = setTimeout(sendStoredSegmentsFallback, PAPI_TIMEOUT_MS);
  td.fetchUserSegments(
    { audienceToken: [PROFILE_AUDIENCE_TOKEN], keys: keys },
    execSegmentSync,
    function () {
      clearTimeout(tdPapiTimer);
      sendStoredSegmentsFallback(); // エラー時は保存済みの値を送る
    }
  );
}
```

GTM 連携（`syncGtmSegments`）の Cookie 参照を、次に置き換える。

```javascript
function syncGtmSegments(segIds) {
  if (!isFilled(GTM_EVENT_NAME)) return;
  var args = { event: GTM_EVENT_NAME, td_segment_id: segIds.join(',') };
  var id = getTdIdForHandoff();
  if (id) args[id.key] = id.value;
  window.dataLayer = window.dataLayer || [];
  window.dataLayer.push(args);
}
```

- `fetchUserSegments` の内部には 10 秒のタイムアウトがある（bundle）。`PAPI_TIMEOUT_MS`（既定 2000ms）は、これとは別に保持する

## 8. イベント設計（RT 用・公式ドキュメントに準拠）

### 8-1. 命名

- `event_name` は GA4 標準名を推奨: `view_item` / `add_to_cart` / `view_cart` / `purchase` / `add_to_wishlist` / `login` / `sign_up`
- 送信先は `td.trackEvent('events', {...})`
- 主要プロパティ: `item_id`, `item_name`, `price`, `quantity`, `item_category`（〜`item_category5`）, `item_brand`, `transaction_id`, `revenue`, `item_count`, `cart_total`, `method`

### 8-2. 複数商品（items）

- 完全な配列は `items: JSON.stringify([...])` で送る
- トリガーに使う項目（`item_id`、`item_category`、`price` など）は、フラットなフィールドとしても送る（公式の推奨パターン）

```javascript
td.trackEvent('events', {
  event_name: 'purchase',
  transaction_id: 'ORDER-001',
  revenue: 8760,
  item_count: 2,
  item_id: 'SKU-123',            // フラット（RT 属性で使いやすい）
  item_category: 'electronics',
  price: 4380,
  items: JSON.stringify([        // 全リスト（レポート向け）
    { item_id: 'SKU-123', item_name: 'Headphones', price: 4380, quantity: 1 },
    { item_id: 'SKU-456', item_name: 'Case', price: 4380, quantity: 1 }
  ])
});
```

### 8-3. SDK の読み込み前に送るイベント

読み込みより前に送るイベントは、キューに積む（公式パターン）。

```javascript
;(window.__tdEventQueue = window.__tdEventQueue || []).push([
  'trackEvent', 'events', { event_name: 'view_item', item_id: 'SKU-001', price: 29 }
]);
```

SDK 初期化後に、キューを吐き出す（公式パターン）。キュー用の `push` を、`window.td[method].apply(window.td, entry.slice(1))` に差し替える処理を入れる。

### 8-4. GTM 連携

dataLayer全体の転送・`Object.assign({}, event)`・`user_properties` のコピーは行わない。公式例の生転送を使わず、下の許可リストで、値の意味も非PIIと確認した項目だけを抽出する。イベント名が `login` でもID/メール等は自動転送しない。既存タグ更新時も全フィールドを棚卸しする。

```javascript
function toWebRtEvent(entry) {
  var eventNames = ['view_item', 'add_to_cart', 'view_cart', 'purchase', 'add_to_wishlist', 'login', 'sign_up'];
  if (!entry || eventNames.indexOf(entry.event) === -1) return null;
  var scalarFields = ['item_id', 'item_name', 'item_category', 'item_brand', 'price', 'quantity', 'revenue', 'item_count', 'cart_total', 'method'];
  var props = { event_name: entry.event };
  scalarFields.forEach(function (key) {
    var value = entry[key];
    if (typeof value === 'string' || (typeof value === 'number' && isFinite(value))) props[key] = value;
  });
  if (Array.isArray(entry.items)) {
    var itemFields = ['item_id', 'item_name', 'item_category', 'item_brand', 'price', 'quantity'];
    props.items = JSON.stringify(entry.items.slice(0, 100).map(function (item) {
      var clean = {};
      itemFields.forEach(function (key) {
        var value = item && item[key];
        if (typeof value === 'string' || (typeof value === 'number' && isFinite(value))) clean[key] = value;
      });
      return clean;
    }));
  }
  return props;
}
```

変換関数は純粋な抽出処理で送信しない。既存GTMイベントトリガーの1箇所で、同意後にのみ `toWebRtEvent(entry)` の結果を `td.trackEvent('events', props)` へ渡す。dataLayerフックとイベント別タグの両方を設置しない。許可リストはPII検出器ではないため、商品名・method等の値にもPIIがないことを確認し、不要項目は削る。GA4の `ecommerce` ネストは確認済みのフィールドを明示して変換し、オブジェクト全体をコピーしない。

### 8-5. 自動付与される項目（bundle と公式で確認）

`td_client_id` / `td_url` / `td_path` / `td_host` / `td_referrer` / `td_title` / `td_viewport` / `td_screen` / `td_language` / `td_user_agent` / `td_version` / `td_color` / `td_charset`

- `td_user_agent` は末尾に `;WEBSDK/1.0.1` が付く（bundle・実測）。UA の完全一致・末尾一致で判定している下流 SQL は結果が変わる
- `td_ssc_id` は自動では付かない（§4）。`td_browser` / `td_os` などの UA 由来の列も送られない（`migration-from-js-sdk.md` §2-1）

`td_session_id` は、公式ドキュメントでは将来の SDK 版で付与と記載されている。web 版 1.0.1 のセッションは、`session-management/SKILL.md` の仕組みで自前管理する。

## 9. Personalization Studio 側の前提（開発者・マーケター作業）

- ローダーは `<head>` の上部に置く（公式は「できるだけ上」を推奨。後ろに置くと、パーソナライズ開始が遅れる）
- 対象の DOM 要素に、安定した一意の `id` を付ける（Content Spot は `id` で指定する）
- Visual Selector は、サイトを iframe で埋め込む。開発環境で `X-Frame-Options` と `Content-Security-Policy` を一時的に外す必要がある（Requestly などのブラウザ拡張。作業中だけ有効にし、本番には残さない）
- 認証が必要なページは、別タブでログインしてからサードパーティ Cookie を許可する
- 動作確認: DevTools の Network で P13N エンドポイントへの POST を見る。レスポンスの `offers` に、有効なキャンペーンが入っていること。web 1.0.1 は Console に何も出さない（bundle）ため、Network の応答で判断する。Chrome 拡張の TD Debugger（treasure-data/td-chrome-debugger）は v3 以前の JSONP GET だけを Console に表示するもので（Manifest V2）、4.x・web の POST は拾わない

## 10. 出荷前チェック（web 経路）

`SKILL.md` Step 4 の未置換一覧に加えて、次を確認する。

- 未置換: `YOUR_WRITE_KEY` / `YOUR_DATABASE` / `YOUR_REGION_HOST` / `YOUR_REGION_CDP_HOST` / `YOUR_DOMAIN` / `YOUR_P13N_ENDPOINT` / `YOUR_WP13N_TOKEN` / `CLICK_TABLE_NAME`
- Webの同意/リージョン/許可リストは `node scripts/test-web-sdk.cjs` でオフライン確認する。実CMPと撤回後の停止も実サイトで確認する
- `td.client` を使っていない（`getTdClientId()` / `td.config.host` / `td.getWriteKey()` を使う）
- `personalization` の設定と W4 の回答が一致している
- PV は `td.trackEvent(PV_EVENT_TABLE, ...)` の1箇所だけ。personalization 付きのインスタンスで `trackPageview` を並べていない（並べても DB には書かれず、P13N に2回送られる）
- `td.ready` を使っていない（1.0.1 に実装が無い。`whenTdSdkLoaded` を使う。将来の版で `ready` が実装されても、この待ち方はそのまま動く）
- SSC 使用時: `sscServer` が既存の SSC ホストと一致し、成功時に `td_ssc_id` を `$global` へセットしている。`td_global_id` のセンチネルをセットしている
- 同意の設定は W6 の回答どおり（`startInSignedMode` と `setSignedMode()` の関係）
- 同じサイトに td-js-sdk の loader が無い
- 同じイベントを Web SDK の `trackEvent` と、サーバーからの P13N 呼び出しで重複して送っていない（`server-side/SKILL.md` §7）
- ブラウザにはPrivateトークン・管理/読取キー・サーバー専用キーを置かない。Web SDKの `writeKey` はWrite-Onlyキーのみ（ブラウザ配置可能な仕様として確認済み。公開可否の再質問は不要）。P13N URL自体は秘密ではない。Public直接APIの `/public/` と、サーバー用パスを混同しない
- Public RT 2.0へ送るイベントは非PIIのみ。通常広告計測のハッシュ化PII・dataLayer全体を送らない（`../client-side/SKILL.md`）
- `PERSONALIZE_API_URL_PLACEHOLDER` を本番の API URL に置換した（サーバー経由の場合）
