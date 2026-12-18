"""Unit tests for solr api request headers."""

from unittest.mock import patch

from namex.services.solr import solr_client
from namex.services.solr.solr_client import SolrClient


def test_headers_add_id_token_for_https(app):
    """An https solr api gets a cloud run id token next to the keycloak token."""
    app.config['SOLR_API_URL'] = 'https://namex-solr-api-dev.example.run.app/api/v1'
    with patch.object(solr_client.id_token, 'fetch_id_token', return_value='gcp') as fetch:
        headers = SolrClient._headers('kc')
    assert headers == {'Authorization': 'Bearer kc', 'X-Serverless-Authorization': 'Bearer gcp'}
    assert fetch.call_args.args[1] == 'https://namex-solr-api-dev.example.run.app'


def test_headers_token_fetch_failure(app):
    """A failed id token fetch still sends the keycloak token."""
    app.config['SOLR_API_URL'] = 'https://namex-solr-api-dev.example.run.app/api/v1'
    with patch.object(solr_client.id_token, 'fetch_id_token', side_effect=Exception('no metadata')):
        assert SolrClient._headers('kc') == {'Authorization': 'Bearer kc'}


def test_headers_plain_http(app):
    """Local http urls skip the id token."""
    app.config['SOLR_API_URL'] = 'http://localhost:8080/api/v1'
    with patch.object(solr_client.id_token, 'fetch_id_token') as fetch:
        assert SolrClient._headers('kc') == {'Authorization': 'Bearer kc'}
    fetch.assert_not_called()
