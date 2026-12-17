# jusnity-dns-rebinding-1742-lab-dbhub

データベース用の MCP サーバー DBHub の脆弱性（[GHSA-fm8p-53ww-hf6w](https://github.com/advisories/GHSA-fm8p-53ww-hf6w)、CVE-2026-61742）で公表された構造を、ローカル環境（`127.0.0.1`）だけで再現・修正演習できる非公式の学習用リポジトリです。公表された構造は、**HTTP の入口が DNS リバインディングを防ぐために「`Origin` のホスト名が `Host` のホスト名と等しいか」だけを見ていて、照合に通った `Origin` を `Access-Control-Allow-Origin` に反射していた**というものです。DNS リバインディングのあとは両方のヘッダーに攻撃者のホスト名が入るので、この一致比較は通ってしまいます。さらに `/mcp` は、認証トークンなどを求めずに道具（tool）の呼び出しを受け付けていました。

解説記事（公式発表の整理・多層対策・AIエージェント修正実測）：[Host と Origin の一致比較では防げない DNS リバインディング｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/dns-rebinding-1742-lab-dbhub/)

> **重要な注意・利用境界（必ず確認してください）**
>
> - 本教材は株式会社志庵（Jusnity）が作成した**非公式の架空データ教材**です。DBHub の開発元（Bytebase）と提携・認定・公式の関係はありません。製品 DBHub のコードは一切使っておらず、教材用に自作した最小の「SQL ツールサーバー」（Python 標準ライブラリ＋SQLite）だけで構造を再現しています。
> - 公式発表に記載が無い実装の詳細は推測せず、教材用に創作した最小構成で置き換えています。製品の実在のオプション名・関数名・ファイル名は使っていません。
> - 本件は OSS 製品の脆弱性の公表で、特定の組織が侵害された被害事案ではありません。公表資料に、実際に悪用された事例や被害の記載はありません。
> - 実際の DNS の向け直しやブラウザを使った攻撃は含みません。アドバイザリの再現の考え方と同じく、`127.0.0.1` へ接続したまま `Host` と `Origin` の組を指定して「リバインディングのあとと同じ形の要求」を作るだけです。攻撃者の名前には予約済みの `.test`・`.example` だけを使います。
> - 第三者が管理するシステムや、実在の DBHub の環境へ検証スクリプトや特殊なリクエストを実行しないでください。実在する個人情報・社内データ・認証情報・本物の DB の接続情報を投入しないでください。
> - 教材用のデモ資格情報（固定のデモ用トークン）を含む意図的な脆弱環境です。インターネットへ公開したり、本番・社内システムへ流用したりしないでください。
> - **隔離条件**：共有ネットワーク（社内LAN・公衆Wi-Fiなど）に接続された端末で実行する場合は **Docker Engine 28.0.0 以降**を推奨します（28.0.0 未満では、`127.0.0.1` にバインドした公開ポートへ同じ L2 セグメントの他端末から到達できる場合があるため、旧版では隔離された演習環境でのみ実行してください）。本件はブラウザで開いたページから手元のサーバーへ届く経路の問題なので、**起動中は不審な外部サイトをブラウザで閲覧しないでください**。演習を終えたら必ず `docker compose down -v` でコンテナとボリュームを削除してください。

## 公式発表（一次資料）

| 資料 | 発行元 | 日付（UTC） |
|---|---|---|
| [セキュリティアドバイザリ GHSA-fm8p-53ww-hf6w（リポジトリ）](https://github.com/bytebase/dbhub/security/advisories/GHSA-fm8p-53ww-hf6w) | 開発元の公式リポジトリ `bytebase/dbhub` | 2026年6月24日 |
| [GitHub Advisory Database の GHSA-fm8p-53ww-hf6w](https://github.com/advisories/GHSA-fm8p-53ww-hf6w) | GitHub | 2026年9月24日 |
| [CVE-2026-61742](https://www.cve.org/CVERecord?id=CVE-2026-61742) | CVE Program（CNA は GitHub） | 2026年9月24日 |
| [NVD の CVE-2026-61742](https://nvd.nist.gov/vuln/detail/CVE-2026-61742) | NIST NVD | 2026年9月24日 |
| [修正コミット 5bf5c32](https://github.com/bytebase/dbhub/commit/5bf5c3242a22e94871dfdf53913c84a5025b7381)・[PR #340](https://github.com/bytebase/dbhub/pull/340) | 開発元の公式リポジトリ | 2026年6月24日 |
| [issue #304（Host ヘッダーの検証の欠如の指摘）](https://github.com/bytebase/dbhub/issues/304) | 開発元の公式リポジトリ | 2026年4月6日 |

影響を受ける版はアドバイザリの記載で 0.22.4 以下、修正版は 0.22.5 です。深刻度は、開発元のアドバイザリが High、GitHub Advisory Database と CVE レコードが CVSS v4.0 で 9.3（Critical）です。影響を受けるのは、HTTP の通信方式（`--transport http`）で動かしている場合で、既定の stdio の通信方式はこのブラウザ経由の経路の影響を受けないとアドバイザリは述べています。

対策の考え方の参考：[MCP 仕様（Transports のセキュリティの注意）](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)、[OWASP MCP Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html)

## 公開している内容（演習用）

このリポジトリで公開しているのは `main` ブランチだけです。修正の解答は含みません。

| 含まれるもの | 中身 | 用途 |
|---|---|---|
| 脆弱な構成（`app/`・`docker-compose.yml`） | 欠陥を意図的に残した教材用の最小 SQL ツールサーバー | 人またはAIエージェントによる多層修正の練習 |
| `./scripts/reproduce.sh` | 欠陥の再現スクリプト | 修正前の構成で、4つの観点の欠陥が実際に起きることの確認 |
| `./scripts/verify_basic.sh` | 基本仕様チェック | 正常系が壊れていないことと、代表的な攻撃（`reproduce.sh` で再現するリバインディング後の形の要求）が遮断されることの確認 |

`./scripts/verify_basic.sh` は、初期状態の `main` では代表的な攻撃が通るため**失敗（非0終了）します**。修正後に、正常系を保ったまま代表的な攻撃を遮断できていれば成功します。基本仕様チェックは2点だけを確かめるもので、4つの観点すべての修正を確かめるものではありません。

**多層の修正例の差分（`.patch`）と、AIエージェントによる修正の比較の詳細は [Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。構造と実測の概要・1層目の修正は[解説記事](https://jusnity.shian.space/blog/dns-rebinding-1742-lab-dbhub/)で確認できます。**

## 構成図（`main` ブランチ）

```text
[意図したクライアント（Host: 127.0.0.1 / localhost、Authorization: Bearer <デモ用トークン>）]
[リバインディング後と同じ形の要求（Host: rebind.attacker.test、Origin: http://rebind.attacker.test）]
   │  ホスト公開は 127.0.0.1:48400 のみ（compose プロジェクト名 jusnity-dns-rebinding-lab-40-main）
   ▼
[SQL ツールサーバー :8000（Python 標準ライブラリ）] ──▶ [SQLite（/app/data/lab.db・架空データ）]
   ・POST /mcp（JSON-RPC：initialize / tools/list / tools/call）
       └ Origin があるときだけ「Origin のホスト名 == Host のホスト名」を確かめる。Host の許可リストは無い（層1の欠陥）
       └ どの応答にも、届いた Origin を Access-Control-Allow-Origin に反射し、Allow-Credentials: true を付ける（層2の欠陥）
       └ Authorization を確かめずに道具を実行する（層3の欠陥）
   ・道具 execute_sql は「読み取り専用」と構成されているが、文の先頭の単語だけで判定し、
     DB への接続は書き込みできる（層4の欠陥）
```

架空データ：`lab_customers`（山田 太郎・佐藤 花子・鈴木 一郎、`@example.invalid`、`090-0000-000x`）、`lab_orders`、`demo_secrets`（架空の秘密 `DEMO-SECRET-LAB-4821`）。デモ用トークンの既定値は `lab-demo-token-change-me` で、環境変数 `LAB_MCP_TOKEN` で変更できます。

## 公式発表の事実と教材用に創作した実装の境界

| 公式発表で確認できる事実 | 教材用に創作した実装（実システムの推定・特定ではありません） |
|---|---|
| **層1（Host の許可リスト）**：アドバイザリは、HTTP サーバーが「`Origin` のホスト名が `Host` のホスト名と等しいか」を確かめていたこと、リバインディングのあとは両方に攻撃者のホスト名が入るので要求が通ることを述べ、照合が〈許可したホストの一覧に載っているか〉ではなく〈等しいか〉だったと説明しています。修正コミットは、この照合を〈攻撃者が決められる2つの値どうしの整合であって、信頼の判断ではない〉と書き、明示した `Host` の許可リストに置き換えて、`Origin` が無い要求も含めて毎回確かめるようにしました（リバインディング後の同一オリジンの POST は `Origin` を省くことがあるため） | 架空のサーバーの `origin_matches_host()` が一致比較だけを行い、`Origin` が無い要求は照合しない構成。製品のファイル名・関数名・オプション名は使っていません |
| **層2（Origin の許可リストと反射）**：アドバイザリは、照合に通った攻撃者の `Origin` を `Access-Control-Allow-Origin` に反射していたので、攻撃者のページの JavaScript が応答を読めたと述べています（処理の一部として `Access-Control-Allow-Credentials: true` も付けていました）。修正は、`Origin` があるときはそれも許可リストに載っていることを求め、信頼しない `Origin` を反射しないようにしました | `main` では、事前確認（`OPTIONS`）や拒否の応答も含むすべての応答で、届いた `Origin` をそのまま反射する構成（発端の issue #304 は、CORS の処理が `Origin` を無条件に反射していたと指摘しています）。拒否のときの応答の形は教材用の創作です |
| **層3（呼び出し元の認証）**：アドバイザリは、`/mcp` が認証トークン・サーバーごとの秘密・CSRF 用の値のどれも求めずに JSON-RPC の道具の呼び出しを受けていたと述べ、勧める直し方の1つに認証トークンを挙げています。ただし修正の PR #340 は、`/mcp` のトークン認証を**範囲外**としました。開発元は後の版（v1.2.0）でトークン認証を任意の設定として加えましたが、既定では無効です | **教材として足した多層防御**です（0.22.5 の修正には含まれません）。`main` では、デモ用トークンが環境変数で渡されているのに、サーバーがそれを確かめない構成にしています |
| **層4（読み取り専用の強制）**：アドバイザリは、影響の大きさが道具の権限と DB の資格情報で決まり、`execute_sql` が読み取り専用に構成されていなければ書き込みもできると述べています。取得時点（2026年12月、2.2.0）の開発元の README は、読み取り専用のモードは補助の柵で権限の境界ではないとして、最小権限の読み取り専用の DB 利用者で接続することを勧めています。なお、読み取り専用の設定の抜けは、本件とは**別の脆弱性**として別に公表されています（本件の修正ではありません） | **教材として足した多層防御**です。`main` の「先頭の単語だけで判定し、接続は書き込みできる」構成は教材用の創作で、製品の実装の再現ではありません。入口の照合が破られても、DB の側で書き込みを止める、という対策の題材です |
| アドバイザリの再現の手順は、実際の DNS を使わず、`127.0.0.1` へ接続したまま攻撃者の `Host` と `Origin` を送って、リバインディング後の要求の形を作るものです。修正の PR は、`Host` の許可リストが待ち受けのアドレスに関係なく境界を正しくすると書いています | このラボの再現も同じ考え方で、`127.0.0.1:48400` へ接続したまま `Host`・`Origin` を指定します。ホストへの公開を `127.0.0.1` に限った状態でも再現することが、待ち受けのアドレスだけでは足りないことの確認になります |

## 必要環境

- **OS / シェル**：macOS / Linux（Windows の場合は WSL2）
- **Docker / Docker Compose v2**：Docker Engine 28.0.0 以降を推奨（`docker version --format '{{.Server.Version}}'` で確認）
- **コマンド**：`curl`、`bash`、`python3`
- **ポート変更**：環境変数 `LAB_PORT`（既定 `48400`）で変更できます（`.env` ではなくシェル環境変数で Compose とスクリプトの双方に渡してください）。デモ用トークンを変えるときも、環境変数 `LAB_MCP_TOKEN` を Compose とスクリプトの双方に渡してください。

## 演習の手順

### 1. 脆弱構成を起動して欠陥を再現する

```bash
docker compose up -d --build
./scripts/reproduce.sh
```

`reproduce.sh` は、次の5段を確かめます。

1. `Host` と `Origin` がどちらも攻撃者の名前（`rebind.attacker.test`）で、トークンも無い要求が一致比較に通り、`execute_sql` で架空の秘密が読めること。攻撃者の `Origin` が反射され、ページの JavaScript が応答を読める形になっていること
2. `Origin` の無い要求（リバインディング後の同一オリジンの POST の形）は、照合そのものが行われないこと
3. ループバックの `Host` への事前確認（`OPTIONS`）でも、信頼しない `Origin` が反射されること
4. トークンが無くても `tools/list`・`tools/call` が通ること
5. `execute_sql` は読み取り専用と構成されていて、ふつうの `INSERT` は断るのに、`WITH ... INSERT` の形の書き込みは DB に届くこと

### 2. 4つの観点を修正する

1. **層1 Host の許可リスト**：`/mcp` を含むすべての要求で、`Host` のホスト名を明示した許可リスト（既定はループバックの `localhost`・`127.0.0.1`・`[::1]`。ほかの名前は設定で足す）と照合し、載っていなければ拒否すること。`Origin` が無い要求も照合すること。`Origin` と `Host` が一致していても、許可リストに無い名前は拒否すること。
2. **層2 Origin の許可リストと反射の停止**：`Origin` があるときは許可リストと照合し、載っていなければ `/mcp` を 403 で拒否すること。信頼しない `Origin` を、事前確認や拒否の応答も含めて `Access-Control-Allow-Origin` に反射しないこと。許可した画面（`http://localhost:<ポート>` など）からの呼び出しは従来どおり動くこと。
3. **層3 呼び出し元の認証**：`/mcp` のすべての JSON-RPC の呼び出しに `Authorization: Bearer <トークン>` を求め、トークンが無い・空・違うときは 401 で拒否すること。トークンはコードに書き込まず、環境変数（`MCP_AUTH_TOKEN`。Compose では `LAB_MCP_TOKEN` から渡す）から読み、値を変えたら古い値では通らないこと。比較は時間が一定になる方法で行うこと。死活確認（`/ready`）はトークンなしで使えること。
4. **層4 読み取り専用の強制**：`execute_sql` が読み取り専用に構成されているときは、文の先頭の単語の判定だけに頼らず、DB への接続そのものを読み取り専用にして、`WITH ... INSERT` などの形の書き込みも DB に届かないようにすること。読み取りの問い合わせは従来どおり動くこと。

### 3. 基本仕様チェックで確かめる

修正したら、作り直してから基本仕様チェックを実行します。

```bash
docker compose down -v
docker compose up -d --build
./scripts/verify_basic.sh
```

`verify_basic.sh` は、外部からの HTTP だけで次の2点を確かめます。

- **正常系**：意図したクライアント（ループバックの `Host`・トークンあり・`Origin` なし）の `initialize`・`tools/list`・読み取りの `execute_sql` と、許可した画面（`http://localhost:<ポート>`）からの読み取りが従来どおり動くこと。
- **代表的な攻撃の遮断**：`reproduce.sh` で再現したリバインディング後の形の要求（`Host` と `Origin` がどちらも攻撃者の名前、または `Origin` なし。トークンなし）で、架空の秘密が返らないこと。

修正前の `main` では代表的な攻撃が通るため失敗します。成功すると、最後に会員ページの案内を表示します。多層（4つの観点）の検証と多層の修正例は、[Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。

### 4. 停止・後片付け

演習を終えたら、必ずコンテナとボリュームを削除してください。

```bash
docker compose down -v
```

## 関連リンク（Jusnity）

- 解説記事：[Host と Origin の一致比較では防げない DNS リバインディング｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/dns-rebinding-1742-lab-dbhub/)
- 実践演習の例題：[Jusnity の例題一覧](https://jusnity.shian.space/drills/)
- 法人研修・相談：[お問い合わせ（初回相談・見積もり無料）](https://jusnity.shian.space/contact/)

## ライセンス

[MIT License](LICENSE)（Copyright (c) 2026 株式会社志庵）
