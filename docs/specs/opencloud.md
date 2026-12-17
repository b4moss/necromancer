# OpenCloud アップロード（WebDAV）— 現行仕様

| 項目 | 値 |
|------|-----|
| 状態 | **現行仕様**（[#61](https://github.com/b4moss/necromancer/issues/61) → `dev-v0.5.0`） |
| `provider` | `opencloud`（セクション名も `opencloud`） |
| 転送 | OpenCloud WebDAV（`/dav/spaces/<space-id>/`）+ curl + Basic |
| テスト仕様 | [plan_opencloud.md](../tests/plan_opencloud.md) |

本ファイルは OpenCloud アダプターの仕様正本。設定の利用者向け説明は [setup_config（ja）](./ja/setup_config.md) / [setup_config（en）](./en/setup_config.md)。例示は `app/config/upload.example.json`。Pydio Cells 用アダプター（`cells`）は残す。

----

## 1. 目的・範囲

ストレージサービス depo-me が Pydio Cells から **OpenCloud**（ownCloud Infinite Scale 系）へ移行したため、アップロード接続先を切り替える。OpenCloud も WebDAV を提供するため、既存の Cells 用アダプター（`app/lib/cells.py`）と同じ方式（curl + MKCOL / PUT + Basic）で対応する。

### 入っているもの

| 項目 | 内容 |
|------|------|
| 転送方式 | OpenCloud **WebDAV**（`/dav/spaces/<space-id>/`） |
| 実装 | `app/lib/opencloud.py` + `upload_adapter.OpenCloudUploader` |
| 認証 | **Basic**（username + OpenCloud アプリトークンを `password` に載せる） |
| 設定キー | `endpoint` / `username` / `password` / `upload_folder` / `delete_after_upload` |
| endpoint | スペース込み（例: `https://<host>/dav/spaces/<space-id>/`）。末尾 `/`。space-id には `$` が含まれることがある |
| 公開契約 | `upload_directory` / `upload_file` / `upload_pdf` のみ |

### Cells との主な違い

| 項目 | Cells | OpenCloud |
|------|-------|-----------|
| endpoint | `/dav/<workspace-slug>/` | `/dav/spaces/<space-id>/` |
| password | パスワードまたは PAT | **アプリトークン（App Token）** |
| MKCOL 201 | 成功 | 成功 |
| MKCOL 405 | 既存 → 成功 | 既存 → 成功 |
| MKCOL 409 | 既存相当として成功扱い可 | **親欠落 → 失敗**（親から順に MKCOL） |
| 接続確認 | HEAD | **PROPFIND Depth: 0**（または HEAD）。2xx / 207 を OK |

### 入っていないもの（スコープ外）

- OpenCloud 固有 REST / Graph API
- OAuth2 / OIDC
- Dropbox / Google Drive
- アップロード契約の拡張（一覧・削除・共有リンク等）
- sumoto 実機スモーク（サーバー復旧後に別途）

----

## 2. 設定

```json
{
  "provider": "opencloud",
  "opencloud": {
    "endpoint": "https://<host>/dav/spaces/<space-id>/",
    "username": "your_username",
    "password": "your_opencloud_app_token",
    "upload_folder": "Scans/",
    "delete_after_upload": true
  }
}
```

- `space` 独立キーは設けない（endpoint に含める）
- `upload.json` は gitignore（認証情報をリポジトリに入れない）
- `password` には OpenCloud のアプリトークンを入れる
- 未知の `provider` は従来どおり Nextcloud へフォールバックする。`opencloud` / `cells` は未知扱いにしない
- curl は **引数リスト**で呼び出す（`shell=True` 禁止）。space-id の `$` をシェル展開させない。`-v` は使わない。認証情報をログ／標準出力に出さない

----

## 3. 実装パス（参照）

| パス | 役割 |
|------|------|
| `app/lib/opencloud.py` | WebDAV（curl）: 設定読込、接続確認、MKCOL、PUT、directory / pdf |
| `app/lib/upload_adapter.py` | `OpenCloudUploader` / `get_uploader_from_config()` の `opencloud` 分岐 |
| `app/lib/scan.py` | `--health` で `provider == "opencloud"` のとき接続確認 |
| `app/config/upload.example.json` | `opencloud` セクション例（プレースホルダのみ） |
| `tests/test_opencloud.py` / `tests/test_upload_adapter.py` | curl モック中心（pytest monkeypatch） |

----

## 4. 受け入れ条件

- [x] `provider: "opencloud"` で OpenCloud WebDAV へアップロードできる
- [x] `opencloud` セクションに 5 キーがあり、欠落／不正は `ValueError`
- [x] MKCOL は親から順。201 / 405 成功、409 / その他 / ステータス無しは失敗
- [x] PUT は 201 / 204 / 任意 2xx で成功
- [x] `delete_after_upload` が directory / pdf で動作する
- [x] `--health` で接続確認できる（PROPFIND Depth 0 または HEAD。2xx / 207 OK）
- [x] 認証情報・`-v` 出力がログに出ない。curl は argv リスト、`$` はそのまま
- [x] 既存 Cells / Nextcloud 経路が回帰しない
- [x] モック pytest が CI で緑

----

以上
