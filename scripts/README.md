# Instagram feed bot (free Behold replacement)

`instagram_feed.py` runs on GitHub Actions every 6 hours. It pulls posts straight from
Instagram's official API, saves the images into `images/ig/`, and writes:

- `data/instagram.json`: Mari's latest 30 posts (homepage preview and Portfolio page)
- `data/moon-crew.json`: Moon Crew posts (Amongst The Stars page and homepage preview)

No subscription is needed. GitHub Actions and the Instagram API are both free at this size.

## Where Moon Crew posts come from

1. **Posts that tag @moonlit.mari** (photo tags). This works with no review from Meta.
2. **#stardustedcosplay posts**. Instagram only gives hashtag search to apps approved for
   "Instagram Public Content Access", which needs Meta App Review and business verification.
   The bot tries it each run and skips it quietly if it isn't approved. You can apply later
   without changing any code.

So for now, ask crew members to **tag @moonlit.mari in the photo** when they post.

## One-time setup (about 30 minutes)

You need: the Instagram account set to **Professional (Creator or Business)** and linked to a
**Facebook Page**. In Instagram, go to Settings → Account type and tools, and Settings → Sharing to other apps.

1. **Create a Meta app**: go to <https://developers.facebook.com/apps>, then Create app → *Other* → *Business*.
   Add the **Instagram Graph API** product (it may be listed as "Instagram API with Facebook Login").
   Leave the app in **Development mode**. As the app's admin, you can use it on your own
   account without App Review.
2. **Get a token**: open the Graph API Explorer (<https://developers.facebook.com/tools/explorer>),
   pick your app, then click *Generate Access Token* with these permissions:
   `instagram_basic`, `pages_show_list`, `pages_read_engagement`, `instagram_manage_comments`
   (the last one is needed for tagged posts).
3. **Make it long-lived**: paste the token into the Access Token Debugger
   (<https://developers.facebook.com/tools/debug/accesstoken>) and click *Extend Access Token*.
4. **Get the never-expiring Page token and your Instagram id**: back in the Explorer, with the
   long-lived token, run:
   `me/accounts?fields=name,access_token,instagram_business_account`
   Copy your Page's `access_token` (a Page token made from a long-lived token does not expire)
   and the `instagram_business_account.id`.
5. **Add them to GitHub**: in the repo, go to Settings → Secrets and variables → Actions → New repository secret:
   - `IG_ACCESS_TOKEN` = the Page access token
   - `IG_USER_ID` = the instagram_business_account id
   - Optional, under the *Variables* tab: `GRAPH_VERSION` = the current Graph API version
     (shown at the top of the Graph API Explorer, for example `v23.0`).
6. **Run it once**: go to the Actions tab → *Refresh Instagram feeds* → *Run workflow*. It should finish
   green and commit `data/` and `images/ig/`. GitHub Pages republishes the site on its own.

## Running it on your computer

```
set IG_ACCESS_TOKEN=...your token...
set IG_USER_ID=...your id...
python scripts/instagram_feed.py
```

## If it stops working

- **Red run in the Actions tab**: open it, and the error message from Instagram is printed there.
- **"Error validating access token"**: the token was revoked (for example, a Facebook password change).
  Repeat steps 2 to 5.
- **"Unsupported get request" or a version error**: set the `GRAPH_VERSION` variable to the current version.
- **GitHub turns off scheduled workflows after 60 days with no commits to the repo.** The bot's own
  commits count, so this only matters if no new posts appear for two months. If it happens, click
  *Enable workflow* in the Actions tab.
- Once this is working, you can cancel or delete the Behold feeds.
