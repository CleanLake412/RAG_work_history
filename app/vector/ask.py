"""Simple QA CLI over the vector store, with sources always cited.

Usage:
    python -m app.vector.ask "質問文"
    python -m app.vector.ask            # interactive loop
"""
import argparse

from langchain_core.documents import Document
from langchain_openai import ChatOpenAI

from . import config
from .vectorstore import get_vectorstore

PROMPT_TEMPLATE = """あなたは私の過去の作業履歴(Chatwork・Backlog等)をもとに回答するアシスタントです。
以下のコンテキストだけを根拠に回答してください。根拠が不足している場合は、不足していると明記してください。

# コンテキスト
{context}

# 質問
{question}

# 回答ルール
- 日本語で回答する
- 推測と事実を分ける
- コンテキストにない情報は答えない
"""


def format_context(chunks: list[Document]) -> str:
    blocks = []
    for doc in chunks:
        m = doc.metadata
        header = f"[{m.get('source_type')} / {m.get('client')} / {m.get('title') or m.get('external_id')}]"
        blocks.append(f"{header}\n{doc.page_content}")
    return "\n\n".join(blocks)


def format_sources(chunks: list[Document]) -> str:
    seen = set()
    lines = []
    for doc in chunks:
        m = doc.metadata
        key = (m.get("source_type"), m.get("external_id"))
        if key in seen:
            continue
        seen.add(key)
        label = m.get("title") or m.get("external_id")
        lines.append(
            f"- [{m.get('source_type')}] {m.get('client')} / {m.get('project_id')} / "
            f"{label} (external_id={m.get('external_id')}, occurred_at={m.get('occurred_at') or '不明'})"
        )
    return "\n".join(lines) if lines else "(該当する根拠なし)"


def answer(question: str, *, k: int, chroma_dir: str, collection_name: str) -> None:
    vectorstore = get_vectorstore(
        chroma_dir=chroma_dir,
        collection_name=collection_name,
        embedding_model=config.get_embedding_model(),
        api_key=config.get_openai_api_key(),
    )
    chunks = vectorstore.similarity_search(question, k=k)

    if not chunks:
        print("関連する履歴が見つかりませんでした。")
        return

    llm = ChatOpenAI(model=config.get_chat_model(), temperature=0)
    prompt = PROMPT_TEMPLATE.format(context=format_context(chunks), question=question)
    response = llm.invoke(prompt)

    print(response.content)
    print("\n参照元:")
    print(format_sources(chunks))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="質問文。省略時は対話モード。")
    parser.add_argument("--k", type=int, help="取得するチャンク数")
    parser.add_argument("--chroma-dir")
    parser.add_argument("--collection")
    args = parser.parse_args()

    k = config.get_retrieval_k(args.k)
    chroma_dir = config.get_chroma_dir(args.chroma_dir)
    collection_name = config.get_chroma_collection(args.collection)

    if args.question:
        answer(args.question, k=k, chroma_dir=chroma_dir, collection_name=collection_name)
        return

    print("質問を入力してください(空行または Ctrl+C で終了)。")
    while True:
        try:
            question = input("質問: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            break
        answer(question, k=k, chroma_dir=chroma_dir, collection_name=collection_name)
        print()


if __name__ == "__main__":
    main()
