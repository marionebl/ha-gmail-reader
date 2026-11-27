# Gmail Reader for Home Assistant

Home Assistant's built-in Google Mail integration only requests the scopes
`gmail.compose` and `gmail.settings.basic`, so it cannot read mail. Gmail Reader
adds a small, read-only integration (scope `gmail.readonly`) that lets
automations react to new mails, for example delivery notifications.

## What it does

- Polls the Gmail API for mails matching a search query (default: delivery
  related keywords in German and English, newer than 2 days).
- Fires the bus event `gmail_reader_message` once per new matching mail with
  `entry_id`, `account`, `message_id`, `thread_id`, `sender`, `subject`,
  `snippet`, `date`, `internal_date_ms`.
- Remembers seen mail ids (max 500) across restarts. The first poll after
  setup records existing mails without firing events.
- Entities per account: sensor `Last mail` (timestamp, attributes `sender`,
  `subject`) and diagnostic sensor `Matched mails today` (mails that arrived
  today and were detected by a poll after setup).
- Action `gmail_reader.get_message` (response only): returns `subject`,
  `sender`, `snippet` and the `text/plain` body (up to 4000 characters) so an
  automation can classify a mail.
- Options: search query and poll interval (default 10 minutes, minimum 5).

Add one config entry per Google account.

## Installation

Install through HACS as a custom repository
(`marionebl/ha-gmail-reader`, type Integration), restart Home Assistant.

## Google Cloud setup

1. In the [Google Cloud Console](https://console.cloud.google.com/) create or
   pick a project and enable the **Gmail API**.
2. Open **OAuth consent screen**, configure it (External), and add the scope
   `https://www.googleapis.com/auth/gmail.readonly`.
3. Add every Google account you want to read as a **test user**.
4. Under **Credentials** create an **OAuth client ID** of type **Web
   application** and add `https://my.home-assistant.io/redirect/oauth` as an
   authorized redirect URI.
5. In Home Assistant open **Settings > Devices & services > Application
   Credentials**, add credentials for Gmail Reader with the client ID and
   secret.
6. Add the **Gmail Reader** integration and sign in. Repeat for each account.

Note: while the consent screen is in **Testing** status, Google expires refresh
tokens after 7 days. Home Assistant then asks you to re-authenticate (reauth).
Publishing the app (even unverified, for personal use) avoids the weekly expiry.

## Example

```yaml
trigger:
  - platform: event
    event_type: gmail_reader_message
action:
  - action: gmail_reader.get_message
    data:
      entry_id: "{{ trigger.event.data.entry_id }}"
      message_id: "{{ trigger.event.data.message_id }}"
    response_variable: mail
  - action: persistent_notification.create
    data:
      message: "{{ mail.subject }}: {{ mail.body[:200] }}"
```

## Development

```
python3.14 -m venv venv && venv/bin/pip install pytest-homeassistant-custom-component
venv/bin/python -m pytest
```
