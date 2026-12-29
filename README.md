# MostCited1000

**1,000 days of research. One paper at a time.**

A daily Instagram carousel about the highest-cited, not-yet-featured article or review in the preceding 1,000 calendar days. This starter project generates seven 1080 × 1350 JPEGs, a source-linked caption and a machine-readable manifest, then optionally publishes through the Instagram content publishing API.

## Carousel design

The seven slides are: (1) title, journal/date, smaller OpenAlex citation count and domain/field/subfield/topic; (2) research questions; (3) methods; (4) results; (5) conclusions; (6) limitations; (7) authors, institutions and DOI or OpenAlex identifier. The editorial palette uses warm paper, rust and deep green with bundled Lora and IBM Plex Sans fonts. Text reflows automatically, and long author/institution lists are explicitly abbreviated with a pointer to the original paper.

Every caption ends with `#research #academia #phd #science` and one hashtag generated from the OpenAlex primary topic (for example, `#GlobalCancerIncidenceAndScreening`). If the topic is missing or unusable, the renderer uses the next available classification level, or just the four fixed hashtags.

## Start here

The included offline example is a real, manually source-checked paper: *Global cancer statistics 2022* (2024), DOI [10.3322/caac.21834](https://doi.org/10.3322/caac.21834). OpenAlex listed 47,420 citations on December 28, 2026. The example is labeled **preview**, with no unverified overall or field rank; it is protected against automatic publishing. No API credentials are needed to view the existing images in `examples/rendered/`.

### Local test (Windows or macOS/Linux)

Open a terminal in the extracted project folder and use Python 3.12 (3.11+ should also work). A separate virtual environment is recommended.

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python mostcited.py demo --out build/demo
```

Open the seven JPEGs in `build/demo`, and read `caption.txt`. Use a different output folder for another run; completed drafts are not overwritten.

### First live draft

1. Obtain an OpenAlex API key at [OpenAlex account settings](https://openalex.org/settings/api). A free key is recommended for cursor pagination. Keep it out of chat and source code.
2. Create or reuse an OpenAI API project/key at [platform.openai.com](https://platform.openai.com/api-keys). This is a separate API account/billing setup from the ChatGPT subscription. Set a budget/usage alert. The default configurable model is GPT-6.1 Terra, which supports structured responses; check model availability and pricing in your account.
3. Copy `.env.example` to `.env`, insert the two keys and leave publishing credentials blank.
4. Run:

```bash
python mostcited.py generate --out build/first-live
```

This creates a draft only. Check the original paper, accurate numbers, uncertainty, citation counts, metadata, readability and limitations before posting. If you run it again, use a fresh output folder.

## Exactly how a paper is chosen

- The run's date is in `POST_TIMEZONE` (default America/New_York). The window consists of exactly 1,000 calendar dates, including today: `today - 999 days` through today.
- Request OpenAlex articles and reviews, excluding retracted works, sorted by descending cumulative `cited_by_count`.
- Page forward until the first unseen record. Compare normalized DOI, OpenAlex ID, and normalized title plus first author against the permanent history. The title/first-author check is a conservative heuristic, not a perfect duplicate detector; separately indexed versions may still require review.
- The overall list position includes previously featured works and follows OpenAlex's returned order for citation-count ties. Field rank is optional: one plus the count of more-cited eligible works with the same primary field (ties share the rank). If that query fails, no field rank is shown.
- Citation counts and publication dates use OpenAlex's indexed records at retrieval time. Citation data may change or be corrected. No claim that more citations mean higher scientific quality.
- History is updated only after a confirmed Instagram publish, not a preview. A recorded edition date also prevents multiple posts on the same local day.

## Scientific summary and sources

The script reconstructs the OpenAlex abstract and tries these public, open-access routes in order, stopping at the first verified usable full text:

1. An OpenAlex-hosted cached PDF if available and indexed as open access (uses the existing OpenAlex key).
2. Europe PMC full-text JATS XML for an exact DOI match marked open access.
3. Up to three indexed open-access PDF copies.
4. OpenAlex-hosted structured GROBID XML if available and indexed as open access.
5. Up to three indexed open-access publisher or repository landing pages, including a discovered PDF link and validated article-body HTML.

The script compares paper titles or DOIs, assesses the amount and structure of extracted text, and excludes obvious abstract-only and paywall pages. It does not bypass paywalls or login restrictions. OpenAlex content downloads count toward its API allowance; check the [OpenAlex API documentation](https://developers.openalex.org/) for current limits. Temporary HTTP 429/5xx failures on public GET downloads are retried, including image downloads during Instagram preparation. The actual publish POST is never automatically retried.

The PDF extraction limit is 400,000 characters (up to 150 pages and 50 MB); additional body extraction limits apply to XML/HTML. **Full text is required by default:** if no usable complete extraction is obtained (including abstract-only sources or no text), it writes a review request and holds publication. It never silently substitutes a lower-ranked paper or publishes an abstract-only carousel. Complete extraction here means the source met programmatic checks and no known truncation occurred; it is not proof of the completeness of the source or its interpretation. XML/HTML extraction can miss figures, equations, tables, and supplements; PDF extraction is text-only and scanned PDFs may need OCR. These heuristics may reject some genuine full-text articles or miss omissions in an extracted body. Keep the manual review process. If no supported results can be extracted, generation stops rather than inventing facts.

The OpenAI Responses API extracts five sections using a strict schema: research questions, methods, results, conclusions, and limitations. Each bullet needs a short exact evidence span in a supplied abstract, PDF page or verified article-body chunk; local checks reject unverifiable evidence, excessive length, or missing results. The public graphics contain paraphrases, not evidence quotes. The manifest retains referenced page/abstract/body chunk IDs for checking. An exact span check reduces fabricated citations but **does not prove that the generated interpretation is correct**. Review drafts before enabling unattended publishing, especially for sensitive or quantitative findings. Long author/affiliation lists are explicitly abbreviated on the image, with the indexed list in the private draft manifest and original paper linked.

`examples/sample.json` is a manual example, not a claim that the live model or selection API produced that particular carousel. The source study was published April 4, 2024; the sample selection date falls inside its rolling window. The overall ranking for that day was not verified.

## When a paper needs your help

### Set up notifications once

On GitHub, [notification settings](https://github.com/settings/notifications) → **System → Actions**, choose email and/or GitHub notifications, and optionally restrict them to failed workflows. Watch the repository. [GitHub explains](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs) that scheduled workflow notifications go to the user responsible for the schedule; make sure that is your account. The workflow intentionally ends with a failed **Notify owner — full text needed** step, so these normal failure alerts notify you without a separate mail provider or credentials.

Missing/incomplete full text does **not** mark a paper as posted. The run summary shows the title, citation count, DOI/source link, OpenAlex ID, and reason. A downloadable `mostcited1000-fulltext-request` artifact and the default-branch file `state/fulltext_request.json` contain public bibliographic metadata only. Use the default branch to ensure the request is committed to the repository. A scheduled run may send another alert the next day if review is still needed.

### Supply a PDF privately

1. Open the paper's DOI/publisher link through Rutgers or another authorized institutional route. Obtain a searchable PDF. Store it **outside the repository**, not in a GitHub issue, a public repository or a workflow artifact. The project also ignores PDF files as a secondary precaution.
2. In your local clone, pull the latest default branch. Make sure your local environment is configured with `OPENAI_API_KEY` and dependencies installed as in the local setup above.
3. Process the PDF locally (Windows PowerShell example):

   ```powershell
   git pull
   python mostcited.py review-pdf --pdf "C:\Users\YOURNAME\Downloads\paper.pdf" --confirm-authorized --out build/manual-review
   ```

   **Only use `--confirm-authorized` if your access/license permits sending extracted paper text to your configured OpenAI API.** The script reads the PDF locally, verifies the indexed title or DOI against its opening pages, and sends extracted text to the summarization API. It does not upload/commit the PDF itself or store extracted source quotes in the output. If you cannot share the extracted text with the API, use an authorized open version or leave the edition on hold. If extraction is partial, find a better copy; only after checking the missing pages may you explicitly use `--accept-partial`, which labels the eventual post as manually reviewed partial text.
4. Open the seven slides and caption in `build/manual-review`; compare them against the original. These are previews and cannot be directly published. Once satisfied, run:

   ```powershell
   python mostcited.py approve-review --draft build/manual-review/reviewed_summary.json --confirm
   ```

   This creates `state/reviewed_summaries/W...json` for the selected OpenAlex work. Inspect the file; it should contain **only original paraphrases, page IDs and paper identity**, not the paper itself or supporting verbatim quotes. Commit and push **only that file** (replace W123456789 with the ID printed by the command):

   ```powershell
   git add state/reviewed_summaries/W123456789.json
   git commit -m "Approve full-text review for W123456789"
   git push
   ```

5. Trigger a **new** workflow run, choosing preview first, then publish when satisfied and enabled. Do not rerun the historical failed job, which may use an older Git revision. Alternatively wait for the next scheduled run. The script re-ranks the current rolling 1,000-day window before generating the post. If the reviewed work remains the highest-cited unfeatured eligible paper, it uses the approved summary and the current citation count. Otherwise, the approved summary remains available if that work is selected again, and the new top paper is handled normally. A stale or already-featured paper cannot be forced into the feed. Use a new local output folder for subsequent reviews.

## GitHub Actions setup

The project includes `.github/workflows/daily.yml`, ready to install in a new repository. It runs tests and can generate a carousel, then uploads a downloadable workflow artifact for review. It is **inactive for scheduled runs by default**.

1. Create a repository called `mostcited1000` (or another name). Copy the extracted project's contents into the repository root, including the hidden `.github` directory. Commit and push them. Do not commit `.env`, tokens or keys.
2. In repository **Settings → Secrets and variables → Actions → Secrets**, add:
   - `OPENALEX_API_KEY`
   - `OPENAI_API_KEY`
3. On the **Actions** tab, choose **MostCited1000 Daily Edition → Run workflow**, and choose `demo` for a no-network visual test or `preview` for a live paper. Download the `mostcited1000-carousel` artifact after it completes.
4. Keep testing in preview mode until you are happy with the design and summary reliability.

### Connect Instagram later

Create the `@mostcited1000` account if the handle is available, make it a professional account, and configure the Meta app's Instagram publishing permissions. You may be able to reuse the app infrastructure from another project, but you must authorize the **new account** and use its own correct account ID/token. This starter does not presume access to an existing Instagram or GitHub account.

The Meta content publishing API requires publicly accessible image URLs. The included GitHub workflow commits the seven rendered JPEGs into `public/YYYY-MM-DD/W.../` and uses immutable raw GitHub URLs. **Publishing with this stock workflow therefore requires a public GitHub repository**, which will also make the code, public images, history and pending transaction metadata visible. No credentials or extracted paper text are committed. Start with a private repository if desired and leave publishing disabled; for private-code deployment, use a separate public image host/CDN (the Python publishing command supports a custom image base URL) and adapt the hosting step first.

Add the following GitHub **secrets** only after configuring the account:
- `IG_USER_ID`: numeric ID of the new professional Instagram account
- `IG_ACCESS_TOKEN`: authorized token for that account

Add repository **variables**:
| Variable | Value |
| --- | --- |
| `IG_GRAPH_HOST` | `graph.instagram.com` for Instagram Login; `graph.facebook.com` if your existing integration uses Facebook Login |
| `IG_API_VERSION` | Version supported by your Meta app (official examples currently use `v27.0`; verify in your app) |
| `OPENAI_MODEL` | Optional override; default `gpt-6.1-terra` |
| `POST_TIMEZONE` | Optional; default `America/New_York` |
| `PUBLISH_ENABLED` | Leave absent/false until ready; set `true` to allow real publishing |
| `DAILY_ENABLED` | Leave absent/false until ready; set `true` to allow the daily schedule |

Verify your repository's write permissions and protections allow the workflow bot to push history and images to the default branch. Never run publishing against the FlavorSynergy account by accident. Confirm the intended numeric Instagram ID.

When ready, set `PUBLISH_ENABLED=true` and manually run `publish` once to test actual publishing. Check the account and saved history. Only then set `DAILY_ENABLED=true`. The schedule is 15:17 UTC every day (10:17/11:17 AM Eastern, depending on daylight saving). It can be changed in the workflow. GitHub scheduled runs can be delayed. With `DAILY_ENABLED=true` but `PUBLISH_ENABLED` absent/false, the schedule generates drafts only.

## Publication safety and recovery

Each automated publishing run verifies remotely hosted slide bytes against the locally generated files, creates carousel containers, commits and pushes `state/pending.json`, and only then calls the publish endpoint. GitHub Actions serializes daily runs. The publishing request is **not automatically retried**. Successful posts are written to `state/history.json`. If publishing or saving history has an uncertain outcome, the existing pending transaction blocks subsequent runs.

If a run leaves pending state, inspect the account and container status before doing anything. Do not delete or clear pending state until the outcome has been established. If the post exists, the following command confirms its edition token and media type from the actual Instagram media, then writes history and clears pending state:

```bash
python mostcited.py reconcile --media-id VERIFIED_NUMERIC_MEDIA_ID --confirm
```

Persist the updated state in the repository before re-enabling daily runs. If the container expired or failed and you verified no post exists, only then remove the pending record and commit that recovery. In case of a runner/push failure after publishing, the previously committed pending record still blocks a duplicate automated attempt.

For custom local hosting, upload only the generated JPEGs to the public HTTPS host first, then run `python mostcited.py prepare --out build/first-live --image-base-url https://YOUR_HOST/PATH`. Persist the generated pending state durably before running `python mostcited.py publish --confirm`. The latter performs a real post; do not use it for previews.

## Project files

- `mostcited.py`: daily selection, source access, summarization, state management and Instagram publishing
- `render.py`: original, dynamically fitted Instagram carousel and caption renderer
- `state/history.json`: permanent published-paper history (initialize once; do not overwrite)
- `state/fulltext_request.json`: generated public bibliographic data for a missing full text
- `state/reviewed_summaries/`: human-approved paraphrased summaries keyed by work ID; **never store PDFs or extracted text here**
- `examples/sample.json`, `examples/rendered/`: checked sample metadata, summaries and images
- `tests/`: offline automated tests
- `.github/workflows/daily.yml`: disabled-by-default daily workflow
- `.env.example`: configuration template
- `assets/fonts/`: bundled Lora and IBM Plex Sans fonts and licenses (plus original font assets)

## Documentation

- [OpenAlex filtering](https://help.openalex.org/api/filtering/)
- [OpenAlex authentication](https://help.openalex.org/api/authentication/)
- [OpenAlex data works](https://help.openalex.org/data/works/)
- [OpenAI structured model outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [OpenAI model documentation and current pricing](https://developers.openai.com/api/docs/models/gpt-6.1-terra)
- [Meta content publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing)
- [GitHub workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)

**Test status:** The included offline demo and automated unit tests were run successfully. The actual live OpenAlex API retrieval, OpenAI summary API, GitHub runner, hosting and Meta publishing need to be verified with your own configured accounts. No account was created, no external repository was modified, and no Instagram post was published during prototype development.
