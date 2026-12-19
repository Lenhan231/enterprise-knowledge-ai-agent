from types import SimpleNamespace

import psycopg

from core.database.document_chunks_repository import DocumentChunkRepository


def test_a_finished_read_does_not_stay_in_a_transaction():
    rolled_back = []
    connection = SimpleNamespace(info=SimpleNamespace(transaction_status=psycopg.pq.TransactionStatus.INTRANS),
                                 rollback=lambda: rolled_back.append(True))
    repository = object.__new__(DocumentChunkRepository)
    repository._owns_connection = True
    repository.conn = connection
    repository._return_search_connection(connection)
    assert rolled_back == [True]
    repository._owns_connection = False  # an injected connection belongs to the caller
    repository._return_search_connection(connection)
    assert rolled_back == [True]
