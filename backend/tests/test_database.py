from sqlalchemy import text

from app.db.engine import engine


def test_database_connection():
    with engine.connect() as connection:
        result = connection.execute(
            text(
                """
                SELECT
                    current_user,
                    current_database(),
                    current_schema()
                """
            )
        ).one()

    assert result.current_user == "eika_app"
    assert result.current_database == "enterprise_ai_knowledge_assistant"
    assert result.current_schema == "app"
