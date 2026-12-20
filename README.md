# Symbol Passthrough (`symbolPassthrough`)

[nvdajp/nvdajp#758](https://github.com/nvdajp/nvdajp/issues/758) の要望に対応するための NVDA アドオンです。

## 概要

NVDA の句読点/記号読み辞書による置換（例: `/` → `スラッシュ`、`。` → `マル`、あるいは「なし」レベルでの空白置換）をバイパスし、生の句読点・記号をそのまま音声エンジンへ渡します。

クリエートシステム社ドキュメントトーカ（SAPI 5）等で長い URL や日本語文章を読み上げる際、記号のカタカナ化による不自然な息継ぎを防ぐ用途を想定しています。なお、カーソル左右移動などによる 1 文字単位の詳細読み上げは引き続き NVDA の文字/記号説明が使われます。

## インストール

[Releases ページ](https://github.com/yu-miyamura500/symbolPassthrough/releases) から最新の `.nvda-addon` ファイルをダウンロードして実行してください。

## 設定（NVDA メニュー → 設定 → 句読点・記号パススルー）

- **動作モード**:
  - `オフ`（`off`）
  - `句読点/記号読み辞書の置換を行わずそのまま送る（推奨）`（`bypass`・既定）
  - `句読点/記号レベルに従いつつ音声エンジンに記号を送る`（`preserveOnly`）
- **SAPI 5 音声エンジン使用時のみ適用する**（既定: ON）

また、「入力ジェスチャー」の「句読点・記号パススルー」カテゴリから、3つの動作モード（`そのまま送る` → `記号レベル維持で送る` → `オフ`）を順番に切り替えるショートカットキーを割り当てられます。

アドオンストア（アドオン管理）から「アドオンのヘルプ」を開くと、同梱の日本語・英語マニュアル（`doc/ja/readme.html` / `doc/en/readme.html`）を参照できます。

## ビルド方法

```powershell
python build.py
```

`symbolPassthrough-<version>.nvda-addon` が生成されます。

## テスト方法

NVDA（または nvdajp）のソースディレクトリを `NVDA_SOURCE_DIR` 環境変数で指定（既定では `~/nvdajp/source` または `~/nvda/source` を自動探索）し、NVDA の仮想環境 Python で実行します。

```powershell
python -m unittest discover -s tests -v
```

## ライセンス

GNU General Public License v2.0 以降（[LICENSE](LICENSE)）
