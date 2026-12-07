
def choose_model(client):
    preferred = "gemini-3.5-flash-lite"

    available = []

    for model in client.models.list():
        name = getattr(model, "name", "") or ""
        actions = getattr(model, "supported_actions", []) or []

        if name and "generateContent" in actions:
            available.append(name.replace("models/", ""))

    if preferred in available:
        print(f"Using available model: {preferred}")
        return preferred

    raise RuntimeError(
        f"{preferred} was not found in the available model list. "
        f"Available models: {available}"
    )
    
