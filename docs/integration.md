# Event subscription integration contract (not yet implemented)

This is the **chat-window** edition, not the Dot edition.

1. A designated ChatGPT conversation subscribes to `wake.due` through a supported MCP Events interface or an equivalent platform bridge. **Do not** substitute an unrelated recurring ChatGPT task and call it an event subscription.
2. The local wake scheduler maintains its own clock, plan and durable state. The event emitted to the subscribed chat contains only `{wake_id}`.
3. The subscribed chat checks current conversational context (availability varies by platform) and reads optional authorized memory. The event alone does **not** grant access to full past chats.
4. The agent returns `decide(wake_id, decision='silent'|'contact', next_at=...)` to the engine; a response may permit contact once.
5. Only when `may_contact=true` may the agent emit a message in the target chat. If it chooses silence, the run completes without visible text. An event receipt is **not** proof that the message appeared.
6. On migration to another chat, verify its new subscription and disable the old subscription. Never clear the timer schedule just to switch chats.

The source project used a phone-local OB/MCP sidecar and an event subscription. This public candidate intentionally contains no OB source, no host-specific tunnel wiring and no working platform subscription client. That integration must be implemented and tested for each deployment.

## Suggested adapter responsibilities

- Configurable URL and event name; explicit verification challenge and HMAC-signed payloads.
- Restrict outbound requests to permitted HTTPS origins and globally routable IPs; check after DNS resolution and redirects.
- Avoid sharing secret material in logs, source control or user messages.
- Keep one active chat target per engine; migrate with a verified switch.
- Test subscriptions and callbacks with mocks before using a real chat.

## Planner instruction example (generic)

> A timer has fired. This is an opportunity to reconsider, not a command to send a greeting. Check the recent authorized context. Decide whether to say something or remain silent. Use the genuine `wake_id` to decide exactly once. If permitted to contact, speak in this conversation, not a separate messaging service. Do not claim delivery without evidence.
