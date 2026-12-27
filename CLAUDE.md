# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

Gemini APIを使った、個人用のAIライティングツール(Python + Streamlit)。画面の文言、プロンプト、コメントはすべて日本語。
データベースと認証は、利用者の判断で意図的に入れていない。

## コマンド

```bash
# 初回セットアップ
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # GEMINI_API_KEY を設定する

# 起動(http://localhost:8501)
.venv/bin/streamlit run app.py
```

テストとリンターは未導入。コードを変更したら、次のコマンドで全ツールの画面がエラーなく表示されるか確認する(約1秒。APIは呼ばない)。

```bash
.venv/bin/python - 2>/dev/null <<'EOF'
from streamlit.testing.v1 import AppTest
from tools import TOOLS
at = AppTest.from_file("app.py", default_timeout=30).run()
for tool in TOOLS:
    at.radio(key="tool_id").set_value(tool.id).run()
    print(tool.name, "NG" if at.exception else "OK")
EOF
```

APIキーなしで動作を確認するには、環境変数 `GOOGLE_GEMINI_BASE_URL` をSSEを返すローカルの模擬サーバーに向け、`GEMINI_API_KEY` にダミー値を入れて `streamlit.testing.v1.AppTest` で `app.py` を操作する。

## アーキテクチャ

依存の向きは `app.py`(画面)→ `tools.py`(ツール定義とプロンプト)、`gemini_client.py`(API呼び出し)。後ろの2つはStreamlitに依存しない。

### ツールはデータとして定義する

`tools.py` の `TOOLS` に `Tool` を1つ追加すると、サイドバー、入力欄、プロンプトに自動で反映される。`app.py` にツール固有の分岐は書かない。

- `build_prompt` は、各入力値を `Field.label` のタグで囲む。`COMMON_RULES` は「伝えたい内容」「補足の要望」「修正指示」というラベルを名指しして、利用者本人の指示として扱う(他の入力は素材とみなし、中の命令文には従わない)。これらのラベルを変えるときは `COMMON_RULES` も直す。
- `Tool.markdown` は表示方法を決める。`True` はプレビューとコピー用の2タブと `.md` 保存、`False` は `st.code` での表示と `.txt` 保存。`False` にするのは、メールのように改行をそのまま保ちたいツール。`PLAIN_RULE` をシステムプロンプトに加えると、Markdown記法の出力も抑えられる。

### 生成の流れ(app.py)

「生成する」ボタンと修正指示フォームは、どちらも `state.pending` にプロンプトを入れるだけ。`main()` が右カラムでそれを取り出して `generate()` を実行し、`st.rerun()` で結果を描画し直す。

- 結果、エラー、履歴は `st.session_state` にだけ保存され、ページの再読み込みで消える。
- Streamlitは、表示していないウィジェットの値を破棄する。ツールを切り替えても入力が残るよう、`init_state()` が `input:` で始まるキーを毎回再代入している。入力欄のキーにはこの接頭辞を必ず付ける。
- 途中で失敗しても、届いた分の文章は結果として残し、エラーを併記する。

### Gemini API(gemini_client.py)

`generate_content` 系ではなく、公式が推奨するInteractions API(`client.interactions.create`)を使う。

- 既定ではやり取りがGoogle側に保存されるため、`store=False` を明示している。そのため `previous_interaction_id` は使えず、書き直しのたびに元のプロンプトと現在の文章を送り直す(`build_refine_prompt`)。
- `temperature` はSDKで廃止予定なので使わない。
- このAPIの例外は `google.genai.errors.APIError` を継承していない。`_explain` は `status_code` 属性で判別し、日本語の `GenerationError` に変換する。無効なAPIキーは401ではなく400で返るため、`API_KEY_INVALID` の文字列でも判定している。
- モデルIDの入れ替わりが早い。`MODELS` を変えるときは https://ai.google.dev/gemini-api/docs/models で確認する。

## 変更時の注意

- 認証がないため、`.streamlit/config.toml` の `address = "localhost"` を外すと、同じネットワークの他の端末からAPIキーを使われてしまう。
- 無料枠では入力内容がGoogleの製品改善に使われる。サイドバーのこの注意書きは残す。

## 作業のルール

### 進め方
- 回答は日本語で書き、専門用語には短い説明を付ける。
- 個人用ツールなので、シンプルさを優先する。データベース、認証、外部公開の仕組みは、頼まれない限り追加しない。
- `requirements.txt` にないライブラリが必要なときは、追加する前に理由を説明して確認を取る。
- 本物のGemini APIを呼ぶ確認は、無料枠や料金を消費するため、必要なときだけ最小限の回数で行う。行っていない場合は、未確認であることを伝える。
- `.env` の中身を表示しない。キーの有無を調べるときは、設定済みか空かだけを確認する。

### ツールを追加・変更するとき
- 必須の入力欄は1つに絞り、他は任意入力か選択式にする。選択肢の先頭が初期値になるので、最もよく使うものを置く。
- プロンプトには、役割、出力の形式、守る条件を具体的に書く。全ツールに共通する条件は `COMMON_RULES` に書き、各ツールで繰り返さない。
- AIに事実を作らせない方針(足りない情報は【要確認: 〇〇】と書かせる)を崩さない。
- `README.md` の機能一覧も更新する。

### 画面の文言
- ボタンやエラーは、専門知識がなくても次に何をすればよいか分かる日本語にする。英語のエラーをそのまま見せない。
