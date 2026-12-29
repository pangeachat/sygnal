# Copyright 2025 New Vector Ltd.
# Copyright 2019 The Matrix.org Foundation C.I.C.
#
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Element-Commercial
# Please see LICENSE files in the repository root for full details.
#
# Originally licensed under the Apache License, Version 2.0:
# <http://www.apache.org/licenses/LICENSE-2.0>.

from typing import Any, Dict, List

from twisted.internet.address import IPv6Address
from twisted.internet.testing import StringTransport

from sygnal.apnspushkin import ApnsPushkin
from sygnal.exceptions import (
    NotificationDispatchException,
    PushkinSetupException,
    TemporaryNotificationDispatchException,
)
from sygnal.gcmpushkin import GcmPushkin
from sygnal.notifications import Device, Notification, NotificationContext, Pushkin
from sygnal.webpushpushkin import WebpushPushkin

from tests import testutils

DEVICE_RAISE_EXCEPTION = {
    "app_id": "com.example.spqr",
    "pushkey": "raise_exception",
    "pushkey_ts": 1234,
}

DEVICE_REMOTE_ERROR = {
    "app_id": "com.example.spqr",
    "pushkey": "remote_error",
    "pushkey_ts": 1234,
}

DEVICE_TEMPORARY_REMOTE_ERROR = {
    "app_id": "com.example.spqr",
    "pushkey": "temporary_remote_error",
    "pushkey_ts": 1234,
}

DEVICE_REJECTED = {
    "app_id": "com.example.spqr",
    "pushkey": "reject",
    "pushkey_ts": 1234,
}

DEVICE_ACCEPTED = {
    "app_id": "com.example.spqr",
    "pushkey": "accept",
    "pushkey_ts": 1234,
}


class TestPushkin(Pushkin):
    """
    A synthetic Pushkin with simple rules.
    """

    async def dispatch_notification(
        self, n: Notification, device: Device, context: NotificationContext
    ) -> List[str]:
        if device.pushkey == "raise_exception":
            raise Exception("Bad things have occurred!")
        elif device.pushkey == "remote_error":
            raise NotificationDispatchException("Synthetic failure")
        elif device.pushkey == "temporary_remote_error":
            raise TemporaryNotificationDispatchException("Synthetic failure")
        elif device.pushkey == "reject":
            return [device.pushkey]
        elif device.pushkey == "accept":
            return []
        raise Exception(f"Unexpected fall-through. {device.pushkey}")


RING = "org.matrix.msc4075.rtc.notification"


def _on(app_id: str, pushkey: str) -> Dict[str, Any]:
    return {"app_id": app_id, "pushkey": pushkey, "pushkey_ts": 1234}


class PushGatewayApiV1TestCase(testutils.TestCase):
    def config_setup(self, config: Dict[str, Any]) -> None:
        """
        Set up a TestPushkin for the test.
        """
        super().config_setup(config)
        config["apps"]["com.example.spqr"] = {
            "type": "tests.test_pushgateway_api_v1.TestPushkin"
        }
        # An iOS app's VoIP pushes, which may carry only call rings.
        config["apps"]["com.example.spqr.voip"] = {
            "type": "tests.test_pushgateway_api_v1.TestPushkin",
            "only_event_types": [RING],
        }
        # The same app's ordinary notifications, which leave rings to VoIP.
        config["apps"]["com.example.spqr.ios"] = {
            "type": "tests.test_pushgateway_api_v1.TestPushkin",
            "skip_event_types": [RING],
        }

    def _ring(self, devices: List[Dict[str, Any]]) -> Dict[str, Any]:
        notification = self._make_dummy_notification(devices)
        notification["notification"]["type"] = RING
        return notification

    # In these tests a pushkey of "reject" proves a push was sent -- the test
    # pushkin rejects it -- and "raise_exception" proves one was not, since
    # sending it fails the whole request.

    def test_only_event_types_sends_listed_types(self) -> None:
        self.assertEqual(
            self._request(self._ring([_on("com.example.spqr.voip", "reject")])),
            {"rejected": ["reject"]},
        )

    def test_only_event_types_skips_other_types(self) -> None:
        self.assertEqual(
            self._request(
                self._make_dummy_notification(
                    [_on("com.example.spqr.voip", "raise_exception")]
                )
            ),
            {"rejected": []},
        )

    def test_only_event_types_skips_badge_updates(self) -> None:
        self.assertEqual(
            self._request(
                self._make_dummy_notification_badge_only(
                    [_on("com.example.spqr.voip", "raise_exception")]
                )
            ),
            {"rejected": []},
        )

    def test_skip_event_types_skips_listed_types(self) -> None:
        self.assertEqual(
            self._request(self._ring([_on("com.example.spqr.ios", "raise_exception")])),
            {"rejected": []},
        )

    def test_skip_event_types_sends_other_types(self) -> None:
        self.assertEqual(
            self._request(
                self._make_dummy_notification([_on("com.example.spqr.ios", "reject")])
            ),
            {"rejected": ["reject"]},
        )

    def test_one_ring_reaches_only_the_app_ids_that_take_it(self) -> None:
        self.assertEqual(
            self._request(
                self._ring(
                    [
                        _on("com.example.spqr.voip", "reject"),
                        _on("com.example.spqr.ios", "raise_exception"),
                    ]
                )
            ),
            {"rejected": ["reject"]},
        )

    def test_event_types_must_be_a_list_of_strings(self) -> None:
        for bad in ("org.matrix.msc4075.rtc.notification", [1]):
            with self.assertRaises(PushkinSetupException):
                TestPushkin("bad", self.sygnal, {"only_event_types": bad})

    def test_event_types_must_not_be_empty(self) -> None:
        for key in ("only_event_types", "skip_event_types"):
            with self.assertRaises(PushkinSetupException):
                TestPushkin("bad", self.sygnal, {key: []})

    # Each pushkin type warns about fields it does not understand and then
    # ignores them. Ignoring `only_event_types` on a VoIP app would send it
    # every notification.
    def test_every_pushkin_type_understands_the_options(self) -> None:
        for pushkin in (ApnsPushkin, GcmPushkin, WebpushPushkin):
            self.assertLessEqual(
                {"only_event_types", "skip_event_types"},
                set(pushkin.UNDERSTOOD_CONFIG_FIELDS),
                pushkin.__name__,
            )

    def test_good_requests_give_200(self) -> None:
        """
        Test that good requests give a 200 response code.
        """
        # 200 codes cause the result to be parsed instead of returning the code
        self.assertNot(
            isinstance(
                self._request(
                    self._make_dummy_notification([DEVICE_ACCEPTED, DEVICE_REJECTED])
                ),
                int,
            )
        )

    def test_accepted_devices_are_not_rejected(self) -> None:
        """
        Test that devices which are accepted by the Pushkin
        do not lead to a rejection being returned to the homeserver.
        """
        self.assertEqual(
            self._request(self._make_dummy_notification([DEVICE_ACCEPTED])),
            {"rejected": []},
        )

    def test_rejected_devices_are_rejected(self) -> None:
        """
        Test that devices which are rejected by the Pushkin
        DO lead to a rejection being returned to the homeserver.
        """
        self.assertEqual(
            self._request(self._make_dummy_notification([DEVICE_REJECTED])),
            {"rejected": [DEVICE_REJECTED["pushkey"]]},
        )

    def test_only_rejected_devices_are_rejected(self) -> None:
        """
        Test that devices which are rejected by the Pushkin
        are the only ones to have a rejection returned to the homeserver,
        even if other devices feature in the request.
        """
        self.assertEqual(
            self._request(
                self._make_dummy_notification([DEVICE_REJECTED, DEVICE_ACCEPTED])
            ),
            {"rejected": [DEVICE_REJECTED["pushkey"]]},
        )

    def test_bad_requests_give_400(self) -> None:
        """
        Test that bad requests lead to a 400 Bad Request response.
        """
        self.assertEqual(self._request({}), 400)

    def test_exceptions_give_500(self) -> None:
        """
        Test that internal exceptions/errors lead to a 500 Internal Server Error
        response.
        """

        self.assertEqual(
            self._request(self._make_dummy_notification([DEVICE_RAISE_EXCEPTION])), 500
        )

        # we also check that a successful device doesn't hide the exception
        self.assertEqual(
            self._request(
                self._make_dummy_notification([DEVICE_ACCEPTED, DEVICE_RAISE_EXCEPTION])
            ),
            500,
        )

        self.assertEqual(
            self._request(
                self._make_dummy_notification([DEVICE_RAISE_EXCEPTION, DEVICE_ACCEPTED])
            ),
            500,
        )

    def test_remote_errors_give_502(self) -> None:
        """
        Test that errors caused by remote services such as GCM or APNS
        lead to a 502 Bad Gateway response.
        """

        self.assertEqual(
            self._request(self._make_dummy_notification([DEVICE_REMOTE_ERROR])), 502
        )

        # we also check that a successful device doesn't hide the exception
        self.assertEqual(
            self._request(
                self._make_dummy_notification([DEVICE_ACCEPTED, DEVICE_REMOTE_ERROR])
            ),
            502,
        )

        self.assertEqual(
            self._request(
                self._make_dummy_notification([DEVICE_REMOTE_ERROR, DEVICE_ACCEPTED])
            ),
            502,
        )

    def test_overlong_requests_are_rejected(self) -> None:
        # as a control case, first send a regular request.

        # connect the site to a fake transport.
        transport = StringTransport()
        protocol = self.site.buildProtocol(IPv6Address("TCP", "::1", 2345))
        assert protocol is not None
        protocol.makeConnection(transport)

        protocol.dataReceived(
            b"POST / HTTP/1.1\r\n"
            b"Connection: close\r\n"
            b"Transfer-Encoding: chunked\r\n"
            b"\r\n"
            b"0\r\n"
            b"\r\n"
        )

        # we should get a 404
        self.assertRegex(transport.value().decode(), r"^HTTP/1\.1 404 ")

        # now send an oversized request
        transport = StringTransport()
        protocol = self.site.buildProtocol(IPv6Address("TCP", "::1", 2345))
        assert protocol is not None
        protocol.makeConnection(transport)

        protocol.dataReceived(
            b"POST / HTTP/1.1\r\n"
            b"Connection: close\r\n"
            b"Transfer-Encoding: chunked\r\n"
            b"\r\n"
        )

        # we deliberately send all the data in one big chunk, to ensure that
        # twisted isn't buffering the data in the chunked transfer decoder.
        # we start with the chunk size, in hex. (We won't actually send this much)
        protocol.dataReceived(b"10000000\r\n")
        sent = 0
        while not transport.disconnected:
            self.assertLess(sent, 0x10000000, "connection did not drop")
            protocol.dataReceived(b"\0" * 1024)
            sent += 1024

        # default max upload size is 512K, so it should drop on the next buffer after
        # that.
        self.assertEqual(sent, 513 * 1024)
