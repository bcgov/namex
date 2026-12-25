import requests
from flask import Request, current_app
from flask_jwt_oidc import AuthError
from flask_jwt_oidc.jwt_manager import JwtManager
from jose import jwt

from namex.models import Request as RequestDAO
from namex.models import User
from namex.utils.common import normalize_phone_number


def cors_preflight(methods):
    def wrapper(f):
        def options(self, *args, **kwargs):
            return (
                {'Allow': 'GET'},
                200,
                {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Methods': methods,
                    'Access-Control-Allow-Headers': 'Authorization, Content-Type, Account-Id, BCREG-NR, BCREG-NRL, BCREG-User-Email, BCREG-User-Phone, App-Name, x-apikey',
                },
            )

        f.options = options
        return f

    return wrapper


def set_to_none(string, none_values):
    if string and str(string).lower() in none_values:
        return None
    return string


def _contact_matches(applicant, phone, email) -> bool:
    """Return True if the phone or email matches the applicant."""
    phone_ok = phone and applicant.phoneNumber and phone == normalize_phone_number(applicant.phoneNumber)
    email_ok = email and applicant.emailAddress and applicant.emailAddress.lower() == email.lower()
    return bool(phone_ok or email_ok)


def full_access_to_name_request(request: Request) -> bool:
    """Returns that the request contains the headers required to fully access this NR."""
    nr = request.headers.get('BCREG-NR', '')
    nrl = request.headers.get('BCREG-NRL', '')
    email = request.headers.get('BCREG-User-Email', '')
    phone = request.headers.get('BCREG-User-Phone', '')

    current_app.logger.debug('NR: %s, NRL: %s, Email: %s, Phone: %s', nr, nrl, email, phone)

    nr = set_to_none(nr, ['none', 'null', 'nan'])
    nrl = set_to_none(nrl, ['none', 'null', 'nan'])
    email = set_to_none(email, ['none', 'null', 'nan'])
    phone = set_to_none(phone, ['none', 'null', 'nan'])

    if nr and not RequestDAO.validNRFormat(nr):
        nr = nr.replace(' ', '')
        nr = nr.replace('NR', '')
        nr = 'NR ' + nr

    if not (name_request := RequestDAO.find_by_nr(nr)):
        if not (name_request := RequestDAO.find_by_nr(nrl)):
            current_app.logger.debug('Failed to find NR - NR: %s, NRL: %s, Email: %s, Phone: %s', nr, nrl, email, phone)
            return False

    if not name_request.applicants:
        current_app.logger.debug(
            'Failed to find Applicant - NR: %s, NRL: %s, Email: %s, Phone: %s', nr, nrl, email, phone
        )
        return False
    applicant = name_request.applicants[0]

    if phone:
        phone = normalize_phone_number(phone)
    if not (phone or email):
        current_app.logger.debug(
            'Failed no phone or email - NR: %s, NRL: %s, Email: %s, Phone: %s', nr, nrl, email, phone
        )
        return False
    if (
        phone
        and applicant.phoneNumber
        and phone != normalize_phone_number(applicant.phoneNumber)
    ):
        current_app.logger.debug(
            'Failed wrong phone - NR: %s, NRL: %s, Email: %s, Phone: %s, Applicant phone %s',
            nr,
            nrl,
            email,
            phone,
            applicant.phoneNumber,
        )
        return False
    if email and applicant.emailAddress and applicant.emailAddress.lower() != email.lower():
        current_app.logger.debug(
            'Failed wrong email - NR: %s, NRL: %s, Email: %s, Phone: %s, Applicant email %s',
            nr,
            nrl,
            email,
            phone,
            applicant.emailAddress,
        )
        return False
    if not _contact_matches(applicant, phone, email):
        current_app.logger.debug('Failed contact check - NR: %s, NRL: %s', nr, nrl)
        return False

    current_app.logger.debug('Success with NR: %s, NRL: %s, Email: %s, Phone: %s', nr, nrl, email, phone)
    return True


def can_access_name_request(request: Request, name_request) -> bool:
    """Return True if the caller can view this name request."""
    from namex import jwt as _jwt  # pylint: disable=import-outside-toplevel

    if request.headers.get('Authorization'):
        try:
            if _jwt.contains_role([User.APPROVER, User.EDITOR, User.VIEWONLY, User.STAFF, User.SYSTEM]):
                return True
        except AuthError:
            pass

    if not name_request or not full_access_to_name_request(request):
        return False

    nr = set_to_none(request.headers.get('BCREG-NR', ''), ['none', 'null', 'nan'])
    nrl = set_to_none(request.headers.get('BCREG-NRL', ''), ['none', 'null', 'nan'])
    if nr and not RequestDAO.validNRFormat(nr):
        nr = 'NR ' + nr.replace(' ', '').replace('NR', '')
    header_nr = RequestDAO.find_by_nr(nr) or RequestDAO.find_by_nr(nrl)
    return bool(header_nr) and header_nr.id == name_request.id


MSG_CLIENT_CREDENTIALS_REQ_FAILED = 'Client credentials request failed'


def get_client_credentials(auth_url, client_id, secret):
    auth = requests.post(
        auth_url,
        auth=(client_id, secret),
        headers={'Content-Type': 'application/x-www-form-urlencoded'},
        data={'grant_type': 'client_credentials', 'client_id': client_id, 'client_secret': secret},
    )

    # Return the auth response if an error occurs
    if auth.status_code != 200:
        # TODO: This is mocked out
        # return True, 'asdf-asdf-asdf-adsf'
        return False, auth.json()

    token = dict(auth.json())['access_token']
    return True, token


def validate_roles(_jwt: JwtManager, authorization: str, required_roles):
    """Validate roles in authorization token."""
    if not isinstance(authorization, str):
        return False
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        return False
    token = parts[1]
    _jwt._validate_token(token)
    unverified_claims = jwt.get_unverified_claims(token)
    roles_in_token = unverified_claims.get('realm_access', {}).get('roles', [])
    if all(elem in roles_in_token for elem in required_roles):
        return True
    return False
