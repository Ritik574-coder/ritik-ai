# Ritik AI on Android

## Test the app

Copy **Ritik-AI-test.apk** from the releases directory to the phone. Open it in the Android file manager and review the Android installer prompt. The APK uses a local test certificate. Only install a copy whose hash matches the private build output. There is no need to install Python, a local server, individual libraries or a model. The minimum OS is Android 9. Use a current Android System WebView. Android requires user confirmation for installation.

Use **Providers** to search by name, model or alias. Try Google AI, NVIDIA, OpenRouter or Claude. Select the provider, enter a compatible model ID and your own key, and tap **Apply**. By default the key is saved locally. The app checks model access on the first approved request. Delete saved connections from Providers. If you choose session-only mode, the key is held by this app process and lost when it closes.

## Version 1.1.0

The new test APK has version code 2 and the same local test signing key as the prior build. Update it in place to preserve app data. Use the Files button beside the message box for multi-select, including CSV, JSON, JSONL, Parquet metadata and Markdown preview. Select multiple files in the Android document picker where supported. Chat defaults to an 8,000-token maximum, adjustable up to 10,000. The phone runs the same Markdown, interactive step and quiz renderer as desktop. Local profiles apply to the selected sample, with no full delivery scans on the phone.

## Scope of this build

The phone edition includes Chat, reviewed cloud requests, public web search, multi-query research, cited answers, data engineering prompts, text and code attachments, Markdown export, local history, notes and tasks. Public indexes can be used without AI credentials. Thirteen cloud chat services and optional Brave Search share the desktop catalog. Paid calls require a separate review. Android does not use desktop spending limits. Ollama, desktop voice and video, automatic discovery, the full planner, profile processing and background jobs are desktop features. There is no desktop sync. The Android app never needs to connect to a computer.

The app packages its interface locally. The WebView can load only bundled pages. Selected web links open outside the app. HTTPS requests to fixed hosts are made by the Android layer. The APK requests Internet access. File import and export use the Android document picker. Saved keys and workspace state use Android Keystore with AES-GCM. Keys cannot be read through the JavaScript bridge. Cloud providers receive the approved context. Search services receive approved search terms. Do not share confidential data. Uninstalling or clearing app data can permanently remove local content. Export conversations before changing installation or signer. Large libraries are untested and the phone edition saves workspace state as one encrypted document.

## Rebuild

On Linux x86-64, install a JDK 21, Python 3.12, curl, zip and unzip. From the source directory run

```bash
bash android/setup.sh
bash android/build.sh
```

The [download manifest](../android/tools.urls) and [checksums](../android/tools.sha256) pin the build utilities and public Android 36 API definitions. Use the [official command-line build guidance](https://developer.android.com/build/building-cmdline) to review how [bundletool](https://developer.android.com/tools/bundletool) packages Android modules. The build produces a locally signed test APK, an unsigned AAB and a checksum list under releases. Keep the local test signing files private. They are under .runtime/android-build and excluded from source and installer packages. A test certificate is separate from an upload identity.

For the offline UI regression, install the locked test dependencies and run `node tests/mobile-ui.cjs`. The suite loads the APK's actual assets into Chrome and provides a simulated Android bridge. It exercises provider search, credential lifecycle with dummy data, chat review, flagging, source lookup, note creation, history and narrow layouts. Android API implementations, native picker, platform navigation, network behavior, key storage and installation still need a physical device or emulator.

## Play release gates

**Do not upload the unsigned AAB or test APK as a production release.** No Play Console account was accessed or submission made.

1. Confirm the publisher, permanent application ID (currently ai.ritik.workspace), version, audience and territories before the first upload. This build targets Android 16, API 36. Recheck [Play target SDK requirements](https://support.google.com/googleplay/android-developer/answer/16561298?hl=en) before submission.
2. Provide a public privacy policy for the actual developer and app, with contact details, retention, deletion, data recipients and the handling of user-supplied credentials. The in-app explanation is accessible from the help icon. Complete Data safety, AI policy, content rating, target audience, app access and store listing based on the actual configuration. See [User Data policy](https://support.google.com/googleplay/android-developer/answer/10144311) and [app review preparation](https://support.google.com/googleplay/android-developer/answer/9859455).
3. The default Flag action hides an answer locally and excludes it from later context. No report is sent in the test package. To enable developer reports, configure **RITIK_REPORT_URL** at build time with a real HTTPS endpoint you operate. The form shows the destination, category and editable excerpt. The approved POST contains reason, excerpt, provider and model. The service must return HTTP 200 with JSON `{"accepted":true}` on receipt. No key or full thread is attached. Implement rate limits, moderation, abuse prevention and deletion on the receiving service. Verify report delivery, response handling and content safeguards before release. See [AI-generated content policy](https://support.google.com/googleplay/android-developer/answer/13985936).
4. Test on Android with multiple WebView versions, gesture navigation, rotation, keyboard, display sizes, screen readers, restart, loss of connectivity, low storage, real provider permissions, deletion and a signed update. Confirm the app handles interruptions without duplicate billing. Validate provider terms and hosting arrangements before public distribution.
5. Rebuild with the approved configuration, sign the bundle privately with the publisher's upload key, and configure [Play App Signing](https://developer.android.com/studio/publish/app-signing). Start with internal testing. Complete any [closed testing requirements](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en) shown for the developer account. Record approval and listing assets before distribution.
