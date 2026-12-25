from datetime import datetime
from zoneinfo import ZoneInfo

VANCOUVER_TZ = ZoneInfo('America/Vancouver')

def build_payment_request(nr_model):
    """
    Builds a payment request object using a supplied Request (nr_model) model.
    :param nr_model:
    :return:
    """
    nr_name = nr_model.names[0]
    nr_applicant = nr_model.applicants[0]

    if not nr_name and nr_applicant:
        raise Exception('Cannot build payment request, please supply an NR with a name and an applicant defined!')

    payment_request = {
        # Comment this out to use direct pay
        # 'paymentInfo': {
        #     'methodOfPayment': 'CC',
        # },
        'filingInfo': {
            'date': datetime.now(VANCOUVER_TZ).date(),
            'filingTypes': [
                {
                    'filingDescription': '',  # 'NM620: ' + nr_name.name,
                    'filingTypeCode': 'NM620',  # TODO: Use an enum
                    'priority': (nr_model.priorityCd == 'Y'),  # TODO: Use an enum
                }
            ],
        },
        'businessInfo': {
            'corpType': 'NRO',
            'businessIdentifier': nr_model.nrNum,
            'businessName': nr_name.name,
            'contactInfo': {
                # TODO: Concat this for payments?
                # 'addressLine1': ', '.join([nr_applicant.addrLine1, nr_applicant.addrLine2]),
                'addressLine1': nr_applicant.addrLine1,
                'city': nr_applicant.city,
                'province': nr_applicant.stateProvinceCd,
                'country': nr_applicant.countryTypeCd,
                'postalCode': nr_applicant.postalCd,
            },
        },
        'details': build_payment_details(nr_model),
    }

    return payment_request


def merge_payment_request(nr_model, config=None):
    """
    Builds a custom payment request object using a supplied Request (nr_model) model and a dict of overrides.
    :param nr_model: The Name Request (Request) model.
    :param config: An optional dictionary of overrides.
    :return:
    """
    nr_name = nr_model.names[0]
    nr_applicant = nr_model.applicants[0]

    # TODO: This isn't robust enough!
    if not config and (not nr_name or not nr_applicant):
        raise Exception('Cannot build payment request, please supply an NR with a name and an applicant defined!')

    # Comment out to use direct pay
    # method_of_payment = 'CC'

    filing_date = datetime.now(VANCOUVER_TZ).date()
    filing_description = ''
    filing_type_code = ''  # TODO: Use an enum
    priority_request = nr_model.priorityCd == 'Y'  # TODO: Use an enum

    corp_type = 'NRO'
    business_id = nr_model.nrNum
    business_name = nr_name.name

    address_line_1 = nr_applicant.addrLine1
    city = nr_applicant.city
    province = nr_applicant.stateProvinceCd
    country = nr_applicant.countryTypeCd
    postal_code = nr_applicant.postalCd

    # If contact info is supplied use the ENTIRE contactInfo
    if isinstance(config, dict):
        # Comment out to use direct pay
        # payment_info_config = config.get('paymentInfo')
        # if payment_info_config:
        #     method_of_payment = payment_info_config.get('methodOfPayment', method_of_payment)

        filing_info_config = config.get('filingInfo')
        if filing_info_config:
            filing_date = filing_info_config.get('date', filing_date)

            # TODO: To support more than one filing type at once this would need to be updated
            #  Right now, we only use one. so this is fine as is
            filing_types = (
                filing_info_config.get('filingTypes')[0]
                if isinstance(filing_info_config.get('filingTypes'), list) and filing_info_config.get('filingTypes')[0]
                else None
            )
            if filing_types and isinstance(filing_types, dict):
                filing_description = filing_types.get('filingDescription', filing_description)
                filing_type_code = filing_types.get('filingTypeCode', filing_type_code)
                priority_request = filing_types.get('priority', priority_request)

        business_info_config = config.get('businessInfo')
        if business_info_config:
            corp_type = business_info_config.get('corpType', corp_type)
            business_id = business_info_config.get('businessIdentifier', business_id)
            business_name = business_info_config.get('businessName', business_name)

            contact_info = business_info_config.get('contactInfo')
            if contact_info and isinstance(contact_info, dict):
                address_line_1 = contact_info.get('addressLine1', address_line_1)
                city = contact_info.get('city', city)
                province = contact_info.get('province', province)
                country = contact_info.get('country', country)
                postal_code = contact_info.get('postalCode', postal_code)

    payment_request = {
        # 'paymentInfo': {
        #     'methodOfPayment': method_of_payment,
        # },
        'filingInfo': {
            'date': filing_date,
            'filingTypes': [
                {
                    # Exclude filing description
                    # 'filingDescription': filing_description,
                    'filingTypeCode': filing_type_code,
                    'priority': priority_request,
                }
            ],
        },
        'businessInfo': {
            'corpType': corp_type,
            'businessIdentifier': business_id,
            'businessName': business_name,
            'contactInfo': {
                'addressLine1': address_line_1,
                'city': city,
                'province': province,
                'country': country,
                'postalCode': postal_code,
            },
        },
        'details': build_payment_details(nr_model),
    }

    return payment_request


def build_payment_details(nr_model):
    """Build payment details."""
    details = []
    details.append({'label': 'NR Number:', 'value': nr_model.nrNum})
    details.append({'label': 'Name Choices:', 'value': ''})
    name_choices = sorted(nr_model.names, key=lambda x: x.choice)
    for name in name_choices:
        details.append({'label': str(name.choice) + '.', 'value': name.name})

    return details


def _get_case_insensitive(mapping, target_key):
    """Return value for target_key from mapping using case-insensitive lookup."""
    if target_key in mapping:
        return mapping[target_key]
    target_lower = target_key.lower()
    for key, value in mapping.items():
        if isinstance(key, str) and key.lower() == target_lower:
            return value
    return None


def resolve_payment_headers(request_headers, json_input=None):
    """Build outbound SBC Pay headers from HTTP request headers with legacy JSON-body fallback.

    HTTP request headers take precedence over legacy JSON-body ``headers`` so gateway-injected
    ``Authorization`` and ``Account-Id`` headers cannot be overridden or clobbered by body fields.

    Returns ``(pay_headers, body_headers)`` where ``pay_headers`` contains only sanitized string
    headers for SBC Pay and ``body_headers`` is a shallow copy of any legacy JSON-body ``headers``
    dict for extracting legacy staff/folio fields.
    """
    raw_body_headers = json_input.get('headers') if isinstance(json_input, dict) else None
    body_headers = dict(raw_body_headers) if isinstance(raw_body_headers, dict) else {}

    http_auth = request_headers.get('Authorization') if request_headers else None
    body_auth = _get_case_insensitive(body_headers, 'Authorization')
    auth_header = (
        http_auth.strip()
        if isinstance(http_auth, str) and http_auth.strip()
        else (body_auth.strip() if isinstance(body_auth, str) and body_auth.strip() else None)
    )

    http_account_id = request_headers.get('Account-Id') if request_headers else None
    body_account_id = _get_case_insensitive(body_headers, 'Account-Id')
    raw_account_id = (
        http_account_id
        if http_account_id is not None and str(http_account_id).strip()
        else (
            body_account_id
            if isinstance(body_account_id, (str, int))
            and not isinstance(body_account_id, bool)
            and str(body_account_id).strip()
            else None
        )
    )

    pay_headers = {}
    if auth_header:
        pay_headers['Authorization'] = auth_header
        pay_headers['Content-Type'] = 'application/json'
        if raw_account_id is not None:
            pay_headers['Account-Id'] = str(raw_account_id).strip()

    return pay_headers, body_headers
