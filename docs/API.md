# Sarvam configuration, consent and cost

The studio starts offline. No setup credential is required for project management, reference selection, recording, timeline editing, resume extraction, manual caption editing, local podcast mixing or video composition.

1. Open **Settings** and set the local monthly budget in rupees. Zero disables the limit. Choose a 10–300 second timeout and save. Enable Sarvam by leaving **Disable Sarvam** unchecked.
2. Use your own authorized Sarvam workspace. Follow [Sarvam’s getting-started guide](https://docs.sarvam.ai/api/api-guides-tutorials/voice-cloning/overview) to obtain a key. Enter it only in **Connect Sarvam**. The connection test reads the voice library. It does not submit text for synthesis or prove that other models are enabled.
3. Leave storage unchecked for a tab-only session. The local server receives the key in a request header, uses it for that request and does not log the header. The studio does not put it in HTML, URLs, browser storage, SQLite or exports. Do not paste credentials into project text. Browser extensions and password managers are separate.
4. Optional **Store in Ubuntu’s Secret Service keyring** saves the key after a successful library request. **Use stored key** asks the local server to fetch it. The backend uses a dedicated Secret Service schema. The control appears when the Python binding loads. A working, unlocked keyring is still required. Disconnect clears this tab. **Remove stored key** deletes the keyring entry after confirmation. No plaintext fallback is used.
5. For each metered operation, read the transfer summary and estimate. Only **Send to Sarvam** starts it. Cloning also needs the ownership or permission checkbox. Uploaded reusable voices can be available to others in the provider workspace. Confirm your rights and account policy first.

## Network and pricing reference

Official documentation reviewed on 24 December 2026. All provider requests use the fixed HTTPS host `api.sarvam.ai` with certificate verification and the `api-subscription-key` header. A live account was not connected for development.

| Tool | Documented operation | Studio behavior |
| --- | --- | --- |
| Library | [List and manage voices](https://docs.sarvam.ai/api/api-guides-tutorials/voice-cloning/overview) | GET `/voices`, paginated. Only ID, display name, language and status are returned locally. |
| Save voice | [Create voice](https://docs.sarvam.ai/api-reference/voice-cloning/create-voice) | POST `/voices/create` with name, language, optional provider denoise and chosen WAV. A local preview is kept. No separate registration price was verified. Check the workspace before registering. |
| Narration and dialogue | [Clone](https://docs.sarvam.ai/api-reference/voice-cloning/clone) | POST `/voices/clone` with either a saved ID or reference audio. Up to 950 characters per studio part. Provider pace 0.5–2×, WAV at 24 kHz. Estimate ₹2 per 1,000 characters. |
| Transcription | [Saaras REST](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) | POST `/speech-to-text`, `saaras:v4`, segment timestamps, up to 28 seconds per sequential request. Estimate ₹0.49 per minute. |
| Translation | [Translate text](https://docs.sarvam.ai/api-reference/text/translate-text) | POST `/translate`, `sarvam-translate:v1`, explicitly selected languages. Estimate ₹2 per 1,000 characters. |
| Scripts and interviews | [Chat completions](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2) | POST `/v2/chat/completions` using Sarvam 105B or its conversations variant. Text from the requested task goes to Sarvam. Resume files stay local. Extracted text is included in an interview drafting request. |

The [public pricing table](https://www.sarvam.ai/api-pricing) can change. The writing estimate applies ₹10 per million input tokens and ₹25 per million output tokens as a planning proxy across both 105B options. It counts UTF-8 input bytes plus a 1,000-unit allowance and the full 3,072-token output cap. This deliberately conservative heuristic is not a tokenizer or provider invoice. Confirm your model, discounts, taxes and credit balance with Sarvam.

## Failures and privacy

- Usage is recorded before each metered call. The ledger reserves uncertain attempts to reduce overspending. A network error, 429 or rejected request can leave an unconfirmed entry that counts toward this month’s budget even if the provider did not charge. No automatic retry or automatic continuation after restart occurs. Review the provider dashboard before manually retrying.
- Estimates cover this installation only, excluding potential voice-registration costs, other tools, account changes and untracked external activity. A 401 or 403 can mean missing key permissions. A 402 indicates credit trouble. Wait before retrying a 429.
- The connection test requires voice-library access. A key restricted to text-only services may fail this check. No account balance, remote preview or paid feature entitlement is inferred from the list.
- Closing the tab does not cancel an in-flight provider request. An interrupted section may have succeeded remotely. Check the request history, then resume deliberately.
- The server trusts the local Linux user. Keep the port private. Local processes and browser extensions are outside its isolation boundary. Close the app on shared machines. Assume recordings, resume text and exports are sensitive.

