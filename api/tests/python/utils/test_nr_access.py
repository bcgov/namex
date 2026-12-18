"""Tests for name request access helpers."""

from namex.models import Applicant, State
from namex.models import Request as RequestDAO
from namex.utils.auth import can_access_name_request, full_access_to_name_request


def _nr(nr_num, email=None, phone=None):
    nr = RequestDAO()
    nr.nrNum = nr_num
    nr.stateCd = State.DRAFT
    applicant = Applicant()
    applicant.lastName = 'Test'
    applicant.emailAddress = email
    applicant.phoneNumber = phone
    nr.applicants.append(applicant)
    nr.save_to_db()
    return nr


def test_contact_check(app):
    nr = _nr('NR 7000001', email='a@example.com')
    blank = _nr('NR 7000002')

    cases = [
        ({'BCREG-NR': nr.nrNum, 'BCREG-User-Email': 'a@example.com'}, True),
        ({'BCREG-NR': nr.nrNum, 'BCREG-User-Email': 'b@example.com'}, False),
        ({'BCREG-NR': nr.nrNum, 'BCREG-User-Phone': '2505551234'}, False),
        ({'BCREG-NR': blank.nrNum, 'BCREG-User-Email': 'b@example.com'}, False),
        ({'BCREG-NR': blank.nrNum, 'BCREG-User-Phone': '2505551234'}, False),
    ]
    for headers, expected in cases:
        with app.test_request_context(headers=headers) as ctx:
            assert full_access_to_name_request(ctx.request) is expected, headers


def test_can_access_name_request(app):
    nr = _nr('NR 7000003', email='c@example.com')
    other = _nr('NR 7000004', email='d@example.com')
    headers = {'BCREG-NR': nr.nrNum, 'BCREG-User-Email': 'c@example.com'}

    with app.test_request_context(headers=headers) as ctx:
        assert can_access_name_request(ctx.request, nr) is True
        assert can_access_name_request(ctx.request, other) is False
        assert can_access_name_request(ctx.request, None) is False
    with app.test_request_context() as ctx:
        assert can_access_name_request(ctx.request, nr) is False
