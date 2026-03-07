def cli_user_input(question: str) -> str:
    print(f"\n[CLOAK] The LLM is asking: {question}")
    print("[CLOAK] Provide the info, or type 'refuse' to deny:")
    return input("> ").strip()
