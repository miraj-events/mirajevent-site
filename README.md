# mirajevent.com

Static website for **Miraj Events, LLC**, hosted on Netlify. Netlify publishes the `site/` folder exactly as committed. There is no build step on Netlify.

## Structure

| Path | What it is |
|---|---|
| `site/` | The live website (generated; don't hand-edit) |
| `tools/build.py` | Generates `site/` from the approved design + data |
| `tools/source/preview-v47.html` | Approved design (preview v47, Oct 24 2026): About, Thank you, the forms, reviews and shared parts |
| `tools/relaunch.py` | Relaunch (Dec 2026): builds Home, Weddings, Corporate & Galas and Contact from the design boards; called by `build.py` |
| `tools/source/relaunch/` | The four approved design boards (`*.dc.html`, saved from the Design canvas Dec 24 2026), the photo sources (`photos/`) and the photo table (`images.json`) |
| `tools/relaunch_images.py` | Makes the pages' WebP photos in the sizes they are drawn at, and writes `images.json` |
| `tools/tests/` | Checks to run before every deploy (see Checks) |
| `tools/data/reviews.json` | Google rating, review count, featured reviews |
| `tools/assets/` | JS, extra CSS, privacy page, llms.txt, icons |
| `netlify.toml` | 301 redirects for the old Squarespace URLs and for the pages retired since (/day-of-coordination Nov 6; /services and /design in the Dec 2026 relaunch) + headers |
| `netlify/functions/submission-created.mjs` | Sends each inquiry to ChatGPT ads (OpenAI Conversions API) from the server; see Tracking |

Regenerate after any change:

```bash
python3 tools/build.py
```

## Pages

`/` · `/weddings` · `/corporate-galas` · `/about` · `/contact` · `/thank-you` (noindex) · `/privacy` · `/accessibility` · `404`

`/services` and `/design` were retired in the Dec 2026 relaunch and redirect to `/weddings`. The site shows no prices.

### How the four relaunch pages are built

Each of Home, Weddings, Corporate & Galas and Contact has a design board in `tools/source/relaunch/`. A board is a drawing: its form has no wiring, its review carousel holds one review. `tools/relaunch.py` takes the board's layout, wording, photos and styles and puts the live parts back in from the pages `build.py` generates: the inquiry form with its hidden tracking fields, the six-review carousel, the tradition lists, the header, the footer and every tag in the `<head>`. If a board's form or reviews no longer match the live ones, the build stops with a message instead of guessing.

- Change wording, layout or a photo on a page: replace its `.dc.html` with the newer board, run `python3 tools/relaunch_images.py` if a photo or the layout changed (it needs the photo's JPEG in `photos/` and its upload id in `photos.json`), then `python3 tools/build.py`.
- Change the menu, footer, tags, forms or tracking: `tools/build.py` and `tools/assets/site.js`, as before.
- Photos the pages no longer draw are not published, even if they are still in `photos/`.

## Checks

Run both before any deploy:

```bash
python3 tools/build.py
python3 tools/tests/check_site.py     # links, redirects, tags, forms, conversions (needs Playwright + Chrome)
python3 tools/tests/render.py /tmp/shots /:1440 /:390 /weddings:1440 /weddings:390    # pictures to look at
```

`check_site.py` opens the built pages as `www.mirajevent.com` against a local stand-in for Netlify (`tools/tests/serve.py`), with Google, OpenAI and Meta replaced by empty files, and sends a full inquiry from every form. It checks that one inquiry is posted with its source, click ID and Lead ID, that each conversion fires once on `/thank-you` and not on reload, that an unfinished step 1 is saved once, and that ads pointing at a retired address still land with their `?utm` and click ID. Nothing leaves the machine.

## Tracking (do not change IDs without updating Google Ads)

- GA4 `G-PVV95TW26B` and Google Ads `AW-16694224609` load on every page.
- The Google Ads **Form Fill** conversion (`AW-16694224609/zLObCLKztNAZEOHNtpg-`) fires on `/thank-you`, the same page and label as the Squarespace site.
  - It fires once per submission, with a value and a transaction ID. Since the Dec 2026 relaunch no form asks for a package or a budget, so every inquiry carries the default value (1975); the table in `site.js` (`VALUES`, `leadValue`) is still there if a package field returns.
  - Enhanced conversions data (email/phone) is sent with it.
- GA4 events: `generate_lead`, `form_start`, `phone_click`, `whatsapp_click`, `email_click`, `view_package`, `guide_request`, `ai_referral`.
- Meta Pixel (`META_PIXEL` in `tools/build.py`; empty = off) loads on every page on the live domain only.
  - `PageView` fires on every page. `Lead` fires on `/thank-you` once per submission, with the same transaction ID as the Google conversion (`eventID`).
  - On `/thank-you` the inquiry's email and phone are passed for advanced matching; the pixel hashes them in the browser. This is disclosed on `/privacy`.
- OpenAI Ads (ChatGPT ads) pixel `DQ1HpbhhjYa76ncDFrtMaF` (`OAI_PIXEL` in `tools/build.py`) loads on every page on the live domain only. `lead_created` fires on `/thank-you` once per submission, with the Lead ID as its `event_id`.
- **ChatGPT ads server copy** (Oct 28): `netlify/functions/submission-created.mjs` runs on every verified `inquiry` / `quick-inquiry` submission and sends the same `lead_created` event to the OpenAI Conversions API, so leads still count when the pixel is blocked.
  - Same Lead ID as the pixel, so OpenAI keeps one copy. A submission without a Lead ID is not sent.
  - Carries `oppref` and `obref` from `click_id`, SHA-256 hashes of email, phone and first/last name, and the IP address and browser Netlify records.
  - Inquiries from internal devices, names starting "TEST" and forms sent from a Netlify preview address are sent `validate_only` (checked, not recorded).
  - Needs the Netlify environment variable `OPENAI_ADS_API_KEY` (scope Functions), a key from OpenAI Ads Manager → Conversions → Conversion keys. Redeploy after changing it.
  - Logs: Netlify → Logs → Functions → `submission-created`, one line per lead with OpenAI's HTTP status.
- Every form submission carries hidden fields `source` (one readable line: Google Ads · tag, ChatGPT ad, Google search (organic), Google Business Profile, ig / social, Direct…), `click_id` (gclid/gbraid/wbraid/oppref, plus the pixel's `obref` for ChatGPT-ad visitors), `landing_page`, `form_page` and `lead_id` (built in `site.js` `attribution()`; 90-day window).
- Every inquiry has a **Lead ID** (`lead_id`, e.g. `ME-261028-K3F9`). It is in the notification email and Netlify, and it is the same ID sent as the Google Ads `transaction_id`, the OpenAI `event_id` and the Meta `eventID`. The step-1 "Unfinished" email and the finished inquiry from the same form share it.
- **Internal devices:** open any page with `?internal=1` once on an owner/staff device. That device then loads no GA4, Google Ads, OpenAI or Meta tags and fires no conversions. Its inquiries still email, with Source starting "Internal device (test)". `?internal=0` undoes it (stored in localStorage, per browser).

## Forms (Netlify Forms)

| Form | Purpose |
|---|---|
| `inquiry` | Inquiry: the two-step form on Home, Weddings and Corporate & Galas, and the one-step form on Contact |
| `inquiry-start` | Step 1, sent only if the visitor doesn't finish (tab hidden/closed, or 15 min after Continue), so partial leads are kept |
| `quick-inquiry` | Short "reach out to me" forms (on Services until Dec 2026; no page uses it now, the definition stays registered) |
| `guide-request` | Services-guide email request (on Services until Dec 2026; no page uses it now) |

The form skeletons live in `site/netlify-forms.html` so Netlify registers them. Spam protection is a honeypot field plus Netlify's built-in filter.

## Where to see where leads come from

- **Each lead:** the "Source" line in the inquiry email (also in Netlify → Forms). This is the most reliable per-lead answer.
- **Totals by channel:** GA4 → Reports → Acquisition → Traffic acquisition, with the key events column set to `generate_lead`.
- **Per ad platform:** Google Ads → Goals → Conversions (Form Fill, calls, taps), OpenAI Ads Manager (Lead – website inquiry), Meta Events Manager (Lead). Each platform counts only its own ads, so their totals don't add up to the number of inquiries.

## Updating reviews

Edit `tools/data/reviews.json` (rating, count, reviews), then run the build.

Maintained by Claude for Miraj Events.
