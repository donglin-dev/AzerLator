# ADR 0004: Hold the microphone button to dictate the Chinese draft

**Status** Deferred on 2026-11-27. Testing showed that the chosen API is not available in an unpackaged program, so version 2 tells the player to use Win+H instead, and the question is reconsidered after packaging. The original decision is kept below, and the outcome is in “Test results and new decision of 2026-11-27”.

## Context

The player types a Chinese draft on the “Reply” tab and then previews the English. The user wanted to hold down a microphone button and speak, have the recognized Chinese written into the draft box on release, and not have a system voice input interface such as Win+H open.

Voice typing with Win+H can only be used through its own interface. A desktop program cannot call it in the background or read its result, so it was not adopted. A query on 2026-11-26 showed that the languages supported by the Windows speech recognition API include `zh-Hans-CN`, and that the legacy offline recognition engine also supports `zh-CN`.

## Options considered

| Option | Trade-offs |
| --- | --- |
| Windows speech recognition API (`Windows.Media.SpeechRecognition`) in dictation mode (adopted) | No API cost, no popup window, and the development machine already has Simplified Chinese support. “Online speech recognition” has to be turned on in the system settings, and Windows sends the recording to Microsoft for recognition. Accuracy for game terms and mixed Chinese and English speech is lower than OpenAI's, and language packs and privacy settings may differ from computer to computer. |
| The desktop program records and hands the audio to the OpenAI speech-to-text API | Recognizes Chinese and game terms more accurately and reuses the existing API key. Every utterance costs money, the recording is uploaded to OpenAI, and an extra recording dependency is needed. The user chose not to adopt it. |
| Legacy offline recognition engine (`System.Speech`) | Needs no network connection, but Chinese dictation accuracy is clearly lower. Not adopted. |

## Decision

1. Use the Windows speech recognition API, create the recognizer with `zh-Hans-CN` and use dictation mode. Continuous recognition starts when the microphone button is pressed and stops when it is released, and all results received in that stretch are joined in order. Whether results that have not yet returned at release can still be awaited is to be settled by testing. If stopping loses the last sentence, the session instead waits after release for the recognizer to return the remaining results before it ends.
2. Calling this API from Python requires a new dependency, the Python bindings for the Windows Runtime. The exact package and version are chosen during implementation and written to `pyproject.toml`.
3. Recognition runs on a background thread and the result is handed to the Tk main thread to be inserted into the draft box, the same division of work between threads as for the existing translation requests.
4. When the recognizer fails to initialize, a message is shown according to the cause: “Online speech recognition” not turned on, microphone permission turned off, no microphone, or the Chinese speech pack missing. The message names the corresponding place in the system settings. The check runs again the next time the microphone is held, so the player does not have to restart the desktop program after fixing the settings.
5. Whether online recognition is turned on is the player's decision in the Windows settings. AzerLingo does not show a consent notice of its own and only mentions, when the setting is off, that Windows will send the recording to Microsoft for recognition.

## Questions left to implementation

- Whether holding the microphone makes the overlay the foreground window and cuts the game's sound is handled together with the findings of step 4 of version 2.
- The time for recognizer initialization and the first recognition, and the delay from release to the text appearing, are measured on a real machine and recorded.

## Test results and new decision of 2026-11-27

After the decision above was implemented, it was tested on Windows 11 from `python -m azerlingo`:

- The recognizer could be created, compile the dictation constraint and start continuous recognition, in about 0.5 to 1.7 seconds the first time and about 0.1 to 0.2 seconds after that.
- A person held the button and spoke 6 times. The default microphone picked up sound every time (peak 0.07 to 0.18), and every time the recognizer returned 0 result segments and ended with status `Unknown` or `UserCanceled`. When there were no results, the stop operation hung for 44 seconds to about 2 minutes.
- The address of the Microsoft speech service was reachable, the system had no proxy, “Online speech recognition” was on, and microphone permission was not turned off.
- Microsoft's documentation states that `Windows.Media.SpeechRecognition` can only be used in apps with package identity and not in unpackaged apps. `python -m azerlingo` has no package identity.
- On the same computer, Win+H could enter speech into the overlay's draft box.
- The legacy offline engine (`System.Speech`) was tried once with 20 seconds of Chinese dictation and recognized only `呃呃` (“uh, uh”).

The user's decisions of 2026-11-27:

1. Version 2 has no microphone button. The reply page shows one line of text that tells the player to click the draft box and then press Win + H.
2. A local offline model and OpenAI speech-to-text are not adopted because they cost too much.
3. Enabling the decision above is reconsidered after the program is packaged and has package identity. The prototype written at the time, with `voice_input.py`, the microphone button and tests, was not merged into main.

Findings left for the packaging stage:

- The initial silence timeout of continuous recognition defaults to 5 seconds, so recognition ends by itself when the player holds the button without speaking. It has to be raised.
- The stop operation needs an upper limit on waiting. Cancelling a WinRT operation with `asyncio.wait_for` blocks indefinitely, so the prototype switched to a completion callback plus a timeout.
- Synthetic speech played through the speakers cannot replace a human voice for verification, because the recognizer does not detect it.
- With `WS_EX_NOACTIVATE` added to the overlay, WoW stays in the foreground while the microphone is held and the game's sound is not interrupted (170 samples).
