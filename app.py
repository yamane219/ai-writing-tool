"""AIライティングツールの画面。起動: streamlit run app.py"""

import os
from datetime import datetime
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values

from gemini_client import MODELS, GenerationError, stream_text
from tools import TOOLS, TOOLS_BY_ID, Tool, build_prompt, build_refine_prompt, system_prompt

ENV_PATH = Path(__file__).parent / ".env"
HISTORY_LIMIT = 20
INPUT_PREFIX = "input:"

state = st.session_state


def init_state() -> None:
    state.setdefault("results", {})  # ツールごとの最新の結果
    state.setdefault("errors", {})  # ツールごとの直近のエラー
    state.setdefault("history", [])  # 新しい順
    state.setdefault("pending", None)  # これから生成するプロンプト
    # 表示中でない入力欄の値はStreamlitが破棄するため、再代入して保持する
    for key in list(state.keys()):
        if str(key).startswith(INPUT_PREFIX):
            state[key] = state[key]


def load_api_key() -> str:
    """.env を毎回読み直すので、キーを書き換えても再起動は不要。"""
    return (dotenv_values(ENV_PATH).get("GEMINI_API_KEY") or os.environ.get("GEMINI_API_KEY") or "").strip()


# --- サイドバー ---------------------------------------------------------------


def render_sidebar() -> tuple[Tool, str, str]:
    with st.sidebar:
        st.title("✍️ AIライティング")
        tool_id = st.radio(
            "ツール",
            [tool.id for tool in TOOLS],
            format_func=lambda i: f"{TOOLS_BY_ID[i].icon} {TOOLS_BY_ID[i].name}",
            key="tool_id",
        )
        st.divider()
        model = st.selectbox("モデル", list(MODELS), format_func=MODELS.get, key="model")
        api_key = load_api_key()
        if not api_key:
            api_key = st.text_input(
                "Gemini APIキー",
                type="password",
                help="ページを閉じると消えます。毎回の入力を省くには .env に設定してください。",
            ).strip()
        st.caption("⚠️ 無料枠では、入力内容がGoogleの製品改善に使われます。機密情報や個人情報は入力しないでください。")
        render_history()
    return TOOLS_BY_ID[tool_id], model, api_key


def render_history() -> None:
    if not state.history:
        return
    with st.expander(f"履歴({len(state.history)}件)"):
        st.caption("ページを再読み込みすると消えます。")
        for i, item in enumerate(state.history):
            st.button(
                f"{TOOLS_BY_ID[item['tool_id']].icon} {item['time']} {item['title']}",
                key=f"history:{i}",
                on_click=restore,
                args=(item,),
                width="stretch",
            )


def restore(item: dict) -> None:
    state.tool_id = item["tool_id"]
    state.results[item["tool_id"]] = item
    state.errors.pop(item["tool_id"], None)


# --- 入力 ---------------------------------------------------------------------


def render_inputs(tool: Tool, api_key: str) -> None:
    values = {}
    for field in tool.fields:
        key = f"{INPUT_PREFIX}{tool.id}:{field.key}"
        label = f"{field.label} :red[*]" if field.required else field.label
        if field.kind == "select":
            values[field.key] = st.selectbox(label, field.options, key=key)
        elif field.kind == "area":
            values[field.key] = st.text_area(label, placeholder=field.placeholder, height=160, key=key)
        else:
            values[field.key] = st.text_input(label, placeholder=field.placeholder, key=key)

    if st.button("生成する", type="primary", width="stretch", key="generate"):
        missing = [f.label for f in tool.fields if f.required and not values[f.key].strip()]
        if missing:
            st.warning(f"「{'」「'.join(missing)}」を入力してください。")
        elif not api_key:
            st.warning("Gemini APIキーを設定してください。")
        else:
            state.pending = build_prompt(tool, values)


# --- 生成と結果表示 -----------------------------------------------------------


def generate(tool: Tool, model: str, api_key: str, prompt: str) -> None:
    text, error = "", None
    with st.spinner("生成中です。完了までそのままお待ちください…"):
        box = st.empty()
        try:
            for chunk in stream_text(api_key, model, system_prompt(tool), prompt):
                text += chunk
                show_text(box, tool, text)
        except GenerationError as e:
            error = str(e)

    if not text.strip() and error is None:
        error = "文章が生成されませんでした。入力内容を変えてお試しください。"
    state.errors[tool.id] = error
    if text.strip():  # 途中で失敗しても、届いた分は残す
        text = text.strip()
        item = {
            "tool_id": tool.id,
            "prompt": prompt,
            "text": text,
            "title": text.splitlines()[0].strip("#* ")[:16],
            "time": datetime.now().strftime("%H:%M"),
        }
        state.results[tool.id] = item
        state.history = [item, *state.history][:HISTORY_LIMIT]


def show_text(target, tool: Tool, text: str) -> None:
    if tool.markdown:
        # $ が数式として解釈され、金額などの表示が崩れるのを防ぐ
        target.markdown(text.replace("$", r"\$"))
    else:
        target.code(text, language=None, wrap_lines=True)


def render_result(tool: Tool, api_key: str) -> None:
    if error := state.errors.get(tool.id):
        st.error(error)
    result = state.results.get(tool.id)
    if not result:
        if not error:
            st.info("左の欄に入力して「生成する」を押すと、ここに結果が表示されます。")
        return

    text = result["text"]
    if tool.markdown:
        preview, source = st.tabs(["プレビュー", "コピー用"])
        show_text(preview, tool, text)
        source.code(text, language=None, wrap_lines=True)
    else:
        show_text(st, tool, text)

    count = len("".join(text.split()))
    info, download = st.columns([2, 1], vertical_alignment="center")
    info.caption(f"{count:,}文字(空白と改行を除く)・右上のアイコンでコピーできます")
    download.download_button(
        "保存",
        text,
        file_name=f"{tool.id}_{datetime.now():%Y%m%d_%H%M}.{'md' if tool.markdown else 'txt'}",
        width="stretch",
    )

    with st.form("refine", clear_on_submit=True):
        st.text_input("修正指示", placeholder="例: もっと短く / 具体例を増やして", key="refine_text")
        st.form_submit_button("この指示で書き直す", on_click=request_refine, args=(result, api_key))


def request_refine(result: dict, api_key: str) -> None:
    instruction = state.refine_text.strip()
    if not instruction:
        return
    if not api_key:
        state.errors[result["tool_id"]] = "Gemini APIキーを設定してください。"
        return
    state.pending = build_refine_prompt(result["prompt"], result["text"], instruction)


def main() -> None:
    st.set_page_config(page_title="AIライティングツール", page_icon="✍️", layout="wide")
    init_state()
    tool, model, api_key = render_sidebar()

    st.header(f"{tool.icon} {tool.name}")
    st.caption(tool.description)
    if not api_key:
        st.info(
            "はじめに、[Google AI Studio](https://aistudio.google.com/apikey) でAPIキーを取得し、"
            "`.env` に設定するか、サイドバーに入力してください。"
        )

    left, right = st.columns([2, 3], gap="large")
    with left:
        render_inputs(tool, api_key)
    with right, st.empty().container():
        if state.pending:
            prompt, state.pending = state.pending, None
            generate(tool, model, api_key, prompt)
            st.rerun()
        render_result(tool, api_key)


main()
