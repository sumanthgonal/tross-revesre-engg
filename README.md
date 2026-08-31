# LinkedIn Public Profile API

**Live:** https://tross-revesre-engg.onrender.com — [`/docs`](https://tross-revesre-engg.onrender.com/docs)

> **Please read before evaluating — this approach has a hard scope limit.**
>
> LinkedIn serves public structured data for **Influencer and public-figure
> profiles only**. Ordinary member profiles return a ~1.5KB auth wall with no
> profile data at all, and the API reports this as `403 profile_not_public`.
> No amount of parsing fixes that: the data is not sent.
>
> Verified on one machine, seconds apart: `williamhgates`, `satyanadella` and
> `jeffweiner08` all returned `200` with full JSON-LD, while an ordinary member
> profile returned `999` + auth wall on every attempt.
>
> Separately, LinkedIn soft-blocks Render's datacenter IP range, so `source=live`
> from the deployed instance is unreliable even for profiles that do work. To see
> the full pipeline on the deployed service, use `source=sample`:
>
> ```
> https://tross-revesre-engg.onrender.com/v1/profile?url=https://www.linkedin.com/in/williamhgates&source=sample
> ```
>
> This is documented rather than worked around — see
> [Known limitations](#known-limitations) #4.

Accepts a LinkedIn profile URL and returns the profile as structured JSON.

Retrieval is plain HTTP against LinkedIn's public endpoints — **no browser, no
browser automation, no headless Chrome, and no authenticated session.** The
service holds no credentials of any kind.

Its distinguishing feature is that it tells you *why* a field holds the value it
holds. LinkedIn redacts several profile fields for unauthenticated clients, so a
`null` is ambiguous on its own. Every response carries a per-field availability
report that separates **redacted by LinkedIn** from **not exposed publicly** from
**genuinely empty**.

---

## Quick start

```bash
git clone <your-repo-url> && cd linkedin-profile-api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then:

```bash
curl "http://localhost:8000/v1/profile?url=https://www.linkedin.com/in/satyanadella"
```

Interactive docs at `/docs`.

### Docker

```bash
docker build -t linkedin-profile-api .
docker run -p 8000:8000 linkedin-profile-api
```

---

## API

### `GET /v1/profile`

| Parameter | Type | Required | Description |
|---|---|---|---|
| `url` | string | yes | LinkedIn profile URL. Accepts `www.`, bare, and country subdomains (`in.linkedin.com`), trailing slashes, tracking query strings, and legacy `/pub/` paths. |
| `refresh` | bool | no | Bypass the cache. Default `false`. |
| `source` | enum | no | `live` (default) fetches from LinkedIn. `sample` serves a stored capture through the same pipeline. |

**200 response**

```json
{
  "data": {
    "profile_url": "https://www.linkedin.com/in/satyanadella",
    "name": "Satya Nadella",
    "headline": null,
    "about": "As chairman and CEO of Microsoft, I define my mission and that of my company as…",
    "location": "Redmond, Washington, United States",
    "country": "US",
    "profile_image": "https://media.licdn.com/dms/image/...",
    "experience": [
      {
        "company": "Microsoft",
        "title": null,
        "location": "Greater Seattle Area",
        "company_url": "https://www.linkedin.com/company/microsoft",
        "redacted_fields": ["title"]
      }
    ],
    "education": [
      {
        "institution": "The University of Chicago Booth School of Business",
        "url": "https://www.linkedin.com/school/..."
      }
    ],
    "skills": [],
    "certifications": [],
    "languages": []
  },
  "meta": {
    "cached": false,
    "fetched_at": "2025-08-31T12:00:00+00:00",
    "source_url": "https://www.linkedin.com/in/satyanadella",
    "coverage": {
      "available": 5, "partial": 2, "redacted": 1, "unavailable": 2, "empty": 1
    },
    "field_availability": {
      "name":     { "status": "available", "source": "json_ld", "confidence": "high" },
      "about":    { "status": "partial",   "source": "json_ld", "confidence": "high",
                    "note": "Truncated by LinkedIn; the full About text is not served to unauthenticated clients." },
      "headline": { "status": "redacted",  "source": "json_ld",
                    "note": "jobTitle is asterisk-masked for unauthenticated requests. No reliable public fallback exists." },
      "skills":   { "status": "unavailable",
                    "note": "Not present in LinkedIn's public structured data; requires an authenticated session." }
    }
  }
}
```

### Field status values

| Status | Meaning |
|---|---|
| `available` | Extracted cleanly. |
| `partial` | Some components present, others redacted or truncated. |
| `redacted` | Present in the payload but asterisk-masked by LinkedIn. |
| `unavailable` | Absent from the public representation entirely. |
| `empty` | Key present with no entries — see the accompanying `note`. |

`confidence` is **derived from `source`**, not hand-assigned: `json_ld` → `high`,
`og_meta` / `title_parse` → `medium`, because those are parsed heuristically from
composite strings rather than read from structured fields.

### Errors

All errors return `{"error": "<code>", "detail": "<message>"}`.

| Status | Code | Cause |
|---|---|---|
| 400 | `invalid_url` | Not a LinkedIn profile URL. |
| 403 | `profile_not_public` | LinkedIn withholds this profile from unauthenticated clients (ordinary member profiles). Retrying will not help. |
| 404 | `profile_not_found` | No public profile at that URL. |
| 422 | `no_public_data` | Page loaded but carried no profile data. |
| 404 | `sample_not_found` | `source=sample` requested for a profile with no stored capture. |
| 429 | `rate_limited` | LinkedIn returned 429 or its non-standard 999. |
| 502 | `upstream_unavailable` | Timeout or transport failure. |

`GET /health` returns `{"status": "ok"}`.

---

## Approach

LinkedIn serves logged-out clients a server-rendered profile page containing a
`<script type="application/ld+json">` block with an `@graph`. The `Person` node
in that graph is the primary data source. A secondary extractor reads OpenGraph
tags and the `<title>` for fallbacks.

```
GET /v1/profile?url=…
        │
        ├── URL validation / canonicalisation
        ├── Cache lookup (TTL + request coalescing)
        │
        ▼
   HTTP GET (no cookies, no auth)
        │
        ├── JSON-LD extractor ──┐
        ├── Metadata extractor ─┤
        │                       ▼
        │              Profile normalizer
        │            (per-field isolation +
        │             provenance recording)
        │                       │
        ▼                       ▼
   Structured JSON  +  Field availability report
```

### Why the unauthenticated path

The brief asked for a reverse-engineered solution that hits LinkedIn endpoints
directly without a browser. Two routes satisfy that literally: LinkedIn's
internal authenticated Voyager API, or the public representation used here.

This implementation takes the public route deliberately. The authenticated route
requires driving a session obtained by accepting LinkedIn's User Agreement in
order to do what that agreement prohibits, and — because the brief also requires
a public deployed endpoint — redistributing third-party personal data through it.
It also tends to pull in account rotation and soft-block handling to stay
running, which is machinery for evading an operator's access controls.

The public route needs none of that: no credentials, no account, nothing to ban,
no anti-detection logic anywhere in the codebase. It is also the category of data
access with the clearest legal footing — *hiQ v. LinkedIn* held that scraping
public data does not violate the CFAA, though it is worth noting that hiQ later
lost on breach-of-contract grounds, so that holding is narrower than it is often
quoted as.

**The cost is real and is not hidden:** roughly half the requested fields are not
obtainable this way. That trade is stated plainly rather than papered over, and
the availability report is how the API communicates it per request.

### What the masking actually looks like

LinkedIn redacts by replacing text with asterisks that preserve word shape:

```json
"jobTitle": ["******** *** ***", "****** ***** ** ********"]
```

Detecting this is the primitive the whole availability system rests on
(`app/extractors/masking.py`): a value is masked when every non-space character
is an asterisk. `clean_or_none()` is the single chokepoint through which scalars
pass, so redaction can never leak into a response as though it were data — there
is a test asserting no `***` survives into output for any fixture.

### Design decisions

**Per-field isolation.** Each field is extracted inside its own guard. A field
whose extractor raises degrades to `unavailable` with the exception recorded; it
never fails the request. This matches the brief's "when available" wording.

**Provenance recorded at extraction.** Availability is written where the
extraction happens, not reconstructed afterwards, so the report always describes
what actually occurred.

**No guessing.** Two plausible headline fallbacks were checked against live pages
and rejected: `disambiguatingDescription` holds badge text ("Creator, Top Voice"),
and the `headline` keys elsewhere in the markup belong to the person's *posts*
("Reskilling the Workforce on the Road to Economic Recovery"), not their profile.
Returning `null` with an explanation beats returning a confidently wrong value.

**Samples never masquerade as live data.** A stored capture is served only when
explicitly requested via `source=sample`, is always labelled in `meta.source`
with its capture date, and is cached separately from live results. A failed live
fetch does **not** fall back to a sample — there is a test asserting a blocked
fetch surfaces as `429` rather than quietly returning stored data.

**Request coalescing.** Ten concurrent requests for one profile produce one
upstream fetch, so load-testing this endpoint does not translate into parallel
requests against LinkedIn. Tested in `tests/test_api.py`.

**Titles are not zipped onto employers.** The `jobTitle` array does not reliably
align positionally with `worksFor` (one captured profile has 24 employers against
5 titles), so pairing them would fabricate associations. Since every title is
masked anyway, nothing is lost by declining to guess.

---

## Coverage

**Scope first: this table applies only to profiles LinkedIn publishes publicly
(Influencer / public-figure accounts). For ordinary member profiles, coverage is
zero — LinkedIn returns an auth wall with no structured data, and the API reports
`403 profile_not_public`.**

For profiles that are served publicly:

| Field | Status | Notes |
|---|---|---|
| name | ✅ available | |
| location / country | ✅ available | city + country |
| profile_image | ✅ available | `media.licdn.com` URL |
| education | ✅ available | institution + URL, when present |
| about | ⚠️ partial | truncated by LinkedIn |
| experience | ⚠️ partial | current employer clean; history and all titles masked |
| headline | ❌ redacted | asterisk-masked, no reliable fallback |
| skills | ❌ unavailable | not in public data |
| certifications | ❌ unavailable | not in public data |
| languages | ⚠️ empty | key present but empty on all sampled profiles |

## Known limitations

1. **Only public-figure profiles work at all.** This is the dominant limitation
   and it constrains everything else. LinkedIn serves public structured data for
   Influencer and similar high-profile accounts; ordinary member profiles are
   auth-walled entirely and return no data. An authenticated session would be
   required to reach them, which this implementation deliberately does not do
   (see *Why the unauthenticated path*). The API reports this distinctly as
   `403 profile_not_public` rather than as a transient error, because retrying
   cannot help.

2. **For profiles that do work, roughly half the requested fields are unavailable.** Headline, skills,
   certifications and job titles are withheld from unauthenticated clients. This
   is a property of the chosen approach, reported per request rather than hidden.
3. **`empty` is genuinely ambiguous.** For `education` and `languages` an empty
   array cannot be distinguished from "withheld." The `note` says so instead of
   claiming the person has none.
4. **About text is truncated** by LinkedIn to roughly a sentence.
5. **LinkedIn blocks the deployed instance's IP range.** This was predicted and
   then confirmed in production: the deployed service returns
   `429 rate_limited`, while the same commit returns `200` from a residential
   connection. LinkedIn soft-blocks cloud provider ranges far more aggressively
   than residential ones.

   **This is not worked around.** Proxy rotation, residential proxies, or
   redeploying until a host works would each address it, and each would convert
   this into the evasion approach the design deliberately avoids. Instead the
   block surfaces as an honest typed error, and `source=sample` exists so the
   pipeline remains evaluable where LinkedIn is unreachable.

   To see live retrieval working, run locally (see Quick start) — the same code
   path succeeds from a residential connection.
6. **Schema drift.** If LinkedIn changes its JSON-LD, extractors degrade fields
   rather than failing, and the fixtures make drift visible in tests.
7. **In-process cache.** Fine for one instance; Redis would be the change for
   horizontal scaling.
8. **No rate limiting on the public endpoint itself.** A production deployment
   should add per-client throttling.

## Testing

```bash
pip install -r requirements-dev.txt
pytest -q          # 62 tests, no network access required
```

Fixtures in `app/samples/` are **real captured pages**, not hand-written HTML.
Fabricated fixtures would test the parser against assumptions about LinkedIn's
output rather than against its actual output. Only genuinely degenerate cases
(malformed JSON, empty pages) are synthesised, where there is no shape to get
wrong.

## Deployment

`render.yaml` and the `Dockerfile` are included; the service binds `$PORT` and
exposes `/health` for health checks. It needs no environment variables and no
secrets — there are none to leak.

## Project layout

```
app/
├── main.py                 FastAPI app, error rendering
├── config.py               env-overridable settings
├── api/profile.py          the endpoint
├── samples/                real captured pages (source=sample, and test fixtures)
├── services/
│   ├── fetcher.py          unauthenticated HTTP + typed errors
│   ├── samples.py          stored-capture loader
│   └── cache.py            TTL cache + request coalescing
├── extractors/
│   ├── masking.py          asterisk-redaction detection
│   ├── jsonld.py           @graph / Person extraction
│   └── metadata.py         OpenGraph + <title> fallbacks
├── normalizers/profile.py  field extraction + provenance
├── models/schema.py        Pydantic response schema
└── utils/linkedin_url.py   URL validation
```
