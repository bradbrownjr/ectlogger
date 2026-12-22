# Facebook Page

Images for the ECTLogger Facebook Page, and the test that decides whether
ECTLogger can post release notes to it (the plan's "Step 0").

| File | Use | Size |
|---|---|---|
| `cover.jpg` | Cover photo | 851 × 315, under 100 KB, as Meta recommends |
| `cover-1152.png` | The same crop at full resolution, for a later re-export | 1152 × 426 |
| `avatar.png` | Profile picture (Facebook crops it to a circle) | 640 × 640; Meta asks for at least 320 × 320 |
| `avatar.html` | Source for `avatar.png` | |
| `preview.png` | How the cover crops on a phone (2.4:1) and a computer (16:9), with the profile picture over it | |

Sizes and crops come from Meta's help page,
<https://www.facebook.com/help/125379114252045>. The cover is the station photo
from `../ads/on-the-air/` with no text; the Page name sits beside the profile
picture. On a computer, drag the cover when uploading so the mic stays in view.

## Step 0: can an unreviewed app post where the public sees it?

Meta's app-modes page says data a Development-mode app creates, "such as test
posts, can only be seen by role users"
(<https://developers.facebook.com/docs/development/build-and-test/app-modes>).
If that hides the app's Page posts from the public, the app has to go Live,
which needs App Review and Business Verification. This test answers it before
any code is written.

1. **Create the Page** (facebook.com > Pages > Create). Upload `avatar.png` and
   `cover.jpg`.
2. **Create a developer app** at <https://developers.facebook.com/apps>: type
   Business, no business portfolio needed for the test. Leave it in
   Development mode.
3. **Get a Page token** in the Graph API Explorer
   (<https://developers.facebook.com/tools/explorer/>): pick the app, add the
   permissions `pages_show_list`, `pages_read_engagement` and
   `pages_manage_posts`, click Generate Access Token, then in "User or Page"
   choose the ECTLogger Page. Copy the Page token and the Page ID.
4. **Post one photo** from a terminal. Keep the token out of shell history by
   reading it in:

   ```bash
   read -rs PAGE_TOKEN; read -r PAGE_ID
   curl -sS -X POST "https://graph.facebook.com/v27.0/$PAGE_ID/photos" \
     --form-string "url=https://raw.githubusercontent.com/bradbrownjr/ectlogger/main/docs/marketing/ads/on-the-air/on-the-air-4x5.png" \
     --form-string "caption=Test post from the ECTLogger app. This will be deleted." \
     --form-string "access_token=$PAGE_TOKEN"
   ```

   A success prints `{"id":"...","post_id":"..."}`. Replace `v27.0` with the
   version the Explorer shows if it differs.
5. **Look at the Page signed out** (a private window), or ask someone who is
   not a Page admin to look.
   - The post shows: Development mode is enough, and ECTLogger can post.
   - The post is missing: posting needs a Live app with App Review. Decide then
     whether that is worth it, or use an RSS-to-Facebook service on
     `/feed/changelog.xml` instead.
6. Delete the test post from the Page.
