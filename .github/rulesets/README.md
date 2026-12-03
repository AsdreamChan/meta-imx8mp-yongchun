# Rulesets

Exports of the rulesets set on GitHub for this repository (Settings → Rules →
Rulesets → ⋯ → Export ruleset). **GitHub does not read these files**: they are a
record of what is configured, and a way to recreate it (New ruleset → Import a
ruleset). Changing a file here changes nothing on GitHub; after changing a
ruleset on GitHub, export it again over the file.

| File | Applies to | Rules | Bypass |
|---|---|---|---|
| `main-protect-history.json` | the default branch | no deletion, no force push | nobody, the owner included |
| `main-via-pull-request.json` | the default branch | changes through a pull request; no approval and no status check required | repository admins, always |
| `tags-keep-milestones.json` | tags matching `v*` | no deletion, no update: a tag stays on the commit it was made on; creating one is allowed | nobody, the owner included |

They are two rulesets because a bypass covers every rule in its ruleset: the
owner may push past the pull request rule, but not force-push or delete `main`.
To force-push on purpose (to remove a committed secret, say), set
`main-protect-history` to Disabled, push, and set it back to Active.

Written by Claude; the rulesets were set up and exported by the maintainer.
