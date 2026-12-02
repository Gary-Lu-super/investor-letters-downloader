# Optional: add the letters to Gemini Notebook (NotebookLM)

**English** | [繁體中文](notebooklm.zh-TW.md)

This feature is **optional**. If you only want the letters on your own computer you do not need this page —
just run `python -m shareholder_letters` as described in the [README](../README.md).

With `--notebook`, once the download finishes the program uses Google's official **Gemini Notebook API**
(the product formerly called NotebookLM) to create a notebook and add each local letter as a source.

> ⚠️ **Copyright**: the letters are copyrighted by their author. Keep any notebook that holds them private; do not share it publicly.

## Installation

```bash
pip install -e ".[notebook]"      # or: pip install google-auth-oauthlib
```

## Usage

```bash
# Download to your machine, then add to a notebook
python -m shareholder_letters --notebook

# Already downloaded: only sync to the notebook (does not contact the Berkshire site)
python -m shareholder_letters --skip-download --notebook

# Only a range of years
python -m shareholder_letters --start-year 2000 --end-year 2024 --notebook
```

| Option | Description |
|---|---|
| `--notebook` | Turn this feature on |
| `--notebook-title TITLE` | Notebook to reuse or create (default `Berkshire Hathaway Shareholder Letters`) |
| `--notebook-id notebooks/<id>` | Add to this specific existing notebook |
| `--client-secret PATH` | OAuth client JSON (default: looks for `./client_secret.json`, then `./credentials.json`) |
| `--token-cache PATH` | Where the OAuth token is cached (default `~/.config/shareholder-letters/notebook_token.json`, outside the repository) |
| `--project ID` | Google Cloud project, required with gcloud credentials (or set the `GOOGLE_CLOUD_PROJECT` environment variable) |
| `--no-wait` | Do not wait for the notebook to finish processing after upload |
| `--open` | Open the browser when done |

## Authorization setup (one time)

### Prerequisites

- A **personal Google account**. The API is in Public Preview; Google Workspace accounts get
  `403 WORKSPACE_ACCOUNT_NOT_SUPPORTED`.
- That account must have **signed in once** at <https://notebook.google.com>, otherwise creating a notebook fails with `404 Account not found`.
- A Google Cloud project (used to enable the API; the API is free during the preview).

### Option A: OAuth client (recommended)

1. In the [Google Cloud Console](https://console.cloud.google.com/), create or select a project
2. Enable the **Gemini Notebook API** (`notebook.googleapis.com`)
3. **Google Auth Platform → Data Access**: add the scope `https://www.googleapis.com/auth/notebook`
4. **Google Auth Platform → Audience → Test users**: add your own Google account (see the note below)
5. **Clients → Create client → Desktop app**: download the JSON and save it as `client_secret.json` in the directory you run the command from
6. Run:

   ```bash
   python -m shareholder_letters --notebook
   ```

   The first run opens a browser to ask for your consent. After that the token is cached under `~/.config/shareholder-letters/`.

> **About the "Testing" status.** A new OAuth app for a personal account starts with the audience set to *External* and the publishing status *Testing*. While it is in Testing:
>
> - Only accounts listed under **Test users** can sign in. If you skip step 4, Google blocks the sign-in.
> - Google expires the authorization **7 days** after consent. When that happens the program simply opens the browser again so you can sign in once more.
>
> To avoid the weekly sign-in, publish the app (**Audience → Publish app**, status *In production*). Google may then show an "unverified app" warning during sign-in, which is expected for a personal tool.

### Option B: gcloud

```bash
gcloud services enable notebook.googleapis.com --project=PROJECT_ID
gcloud auth application-default login \
  --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook

python -m shareholder_letters --notebook --project PROJECT_ID
```

### Option C: pass an access token directly

```bash
export NOTEBOOK_ACCESS_TOKEN=$(gcloud auth application-default print-access-token)
export GOOGLE_CLOUD_PROJECT=PROJECT_ID
python -m shareholder_letters --notebook
```

> ⚠️ `client_secret.json`, `credentials.json` and every token file are already in `.gitignore`. **Never commit them.**

## How syncing works

- A notebook you own with the same title is reused; otherwise a new one is created.
- Each letter becomes one source, named `<year> Berkshire Hathaway Shareholder Letter`.
- From 1998 on, the original PDF is uploaded. For 1977–1997 the plain-text version in `text/` is uploaded (the API does not accept HTML).
- **Safe to re-run**: a source that is already in the notebook under the same name is skipped, so only missing ones are added (for example the new letter each year).
  Sources that previously failed processing (`FAILED`) are uploaded again.
- Uploads are paced automatically (the API allows 20 sources per minute per user); on `429` the program waits as the server instructs and retries.
- If the API still answers `429` after the retries, the run stops instead of trying every remaining letter. A notebook that has reached its source limit answers this way too.
- If sign-in or permissions fail part-way, the run stops and still reports what was added and how many letters were not attempted. Re-running picks up where it left off.
- After uploading, the program waits until each source is `ACTIVE` or `FAILED` before reporting the result.
- When it finishes, open the notebook at <https://notebook.google.com> and start asking questions.

## Limits

| Item | Details |
|---|---|
| Number of sources | Free accounts get **50 sources** per notebook (Plus 100, Pro 300, Ultra 600). 1977–2025 is 49 letters, so it just fits; beyond that, narrow the range with `--start-year` or upgrade your plan. |
| No deletion | The API cannot delete notebooks or sources yet. Sources that failed processing have to be removed by hand in the web app. |
| Preview | The API is still in Public Preview and its specification may change. |

Official documentation: [Gemini Notebook API](https://developers.google.com/notebook/docs) ·
[Authentication](https://developers.google.com/notebook/docs/authentication) ·
[Sources](https://developers.google.com/notebook/docs/sources) ·
[Rate limits and quotas](https://developers.google.com/notebook/docs/rate-limits)
