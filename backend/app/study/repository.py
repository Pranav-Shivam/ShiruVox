from typing import Optional

from app.study.constant import PAGE_SUMMARIES_TABLE
from app.study.schema import PageSummarySchema


class PageSummaryRepository:
    def get(self, client, document_id: str, page_number: int) -> Optional[PageSummarySchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {PAGE_SUMMARIES_TABLE} WHERE document_id = %s AND page_number = %s",
            [document_id, page_number],
        )
        if not rows:
            return None
        r = dict(zip(cols, rows[0]))
        return PageSummarySchema(id=r["id"], document_id=r["document_id"], page_number=r["page_number"],
                                  extracted_info=r["extracted_info"], explained_simple=r["explained_simple"],
                                  key_terms=r["key_terms"], created_at=r.get("created_at"))

    def insert(self, client, summary: PageSummarySchema) -> PageSummarySchema:
        client.execute(
            f"""INSERT INTO {PAGE_SUMMARIES_TABLE} (id, document_id, page_number, extracted_info, explained_simple, key_terms)
                VALUES (%s, %s, %s, %s, %s, %s)""",
            [summary.id, summary.document_id, summary.page_number, summary.extracted_info,
             summary.explained_simple, summary.key_terms],
        )
        return self.get(client, summary.document_id, summary.page_number)
