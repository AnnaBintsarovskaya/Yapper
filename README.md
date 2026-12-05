# Yapper by Anna Littlejohn

If you want to run this chatbot on your machine and make your own characters, feel free to do so! Here are the steps to install and run Yapper on your local computer. 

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
python main.py          # the desktop app
python cli.py           # optional: chat from the terminal instead
python -m pytest        # data layer, services and a headless GUI smoke test (no model needed)
```

### Using the app

- **Sidebar:** click a character to open their conversation; **+ New Character** opens the
  name / description / first message form (Create stays disabled until all three are filled).
- **Chat:** Enter sends, Shift+Enter adds a new line. While a reply is generating the Send button
  becomes **Stop**. Text in *asterisks* shows as italics.
- **Right-click a message:** Copy text, Delete message, or (on the latest character reply) Regenerate.
- **Menu (top-right, the three dots):** Regenerate last reply (also works as Retry after an error), Edit character,
  Clear conversation, Delete character.
- If Ollama isn't running or the model isn't pulled, a red banner at the top tells you what to run.

In the CLI: `/new` to create a character, `/use <name>` to switch, `/history` and `/del <id>`
to remove messages, `/clear` to reset a conversation.

Data is stored in `~/.character_chat/chat.db` (a single SQLite file).



## Project layout

```
config.py                  settings (model, context size, DB path)
main.py                    desktop app entry point
cli.py                     terminal front end (handy for debugging)
gui/main_window.py         wires everything together (sending, streaming, regenerate, menus)
gui/chat_view.py           scrollable message bubbles + right-click menu
gui/character_panel.py     sidebar list
gui/new_character_dialog.py  create / edit character form
gui/workers.py             QThread that streams the reply (never touches the database)
data/                      SQLite schema + repositories (characters, conversations, messages)
llm/ollama_client.py       streaming calls to Ollama's /api/chat
services/prompt_builder.py character -> system prompt, history -> message list
services/context_manager.py trims long chats to fit the context window
services/character_service.py  validation + character CRUD
services/chat_service.py   the chat turn: save, build prompt, stream, save reply
tests/                     pytest suite using a fake LLM client
```

## Threading note

SQLite is only used on the main (GUI) thread. `ReplyWorker` runs just `ChatService.stream_reply`
in the background and sends tokens back with Qt signals; the reply is saved on the main thread
when it completes.

