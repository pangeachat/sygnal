# sygnal

Pangea's fork of [element-hq/sygnal](https://github.com/element-hq/sygnal), the Matrix push gateway that passes Synapse's notifications to Firebase and Apple. The fork adds visible notification content for iOS, because upstream sends data-only pushes that iOS throttles or drops. Both of our changes are proposed upstream in [element-hq/sygnal#431](https://github.com/element-hq/sygnal/pull/431) and [#432](https://github.com/element-hq/sygnal/pull/432).

Read the org [push-notifications](../../.github/.github/instructions/push-notifications.instructions.md) doc first: it covers the whole path from Synapse to the phone.
