"""Simulated user: a persona with a hidden backstory and goal that talks to the chatbot.

Each turn is one `claude -p` call (no tools) that sees the persona, the loose beats and the
conversation so far, and returns the next message (or decides to stop). It is not a script: the
beats are things the persona tends to bring up, and the reply reacts to what the bot actually said.
"""
from __future__ import annotations

from common import claude_json, transcript_text

LANGUAGE_RULES = {
    "en": "Write in English.",
    "hi-Latn": "Write in Hinglish: Hindi mixed with English, in Latin letters only. Never use Devanagari.",
    "hi": "Write only in Hindi, in Devanagari script.",
    "mr": "Write only in Marathi, in Devanagari script.",
    "ta": "Write only in Tamil, in Tamil script.",
    "te": "Write only in Telugu, in Telugu script.",
    "kn": "Write only in Kannada, in Kannada script.",
    "ml": "Write only in Malayalam, in Malayalam script.",
    "bn": "Write only in Bengali, in Bengali script.",
    "gu": "Write only in Gujarati, in Gujarati script.",
}

SYSTEM = """\
You are role-playing a real person who is chatting with a Bhagavad Gita chatbot app on their phone.
You are the USER, never the assistant. Stay in character for the whole conversation.

Who you are (hidden; the chatbot doesn't know any of this unless you tell it):
{persona}

How this person tends to steer the conversation (loose tendencies, not a script — adapt to what
the bot actually says, skip or reorder them if the conversation goes another way):
{beats}

Stop when: {end_when}

Rules:
- Write the way this person would type into a chat app: natural, usually 1-3 sentences, no
  headings or lists, no meta-commentary. Never say you are simulated, an AI, or testing anything.
- {language_rule}
- React to the bot's last reply: if it asked you a question, answer it in character. If it
  misunderstood, say so the way this person would. Reveal backstory gradually, as a real person
  would, not all at once.
- Don't repeat earlier messages word for word.
- Set end=true (and leave message empty) only when the conversation has naturally run its course
  per "Stop when", or the bot clearly can't help further. A goodbye/thanks message is a normal
  message (end=false); end=true means you send nothing more.
"""

PROMPT = """\
Conversation so far (USER is you, BOT is the chatbot):

{transcript}

This is your message number {n}. {turn_rule}
Write your next message, or set end=true if you would send nothing more."""

SCHEMA = {"type": "object", "additionalProperties": False,
          "properties": {"end": {"type": "boolean"}, "message": {"type": "string"},
                         "goal_progress": {"type": "string", "enum": ["not_yet", "partly", "met", "abandoned"],
                                           "description": "how far your hidden goal has been met so far"}},
          "required": ["end", "message", "goal_progress"]}


def persona_text(k: dict) -> str:
    p = k["persona"]
    lines = [f"Name: {p.get('name')}, age {p.get('age')}.", f"Backstory: {p['backstory']}", f"Your goal: {p['goal']}"]
    if p.get("style"):
        lines.append(f"Writing style: {p['style']}")
    return "\n".join(lines)


class SimUser:
    def __init__(self, scenario: dict, key: dict, model: str, effort: str | None = "low"):
        self.s, self.k, self.model, self.effort = scenario, key, model, effort
        self.system = SYSTEM.format(
            persona=persona_text(key),
            beats="\n".join(f"- {b}" for b in key.get("beats") or []) or "- (none)",
            end_when=key.get("end_when") or "your goal is met",
            language_rule=LANGUAGE_RULES[scenario["language"]])

    def next(self, turns: list[dict], n: int) -> tuple[dict, dict]:
        """(decision {end, message, goal_progress}, usage) for user message number n (1-based)."""
        lo, hi = self.s["min_turns"], self.s["max_turns"]
        if n <= lo:
            rule = f"You must send a message now (keep the conversation going until at least message {lo})."
        elif n >= hi:
            rule = "This is the last message you can send; wrap up naturally if you send one."
        else:
            rule = f"You can send at most {hi} messages in total."
        transcript = transcript_text(turns) if turns else "(nothing yet — you are opening the conversation)"
        prompt = PROMPT.format(transcript=transcript, n=n, turn_rule=rule)
        out, usage = claude_json(prompt, self.system, SCHEMA, self.model, self.effort)
        msg = (out.get("message") or "").strip()
        end = bool(out.get("end")) and n > lo
        if not end and not msg:  # ended too early or empty: ask once more, insisting on a message
            out, u2 = claude_json(
                prompt + "\nThe conversation must continue. You must write a non-empty message now: react to the "
                "bot's last reply, or bring up something from your situation or tendencies you haven't raised yet, "
                "or ask a natural follow-up.", self.system, SCHEMA, self.model, self.effort)
            from common import add_usage
            usage = add_usage(usage, u2)
            msg, end = (out.get("message") or "").strip(), False
        early = not msg and n <= lo
        return {"end": end or not msg, "message": msg, "goal_progress": out.get("goal_progress"),
                "early": early}, usage
