import json

import pytest
from conftest import reply

from yt_shorts.upload import Outcome, UploadRefused, UploadUncertain, check_outcome, upload_video

START = reply(location="http://up.example/1")
DONE = reply({"id": "abc"})
BUSY = reply(status=503)
QUOTA = reply({"error": {"code": 403, "message": "The daily quota is used up", "errors": [{"reason": "quotaExceeded"}]}},
              status=403)


def no_sleep(seconds):
    pass


@pytest.fixture
def send(make_video):
    return lambda service: upload_video(service, make_video(), "T", "D", "public", sleep=no_sleep)


def methods(http):
    return [r[1] for r in http.request_sequence]


def test_upload_sends_the_required_settings(youtube, send):
    service, http = youtube(START, DONE)
    assert send(service) == "abc"
    assert json.loads(http.request_sequence[0][2]) == {
        "snippet": {"title": "T", "description": "D"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}


def test_server_error_resumes_the_same_upload(youtube, send):
    service, http = youtube(START, BUSY, reply(status=308), DONE)
    assert send(service) == "abc"
    assert methods(http) == ["POST", "PUT", "PUT", "PUT"]


def test_lost_reply_is_recovered_without_a_second_upload(youtube, send):
    service, http = youtube(START, BUSY, DONE)
    assert send(service) == "abc"
    assert methods(http) == ["POST", "PUT", "PUT"]


def test_dropped_connection_is_retried(youtube, send):
    service, http = youtube(START, DONE)
    real, calls = http.request, []

    def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise ConnectionResetError("dropped")
        return real(*a, **k)
    http.request = flaky
    assert send(service) == "abc"


def test_quota_refusal_is_definite_and_not_retried(youtube, send):
    service, http = youtube(QUOTA)
    with pytest.raises(UploadRefused, match="quota"):
        send(service)
    assert len(http.request_sequence) == 1


def test_never_getting_started_is_definite(youtube, send):
    service, http = youtube(*[BUSY] * 11)
    with pytest.raises(UploadRefused):
        send(service)
    assert len(http.request_sequence) == 11


@pytest.mark.parametrize("code", [400, 408, 501])
def test_any_failure_once_bytes_were_sent_is_uncertain(youtube, send, code):
    # httplib2 silently resends after a dropped connection, so even a first
    # refusal can follow an upload that went through.
    with pytest.raises(UploadUncertain):
        send(youtube(START, reply(status=code))[0])


def test_unreadable_reply_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain):
        send(youtube(START, ({"status": "200"}, "<html>hello</html>"))[0])


def test_giving_up_midway_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain):
        send(youtube(START, *[BUSY] * 11)[0])


def test_refusal_after_an_earlier_error_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain):
        send(youtube(START, BUSY, reply(status=404))[0])


def test_reply_without_an_id_is_uncertain(youtube, send):
    with pytest.raises(UploadUncertain):
        send(youtube(START, reply({"kind": "youtube#video"}))[0])


@pytest.mark.parametrize("status,expected", [
    ({"uploadStatus": "processed", "privacyStatus": "public"}, Outcome("accepted", "public", None)),
    ({"uploadStatus": "processed", "privacyStatus": "private"}, Outcome("accepted", "private", None)),
    ({"uploadStatus": "rejected", "rejectionReason": "duplicate", "privacyStatus": "public"},
     Outcome("rejected", "public", "duplicate")),
    ({"uploadStatus": "failed", "failureReason": "codec", "privacyStatus": "public"},
     Outcome("rejected", "public", "codec")),
])
def test_outcomes(youtube, status, expected):
    assert check_outcome(youtube(reply({"items": [{"status": status}]}))[0], "abc", sleep=no_sleep) == expected


def test_outcome_waits_for_processing_to_finish(youtube):
    busy = reply({"items": [{"status": {"uploadStatus": "uploaded", "privacyStatus": "public"}}]})
    done = reply({"items": [{"status": {"uploadStatus": "processed", "privacyStatus": "public"}}]})
    assert check_outcome(youtube(reply({"items": []}), busy, done)[0], "abc", sleep=no_sleep).status == "accepted"


def test_outcome_still_processing_when_time_runs_out(youtube):
    busy = reply({"items": [{"status": {"uploadStatus": "uploaded", "privacyStatus": "public"}}]})
    assert check_outcome(youtube(busy, busy)[0], "abc", attempts=2, sleep=no_sleep) == Outcome("processing", "public", None)


def test_failing_to_check_is_unknown_not_an_error(youtube):
    assert check_outcome(youtube(reply(status=500))[0], "abc", attempts=1, sleep=no_sleep).status == "unknown"
