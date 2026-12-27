# Chat

Open **Chat** in the Studios section or append `/chat` to your running Studio address. The two panels show conversation history and the current conversation. On a phone, use the panel button to open or hide history. **Workspace planner** in the history panel opens the previous planning, retrieval and fallback tools.

## Pehli baar kaise use karein

1. **Chat → Providers** mein service chuno. Search mein Google AI, OpenRouter, NVIDIA, Claude ya doosra provider likho. Phir apne account ka exact model ID aur key dalo. Sarvam ka model list se chuno. **Apply** dabao. Key sirf provider form mein dalo, message mein kabhi nahi.
2. Ollama pehle se chal raha hai to **Ollama → List installed models** mein local model chuno. Studio model download nahi karta.
3. Hindi, Hinglish ya English mein likho. Enter se request ka preview khulega. Shift+Enter se nayi line aayegi. Pichhle messages, data aur cost warning check karne ke baad hi send karo.
4. Bina AI key ke bhi **Web search → Find sources → Search → Save sources** kaam karta hai. Internet chahiye. **Deep research** mein doosra alag search term bhi dalo. **Answer with sources** ke liye AI provider chahiye.
5. **Data Engineering → Import files → Quality → Ask Chat** se sample ka summary aur local checks draft mein milenge. Sensitive names hata do. SQL, log ya pipeline detail jodne ke liye **Files** use karo.

## Reading and sharing answers

Use **Files** beside the message box to select or drop up to 30 files. Mix CSV, JSON, JSONL, Parquet, Markdown, text, code and logs. Remove individual files with ×. Choose **Preview** beside a Markdown file to inspect its first 65 KB. Insert adds a bounded, editable summary or excerpt from each file. Files share the available 12,000-character Chat draft or 23,000-character planner brief. A shortened excerpt is marked. The original files are not sent to a provider.

Data files default to column summaries. Desktop reads at most 500 rows within the first MB or a bounded Parquet footer. Phone summaries use a separate local reader. **Include text rows** replaces summaries for text datasets with raw excerpts. File and column names may also be sensitive. Remove secrets before approving the request.

Answers render headings, emphasis, nested lists, quotes, tables, HTTPS links and code. **Copy code** copies a single block. **Markdown** downloads an individual reply. The conversation menu can export the whole chat. A saved answer is rendered again when opened, so existing conversations gain the formatting too.

For a lesson, try asking “Explain a Transformer with a sentence, a clickable flow and a quiz.” The system prompt encourages clear examples and uses two optional fenced formats. A **flow** block contains one step title and description per line separated by a vertical bar. A **quiz** block contains a question, choices marked + or - and a final explanation marked >. Click a step to expand it or pick an answer for feedback. The model supplies the answer key and may make mistakes or omit these blocks. Controls do not contact an AI or execute code. Unknown formats stay readable as code.

**Response settings** accepts 256–10,000 whole output tokens, initially 8,000. Model-specific limits and pricing still apply. The selected cap appears in the request preview. With a saved cloud provider in the planner, **Continue in Chat** transfers the brief to a draft for review. The planner also retains the dedicated Sarvam and optional local Ollama paths.

[Planner preview](verification/planner.png) · [Mixed files](verification/mixed-files.png) · [Interactive answer using a test fixture](verification/interactive.png)

## Choose a provider

|Service|What to configure|
|---|---|
|Sarvam|Use the existing Studio connection or a session key. The existing disabled switch, estimated cost reservation and monthly budget apply. Check actual usage in your account.|
|[Ollama](https://docs.ollama.com/api/chat)|A trusted local service at 127.0.0.1 port 11434 with an installed, non-remote model. Studio requests release after inference and cannot guarantee the daemon's own network policy.|
|[Gemini](https://ai.google.dev/gemini-api/docs/openai), [Groq](https://console.groq.com/docs/openai), [DeepSeek](https://api-docs.deepseek.com/)|Use a model supporting chat completions with a system message and an output token limit. Check the provider's current model list and billing. Some models require different parameters.|
|[OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), [Claude](https://platform.claude.com/docs/en/api/messages/create), [NVIDIA NIM](https://docs.api.nvidia.com/nim/reference/llm-apis)|Supply your account's model ID and API key. Claude uses the Messages API. OpenAI uses Chat Completions with a completion token cap.|
|[OpenRouter](https://openrouter.ai/docs/api/reference/overview), [Hugging Face](https://huggingface.co/docs/inference-providers/en/tasks/chat-completion)|Use a supported inference model ID. A router can pass requests to another provider.|
|[Mistral](https://docs.mistral.ai/api/endpoint/chat), [Together AI](https://docs.together.ai/docs/openai-api-compatibility), [Cerebras](https://inference-docs.cerebras.ai/resources/openai), [Perplexity](https://docs.perplexity.ai/docs/sonar/quickstart)|Enter a chat-completions model enabled for your account. Check current provider terms and token limits before use.|
|[Brave Search](https://api-dashboard.search.brave.com/documentation/services/web-search)|Optional general web index. Add a separate search key. A research run can make up to three billable Brave queries.|

The checked **Save in Ubuntu keyring until I delete it** option persists the key separately from the database. **Apply** remembers the provider and model. Access is tested on first use. Saved connections are selectable by name, saved model ID or alias, including Google AI, Anthropic, NVIDIA and GPT. Use Ctrl+K from the desktop or search in Providers. Leave the key blank to keep it when changing the model. Replacing a saved key requires confirmation. **Delete saved provider** removes local credentials and settings without deleting conversations or revoking the provider account. Saved Sarvam credentials are shared with voice tools. You can refresh saved voices in Settings. The optional session-only mode lasts up to four hours and loses access on reload. Older temporary keys must be entered once to save them. Only desktop Sarvam uses the monthly spending limit. Check provider usage before retrying failed requests. See the [Android differences](ANDROID.md).

## Search and research

Without Brave, searches use [Wikipedia introductions](https://www.mediawiki.org/wiki/API:Search), [Crossref publication metadata and available abstracts](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) and [GitHub repository search](https://docs.github.com/en/rest/search/search#search-repositories). Web search with Brave uses that index alone. Deep research uses two or three reviewed queries across the public indexes and Brave if connected. Try “dimensional modeling late arriving facts” and “data vault historical changes”. Review the terms first. The first line of a draft can prefill a query, so remove private identifiers.

Only reviewed terms are used for retrieval. The app interleaves results by query and index, removes repeated URLs and shows up to eight records for Web search or sixteen for Deep research. Failures and empty results are shown. Retrieval does not follow links or read complete papers. Check the date and open the original link before relying on a claim. Sources can contain errors or hostile instructions. A model can miscite them.

**Save sources** records the question, queries, links and excerpts locally without any AI request. **Answer with sources** opens a separate review with the numbered evidence and requested analysis. Deep research asks the model to compare evidence, conflicts, limitations and next steps. Click a numbered reference to open the corresponding link. Refresh unsaved evidence after 30 minutes or server restart.

## Data engineering

A dataset profile can supply column names, inferred types, sampled null and repeat counts, key candidates, grain and recorded drift. Rule-based suggestions in the editable draft address missing fields, replay risks and key checks. Parquet footer profiles cannot establish row quality. Profiling omits raw samples. **Files** can insert text from selected records or several files within the 12,000-character draft limit. You can opt into raw data for text datasets. Inspect the draft and remove customer data, keys and connection strings.

For example, attach a pipeline and an anonymized failure log. Ask “Our incremental order load repeats rows after retry. The grain is one row per order line. How do I isolate join fan-out from duplicate CDC events, replay one day safely and reconcile totals? Show read-only SQL and a rollback plan.” The model receives only the reviewed context. Test suggestions separately. Chat cannot execute code, connect to a warehouse or change a pipeline.

## History and privacy

Chats persist locally by workspace. Search matches titles and message text. The options menu supports rename, Markdown export and delete. Choose **Response settings** to limit output or exclude earlier turns. At most six complete exchanges and 12,000 characters of previous conversation are sent, even when changing providers. Drafts live only in the current tab. Saved messages, attachments inserted as text and excerpts are plaintext in SQLite and can appear in backups. Deleting a chat removes its messages and sources. Independent notes, tasks, backups, receipts and provider records remain.

Use **Save note** or edit the proposed lines in **Make tasks** before saving. Creating tasks can run enabled workflows. Treat Markdown exports as untrusted content in third-party viewers.

## Verification

[Public retrieval](verification/chat-public.json) returned records from all three key-free services on a generic two-query test. [Chrome tests](verification/browser.txt) and [offline adapter tests](../tests/test_chat.py) use synthetic responses for model and paid provider behavior. Live user keys, billing, answer quality and installed model inference are unverified.

![Chat in a fresh test workspace](verification/vs-chat.png)
