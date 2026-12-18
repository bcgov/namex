import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import json

from namex.constants import ValidSources
from namex.models import Event, State, User
from namex.models import Name as NameDAO
from namex.models import Request as RequestDAO
from namex.services import EventRecorder

from ..end_points.util import create_header

VANCOUVER_TZ = ZoneInfo('America/Vancouver')

def create_base_nr():
    nr = RequestDAO()
    nr.nrNum = f'NR {str(uuid.uuid4())[:7].upper()}'
    nr.stateCd = State.PENDING_PAYMENT
    nr.requestId = 1460775
    nr._source = ValidSources.NAMEREQUEST.value
    name1 = NameDAO()
    name1.choice = 1
    name1.name = 'TEST NAME ONE'
    nr.names = [name1]
    nr.additionalInfo = 'test'
    nr.requestTypeCd = 'CR'
    nr.request_action_cd = 'NEW'
    nr.save_to_db()
    return nr


### NR flow through name request:
# 1.  post (create NRL)
# 2.  post (create NR), initialize payment/complete payment
# 3.  namex_pay (create NR), complete payment (if ^ was initialize)
# 4.  edit nr details in name request (optional)
# 5.  post upgrade priority, initialize/complete payment (optional)
# 6.  namex_pay (upgrade priority), complete payment (if ^ was initialize)
# 7.  get details from nro (starts here for NRs from NRO)
# 8.  load nr
# 9.  staff comment (optional)
# 10. marked on hold (optional)
# 11. edit nr details in namex (optional)
# 12. complete name choice
# 13. decision
# 14. updated nro (furnished)
# 15. edit nr details after completion (optional)
# 16. reopen (optional)
# 17. undo decision (requires reopen first)


# TODO: fill out tests for above based on this
def test_event_create_nrl(client, jwt, app):
    # add a user for the comment
    user = User('test-user', '', '', '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc', 'url', '123', 'IDIR')
    user.save_to_db()

    # create JWT & setup header with a Bearer Token using the JWT
    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()

    before_record_date = datetime.now(timezone.utc)
    EventRecorder.record(user, Event.POST, nr, nr.json())

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200
    assert rv.data
    response = json.loads(rv.data)
    assert response['transactions']
    assert len(response['transactions']) == 1
    assert response['transactions'][0]['additionalInfo'] == 'test'
    assert response['transactions'][0]['consent_dt'] == None
    assert response['transactions'][0]['consentFlag'] == None
    assert response['transactions'][0]['eventDate'] > before_record_date.isoformat()
    assert response['transactions'][0]['expirationDate'] == None
    # Remove the auto-generated ID before asserting
    names = response['transactions'][0]['names']
    assert len(names) == 1
    name = names[0].copy()
    name.pop('id', None)
    assert name == {
        'choice': 1,
        'comment': None,
        'conflict1': '',
        'conflict1_num': '',
        'conflict2': '',
        'conflict2_num': '',
        'conflict3': '',
        'conflict3_num': '',
        'consumptionDate': None,
        'corpNum': None,
        'decision_text': '',
        'designation': None,
        'name': 'TEST NAME ONE',
        'name_type_cd': None,
        'state': 'NE',
    }

    assert response['transactions'][0]['priorityCd'] == None
    assert response['transactions'][0]['requestTypeCd'] == 'CR'
    assert response['transactions'][0]['request_action_cd'] == 'NEW'
    assert response['transactions'][0]['stateCd'] == State.PENDING_PAYMENT
    assert response['transactions'][0]['user_action'] == 'Created NRL'
    assert response['transactions'][0]['user_name'] == 'test-user'


def test_get_inprogress_event_history(client, jwt, app):
    # add a user for the comment
    user = User('test-user', '', '', '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc', 'url', '123', 'IDIR')
    user.save_to_db()

    # create JWT & setup header with a Bearer Token using the JWT
    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.DRAFT
    nr.save_to_db()
    EventRecorder.record(user, Event.POST + ' [payment completed] CREATE', nr, nr.json())

    nr.stateCd = State.INPROGRESS
    nr.save_to_db()
    EventRecorder.record(user, Event.PATCH, nr, {'state': 'INPROGRESS'})
    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Load NR"' in rv.data


def test_get_next_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    # create JWT & setup header with a Bearer Token using the JWT
    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.DRAFT
    nr.save_to_db()
    EventRecorder.record(user, Event.POST + ' [payment completed] CREATE', nr, nr.json())

    nr.stateCd = State.INPROGRESS
    nr.save_to_db()
    EventRecorder.record(user, Event.GET, nr, {})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Get Next NR"' in rv.data


def test_on_hold_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.HOLD
    nr.save_to_db()

    EventRecorder.record(user, Event.PATCH, nr, {'state': 'HOLD'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Hold Request"' in rv.data


def test_expired_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.EXPIRED
    nr.expirationDate = datetime.now(timezone.utc)
    nr.save_to_db()

    EventRecorder.record(user, Event.POST, nr, nr.json())

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Expired by NRO"' in rv.data


def test_cancelled_in_nro_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.CANCELLED
    nr.save_to_db()

    EventRecorder.record(user, Event.POST, nr, {})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Cancelled in NRO"' in rv.data


def test_cancelled_in_namex_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.CANCELLED
    nr.save_to_db()

    EventRecorder.record(user, Event.PATCH, nr, {'state': 'CANCELLED'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Cancelled in Namex"' in rv.data


def test_decision_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.REJECTED
    nr.save_to_db()

    EventRecorder.record(user, Event.PATCH, nr, {'state': 'REJECTED'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Decision"' in rv.data


def test_edit_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.INPROGRESS
    nr.additionalInfo = 'additional'
    nr.save_to_db()

    EventRecorder.record(user, Event.PUT, nr, nr.json())

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Edit NR Details (NameX)"' in rv.data


def test_reopen_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.models import Name as NameDAO
    from namex.models import Request as RequestDAO
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = RequestDAO()
    nr.nrNum = 'NR 0000002'
    nr.stateCd = State.REJECTED
    nr.requestId = 1460775
    nr._source = 'NRO'
    name1 = NameDAO()
    name1.choice = 1
    name1.name = 'TEST NAME ONE'
    nr.names = [name1]
    nr.save_to_db()

    EventRecorder.record(user, Event.PATCH, nr, {})

    nr.stateCd = State.INPROGRESS
    EventRecorder.record(user, Event.PUT, nr, {'additional': 'additional', 'furnished': 'N'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Re-Open"' in rv.data


def test_edit_inprogress_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.models import Name as NameDAO
    from namex.models import Request as RequestDAO
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = RequestDAO()
    nr.nrNum = 'NR 0000002'
    nr.stateCd = State.DRAFT
    nr.requestId = 1460775
    nr._source = 'NRO'
    name1 = NameDAO()
    name1.choice = 1
    name1.name = 'TEST NAME ONE'
    nr.names = [name1]
    nr.save_to_db()

    EventRecorder.record(user, Event.POST, nr, nr.json())

    nr.stateCd = State.INPROGRESS
    nr.save_to_db()
    EventRecorder.record(user, Event.PUT, nr, {'additional': 'additional', 'furnished': 'N'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Edit NR Details (NameX)"' in rv.data


def test_get_staff_comment_event_history(client, jwt, app):
    from namex.models import Comment, Event, State, User
    from namex.services import EventRecorder
    from namex.utils.common import convert_to_ascii

    # add a user for the comment
    user = User(
        'test-user',
        '',
        '',
        '43e6a245-0bf7-4ccf-9bd0-e7fb85fd18cc',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.DRAFT
    nr.save_to_db()
    EventRecorder.record(user, Event.POST + ' [payment completed] CREATE', nr, nr.json())

    comment_instance = Comment()
    comment_instance.examinerId = user.id
    comment_instance.nrId = nr.id
    comment_instance.comment = convert_to_ascii('test staff comment')
    comment_instance.save_to_db()

    EventRecorder.record(user, Event.POST, nr, {'comment': 'test staff comment'})

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Staff Comment"' in rv.data
    assert b'"comment": "test staff comment"' in rv.data


def test_consumed_event_history(client, jwt, app):
    from namex.models import Event, State, User
    from namex.services import EventRecorder

    # add a user for the comment
    user = User(
        'nro_service_account',
        '',
        '',
        '8ca7d47a-024e-4c85-a367-57c9c93de1cd',
        'https://sso-dev.pathfinder.gov.bc.ca/auth/realms/sbc',
        '123',
        'IDIR',
    )
    user.save_to_db()

    headers = create_header(jwt, [User.EDITOR])

    nr = create_base_nr()
    nr.stateCd = State.CONSUMED
    nr.save_to_db()

    EventRecorder.record_as_system(Event.UPDATE_FROM_NRO, nr, nr.json())

    # get the resource (this is the test)
    rv = client.get(f'/api/v1/events/{nr.nrNum}', headers=headers)
    assert rv.status_code == 200

    assert b'"user_action": "Get NR Details from NRO"' in rv.data


def test_event_dst_2026():
    # Before November 1: UTC-7
    before = datetime.fromisoformat(
        '2026-11-01T08:30:00+00:00'
    ).astimezone(VANCOUVER_TZ)

    # After the traditional clock-change time: still UTC-7
    after = datetime.fromisoformat(
        '2026-11-01T09:30:00+00:00'
    ).astimezone(VANCOUVER_TZ)

    assert before.strftime('%Y-%m-%d %H:%M %z') == (
        '2026-11-01 01:30 -0700'
    )

    assert after.strftime('%Y-%m-%d %H:%M %z') == (
        '2026-11-01 02:30 -0700'
    )


def test_single_event_roles(client, jwt, app):
    """Single event endpoints check roles."""
    nr = create_base_nr()
    user = User('event-auth-user', '', '', str(uuid.uuid4()), 'url', '123', 'IDIR')
    user.save_to_db()
    EventRecorder.record(user, Event.PATCH, nr, nr.json())
    event = Event.query.filter_by(nrId=nr.id).first()
    path = f'/api/v1/events/event/{event.id}'

    assert client.get(path).status_code == 401
    assert client.post(path).status_code == 401
    assert client.patch(path).status_code == 401
    assert client.get(path, headers=create_header(jwt, ['public_user'])).status_code == 401
    assert client.post(f'/api/v1/events/{nr.nrNum}', json={'action': 'x'}).status_code == 401

    rv = client.get(path, headers=create_header(jwt, [User.EDITOR]))
    assert rv.status_code == 200
