from urllib.parse import urlparse

import requests
from flask import current_app
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from namex.utils.auth import get_client_credentials

QUERY_TOO_COMPLEX = 'QUERY_TOO_COMPLEX'


class SolrClientException(Exception):
    def __init__(self, wrapped_err=None, body=None, message='Solr client exception', status_code=500):
        self.body = body
        self.err = wrapped_err
        if wrapped_err:
            self.message = '{msg}\r\n\r\n{desc}'.format(msg=message, desc=str(wrapped_err))
        else:
            self.message = message
        self.status_code = getattr(wrapped_err, 'status', status_code)
        super().__init__(self.message)

class SolrClientError(SolrClientException):
    def __init__(self, wrapped_err=None, body=None, message='Solr client error', status_code=400):
        super().__init__(wrapped_err=wrapped_err, body=body, message=message, status_code=status_code)

class SolrClient:
    @classmethod
    def _get_solr_api_url(cls):
        return current_app.config.get('SOLR_API_URL')

    @classmethod
    def _get_bearer_token(cls):
        auth_url = current_app.config.get('SOLR_SVC_AUTH_URL', '')
        client_id = current_app.config.get('SOLR_API_SERVICE_ACCOUNT_CLIENT_ID', '')
        client_secret = current_app.config.get('SOLR_API_SERVICE_ACCOUNT_CLIENT_SECRET', '')

        authenticated, token = get_client_credentials(auth_url, client_id, client_secret)
        if not authenticated:
            raise SolrClientError('Client credentials request failed.')
        return token


    @classmethod
    def _headers(cls, token):
        headers = {'Authorization': f'Bearer {token}'}
        url = urlparse(cls._get_solr_api_url() or '')
        if url.scheme == 'https':
            try:
                # cloud run IAM token, keeps the keycloak token in Authorization
                gcp_token = id_token.fetch_id_token(Request(), f'{url.scheme}://{url.netloc}')
                headers['X-Serverless-Authorization'] = f'Bearer {gcp_token}'
            except Exception as err:  # noqa: BLE001
                current_app.logger.warning('Solr API id token fetch failed: %s', err)
        return headers

    @classmethod
    def search_nrs(cls, query_value, start=0, rows=10):
        """
        Search NRs in Solr.
        :param query_value: value could be either NR name or NR number
        :param start: pagination start
        :param rows: number of rows to return
        """
        api_url = f'{cls._get_solr_api_url()}/search/nrs'
        try:
            payload = {
                'query': {'value': query_value},  # value could be either NR name or NR number
                'start': start,
                'rows': rows
            }
            token = cls._get_bearer_token()
            headers = cls._headers(token)
            resp = requests.post(api_url, json=payload, headers=headers)
            if resp.status_code != 200:
                raise SolrClientException(message=f'Solr search failed: {resp.text}', status_code=resp.status_code)
            return resp.json()
        except Exception as err:
            raise SolrClientException(wrapped_err=err)


    @classmethod
    def get_possible_conflicts(cls, name, start=0, rows=100, exact_phrase='', distinctive='', descriptive=''):
        request_json = {
            'query': { 'value': name },
            'start': start,
            'rows': rows
        }
        if exact_phrase:
            request_json['query']['name'] = exact_phrase
        if distinctive:
            request_json['query']['distinctive'] = distinctive
        if descriptive:
            request_json['query']['descriptive'] = descriptive

        token = cls._get_bearer_token()

        resp = requests.post(
            url=f'{cls._get_solr_api_url()}/search/possible-conflict-names',
            json=request_json,
            headers=cls._headers(token)
        )
        if resp.status_code != 200:
            body = None
            try:
                body = resp.json()
            except ValueError:
                body = None
            raise SolrClientException(
                body=body,
                message=f'Solr search failed: {resp.text}',
                status_code=resp.status_code,
            )

        return resp.json()


    @classmethod
    def get_synonyms(cls, terms):
        """
        Get synonyms for the provided terms from Solr.
        :param terms: List of terms to get synonyms for.
        :return: JSON object with synonyms.
        """
        api_url = f'{cls._get_solr_api_url()}/synonyms'
        try:
            # somehow only lowercase terms work with the Solr synonyms API
            terms = [term.lower() for term in terms]
            payload = {
                'terms': terms
            }
            token = cls._get_bearer_token()
            headers = cls._headers(token)
            resp = requests.post(api_url, json=payload, headers=headers)
            if resp.status_code != 200:
                raise SolrClientException(message=f'Solr synonyms search failed: {resp.text}', status_code=resp.status_code)
            # Flatten all synonym lists and convert to uppercase
            all_synonyms = set()
            for syn_list in resp.json().values():
                for syn in syn_list:
                    all_synonyms.add(syn.upper())
            return list(all_synonyms)
        except Exception as err:
            raise SolrClientException(wrapped_err=err)
