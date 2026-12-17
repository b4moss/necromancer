# Nextcloud WebDAV ドライバー — テスト仕様

関連: [plan_pytest.md](./plan_pytest.md) の Nextcloud 節 / Issue [#63](https://github.com/b4moss/necromancer/issues/63)

`provider: "nextcloud"` のとき、curl + Basic で Nextcloud WebDAV へアップロードする。

氷山パターン: CI は curl モック（`subprocess.run` を pytest monkeypatch。追加モックライブラリは使わない）。

curl は **argv リスト**で呼び、`shell=True` は使わない。`-v` は付けない。印刷・ログに認証情報を出さない（`USERNAME:PASSWORD` で伏せる）。パスやパスワードに空白・記号（`$` など）があってもシェル展開されずそのまま渡る。

テスト用 endpoint / 認証情報はプレースホルダのみ（実ホスト名・UUID・実トークンを書かない）。

----

## `load_nextcloud_config`

- `upload.json` を読み、`nextcloud` セクションを dict で返す。
- `provider` が `"nextcloud"` 以外なら警告を出す。
- セクションが無い／dict でない場合は `ValueError`。

### テスト：正常系

- `provider="nextcloud"` と妥当な `nextcloud` セクションから endpoint / upload_folder 等が読める。

### テスト: 異常系

- `nextcloud` が無い、または非 dict のとき `ValueError`。

----

## `test_nextcloud_connection`

- endpoint へ HEAD（`curl -i -I`）。2xx〜3xx を OK。
- curl は引数リスト。`-v` なし。認証情報は印刷しない。

### テスト：正常系

- HTTP 200 → True

### テスト: 異常系

- HTTP 500 → False
- ステータス行無し → False

----

## `create_remote_directory`（Nextcloud）

- `endpoint + remote_dir` に対し `MKCOL`（curl）。
- **201 / 405 → 成功**。その他・ステータス行無し → 失敗。
- curl は引数リスト。`-v` なし。認証情報は印刷しない。特殊文字を含むパスはそのまま argv に渡る。

### テスト：正常系

- HTTP 201 → True
- HTTP 405 → True（既存）

### テスト: 異常系

- ステータス行が無い → False
- 明らかに失敗する 4xx/5xx（例: 401 / 500）→ False

----

## `upload_file_to_nextcloud`

- ローカルファイル存在確認。
- `remote_path` 省略時は `upload_folder + ファイル名`。
- `PUT`（curl）。2xx で True。ステータス無し時は returncode + `100.0%` フォールバック。
- curl は引数リスト。`-v` なし。認証情報は印刷しない。

### テスト：正常系

- ファイルあり・HTTP 201 → True
- ステータス無し・returncode 0・stderr に `100.0%` → True
- `remote_path=None` で upload_folder が使われる

### テスト: 異常系

- ローカル欠落 → False
- HTTP 4xx/5xx → False

----

## `upload_directory_to_nextcloud`

- ディレクトリ名をサフィックスに `upload_folder` 下へ MKCOL 後、全ファイルを PUT。
- `delete_after_upload` は設定または引数。

### テスト：正常系

- 複数ファイルがアップロードされる（内部関数モック）

### テスト: 異常系

- リモート dir 作成失敗 → False
- 空ディレクトリ → False

----

## `upload_pdf_to_nextcloud`

- PDF を `upload_folder + ファイル名` で PUT。成功時 `delete_after_upload` ならローカル削除。

### テスト：正常系

- 成功 → True
- `delete_after_upload=True` でローカル削除

### テスト: 異常系

- ファイル欠落 → False

----

## curl 呼び出し契約（argv / 秘密情報）

接続確認・MKCOL・PUT のいずれも同じ契約。

### テスト：正常系

- `subprocess.run` の第 1 引数は list / tuple（`shell=True` にしない）
- argv に `-v` が無い
- パスやパスワードに含まれる `$`・空白などの特殊文字が展開されずそのまま渡る
- 標準出力・印刷に username / password が含まれない（`USERNAME:PASSWORD` でマスク）

### テスト: 異常系

- （契約違反の検知が目的のため、異常系は上記の否定として既存ステータス異常系で担保）

----

以上
