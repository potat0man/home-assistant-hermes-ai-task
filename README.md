# Hermes AI Task for Home Assistant

<img src="brand/icon.png" alt="" width="96" align="right">

Use [Hermes Agent](https://hermesagent.com) as an **AI Task** entity in Home Assistant, so automations, scripts and the AI suggestions in the UI can hand a job to your own agent and get text or structured data back.

It talks to the OpenAI-compatible API server that Hermes Agent runs (`/v1/chat/completions`), so the agent's own tools, memory and model choice apply to every task.

## Features

- `ai_task.generate_data` with plain text or **structured output** (JSON matching the `structure` you give)
- **Image attachments** (camera snapshots, uploaded images) sent to Hermes as images
- Pick the **model** and the **timeout** in the options; changes apply at once
- Setup retries while Hermes is offline, asks for a new key when Hermes rejects it, and lets you change the URL later (Reconfigure)
- Clear errors in the log and traces: unreachable, wrong key, busy (HTTP 429), task too large, timeout, failed or empty run, no matching JSON

## Requirements

- Home Assistant 2026.3 or newer
- Hermes Agent with its [API server](https://hermes-agent.nousresearch.com/docs/user-guide/features/api-server) turned on

To turn the API server on, add this to `~/.hermes/.env` and restart the Hermes gateway:

```bash
API_SERVER_ENABLED=true
API_SERVER_KEY=your-key   # at least 16 characters, e.g. from: openssl rand -hex 32
API_SERVER_HOST=0.0.0.0   # only if Home Assistant runs on another machine
```

## Install

1. Open **Marketplace** (**HACS** before Home Assistant 2026.11) → three dots → **Custom repositories**.
2. Add `potat0man/home-assistant-hermes-ai-task` with the category Integration, and install it.
3. Restart Home Assistant.

Manual: download `hermes_ai.zip` from the [latest release](https://github.com/potat0man/home-assistant-hermes-ai-task/releases/latest), unzip it into `config/custom_components/hermes_ai/`, restart.

## Configuration

Go to **Settings → Devices & services → Add integration → Hermes AI Task**.

| Setting | Value |
| --- | --- |
| API URL | Base URL including `/v1`, for example `http://192.168.1.20:8642/v1`. `localhost` only works if Hermes and Home Assistant share the same host network. |
| API key | The value of `API_SERVER_KEY`. |

Options (gear icon):

| Option | Default | Description |
| --- | --- | --- |
| Model | first model Hermes lists, usually `hermes-agent` | Hermes lists its agent and your `model_routes` aliases. It runs its default model for names it does not know. |
| Timeout | 300 s | 10 to 1800 s. Agent runs that use tools can take minutes. |

To use Hermes for the **Suggest** buttons and for actions that name no entity, go to **Settings → System → AI** and select it under **Data generation tasks**.

### Named profiles

A Hermes profile is chosen by URL, not by the model option: `http://192.168.1.20:8642/p/<profile>/v1`. Use the profile's own `API_SERVER_KEY` from `~/.hermes/profiles/<profile>/.env`; the default key does not work there. If the URL gives an error, check that `gateway.multiplex_profiles` is not turned off in Hermes. Add the integration once per profile to get an entity for each.

## Examples

Text:

```yaml
action: ai_task.generate_data
data:
  task_name: morning summary
  entity_id: ai_task.hermes
  instructions: >-
    Summarize today's calendar and the weather forecast in two sentences.
response_variable: result
```

`result.data` holds the text.

Structured data:

```yaml
action: ai_task.generate_data
data:
  task_name: parcel check
  entity_id: ai_task.hermes
  instructions: Is there a parcel at the front door?
  structure:
    parcel:
      selector:
        boolean:
      required: true
    description:
      selector:
        text:
  attachments:
    media_content_id: media-source://camera/camera.front_door
    media_content_type: image/jpeg
response_variable: result
```

`result.data.parcel` is `true` or `false`, so a later step can check it:

```yaml
condition: template
value_template: "{{ result.data.parcel }}"
```

## How structured output works

Hermes' API server takes no JSON schema parameter, so the schema is added to the prompt and the reply is parsed leniently: a bare JSON value, one inside a Markdown code fence, or one in a chatty reply are all accepted. The value must be an object with every `required` field; otherwise the action fails with the start of Hermes' reply in the error. Field types are not checked.

## Limits

- Only data generation: no image generation, and no `ai_task.evaluate`.
- Only image attachments, because Hermes refuses other file types. One request can be up to 10 MB, which is about 7 MB of images.
- Each task is sent on its own, without earlier tasks. Hermes' long-term memory still applies if you use it.
- Every task is a full agent run, so Hermes can use any tool you gave it, including ones that change things. For tasks that should only answer, use a profile with fewer tools.

## Troubleshooting

| Error | What to do |
| --- | --- |
| Can't reach Hermes | Check that the gateway runs and that `API_SERVER_HOST` allows other machines. Open `http://<hermes>:8642/health` to test. |
| Hermes rejected the API key | Enter the current `API_SERVER_KEY` when Home Assistant asks for it. A named profile has its own key. |
| Hermes is busy | Hermes runs 10 requests at a time by default. Raise `gateway.api_server.max_concurrent_runs`, or spread your automations out. |
| Hermes did not answer within … seconds | Raise the timeout in the options. |
| Hermes did not finish the task | The run failed in Hermes, for example because of a model provider error. The cause follows in the message; the Hermes log has the details. |
| Hermes returned no JSON matching the structure | Make the instructions clearer, or make fields optional if they can be missing. |

## Development

Needs Python 3.14.

```bash
pip install -r requirements_test.txt
pip install $(python script/component_requirements.py)
pytest
```

Releases: run the Release workflow with a version like `2026.12.21.2119`. It updates `manifest.json`, creates the tag, builds `hermes_ai.zip` and publishes the GitHub release that the Marketplace installs.

## License

[MIT](LICENSE)
