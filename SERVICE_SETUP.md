# Optional services

Start with the [offline practice workflow](USER_GUIDE.md). It needs no
service keys. Chat subscriptions do not supply application credentials.
Do not assume that an API request or proxy transfer is free.

## Configure a service

1. Decide whether the page or dataset permits processing by the provider.
   Keep private content, signed-in pages and sensitive identifiers local.
2. Open settings.bat privately. Keep the local .env out of Git. Leave
   unused services blank. Restart after editing.
3. For selector suggestions, AI_BASE_URL and AI_MODEL enable the existing
   compatible chat client. AI_API_KEY supplies a credential if needed.
   Verify the base address, model access, billing and retention policy
   with your chosen service before enabling it. A simplified HTML sample
   can still reveal text and links. Inspect proposed selectors in Preview.
4. For permitted geographic research only, configure PROXY_URL using the
   provider's documented connection settings and opt in on the scraper.
   The provider can observe connection metadata. Respect aggregate limits
   and stop on access denial. Leave proxies off for browser sessions.
5. Confirm configuration through GET /api/meta. Its flags indicate
   configuration only. They do not prove remote connectivity or available
   credit. Clear the settings and restart to disable the services.

Use the API editor's authentication fields for an authorized data source.
Never put a secret in a source URL, workflow, prompt or exported dataset.
The local .env is separate from the encrypted saved scraper values.
Named provider integrations and cost accounting remain under development.
