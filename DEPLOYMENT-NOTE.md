# Before publishing NEVIC AI

This ZIP is a complete updated copy of the current FastAPI project for local development.

**Do not deploy this version publicly on Render yet.** The current app has no login, no per-user conversation isolation, and the server middleware only permits localhost hostnames. Removing that protection alone would expose the app and its stored conversations/API usage.

Before public deployment, implement and test: account authentication, per-user conversation and note ownership, CSRF/origin protections, request rate limits and abuse controls, a persistent production database, and Render-compatible host/proxy handling. Keep `GROQ_API_KEY` in Render environment variables, never in GitHub.

The visible interface now says `Powered by Groq`; the actual `GROQ_MODEL=openai/gpt-oss-120b` identifier remains in `.env.example` because it is required by the Groq API.
