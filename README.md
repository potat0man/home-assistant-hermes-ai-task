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
- Hermes Agent with its API server turned on and `API_SERVER_KEY` set. The server listens on `127.0.0.1:8642` by default; set `API_SERVER_HOST=0.0.0.0` if Home Assistant runs on another machine.

## Install

Marketplace → three dots → Custom repositories → `potat0man/home-assistant-hermes-ai-task`, category Integration → install → restart.

Manual: download `hermes_ai.zip` from the [latest release](https://github.com/potat0man/home-assistant-hermes-ai-task/releases/latest), unzip it into `config/custom_components/hermes_ai/`, restart.

## Configuration

Settings → Devices & services → Add integration → **Hermes AI Task**.

| Setting | | |
| --- | --- | --- |
| API URL | `http://localhost:8642/v1` | Base URL including `/v1`. For a named profile use `http://localhost:8642/p/<profile>/v1`. |
| API key | | The value of `API_SERVER_KEY`. |

Options (gear icon):

| Option | Default | |
| --- | --- | --- |
| Model | first model Hermes lists, usually `hermes-agent` | Sent as `model`. Hermes lists its agent and your `model_routes` aliases, and runs its default model for names it does not know. |
| Timeout | 300 s | Agent runs that use tools can take minutes. |

To use it for actions that name no entity, and for the Suggest buttons, choose **Hermes** as the preferred AI Task entity for data generation (see [Choosing the preferred AI task entities](https://www.home-assistant.io/integrations/ai_task/)).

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

`result.data.parcel` is `true` or `false`.

## How structured output works

Hermes' API server takes no JSON schema parameter, so the schema is added to the prompt and the reply is parsed leniently: a bare JSON value, one inside a Markdown code fence, or one in a chatty reply are all accepted. The value must be an object with every `required` field; otherwise the action fails with the start of Hermes' reply in the error. Field types are not checked.

## Limits

- Only data generation; image generation is not offered.
- Only image attachments; Hermes refuses other file types.
- Each task is sent on its own (stateless `/chat/completions`). Hermes' long-term memory still applies if you use it.

## Development

```bash
pip install -r requirements_test.txt
pip install $(python script/component_requirements.py)
pytest
```

Releases: push a tag `vYYYY.MM.DD.HHMM` or run the Release workflow; it builds `hermes_ai.zip` and publishes the GitHub release that the Marketplace installs.

## License

[MIT](LICENSE)
