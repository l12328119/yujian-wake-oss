# Yujian Wake (屿间 · 自主唤醒)

**Standalone open-source draft — local timer → subscribed chat window → Heartbeat + Planner.**

An agent should not message just because a clock fired. The timer sends a small **wake-up event** to a designated conversation. The agent reads permitted context, decides `silent` or `contact`, optionally schedules a next wake, and may speak **in that original conversation** only after the one-use permission is granted.

> **Status:** Core state machine and offline tests are implemented. **A real ChatGPT/MCP event subscription adapter is not bundled or verified in this draft.** Running the CLI alone will **not** send messages into ChatGPT. This is not a ChatGPT scheduled-task substitute.

## Scope of this public candidate

Included: time-driven heartbeat; Planner decision; silence as a valid outcome; single-use `wake_id`; timeout/no replay; pause/cancel; bounded retries; contact rate limits; privacy-minimal event envelope; demonstration CLI and tests.

Not included: Dot delivery, private-message delivery, sticky-note mailbox, personal OB memory, transcripts, private prompt/skill, token/tunnel config, phone-specific installation scripts, live webhooks, or any user-specific endpoints. No external API spending is required by the core library.

## Architecture

```text
Local timer / wake engine
   └─ emits {event: "wake.due", data: {wake_id: "..."}}
          └─ ChatGPT / MCP event subscription (integration required)
                 └─ specific original chat window
                        ├─ read authorized context / memory
                        ├─ Planner: silent OR contact; optional next_at
                        ├─ call decide(wake_id, ...)
                        └─ if may_contact=true, optionally speak in that chat
```

The timer **never** creates the message, and the core **never** accesses memory. `may_contact=true` does not prove that a message was delivered or shown to the user.

## Quick local demo (Python 3.10+)

```bash
python -m pip install -e .
python -m yujian_wake.cli --state .local/wake-state.json resume
python -m yujian_wake.cli --state .local/wake-state.json schedule --in-seconds 90
python -m yujian_wake.cli --state .local/wake-state.json status
# After the scheduled time, tick prints an event for an external adapter:
python -m yujian_wake.cli --state .local/wake-state.json tick
```

The `tick` command is a manual example: real autonomous operation needs an external timer/daemon to call it and a platform event bridge to deliver the result.

Only call `delivery` when an actual subscriber returned its status code. Only call `decide` when that subscribed chat has processed the real event; do not manually invent IDs in production.

```bash
python -m unittest discover -s tests -v
```

## Safety and limits

- An event carries only `wake_id`, no personal conversation or private justification.
- Pause or cancel clears pending work; resume does not replay previously canceled events.
- Events older than five minutes are dropped, not sent late.
- A delivered event can be decided exactly once. Repeated delivery uses the same ID.
- By default, permitted contacts must be three hours apart and are capped at three per 24 hours.
- This standalone state-file demo is **single-process**. Use a process lock, transactional database, or one designated server process before multi-process deployment.
- Production integration must authenticate subscribers, validate signed callback delivery, bind one target chat, prevent SSRF, and verify real event lifecycle.

See [docs/integration.md](docs/integration.md) and [docs/privacy.md](docs/privacy.md).

## License

MIT. Release/publication should follow a security and ownership review first.
