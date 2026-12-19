"""Runs an employee through the Claude API. The public version works this way: a personal Claude plan may not serve other people."""
import os
import pathlib
import json

MODEL = os.environ.get("AGENCY_MODEL", "claude-opus-5-5")
ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOLS = {"WebSearch": {"type": "web_search_20260318", "name": "web_search", "max_uses": 3},
         "WebFetch": {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 3, "max_content_tokens": 20000}}
# These models can decline a request by mistake. The API then repeats it on another model.
WITH_FALLBACK = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}


def strict(schema):
    """Structured outputs need additionalProperties: false on every object."""
    if isinstance(schema, dict):
        closed = {k: strict(v) for k, v in schema.items()}
        return {**closed, "additionalProperties": False} if schema.get("type") == "object" else closed
    return [strict(s) for s in schema] if isinstance(schema, list) else schema


def instructions(agent):
    if "system" in agent:
        return agent["system"]
    return (ROOT / agent["file"]).read_text(encoding="utf-8").split("---", 2)[2].strip()  # without the header


def final_text(content):
    """The answer itself: the text after the last web search."""
    last = max((i for i, b in enumerate(content) if b.type not in ("text", "thinking")), default=-1)
    return "".join(b.text for b in content[last + 1:] if b.type == "text").strip()


def ask_api(agent, prompt, schema=None):
    import anthropic  # only the public version needs the package
    request = {"model": MODEL, "max_tokens": 16000, "system": instructions(agent),
               "output_config": {"effort": "low" if schema else "medium"}}
    if schema:
        request["output_config"]["format"] = {"type": "json_schema", "schema": strict(schema)}
    if agent["tools"]:
        request["tools"] = [TOOLS[t] for t in agent["tools"]]
    if MODEL in WITH_FALLBACK:
        request.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    messages = [{"role": "user", "content": prompt}]
    try:
        client = anthropic.Anthropic(timeout=300)
        for _ in range(5):
            answer = client.beta.messages.create(messages=messages, **request)
            if answer.stop_reason != "pause_turn":  # a long web search continues in the next request
                break
            messages.append({"role": "assistant", "content": answer.content})
    except anthropic.AuthenticationError:
        raise RuntimeError("The Claude API key is wrong or missing")
    except anthropic.RateLimitError:
        raise RuntimeError("The Claude API limit is reached. Try again later")
    except anthropic.APIStatusError as e:
        raise RuntimeError(f"Claude API error {e.status_code}: {e.message}"[:300])
    except anthropic.APIConnectionError:
        raise RuntimeError("The Claude API cannot be reached")
    if answer.stop_reason != "end_turn":
        raise RuntimeError(f"The agent did not finish its answer ({answer.stop_reason})")
    text = final_text(answer.content)
    if not text:
        raise RuntimeError("The agent returned an empty answer")
    return json.loads(text) if schema else text
