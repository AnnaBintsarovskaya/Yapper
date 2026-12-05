# Local Character Chatbot: Technical Description

## 1. Overview

A desktop application that lets the user hold persistent conversations with fictional characters (from shows they like or original creations). A locally hosted **Qwen** language model generates every reply. Characters are defined by a name, description, and first message. The app converts these into a system prompt, stores all conversations in a local database, and runs entirely offline on the user's PC.

### Goals
- Chat with a character through a simple desktop GUI.
- Switch between characters and create new ones at any time.
- Persist characters and message history across sessions.
- Delete individual messages, or clear a whole conversation.
- Keep everything local (no cloud API, no data leaving the machine).

### Non-goals (out of scope for v1)
- Multi-user accounts, authentication, or networking.
- Model fine-tuning or training.
- Voice input/output and image generation.

---

## 2. Technology Stack

| Layer | Choice | Rationale |
|---|---|---|
| Language | Python 3.11+ | Easy to prototype; strong ecosystem for local LLMs |
| LLM runtime | **Ollama** (local HTTP server) | Simple REST API, handles model download, GPU/CPU offload, quantization |
| Model | Qwen family (e.g. `qwen2.5:7b-instruct` or `qwen3:8b`) | Strong instruction following and roleplay; fits consumer GPUs when quantized |
| GUI | **PySide6** (Qt for Python) | Native look, threading support, rich text widgets |
| Database | **SQLite** via the built-in `sqlite3` module | Zero setup, single file, ideal for a personal app |
| HTTP client | `requests` (or `httpx`) | Streaming support for token-by-token output |

> **Model sizing note:** a 7B/8B model at 4-bit quantization needs roughly 5-6 GB of VRAM (or system RAM if running on CPU, which is slower). Smaller options such as `qwen2.5:3b` work on modest hardware. The model name is a config value so it can be swapped without code changes.

---

## 3. System Architecture

The app follows a layered design so that the GUI never talks to the database or the model directly.

```
┌──────────────────────────────────────────────┐
│                GUI Layer (PySide6)           │
│  Character list │ Chat view │ Input box      │
│  New Character dialog │ Message context menu │
└───────────────────────┬──────────────────────┘
                        │ signals / method calls
┌───────────────────────▼──────────────────────┐
│             Service / Controller Layer       │
│  ChatService · CharacterService              │
│  PromptBuilder · ContextManager              │
└──────────────┬─────────────────────┬─────────┘
               │                     │
┌──────────────▼────────┐   ┌────────▼─────────┐
│  Data Access Layer    │   │   LLM Client     │
│  (Repository classes) │   │  (OllamaClient)  │
└──────────────┬────────┘   └────────┬─────────┘
               │                     │ HTTP (localhost:11434)
        ┌──────▼──────┐      ┌───────▼────────┐
        │ SQLite file │      │ Ollama + Qwen  │
        └─────────────┘      └────────────────┘
```

### Suggested project structure

```
character-chat/
├── main.py                  # entry point
├── config.py                # model name, host, context limits, DB path
├── gui/
│   ├── main_window.py       # layout and wiring
│   ├── chat_view.py         # message display widget
│   ├── character_panel.py   # sidebar list of characters
│   ├── new_character_dialog.py
│   └── workers.py           # QThread worker for LLM calls
├── services/
│   ├── chat_service.py
│   ├── character_service.py
│   ├── prompt_builder.py
│   └── context_manager.py
├── data/
│   ├── database.py          # connection, migrations
│   ├── character_repo.py
│   ├── conversation_repo.py
│   └── message_repo.py
├── llm/
│   └── ollama_client.py
└── tests/
```

---

## 4. GUI Design

### 4.1 Main window layout

```
┌────────────────┬─────────────────────────────────────┐
│ Characters     │  Character Name                [⋮]  │
│ ────────────── │ ─────────────────────────────────── │
│ ▸ Character A  │  [Character]: First message...      │
│ ▸ Character B  │  [You]: Hello!                      │
│ ▸ My OC        │  [Character]: Reply text...         │
│                │                                     │
│ [+ New]        │ ─────────────────────────────────── │
│                │  ┌───────────────────────┐ [Send]    │
│                │  │ Type a message...     │           │
│                │  └───────────────────────┘           │
└────────────────┴─────────────────────────────────────┘
```

### 4.2 Components

| Component | Qt widget | Behavior |
|---|---|---|
| Character sidebar | `QListWidget` | Lists all characters; clicking one loads (or creates) its conversation. Includes a **+ New Character** button. |
| Chat window | `QScrollArea` with message bubble widgets (or `QTextBrowser` for a simpler version) | Shows messages in order, auto-scrolls to newest, visually distinguishes user vs. character. |
| Input box | `QPlainTextEdit` + Send `QPushButton` | `Enter` sends, `Shift+Enter` inserts a newline. Disabled while the model is generating. |
| Message context menu | `QMenu` on right-click | **Delete message**, **Copy**, and optionally **Regenerate** (last character message only). |
| Header menu (⋮) | `QMenu` | **Clear conversation**, **Edit character**, **Delete character**. |
| New Character dialog | `QDialog` with `QFormLayout` | Fields below. |
| Status indicator | `QLabel` | "Generating...", or an error if Ollama is unreachable. |

### 4.3 New Character dialog

| Field | Widget | Required | Notes |
|---|---|---|---|
| Name | `QLineEdit` | Yes | Must be unique; max ~60 characters |
| Description | `QPlainTextEdit` | Yes | Personality, background, speech style, setting; becomes the core of the system prompt |
| First message | `QPlainTextEdit` | Yes | The character's opening line; saved as the first assistant message |

The **Create** button stays disabled until all three fields are filled. Optional later additions: avatar image, example dialogue, tags.

### 4.4 GUI threading

Model calls can take seconds. They must **never** run on the GUI thread. A `QThread` worker streams tokens from Ollama and emits a `token_received(str)` signal. The chat view appends each token to the in-progress bubble, which keeps the window responsive.

---

## 5. Backend Mechanics

### 5.1 Character selection and system prompts

Selecting a character does three things:

1. Load the character record from the database.
2. Find (or create) that character's active conversation.
3. Build the system prompt from the character's fields and use it for every model call in that conversation.

**System prompt template** (stored in code, filled at call time):

```text
You are {name}. Stay in character at all times and never mention being an AI.

# Character description
{description}

# Rules
- Respond as {name} would, matching their voice, vocabulary, and attitude.
- Write in first person. Describe actions in *asterisks* only if it fits the character.
- Never speak or act for {user_name}.
- Keep replies concise unless the scene calls for more.
```

The `{user_name}` placeholder comes from a settings value (default: "User"). The system prompt is **rebuilt on every request** rather than stored as a message, so editing a character's description takes effect immediately without rewriting history.

### 5.2 Message flow (send a message)

```
User presses Send
  → ChatService.send_message(conversation_id, text)
      1. Save user message to DB (role = "user")
      2. Load character + recent history
      3. ContextManager trims history to fit the token budget
      4. PromptBuilder assembles: [system] + [history] 
      5. OllamaClient.stream_chat(messages)  ← runs in worker thread
      6. Tokens stream to GUI as they arrive
      7. On completion, save full reply to DB (role = "assistant")
```

If generation fails or is cancelled, the partial reply is either discarded or saved with a flag, and the user message is kept so they can retry.

### 5.3 Starting a conversation

When a conversation is created for a character, the **first message** is inserted as the first `assistant` message. This means the model always sees the opening line as its own prior turn, which keeps replies consistent with it.

### 5.4 Deleting messages

| Action | Behavior |
|---|---|
| Delete one message | Removes the row from `messages`; the chat view refreshes. Subsequent prompts simply no longer include it. |
| Clear conversation | Deletes all messages for the conversation, then re-inserts the character's first message. |
| Delete character | Deletes the character and, via `ON DELETE CASCADE`, all its conversations and messages (confirm with the user first). |

Deletion is a hard delete in v1. A `is_deleted` flag could be added later if undo is wanted.

### 5.5 Calling Qwen through Ollama

**Endpoint:** `POST http://localhost:11434/api/chat`

```json
{
  "model": "qwen2.5:7b-instruct",
  "stream": true,
  "messages": [
    {"role": "system",    "content": "You are Alex. ..."},
    {"role": "assistant", "content": "Hey, you made it."},
    {"role": "user",      "content": "Where have you been?"}
  ],
  "options": {
    "temperature": 0.8,
    "top_p": 0.9,
    "num_ctx": 8192,
    "repeat_penalty": 1.1
  }
}
```

With `stream: true`, Ollama returns newline-delimited JSON chunks; each contains `message.content` with a few tokens, and the final chunk has `"done": true`.

**Client interface (Python sketch):**

```python
class OllamaClient:
    def __init__(self, host="http://localhost:11434", model="qwen2.5:7b-instruct"): ...
    def stream_chat(self, messages: list[dict], options: dict) -> Iterator[str]: ...
    def is_available(self) -> bool: ...   # health check on startup
```

### 5.6 Context window management

Models have a limited context window (`num_ctx`). Long chats will overflow it, so `ContextManager` does the following:

1. Always include the system prompt.
2. Always include the first message (keeps the character anchored).
3. Walk backward from the newest message, adding turns until the token budget (`num_ctx` minus a reserve for the reply) is reached.
4. Drop older middle messages beyond the budget.

Token counts can be estimated (e.g. ~4 characters per token) for v1, or computed with the Qwen tokenizer (`transformers`/`tiktoken`-style) for accuracy. A future enhancement is a rolling **summary** of dropped messages stored in the database and injected into the system prompt.

### 5.7 Error handling

| Failure | Handling |
|---|---|
| Ollama not running | Startup health check; show a banner with instructions |
| Model not downloaded | Detect 404 from Ollama; offer the `ollama pull <model>` command |
| Request timeout / disconnect | Keep the user message, show an error bubble, offer Retry |
| Empty or invalid character form | Block creation and highlight the field |
| DB write failure | Wrap in transactions; roll back and show an error dialog |

---

## 6. Database Architecture

**Engine:** SQLite, stored in a single file (e.g. `~/.character_chat/chat.db`). Foreign keys must be enabled on each connection with `PRAGMA foreign_keys = ON;`.

### 6.1 Entity-relationship diagram

```
┌────────────────┐ 1       N ┌────────────────┐ 1       N ┌────────────────┐
│   characters   │───────────│ conversations  │───────────│    messages    │
└────────────────┘           └────────────────┘           └────────────────┘
                                                          
┌────────────────┐
│    settings    │  (key/value, standalone)
└────────────────┘
```

A character can have multiple conversations (supports "new chat" with the same character later), and each conversation has many messages. v1 can treat it as one active conversation per character.

### 6.2 Schema

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE characters (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL UNIQUE,
    description     TEXT    NOT NULL,
    first_message   TEXT    NOT NULL,
    avatar_path     TEXT,                              -- optional
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE conversations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    character_id    INTEGER NOT NULL,
    title           TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (character_id) REFERENCES characters(id) ON DELETE CASCADE
);

CREATE TABLE messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role            TEXT    NOT NULL CHECK (role IN ('user', 'assistant')),
    content         TEXT    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE settings (
    key             TEXT PRIMARY KEY,
    value           TEXT NOT NULL
);

CREATE INDEX idx_conversations_character ON conversations(character_id);
CREATE INDEX idx_messages_conversation   ON messages(conversation_id, id);
```

**Design notes**
- The `system` role is deliberately **not** stored in `messages`; the system prompt is generated from `characters` at request time.
- Message order is defined by the auto-incrementing `id` (stable even if timestamps collide).
- Timestamps are stored as ISO-8601 text, which SQLite sorts correctly.
- `settings` holds values such as `user_name`, `model_name`, `temperature`, and `num_ctx`.

### 6.3 Common queries

```sql
-- Sidebar list
SELECT id, name FROM characters ORDER BY name;

-- Load chat history (oldest first)
SELECT id, role, content FROM messages
WHERE conversation_id = ? ORDER BY id ASC;

-- Delete one message
DELETE FROM messages WHERE id = ?;

-- Clear a conversation
DELETE FROM messages WHERE conversation_id = ?;
```

### 6.4 Repository layer

Each table gets a small repository class so SQL stays out of the services:

| Class | Key methods |
|---|---|
| `CharacterRepo` | `create`, `get`, `list_all`, `update`, `delete` |
| `ConversationRepo` | `get_or_create_for_character`, `list_for_character`, `touch` |
| `MessageRepo` | `add`, `list_for_conversation`, `delete`, `clear_conversation` |

Use parameterized queries everywhere (never string concatenation) to avoid SQL injection and quoting bugs, since character descriptions can contain arbitrary text.

---

## 7. Configuration

`config.py` (or a `config.json`) exposes:

| Key | Default | Purpose |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Where the model server runs |
| `MODEL_NAME` | `qwen2.5:7b-instruct` | Model to call |
| `TEMPERATURE` | `0.8` | Creativity of replies |
| `NUM_CTX` | `8192` | Context window size |
| `MAX_REPLY_TOKENS` | `512` | Cap on reply length (`num_predict`) |
| `DB_PATH` | `~/.character_chat/chat.db` | Database location |
| `USER_NAME` | `User` | Name used in the system prompt |

---

## 8. Testing Plan

| Area | Tests |
|---|---|
| Database | Create/read/delete characters; cascade delete removes messages; unique-name constraint |
| PromptBuilder | System prompt contains name and description; correct message order |
| ContextManager | Trims long histories; always keeps system prompt and first message |
| OllamaClient | Mock HTTP responses for streaming, errors, and timeouts |
| GUI (manual) | Create a character, chat, switch characters, delete a message, restart app and confirm history persists |

Use `pytest` with an in-memory SQLite database (`:memory:`) for fast, isolated data-layer tests.

---

## 9. Development Milestones

1. **Backend first:** SQLite schema, repositories, and a command-line script that chats with one character through Ollama.
2. **Prompt and context:** `PromptBuilder` and `ContextManager`, tested with long conversations.
3. **Basic GUI:** main window, chat view, input box, streaming replies in a worker thread.
4. **Character features:** sidebar, New Character dialog, switching characters.
5. **Message management:** delete message, clear conversation, regenerate.
6. **Polish:** error banners, settings dialog, edit character, documentation.

---

## 10. Possible Extensions

- Rolling conversation summaries for long-term memory.
- Character import/export as JSON (share characters or back them up).
- Example-dialogue field to better capture a character's voice.
- Multiple saved conversations per character.
- Swappable models via a dropdown (any model Ollama serves).
- Text-to-speech for character replies.

---

## 11. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Replies are slow on weak hardware | Use a smaller or more heavily quantized Qwen model; stream tokens so output appears immediately |
| Character breaks persona over long chats | Keep the first message in context; keep the system prompt strong and reapply it every call |
| Context overflow | `ContextManager` trimming plus optional summaries |
| Copyrighted show characters | Descriptions are the user's own words and kept local for personal use; do not redistribute copyrighted source text |
