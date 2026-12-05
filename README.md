# Character Chat (local Qwen)

Milestone 1: backend + command-line chat. The GUI comes next.

## 1. Install Ollama and a Qwen model

1. Download and install Ollama from https://ollama.com/download (Windows, macOS, Linux).
   It runs a local server on `localhost:11434` in the background.
2. Open a terminal and download a model:

   ```bash
   ollama pull qwen2.5:7b-instruct    # ~4.7 GB; good quality, wants ~6 GB of VRAM or 8+ GB RAM
   # weaker PC?  ollama pull qwen2.5:3b
   ```
3. Check that it works: `ollama run qwen2.5:7b-instruct`, say hi, then type `/bye`.

If you pull a different model, change `model_name` in `config.py` to match
(see the names with `ollama list`).

Newer Qwen generations (e.g. `qwen3.5`) are also on Ollama. Many of them are "thinking"
models; if you use one, set `think=False` in `config.py` so replies don't include reasoning.

## 2. Install Python dependencies

Python 3.10+ is required (3.11+ recommended).

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

## 3. Run

```bash
python -m pytest        # data layer + services, no model needed
python cli.py           # chat from the terminal
```

In the CLI: `/new` to create a character, `/use <name>` to switch, `/history` and `/del <id>`
to remove messages, `/clear` to reset a conversation.

Data is stored in `~/.character_chat/chat.db` (a single SQLite file).

## Project layout

```
config.py                  settings (model, context size, DB path)
cli.py                     terminal front end (temporary, replaced by the GUI)
data/                      SQLite schema + repositories (characters, conversations, messages)
llm/ollama_client.py       streaming calls to Ollama's /api/chat
services/prompt_builder.py character -> system prompt, history -> message list
services/context_manager.py trims long chats to fit the context window
services/character_service.py  validation + character CRUD
services/chat_service.py   the chat turn: save, build prompt, stream, save reply
tests/                     pytest suite using a fake LLM client
```

## Next step: the GUI

`ChatService` is already split into `prepare_turn` (main thread), `stream_reply`
(worker thread) and `finish_turn` (main thread), so a PySide6 `QThread` worker can call
only `stream_reply` and emit tokens to the chat view without touching SQLite.
