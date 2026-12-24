=== Rasad Publisher ===
Contributors: rasad
Tags: translation, automation, rest-api, publishing
Requires at least: 6.0
Tested up to: 6.7
Requires PHP: 7.4
Stable tag: 0.1.1
License: GPLv2 or later
License URI: https://www.gnu.org/licenses/gpl-2.0.html

Receives translated articles from the Rasad workflow through a token-protected REST endpoint and publishes them as drafts or posts.

== Description ==

Rasad Publisher exposes two REST endpoints under `/wp-json/rasad/v1/`:

- `POST /check` — given a list of source URLs, returns which ones already exist as posts (duplicate prevention).
- `POST /posts` — creates a post from a translated article, creates the categories if they do not exist, and appends source attribution (source name + original link) to the content.

Both endpoints require the header `X-Rasad-Token` to match the token set in **Settings → Rasad**.

By default every incoming article is saved as a **draft**. Auto-publish stays off until an administrator enables it in the plugin settings; only then can articles be published directly.

Each post stores the original source URL and name as post meta (`_rasad_source_url`, `_rasad_source_name`).

== Installation ==

1. Upload the `rasad` folder to `/wp-content/plugins/` or install it as a ZIP through **Plugins → Add New → Upload Plugin**.
2. Activate the plugin through the **Plugins** menu.
3. Open **Settings → Rasad**, set a long random token and save.
4. Use the same token as `RASAD_WORDPRESS_TOKEN` in the Rasad workflow.

== Changelog ==

= 0.1.1 =
* Add a top-level "Rasad" admin menu in addition to Settings → Rasad.

= 0.1.0 =
* Initial release.
