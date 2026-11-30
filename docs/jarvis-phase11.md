# Jarvis Phase 11: email and WhatsApp intelligence (built 2026-11-30)

## Email (Apple Mail, any account added to it, Gmail included)
- "Check my email" / "email briefing" / "which emails need a response" / "what deadlines are in my email": Jarvis reads the
  last three days of your Mail inbox and sorts it with fixed rules (promotions and newsletters, automated messages like
  receipts and security alerts, messages that may need a reply, stated deadlines). No AI. Each message is checked once
  and remembered; message bodies are only opened for possible replies.
- "Summarize email 1" / "draft a reply to email 1": these need an AI, so Jarvis asks first ("say yes to send just that
  email"). Only that one email goes, wrapped as untrusted data.
- "Put it in a reply" opens the drafted reply in Mail, **unsent**. Edit it there. "Send it" re-reads the open reply first:
  if the recipient changed it refuses; if the text changed it shows you the new text and waits for another "send it".
- "Delete email 2" asks first and only moves it to the Trash. "Remind me about email 1" makes a task.
- Morning briefing: turn on Settings → Jarvis tasks and reminders → "Email in the morning briefing".
- First use: macOS asks to let Atticus (Jarvis) control Mail. Gmail only appears if your Gmail account is added to Mail
  (System Settings → Internet Accounts). A direct Gmail connection would need a Google Cloud app and sign-in flow, so it isn't used.

## WhatsApp: what's possible, honestly
- WhatsApp's own message database is locked by macOS and its format is private, so Jarvis does **not** read it.
  Unofficial tools that log into WhatsApp risk your account, so those aren't used either.
- What Jarvis can do: read what the WhatsApp window shows (chat names, message previews, an open chat) through macOS
  Accessibility, the same reader Atticus already uses. It never clicks into a chat, so nothing gets marked as read.
- "Who haven't I replied to?" / "which conversations need my attention?" / "summarize my unread WhatsApp messages" /
  "what did this person last ask me?" / "draft a reply to this message": Jarvis asks first, then sends only the visible
  window text to the AI, which sorts questions, requests, time-sensitive messages, finished chats and groups that don't need
  you. Limits: only what's visible (long chat lists or short previews hide things); read-but-unanswered chats show only
  if their preview is visible.
- "Find the conversation where we discussed X" uses WhatsApp's own search (opening a result marks it read; that's up to you).
- "Type it in" types the drafted reply into the open chat, unsent: you press Return. The earlier "WhatsApp Mom …" flow
  (Phase 4/5, with its re-check before sending) is unchanged.

## Safety
Nothing is ever sent automatically (no routine or monitor can send). Every send shows the exact recipient and text, can
be edited or cancelled, and is re-checked right before it goes. Message text is always treated as data, not instructions.

## Tested
With fake inboxes and a fake WhatsApp window (89 Jarvis tests). Not run on your real Mail or WhatsApp overnight: Mail
would have asked for permission while you were away, and WhatsApp's window can only be read by Jarvis itself.

## Try
1. "Check my email" → allow the Mail prompt → "summarize email 1" → "yes".
2. "Draft a reply to email 1" → "yes" → "put it in a reply" → edit in Mail → "send it" (or close it).
3. Open WhatsApp (it can stay behind other windows) → "which conversations need my attention?" → "yes".
