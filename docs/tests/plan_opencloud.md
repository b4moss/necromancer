# OpenCloud WebDAV ドライバー — テスト仕様

関連仕様: [opencloud.md](../specs/opencloud.md) / Issue [#61](https://github.com/b4moss/necromancer/issues/61)

`provider: "opencloud"` のとき、既存 Nextcloud / Cells と同契約で OpenCloud WebDAV（`/dav/spaces/<space-id>/` + curl + Basic）へアップロードする。

氷山パターン: CI は curl モック（`subprocess.run` を pytest monkeypatch。追加モックライブラリは使わない）。実機スモークは Acceptance（手動可・スコープ外可）。

テスト用 endpoint はプレースホルダのみ（実ホスト名・UUID・トークンを書かない）。space-id に `$` を含む例を使い、argv にそのまま渡ることを確認する。

----

## `load_opencloud_config`

- `upload.json` を読み、`opencloud` セクションを dict で返す。
- 必須キー: `endpoint` / `username` / `password` / `upload_folder` / `delete_after_upload`。
- セクションが無い／dict でない／必須キー欠落・不正の場合は `ValueError`。

### テスト：正常系

- `provider="opencloud"` と妥当な `opencloud` セクションから endpoint / upload_folder 等が読める。

### テスト: 異常系

- `opencloud` が無い、または非 dict のとき `ValueError`。
- 必須キー欠落または不正値のとき `ValueError`。

----

## `create_remote_directory`（OpenCloud）

- `endpoint + remote_dir` に対し `MKCOL`（curl）。親セグメントから順に作成する。
- **201 / 405 → 成功**。**409 → 失敗**（親欠落）。その他 4xx/5xx・ステータス行無し → 失敗。
- curl は引数リスト。`-v` なし。認証情報は印刷しない。`$` を含む URL はそのまま argv に渡る。

### テスト：正常系

- HTTP 201 → True
- HTTP 405 → True（既存）
- ネストパスで親→子の順に MKCOL される

### テスト: 異常系

- HTTP 409 → False
- HTTP 401 / 500 → False
- ステータス行が無い → False

----

## `upload_file_to_opencloud`

- ローカルファイル存在確認。
- `remote_path` 省略時は `upload_folder + ファイル名`。
- `PUT`（curl）。201 / 204 / 任意 2xx で True。

### テスト：正常系

- ファイルあり・HTTP 201 → True
- ファイルあり・HTTP 204 → True
- `remote_path=None` で upload_folder が使われる（デフォルト remote path）

### テスト: 異常系

- ローカル欠落 → False
- HTTP 4xx/5xx → False

----

## `upload_directory_to_opencloud`

- ディレクトリ名をサフィックスに `upload_folder` 下へ MKCOL 後、全ファイルを PUT。
- `delete_after_upload` は設定または引数。成功時にローカル削除可。

### テスト：正常系

- 複数ファイルがアップロードされる（内部関数モック）
- `delete_after_upload=True` でローカル削除

### テスト: 異常系

- リモート dir 作成失敗 → False
- 空ディレクトリ → False

----

## `upload_pdf_to_opencloud`

- PDF を `upload_folder + ファイル名` で PUT。成功時 `delete_after_upload` ならローカル削除。

### テスト：正常系

- 成功 → True
- `delete_after_upload=True` でローカル削除

### テスト: 異常系

- ファイル欠落 → False

----

## `test_opencloud_connection`

- endpoint へ **PROPFIND Depth: 0**（または HEAD）。**2xx / 207** を OK。

### テスト：正常系

- HTTP 207 → True
- HTTP 200 → True

### テスト: 異常系

- HTTP 500 → False
- ステータス行無し → False

----

## curl 呼び出し契約（argv / 秘密情報）

### テスト：正常系

- `subprocess.run` の第 1 引数は list（`shell=True` にしない）
- argv に `-v` が無い
- endpoint 内の `$` が展開されずそのまま渡る
- 標準出力・印刷に username/password（トークン）が含まれない

----

## `get_uploader_from_config`（opencloud）

- `provider="opencloud"` のとき OpenCloudUploader を返す。
- 未知 provider は従来どおり Nextcloud フォールバック（`opencloud` / `cells` は未知にしない）。

### テスト：正常系

- `provider="opencloud"` → OpenCloudUploader

### テスト: 異常系

- `provider="dropbox"` → NextcloudUploader + 警告（既存契約）

----

## `--health`（opencloud）

- `provider == "opencloud"` のとき `test_opencloud_connection` を実行する。

### テスト：正常系

- 接続 OK なら reachable: true

### テスト: 異常系

- 接続 NG なら reachable: false（全体 health も False）

----

## 手動スモーク（Acceptance・スコープ外可）

1. `upload.json` に `provider: "opencloud"` とスペース込み endpoint を設定
2. 接続確認（PROPFIND / HEAD）が成功する
3. 小さなファイルまたはディレクトリのアップロード（PUT / MKCOL）が成功する
4. 認証情報はリポジトリ・ログに入れない

認証情報が無い環境ではスモークはブロッカーとせず、モック pytest のみで CI を進める。

----

以上
