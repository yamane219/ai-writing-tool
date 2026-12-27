"""Gemini API(Interactions API)の呼び出しをまとめたモジュール。"""

from collections.abc import Iterator

from google import genai

# 表示名は2026年12月時点の情報。最新: https://ai.google.dev/gemini-api/docs/models
MODELS = {
    "gemini-helium": "Gemini Helium(標準・無料枠あり)",
    "gemini-4-hydrogen": "Gemini 4 Hydrogen(高性能・無料枠あり)",
    "gemini-4-carbon": "Gemini 4 Carbon(最高性能・有料のみ)",
}

TIMEOUT_SECONDS = 300


class GenerationError(Exception):
    """画面にそのまま表示できる日本語メッセージを持つエラー。"""


def stream_text(api_key: str, model: str, system: str, prompt: str) -> Iterator[str]:
    """文章を生成し、届いた分から順に返す。失敗時は GenerationError を送出する。"""
    status = None
    try:
        client = genai.Client(api_key=api_key)
        stream = client.interactions.create(
            model=model,
            system_instruction=system,
            input=prompt,
            stream=True,
            store=False,  # やり取りをGoogle側に保存しない(既定は保存する)
            timeout=TIMEOUT_SECONDS,
        )
        for event in stream:
            if event.event_type == "step.delta" and event.delta.type == "text":
                yield event.delta.text
            elif event.event_type == "interaction.completed":
                status = event.interaction.status
            elif event.event_type == "error":
                detail = event.error.message if event.error else "詳細不明"
                raise GenerationError(f"生成中にエラーが発生しました: {detail}")
    except GenerationError:
        raise
    except Exception as e:  # SDKの例外は複数系統あるため、ここでまとめて変換する
        raise GenerationError(_explain(e)) from e

    if status != "completed":
        raise GenerationError(
            f"文章が最後まで生成されませんでした(状態: {status or '不明'})。もう一度お試しください。"
        )


def _explain(e: Exception) -> str:
    code = getattr(e, "status_code", None)
    if code in (401, 403) or "API_KEY_INVALID" in str(e):
        return "APIキーが正しくないか、権限がありません。キーを確認してください。"
    if code == 404:
        return "選択したモデルが見つかりません。サイドバーで別のモデルを選んでください。"
    if code == 429:
        return (
            "利用上限に達しました。少し待つか、別のモデルを選んでください"
            "(有料のみのモデルは無料枠では使えません)。"
        )
    if code is not None and code >= 500:
        return "Gemini側が混み合っているか、障害が発生しています。少し待ってからお試しください。"
    return f"Geminiの呼び出しに失敗しました: {type(e).__name__}: {str(e)[:300]}"
