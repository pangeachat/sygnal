# sygnal

Pangea's fork of [element-hq/sygnal](https://github.com/element-hq/sygnal), the Matrix push gateway that passes Synapse's notifications to Firebase and Apple, with visible notification content added for iOS because upstream sends data-only pushes that iOS throttles or drops. Our two changes are proposed upstream, as listed in [docs/upstream-pr-progress.md](../docs/upstream-pr-progress.md), and production returns to upstream once they merge ([#40](https://github.com/pangeachat/sygnal/issues/40)).

Read the org [push-notifications](../../.github/.github/instructions/push-notifications.instructions.md) doc first: it covers the whole path from Synapse to the phone.
