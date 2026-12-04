# td-js-sdk → td-web-sdk 移行リファレンス

既存の td-js-sdk タグを td-web-sdk（Personalization Studio 用）へ移す案件で使う。移行の前提は `SKILL.md` Step −1 で「Personalization Studio を使う」と決まったこと。`web-sdk/SKILL.md` の手順でタグを組み、このファイルの対応表で既存タグの各部分を置き換える。

根拠の表記: 「bundle」は CDN の `sdk/web/1.0/td-sdk.min.js`（1.0.1）と `sdk/4.4/td.min.js`（4.4.3）の実装を読んだもの。「実測」は公式ローダーと CDN 1.0.1 をブラウザで動かし、送信内容を捕捉して確かめたもの。「公式」は公式ドキュメントの記載。公式の記載と bundle が食い違う箇所は、bundle と実測を優先している。

## 1. 前提の違い

| 項目 | td-js-sdk（4.4） | td-web-sdk（1.0.1） |
|---|---|---|
| ローダー | `https://cdn.treasuredata.com/sdk/4.4/td.min.js` | `https://cdn.treasuredata.com/sdk/web/1.0/td-sdk.min.js`（マイナー固定） |
| 版の確認 | GitHub の package.json（Step 0） | CDN bundle の `version="..."`（GitHub の web 版は確認できず） |
| グローバル | `var td = new Treasure({...})` | 同じ。ただし名前は `Treasure` 固定（本体の先頭が `var Treasure=`、内部でも `"Treasure"` を参照。bundle）。js 版でスニペットの第1引数を改名していた場合、ローダーの引数だけ変えても動かない |
| 読み込み完了 | `td.ready(fn)` | **無い**（1.0.1 時点）。`ready` はスタブの配列にあるが本体に実装が無い。読み込み前に呼んだ分は捨てられ、読み込み後は `td.ready` が `undefined` で TypeError（実測）。`web-sdk/SKILL.md` §6 の `whenTdSdkLoaded` を使う |
| 位置付け | 一般の計測・GTM 向け | Personalization Studio（Web コンテンツ最適化・In-Browser Messaging）で必要。Beta |
| 識別子の取得 | `td.client.*` | `td.getUUID()` / `td.config.*` / `td.getWriteKey()`（`td.client` は無い）。これらはスタブに無いので、読み込み完了の前に呼ぶと TypeError |

## 1-1. RT 1.0（Profiles API）と RT 2.0（Public / サーバー側）の違い

`fetchUserSegments` はRT 1.0のProfiles API。RT 2.0にはPublicブラウザ直接とサーバー間のPersonalization APIがある。Studio自動描画に必要なWeb SDKと、独自RT 2.0のHTTP連携は区別する（両方の公式ガイドに基づく）。

| 項目 | RT 1.0（Profiles API） | RT 2.0（Personalization API） |
|---|---|---|
| 方式 | GET（lookup key） | POST（イベントを取り込み、同時に評価） |
| エンドポイント | `cdp.in.treasuredata.com` など | ブラウザ: `{region}.p13n.in.treasuredata.com/public/{DB}/{table}`、サーバー: 同ホストの `/{DB}/{table}` |
| 呼び出し元 | SDK（ブラウザ） | ブラウザ直接（Publicサービス）またはサーバー間 |
| 応答 | セグメント・バッチ属性 | `offers`（RT属性・バッチ属性・セグメント） |
| SLA | 保証なし | 100ms（公式ガイド） |
| トークン | UIで作成 | ブラウザPublicとサーバーPrivate等を分離。PublicサービスはIP制限不可・種別変更不可。Write-Onlyキーはブラウザ配置可能。キーの権限種別とサービス/トークン種別を確認 |
| 更新 | バッチ更新（Token WF＋PS WF） | WF 実行＋RT 同期 |

- RT 2.0 の応答は `offers` 形式。本スキルの `td_segment_ids` の保存・配信（セグメントIDの配列）とは形式が違う。同じ配信の仕組みに流すなら、変換を設計する
- `callProfileApi` をRT 2.0へ置き換える場合、ブラウザ直接は `../client-side/SKILL.md`、中継APIは `../server-side/SKILL.md`。各経路の1回だけの送信・タイムアウト設計を使い、旧GETと新POSTの応答を混ぜない
- Publicの入力・stitching keyにメール・電話番号・ハッシュ化PIIを含めない。Sensitive属性が1つでもあるセクションは全体が `{}`。サーバー応答には認可次第で機密値があるため、そのままブラウザへ返さない

## 2. API 対応表

| 機能 | td-js-sdk | td-web-sdk | 扱い・根拠 |
|---|---|---|---|
| 読み込み完了 | `td.ready(fn)` | なし → `whenTdSdkLoaded(fn)`（`web-sdk/SKILL.md` §6） | 実測。`td.ready` を残すとPV・SSCが一度も動かない |
| PV | `td.trackPageview(pvTable)` | `td.trackEvent('events', { event_name: 'page_view' })` | Personalization 用は公式が `trackEvent` を指定。`personalization` を設定したインスタンスでは `trackPageview` も P13N へ送られ、DB の `pageviews` には書かれない（実測）。DB にも残すなら §3-5 |
| 任意イベント | `td.trackEvent(table, record)` | `td.trackEvent('events', record)` | RT Entry Criteria の入力は `events`（公式） |
| クリック計測 | `td.trackClicks({ tableName })` | 同じ（既定 `clicks` / `td-ignore`） | bundle 確認 |
| 広告 Cookie | `td.collectTags({ vendors })` | 同じ | bundle 確認。13ベンダーのキーは一部のみ確認 |
| SSC | `sscDomain` / `sscServer` / `useServerSideCookie` / `startInSignedMode` / `fetchServerCookie` | 同じ設定名。`fetchServerCookie` は signed mode でないと失敗 | bundle・実測。`sscServer` は web でも使われ、未指定なら `ssc.{sscDomain}` になる。既存値をそのまま移す（省くと SSC の取得先が変わる） |
| SSC の ID 反映 | `td.set('$global', { td_ssc_id: ssc })` で手動セット | **同じく手動セットが必要** | bundle 1.0.1 に自動付与の処理は無く、実測でも成功後のレコードに `td_ssc_id` は付かなかった。公式の「自動付与」の記載とは食い違うため、手動セットを残す |
| 同意 | `setSignedMode` / `setAnonymousMode` / `blockEvents` / `unblockEvents` | 同じ | 公式 |
| 識別子（クライアント） | `td.client.track.uuid` | `td.getUUID()` | 実測。どちらも `_td` Cookie を読むため、移行前と同じ `td_client_id` になる。js 版で `storage`（Cookie 名など）を変えていた場合は同じ値を web 版にも渡す |
| 接続先ホスト | `td.client.host` | `td.config.host` | bundle 確認 |
| 書き込みキー | `td.client.writeKey` | `td.getWriteKey()` | bundle 確認 |
| global ID | `td.set('$global','td_global_id','td_global_id')` + `fetchGlobalID` | **同じ**。センチネルの `set` を残す | bundle・実測。`fetchGlobalID` はセンチネルが無いと `global id is not enabled` で失敗する（js 4.4 も同じ判定）。records 経由のレコードにもセンチネルが送られる |
| PAPI | `td.fetchUserSegments(args, ok, ng)` | 同じ。内部に 10 秒のタイムアウト（bundle） | 本スキルの `PAPI_TIMEOUT_MS`（既定 2000ms）は別途保持 |
| PAPI取得セグメント → TikTok | `syncTikTokSegments(segIds)` → `ttq.track` | 同じ（TD SDK の内部APIに依存しない） | `audience-sync/SKILL.md` の共通処理を使う。Pixel準備・同意・イベント名は設定時に確認。6件分割は実装方針で、ベンダー上限ではない |
| パーソナライズ | `fetchPersonalization` はあるが自動描画なし | `fetchPersonalization(config, data, ok, ng)`（bundle） / `personalization` 設定で `trackEvent` の送信先が RT に変わる | 公式。W2・W4 |
| 自動付与項目 | 手動 | `td_*` が自動付与（`web-sdk/SKILL.md` §8-5）。`td_ssc_id` は含まれない | bundle・実測 |
| セッション | 自前（`session-management/SKILL.md`） | 自前。`td_session_id` は将来版で付与と公式に記載 | 既存の仕組みを流用 |
| stub のメソッド | v4: 16（collectTags・fetchPersonalization 含む） | 16（`set` `trackEvent` `trackPageview` `trackClicks` `addRecord` `setSignedMode` `setAnonymousMode` `blockEvents` `unblockEvents` `fetchGlobalID` `fetchServerCookie` `fetchUserSegments` `fetchPersonalization` `resetUUID` `collectTags` `ready`） | 公式の `s` 配列。`ready` は配列にあるだけで動かない |

## 2-1. 送信データ・送信経路の差分

1. **`personalization` を設定したインスタンスの計測イベントは records に送られない**: `trackEvent` / `trackPageview` とも P13N（`/public/{DB}/{table}`）への POST だけになる（bundle・実測）。DB 側の `pageviews` などを使う既存分析は、そのままでは止まる。§3-5 の2インスタンス構成か、CSM と取り込み経路を決めてから移す。例外として、Studio が描画した施策の表示・クリックは SDK が `td_c360_personalization.events` へ records で送る（bundle）。write key にこの DB への書き込み権限が要り、Network でも分析用 PV と区別して見る
2. **`td_user_agent` の末尾に `;WEBSDK/1.0.1` が付く**（bundle・実測）。UA の完全一致・末尾一致でボット判定や分類をしている SQL は結果が変わる
3. **移行元が 3.x の場合、UA 由来の列が空になることがある**: 3.x から web へ移した実案件では、移行後の行で `td_browser` / `td_browser_version` / `td_os` / `td_os_version` が NULL になった。4.4・web の本体にもこれらを送る処理は無い（bundle）。3.x 側の仕組みはこのリポジトリでは検証していないため、移行前後の保存レコードで確かめる。下流 SQL が `NOT regexp_like(td_browser, ...)` のように NULL を考慮しない条件を使っていると、NULL の行が集計から落ちる。生ログの件数は変わらないので件数監視では気づけない。必要なら `TD_PARSE_USER_AGENT(td_user_agent)` で再生成し、NULL 安全な条件に直す
4. **`td_ssc_id` / `td_global_id` は手動セットしないと送られない**（§2 の表）。移行前後で両列の充填率を比べる

## 3. コードの差し替え

### 3-1. 初期化

```javascript
// js 版
var td = new Treasure({
  host: 'ap01.records.in.treasuredata.com',
  cdpHost: 'cdp-tokyo.in.treasuredata.com',
  writeKey: 'YOUR_API_KEY',
  database: 'DATABASE',
  startInSignedMode: true,
  sscDomain: 'YOUR_DOMAIN',
  sscServer: 'YOUR_SSC_DOMAIN',
  useServerSideCookie: true
});

// web 版（`web-sdk/SKILL.md` §3）
var td = new Treasure({
  writeKey: 'YOUR_WRITE_KEY',
  database: 'YOUR_DATABASE',
  host: 'YOUR_REGION_HOST',
  cdpHost: 'cdp-tokyo.in.treasuredata.com', // 移行元TokyoのPAPIリージョンを維持。他リージョンは対応値
  startInSignedMode: false, // 既存CMPの同意確定経路からSigned化する
  useServerSideCookie: true,
  sscDomain: 'YOUR_DOMAIN',
  sscServer: 'YOUR_SSC_DOMAIN', // js 版の値をそのまま移す
  personalization: { endpoint: 'YOUR_P13N_ENDPOINT', token: 'YOUR_WP13N_TOKEN' }
});
```

- `fetchUserSegments` は `cdpHost`（未指定の既定はUS `cdp.in.treasuredata.com`）を使う（bundle）。PAPIを維持する移行では既存の適切な値を**保持**する。Tokyoを含むUS以外でUS既定に落とさない。SDKで設定対応が確認できなければ移行を止めて確認する
- `sscServer` は web でも js 版と同じ意味で使われる（bundle・実測）。省くと `ssc.{sscDomain}` に変わるため、既存の SSC が別ホストなら取得に失敗する
- `personalization.endpoint` はホスト名だけを書く（例: `us01.p13n.in.treasuredata.com`）。SDK が `https://` と `/public/{DB}/{table}` を付ける（bundle）
- js 版で `storage`（`_td` Cookie の名前・ドメイン・期限）を指定していた場合は、同じ値を渡す。変えると `td_client_id` が新しく振り直される

### 3-2. PV

```javascript
// js 版
td.trackPageview(pvTable);

// web 版（Personalization 用）
td.trackEvent('events', { event_name: 'page_view' });
```

- `personalization` を設定したインスタンスで `td.trackPageview(pvTable)` を残しても、DB の `pageviews` には書かれず、P13N へもう1回送られるだけ（実測）。既存の分析が `pageviews` を使っている場合は、W7 で §3-5 の2インスタンス構成にするかを決める

### 3-3. 識別子

| 旧（js） | 新（web） |
|---|---|
| `td.client.track.uuid` | `td.getUUID()` |
| `td.client.host` | `td.config.host` |
| `td.client.writeKey` | `td.getWriteKey()` |
| `getCookieByName('_td_ssc_id')` | `tdSscId`（`fetchServerCookie` の成功時に保持） |
| `getCookieByName('_td')` | `getTdClientId()`（= `td.getUUID()`） |

- 右列はどれも SDK 読み込み後にしか使えない（スタブに無い）。`whenTdSdkLoaded` の後、または PV 以降の処理から呼ぶ

### 3-4. SSC

```javascript
// js 版（SSC あり）
var td = new Treasure({ ..., useServerSideCookie: true, sscDomain: 'x', sscServer: 'y' });
td.ready(function () {
  if (td.inSignedMode()) {
    td.set('$global', 'td_global_id', 'td_global_id');
    td.fetchServerCookie(fetchSscSuccessCallback, fetchSscErrorCallback);
  } else { fireEvent(); }
});
function fetchSscSuccessCallback(ssc) { td.set('$global', { td_ssc_id: ssc }); fireEvent(); }

// web版: web-sdk/SKILL.mdのstartWebTrackingAfterConsentを定義し、
// 既存CMPの「同意済み」分岐からだけ呼ぶ。未確定/拒否では呼ばない。
// 同関数内で whenTdSdkLoaded → Signed化 → td_global_idのセンチネル → collectTags
// → SSC取得 → td_ssc_idを$globalへ手動セット → firePageviewOnceの順に進める。
// td.ready は使わない（web 1.0.1 に実装が無い）。
// startWebTrackingAfterConsent(true);
```

### 3-5. DB にも残す場合（2インスタンス構成）

`personalization` を設定したインスタンスの計測イベントは records に送られないため（§2-1）、DB への記録を続けるなら personalization なしのインスタンスを別に作る。

```javascript
var TD_BASE_CONFIG = {
  writeKey: 'YOUR_WRITE_KEY',
  database: 'YOUR_DATABASE',
  host: 'YOUR_REGION_HOST',
  cdpHost: 'YOUR_REGION_CDP_HOST', // PAPI を使うなら移行元の値を保持（§3-1）
  startInSignedMode: false,
  useServerSideCookie: true,
  sscDomain: 'YOUR_DOMAIN',
  sscServer: 'YOUR_SSC_DOMAIN'
};
var td = new Treasure(Object.assign({}, TD_BASE_CONFIG, { // P13N 用（ページ先頭で作る）
  personalization: { endpoint: 'YOUR_P13N_ENDPOINT', token: 'YOUR_WP13N_TOKEN' }
}));
var tdRecords = null; // records（DB）用。同意後・読み込み後に作る

// 定義はここ。呼び出しは下の §6 への追加行で行う
function createRecordsInstance() {
  if (tdRecords) return;
  tdRecords = new Treasure(Object.assign({}, TD_BASE_CONFIG, { clientId: td.getUUID() }));
  tdRecords.setSignedMode();
  tdRecords.set('$global', 'td_global_id', 'td_global_id');
  tdRecords.collectTags({ vendors: TD_COLLECT_VENDORS });
}
```

`web-sdk/SKILL.md` §6 の `startWebTrackingAfterConsent` に、次の2箇所を足す。

```javascript
// whenTdSdkLoaded のコールバック内
    td.setSignedMode(); // SSC取得より前
    createRecordsInstance(); // 追加: Signed化の直後に records 用を作る
// fetchServerCookie の成功コールバック内
          if (tdSscId) {
            td.set('$global', { td_ssc_id: tdSscId });
            tdRecords.set('$global', { td_ssc_id: tdSscId }); // 追加
          }
```

- 両方をページ先頭で作ると、`_td` Cookie がまだ無い新規訪問者では、インスタンスごとに別の UUID が振られ、`td_client_id` が食い違う（Cookie は signed mode になるまで書かれないため。bundle・実測）。上のように P13N 側の `getUUID()` を `clientId` で渡して後から作ると一致する（実測）
- signed mode は Cookie で共有される。`$global` の値（`td_ssc_id`・センチネル・広告 Cookie）はインスタンスごとに持つので、上の追加行で `tdRecords` にもセットする
- PV は `tdRecords.trackPageview(pvTable)` と `td.trackEvent('events', page_view)` を同じ1回限りの関数から呼ぶ。送り先が違うので二重計上ではないが、どちらかを別の場所からも呼ばない
- この構成で RT 側のテーブルにもイベントが残るかは、RT の設定による。CSM に確認する（§6 #1）

## 4. 移行で残すもの・変えるもの・削除するもの

**残す**（設計はそのまま。API の差し替えだけ行う）
- ID 連携の送信ロジック（`id-sync` の各 sync 関数・`execIdSync`・`safeRun`）
- オーディエンス連携の保存と再利用（`loadStoredSegments` / `saveStoredSegments` / `sendStoredSegmentsFallback`）、1ページ1回の送信、PAPI の時間切れ処理
- クリック計測（`startClickTracking`）と広告 Cookie 収集（`collectTags`）
- 同意の分岐（`setSignedMode` / `setAnonymousMode` / `blockEvents`）
- セッション管理（`session-management` の `tdStorage*`）
- `sscServer` の設定値
- `td.set('$global', { td_ssc_id: ssc })`（SSC 成功時の手動セット）
- `td.set('$global','td_global_id','td_global_id')`（`fetchGlobalID` の前提。同意後の開始関数の中へ移す）

**変える**
- ローダー（URL と stub の配列）
- 初期化（PAPIの `cdpHost` と `sscServer` は保持。`pvTable` はWeb用イベントtableへ変更し、`personalization` を足す）
- 読み込み完了の待ち方（`td.ready` → `whenTdSdkLoaded`）
- PV（`trackPageview` → `trackEvent('events', page_view)`。DB にも残すなら §3-5）
- 識別子の取得（`td.client.*` → 公開 API）

**削除する**
- `td.ready(...)` の呼び出し（web 1.0.1 では動かない）
- 無条件の `setSignedMode()` / SSC開始は削除し、既存の同意分岐を維持してWeb用の開始関数へ統合する。同意チェック自体を削除しない
- 旧 js 版の `fireEvent` / `papi_fireEvent` 等、生成元の分岐関数（`web-sdk/SKILL.md` の実行部分に統合）

## 5. 移行で変わらないもの（本スキルの既存ルール）

- 同一サイトに td-js-sdk と td-web-sdk を併用しない（移行期間中も同じ）。PV の二重送信に加え、両方が `Treasure` という同じグローバル名を使う場合は、後から読み込まれた SDK がもう一方のスタブを乗っ取る。`new Treasure(...)` が意図しない版のインスタンスを返し、`collectTags` などの例外で初期化が途中で止まると、レコードは入り続けたまま ID 連携・PAPI だけが止まる。旧タグの停止と新タグの有効化は、同じ公開で行う
- Tapad は生成しない（連携解除済み）。
- 固定 write key は、Google DDP 用の TD 仕様値（`GOOGLE_DDP_WRITE_KEY`）だけ使う。それ以外は `td.getWriteKey()`
- ID 連携の `account` の接頭辞（`aws-us-` / `aws-tokyo-` / `idcf-`）は、v4 と web で正しいかを TD 側に確認する（既存の未確認事項）
- 第三者へのピクセル・セグメント送信は、同意の後にだけ行う

## 6. 移行時の確認事項（ユーザー・CSM に確認してから実装する）

1. **イベントの取り込み先（W4）**: `personalization` を設定したインスタンスの計測イベントは records に送られない（bundle・実測。施策の表示・クリックだけは `td_c360_personalization` へ送られる）。既存の分析（DB のイベントテーブル）を維持するなら、§3-5 の2インスタンス構成にするか、RT 側の取り込み経路で足りるかを CSM と決める
2. **同意と `startInSignedMode`（W6）**: Web/RT経路は `false` で初期化し、既存CMPの同意確定後に開始関数を呼ぶ。未確定・拒否・撤回でSigned化やSSC/広告連携が始まらないことを確認する。dataLayerは非PIIの許可フィールドだけ抽出し、既存イベントタグも棚卸しする
3. **`td_global_id`**: 確定（bundle・実測）。web でもセンチネルの `set` を残す。無いと `fetchGlobalID` が失敗し、`gid` を使う ID 連携が止まる。確認するのは、移行後のレコードに `td_global_id` の実値が入ることだけ
4. **`td.getUUID()` の値**: 確定（実測）。`_td` Cookie を読むため、js 版と同じ値になる。js 版で `storage` を変えていた場合だけ、同じ設定を渡したかを確認する
5. **SSC の構成**: 確定（bundle・実測）。`sscServer` は web でも使われる。js 版の値をそのまま移す。`td_ssc_id` は手動セットが必要
6. **PV の送り先（W7）**: `events` と `pageviews` のどちらを使うか。既存分析の参照先に合わせる。`pageviews` を DB に残すなら §3-5
7. **Beta の扱い**: Web SDK は Beta。本番利用の可否と、サポート範囲を担当に確認する
8. **接続情報（W2）**: P13N endpoint と WP13n-Token は、CSM から受け取る（リージョン依存）。endpoint はホスト名だけ
9. **ID 連携・オーディエンス連携の要否**: Personalization Studio の移行で、既存の広告ピクセル（Google DDP など）を残すかを決める。残す場合は、この表の差し替えを適用して動作を確認する
10. **Snapchat の取得キー**: collectTags の `snapchat` が取得するキーの値を、実機で確認する（既存の未確認事項）
11. **下流 SQL の棚卸し**: §2-1 の列の差分（UA 末尾、3.x からの UA 由来列、`td_ssc_id` / `td_global_id`）を使っているワークフロー・セグメント・ダッシュボードを、TD 側のプロジェクトを検索して洗い出す。移行前に直すか、移行後に件数でなく列の充填率で監視する
12. **sandbox iframe から送る場合**: Shopify の Custom Pixel など origin が `null` の sandbox iframe からは、P13N の CORS preflight が通らないことがある（records は通る）。該当する経路があれば、その経路だけ records へ送るか、サーバー経由（`../server-side/SKILL.md`）にする

## 7. 移行手順（チェックリスト）

1. Step −1 で「Personalization Studio を使う」を選ぶ。既存タグがあれば、ユーザーに貼ってもらう（W3）
2. 既存タグから、残す機能（ID 連携・オーディエンス連携・クリック・収集・同意・セッション）を洗い出す。ユーザーに確認する
3. §6 の確認事項を、先に回答してもらう
4. `web-sdk/SKILL.md` の手順で、web 版のタグを組む（ローダー・初期化・読み込み完了の待ち方・識別子・PV）
5. §3 の差し替えを、残す機能に適用する。`td.ready` が残っていないことを確認する
6. 出荷前チェック（`web-sdk/SKILL.md` §10）
7. 同じサイトから td-js-sdk のローダーと `td.trackPageview` を外してから、web 版を公開する（併用させない。§5）
8. 検証: DevTools の Network で、P13N への POST と（§3-5 の場合）records への POST を確認。PV が送り先ごとに1ページ1回であること。records のレコードに `td_ssc_id`（SSC 使用時）と `td_global_id` が入り、`td_client_id` が移行前の `_td` Cookie と同じであること。web 1.0.1 は Console に何も出さない（ログ関数が空。P13N の失敗も表示されない。bundle）ため、Network の応答で判断する
9. 公開後: 下流の集計を、件数だけでなく列の充填率（`td_ssc_id`・`td_global_id`、3.x からなら `td_browser` など）でも確認する
