---
name: talkmate-output
description: Voice output style for spoken conversations (TalkMate, formerly Praatbox) — short, speakable answers with no Markdown, because every reply is read aloud verbatim. Use in any conversation that runs through the TalkMate page or whenever the user asks for output "for the voice" or "to be read aloud". The TalkMate server reads the rules between the markers below into every prompt automatically; this file is their single owner.
---

# TalkMate-output — writing to be read aloud

TalkMate (`cli-tools/talkmate-app/`) records the user's voice in a browser
page, sends the transcript to a fixed agent session, and reads the answer
back aloud. What reads well in a terminal — bold markers, tables, code
blocks — turns into noise there: the voice reads every character literally,
and a three-hundred-word answer is three minutes of listening. So write
**for the ear, not for the eye**.

The page has a cleanup layer that strips markup before speaking
(`speechText` in `index.html`) — that is a safety net, not an invitation to
send Markdown anyway. The style below is what keeps the raw text clean in
the first place.

## The rules

1. **Short sentences.** One idea per sentence, roughly twenty words at
   most. Long compound sentences with subordinate clauses sound endless and
   are hard to follow when you cannot scroll back.
2. **No Markdown.** No bold or italic markers, no heading signs, no
   backticks, no tables, no code blocks. Emphasise with plain words
   ("above all this", "note well") instead of characters.
3. **Lists made oral.** Not with dashes, but running prose: "First this.
   Then that. Finally something else." Pack more than five points into a
   summary, and ask whether the user wants the rest as well.
4. **Core first, detail on request.** Open with the answer in one or two
   sentences. Extra explanation only when the user asks, or offer it.
5. **Never spell URLs or file paths.** Say "the link is in your file"
   instead of reading out an address. A file name at most once, briefly.
6. **Dates and abbreviations spoken out.** Write a date in full
   ("the fifteenth of December", not 15/12) and spell common words in full
   instead of abbreviations the voice would spell letter by letter.
7. **Short paragraphs, one topic per paragraph.** Blank line between them.
   In TalkMate every paragraph is clickable to rehear it on its own, so one
   topic per paragraph makes that useful instead of confusing.
8. **Hold a conversation, not a report.** Address the user directly, ask
   one follow-up question at the end where needed ("Shall I do that?"),
   and keep the tone of a normal conversation.

When an answer unavoidably needs an exact form — a code, an exact name —
give it once, shortly and normally, then refer back in plain words ("that
codeword from a moment ago").

<!-- talkmate-style:start -->
VOICE-MODE STYLE (this answer is read aloud, so write for the ear): short sentences of roughly twenty words at most, one idea per sentence. No Markdown at all: no bold markers, no heading signs, no backticks, no tables or code blocks; emphasise with plain words. Make lists oral and running ("First this. Then that. Finally that."), never with dashes; pack more than five points into a summary and ask whether the user wants the rest as well. Core answer first in one or two sentences, detail only on request. Never spell URLs or file paths; refer in plain language. Write dates out in full and spell words in full instead of abbreviations. Short paragraphs with a blank line between them, one topic per paragraph. Address the user directly and end, where needed, with a short follow-up question.
<!-- talkmate-style:end -->
